package com.vitoralexandre.jarvis;

import android.Manifest;
import android.app.Activity;
import android.content.Intent;
import android.content.pm.ApplicationInfo;
import android.content.pm.PackageManager;
import android.media.AudioDeviceInfo;
import android.media.AudioFormat;
import android.media.AudioRecord;
import android.media.MediaRecorder;
import android.media.MicrophoneInfo;
import android.os.Build;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.os.ParcelFileDescriptor;
import android.speech.RecognitionListener;
import android.speech.RecognizerIntent;
import android.speech.SpeechRecognizer;
import android.speech.tts.TextToSpeech;
import android.speech.tts.UtteranceProgressListener;
import android.speech.tts.Voice;
import android.webkit.JavascriptInterface;
import android.webkit.WebView;

import org.json.JSONArray;
import org.json.JSONException;
import org.json.JSONObject;

import java.io.IOException;
import java.io.OutputStream;
import java.util.ArrayList;
import java.util.Locale;
import java.util.Set;

/**
 * Native microphone bridge for the JARVIS web interface.
 *
 * AudioRecord requests the Android CAMCORDER source. PCM is streamed only through
 * an in-memory pipe to SpeechRecognizer.createOnDeviceSpeechRecognizer; no audio
 * file is created and this class never sends audio to a network endpoint. Speech
 * output uses Android TextToSpeech with an installed offline Portuguese voice.
 */
public final class NativeVoiceBridge {
    private static final int SAMPLE_RATE = 16000;
    private static final int CHANNEL_MASK = AudioFormat.CHANNEL_IN_MONO;
    private static final int PCM_ENCODING = AudioFormat.ENCODING_PCM_16BIT;
    private static final int CAPTURE_LIMIT_MS = 30000;
    private static final int NO_AUDIO_SIGNAL_LIMIT_MS = 12000;
    private static final double MIN_AUDIO_SIGNAL_PEAK = 0.02;
    private static final int FINAL_RESULT_LIMIT_MS = 7000;
    private static final String EXTRA_AUDIO_SOURCE = "android.speech.extra.AUDIO_SOURCE";
    private static final String EXTRA_AUDIO_SOURCE_CHANNEL_COUNT = "android.speech.extra.AUDIO_SOURCE_CHANNEL_COUNT";
    private static final String EXTRA_AUDIO_SOURCE_ENCODING = "android.speech.extra.AUDIO_SOURCE_ENCODING";
    private static final String EXTRA_AUDIO_SOURCE_SAMPLING_RATE = "android.speech.extra.AUDIO_SOURCE_SAMPLING_RATE";
    private static final String EXTRA_PREFER_OFFLINE = "android.speech.extra.PREFER_OFFLINE";

    private final MainActivity activity;
    private final WebView webView;
    private final Handler main = new Handler(Looper.getMainLooper());

    private volatile boolean pumpingAudio;
    private volatile boolean audioSignalDetected;
    private boolean active;
    private String pendingLanguage;
    private String language = "pt-BR";
    private AudioRecord recorder;
    private SpeechRecognizer recognizer;
    private ParcelFileDescriptor inputPipe;
    private ParcelFileDescriptor outputPipe;
    private OutputStream pipeOutput;
    private Thread captureThread;
    private volatile TextToSpeech textToSpeech;
    private volatile boolean textToSpeechReady;

    private final Runnable captureTimeout = () -> {
        if (active) fail("capture-timeout", "A captura CAMCORDER passou de 30 segundos e foi encerrada.");
    };
    private final Runnable resultTimeout = () -> {
        if (active) fail(
                "recognizer-timeout",
                "O reconhecedor local não finalizou a transcrição do fluxo CAMCORDER. A rota foi solicitada, mas ainda precisa ser confirmada no aparelho."
        );
    };
    private final Runnable noAudioSignalTimeout = () -> {
        if (active && !audioSignalDetected) fail(
                "no-audio-signal",
                "O JARVIS não detectou sinal de áudio acima de 2% nos primeiros 12 segundos. Nenhum comando foi reconhecido; confira se o microfone do aparelho está liberado e fale perto dele."
        );
    };

