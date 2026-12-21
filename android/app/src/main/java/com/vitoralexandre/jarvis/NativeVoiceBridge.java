package com.vitoralexandre.jarvis;

import android.Manifest;
import android.app.Activity;
import android.content.Intent;
import android.content.pm.ApplicationInfo;
import android.content.pm.PackageManager;
import android.os.Build;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.speech.RecognitionListener;
import android.speech.RecognizerIntent;
import android.speech.SpeechRecognizer;
import android.speech.tts.TextToSpeech;
import android.speech.tts.UtteranceProgressListener;
import android.speech.tts.Voice;
import android.webkit.JavascriptInterface;
import android.webkit.WebView;

import org.json.JSONException;
import org.json.JSONObject;

import java.util.ArrayList;
import java.util.Locale;
import java.util.Set;

/**
 * Native microphone bridge for the JARVIS web interface.
 *
 * SpeechRecognizer.createOnDeviceSpeechRecognizer manages microphone capture through
 * Android's recognition service. The app does not create an audio file or send audio
 * to a network endpoint. Speech output uses Android TextToSpeech with an installed
 * offline Portuguese voice.
 */
public final class NativeVoiceBridge {
    private static final int CAPTURE_LIMIT_MS = 30000;
    private static final int FINAL_RESULT_LIMIT_MS = 7000;
    private static final String EXTRA_PREFER_OFFLINE = "android.speech.extra.PREFER_OFFLINE";

    private final MainActivity activity;
    private final WebView webView;
    private final Handler main = new Handler(Looper.getMainLooper());

    private volatile boolean active;
    private String pendingLanguage;
    private String language = "pt-BR";
    private SpeechRecognizer recognizer;
    private long lastRmsEventAt;
    private volatile TextToSpeech textToSpeech;
    private volatile boolean textToSpeechReady;

    private final Runnable captureTimeout = () -> {
        if (active) fail("capture-timeout", "O serviço local não concluiu uma frase em 30 segundos; a escuta será retomada.");
    };
    private final Runnable resultTimeout = () -> {
        if (active) fail(
                "recognizer-timeout",
                "O serviço local não finalizou a transcrição após o fim da fala; a escuta será retomada."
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
        if (active || recognizer != null) {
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
            emitError("android-version", "O reconhecimento offline local exige Android 13 ou superior nesta prévia.");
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
        // O serviço Android gerencia a entrada do microfone junto ao reconhecedor.
        // Isso evita abrir um AudioRecord paralelo que o reconhecedor poderia ignorar.
        emitStatus("Permissão concedida; iniciando reconhecimento offline pelo microfone do Android.");

        try {
            recognizer = SpeechRecognizer.createOnDeviceSpeechRecognizer(activity);
            recognizer.setRecognitionListener(new RecognitionListener() {
                @Override
                public void onReadyForSpeech(Bundle params) {
                    main.post(() -> {
                        if (active) emitRecognizerReady();
                    });
                }

                @Override
                public void onBeginningOfSpeech() {
                    main.post(() -> {
                        if (active) emitStatus("Fala detectada pelo reconhecedor offline; interpretando…");
                    });
                }

                @Override
                public void onRmsChanged(float rmsdB) {
                    double level = Math.max(0.0, Math.min(1.0, rmsdB / 10.0));
                    main.post(() -> {
                        if (!active) return;
                        long now = System.currentTimeMillis();
                        if (now - lastRmsEventAt < 250) return;
                        lastRmsEventAt = now;
                        emitLevel(level);
                    });
                }

                @Override
                public void onBufferReceived(byte[] buffer) { }

                @Override
                public void onEndOfSpeech() {
                    main.post(() -> {
                        if (!active) return;
                        emitStatus("Fim da fala detectado; aguardando a transcrição offline…");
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

            Intent intent = new Intent(RecognizerIntent.ACTION_RECOGNIZE_SPEECH);
            intent.putExtra(RecognizerIntent.EXTRA_LANGUAGE_MODEL, RecognizerIntent.LANGUAGE_MODEL_FREE_FORM);
            intent.putExtra(RecognizerIntent.EXTRA_LANGUAGE, language);
            intent.putExtra(RecognizerIntent.EXTRA_PARTIAL_RESULTS, true);
            intent.putExtra(RecognizerIntent.EXTRA_MAX_RESULTS, 1);
            intent.putExtra(EXTRA_PREFER_OFFLINE, true);

            active = true;
            // createOnDeviceSpeechRecognizer mantém reconhecimento no aparelho;
            // não há fallback para Web Speech ou nuvem.
            recognizer.startListening(intent);
            main.removeCallbacks(captureTimeout);
            main.removeCallbacks(resultTimeout);
            main.postDelayed(captureTimeout, CAPTURE_LIMIT_MS);
        } catch (RuntimeException erro) {
            String mensagem = erro.getMessage();
            fail("recognizer-start-failed", mensagem == null || mensagem.trim().isEmpty()
                    ? "Não foi possível iniciar o reconhecedor offline do Android."
                    : mensagem);
        }
    }

    private void emitRecognizerReady() {
        JSONObject evento = new JSONObject();
        put(evento, "tipo", "pronto");
        put(evento, "fontePedida", "microfone padrão do Android");
        put(evento, "reconhecimento", "dispositivo");
        put(evento, "rota", "Gerenciada pelo serviço offline do Android; rota física não exposta");
        emit(evento);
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
                    "O reconhecedor offline não retornou texto nesta tentativa; a escuta contínua será retomada."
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

    private void fail(String code, String message) {
        if (!active && ("capture-timeout".equals(code) || "recognizer-timeout".equals(code))) return;
        boolean hasResources = recognizer != null;
        if (active || hasResources) release(true);
        // Notify JavaScript only after this bridge has released the previous recognizer.
        emitError(code, message);
    }

    private void release(boolean cancelRecognizer) {
        active = false;
        main.removeCallbacks(captureTimeout);
        main.removeCallbacks(resultTimeout);

        SpeechRecognizer currentRecognizer = recognizer;
        recognizer = null;
        if (currentRecognizer != null) {
            if (cancelRecognizer) {
                try {
                    currentRecognizer.cancel();
                } catch (RuntimeException ignored) {
                    // O serviço pode já ter encerrado a sessão.
                }
            }
            try {
                currentRecognizer.destroy();
            } catch (RuntimeException ignored) {
                // Não há ação adicional necessária.
            }
        }
    }

    private void emitLevel(double level) {
        JSONObject evento = new JSONObject();
        put(evento, "tipo", "nivel");
        put(evento, "nivel", level);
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
                return "O serviço de reconhecimento offline não conseguiu acessar o áudio do microfone.";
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
                return "Nenhuma fala foi reconhecida pelo serviço offline; a escuta será retomada para o próximo comando.";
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
            if (active || recognizer != null) release(true);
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
