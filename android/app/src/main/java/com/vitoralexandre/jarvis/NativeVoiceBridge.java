package com.vitoralexandre.jarvis;

import android.Manifest;
import android.app.Activity;
import android.content.Intent;
import android.content.ClipData;
import android.content.ClipboardManager;
import android.content.pm.ApplicationInfo;
import android.content.pm.PackageManager;
import android.media.AudioDeviceInfo;
import android.media.AudioFormat;
import android.media.AudioRecord;
import android.media.MediaRecorder;
import android.media.MicrophoneInfo;
import android.net.Uri;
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
import android.widget.Toast;

import androidx.core.content.FileProvider;

import org.json.JSONArray;
import org.json.JSONException;
import org.json.JSONObject;

import java.io.IOException;
import java.io.OutputStream;
import java.util.ArrayDeque;
import java.util.ArrayList;
import java.util.LinkedHashSet;
import java.util.Locale;
import java.text.Normalizer;
import java.util.Set;
import java.util.concurrent.atomic.AtomicLong;

/**
 * Native microphone bridge for the JARVIS web interface.
 *
 * The foreground capture service requests Android's CAMCORDER source and streams
 * PCM to the on-device recognizer. An explicitly started diagnostic may also retain
 * a bounded local excerpt; no audio is sent to a network endpoint. Speech output
 * uses Android TextToSpeech with an installed offline Portuguese voice.
 */
public final class NativeVoiceBridge {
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
    private static volatile NativeVoiceBridge atual;
    private static final int MAX_PENDING_SERVICE_EVENTS = 32;
    private static final AtomicLong NEXT_EVENT_ID = new AtomicLong();
    private static final ArrayDeque<String> PENDING_SERVICE_EVENTS = new ArrayDeque<>();
    private static final LinkedHashSet<String> INTERACTION_EVENTS_SENT = new LinkedHashSet<>();

    private final MainActivity activity;
    private final WebView webView;
    private final Handler main = new Handler(Looper.getMainLooper());
    private final MediaFileTranscriber mediaTranscriber;

    private volatile boolean pumpingAudio;
    private boolean active;
    private boolean serviceManaged;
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
    private volatile long ttsGeneration;
    private volatile boolean activityResumed;
    private volatile boolean webPageReady;
    private volatile String compartilhamentoPendente;

    private final Runnable captureTimeout = () -> {
        if (active) fail("capture-timeout", "A tentativa de reconhecimento local chegou a 30 segundos; a escuta será retomada.");
    };
    private final Runnable resultTimeout = () -> {
        if (active) fail(
                "recognizer-timeout",
                "O reconhecedor offline não finalizou a transcrição do áudio PCM do microfone; a escuta será retomada."
        );
    };

    NativeVoiceBridge(MainActivity activity, WebView webView) {
        this.activity = activity;
        this.webView = webView;
        mediaTranscriber = new MediaFileTranscriber(activity, event -> main.post(() -> emit(event)));
        atual = this;
        textToSpeech = new TextToSpeech(activity, result -> {
            TextToSpeech engine = textToSpeech;
            textToSpeechReady = result == TextToSpeech.SUCCESS && configureOfflinePortugueseVoice(engine);
            if (!textToSpeechReady) emitTts("erro", "native-tts-unavailable", "O Android não disponibilizou uma voz offline em português. Confira Texto para voz nas configurações de Acessibilidade.");
        });
    }

    /** Called by the foreground service; no Activity reference is retained by the capture engine. */
    static void interruptForWakeCommand(String command, String text) {
        NativeVoiceBridge bridge = atual;
        if (bridge != null) {
            bridge.main.post(() -> {
                bridge.ttsGeneration++;
                TextToSpeech engine = bridge.textToSpeech;
                if (engine != null) engine.stop();
                JarvisListeningService.resumeAfterAssistantSpeech(bridge.activity);
                if ("parar".equals(command)) JarvisAccessibilityService.pararSessao();
                JSONObject event = new JSONObject();
                bridge.put(event, "tipo", "wake-command");
                bridge.put(event, "comando", command);
                bridge.put(event, "texto", text);
                bridge.emit(event);
            });
            return;
        }
        JSONObject event = new JSONObject();
        try {
            event.put("tipo", "wake-command");
            event.put("comando", command);
            event.put("texto", text);
        } catch (org.json.JSONException ignored) { }
        enfileirarEventoDeServico(event);
    }