    NativeVoiceBridge(MainActivity activity, WebView webView) {
        this.activity = activity;
        this.webView = webView;
        textToSpeech = new TextToSpeech(activity, result -> {
            TextToSpeech engine = textToSpeech;
            textToSpeechReady = result == TextToSpeech.SUCCESS && configureOfflinePortugueseVoice(engine);
            if (!textToSpeechReady) emitTts("erro", "native-tts-unavailable", "O Android não disponibilizou uma voz offline em português. Confira Texto para voz nas configurações de Acessibilidade.");
        });
    }

    /** True only after Android TTS has selected an installed offline Portuguese voice. */
    @JavascriptInterface
    public boolean falaDisponivel() {
        return textToSpeechReady;
    }

    @JavascriptInterface
    public boolean falar(String texto, float taxa) {
        if (!textToSpeechReady || texto == null || texto.trim().isEmpty()) return false;
        String safeText = texto.trim();
        float safeRate = Math.max(0.7f, Math.min(1.4f, taxa));
        main.post(() -> speakOnMainThread(safeText, safeRate));
        return true;
    }

    @JavascriptInterface
    public void pararFala() {
        main.post(() -> {
            TextToSpeech engine = textToSpeech;
            if (engine != null) engine.stop();
            emitTts("concluida", "", "");
        });
    }

    /** Opens Android accessibility settings only after an explicit tap in chat. */
    @JavascriptInterface
    public void abrirConfiguracoesAcessibilidade() {
        main.post(activity::abrirConfiguracoesAcessibilidade);
    }

    /** Checks live accessibility status before presenting the chat confirmation. */
    @JavascriptInterface
    public void verificarAcessibilidadeAndroid(String app, String requestId) {
        String appId = app == null ? "" : app.trim().toLowerCase(Locale.ROOT);
        String id = requestId == null ? "" : requestId.trim();
        if (id.isEmpty() || id.length() > 100) return;
        main.post(() -> {
            boolean alvoPermitido = "youtube".equals(appId) || "youtube-revanced".equals(appId) || "whatsapp".equals(appId);
            boolean ativo = alvoPermitido && activity.acessibilidadeDoJarvisAtivaAgora();
            JSONObject event = new JSONObject();
            put(event, "tipo", "verificacao-app");
            put(event, "requestId", id);
            put(event, "app", appId);
            put(event, "permitido", ativo);
            put(event, "mensagem", ativo ? "A Acessibilidade está conectada." : "A Acessibilidade do JARVIS está desligada ou ainda não conectou.");
            emit(event);
            if (!ativo) activity.abrirConfiguracoesAcessibilidade();
        });
    }

    /** Opens only an explicitly confirmed, allowlisted app target. */
    @JavascriptInterface
    public void abrirAppAndroid(String app, String requestId) {
        String appId = app == null ? "" : app.trim().toLowerCase(Locale.ROOT);
        String id = requestId == null ? "" : requestId.trim();
        if (id.isEmpty() || id.length() > 100) return;
        main.post(() -> abrirAppAndroidNaUi(appId, id));
    }

