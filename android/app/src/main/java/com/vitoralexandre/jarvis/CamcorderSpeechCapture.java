package com.vitoralexandre.jarvis;

import android.content.Context;
import android.content.Intent;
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

import org.json.JSONArray;
import org.json.JSONException;
import org.json.JSONObject;

import java.io.IOException;
import java.io.OutputStream;
import java.util.ArrayList;

/**
 * CAMCORDER -> on-device SpeechRecognizer capture owned by JarvisListeningService.
 * The Activity/WebView can be destroyed without releasing this session. Audio normally
 * stays in a pipe/RAM; an explicitly started diagnostic may retain at most 1 MiB locally.
 * There is no MIC fallback or network upload.
 */
final class CamcorderSpeechCapture {
    interface Listener {
        void onVoiceEvent(JSONObject event);
        void onCaptureEnded(boolean finalResult);
    }

    private static final int SAMPLE_RATE = 16000;
    private static final int CHANNEL_MASK = AudioFormat.CHANNEL_IN_MONO;
    private static final int PCM_ENCODING = AudioFormat.ENCODING_PCM_16BIT;
    private static final int CAPTURE_LIMIT_MS = 30000;
    private static final int FINAL_RESULT_LIMIT_MS = 7000;
    private static final String EXTRA_AUDIO_SOURCE = "android.speech.extra.AUDIO_SOURCE";
    private static final String EXTRA_AUDIO_SOURCE_CHANNEL_COUNT = "android.speech.extra.AUDIO_SOURCE_CHANNEL_COUNT";
    private static final String EXTRA_AUDIO_SOURCE_ENCODING = "android.speech.extra.AUDIO_SOURCE_ENCODING";
    private static final String EXTRA_AUDIO_SOURCE_SAMPLING_RATE = "android.speech.extra.AUDIO_SOURCE_SAMPLING_RATE";
    private static final String EXTRA_PREFER_OFFLINE = "android.speech.extra.PREFER_OFFLINE";

    private final Context context;
    private final Handler main = new Handler(Looper.getMainLooper());
    private final Listener listener;
    private volatile boolean active;
    private volatile boolean pumpingAudio;
    private AudioRecord recorder;
    private SpeechRecognizer recognizer;
    private ParcelFileDescriptor inputPipe;
    private ParcelFileDescriptor outputPipe;
    private OutputStream pipeOutput;
    private Thread captureThread;
    private String language = "pt-BR";

    private final Runnable captureTimeout = () -> {
        if (active) fail("capture-timeout", "A captura CAMCORDER chegou a 30 segundos; a escuta contínua será retomada.");
    };
    private final Runnable resultTimeout = () -> {
        if (active) fail("recognizer-timeout", "O reconhecedor offline não finalizou a transcrição do áudio CAMCORDER.");
    };

    CamcorderSpeechCapture(Context context, Listener listener) {
        this.context = context.getApplicationContext();
        this.listener = listener;
    }

    boolean isActive() { return active; }