    private static void enfileirarEventoDeServico(JSONObject event) {
        if (event == null) return;
        String type = event.optString("tipo", "");
        // Níveis e parciais chegam em alta frequência e nunca são comandos completos.
        // Não os acumule enquanto o JARVIS está em segundo plano.
        if ("nivel".equals(type) || "parcial".equals(type) || "estado".equals(type) || "pronto".equals(type)) return;
        String serialized = event.toString();
        synchronized (PENDING_SERVICE_EVENTS) {
            if (PENDING_SERVICE_EVENTS.contains(serialized)) return;
            if (PENDING_SERVICE_EVENTS.size() >= MAX_PENDING_SERVICE_EVENTS) PENDING_SERVICE_EVENTS.removeFirst();
            PENDING_SERVICE_EVENTS.addLast(serialized);
        }
    }

    static void deliverServiceEvent(JSONObject event) {
        if (event == null) return;
        String type = event.optString("tipo", "evento");
        NativeVoiceBridge bridge = atual;
        if (bridge != null && !bridge.activity.isFinishing() && !bridge.activity.isDestroyed()) {
            VoiceDiagnosticJournal.record(bridge.activity, "ponte_nativa", "recebeu_" + type,
                    "O evento do serviço chegou à Activity; o texto de fala não foi registrado.");
            bridge.onServiceEvent(event);
            return;
        }
        VoiceDiagnosticJournal.record(bridge == null ? null : bridge.activity, "ponte_nativa", "evento_sem_activity_" + type,
                "Não havia Activity utilizável para despachar o evento; a fila temporária foi usada se aplicável.");
        enfileirarEventoDeServico(event);
    }

    void setActivityResumed(boolean resumed) {
        activityResumed = resumed;
        if (resumed) main.postDelayed(this::flushPendingServiceEvents, 450L);
    }

    void setWebPageReady(boolean ready) {
        webPageReady = ready;
        if (ready) main.postDelayed(this::flushPendingServiceEvents, 150L);
    }

    private void flushPendingServiceEvents() {
        if (!activityResumed || !webPageReady || activity.isFinishing() || activity.isDestroyed()) return;
        drainPendingServiceEvents();
    }

    private void onServiceEvent(JSONObject event) {
        marcarEventoDeServico(event);
        emit(event);
    }

    private void marcarEventoDeServico(JSONObject event) {
        String type = event.optString("tipo", "");
        if ("resultado".equals(type) || "erro".equals(type) || "parado".equals(type)) active = false;
        serviceManaged = true;
    }