    private void abrirAppAndroidNaUi(String app, String requestId) {
        String nome;
        String[] pacotes;
        if ("youtube".equals(app)) {
            nome = "YouTube";
            pacotes = new String[] {"com.google.android.youtube"};
        } else if ("youtube-revanced".equals(app)) {
            nome = "YouTube ReVanced";
            // Descobre o package ID instalado no próprio Package Manager; nunca
            // usa o pacote do YouTube oficial como fallback.
            String reVanced = localizarPacoteYouTubeReVanced();
            pacotes = reVanced == null ? new String[0] : new String[] {reVanced};
        } else if ("whatsapp".equals(app)) {
            nome = "WhatsApp";
            pacotes = new String[] {"com.whatsapp", "com.whatsapp.w4b"};
        } else {
            emitResultadoApp(requestId, app, "erro", "Destino não permitido.", "");
            return;
        }

        // Reconsulta o estado real do sistema para cada confirmação; não confia
        // num valor armazenado quando o pedido foi feito.
        if (!activity.acessibilidadeDoJarvisAtivaAgora()) {
            emitResultadoApp(requestId, app, "acessibilidade-desligada", "A Acessibilidade do JARVIS está desligada ou ainda não conectou.", "");
            activity.abrirConfiguracoesAcessibilidade();
            return;
        }

        Intent launch = null;
        String packageId = "";
        for (String pacote : pacotes) {
            launch = activity.getPackageManager().getLaunchIntentForPackage(pacote);
            if (launch != null) {
                packageId = pacote;
                break;
            }
        }
        if (launch == null) {
            emitResultadoApp(requestId, app, "nao-encontrado", "Não encontrei " + nome + " instalado; nada foi aberto.", "");
            return;
        }
        launch.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
        try {
            activity.startActivity(launch);
            emitResultadoApp(requestId, app, "aberto", "Intent de abertura enviada ao Android.", packageId);
        } catch (RuntimeException error) {
            emitResultadoApp(requestId, app, "erro", "O Android recusou a intent de abertura.", packageId);
        }
    }

    private String localizarPacoteYouTubeReVanced() {
        PackageManager manager = activity.getPackageManager();
        String encontrado = null;
        for (ApplicationInfo info : manager.getInstalledApplications(0)) {
            CharSequence label = manager.getApplicationLabel(info);
            String normalized = label == null ? "" : label.toString().trim().toLowerCase(Locale.ROOT);
            if (!normalized.contains("youtube") || !normalized.contains("revanced")) continue;
            if (encontrado != null) return null; // ambíguo: não escolhe por tentativa
            encontrado = info.packageName;
        }
        return encontrado;
    }

    private void emitResultadoApp(String requestId, String app, String result, String message, String packageId) {
        JSONObject event = new JSONObject();
        put(event, "tipo", "acao-app");
        put(event, "requestId", requestId);
        put(event, "app", app);
        put(event, "resultado", result);
        put(event, "mensagem", message);
        put(event, "packageId", packageId);
        emit(event);
    }

    private boolean configureOfflinePortugueseVoice(TextToSpeech engine) {
        if (engine == null) return false;
        try {
            Set<Voice> voices = engine.getVoices();
            if (voices == null) return false;
            Voice selected = null;
            for (Voice voice : voices) {
                if (voice == null || voice.isNetworkConnectionRequired() || voice.getLocale() == null
                        || !"pt".equalsIgnoreCase(voice.getLocale().getLanguage())) continue;
                if ("BR".equalsIgnoreCase(voice.getLocale().getCountry())) { selected = voice; break; }
                if (selected == null) selected = voice;
            }
            return selected != null && engine.setVoice(selected) == TextToSpeech.SUCCESS;
        } catch (RuntimeException error) {
            return false;
        }
    }

    private void speakOnMainThread(String text, float rate) {
        TextToSpeech engine = textToSpeech;
        if (engine == null || !textToSpeechReady) {
            emitTts("erro", "native-tts-unavailable", "A voz nativa offline não está pronta; nenhuma fala foi enviada.");
            return;
        }
        engine.stop();
        engine.setSpeechRate(rate);
        engine.setOnUtteranceProgressListener(new UtteranceProgressListener() {
            @Override public void onStart(String utteranceId) { emitTts("iniciada", "", ""); }
            @Override public void onDone(String utteranceId) {
                if (utteranceId.endsWith("-last")) emitTts("concluida", "", "");
            }
            @Override public void onError(String utteranceId) { emitTts("erro", "native-tts-failed", "O mecanismo de voz do Android encerrou a fala com erro."); }
        });
        ArrayList<String> chunks = splitForTts(text, 3000);
        for (int i = 0; i < chunks.size(); i++) {
            String suffix = i == chunks.size() - 1 ? "-last" : "-" + i;
            int result = engine.speak(chunks.get(i), i == 0 ? TextToSpeech.QUEUE_FLUSH : TextToSpeech.QUEUE_ADD,
                    null, "jarvis-native-tts" + suffix);
            if (result != TextToSpeech.SUCCESS) {
                emitTts("erro", "native-tts-failed", "O Android recusou a solicitação de fala.");
                return;
            }
        }
    }

