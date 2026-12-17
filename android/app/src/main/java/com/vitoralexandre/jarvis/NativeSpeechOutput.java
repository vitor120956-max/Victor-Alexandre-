package com.vitoralexandre.jarvis;

import android.app.Activity;
import android.media.AudioAttributes;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.speech.tts.TextToSpeech;
import android.speech.tts.UtteranceProgressListener;
import android.webkit.JavascriptInterface;
import android.webkit.WebView;

import org.json.JSONException;
import org.json.JSONObject;

import java.util.Locale;

/** Fala respostas pelo mecanismo nativo de texto-para-fala do Android. */
public final class NativeSpeechOutput {
    private static final long LIMITE_INICIALIZACAO_MS = 2500L;
    private static final int MAXIMO_TEXTO = TextToSpeech.getMaxSpeechInputLength();

    private final Activity activity;
    private final WebView webView;
    private final Handler main = new Handler(Looper.getMainLooper());

    private volatile boolean inicializacaoConcluida;
    private volatile boolean motorDisponivel;
    private volatile boolean idiomaDisponivel;
    private volatile boolean destruido;
    private TextToSpeech sintetizador;
    private String falaAtiva = "";
    private FalaPendente pendente;

    private static final class FalaPendente {
        final String texto;
        final String id;
        final float taxa;
        final float tom;

        FalaPendente(String texto, String id, float taxa, float tom) {
            this.texto = texto;
            this.id = id;
            this.taxa = taxa;
            this.tom = tom;
        }
    }

    NativeSpeechOutput(Activity activity, WebView webView) {
        this.activity = activity;
        this.webView = webView;
        try {
            sintetizador = new TextToSpeech(activity, status -> main.post(() -> inicializar(status)));
        } catch (RuntimeException erro) {
            inicializacaoConcluida = true;
            motorDisponivel = false;
            idiomaDisponivel = false;
        }
    }

    /** O JavaScript só usa esta ponte; a disponibilidade do motor é assíncrona. */
    @JavascriptInterface
    public boolean disponivel() {
        return !destruido && inicializacaoConcluida && motorDisponivel && idiomaDisponivel;
    }

    /** Compatibilidade com WebViews de APKs anteriores ao suporte de tom. */
    @JavascriptInterface
    public void falar(String texto, String id, float taxa) {
        falarComTom(texto, id, taxa, 1.0f);
    }

    /** Fala um trecho curto com tom configurável e devolve resultado por `jarvis-native-tts`. */
    @JavascriptInterface
    public void falarComTom(String texto, String id, float taxa, float tom) {
        String corpo = texto == null ? "" : texto.trim();
        String identificador = id == null ? "" : id.trim();
        float velocidade = Float.isFinite(taxa) ? Math.max(0.7f, Math.min(1.4f, taxa)) : 1.0f;
        float altura = Float.isFinite(tom) ? Math.max(0.5f, Math.min(2.0f, tom)) : 1.0f;
        main.post(() -> falarNaUi(corpo, identificador, velocidade, altura));
    }

    /** Interrompe só a fala indicada; ID vazio significa qualquer fala atual. */
    @JavascriptInterface
    public void parar(String id) {
        String identificador = id == null ? "" : id.trim();
        main.post(() -> pararNaUi(identificador));
    }

    private void inicializar(int status) {
        if (destruido) return;
        inicializacaoConcluida = true;
        if (status != TextToSpeech.SUCCESS || sintetizador == null) {
            motorDisponivel = false;
            idiomaDisponivel = false;
            falharPendente("synthesis-unavailable");
            return;
        }
        motorDisponivel = true;

        try {
            sintetizador.setAudioAttributes(new AudioAttributes.Builder()
                    .setUsage(AudioAttributes.USAGE_MEDIA)
                    .setContentType(AudioAttributes.CONTENT_TYPE_SPEECH)
                    .build());
            sintetizador.setOnUtteranceProgressListener(new UtteranceProgressListener() {
                @Override
                public void onStart(String utteranceId) {
                    emitir("start", utteranceId, "");
                }

                @Override
                public void onDone(String utteranceId) {
                    main.post(() -> {
                        if (utteranceId.equals(falaAtiva)) falaAtiva = "";
                        emitir("done", utteranceId, "");
                    });
                }

                @Override
                public void onError(String utteranceId) {
                    falhaDoMotor(utteranceId, "synthesis-failed");
                }

                @Override
                public void onError(String utteranceId, int errorCode) {
                    falhaDoMotor(utteranceId, "synthesis-failed");
                }

                @Override
                public void onStop(String utteranceId, boolean interrupted) {
                    main.post(() -> {
                        if (utteranceId.equals(falaAtiva)) falaAtiva = "";
                        emitir("error", utteranceId, interrupted ? "interrupted" : "canceled");
                    });
                }
            });

            int resultado = sintetizador.setLanguage(new Locale("pt", "BR"));
            idiomaDisponivel = idiomaAceito(resultado);
            if (!idiomaDisponivel) {
                // Um motor sem a variante brasileira ainda pode oferecer português.
                resultado = sintetizador.setLanguage(new Locale("pt"));
                idiomaDisponivel = idiomaAceito(resultado);
            }
        } catch (RuntimeException erro) {
            motorDisponivel = false;
            idiomaDisponivel = false;
        }

        if (pendente != null) {
            FalaPendente fala = pendente;
            pendente = null;
            falarPronto(fala);
        }
    }