    private boolean drainPendingServiceEvents() {
        ArrayDeque<String> pending = new ArrayDeque<>();
        synchronized (PENDING_SERVICE_EVENTS) {
            while (!PENDING_SERVICE_EVENTS.isEmpty()) pending.addLast(PENDING_SERVICE_EVENTS.removeFirst());
        }
        boolean deliveredFinal = false;
        while (!pending.isEmpty()) {
            try {
                JSONObject event = new JSONObject(pending.removeFirst());
                if ("resultado".equals(event.optString("tipo", ""))) deliveredFinal = true;
                onServiceEvent(event);
            } catch (org.json.JSONException ignored) { }
        }
        return deliveredFinal;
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
            ttsGeneration++;
            TextToSpeech engine = textToSpeech;
            if (engine != null) engine.stop();
            JarvisListeningService.resumeAfterAssistantSpeech(activity);
            emitTts("concluida", "", "");
        });
    }

    /** User-requested mute: stop speech and all JARVIS microphone sessions. */
    @JavascriptInterface
    public void silenciarTudo() {
        main.post(() -> {
            cancelarNaUi();
            ttsGeneration++;
            TextToSpeech engine = textToSpeech;
            if (engine != null) engine.stop();
            JarvisAccessibilityService.pararSessao();
            JarvisListeningService.stopFromUser(activity, "mute_ui");
            emitTts("concluida", "", "");
        });
    }

    /** Start an explicit, local-only trace of the real voice/action pipeline. */
    @JavascriptInterface
    public boolean iniciarDiagnosticoVozAndroid() {
        VoiceDiagnosticJournal.reset(activity);
        VoiceDiagnosticJournal.record(activity, "acessibilidade", "estado_inicial",
                "Conectado=" + JarvisAccessibilityService.servicoConectado());
        return true;
    }

    /** Copy a user-requested report; it remains a manual, user-initiated action. */
    @JavascriptInterface
    public boolean copiarDiagnosticoVozAndroid() {
        String report = VoiceDiagnosticJournal.report(activity);
        main.post(() -> {
            ClipboardManager clipboard = (ClipboardManager) activity.getSystemService(Activity.CLIPBOARD_SERVICE);
            if (clipboard == null) {
                Toast.makeText(activity, "Não consegui copiar o relatório local.", Toast.LENGTH_SHORT).show();
                return;
            }
            clipboard.setPrimaryClip(ClipData.newPlainText("Diagnóstico local do JARVIS", report));
            Toast.makeText(activity, "Relatório copiado. Revise e cole na conversa do suporte.", Toast.LENGTH_LONG).show();
        });
        return true;
    }

    /** Open Android's chooser for an explicit user-controlled export of report plus optional PCM excerpt. */
    @JavascriptInterface
    public boolean compartilharDiagnosticoVozAndroid() {
        java.io.File archive = VoiceDiagnosticJournal.createShareArchive(activity);
        if (archive == null) {
            main.post(() -> Toast.makeText(activity, "Não há diagnóstico ativo para compartilhar.", Toast.LENGTH_SHORT).show());
            return false;
        }
        try {
            Uri uri = FileProvider.getUriForFile(activity, activity.getPackageName() + ".updates", archive);
            Intent share = new Intent(Intent.ACTION_SEND);
            share.setType("application/zip");
            share.putExtra(Intent.EXTRA_STREAM, uri);
            share.setClipData(ClipData.newUri(activity.getContentResolver(), "Diagnóstico JARVIS", uri));
            share.addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION);
            main.post(() -> activity.startActivity(Intent.createChooser(share,
                    "Escolha onde compartilhar o diagnóstico (inclui falas e áudio local)")));
            return true;
        } catch (RuntimeException error) {
            archive.delete();
            main.post(() -> Toast.makeText(activity, "Não consegui preparar o arquivo de diagnóstico.", Toast.LENGTH_SHORT).show());
            return false;
        }
    }

    @JavascriptInterface
    public void apagarDiagnosticoVozAndroid() {
        VoiceDiagnosticJournal.clear(activity);
    }

    /** Record only fixed stage codes supplied by the app UI; never transcript text. */
    @JavascriptInterface
    public void registrarDiagnosticoVozAndroid(String stage, String code) {
        if (!VoiceDiagnosticJournal.isEnabled(activity)) return;
        String safeStage = stage == null ? "" : stage.trim();
        String safeCode = code == null ? "" : code.trim();
        if (!safeStage.matches("(web_event|web_callback|conversa|acao_app)")
                || !safeCode.matches("[a-z0-9_-]{1,48}")) return;
        if ("web_callback".equals(safeStage)) {
            if ("pedido_abertura_recuperado".equals(safeCode)) {
                VoiceDiagnosticJournal.setPhase(activity, "solicitacao_abertura", "callback_parcial_allowlisted");
            } else if ("confirmacao_recuperada_parcial".equals(safeCode)) {
                VoiceDiagnosticJournal.setPhase(activity, "confirmacao", "callback_confirmacao_allowlisted");
            } else if ("comando_midia_recuperado_parcial".equals(safeCode)) {
                VoiceDiagnosticJournal.setPhase(activity, "acao_midia", "callback_midia_allowlisted");
            }
        }
        VoiceDiagnosticJournal.record(activity, safeStage, safeCode,
                "Evento de etapa recebido pela interface JARVIS; sem conteúdo de fala.");
    }

    /** Opens Android's file picker so JARVIS can transcribe a user-selected media file locally. */
    @JavascriptInterface
    public void transcreverMidia() {
        main.post(activity::abrirSeletorDeMidiaParaTranscricao);
    }

    void transcreverArquivoSelecionado(Uri uri) {
        if (uri == null) return;
        mediaTranscriber.transcribe(uri);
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
            VoiceDiagnosticJournal.record(activity, "verificacao_acessibilidade", ativo ? "ativa_e_conectada" : "indisponivel",
                    "Verificação anterior à abertura de app permitido.");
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

    @JavascriptInterface
    public void selecionarContatoWhatsApp(String contato, String requestId) {
        String nome = contato == null ? "" : contato.trim();
        String id = requestId == null ? "" : requestId.trim();
        if (nome.isEmpty() || nome.length() > 120 || !idValido(id)) return;
        if (!JarvisAccessibilityService.selecionarContatoWhatsApp(nome, id)) {
            emitirInteracao(id, "selecionar-contato", false, "Não consegui acessar a conversa do WhatsApp; não selecionei nenhum contato.", nome, "");
        }
    }

    @JavascriptInterface
    public void prepararMensagemWhatsApp(String texto, String requestId) {
        String mensagem = texto == null ? "" : texto.trim();
        String id = requestId == null ? "" : requestId.trim();
        if (mensagem.isEmpty() || mensagem.length() > 1500 || !idValido(id)) return;
        if (!JarvisAccessibilityService.prepararMensagemWhatsApp(mensagem, id)) {
            emitirInteracao(id, "preparar-mensagem", false, "Não consegui preparar o rascunho; nada foi enviado.", "", mensagem);
        }
    }

    @JavascriptInterface
    public void confirmarEnvioWhatsApp(String requestId) {
        String id = requestId == null ? "" : requestId.trim();
        if (!idValido(id)) return;
        if (!JarvisAccessibilityService.confirmarEnvioWhatsApp(id)) {
            emitirInteracao(id, "enviar-mensagem", false, "O WhatsApp não confirmou o envio; não tentarei clicar em outro controle.", "", "");
        }
    }

    @JavascriptInterface
    public void cancelarEnvioWhatsApp(String requestId) {
        JarvisAccessibilityService.cancelarEnvioWhatsApp();
    }

    @JavascriptInterface
    public void executarComandoMedia(String texto, String requestId) {
        String comando = texto == null ? "" : texto.trim();
        String id = requestId == null ? "" : requestId.trim();
        if (comando.isEmpty() || comando.length() > 500 || !idValido(id)) return;
        if (!JarvisAccessibilityService.acessibilidadeDisponivel(activity)) {
            emitirInteracao(id, "comando-midia", false,
                    "A Acessibilidade do JARVIS está desligada ou desconectada. Nada foi executado. Ative JARVIS em Configurações → Acessibilidade e volte ao app para tentar novamente.", "", "");
            return;
        }
        if (!JarvisAccessibilityService.executarComandoMedia(comando, id)) {
            emitirInteracao(id, "comando-midia", false, "Não consegui controlar o app de mídia nesta tela; não iniciei nenhum conteúdo.", "", "");
        }
    }

    /** Deliver explicitly shared text to the chat as an unsent draft, never as a command. */
    public void compartilharPagina(String texto) {
        String conteudo = texto == null ? "" : texto.trim();
        if (conteudo.isEmpty() || conteudo.length() > 12000) return;
        main.post(() -> {
            synchronized (this) { compartilhamentoPendente = conteudo; }
            // Keep the one-shot RAM fallback until ChatPanel consumes it. Do not
            // queue a duplicate native event while the WebView is still loading.
            if (!webPageReady || !activityResumed || webView == null) return;
            JSONObject event = new JSONObject();
            put(event, "tipo", "compartilhamento-pagina");
            put(event, "texto", conteudo);
            dispatchToWebView(event);
        });
    }

    /** One-shot, RAM-only fallback for when the chat component was not mounted yet. */
    @JavascriptInterface
    public String consumirCompartilhamentoPendente() {
        synchronized (this) {
            String conteudo = compartilhamentoPendente;
            compartilhamentoPendente = null;
            return conteudo == null ? "" : conteudo;
        }
    }

    @JavascriptInterface
    public void encerrarConversaApp() {
        JarvisAccessibilityService.pararConversa();
        JarvisListeningService.stopFromUser(activity, "chat_end");
    }

    private boolean idValido(String id) {
        return id != null && !id.isEmpty() && id.length() <= 100;
    }

    static void iniciarInteracaoMedia(String requestId, String mensagem) {
        NativeVoiceBridge bridge = atual;
        if (bridge == null || requestId == null || requestId.trim().isEmpty()) return;
        JSONObject event = new JSONObject();
        bridge.put(event, "tipo", "interacao-app-iniciada");
        bridge.put(event, "requestId", requestId);
        bridge.put(event, "acao", "comando-midia");
        bridge.put(event, "mensagem", mensagem == null ? "Entendido, senhor. Vou procurar isso agora." : mensagem);
        bridge.emit(event);
    }

    static void emitirInteracao(String requestId, String acao, boolean ok, String mensagem, String contato, String texto) {
        emitirInteracao(requestId, acao, ok, null, mensagem, contato, texto);
    }

    /**
     * 0.105.90 — `confirmado` diz se a reprodução foi realmente confirmada.
     * Sucesso com confirmação fica em silêncio no chat; sucesso sem confirmação
     * ainda fala uma frase curta, porque o JARVIS não pode fingir que tocou.
     */
    static void emitirInteracao(String requestId, String acao, boolean ok, Boolean confirmado,
                                String mensagem, String contato, String texto) {
        NativeVoiceBridge bridge = atual;
        if (bridge == null) return;
        String eventKey = (requestId == null ? "" : requestId) + ":" + (acao == null ? "" : acao);
        synchronized (INTERACTION_EVENTS_SENT) {
            if (!INTERACTION_EVENTS_SENT.add(eventKey)) return;
            while (INTERACTION_EVENTS_SENT.size() > 256) {
                String oldest = INTERACTION_EVENTS_SENT.iterator().next();
                INTERACTION_EVENTS_SENT.remove(oldest);
            }
        }
        String codigoAcao = ok ? "acao_reportada_como_sucesso" : "acao_reportada_como_falha";
        VoiceDiagnosticJournal.record(bridge.activity, "acao_app", codigoAcao,
                ok ? "A camada de Acessibilidade reportou sucesso; conteúdo/contato omitido." : "A camada de Acessibilidade reportou falha; conteúdo/contato omitido.");
        JSONObject event = new JSONObject();
        bridge.put(event, "tipo", "interacao-app");
        bridge.put(event, "requestId", requestId);
        bridge.put(event, "acao", acao);
        bridge.put(event, "ok", ok);
        bridge.put(event, "mensagem", mensagem);
        bridge.put(event, "contato", contato);
        bridge.put(event, "texto", texto);
        if (confirmado != null) bridge.put(event, "confirmado", confirmado.booleanValue());
        bridge.emit(event);
    }

    static void emitirConversaEncerrada(String mensagem) {
        NativeVoiceBridge bridge = atual;
        if (bridge == null) return;
        JSONObject event = new JSONObject();
        bridge.put(event, "tipo", "conversa-encerrada");
        bridge.put(event, "mensagem", mensagem);
        bridge.emit(event);
    }

    private void abrirAppAndroidNaUi(String app, String requestId) {
        VoiceDiagnosticJournal.setPhase(activity, "abertura_app", "pedido_de_abertura_confirmado");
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

        // Abrir um app permitido após a confirmação não depende da Acessibilidade.
        // O serviço só será necessário depois, se a pessoa pedir controle de tela.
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
            VoiceDiagnosticJournal.record(activity, "abertura_app", "pacote_nao_encontrado", "O app solicitado não retornou uma intent de lançamento.");
            emitResultadoApp(requestId, app, "nao-encontrado", "Não encontrei " + nome + " instalado; nada foi aberto.", "");
            return;
        }
        launch.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
        boolean backgroundMicReady = JarvisListeningService.startConversation(activity, nome);
        VoiceDiagnosticJournal.record(activity, "pos_abertura", backgroundMicReady ? "servico_conversa_solicitado" : "servico_conversa_nao_iniciado",
                "Resultado do pedido ao serviço foreground de conversa, antes de iniciar o app.");
        try {
            activity.startActivity(launch);
            VoiceDiagnosticJournal.record(activity, "abertura_app", "intent_iniciada", "Android recebeu startActivity para o app confirmado.");
            VoiceDiagnosticJournal.setPhase(activity, "pos_abertura", "start_activity_retornou");
            boolean accessibilitySessionRequested = JarvisAccessibilityService.iniciarConversa(app, packageId);
            VoiceDiagnosticJournal.record(activity, "acessibilidade", accessibilitySessionRequested ? "sessao_solicitada" : "sessao_nao_iniciada",
                    "Resultado do pedido de sessão de Acessibilidade após a abertura do app.");
            emitResultadoApp(requestId, app, "aberto", "App aberto após a confirmação.", packageId, backgroundMicReady, accessibilitySessionRequested);
        } catch (RuntimeException error) {
            JarvisListeningService.stopFromUser(activity, "app_open_failed");
            JarvisAccessibilityService.pararConversa();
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
        emitResultadoApp(requestId, app, result, message, packageId, false);
    }

    private void emitResultadoApp(String requestId, String app, String result, String message, String packageId, boolean conversaSolicitada) {
        emitResultadoApp(requestId, app, result, message, packageId, conversaSolicitada, false);
    }

    private void emitResultadoApp(String requestId, String app, String result, String message, String packageId, boolean conversaSolicitada, boolean controleTelaSolicitado) {
        VoiceDiagnosticJournal.record(activity, "abertura_app", result == null ? "resultado_indefinido" : result,
                "Resultado da intent de abertura; app=" + (app == null ? "não informado" : app)
                        + "; serviço de conversa=" + conversaSolicitada
                        + "; sessão de Acessibilidade solicitada=" + controleTelaSolicitado + ".");
        JSONObject event = new JSONObject();
        put(event, "tipo", "acao-app");
        put(event, "requestId", requestId);
        put(event, "app", app);
        put(event, "resultado", result);
        put(event, "mensagem", message);
        put(event, "packageId", packageId);
        put(event, "conversaSolicitada", conversaSolicitada);
        put(event, "controleTelaSolicitado", controleTelaSolicitado);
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
            JarvisListeningService.resumeAfterAssistantSpeech(activity);
            emitTts("erro", "native-tts-unavailable", "A voz nativa offline não está pronta; nenhuma fala foi enviada.");
            return;
        }
        long generation = ++ttsGeneration;
        engine.stop();
        JarvisListeningService.pauseForAssistantSpeech(activity);
        engine.setSpeechRate(rate);
        engine.setOnUtteranceProgressListener(new UtteranceProgressListener() {
            @Override public void onStart(String utteranceId) {
                if (generation == ttsGeneration) emitTts("iniciada", "", "");
            }
            @Override public void onDone(String utteranceId) {
                if (generation != ttsGeneration) return;
                if (utteranceId.endsWith("-last")) {
                    JarvisListeningService.resumeAfterAssistantSpeech(activity);
                    emitTts("concluida", "", "");
                }
            }
            @Override public void onError(String utteranceId) {
                if (generation != ttsGeneration) return;
                JarvisListeningService.resumeAfterAssistantSpeech(activity);
                emitTts("erro", "native-tts-failed", "O mecanismo de voz do Android encerrou a fala com erro.");
            }
        });
        ArrayList<String> chunks = splitForTts(text, 3000);
        for (int i = 0; i < chunks.size(); i++) {
            String suffix = i == chunks.size() - 1 ? "-last" : "-" + i;
            int result = engine.speak(chunks.get(i), i == 0 ? TextToSpeech.QUEUE_FLUSH : TextToSpeech.QUEUE_ADD,
                    null, "jarvis-native-tts" + suffix);
            if (result != TextToSpeech.SUCCESS) {
                JarvisListeningService.resumeAfterAssistantSpeech(activity);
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
        if (serviceManaged) {
            // Detaching this WebView must not cancel a foreground-owned conversation.
            JarvisListeningService.cancelRecognition(activity);
            active = false;
            return;
        }
        if (active || recorder != null || recognizer != null || inputPipe != null || outputPipe != null || pipeOutput != null) {
            release(true);
        }
    }

    private void iniciarNaUi(String idioma) {
        if (drainPendingServiceEvents()) return;
        if (active) {
            emitError("busy", "O reconhecimento de voz nativo já está ativo.");
            return;
        }
        language = idioma == null || idioma.trim().isEmpty() ? "pt-BR" : idioma.trim();
        if (Build.VERSION.SDK_INT < 33) {
            emitError("android-version", "A entrada explícita pelo microfone local exige Android 13 ou superior nesta prévia.");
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
        iniciarNoServicoForeground(language);
    }

    private void iniciarNoServicoForeground(String languageToStart) {
        language = languageToStart;
        active = true;
        serviceManaged = true;
        if (!JarvisListeningService.startRecognition(activity, languageToStart)) {
            active = false;
            serviceManaged = false;
            emitError("foreground-recognizer-start-failed", JarvisListeningService.diagnostics(activity));
        }
    }

    void resultadoDaPermissaoDeAudio(boolean permitido) {
        if (pendingLanguage == null) return;
        String languageToStart = pendingLanguage;
        pendingLanguage = null;
        if (!permitido) {
            emitError("microphone-permission-denied", "A permissão de microfone foi negada; o JARVIS não abriu a captura.");
            return;
        }
        iniciarNoServicoForeground(languageToStart);
    }

    private void startCapture() {
        if (!disponivel()) {
            emitError("offline-recognizer-unavailable", "O serviço de reconhecimento local deixou de estar disponível.");
            return;
        }
        // startCapture só é chamado depois de RECORD_AUDIO estar concedida,
        // seja antes ou depois do diálogo de permissão do Android.
        emitStatus("Permissão concedida; abrindo a entrada CAMCORDER e o reconhecedor offline.");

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
            main.postDelayed(captureTimeout, CAPTURE_LIMIT_MS);
        } catch (Exception erro) {
            String mensagem = erro.getMessage();
            fail("microphone-start-failed", mensagem == null || mensagem.trim().isEmpty()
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
                if (pumpingAudio) main.post(() -> fail("microphone-read-failed", "A leitura PCM da entrada CAMCORDER foi interrompida."));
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
                long now = System.currentTimeMillis();
                if (now - lastLevelEvent >= 250) {
                    lastLevelEvent = now;
                    emitLevel(peak);
                }
            } else if (count < 0 && pumpingAudio) {
                main.post(() -> fail("microphone-read-failed", "O Android parou de fornecer amostras da entrada CAMCORDER."));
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
                    "O reconhecedor offline não retornou texto desta tentativa; nenhuma ordem foi executada."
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
        boolean hasResources = recorder != null || recognizer != null || inputPipe != null || outputPipe != null || pipeOutput != null;
        if (!active && !hasResources) return;
        release(true);
        // Notify JavaScript only once and only after the previous session is released.
        emitError(code, message);
    }

    private void release(boolean cancelRecognizer) {
        active = false;
        pumpingAudio = false;
        main.removeCallbacks(captureTimeout);
        main.removeCallbacks(resultTimeout);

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
        put(evento, "nivel", peak);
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
        if (detail == null) return;
        if (!detail.has("entregaId")) put(detail, "entregaId", NEXT_EVENT_ID.incrementAndGet());
        String type = detail.optString("tipo", "evento");
        if (!"nivel".equals(type) && !"parcial".equals(type)) {
            VoiceDiagnosticJournal.record(activity, "webview", (activity.isFinishing() || activity.isDestroyed() || !webPageReady)
                            ? "enfileirado_" + type : "despacho_iniciado_" + type,
                    "Estado do despacho Android para WebView; conteúdo de fala omitido.");
        }
        if (activity.isFinishing() || activity.isDestroyed() || !webPageReady) {
            enfileirarEventoDeServico(detail);
            return;
        }
        // Keep a RAM-only fallback while the external app owns foreground focus.
        // The WebView still receives the event immediately; deliveryId lets JS
        // ignore a replay if the first dispatch was already processed.
        if (!activityResumed) enfileirarEventoDeServico(detail);
        dispatchToWebView(detail);
    }

    private void dispatchToWebView(JSONObject detail) {
        if (activity.isFinishing() || activity.isDestroyed() || webView == null) return;
        String json = detail.toString();
        String script = "window.dispatchEvent(new CustomEvent('jarvis-native-voice',{detail:JSON.parse(" + JSONObject.quote(json) + ")}));";
        activity.runOnUiThread(() -> {
            if (webPageReady && !activity.isFinishing() && !activity.isDestroyed() && webView != null) {
                webView.evaluateJavascript(script, null);
            } else {
                enfileirarEventoDeServico(detail);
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
                return "O serviço offline não conseguiu ler o áudio PCM do microfone local.";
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
                return "Nenhuma fala foi reconhecida pelo serviço offline; a captura continuará aberta para a próxima ordem.";
            case SpeechRecognizer.ERROR_SPEECH_TIMEOUT:
                return "O reconhecedor offline não detectou uma frase antes do tempo limite.";
            case SpeechRecognizer.ERROR_RECOGNIZER_BUSY:
                return "O serviço offline do aparelho já está ocupado.";
            default:
                return "Falha no reconhecimento local (código " + error + "). Nenhum áudio foi enviado para a nuvem pelo JARVIS.";
        }
    }

    void destruir() {
        if (atual == this) atual = null;
        Runnable cleanup = () -> {
            ttsGeneration++;
            JarvisListeningService.resumeAfterAssistantSpeech(activity);
            pendingLanguage = null;
            mediaTranscriber.destroy();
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