    private ArrayList<String> splitForTts(String text, int limit) {
        ArrayList<String> chunks = new ArrayList<>();
        String remaining = text == null ? "" : text.trim();
        while (!remaining.isEmpty()) {
            if (remaining.length() <= limit) {
                chunks.add(remaining);
                break;
            }
            int cut = remaining.lastIndexOf(' ', limit);
            if (cut < limit / 2) cut = limit;
            chunks.add(remaining.substring(0, cut).trim());
            remaining = remaining.substring(cut).trim();
        }
        return chunks;
    }

    private void emitTts(String state, String code, String message) {
        JSONObject event = new JSONObject();
        put(event, "tipo", "fala");
        put(event, "estado", state);
        put(event, "codigo", code);
        put(event, "mensagem", message);
        emit(event);
    }

    /** Presence of an installed on-device recognizer; no cloud fallback is used. */
    @JavascriptInterface
    public boolean disponivel() {
        if (Build.VERSION.SDK_INT < 33) return false;
        try {
            return SpeechRecognizer.isOnDeviceRecognitionAvailable(activity);
        } catch (RuntimeException erro) {
            return false;
        }
    }

    @JavascriptInterface
    public void iniciar(String idioma) {
        main.post(() -> iniciarNaUi(idioma));
    }

    @JavascriptInterface
    public void parar() {
        main.post(this::pararNaUi);
    }

    @JavascriptInterface
    public void cancelar() {
        main.post(this::cancelarNaUi);
    }

    private void cancelarNaUi() {
        pendingLanguage = null;
        if (active || recorder != null || recognizer != null || inputPipe != null || outputPipe != null || pipeOutput != null) {
            release(true);
        }
    }

    private void iniciarNaUi(String idioma) {
        if (active) {
            emitError("busy", "O microfone nativo do JARVIS já está em uso.");
            return;
        }
        language = idioma == null || idioma.trim().isEmpty() ? "pt-BR" : idioma.trim();
        if (Build.VERSION.SDK_INT < 33) {
            emitError("android-version", "A captura local CAMCORDER exige Android 13 ou superior nesta prévia.");
            return;
        }
        if (!disponivel()) {
            emitError(
                    "offline-recognizer-unavailable",
                    "O Android não oferece um serviço de reconhecimento no aparelho. O JARVIS não vai recorrer ao reconhecimento online."
            );
            return;
        }
        if (activity.checkSelfPermission(Manifest.permission.RECORD_AUDIO) != PackageManager.PERMISSION_GRANTED) {
            pendingLanguage = language;
            emitStatus("Aguardando a permissão de microfone do Android; a captura ainda não começou.");
            activity.pedirPermissaoDeAudio();
            return;
        }
        startCapture();
    }

    void resultadoDaPermissaoDeAudio(boolean permitido) {
        if (pendingLanguage == null) return;
        String languageToStart = pendingLanguage;
        pendingLanguage = null;
        if (!permitido) {
            emitError("microphone-permission-denied", "A permissão de microfone foi negada; o JARVIS não abriu a captura.");
            return;
        }
        language = languageToStart;
        startCapture();
    }