    private boolean idiomaAceito(int resultado) {
        return resultado >= TextToSpeech.LANG_AVAILABLE
                && resultado != TextToSpeech.LANG_MISSING_DATA
                && resultado != TextToSpeech.LANG_NOT_SUPPORTED;
    }

    private void falarNaUi(String texto, String id, float taxa, float tom) {
        if (destruido) {
            emitir("error", id, "synthesis-unavailable");
            return;
        }
        if (id.isEmpty()) {
            emitir("error", "", "invalid-utterance-id");
            return;
        }
        if (texto.isEmpty()) {
            emitir("done", id, "");
            return;
        }
        if (texto.length() > MAXIMO_TEXTO) {
            emitir("error", id, "text-too-long");
            return;
        }
        FalaPendente nova = new FalaPendente(texto, id, taxa, tom);
        if (!inicializacaoConcluida) {
            if (pendente != null) emitir("error", pendente.id, "interrupted");
            pendente = nova;
            main.postDelayed(() -> {
                if (pendente != null && pendente.id.equals(id)) {
                    pendente = null;
                    emitir("error", id, "synthesis-unavailable");
                }
            }, LIMITE_INICIALIZACAO_MS);
            return;
        }
        falarPronto(nova);
    }

    private void falarPronto(FalaPendente fala) {
        if (destruido || sintetizador == null) {
            emitir("error", fala.id, "synthesis-unavailable");
            return;
        }
        if (!motorDisponivel) {
            emitir("error", fala.id, "synthesis-unavailable");
            return;
        }
        if (!idiomaDisponivel) {
            emitir("error", fala.id, "language-unavailable");
            return;
        }

        falaAtiva = fala.id;
        Bundle parametros = new Bundle();
        // Volume relativo máximo; o volume físico do aparelho continua sob controle do dono.
        parametros.putFloat(TextToSpeech.Engine.KEY_PARAM_VOLUME, 1.0f);
        int resultado;
        try {
            sintetizador.setSpeechRate(fala.taxa);
            sintetizador.setPitch(fala.tom);
            resultado = sintetizador.speak(fala.texto, TextToSpeech.QUEUE_FLUSH, parametros, fala.id);
        } catch (RuntimeException erro) {
            resultado = TextToSpeech.ERROR;
        }
        if (resultado == TextToSpeech.ERROR) {
            if (fala.id.equals(falaAtiva)) falaAtiva = "";
            emitir("error", fala.id, "synthesis-failed");
        }
    }

    private void pararNaUi(String id) {
        if (pendente != null && (id.isEmpty() || id.equals(pendente.id))) {
            String cancelado = pendente.id;
            pendente = null;
            emitir("error", cancelado, "interrupted");
        }
        if (falaAtiva.isEmpty() || (!id.isEmpty() && !id.equals(falaAtiva))) return;
        String cancelado = falaAtiva;
        falaAtiva = "";
        if (sintetizador != null) {
            try {
                sintetizador.stop();
            } catch (RuntimeException ignored) { }
        }
        emitir("error", cancelado, "interrupted");
    }

    private void falhaDoMotor(String id, String codigo) {
        main.post(() -> {
            if (id.equals(falaAtiva)) falaAtiva = "";
            emitir("error", id, codigo);
        });
    }

    private void falharPendente(String codigo) {
        if (pendente == null) return;
        String id = pendente.id;
        pendente = null;
        emitir("error", id, codigo);
    }

    private void emitir(String tipo, String id, String codigo) {
        if (activity.isFinishing() || activity.isDestroyed() || webView == null) return;
        JSONObject evento = new JSONObject();
        try {
            evento.put("tipo", tipo);
            evento.put("id", id == null ? "" : id);
            if (codigo != null && !codigo.isEmpty()) evento.put("codigo", codigo);
        } catch (JSONException ignored) {
            return;
        }
        String script = "window.dispatchEvent(new CustomEvent('jarvis-native-tts',{detail:JSON.parse(" + JSONObject.quote(evento.toString()) + ")}));";
        activity.runOnUiThread(() -> {
            if (!activity.isFinishing() && !activity.isDestroyed() && webView != null) {
                webView.evaluateJavascript(script, null);
            }
        });
    }

    void destruir() {
        main.post(() -> {
            destruido = true;
            pendente = null;
            falaAtiva = "";
            TextToSpeech atual = sintetizador;
            sintetizador = null;
            idiomaDisponivel = false;
            if (atual != null) {
                try {
                    atual.stop();
                } catch (RuntimeException ignored) { }
                atual.shutdown();
            }
            motorDisponivel = false;
        });
    }
}