    void start(String requestedLanguage) {
        if (active) return;
        VoiceDiagnosticJournal.beginAttempt(context);
        VoiceDiagnosticJournal.record(context, "captura", "tentativa_iniciada",
                "Iniciada nova tentativa com fonte CAMCORDER solicitada e idioma local pt-BR.");
        if (Build.VERSION.SDK_INT < 33 || !SpeechRecognizer.isOnDeviceRecognitionAvailable(context)) {
            VoiceDiagnosticJournal.record(context, "reconhecedor", "offline_indisponivel", "A API ou o serviço de ASR offline não está disponível.");
            fail("offline-recognizer-unavailable", "O Android não oferece reconhecimento offline no aparelho; não usei reconhecimento online.");
            return;
        }
        if (context.checkSelfPermission(android.Manifest.permission.RECORD_AUDIO)
                != android.content.pm.PackageManager.PERMISSION_GRANTED) {
            VoiceDiagnosticJournal.record(context, "captura", "permissao_negada", "Android não concedeu RECORD_AUDIO à tentativa.");
            fail("microphone-permission-denied", "A permissão de microfone não está concedida; a captura CAMCORDER não começou.");
            return;
        }
        language = requestedLanguage == null || requestedLanguage.trim().isEmpty() ? "pt-BR" : requestedLanguage.trim();
        emit("estado", "Permissão concedida; iniciando captura CAMCORDER e reconhecedor offline no serviço foreground.");
        try {
            int minimum = AudioRecord.getMinBufferSize(SAMPLE_RATE, CHANNEL_MASK, PCM_ENCODING);
            if (minimum <= 0) throw new IllegalStateException("CAMCORDER não aceitou PCM mono a 16 kHz (buffer " + minimum + ").");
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
                throw new IllegalStateException("O Android não inicializou AudioRecord com CAMCORDER.");
            }

            ParcelFileDescriptor[] pipe = ParcelFileDescriptor.createPipe();
            inputPipe = pipe[0];
            outputPipe = pipe[1];
            pipeOutput = new ParcelFileDescriptor.AutoCloseOutputStream(outputPipe);
            recognizer = SpeechRecognizer.createOnDeviceSpeechRecognizer(context);
            recognizer.setRecognitionListener(new RecognitionListener() {
                @Override public void onReadyForSpeech(Bundle params) {
                    VoiceDiagnosticJournal.record(CamcorderSpeechCapture.this.context, "reconhecedor", "pronto_para_fala", "Callback onReadyForSpeech recebido.");
                }
                @Override public void onBeginningOfSpeech() {
                    VoiceDiagnosticJournal.record(CamcorderSpeechCapture.this.context, "reconhecedor", "fala_detectada", "Callback onBeginningOfSpeech recebido.");
                }
                @Override public void onRmsChanged(float rmsdB) { }
                @Override public void onBufferReceived(byte[] buffer) { }
                @Override public void onEndOfSpeech() {
                    VoiceDiagnosticJournal.record(CamcorderSpeechCapture.this.context, "reconhecedor", "fim_de_fala_detectado", "Callback onEndOfSpeech recebido; aguardando resultado final.");
                    main.post(() -> {
                        if (!active) return;
                        closeAudioInput();
                        main.removeCallbacks(resultTimeout);
                        main.postDelayed(resultTimeout, FINAL_RESULT_LIMIT_MS);
                    });
                }
                @Override public void onError(int error) {
                    VoiceDiagnosticJournal.record(CamcorderSpeechCapture.this.context, "reconhecedor", "callback_erro_" + error,
                            "SpeechRecognizer devolveu código de erro Android.");
                    main.post(() -> {
                        if (active) fail("recognizer-" + error, errorMessage(error));
                    });
                }
                @Override public void onResults(Bundle results) { main.post(() -> finishWithResult(results)); }
                @Override public void onPartialResults(Bundle results) { main.post(() -> emitPartial(results)); }
                @Override public void onEvent(int eventType, Bundle params) { }
            });

            recorder.startRecording();
            if (recorder.getRecordingState() != AudioRecord.RECORDSTATE_RECORDING) {
                throw new IllegalStateException("AudioRecord não iniciou gravação pela rota CAMCORDER.");
            }
            VoiceDiagnosticJournal.record(context, "captura", "audio_record_ativo", "AudioRecord iniciou com CAMCORDER e PCM mono 16 kHz.");
            VoiceDiagnosticJournal.beginAudioCapture(context, "CAMCORDER PCM mono 16 kHz");
            active = true;
            pumpingAudio = true;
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
            recognizer.startListening(intent);
            VoiceDiagnosticJournal.record(context, "reconhecedor", "start_listening_aceito", "Android aceitou startListening com fonte PCM em pipe local.");

            AudioRecord activeRecorder = recorder;
            OutputStream destination = pipeOutput;
            captureThread = new Thread(() -> pump(activeRecorder, destination), "jarvis-fgs-camcorder-pcm");
            captureThread.setPriority(Thread.NORM_PRIORITY - 1);
            captureThread.start();
            emitRoute();
            main.removeCallbacks(captureTimeout);
            main.postDelayed(captureTimeout, CAPTURE_LIMIT_MS);
        } catch (Exception error) {
            fail("microphone-start-failed", error.getMessage() == null
                    ? "Não foi possível iniciar CAMCORDER no serviço foreground."
                    : error.getMessage());
        }
    }

    void stopAndFinalize() {
        if (!active) return;
        closeAudioInput();
        SpeechRecognizer current = recognizer;
        if (current != null) {
            try { current.stopListening(); } catch (RuntimeException ignored) { }
        }
        main.removeCallbacks(resultTimeout);
        main.postDelayed(resultTimeout, FINAL_RESULT_LIMIT_MS);
    }

    void cancel() {
        cancel("cancelled", "origem_nao_classificada");
    }

    void cancel(String outcome, String origin) {
        if (!active && recorder == null && recognizer == null && inputPipe == null) return;
        VoiceDiagnosticJournal.record(context, "captura", "cancelamento", "Tentativa cancelada; origem=" + origin + ".");
        VoiceDiagnosticJournal.endAttempt(context, outcome, origin);
        release(true);
        listener.onCaptureEnded(false);
    }

    private void pump(AudioRecord source, OutputStream destination) {
        byte[] chunk = new byte[8192];
        long lastLevelAt = 0;
        while (pumpingAudio) {
            final int count;
            try {
                count = source.read(chunk, 0, chunk.length, AudioRecord.READ_BLOCKING);
            } catch (RuntimeException error) {
                if (pumpingAudio) main.post(() -> fail("microphone-read-failed", "A leitura PCM CAMCORDER parou: " + safeMessage(error)));
                break;
            }
            if (count > 0) {
                double peak = peakPcm16(chunk, count);
                try {
                    destination.write(chunk, 0, count);
                    VoiceDiagnosticJournal.appendAudioCapture(context, chunk, 0, count);
                } catch (IOException error) {
                    if (pumpingAudio) main.post(() -> fail("audio-pipe-failed", "O fluxo PCM em memória para o reconhecedor foi fechado."));
                    break;
                }
                long now = System.currentTimeMillis();
                if (now - lastLevelAt >= 250) {
                    lastLevelAt = now;
                    JSONObject event = new JSONObject();
                    put(event, "tipo", "nivel");
                    put(event, "nivel", peak);
                    listener.onVoiceEvent(event);
                }
            } else if (count < 0 && pumpingAudio) {
                main.post(() -> fail("microphone-read-failed", "AudioRecord.read CAMCORDER retornou " + count + "."));
                break;
            }
        }
        java.util.Arrays.fill(chunk, (byte) 0);
    }

    private void emitPartial(Bundle bundle) {
        if (!active) return;
        String text = firstResult(bundle);
        if (text.isEmpty()) return;
        VoiceDiagnosticJournal.record(context, "reconhecedor", "resultado_parcial",
                "ASR devolveu " + text.length() + " caracteres; trecho parcial incluído apenas no diagnóstico opt-in.");
        VoiceDiagnosticJournal.recordRecognizedSpeech(context, "ASR parcial CAMCORDER", text);
        JSONObject event = new JSONObject();
        put(event, "tipo", "parcial");
        put(event, "texto", text);
        listener.onVoiceEvent(event);
    }

    private void finishWithResult(Bundle bundle) {
        if (!active) return;
        String text = firstResult(bundle);
        if (text.isEmpty()) {
            VoiceDiagnosticJournal.record(context, "reconhecedor", "resultado_final_vazio", "Callback final sem texto reconhecido.");
            fail("no-match", "O reconhecedor offline não transcreveu fala nesta tentativa CAMCORDER.");
            return;
        }
        VoiceDiagnosticJournal.record(context, "reconhecedor", "resultado_final",
                "ASR devolveu " + text.length() + " caracteres; transcrição incluída apenas no diagnóstico opt-in.");
        VoiceDiagnosticJournal.recordRecognizedSpeech(context, "ASR final CAMCORDER", text);
        VoiceDiagnosticJournal.endAttempt(context, "resultado_final", "asr");
        JSONObject event = new JSONObject();
        put(event, "tipo", "resultado");
        put(event, "texto", text);
        release(false);
        listener.onVoiceEvent(event);
        listener.onCaptureEnded(true);
    }

    private String firstResult(Bundle bundle) {
        if (bundle == null) return "";
        ArrayList<String> results = bundle.getStringArrayList(SpeechRecognizer.RESULTS_RECOGNITION);
        return results == null || results.isEmpty() || results.get(0) == null ? "" : results.get(0).trim();
    }

    private void fail(String code, String message) {
        VoiceDiagnosticJournal.record(context, "captura_falha", code, "Tentativa CAMCORDER encerrada sem resultado final.");
        VoiceDiagnosticJournal.endAttempt(context, code, "captura_ou_asr");
        release(true);
        JSONObject event = new JSONObject();
        put(event, "tipo", "erro");
        put(event, "codigo", code);
        put(event, "mensagem", message);
        listener.onVoiceEvent(event);
        listener.onCaptureEnded(false);
    }

    private void release(boolean cancelRecognizer) {
        active = false;
        pumpingAudio = false;
        VoiceDiagnosticJournal.endAudioCapture(context, cancelRecognizer ? "encerramento_com_cancelamento" : "resultado_ou_fim_normal");
        main.removeCallbacks(captureTimeout);
        main.removeCallbacks(resultTimeout);
        AudioRecord currentRecorder = recorder;
        recorder = null;
        if (currentRecorder != null) {
            try {
                if (currentRecorder.getRecordingState() == AudioRecord.RECORDSTATE_RECORDING) currentRecorder.stop();
            } catch (RuntimeException ignored) { }
            try { currentRecorder.release(); } catch (RuntimeException ignored) { }
        }
        OutputStream currentOutput = pipeOutput;
        ParcelFileDescriptor currentOutputPipe = outputPipe;
        pipeOutput = null;
        outputPipe = null;
        if (currentOutput != null) try { currentOutput.close(); } catch (IOException ignored) { }
        closeQuietly(currentOutputPipe);
        closeQuietly(inputPipe);
        inputPipe = null;
        SpeechRecognizer currentRecognizer = recognizer;
        recognizer = null;
        if (currentRecognizer != null) {
            if (cancelRecognizer) try { currentRecognizer.cancel(); } catch (RuntimeException ignored) { }
            try { currentRecognizer.destroy(); } catch (RuntimeException ignored) { }
        }
        captureThread = null;
    }

    private void closeAudioInput() {
        pumpingAudio = false;
        AudioRecord current = recorder;
        if (current != null) {
            try {
                if (current.getRecordingState() == AudioRecord.RECORDSTATE_RECORDING) current.stop();
            } catch (RuntimeException ignored) { }
        }
        OutputStream output = pipeOutput;
        ParcelFileDescriptor pipe = outputPipe;
        pipeOutput = null;
        outputPipe = null;
        if (output != null) try { output.close(); } catch (IOException ignored) { }
        closeQuietly(pipe);
    }

    private void emitRoute() {
        JSONObject event = new JSONObject();
        put(event, "tipo", "pronto");
        put(event, "fontePedida", "CAMCORDER");
        put(event, "reconhecimento", "dispositivo");
        put(event, "taxaAmostragem", SAMPLE_RATE);
        String route = "Android não informou a rota física";
        JSONArray microphones = new JSONArray();
        AudioRecord current = recorder;
        if (current != null) {
            try {
                AudioDeviceInfo device = current.getRoutedDevice();
                if (device != null) route = device.getProductName() + " (tipo " + device.getType() + ")";
                if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.P) {
                    for (MicrophoneInfo microphone : current.getActiveMicrophones()) {
                        microphones.put("id=" + microphone.getId() + ", tipo=" + microphone.getType() + ", posição=" + microphone.getLocation());
                    }
                }
            } catch (IOException | RuntimeException ignored) { }
        }
        put(event, "rota", route);
        put(event, "microfones", microphones);
        listener.onVoiceEvent(event);
    }

    private String errorMessage(int error) {
        switch (error) {
            case SpeechRecognizer.ERROR_AUDIO: return "O reconhecedor não conseguiu ler o áudio PCM CAMCORDER.";
            case SpeechRecognizer.ERROR_CLIENT: return "O reconhecedor local encerrou a sessão.";
            case SpeechRecognizer.ERROR_INSUFFICIENT_PERMISSIONS: return "O Android não autorizou o serviço a usar o microfone.";
            case SpeechRecognizer.ERROR_LANGUAGE_NOT_SUPPORTED:
            case SpeechRecognizer.ERROR_LANGUAGE_UNAVAILABLE: return "O modelo offline pt-BR não está disponível no aparelho.";
            case SpeechRecognizer.ERROR_NETWORK:
            case SpeechRecognizer.ERROR_SERVER: return "Falha no serviço local; não houve fallback para reconhecimento online.";
            case SpeechRecognizer.ERROR_NO_MATCH: return "Nenhuma fala reconhecida nesta tentativa; o serviço fará nova tentativa.";
            case SpeechRecognizer.ERROR_SPEECH_TIMEOUT: return "Silêncio detectado; a escuta contínua fará nova tentativa.";
            case SpeechRecognizer.ERROR_RECOGNIZER_BUSY: return "O reconhecedor local está ocupado.";
            default: return "Falha no reconhecimento local (código " + error + ").";
        }
    }

    private double peakPcm16(byte[] data, int length) {
        int peak = 0;
        for (int i = 0; i + 1 < length; i += 2) {
            short sample = (short) (((data[i + 1] & 0xff) << 8) | (data[i] & 0xff));
            peak = Math.max(peak, Math.abs((int) sample));
        }
        return peak / 32768.0;
    }

    private void emit(String type, String message) {
        JSONObject event = new JSONObject();
        put(event, "tipo", type);
        put(event, "mensagem", message);
        listener.onVoiceEvent(event);
    }

    private void closeQuietly(ParcelFileDescriptor descriptor) {
        if (descriptor == null) return;
        try { descriptor.close(); } catch (IOException ignored) { }
    }

    private String safeMessage(Throwable error) {
        return error.getMessage() == null ? error.getClass().getSimpleName() : error.getMessage();
    }

    private void put(JSONObject object, String key, Object value) {
        try { object.put(key, value); } catch (JSONException ignored) { }
    }
}