    private void startCapture() {
        if (!disponivel()) {
            emitError("offline-recognizer-unavailable", "O serviço de reconhecimento local deixou de estar disponível.");
            return;
        }
        // startCapture só é chamado depois de RECORD_AUDIO estar concedida,
        // seja antes ou depois do diálogo de permissão do Android.
        emitStatus("Permissão de microfone concedida; inicializando CAMCORDER e reconhecimento local.");

        try {
            int minimum = AudioRecord.getMinBufferSize(SAMPLE_RATE, CHANNEL_MASK, PCM_ENCODING);
            if (minimum <= 0) {
                throw new IllegalStateException("O aparelho não aceitou PCM mono a 16 kHz para o preset CAMCORDER.");
            }
            int bufferSize = Math.max(minimum * 2, 8192);
            AudioFormat format = new AudioFormat.Builder()
                    .setSampleRate(SAMPLE_RATE)
                    .setChannelMask(CHANNEL_MASK)
                    .setEncoding(PCM_ENCODING)
                    .build();
            recorder = new AudioRecord.Builder()
                    .setAudioSource(MediaRecorder.AudioSource.CAMCORDER)
                    .setAudioFormat(format)
                    .setBufferSizeInBytes(bufferSize)
                    .build();
            if (recorder.getState() != AudioRecord.STATE_INITIALIZED) {
                throw new IllegalStateException("O Android não conseguiu inicializar a entrada CAMCORDER.");
            }

            ParcelFileDescriptor[] pipe = ParcelFileDescriptor.createPipe();
            inputPipe = pipe[0];
            outputPipe = pipe[1];
            pipeOutput = new ParcelFileDescriptor.AutoCloseOutputStream(outputPipe);

            recognizer = SpeechRecognizer.createOnDeviceSpeechRecognizer(activity);
            recognizer.setRecognitionListener(new RecognitionListener() {
                @Override
                public void onReadyForSpeech(Bundle params) { }

                @Override
                public void onBeginningOfSpeech() { }

                @Override
                public void onRmsChanged(float rmsdB) { }

                @Override
                public void onBufferReceived(byte[] buffer) { }

                @Override
                public void onEndOfSpeech() {
                    main.post(() -> {
                        if (!active) return;
                        closeAudioInput();
                        main.removeCallbacks(resultTimeout);
                        main.postDelayed(resultTimeout, FINAL_RESULT_LIMIT_MS);
                    });
                }

                @Override
                public void onError(int error) {
                    main.post(() -> {
                        if (active) fail("recognizer-" + error, mensagemDoErro(error));
                    });
                }

                @Override
                public void onResults(Bundle results) {
                    main.post(() -> resultadoFinal(results));
                }

                @Override
                public void onPartialResults(Bundle partialResults) {
                    main.post(() -> resultadoParcial(partialResults));
                }

                @Override
                public void onEvent(int eventType, Bundle params) { }
            });

            recorder.startRecording();
            if (recorder.getRecordingState() != AudioRecord.RECORDSTATE_RECORDING) {
                throw new IllegalStateException("O Android não iniciou a gravação CAMCORDER.");
            }

            active = true;
            pumpingAudio = true;
            audioSignalDetected = false;
            Intent intent = new Intent(RecognizerIntent.ACTION_RECOGNIZE_SPEECH);
            intent.putExtra(RecognizerIntent.EXTRA_LANGUAGE_MODEL, RecognizerIntent.LANGUAGE_MODEL_FREE_FORM);
            intent.putExtra(RecognizerIntent.EXTRA_LANGUAGE, language);
            intent.putExtra(RecognizerIntent.EXTRA_PARTIAL_RESULTS, true);
            intent.putExtra(RecognizerIntent.EXTRA_MAX_RESULTS, 1);
            intent.putExtra(EXTRA_PREFER_OFFLINE, true);
            intent.putExtra(EXTRA_AUDIO_SOURCE, inputPipe);
            intent.putExtra(EXTRA_AUDIO_SOURCE_CHANNEL_COUNT, 1);
            intent.putExtra(EXTRA_AUDIO_SOURCE_ENCODING, PCM_ENCODING);
            intent.putExtra(EXTRA_AUDIO_SOURCE_SAMPLING_RATE, SAMPLE_RATE);

            // This explicitly chooses the OS's on-device recognizer. It is not
            // SpeechRecognition from the browser and has no online fallback here.
            recognizer.startListening(intent);
            AudioRecord capture = recorder;
            OutputStream destination = pipeOutput;
            captureThread = new Thread(() -> pumpAudio(capture, destination), "jarvis-camcorder-pcm");
            captureThread.start();
            emitRouteStatus();
            main.removeCallbacks(captureTimeout);
            main.removeCallbacks(noAudioSignalTimeout);
            main.postDelayed(captureTimeout, CAPTURE_LIMIT_MS);
            main.postDelayed(noAudioSignalTimeout, NO_AUDIO_SIGNAL_LIMIT_MS);
        } catch (Exception erro) {
            String mensagem = erro.getMessage();
            fail("camcorder-start-failed", mensagem == null || mensagem.trim().isEmpty()
                    ? "Não foi possível abrir a captura CAMCORDER no Android."
                    : mensagem);
        }
    }

    private void pumpAudio(AudioRecord capture, OutputStream destination) {
        byte[] chunk = new byte[8192];
        long lastLevelEvent = 0;
        while (pumpingAudio) {
            int count;
            try {
                count = capture.read(chunk, 0, chunk.length, AudioRecord.READ_BLOCKING);
            } catch (RuntimeException erro) {
                if (pumpingAudio) main.post(() -> fail("camcorder-read-failed", "A leitura PCM da entrada CAMCORDER foi interrompida."));
                return;
            }
            if (count > 0) {
                double peak = picoPcm16(chunk, count);
                try {
                    destination.write(chunk, 0, count);
                } catch (IOException erro) {
                    if (pumpingAudio) main.post(() -> fail("audio-pipe-failed", "O fluxo local de áudio para o reconhecedor foi fechado."));
                    return;
                }
                if (peak >= MIN_AUDIO_SIGNAL_PEAK && !audioSignalDetected) {
                    audioSignalDetected = true;
                    main.removeCallbacks(noAudioSignalTimeout);
                }
                long now = System.currentTimeMillis();
                if (now - lastLevelEvent >= 250) {
                    lastLevelEvent = now;
                    emitLevel(peak);
                }
            } else if (count < 0 && pumpingAudio) {
                main.post(() -> fail("camcorder-read-failed", "O Android parou de fornecer amostras da entrada CAMCORDER."));
                return;
            }
        }
    }

    private double picoPcm16(byte[] data, int length) {
        int pico = 0;
        for (int i = 0; i + 1 < length; i += 2) {
            int amostra = (short) (((data[i + 1] & 0xff) << 8) | (data[i] & 0xff));
            pico = Math.max(pico, Math.abs(amostra));
        }
        return Math.min(1.0, pico / 32768.0);
    }

    private void resultadoParcial(Bundle bundle) {
        if (!active) return;
        String texto = primeiroResultado(bundle);
        if (texto.isEmpty()) return;
        JSONObject evento = new JSONObject();
        put(evento, "tipo", "parcial");
        put(evento, "texto", texto);
        emit(evento);
    }

    private void resultadoFinal(Bundle bundle) {
        if (!active) return;
        String texto = primeiroResultado(bundle);
        if (texto.isEmpty()) {
            fail(
                    "no-match",
                    "O reconhecedor offline não encontrou fala compreensível. CAMCORDER foi solicitado; a rota ainda precisa ser confirmada com este serviço no aparelho."
            );
            return;
        }
        JSONObject evento = new JSONObject();
        put(evento, "tipo", "resultado");
        put(evento, "texto", texto);
        release(false);
        emit(evento);
    }

    private String primeiroResultado(Bundle bundle) {
        if (bundle == null) return "";
        ArrayList<String> resultados = bundle.getStringArrayList(SpeechRecognizer.RESULTS_RECOGNITION);
        if (resultados == null || resultados.isEmpty() || resultados.get(0) == null) return "";
        return resultados.get(0).trim();
    }

    private void pararNaUi() {
        if (!active) {
            if (pendingLanguage != null) {
                pendingLanguage = null;
                emitError("permission-cancelled", "A solicitação foi cancelada antes de abrir o microfone.");
            }
            return;
        }
        closeAudioInput();
        SpeechRecognizer current = recognizer;
        if (current != null) {
            try {
                current.stopListening();
            } catch (RuntimeException ignored) {
                // O serviço pode já estar devolvendo o resultado final.
            }
        }
        main.removeCallbacks(resultTimeout);
        main.postDelayed(resultTimeout, FINAL_RESULT_LIMIT_MS);
    }

    private void closeAudioInput() {
        pumpingAudio = false;
        AudioRecord current = recorder;
        if (current != null) {
            try {
                if (current.getRecordingState() == AudioRecord.RECORDSTATE_RECORDING) current.stop();
            } catch (RuntimeException ignored) { }
        }
        OutputStream currentOutput = pipeOutput;
        ParcelFileDescriptor currentOutputPipe = outputPipe;
        pipeOutput = null;
        outputPipe = null;
        if (currentOutput != null) {
            try {
                currentOutput.close(); // EOF delimits the audio passed to the recognizer.
            } catch (IOException ignored) { }
        }
        closeQuietly(currentOutputPipe);
    }

    private void fail(String code, String message) {
        if (!active && ("capture-timeout".equals(code) || "recognizer-timeout".equals(code))) return;
        boolean hasResources = recorder != null || recognizer != null || inputPipe != null || outputPipe != null || pipeOutput != null;
        if (active || hasResources) release(true);
        // Notify JavaScript only after this bridge has released the previous recognizer.
        emitError(code, message);
    }

    private void release(boolean cancelRecognizer) {
        active = false;
        pumpingAudio = false;
        main.removeCallbacks(captureTimeout);
        main.removeCallbacks(resultTimeout);
        main.removeCallbacks(noAudioSignalTimeout);

        AudioRecord currentRecorder = recorder;
        recorder = null;
        if (currentRecorder != null) {
            try {
                if (currentRecorder.getRecordingState() == AudioRecord.RECORDSTATE_RECORDING) currentRecorder.stop();
            } catch (RuntimeException ignored) { }
            currentRecorder.release();
        }

        OutputStream currentOutput = pipeOutput;
        ParcelFileDescriptor currentOutputPipe = outputPipe;
        pipeOutput = null;
        outputPipe = null;
        if (currentOutput != null) {
            try {
                currentOutput.close();
            } catch (IOException ignored) { }
        }
        closeQuietly(currentOutputPipe);
        closeQuietly(inputPipe);
        inputPipe = null;

        SpeechRecognizer currentRecognizer = recognizer;
        recognizer = null;
        if (currentRecognizer != null) {
            if (cancelRecognizer) {
                try {
                    currentRecognizer.cancel();
                } catch (RuntimeException ignored) { }
            }
            try {
                currentRecognizer.destroy();
            } catch (RuntimeException ignored) { }
        }
        captureThread = null;
    }

    private void closeQuietly(ParcelFileDescriptor descriptor) {
        if (descriptor == null) return;
        try {
            descriptor.close();
        } catch (IOException ignored) { }
    }

    private void emitRouteStatus() {
        JSONObject evento = new JSONObject();
        put(evento, "tipo", "pronto");
        put(evento, "fontePedida", "CAMCORDER");
        put(evento, "reconhecimento", "dispositivo");
        put(evento, "taxaAmostragem", SAMPLE_RATE);

        String rota = "Android não informou a rota física";
        JSONArray microfones = new JSONArray();
        AudioRecord current = recorder;
        if (current != null) {
            AudioDeviceInfo device = current.getRoutedDevice();
            if (device != null) {
                rota = device.getProductName() + " (tipo " + device.getType() + ")";
            }
            try {
                for (MicrophoneInfo microphone : current.getActiveMicrophones()) {
                    microfones.put("id=" + microphone.getId() + ", tipo=" + microphone.getType() + ", posição=" + microphone.getLocation());
                }
            } catch (IOException | RuntimeException ignored) {
                // Alguns fabricantes não expõem a lista de microfones ativos.
            }
        }
        put(evento, "rota", rota);
        put(evento, "microfones", microfones);
        emit(evento);
    }

    private void emitLevel(double peak) {
        JSONObject evento = new JSONObject();
        put(evento, "tipo", "nivel");
        put(evento, "pico", peak);
        emit(evento);
    }

    private void emitStatus(String message) {
        JSONObject evento = new JSONObject();
        put(evento, "tipo", "estado");
        put(evento, "mensagem", message);
        emit(evento);
    }

    private void emitError(String code, String message) {
        JSONObject evento = new JSONObject();
        put(evento, "tipo", "erro");
        put(evento, "codigo", code);
        put(evento, "mensagem", message);
        emit(evento);
    }

    private void emit(JSONObject detail) {
        if (activity.isFinishing() || activity.isDestroyed()) return;
        String json = detail.toString();
        String script = "window.dispatchEvent(new CustomEvent('jarvis-native-voice',{detail:JSON.parse(" + JSONObject.quote(json) + ")}));";
        activity.runOnUiThread(() -> {
            if (!activity.isFinishing() && !activity.isDestroyed() && webView != null) {
                webView.evaluateJavascript(script, null);
            }
        });
    }

    private void put(JSONObject object, String key, Object value) {
        try {
            object.put(key, value);
        } catch (JSONException ignored) { }
    }

    private String mensagemDoErro(int error) {
        switch (error) {
            case SpeechRecognizer.ERROR_AUDIO:
                return "O serviço offline não conseguiu ler o fluxo de áudio enviado. A entrada CAMCORDER foi solicitada, mas não foi confirmada.";
            case SpeechRecognizer.ERROR_CLIENT:
                return "O serviço de reconhecimento local encerrou a solicitação.";
            case SpeechRecognizer.ERROR_INSUFFICIENT_PERMISSIONS:
                return "O Android não autorizou o serviço de reconhecimento a usar áudio local.";
            case SpeechRecognizer.ERROR_LANGUAGE_NOT_SUPPORTED:
            case SpeechRecognizer.ERROR_LANGUAGE_UNAVAILABLE:
                return "O modelo offline de português (Brasil) não está disponível no serviço do aparelho.";
            case SpeechRecognizer.ERROR_NETWORK:
            case SpeechRecognizer.ERROR_SERVER:
                return "O serviço do aparelho informou falha. O JARVIS não mudou para reconhecimento online.";
            case SpeechRecognizer.ERROR_NO_MATCH:
                return "Nenhuma fala foi reconhecida. CAMCORDER foi solicitado, mas o resultado não confirma qual microfone físico foi usado.";
            case SpeechRecognizer.ERROR_SPEECH_TIMEOUT:
                return "O reconhecedor offline não detectou uma frase antes do tempo limite.";
            case SpeechRecognizer.ERROR_RECOGNIZER_BUSY:
                return "O serviço offline do aparelho já está ocupado.";
            default:
                return "Falha no reconhecimento local (código " + error + "). Nenhum áudio foi enviado para a nuvem pelo JARVIS.";
        }
    }

    void destruir() {
        Runnable cleanup = () -> {
            pendingLanguage = null;
            if (active || recorder != null || recognizer != null || inputPipe != null || outputPipe != null) release(true);
            TextToSpeech engine = textToSpeech;
            textToSpeech = null;
            textToSpeechReady = false;
            if (engine != null) {
                engine.stop();
                engine.shutdown();
            }
        };
        if (Looper.myLooper() == Looper.getMainLooper()) cleanup.run();
        else main.post(cleanup);
    }
}
