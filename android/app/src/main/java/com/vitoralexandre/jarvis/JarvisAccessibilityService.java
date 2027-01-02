package com.vitoralexandre.jarvis;

import android.Manifest;
import android.accessibilityservice.AccessibilityService;
import android.accessibilityservice.AccessibilityServiceInfo;
import android.accessibilityservice.GestureDescription;
import android.app.ActivityManager;
import android.app.admin.DevicePolicyManager;
import android.content.ComponentName;
import android.content.Context;
import android.content.Intent;
import android.content.IntentFilter;
import android.content.pm.ApplicationInfo;
import android.content.pm.PackageInfo;
import android.content.pm.PackageManager;
import android.media.AudioManager;
import android.net.Uri;
import android.content.SharedPreferences;
import android.graphics.Bitmap;
import android.graphics.ColorSpace;
import android.graphics.Path;
import android.graphics.Rect;
import android.hardware.HardwareBuffer;
import android.os.BatteryManager;
import android.os.Build;
import android.os.Bundle;
import android.os.Environment;
import android.os.Handler;
import android.os.Looper;
import android.os.PowerManager;
import android.os.StatFs;
import android.os.SystemClock;
import android.speech.RecognitionListener;
import android.speech.RecognizerIntent;
import android.speech.SpeechRecognizer;
import android.util.AtomicFile;
import android.speech.tts.TextToSpeech;
import android.speech.tts.UtteranceProgressListener;
import android.speech.tts.Voice;
import android.view.Display;
import android.view.WindowManager;
import android.view.accessibility.AccessibilityManager;
import android.view.accessibility.AccessibilityEvent;
import android.view.accessibility.AccessibilityNodeInfo;
import android.view.accessibility.AccessibilityWindowInfo;
import android.webkit.CookieManager;
import android.widget.Toast;

import org.json.JSONArray;
import org.json.JSONException;
import org.json.JSONObject;

import java.io.ByteArrayOutputStream;
import java.io.File;
import java.io.FileOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.HttpURLConnection;
import java.net.URI;
import java.net.URL;
import java.nio.charset.StandardCharsets;
import java.text.Normalizer;
import java.util.ArrayList;
import java.util.Collections;
import java.util.LinkedHashMap;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.Set;
import java.util.UUID;
import java.util.regex.Matcher;
import java.util.regex.Pattern;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.atomic.AtomicLong;
import java.util.function.Consumer;

import com.google.mlkit.vision.common.InputImage;
import com.google.mlkit.vision.text.Text;
import com.google.mlkit.vision.text.TextRecognition;
import com.google.mlkit.vision.text.TextRecognizer;
import com.google.mlkit.vision.text.latin.TextRecognizerOptions;

/**
 * Sessão explícita de leitura e ações acessíveis do JARVIS.
 *
 * A árvore só é consultada por solicitação do usuário. A automação Google pode
 * capturar uma tela pontual em memória para OCR local; a imagem nunca é gravada
 * nem enviada à rede. Não há captura contínua nem leitura em segundo plano. O histórico fica temporário no
 * aparelho; somente uma gravação confirmada é enviada ao servidor JARVIS local
 * para a pasta sincronizada do Drive. O texto nunca é enviado a uma IA.
 */
public final class JarvisAccessibilityService extends AccessibilityService {
    private static final long DURACAO_SESSAO_MS = 5 * 60 * 1000L;
    private static final long VALIDADE_CONFIRMACAO_MS = 90 * 1000L;
    private static final long INTERVALO_HISTORICO_MS = 520L;
    private static final long LIMITE_COMANDO_VOZ_MS = 15000L;
    private static final int MAX_NOS = 600;
    private static final int MAX_NOS_TITULO = 400;
    /**
     * 0.105.92 — a tela de resultados do ReVanced tem muito mais nós que a busca;
     * com 600 nós a varredura terminava antes dos cards (relatório de 04:40:
     * “resultados_visiveis_0” treze vezes numa tela cheia de resultados).
     */
    private static final int MAX_NOS_RESULTADOS = 4000;
    /**
     * 0.105.94 — quantas vezes o fluxo pode descer de contêiner (álbum/playlist/
     * trilha) antes de desistir. Duas descidas cobrem resultado → trilha → faixa
     * sem transformar o comando numa navegação sem fim.
     */
    private static final int MAX_DESCIDAS_CONTEINER = 2;
    private static final int MAX_PROFUNDIDADE_RESULTADOS = 60;
    private static final int MAX_TENTATIVAS_LISTA_MIDIA = 10;
    private static final int MAX_TENTATIVAS_CONFIRMACAO_RESULTADO = 6;
    private static final int INTERVALO_CONFIRMACAO_RESULTADO_MS = 650;
    private static final int MAX_TEXTO_TELA = 12000;
    private static final int MAX_HISTORICO_PAGINAS = 80;
    private static final int MAX_HISTORICO_CARACTERES = 20000;
    private static final int MAX_LINHAS_TELA = 160;
    private static final int MAX_RESPOSTA_REDE_BYTES = 16 * 1024;
    private static final long DIAS_PARA_REVISAO = 30L;
    private static final String EXTRA_PREFERIR_OFFLINE = "android.speech.extra.PREFER_OFFLINE";
    private static final String PREFS = "jarvis-android";
    private static final String CHAVE_DESATIVADO_POR_FINANCEIRO = "accessibility_auto_disabled_finance";
    private static final String CHAVE_NOME_APP_FINANCEIRO = "accessibility_auto_disabled_finance_name";
    private static final String MEDIA_CHOICE_UTTERANCE_PREFIX = "jarvis-media-choice-";
    /** Marca a última conversa de mídia do YouTube para retomá-la se a pessoa voltar ao app. */
    private static final String CHAVE_MIDIA_YOUTUBE_EM = "media_youtube_conversation_at";
    private static final long JANELA_RETOMADA_MIDIA_MS = 30 * 60 * 1000L;
    /** Quantas vezes saímos da tela do player para reabrir a busca, sem coordenadas. */
    private static final int MAX_VOLTAS_DO_PLAYER_PARA_BUSCA = 2;
    private static final Pattern GOOGLE_PROJECT_ID_VISIBLE = Pattern.compile(
            "(?i)(?:[?&]project=|(?:project|projeto)\\s*id\\s*[:\\n ]+)([a-z][a-z0-9-]{4,28}[a-z0-9])");
    private static final int GOOGLE_MAX_NOS_AUTOMACAO = 3000;
    private static final int GOOGLE_MAX_TENTATIVAS_CAMPO = 10;
    private static final int GOOGLE_MAX_TENTATIVAS_BOTAO = 15;
    private static final int GOOGLE_MAX_TENTATIVAS_OCR = 2;
    private static final long GOOGLE_DIAGNOSTICS_RETENTION_MS = TimeUnit.HOURS.toMillis(24);
    private static final String GOOGLE_DIAGNOSTICS_FILENAME = "google-project-diagnostics.json";

    private static volatile JarvisAccessibilityService instancia;
    private static final LinkedHashSet<String> MEDIA_REQUESTS_ACCEPTED = new LinkedHashSet<>();

    private final Handler principal = new Handler(Looper.getMainLooper());
    private volatile String googleProjectStatus = "idle";
    private volatile String googleProjectMessage = "";
    private volatile String googleProjectId = "";
    private String googleProjectName = "";
    private long googleProjectDeadline;
    private boolean googleProjectCreateClicked;
    private boolean googleProjectNameFilled;
    private volatile boolean googleProjectCancelRequested;
    private final GoogleProjectDiagnostics googleProjectDiagnostics = new GoogleProjectDiagnostics();
    private final Object googleProjectSessionLock = new Object();
    private final AtomicLong googleProjectSessionCounter = new AtomicLong();
    private volatile long googleProjectCurrentSession;
    private volatile long googleProjectCancelledSession;
    private int googleProjectSetTextAttempts;
    private int googleProjectCampoTentativas;
    private int googleProjectBotaoTentativas;
    private int googleProjectOcrAttempts;
    private boolean googleProjectOcrInFlight;
    private boolean googleProjectOcrTappedField;
    private boolean googleProjectOcrSawField;
    private Rect googleProjectOcrFieldBounds;
    private TextRecognizer googleProjectTextRecognizer;
    private Runnable googleProjectScheduledTick;
    private Runnable googleProjectDiagnosticsExpiry;
    private long googleProjectDiagnosticsLastPersistedAtMs;
    private long googleProjectDiagnosticsSessionStartedAtUtcMs;
    private boolean googleProjectDiagnosticsExpired;
    private String googleProjectDiagnosticsLastFingerprint = "";
    private boolean reconhecendo;
    private final Runnable encerrarPorTempo = () -> encerrarSessaoNaUi("Sessão encerrada após cinco minutos.");
    private final Runnable conferirAppEmFoco = this::conferirAppAlvo;
    private final Runnable detectarAppFinanceiro = this::desativarSeAppFinanceiroEmFoco;
    private final Runnable lerProximaPagina = this::lerProximaPaginaDoHistorico;
    private final Runnable limiteComandoVoz = () -> {
        if (reconhecendo) {
            pararReconhecimento();
            definirEstado("O comando de voz atingiu o limite de 15 segundos; nada foi executado.");
        }
    };

    private volatile boolean sessaoAtiva;
    private volatile boolean modoConversa;
    private String appDaConversa;
    private String contatoSelecionado;
    private String pedidoMediaId;
    private String resultadoMedia;
    private String consultaMediaAtual;
    private long consultaMediaAtualizadaEm;
    private int indiceResultadoMediaAtual = -1;
    /** 0.105.94 — contador de descidas em contêiner nesta busca. */
    private int nivelConteinerMedia = 0;
    private boolean midiaAtivaAntesDoClique = false;
    private String consultaMediaAguardandoEscolha;
    private List<String> assinaturasResultadosAguardandoEscolha = new ArrayList<>();
    private long escolhaResultadoExpiraEm;
    private boolean envioAcionadoComSucesso;
    private long sessaoAte;
    private String pacoteAlvo;
    private String nomeAppAlvo;
    private String ultimoPacoteDeJanela;
    private boolean youtubeReVancedConfirmado;
    private String pacoteDesinstalacaoPendente;
    private String nomeDesinstalacaoPendente;
    private long desinstalacaoPendenteAte;
    private String cabecalhoHistorico;
    private boolean lendoHistorico;
    private int paginasLidas;
    private int caracteresLidos;
    private int paginasSemNovasLinhas;
    private int paginasTranscricaoConcluida;
    private boolean transcricaoTruncada;
    private String transcricaoTemporaria;
    private String tituloTranscricao;
    private String aplicativoTranscricao;
    private String idGravacaoPendente;
    private final Set<String> assinaturasHistorico = new LinkedHashSet<>();
    private final List<List<String>> paginasHistorico = new ArrayList<>();
    private final ExecutorService executorMemoria = Executors.newSingleThreadExecutor();

    private TextToSpeech leitor;
    private boolean leitorPronto;
    private String mediaChoiceUtteranceId;
    private SpeechRecognizer reconhecedor;
    private PendingSend envioPendente;
    private PendingDraft rascunhoPendente;

    private static final class PendingSend {
        final String pacote;
        final String rotuloBotao;
        final String cabecalho;
        final String texto;
        final long expiraEm;

        PendingSend(String pacote, String rotuloBotao, String cabecalho, String texto) {
            this.pacote = pacote;
            this.rotuloBotao = rotuloBotao;
            this.cabecalho = cabecalho;
            this.texto = texto;
            this.expiraEm = SystemClock.elapsedRealtime() + VALIDADE_CONFIRMACAO_MS;
        }
    }

    private static final class PendingDraft {
        final String pacote;
        final String cabecalho;
        final String texto;
        final long expiraEm;

        PendingDraft(String pacote, String cabecalho, String texto) {
            this.pacote = pacote;
            this.cabecalho = cabecalho;
            this.texto = texto;
            this.expiraEm = SystemClock.elapsedRealtime() + VALIDADE_CONFIRMACAO_MS;
        }
    }

    private static final class ClickLabel {
        final String texto;
        int quantidade = 1;

        ClickLabel(String texto) {
            this.texto = texto;
        }
    }

    @Override
    protected void onServiceConnected() {
        super.onServiceConnected();
        JarvisCrashGuard.install(this);
        instancia = this;
        VoiceDiagnosticJournal.record(this, "acessibilidade", "servico_conectado",
                "Android chamou onServiceConnected para o serviço JARVIS.");
        prepararExpiracaoDiagnosticoGoogle();

        AccessibilityServiceInfo info = getServiceInfo();
        if (info != null) {
            info.eventTypes = AccessibilityEvent.TYPE_WINDOW_STATE_CHANGED
                    | AccessibilityEvent.TYPE_WINDOW_CONTENT_CHANGED
                    | AccessibilityEvent.TYPE_WINDOWS_CHANGED;
            info.feedbackType = AccessibilityServiceInfo.FEEDBACK_GENERIC;
            info.notificationTimeout = 180;
            info.flags |= AccessibilityServiceInfo.FLAG_RETRIEVE_INTERACTIVE_WINDOWS;
            setServiceInfo(info);
        }

        leitor = new TextToSpeech(this, resultado -> {
            leitorPronto = resultado == TextToSpeech.SUCCESS && configurarLeitorOffline();
            if (leitor != null) leitor.setOnUtteranceProgressListener(new UtteranceProgressListener() {
                @Override public void onStart(String utteranceId) { }

                @Override public void onDone(String utteranceId) {
                    finalizarAnuncioEscolhaMedia(utteranceId, true);
                }

                @Override public void onError(String utteranceId) {
                    finalizarAnuncioEscolhaMedia(utteranceId, false);
                }

                @Override public void onStop(String utteranceId, boolean interrupted) {
                    finalizarAnuncioEscolhaMedia(utteranceId, false);
                }
            });
        });
    }

    @Override
    public void onAccessibilityEvent(AccessibilityEvent evento) {
        if (evento == null) return;
        int tipo = evento.getEventType();
        if (tipo == AccessibilityEvent.TYPE_WINDOW_STATE_CHANGED || tipo == AccessibilityEvent.TYPE_WINDOWS_CHANGED) {
            CharSequence pacoteEvento = evento.getPackageName();
            ultimoPacoteDeJanela = pacoteEvento == null ? null : pacoteEvento.toString();
            principal.removeCallbacks(detectarAppFinanceiro);
            principal.postDelayed(detectarAppFinanceiro, 300L);
        }
        if (googleProjectAutomationActive()
                && (tipo == AccessibilityEvent.TYPE_WINDOW_STATE_CHANGED
                || tipo == AccessibilityEvent.TYPE_WINDOWS_CHANGED
                || tipo == AccessibilityEvent.TYPE_WINDOW_CONTENT_CHANGED)) {
            agendarAcompanhamentoProjetoGoogle(googleProjectCurrentSession, 350L);
        }
        if (!estaAtiva()) return;
        if (tipo == AccessibilityEvent.TYPE_WINDOW_STATE_CHANGED
                || tipo == AccessibilityEvent.TYPE_WINDOWS_CHANGED
                || (tipo == AccessibilityEvent.TYPE_WINDOW_CONTENT_CHANGED && cabecalhoHistorico != null)) {
            principal.removeCallbacks(conferirAppEmFoco);
            principal.postDelayed(conferirAppEmFoco, 220L);
        }
        // Mudanças de conteúdo não são copiadas nem guardadas em segundo plano.
        // O texto só é lido em resposta a um toque ou comando do usuário.
    }

    private void desativarSeAppFinanceiroEmFoco() {
        String pacote = pacoteEmPrimeiroPlano();
        if (pacote == null || pacote.isEmpty()) pacote = ultimoPacoteDeJanela;
        if (pacote == null || pacote.isEmpty() || getPackageName().equals(pacote)) return;
        String nome = appFinanceiroDetectado(pacote);
        if (nome == null) return;

        getSharedPreferences(PREFS, MODE_PRIVATE).edit()
                .putBoolean(CHAVE_DESATIVADO_POR_FINANCEIRO, true)
                .putString(CHAVE_NOME_APP_FINANCEIRO, nome)
                .apply();
        // Android permite ao próprio serviço pedir para ser desligado, mas não
        // permite reativá-lo depois sem uma ação explícita do usuário.
        boolean eraConversa = modoConversa;
        encerrarSessaoNaUi(null);
        if (eraConversa) {
            String motivo = "A conversa por voz foi encerrada ao abrir um app financeiro; nenhum texto foi enviado.";
            NativeVoiceBridge.emitirConversaEncerrada(motivo);
            JarvisListeningService.stopFromUser(this, "protected_app_policy");
        }
        JarvisBackendService.parar(this);
        disableSelf();
    }

    private String appFinanceiroDetectado(String pacote) {
        try {
            ApplicationInfo info = getPackageManager().getApplicationInfo(pacote, 0);
            CharSequence rotulo = getPackageManager().getApplicationLabel(info);
            String nome = rotulo == null ? pacote : rotulo.toString();
            String identificacao = normalizar(nome) + " " + normalizar(pacote);
            String[] termosFinanceiros = {
                    "banco", "bank", "banking", "finance", "financial", "financeiro", "financas",
                    "carteira", "wallet", "pix", "nubank", "itau", "bradesco", "santander",
                    "sicoob", "sicredi", "pagbank", "picpay", "mercado pago", "mercadopago",
                    "caixa", "banco do brasil", "c6 bank", "neon", "paypal", "google pay",
                    "google wallet", "samsung pay", "samsung wallet", "revolut", "wise"
            };
            for (String termo : termosFinanceiros) {
                if ((" " + identificacao + " ").contains(" " + termo + " ")) return nome;
            }
        } catch (PackageManager.NameNotFoundException ignorado) {
            // Se o app não puder ser identificado, não desligamos o serviço.
        } catch (RuntimeException ignorado) {
            // Falha na classificação nunca deve interromper uma sessão por engano.
        }
        return null;
    }

    @Override
    public void onInterrupt() {
        principal.post(() -> encerrarSessaoNaUi("O Android interrompeu o Serviço de Acessibilidade; a sessão foi limpa."));
    }

    @Override
    public void onDestroy() {
        VoiceDiagnosticJournal.record(this, "acessibilidade", "servico_desconectado",
                "Android chamou onDestroy para o serviço JARVIS.");
        synchronized (googleProjectSessionLock) {
            if (googleProjectCurrentSession > 0) {
                googleProjectCancelledSession = googleProjectCurrentSession;
                googleProjectCancelRequested = true;
            }
        }
        principal.removeCallbacksAndMessages(null);
        if (googleProjectAutomationActive()) {
            googleProjectStatus = "unavailable";
            googleProjectMessage = "A Acessibilidade do JARVIS foi desconectada antes de confirmar o Project ID.";
        }
        encerrarSessaoNaUi("Serviço desconectado.");
        if (leitor != null) {
            leitor.stop();
            leitor.shutdown();
            leitor = null;
        }
        if (googleProjectTextRecognizer != null) {
            googleProjectTextRecognizer.close();
            googleProjectTextRecognizer = null;
        }
        executorMemoria.shutdownNow();
        if (instancia == this) instancia = null;
        super.onDestroy();
    }

    public static boolean servicoConectado() {
        return instancia != null;
    }

    /** Accessibility is actionable only when Android lists the component and its service instance is connected. */
    public static boolean acessibilidadeDisponivel(Context context) {
        if (context == null || instancia == null) return false;
        AccessibilityManager manager = (AccessibilityManager) context.getSystemService(Context.ACCESSIBILITY_SERVICE);
        if (manager == null) return false;
        ComponentName esperado = new ComponentName(context, JarvisAccessibilityService.class);
        List<AccessibilityServiceInfo> habilitados = manager.getEnabledAccessibilityServiceList(
                AccessibilityServiceInfo.FEEDBACK_ALL_MASK);
        for (AccessibilityServiceInfo info : habilitados) {
            if (info.getResolveInfo() == null || info.getResolveInfo().serviceInfo == null) continue;
            ComponentName atual = new ComponentName(
                    info.getResolveInfo().serviceInfo.packageName,
                    info.getResolveInfo().serviceInfo.name);
            if (esperado.equals(atual)) return true;
        }
        return false;
    }

    public static boolean sessaoEstaAtiva() {
        JarvisAccessibilityService atual = instancia;
        return atual != null && atual.estaAtiva();
    }

    public static boolean iniciarSessao() {
        JarvisAccessibilityService atual = instancia;
        if (atual == null) return false;
        atual.principal.post(atual::iniciarSessaoNaUi);
        return true;
    }

    public static void pararSessao() {
        JarvisAccessibilityService atual = instancia;
        if (atual != null) atual.principal.post(() -> atual.encerrarSessaoNaUi("Sessão parada a pedido do usuário."));
    }

    public static void pararConversa() { pararSessao(); }

    /**
     * 0.105.90 — a conversa de mídia do YouTube sobrevive a uma passada pelo app
     * do JARVIS. Antes, abrir o chat trocava o alvo da escuta para “JARVIS” e os
     * pedidos seguintes no ReVanced deixavam de ser reconhecidos como mídia.
     */
    static boolean conversaDeMidiaYouTubeAtiva() {
        JarvisAccessibilityService servico = instancia;
        if (servico == null) return false;
        try {
            return servico.modoConversa && "youtube".equals(servico.appDaConversa)
                    && servico.estaAtiva() && servico.pacoteAlvo != null
                    && servico.pacoteAlvo.equals(servico.pacoteEmPrimeiroPlano());
        } catch (Throwable erro) {
            return false;
        }
    }

    /**
     * Retoma a última conversa de mídia do YouTube quando o ReVanced está de fato
     * em primeiro plano e a conversa aconteceu há menos de 30 minutos. Só rearma
     * o alvo; nenhum toque acontece aqui.
     */
    static boolean rearmarConversaDeMidiaYouTube() {
        JarvisAccessibilityService servico = instancia;
        if (servico == null) return false;
        try {
            long ultima = servico.getSharedPreferences(PREFS, MODE_PRIVATE)
                    .getLong(CHAVE_MIDIA_YOUTUBE_EM, 0L);
            if (ultima <= 0L || System.currentTimeMillis() - ultima > JANELA_RETOMADA_MIDIA_MS) return false;
            String pacote = servico.localizarPacoteYouTubeReVanced();
            if (pacote == null || !pacote.equals(servico.pacoteEmPrimeiroPlano())) return false;
            servico.modoConversa = true;
            servico.appDaConversa = "youtube";
            servico.sessaoAtiva = true;
            servico.sessaoAte = Long.MAX_VALUE;
            servico.pacoteAlvo = pacote;
            servico.nomeAppAlvo = servico.nomeDoApp(pacote);
            servico.youtubeReVancedConfirmado = true;
            VoiceDiagnosticJournal.record(servico, "conversa", "conversa_de_midia_retomada",
                    "O YouTube ReVanced voltou ao foco e a conversa de mídia recente foi retomada sem nova abertura.");
            return true;
        } catch (Throwable erro) {
            return false;
        }
    }

    /** Opens a persistent, explicitly user-confirmed voice dialogue scoped to the launched app. */
    public static boolean iniciarConversa(String app, String pacote) {
        JarvisAccessibilityService atual = instancia;
        if (atual == null || pacote == null || pacote.trim().isEmpty()) return false;
        atual.principal.post(() -> atual.iniciarConversaNaUi(app, pacote));
        return true;
    }

    /** Starts a narrowly scoped Cloud Console project-creation assist after OAuth skill confirmation. */
    public static boolean iniciarCriacaoProjetoGoogle(String nomeProjeto) {
        JarvisAccessibilityService atual = instancia;
        if (atual == null || nomeProjeto == null) return false;
        String nome = nomeProjeto.trim();
        if (nome.length() < 4 || nome.length() > 30 || nome.contains("\n") || nome.contains("\r")) return false;
        long sessao;
        synchronized (atual.googleProjectSessionLock) {
            if (atual.googleProjectAutomationActive()) {
                atual.googleProjectDiagnostics.record(SystemClock.elapsedRealtime(),
                        GoogleProjectDiagnostics.Stage.SESSION, GoogleProjectDiagnostics.Outcome.BLOCKED_ACTIVE);
                return false;
            }
            atual.googleProjectDiagnostics.reset(SystemClock.elapsedRealtime());
            atual.resetGoogleProjectDiagnosticsRetention();
            sessao = atual.googleProjectSessionCounter.incrementAndGet();
            atual.googleProjectCurrentSession = sessao;
            atual.googleProjectCancelRequested = false;
            atual.googleProjectStatus = "starting";
            atual.googleProjectMessage = "Preparando automação assistida; login e MFA continuam sob controle do usuário.";
            boolean agendado = atual.principal.post(() -> atual.iniciarCriacaoProjetoGoogleNaUi(nome, sessao));
            if (!agendado) {
                atual.googleProjectStatus = "error";
                atual.googleProjectDiagnostics.record(SystemClock.elapsedRealtime(),
                    GoogleProjectDiagnostics.Stage.ERROR, GoogleProjectDiagnostics.Outcome.FAILED);
                atual.googleProjectMessage = "O Android não conseguiu iniciar o acompanhamento da criação.";
                atual.googleProjectDiagnostics.record(SystemClock.elapsedRealtime(),
                        GoogleProjectDiagnostics.Stage.SESSION, GoogleProjectDiagnostics.Outcome.REJECTED);
                return false;
            }
        }
        return true;
    }

    public static String estadoCriacaoProjetoGoogle() {
        JarvisAccessibilityService atual = instancia;
        JSONObject estado = new JSONObject();
        try {
            estado.put("status", atual == null ? "unavailable" : atual.googleProjectStatus);
            estado.put("message", atual == null ? "Acessibilidade do JARVIS não está conectada." : atual.googleProjectMessage);
            estado.put("project_id", atual == null ? "" : atual.googleProjectId);
            if (atual != null) atual.descartarDiagnosticoGoogleSeExpirado();
            boolean diagnosticAvailable = atual != null && !atual.googleProjectDiagnosticsExpired;
            estado.put("diagnostics", diagnosticAvailable ? atual.googleProjectDiagnostics.summary(SystemClock.elapsedRealtime()) : "");
            if (atual != null) {
                estado.put("screen_text", diagnosticAvailable ? atual.googleProjectDiagnostics.screenText() : "");
                estado.put("project_name_value", diagnosticAvailable ? atual.googleProjectDiagnostics.projectNameValue() : "");
                estado.put("observed_project_id", diagnosticAvailable ? atual.googleProjectDiagnostics.projectId() : "");
                JSONArray resourceIds = new JSONArray();
                if (diagnosticAvailable) {
                    for (String resourceId : atual.googleProjectDiagnostics.resourceIds()) resourceIds.put(resourceId);
                }
                estado.put("resource_ids", resourceIds);
                String savedPath = atual.persistGoogleProjectDiagnostics();
                if (!savedPath.isEmpty()) estado.put("diagnostics_file", savedPath);
            }
            return estado.toString();
        } catch (JSONException ignorado) {
            return "{\"status\":\"error\",\"message\":\"Não foi possível ler o estado da criação do projeto.\"}";
        }
    }

    private synchronized void resetGoogleProjectDiagnosticsRetention() {
        googleProjectDiagnosticsLastPersistedAtMs = 0L;
        googleProjectDiagnosticsSessionStartedAtUtcMs = System.currentTimeMillis();
        googleProjectDiagnosticsExpired = false;
        googleProjectDiagnosticsLastFingerprint = "";
    }

    private synchronized void descartarDiagnosticoGoogleSeExpirado() {
        if (googleProjectDiagnosticsExpired || googleProjectDiagnosticsSessionStartedAtUtcMs <= 0L) return;
        if (System.currentTimeMillis() - googleProjectDiagnosticsSessionStartedAtUtcMs < GOOGLE_DIAGNOSTICS_RETENTION_MS) return;
        new AtomicFile(googleProjectDiagnosticsFile()).delete();
        googleProjectDiagnosticsExpired = true;
    }

    private File googleProjectDiagnosticsFile() {
        return new File(getFilesDir(), GOOGLE_DIAGNOSTICS_FILENAME);
    }

    private void prepararExpiracaoDiagnosticoGoogle() {
        AtomicFile arquivo = new AtomicFile(googleProjectDiagnosticsFile());
        File base = arquivo.getBaseFile();
        if (!base.exists()) return;
        long idade = System.currentTimeMillis() - base.lastModified();
        if (idade >= GOOGLE_DIAGNOSTICS_RETENTION_MS) {
            arquivo.delete();
            return;
        }
        agendarExpiracaoDiagnosticoGoogle(GOOGLE_DIAGNOSTICS_RETENTION_MS - Math.max(0L, idade), base.lastModified());
    }

    private synchronized void agendarExpiracaoDiagnosticoGoogle(long atrasoMs, long ultimaGravacao) {
        if (googleProjectDiagnosticsExpiry != null) principal.removeCallbacks(googleProjectDiagnosticsExpiry);
        googleProjectDiagnosticsExpiry = () -> {
            AtomicFile arquivo = new AtomicFile(googleProjectDiagnosticsFile());
            File base = arquivo.getBaseFile();
            if (base.exists() && base.lastModified() == ultimaGravacao
                    && System.currentTimeMillis() - base.lastModified() >= GOOGLE_DIAGNOSTICS_RETENTION_MS) {
                arquivo.delete();
            }
            googleProjectDiagnosticsExpiry = null;
        };
        principal.postDelayed(googleProjectDiagnosticsExpiry, Math.max(0L, atrasoMs));
    }

    /** Store the user-approved, bounded diagnostic snapshot only in app-private storage. */
    private synchronized String persistGoogleProjectDiagnostics() {
        descartarDiagnosticoGoogleSeExpirado();
        if ("idle".equals(googleProjectStatus) || googleProjectDiagnosticsExpired) return "";
        AtomicFile arquivo = new AtomicFile(googleProjectDiagnosticsFile());
        File base = arquivo.getBaseFile();
        long now = System.currentTimeMillis();
        String summary = googleProjectDiagnostics.summary(SystemClock.elapsedRealtime());
        String fingerprint = googleProjectStatus + "|"
                + summary.replaceAll(";elapsed_ms=\\d+", ";elapsed_ms=*")
                        .replaceAll("poll_ticks:\\d+", "poll_ticks:*")
                + "|" + googleProjectDiagnostics.screenText()
                + "|" + googleProjectDiagnostics.projectNameValue()
                + "|" + googleProjectDiagnostics.projectId()
                + "|" + googleProjectDiagnostics.resourceIds();
        if (base.exists() && fingerprint.equals(googleProjectDiagnosticsLastFingerprint)
                && googleProjectDiagnosticsLastPersistedAtMs > 0L) return base.getAbsolutePath();
        if (base.exists() && googleProjectAutomationActive()
                && now - googleProjectDiagnosticsLastPersistedAtMs < 5_000L) return base.getAbsolutePath();
        FileOutputStream output = null;
        try {
            JSONObject local = new JSONObject();
            local.put("saved_at_utc_ms", now);
            local.put("status", googleProjectStatus);
            local.put("diagnostics", summary);
            local.put("screen_text", googleProjectDiagnostics.screenText());
            local.put("project_name_value", googleProjectDiagnostics.projectNameValue());
            local.put("project_id", googleProjectDiagnostics.projectId());
            JSONArray ids = new JSONArray();
            for (String resourceId : googleProjectDiagnostics.resourceIds()) ids.put(resourceId);
            local.put("resource_ids", ids);
            byte[] bytes = local.toString().getBytes(StandardCharsets.UTF_8);
            if (bytes.length > 24 * 1024) return "";
            output = arquivo.startWrite();
            output.write(bytes);
            arquivo.finishWrite(output);
            output = null;
            googleProjectDiagnosticsLastPersistedAtMs = now;
            googleProjectDiagnosticsLastFingerprint = fingerprint;
            base = arquivo.getBaseFile();
            agendarExpiracaoDiagnosticoGoogle(GOOGLE_DIAGNOSTICS_RETENTION_MS, base.lastModified());
            return base.getAbsolutePath();
        } catch (IOException | JSONException erro) {
            if (output != null) arquivo.failWrite(output);
            return "";
        }
    }

    /** Records only the result of the allowlisted browser launch; never its URL or page contents. */
    public static void registrarResultadoAberturaGoogle(boolean aberto) {
        JarvisAccessibilityService atual = instancia;
        if (atual == null) return;
        atual.googleProjectDiagnostics.record(SystemClock.elapsedRealtime(),
                GoogleProjectDiagnostics.Stage.URL_OPEN,
                aberto ? GoogleProjectDiagnostics.Outcome.ACCEPTED : GoogleProjectDiagnostics.Outcome.REJECTED);
    }

    public static boolean cancelarCriacaoProjetoGoogle() {
        JarvisAccessibilityService atual = instancia;
        if (atual == null) return false;
        synchronized (atual.googleProjectSessionLock) {
            long sessao = atual.googleProjectCurrentSession;
            if (sessao <= 0 || !atual.googleProjectAutomationActive()) return false;
            atual.googleProjectCancelledSession = sessao;
            atual.googleProjectCancelRequested = true;
            atual.googleProjectStatus = "cancelled";
            atual.googleProjectMessage = "Parada solicitada; ações já concluídas no Console não são revertidas.";
            atual.googleProjectDiagnostics.record(SystemClock.elapsedRealtime(),
                    GoogleProjectDiagnostics.Stage.CANCELLED, GoogleProjectDiagnostics.Outcome.ACCEPTED);
            atual.principal.post(() -> atual.cancelarCriacaoProjetoGoogleNaUi(sessao));
            return true;
        }
    }

    public static boolean selecionarContatoWhatsApp(String contato, String requestId) {
        JarvisAccessibilityService atual = instancia;
        if (atual == null || !atual.modoConversa) return false;
        atual.principal.post(() -> atual.iniciarBuscaContatoWhatsApp(contato, requestId, 0));
        return true;
    }

    public static boolean prepararMensagemWhatsApp(String texto, String requestId) {
        JarvisAccessibilityService atual = instancia;
        if (atual == null || !atual.modoConversa) return false;
        atual.principal.post(() -> atual.prepararMensagemWhatsAppNaUi(texto, requestId));
        return true;
    }

    public static boolean confirmarEnvioWhatsApp(String requestId) {
        JarvisAccessibilityService atual = instancia;
        if (atual == null || !atual.modoConversa) return false;
        atual.principal.post(() -> {
            atual.envioAcionadoComSucesso = false;
            atual.executarEnvioConfirmado();
            boolean enviado = atual.envioAcionadoComSucesso;
            NativeVoiceBridge.emitirInteracao(requestId, "enviar-mensagem", enviado,
                    enviado ? "Acionei o botão de envio após sua confirmação falada; confira o status no WhatsApp."
                            : "Não consegui validar o destinatário, o texto e o botão; não acionei o envio.", "", "");
        });
        return true;
    }

    public static void cancelarEnvioWhatsApp() {
        JarvisAccessibilityService atual = instancia;
        if (atual != null) atual.principal.post(() -> atual.envioPendente = null);
    }

    public static boolean executarComandoMedia(String comando, String requestId) {
        JarvisAccessibilityService atual = instancia;
        if (atual == null || !atual.modoConversa || requestId == null || requestId.trim().isEmpty()) return false;
        synchronized (MEDIA_REQUESTS_ACCEPTED) {
            if (MEDIA_REQUESTS_ACCEPTED.contains(requestId)) return true;
            MEDIA_REQUESTS_ACCEPTED.add(requestId);
            while (MEDIA_REQUESTS_ACCEPTED.size() > 256) {
                String oldest = MEDIA_REQUESTS_ACCEPTED.iterator().next();
                MEDIA_REQUESTS_ACCEPTED.remove(oldest);
            }
        }
        boolean queued = atual.principal.post(() -> atual.executarComandoMediaNaUi(comando, requestId));
        if (!queued) {
            synchronized (MEDIA_REQUESTS_ACCEPTED) { MEDIA_REQUESTS_ACCEPTED.remove(requestId); }
        }
        return queued;
    }

    private boolean googleProjectSessionIsCurrent(long sessao) {
        return GoogleProjectLogic.sessionIsCurrent(sessao, googleProjectCurrentSession, googleProjectCancelledSession);
    }

    private boolean googleProjectAutomationActive() {
        return "starting".equals(googleProjectStatus)
                || "waiting_browser".equals(googleProjectStatus)
                || "waiting_for_signin".equals(googleProjectStatus)
                || "waiting_for_console".equals(googleProjectStatus)
                || "locating_project_field".equals(googleProjectStatus)
                || "filling_project_name".equals(googleProjectStatus)
                || "creating_project".equals(googleProjectStatus)
                || "waiting_for_project_id".equals(googleProjectStatus);
    }

    private void iniciarCriacaoProjetoGoogleNaUi(String nomeProjeto, long sessao) {
        if (instancia != this || !googleProjectSessionIsCurrent(sessao)) return;
        googleProjectDiagnostics.record(SystemClock.elapsedRealtime(),
                GoogleProjectDiagnostics.Stage.UI_READY, GoogleProjectDiagnostics.Outcome.ACCEPTED);
        googleProjectName = nomeProjeto;
        googleProjectId = "";
        googleProjectCreateClicked = false;
        googleProjectNameFilled = false;
        googleProjectSetTextAttempts = 0;
        googleProjectCampoTentativas = 0;
        googleProjectBotaoTentativas = 0;
        googleProjectOcrAttempts = 0;
        googleProjectOcrInFlight = false;
        googleProjectOcrTappedField = false;
        googleProjectOcrSawField = false;
        googleProjectOcrFieldBounds = null;
        googleProjectDeadline = SystemClock.elapsedRealtime() + 8 * 60 * 1000L;
        googleProjectStatus = "waiting_browser";
        googleProjectMessage = "Aguardando o Cloud Console aberto pelo JARVIS. Login e MFA ficam com o usuário.";
        removerAcompanhamentoProjetoGoogle();
        agendarAcompanhamentoProjetoGoogle(sessao, 900L);
    }

    private void removerAcompanhamentoProjetoGoogle() {
        if (googleProjectScheduledTick != null) {
            principal.removeCallbacks(googleProjectScheduledTick);
            googleProjectScheduledTick = null;
        }
    }

    private void agendarAcompanhamentoProjetoGoogle(long sessao, long atrasoMs) {
        if (!googleProjectSessionIsCurrent(sessao)) return;
        removerAcompanhamentoProjetoGoogle();
        final Runnable[] tarefa = new Runnable[1];
        tarefa[0] = () -> {
            if (googleProjectScheduledTick == tarefa[0]) googleProjectScheduledTick = null;
            if (googleProjectSessionIsCurrent(sessao)) acompanharCriacaoProjetoGoogleNaUi(sessao);
        };
        googleProjectScheduledTick = tarefa[0];
        principal.postDelayed(tarefa[0], atrasoMs);
    }

    private void cancelarCriacaoProjetoGoogleNaUi(long sessao) {
        if (googleProjectCurrentSession != sessao) return;
        googleProjectCancelRequested = true;
        removerAcompanhamentoProjetoGoogle();
        googleProjectOcrInFlight = false;
        googleProjectStatus = "cancelled";
        googleProjectMessage = "Parada solicitada; ações já concluídas no Console não são revertidas.";
        googleProjectDiagnostics.record(SystemClock.elapsedRealtime(),
                GoogleProjectDiagnostics.Stage.CANCELLED, GoogleProjectDiagnostics.Outcome.ACCEPTED);
    }

    private void acompanharCriacaoProjetoGoogleNaUi(long sessao) {
        if (!googleProjectSessionIsCurrent(sessao) || !googleProjectAutomationActive()) return;
        googleProjectDiagnostics.increment(GoogleProjectDiagnostics.Counter.POLL_TICKS);
        if (googleProjectCancelRequested) {
            cancelarCriacaoProjetoGoogleNaUi(sessao);
            return;
        }
        if (SystemClock.elapsedRealtime() > googleProjectDeadline) {
            googleProjectStatus = "timeout";
            googleProjectMessage = "O Cloud Console não concluiu a criação do projeto dentro do prazo.";
            googleProjectDiagnostics.record(SystemClock.elapsedRealtime(),
                    GoogleProjectDiagnostics.Stage.TIMEOUT, GoogleProjectDiagnostics.Outcome.FAILED);
            return;
        }
        AccessibilityNodeInfo raiz = getRootInActiveWindow();
        if (raiz == null) {
            googleProjectDiagnostics.increment(GoogleProjectDiagnostics.Counter.ROOT_MISSING);
            googleProjectDiagnostics.record(SystemClock.elapsedRealtime(),
                    GoogleProjectDiagnostics.Stage.ACTIVE_WINDOW, GoogleProjectDiagnostics.Outcome.MISSING);
            agendarAcompanhamentoProjetoGoogle(sessao, 900);
            return;
        }
        try {
            CharSequence pacoteAtivo = raiz.getPackageName();
            String pacote = pacoteAtivo == null ? "" : pacoteAtivo.toString().toLowerCase(Locale.ROOT);
            googleProjectDiagnostics.increment(GoogleProjectDiagnostics.Counter.BROWSER_CHECKS);
            if (!pacoteNavegadorGoogle(pacote)) {
                googleProjectDiagnostics.record(SystemClock.elapsedRealtime(),
                        GoogleProjectDiagnostics.Stage.ACTIVE_WINDOW, GoogleProjectDiagnostics.Outcome.NOT_DETECTED);
                agendarAcompanhamentoProjetoGoogle(sessao, 900);
                return;
            }
            googleProjectDiagnostics.record(SystemClock.elapsedRealtime(),
                    GoogleProjectDiagnostics.Stage.ACTIVE_WINDOW, GoogleProjectDiagnostics.Outcome.AVAILABLE);
            StringBuilder texto = new StringBuilder();
            coletarTextoGoogleConsole(raiz, texto, new int[]{0}, 0);
            String tela = normalizar(texto.toString());
            if (tela.contains("accounts.google.com") || tela.contains("sign in")
                    || tela.contains("faca login") || tela.contains("escolha uma conta")
                    || tela.contains("verify its you") || tela.contains("two step verification")) {
                googleProjectStatus = "waiting_for_signin";
                googleProjectMessage = "Faça login/MFA na página Google. O JARVIS não lê nem preenche senha ou código.";
                googleProjectDiagnostics.record(SystemClock.elapsedRealtime(),
                        GoogleProjectDiagnostics.Stage.SIGN_IN, GoogleProjectDiagnostics.Outcome.DETECTED);
                agendarAcompanhamentoProjetoGoogle(sessao, 900);
                return;
            }
            boolean consoleDetectado = tela.contains("google cloud") || tela.contains("cloud console")
                    || tela.contains("console.cloud.google.com");
            if (consoleDetectado) googleProjectDiagnostics.setScreenText(
                    redigirSegredosDiagnosticoGoogle(texto.toString()));
            googleProjectDiagnostics.record(SystemClock.elapsedRealtime(),
                    GoogleProjectDiagnostics.Stage.CLOUD_PAGE,
                    consoleDetectado ? GoogleProjectDiagnostics.Outcome.DETECTED : GoogleProjectDiagnostics.Outcome.NOT_DETECTED);
            if (!consoleDetectado) {
                googleProjectStatus = "waiting_for_console";
                googleProjectMessage = "Aguardando a página do Google Cloud Console no navegador.";
                agendarAcompanhamentoProjetoGoogle(sessao, 900);
                return;
            }
            if (!googleProjectCreateClicked) {
                boolean paginaCriarProjeto = tela.contains("new project") || tela.contains("create project")
                        || tela.contains("novo projeto") || tela.contains("criar projeto");
                googleProjectDiagnostics.record(SystemClock.elapsedRealtime(),
                        GoogleProjectDiagnostics.Stage.CREATE_FORM,
                        paginaCriarProjeto ? GoogleProjectDiagnostics.Outcome.DETECTED : GoogleProjectDiagnostics.Outcome.NOT_DETECTED);
                if (!paginaCriarProjeto) {
                    googleProjectStatus = "waiting_for_console";
                    googleProjectMessage = "Aguardando o formulário de criação de projeto no Cloud Console.";
                    agendarAcompanhamentoProjetoGoogle(sessao, 900);
                    return;
                }
                AccessibilityNodeInfo campo = encontrarCampoNomeProjeto(raiz);
                if (campo == null) {
                    googleProjectCampoTentativas++;
                    int proximaTentativaOcr = 2 + googleProjectOcrAttempts * 4;
                    if (!googleProjectOcrInFlight
                            && googleProjectOcrAttempts < GOOGLE_MAX_TENTATIVAS_OCR
                            && googleProjectCampoTentativas >= proximaTentativaOcr) {
                        googleProjectOcrAttempts++;
                        iniciarLocalizarCampoGooglePorOcr(sessao);
                        return;
                    }
                    if (googleProjectOcrInFlight) {
                        googleProjectStatus = "locating_project_field";
                        googleProjectMessage = "Analisando a tela em memória com OCR local; a imagem não é salva nem enviada.";
                        agendarAcompanhamentoProjetoGoogle(sessao, 700);
                        return;
                    }
                    if (googleProjectCampoTentativas >= GOOGLE_MAX_TENTATIVAS_CAMPO) {
                        googleProjectStatus = "error";
                        googleProjectDiagnostics.record(SystemClock.elapsedRealtime(),
                            GoogleProjectDiagnostics.Stage.ERROR, GoogleProjectDiagnostics.Outcome.FAILED);
                        googleProjectMessage = googleProjectOcrTappedField
                                ? "Reconheci e toquei no campo visualmente, mas o Chrome não expôs um controle de texto editável. Parei sem digitar nem clicar em Criar."
                                : googleProjectOcrSawField
                                        ? "O OCR local viu o formulário, mas não identificou com segurança o valor do campo Nome do projeto. Parei sem digitar nem clicar."
                                        : "Nem a árvore de Acessibilidade nem o OCR local localizaram um campo Nome do projeto seguro. Parei sem digitar nem clicar.";
                        return;
                    }
                    googleProjectStatus = "filling_project_name";
                    googleProjectMessage = googleProjectOcrTappedField
                            ? "Toque visual feito só no campo de nome; aguardando o Chrome expor o campo editável. Ainda não digitei nem cliquei em Criar."
                            : googleProjectOcrSawField
                                    ? "O OCR local reconheceu o rótulo, mas não confirmou o valor do campo; não vou tocar em nenhum controle."
                                    : "O Chrome ainda não expôs o campo à Acessibilidade; vou tentar OCR local em memória, sem salvar nem enviar a imagem.";
                    agendarAcompanhamentoProjetoGoogle(sessao, 1600);
                    return;
                }
                googleProjectCampoTentativas = 0;
                googleProjectDiagnostics.addResourceId(campo.getViewIdResourceName());
                try {
                    if (googleProjectCancelRequested) {
                        cancelarCriacaoProjetoGoogleNaUi(sessao);
                        return;
                    }
                    if (!googleProjectNameFilled) {
                        if (!GoogleProjectLogic.mayAttemptSetText(googleProjectSetTextAttempts)) {
                            googleProjectStatus = "error";
                            googleProjectDiagnostics.record(SystemClock.elapsedRealtime(),
                                GoogleProjectDiagnostics.Stage.ERROR, GoogleProjectDiagnostics.Outcome.FAILED);
                            googleProjectMessage = "O limite seguro de tentativas de preenchimento foi atingido. Não cliquei em Criar.";
                            return;
                        }
                        boolean textoAceito;
                        synchronized (googleProjectSessionLock) {
                            if (!googleProjectSessionIsCurrent(sessao) || googleProjectCancelRequested) {
                                cancelarCriacaoProjetoGoogleNaUi(sessao);
                                return;
                            }
                            campo.performAction(AccessibilityNodeInfo.ACTION_FOCUS);
                            Bundle args = new Bundle();
                            args.putCharSequence(AccessibilityNodeInfo.ACTION_ARGUMENT_SET_TEXT_CHARSEQUENCE, googleProjectName);
                            googleProjectSetTextAttempts++;
                            googleProjectDiagnostics.increment(GoogleProjectDiagnostics.Counter.SET_TEXT_ATTEMPTS);
                            textoAceito = campo.performAction(AccessibilityNodeInfo.ACTION_SET_TEXT, args);
                            if (textoAceito) {
                                googleProjectDiagnostics.increment(GoogleProjectDiagnostics.Counter.SET_TEXT_ACCEPTED);
                                CharSequence nomeLido = campo.getText();
                                if (nomeLido != null) googleProjectDiagnostics.setProjectNameValue(nomeLido.toString());
                            }
                            googleProjectDiagnostics.record(SystemClock.elapsedRealtime(),
                                    GoogleProjectDiagnostics.Stage.SET_TEXT,
                                    textoAceito ? GoogleProjectDiagnostics.Outcome.ACCEPTED
                                            : GoogleProjectDiagnostics.Outcome.REJECTED);
                        }
                        if (!googleProjectSessionIsCurrent(sessao)) return;
                        if (!textoAceito) {
                            if (!GoogleProjectLogic.mayAttemptSetText(googleProjectSetTextAttempts)) {
                                googleProjectStatus = "error";
                                googleProjectDiagnostics.record(SystemClock.elapsedRealtime(),
                                    GoogleProjectDiagnostics.Stage.ERROR, GoogleProjectDiagnostics.Outcome.FAILED);
                                googleProjectMessage = "O Chrome recusou o preenchimento após o limite seguro de tentativas. Não cliquei em Criar.";
                                return;
                            }
                            googleProjectMessage = "O Chrome recusou esta tentativa de preenchimento; vou tentar novamente dentro do limite seguro.";
                            agendarAcompanhamentoProjetoGoogle(sessao, 900);
                            return;
                        }
                        googleProjectNameFilled = true;
                        googleProjectStatus = "filling_project_name";
                        googleProjectMessage = "Solicitei o preenchimento do nome; vou conferir o valor deste campo antes de clicar.";
                        agendarAcompanhamentoProjetoGoogle(sessao, 700);
                        return;
                    }
                    // This is the single, specifically identified project-name
                    // input. Verify the requested public name before enabling Create.
                    CharSequence valorProjeto = campo.getText();
                    if (valorProjeto != null) googleProjectDiagnostics.setProjectNameValue(valorProjeto.toString());
                    boolean leituraExata = valorProjeto != null
                            && GoogleProjectLogic.nameConfirmed(googleProjectName, valorProjeto.toString());
                    googleProjectDiagnostics.setCount(GoogleProjectDiagnostics.Counter.READBACK_EXACT,
                            leituraExata ? 1 : 0);
                    googleProjectDiagnostics.record(SystemClock.elapsedRealtime(),
                            GoogleProjectDiagnostics.Stage.READBACK,
                            leituraExata ? GoogleProjectDiagnostics.Outcome.MATCHED
                                    : GoogleProjectDiagnostics.Outcome.NOT_MATCHED);
                    if (!leituraExata) {
                        googleProjectNameFilled = false;
                        if (!GoogleProjectLogic.mayAttemptSetText(googleProjectSetTextAttempts)) {
                            googleProjectStatus = "error";
                            googleProjectDiagnostics.record(SystemClock.elapsedRealtime(),
                                GoogleProjectDiagnostics.Stage.ERROR, GoogleProjectDiagnostics.Outcome.FAILED);
                            googleProjectMessage = "O Chrome não confirmou o nome após o limite seguro de tentativas. Não cliquei em Criar.";
                            return;
                        }
                        googleProjectMessage = "O nome ainda não apareceu confirmado no campo; vou tentar novamente sem clicar.";
                        agendarAcompanhamentoProjetoGoogle(sessao, 1600);
                        return;
                    }
                    googleProjectCampoTentativas = 0;
                } finally {
                    campo.recycle();
                }
                AccessibilityNodeInfo criar = encontrarBotaoCriarProjeto(raiz, new int[]{0}, 0);
                if (criar == null) {
                    googleProjectBotaoTentativas++;
                    if (googleProjectBotaoTentativas >= GOOGLE_MAX_TENTATIVAS_BOTAO) {
                        googleProjectStatus = "error";
                        googleProjectDiagnostics.record(SystemClock.elapsedRealtime(),
                            GoogleProjectDiagnostics.Stage.ERROR, GoogleProjectDiagnostics.Outcome.FAILED);
                        googleProjectMessage = "O Chrome não expôs um único botão Criar habilitado à Acessibilidade. O JARVIS não clicou; confira o formulário antes de qualquer nova tentativa.";
                        return;
                    }
                    googleProjectStatus = "filling_project_name";
                    googleProjectMessage = "Nome submetido; aguardando um único botão Criar acessível para validar antes do clique.";
                    agendarAcompanhamentoProjetoGoogle(sessao, 1400);
                    return;
                }
                googleProjectBotaoTentativas = 0;
                googleProjectDiagnostics.addResourceId(criar.getViewIdResourceName());
                boolean cliqueConfirmado;
                try {
                    synchronized (googleProjectSessionLock) {
                        if (!googleProjectSessionIsCurrent(sessao) || googleProjectCancelRequested) {
                            cancelarCriacaoProjetoGoogleNaUi(sessao);
                            return;
                        }
                        if (!criar.isEnabled()) {
                            cliqueConfirmado = false;
                            googleProjectDiagnostics.record(SystemClock.elapsedRealtime(),
                                    GoogleProjectDiagnostics.Stage.CREATE_CLICK, GoogleProjectDiagnostics.Outcome.WAITING);
                        } else {
                            googleProjectDiagnostics.increment(GoogleProjectDiagnostics.Counter.CREATE_CLICKS);
                            cliqueConfirmado = criar.performAction(AccessibilityNodeInfo.ACTION_CLICK);
                            googleProjectDiagnostics.setCount(
                                    GoogleProjectDiagnostics.Counter.CREATE_CLICK_ACCEPTED,
                                    cliqueConfirmado ? 1 : 0);
                            googleProjectDiagnostics.record(SystemClock.elapsedRealtime(),
                                    GoogleProjectDiagnostics.Stage.CREATE_CLICK,
                                    cliqueConfirmado ? GoogleProjectDiagnostics.Outcome.ACCEPTED
                                            : GoogleProjectDiagnostics.Outcome.REJECTED);
                            if (!cliqueConfirmado) {
                                googleProjectStatus = "error";
                                googleProjectDiagnostics.record(SystemClock.elapsedRealtime(),
                                    GoogleProjectDiagnostics.Stage.ERROR, GoogleProjectDiagnostics.Outcome.FAILED);
                                googleProjectMessage = "O Android não confirmou o resultado do toque em Criar. Parei sem repetir a ação para evitar duplicatas.";
                                return;
                            }
                        }
                    }
                    if (!cliqueConfirmado) {
                        googleProjectStatus = "filling_project_name";
                        googleProjectMessage = "O botão Criar ainda não está disponível; nenhum clique foi feito.";
                        agendarAcompanhamentoProjetoGoogle(sessao, 1400);
                        return;
                    }
                } finally {
                    criar.recycle();
                }
                if (!googleProjectSessionIsCurrent(sessao)) return;
                googleProjectCreateClicked = true;
                googleProjectStatus = "creating_project";
                googleProjectMessage = "Enviei a solicitação de criação confirmada. Aguardando o Project ID gerado pelo Google.";
                agendarAcompanhamentoProjetoGoogle(sessao, 1100);
                return;
            }

            String projectId = extrairProjectIdGoogle(texto.toString());
            if (!projectId.isEmpty()) {
                googleProjectDiagnostics.setCount(GoogleProjectDiagnostics.Counter.PROJECT_ID_VISIBLE, 1);
                googleProjectDiagnostics.record(SystemClock.elapsedRealtime(),
                        GoogleProjectDiagnostics.Stage.PROJECT_ID, GoogleProjectDiagnostics.Outcome.VISIBLE);
                googleProjectId = projectId;
                googleProjectDiagnostics.setProjectId(projectId);
                googleProjectStatus = "complete";
                googleProjectMessage = "Projeto criado; Project ID obtido do Cloud Console.";
                googleProjectDiagnostics.record(SystemClock.elapsedRealtime(),
                        GoogleProjectDiagnostics.Stage.COMPLETE, GoogleProjectDiagnostics.Outcome.CONFIRMED);
                return;
            }
            googleProjectStatus = "waiting_for_project_id";
            googleProjectMessage = "O projeto está sendo criado; aguardando o Google exibir o Project ID.";
            googleProjectDiagnostics.setCount(GoogleProjectDiagnostics.Counter.PROJECT_ID_VISIBLE, 0);
            googleProjectDiagnostics.record(SystemClock.elapsedRealtime(),
                    GoogleProjectDiagnostics.Stage.PROJECT_ID, GoogleProjectDiagnostics.Outcome.NOT_VISIBLE);
            agendarAcompanhamentoProjetoGoogle(sessao, 1100);
        } catch (RuntimeException erro) {
            googleProjectStatus = "error";
            googleProjectDiagnostics.record(SystemClock.elapsedRealtime(),
                GoogleProjectDiagnostics.Stage.ERROR, GoogleProjectDiagnostics.Outcome.FAILED);
            googleProjectMessage = "A automação segura do Cloud Console falhou; nenhum dado de login foi coletado.";
        } finally {
            raiz.recycle();
        }
    }

    private String redigirSegredosDiagnosticoGoogle(String texto) {
        if (texto == null || texto.isEmpty()) return "";
        return texto
                .replaceAll("(?im)(password|senha|passcode|verification code|security code|mfa code|otp|one[- ]time code|access token|refresh token|api[_ ]?key|secret|authorization code)(\\s*[:=]\\s*)[^\\r\\n]*", "$1$2[REDACTED]")
                .replaceAll("(?i)\\bBearer\\s+[A-Za-z0-9._~+/-]+=*", "Bearer [REDACTED]")
                .replaceAll("(?i)\\b(?:ya29\\.[A-Za-z0-9._-]+|AIza[A-Za-z0-9_-]{30,}|1//0[A-Za-z0-9._-]+)", "[REDACTED]");
    }

    private boolean pacoteNavegadorGoogle(String pacote) {
        return pacote.contains("chrome") || pacote.contains("browser")
                || pacote.contains("firefox") || pacote.contains("edge")
                || pacote.contains("brave") || pacote.contains("opera");
    }

    private void coletarTextoGoogleConsole(AccessibilityNodeInfo no, StringBuilder texto, int[] visitados, int profundidade) {
        if (no == null || profundidade > 22 || visitados[0]++ >= GOOGLE_MAX_NOS_AUTOMACAO) return;
        // Do not collect values from editable inputs at all (email/password/MFA/project name).
        if (!no.isEditable() && !campoPodeReceberTexto(no)) {
            appendGoogleNodeText(texto, no.getText());
            appendGoogleNodeText(texto, no.getContentDescription());
        }
        appendGoogleNodeText(texto, no.getHintText());
        appendGoogleNodeText(texto, no.getViewIdResourceName());
        int filhos = no.getChildCount();
        for (int i = 0; i < filhos && visitados[0] < GOOGLE_MAX_NOS_AUTOMACAO; i++) {
            AccessibilityNodeInfo filho = no.getChild(i);
            if (filho == null) continue;
            try {
                coletarTextoGoogleConsole(filho, texto, visitados, profundidade + 1);
            } finally {
                filho.recycle();
            }
        }
    }

    private void appendGoogleNodeText(StringBuilder texto, CharSequence valor) {
        if (valor == null) return;
        String limpo = valor.toString().trim();
        if (limpo.isEmpty()) return;
        if (texto.length() > 0) texto.append(' ');
        texto.append(limpo, 0, Math.min(limpo.length(), 500));
    }

    private boolean campoPodeReceberTexto(AccessibilityNodeInfo no) {
        if (no == null) return false;
        if (no.isEditable() || no.getInputType() != 0) return true;
        List<AccessibilityNodeInfo.AccessibilityAction> acoes = no.getActionList();
        for (AccessibilityNodeInfo.AccessibilityAction acao : acoes) {
            if (acao.getId() == AccessibilityNodeInfo.ACTION_SET_TEXT) return true;
        }
        return false;
    }

    private AccessibilityNodeInfo encontrarCampoNomeProjeto(AccessibilityNodeInfo raiz) {
        List<AccessibilityNodeInfo> rotulados = new ArrayList<>();
        List<AccessibilityNodeInfo> editaveisVisiveis = new ArrayList<>();
        coletarCamposProjeto(raiz, rotulados, editaveisVisiveis, new int[]{0}, 0);
        googleProjectDiagnostics.setCount(GoogleProjectDiagnostics.Counter.ACCESSIBILITY_LABELS, rotulados.size());
        googleProjectDiagnostics.setCount(GoogleProjectDiagnostics.Counter.EDITABLE_NODES, editaveisVisiveis.size());
        if (rotulados.size() == 1) {
            googleProjectDiagnostics.record(SystemClock.elapsedRealtime(),
                    GoogleProjectDiagnostics.Stage.ACCESSIBILITY_FIELD, GoogleProjectDiagnostics.Outcome.UNIQUE);
            AccessibilityNodeInfo escolhido = rotulados.remove(0);
            reciclar(rotulados);
            reciclar(editaveisVisiveis);
            return escolhido;
        }
        googleProjectDiagnostics.record(SystemClock.elapsedRealtime(),
                GoogleProjectDiagnostics.Stage.ACCESSIBILITY_FIELD,
                rotulados.size() > 1 ? GoogleProjectDiagnostics.Outcome.AMBIGUOUS : GoogleProjectDiagnostics.Outcome.NONE);
        reciclar(rotulados);
        if (googleProjectOcrTappedField && googleProjectOcrFieldBounds != null) {
            List<AccessibilityNodeInfo> porPosicao = new ArrayList<>();
            for (AccessibilityNodeInfo candidato : editaveisVisiveis) {
                Rect limites = new Rect();
                candidato.getBoundsInScreen(limites);
                GoogleProjectLogic.Bounds no = new GoogleProjectLogic.Bounds(
                        limites.left, limites.top, limites.right, limites.bottom);
                GoogleProjectLogic.Bounds alvo = new GoogleProjectLogic.Bounds(
                        googleProjectOcrFieldBounds.left, googleProjectOcrFieldBounds.top,
                        googleProjectOcrFieldBounds.right, googleProjectOcrFieldBounds.bottom);
                if (no.containsCenterOf(alvo)) porPosicao.add(candidato);
            }
            googleProjectDiagnostics.setCount(
                    GoogleProjectDiagnostics.Counter.OCR_POSITION_NODE_MATCHES, porPosicao.size());
            googleProjectDiagnostics.record(SystemClock.elapsedRealtime(),
                    GoogleProjectDiagnostics.Stage.ACCESSIBILITY_FIELD,
                    porPosicao.size() == 1 ? GoogleProjectDiagnostics.Outcome.MATCHED
                            : porPosicao.isEmpty() ? GoogleProjectDiagnostics.Outcome.NONE
                            : GoogleProjectDiagnostics.Outcome.AMBIGUOUS);
            for (AccessibilityNodeInfo candidato : editaveisVisiveis) {
                if (!porPosicao.contains(candidato)) candidato.recycle();
            }
            if (porPosicao.size() == 1) return porPosicao.get(0);
            reciclar(porPosicao);
            return null;
        }
        reciclar(editaveisVisiveis);
        return null;
    }

    /**
     * Fallback visual estritamente local para o formulário do Cloud Console.
     * Captura um único frame em RAM, executa OCR bundled do ML Kit e descarta
     * todos os buffers. Nunca grava arquivo nem envia pixels pela rede. OCR só
     * pode tocar no valor ao lado do rótulo do nome; não toca no botão Criar.
     */
    private void iniciarLocalizarCampoGooglePorOcr(long sessao) {
        if (!googleProjectSessionIsCurrent(sessao) || googleProjectCancelRequested || !googleProjectAutomationActive()) return;
        googleProjectOcrInFlight = true;
        googleProjectDiagnostics.increment(GoogleProjectDiagnostics.Counter.OCR_ATTEMPTS);
        googleProjectDiagnostics.record(SystemClock.elapsedRealtime(),
                GoogleProjectDiagnostics.Stage.OCR_CAPTURE, GoogleProjectDiagnostics.Outcome.STARTED);
        googleProjectStatus = "locating_project_field";
        googleProjectMessage = "Analisando uma captura temporária em memória com OCR local; sem salvar ou enviar a imagem.";
        try {
            takeScreenshot(Display.DEFAULT_DISPLAY, comando -> principal.post(comando), new TakeScreenshotCallback() {
                @Override
                public void onSuccess(ScreenshotResult resultado) {
                    Bitmap bitmapHardware = null;
                    Bitmap bitmapSoftware = null;
                    HardwareBuffer buffer = resultado.getHardwareBuffer();
                    if (!googleProjectSessionIsCurrent(sessao) || googleProjectCancelRequested || !googleProjectAutomationActive()) {
                        if (buffer != null) buffer.close();
                        return;
                    }
                    googleProjectDiagnostics.record(SystemClock.elapsedRealtime(),
                            GoogleProjectDiagnostics.Stage.OCR_CAPTURE,
                            buffer == null ? GoogleProjectDiagnostics.Outcome.FAILED : GoogleProjectDiagnostics.Outcome.ACCEPTED);
                    try {
                        if (buffer == null) {
                            finalizarOcrGoogleSemAlvo(sessao, "O Android retornou uma captura vazia; não toquei em nenhum controle.");
                            return;
                        }
                        ColorSpace colorSpace = resultado.getColorSpace();
                        bitmapHardware = Bitmap.wrapHardwareBuffer(buffer,
                                colorSpace == null ? ColorSpace.get(ColorSpace.Named.SRGB) : colorSpace);
                        if (bitmapHardware == null) {
                            finalizarOcrGoogleSemAlvo(sessao, "A captura local não pôde ser convertida; não toquei em nenhum controle.");
                            return;
                        }
                        bitmapSoftware = bitmapHardware.copy(Bitmap.Config.ARGB_8888, false);
                        if (bitmapSoftware == null) {
                            finalizarOcrGoogleSemAlvo(sessao, "Não consegui preparar a captura em memória para OCR; nenhum controle foi tocado.");
                            return;
                        }
                    } catch (RuntimeException erro) {
                        finalizarOcrGoogleSemAlvo(sessao, "A captura local falhou; a imagem não foi salva nem enviada.");
                        return;
                    } finally {
                        if (buffer != null) buffer.close();
                        if (bitmapHardware != null) bitmapHardware.recycle();
                    }
                    executarOcrGoogleEmMemoria(sessao, bitmapSoftware);
                }

                @Override
                public void onFailure(int errorCode) {
                    googleProjectDiagnostics.record(SystemClock.elapsedRealtime(),
                            GoogleProjectDiagnostics.Stage.OCR_CAPTURE, GoogleProjectDiagnostics.Outcome.FAILED);
                    finalizarOcrGoogleSemAlvo(sessao, "O Android não permitiu capturar a tela para OCR local; não salvei nem enviei imagem.");
                }
            });
        } catch (RuntimeException erro) {
            finalizarOcrGoogleSemAlvo(sessao, "O OCR visual local não ficou disponível; a imagem não foi salva nem enviada.");
        }
    }

    private void executarOcrGoogleEmMemoria(long sessao, Bitmap bitmap) {
        if (bitmap == null) {
            finalizarOcrGoogleSemAlvo(sessao, "A captura ficou vazia; nenhum controle foi tocado.");
            return;
        }
        if (!googleProjectSessionIsCurrent(sessao) || googleProjectCancelRequested || !googleProjectAutomationActive()) {
            bitmap.recycle();
            googleProjectOcrInFlight = false;
            return;
        }
        try {
            if (googleProjectTextRecognizer == null) {
                googleProjectTextRecognizer = TextRecognition.getClient(TextRecognizerOptions.DEFAULT_OPTIONS);
            }
            googleProjectTextRecognizer.process(InputImage.fromBitmap(bitmap, 0))
                    .addOnSuccessListener(comando -> principal.post(comando), texto -> {
                        try {
                            if (!googleProjectSessionIsCurrent(sessao) || googleProjectCancelRequested || !googleProjectAutomationActive()) return;
                            googleProjectDiagnostics.appendScreenText(
                                    redigirSegredosDiagnosticoGoogle(texto.getText()));
                            Rect alvoCampo = localizarValorNomeProjetoNoOcr(texto);
                            if (alvoCampo == null) {
                                finalizarOcrGoogleSemAlvo(sessao, googleProjectOcrSawField
                                        ? "O OCR local viu o rótulo, mas não confirmou o valor do campo; não toquei em nada."
                                        : "O OCR local não encontrou o rótulo Nome do projeto; não toquei em nada.");
                                return;
                            }
                            googleProjectOcrSawField = true;
                            googleProjectOcrFieldBounds = new Rect(alvoCampo);
                            tocarCampoProjetoPorOcr(sessao, alvoCampo);
                        } finally {
                            bitmap.recycle();
                        }
                    })
                    .addOnFailureListener(comando -> principal.post(comando), erro -> {
                        bitmap.recycle();
                        finalizarOcrGoogleSemAlvo(sessao, "O OCR local não conseguiu ler a tela; não salvei nem enviei a imagem.");
                    });
        } catch (RuntimeException erro) {
            bitmap.recycle();
            finalizarOcrGoogleSemAlvo(sessao, "O OCR local falhou; não salvei nem enviei a imagem.");
        }
    }

    private static final class TrechoOcrGoogle {
        final String texto;
        final Rect caixa;

        TrechoOcrGoogle(String texto, Rect caixa) {
            this.texto = texto;
            this.caixa = new Rect(caixa);
        }
    }

    private Rect localizarValorNomeProjetoNoOcr(Text textoReconhecido) {
        List<TrechoOcrGoogle> trechos = new ArrayList<>();
        for (Text.TextBlock bloco : textoReconhecido.getTextBlocks()) {
            List<Text.Line> linhas = bloco.getLines();
            for (int i = 0; i < linhas.size(); i++) {
                Text.Line linha = linhas.get(i);
                Rect caixaLinha = linha.getBoundingBox();
                if (caixaLinha != null) adicionarTrechoOcrGoogle(trechos, linha.getText(), caixaLinha);

                // ML Kit can split a floating label/value into separate elements even
                // when it returns one line. Reassemble short adjacent element windows
                // so labels and values are not dependent on a single OCR line boundary.
                List<Text.Element> elementos = linha.getElements();
                for (int inicio = 0; inicio < elementos.size(); inicio++) {
                    StringBuilder combinado = new StringBuilder();
                    Rect caixaCombinada = null;
                    for (int fim = inicio; fim < elementos.size() && fim < inicio + 7; fim++) {
                        Text.Element elemento = elementos.get(fim);
                        Rect caixaElemento = elemento.getBoundingBox();
                        if (caixaElemento == null) break;
                        if (combinado.length() > 0) combinado.append(' ');
                        combinado.append(elemento.getText());
                        if (caixaCombinada == null) caixaCombinada = new Rect(caixaElemento);
                        else caixaCombinada.union(caixaElemento);
                        adicionarTrechoOcrGoogle(trechos, combinado.toString(), caixaCombinada);
                    }
                }

                // Some compact mobile layouts are segmented into adjacent OCR lines.
                // Only join nearby lines in the same ML Kit block, never the whole page.
                StringBuilder linhasCombinadas = new StringBuilder(linha.getText());
                Rect caixaLinhas = caixaLinha == null ? null : new Rect(caixaLinha);
                for (int fim = i + 1; fim < linhas.size() && fim < i + 3; fim++) {
                    Text.Line proxima = linhas.get(fim);
                    Rect caixaProxima = proxima.getBoundingBox();
                    if (caixaLinhas == null || caixaProxima == null) break;
                    int altura = Math.max(caixaLinhas.height(), caixaProxima.height());
                    if (caixaProxima.top < caixaLinhas.top
                            || caixaProxima.top - caixaLinhas.bottom > Math.max(48, altura * 3)
                            || caixaProxima.left > caixaLinhas.right + Math.max(80, altura * 4)
                            || caixaProxima.right < caixaLinhas.left - Math.max(40, altura * 2)) break;
                    linhasCombinadas.append(' ').append(proxima.getText());
                    caixaLinhas.union(caixaProxima);
                    adicionarTrechoOcrGoogle(trechos, linhasCombinadas.toString(), caixaLinhas);
                }
            }
        }

        List<GoogleProjectLogic.Snippet> entradas = new ArrayList<>();
        for (TrechoOcrGoogle trecho : trechos) {
            GoogleProjectLogic.Bounds caixa = new GoogleProjectLogic.Bounds(
                    trecho.caixa.left, trecho.caixa.top, trecho.caixa.right, trecho.caixa.bottom);
            entradas.add(new GoogleProjectLogic.Snippet(trecho.texto, caixa));
        }
        GoogleProjectLogic.Match correspondencia = GoogleProjectLogic.findProjectNameTarget(entradas, googleProjectName);
        googleProjectOcrSawField = correspondencia.sawLabel();
        googleProjectDiagnostics.setCount(GoogleProjectDiagnostics.Counter.OCR_LABELS, correspondencia.labelCount);
        googleProjectDiagnostics.setCount(GoogleProjectDiagnostics.Counter.OCR_VALUES, correspondencia.valueCount);
        googleProjectDiagnostics.setCount(GoogleProjectDiagnostics.Counter.OCR_UNIQUE_TARGET,
                correspondencia.hasUniqueTarget() ? 1 : 0);
        GoogleProjectDiagnostics.Outcome resultadoOcr = correspondencia.hasUniqueTarget()
                ? GoogleProjectDiagnostics.Outcome.UNIQUE
                : correspondencia.labelCount == 0 ? GoogleProjectDiagnostics.Outcome.NONE
                : correspondencia.labelCount > 1 || correspondencia.valueCount > 1
                        ? GoogleProjectDiagnostics.Outcome.AMBIGUOUS
                        : GoogleProjectDiagnostics.Outcome.NOT_MATCHED;
        googleProjectDiagnostics.record(SystemClock.elapsedRealtime(),
                GoogleProjectDiagnostics.Stage.OCR_MATCH, resultadoOcr);
        if (!correspondencia.hasUniqueTarget()) return null;
        GoogleProjectLogic.Bounds alvo = correspondencia.target;
        return new Rect(alvo.left, alvo.top, alvo.right, alvo.bottom);
    }

    private void adicionarTrechoOcrGoogle(List<TrechoOcrGoogle> trechos, String texto, Rect caixa) {
        if (texto == null || texto.trim().isEmpty() || caixa == null) return;
        trechos.add(new TrechoOcrGoogle(texto, caixa));
    }

    private void tocarCampoProjetoPorOcr(long sessao, Rect caixa) {
        if (!googleProjectSessionIsCurrent(sessao) || googleProjectCancelRequested || !googleProjectAutomationActive()) {
            finalizarOcrGoogleSemAlvo(sessao, "A automação foi cancelada antes do toque; nenhum controle foi acionado.");
            return;
        }
        int x = caixa.centerX();
        int y = caixa.centerY();
        Path toque = new Path();
        toque.moveTo(x, y);
        GestureDescription gesto = new GestureDescription.Builder()
                .addStroke(new GestureDescription.StrokeDescription(toque, 0, 90))
                .build();
        boolean enviado = dispatchGesture(gesto, new GestureResultCallback() {
            @Override
            public void onCompleted(GestureDescription description) {
                if (!googleProjectSessionIsCurrent(sessao)) return;
                if (googleProjectCancelRequested) {
                    cancelarCriacaoProjetoGoogleNaUi(sessao);
                    return;
                }
                googleProjectOcrTappedField = true;
                googleProjectDiagnostics.record(SystemClock.elapsedRealtime(),
                        GoogleProjectDiagnostics.Stage.FIELD_GESTURE, GoogleProjectDiagnostics.Outcome.CONFIRMED);
                googleProjectOcrInFlight = false;
                googleProjectStatus = "filling_project_name";
                googleProjectMessage = "O OCR local tocou somente no valor do campo Nome do projeto; vou procurar o controle editável para preencher. Ainda não cliquei em Criar.";
                agendarAcompanhamentoProjetoGoogle(sessao, 650L);
            }

            @Override
            public void onCancelled(GestureDescription description) {
                googleProjectDiagnostics.record(SystemClock.elapsedRealtime(),
                        GoogleProjectDiagnostics.Stage.FIELD_GESTURE, GoogleProjectDiagnostics.Outcome.FAILED);
                finalizarOcrGoogleSemAlvo(sessao, "O Android cancelou o toque no campo; não tentei outro controle.");
            }
        }, principal);
        if (!enviado) {
            googleProjectDiagnostics.record(SystemClock.elapsedRealtime(),
                    GoogleProjectDiagnostics.Stage.FIELD_GESTURE, GoogleProjectDiagnostics.Outcome.REJECTED);
            finalizarOcrGoogleSemAlvo(sessao, "O Android recusou o toque visual; nenhum botão foi acionado.");
        }
    }

    private void finalizarOcrGoogleSemAlvo(long sessao, String mensagem) {
        if (!googleProjectSessionIsCurrent(sessao)) return;
        googleProjectOcrInFlight = false;
        if (googleProjectCancelRequested || !googleProjectAutomationActive()) return;
        googleProjectStatus = "filling_project_name";
        googleProjectMessage = mensagem;
        agendarAcompanhamentoProjetoGoogle(sessao, 500L);
    }

    private void coletarCamposProjeto(AccessibilityNodeInfo no,
                                      List<AccessibilityNodeInfo> rotulados,
                                      List<AccessibilityNodeInfo> editaveisVisiveis,
                                      int[] visitados, int profundidade) {
        if (no == null || profundidade > 22 || visitados[0]++ >= GOOGLE_MAX_NOS_AUTOMACAO) return;
        if (campoPodeReceberTexto(no) && no.isVisibleToUser() && no.isEnabled()) {
            AccessibilityNodeInfo copia = AccessibilityNodeInfo.obtain(no);
            editaveisVisiveis.add(copia);
            String etiquetas = normalizar(String.valueOf(no.getHintText()) + " "
                    + String.valueOf(no.getContentDescription()) + " " + String.valueOf(no.getViewIdResourceName()));
            boolean rotuladoComoNomeProjeto = etiquetas.contains("project name")
                    || etiquetas.contains("nome do projeto") || etiquetas.contains("project-name")
                    || etiquetas.contains("project_name");
            AccessibilityNodeInfo rotulo = no.getLabeledBy();
            if (rotulo != null) {
                try {
                    if (!rotulo.isEditable()) {
                        String textoRotulo = normalizar(String.valueOf(rotulo.getText()) + " "
                                + String.valueOf(rotulo.getContentDescription()));
                        rotuladoComoNomeProjeto |= textoRotulo.contains("project name")
                                || textoRotulo.contains("nome do projeto");
                    }
                } finally {
                    rotulo.recycle();
                }
            }
            if (rotuladoComoNomeProjeto) rotulados.add(AccessibilityNodeInfo.obtain(no));
        }
        int filhos = no.getChildCount();
        for (int i = 0; i < filhos && visitados[0] < GOOGLE_MAX_NOS_AUTOMACAO; i++) {
            AccessibilityNodeInfo filho = no.getChild(i);
            if (filho == null) continue;
            try {
                coletarCamposProjeto(filho, rotulados, editaveisVisiveis, visitados, profundidade + 1);
            } finally {
                filho.recycle();
            }
        }
    }

    private AccessibilityNodeInfo encontrarBotaoCriarProjeto(AccessibilityNodeInfo raiz, int[] visitados, int profundidade) {
        List<AccessibilityNodeInfo> correspondencias = new ArrayList<>();
        coletarBotoesCriarProjeto(raiz, visitados, profundidade, correspondencias);
        googleProjectDiagnostics.setCount(GoogleProjectDiagnostics.Counter.CREATE_BUTTONS,
                correspondencias.size());
        googleProjectDiagnostics.record(SystemClock.elapsedRealtime(),
                GoogleProjectDiagnostics.Stage.CREATE_BUTTON,
                correspondencias.size() == 1 ? GoogleProjectDiagnostics.Outcome.UNIQUE
                        : correspondencias.isEmpty() ? GoogleProjectDiagnostics.Outcome.NONE
                        : GoogleProjectDiagnostics.Outcome.AMBIGUOUS);
        if (correspondencias.size() != 1) {
            for (AccessibilityNodeInfo item : correspondencias) item.recycle();
            return null;
        }
        return correspondencias.get(0);
    }

    private void coletarBotoesCriarProjeto(AccessibilityNodeInfo no, int[] visitados, int profundidade,
                                            List<AccessibilityNodeInfo> correspondencias) {
        if (no == null || profundidade > 22 || visitados[0]++ >= GOOGLE_MAX_NOS_AUTOMACAO) return;
        if (no.isClickable()) {
            String rotulo = normalizar(String.valueOf(no.getText()) + " " + String.valueOf(no.getContentDescription()));
            if ("create".equals(rotulo) || "criar".equals(rotulo)
                    || "create project".equals(rotulo) || "criar projeto".equals(rotulo)) {
                correspondencias.add(AccessibilityNodeInfo.obtain(no));
            }
        }
        int filhos = no.getChildCount();
        for (int i = 0; i < filhos && visitados[0] < GOOGLE_MAX_NOS_AUTOMACAO; i++) {
            AccessibilityNodeInfo filho = no.getChild(i);
            if (filho == null) continue;
            try {
                coletarBotoesCriarProjeto(filho, visitados, profundidade + 1, correspondencias);
            } finally {
                filho.recycle();
            }
        }
    }

    private String extrairProjectIdGoogle(String texto) {
        Matcher matcher = GOOGLE_PROJECT_ID_VISIBLE.matcher(texto == null ? "" : texto);
        if (matcher.find()) return matcher.group(1).toLowerCase(Locale.ROOT);
        return "";
    }

    private void iniciarConversaNaUi(String app, String pacote) {
        if (instancia != this) return;
        if (sessaoAtiva) encerrarSessaoNaUi(null);
        sessaoAtiva = true;
        modoConversa = true;
        appDaConversa = app == null ? "" : app;
        sessaoAte = Long.MAX_VALUE;
        pacoteAlvo = pacote;
        nomeAppAlvo = nomeDoApp(pacote);
        youtubeReVancedConfirmado = pacoteYouTubeReVanced(pacote);
        if ("youtube".equals(appDaConversa)) {
            try {
                getSharedPreferences(PREFS, MODE_PRIVATE).edit()
                        .putLong(CHAVE_MIDIA_YOUTUBE_EM, System.currentTimeMillis()).apply();
            } catch (RuntimeException ignorado) {
                // Sem a marca, a conversa ainda vale enquanto este processo viver.
            }
        }
        envioPendente = null;
        rascunhoPendente = null;
        limparHistorico();
        limparDesinstalacaoPendente();
        contatoSelecionado = null;
        pedidoMediaId = null;
        resultadoMedia = null;
        consultaMediaAtual = null;
        indiceResultadoMediaAtual = -1;
        limparEscolhaResultadoPendente();
        principal.removeCallbacks(encerrarPorTempo);
    }

    private void iniciarBuscaContatoWhatsApp(String contato, String requestId, int tentativa) {
        if (!modoConversa || !estaAtiva() || !"whatsapp".equals(appDaConversa)
                || !pacoteWhatsApp(pacoteAlvo) || !pacoteAlvo.equals(pacoteEmPrimeiroPlano())) {
            NativeVoiceBridge.emitirInteracao(requestId, "selecionar-contato", false,
                    "WhatsApp não está em foco; não pesquisei nem selecionei contato.", contato, "");
            return;
        }
        AccessibilityNodeInfo raiz = obterRaizDoAppAlvo();
        if (raiz == null) {
            if (tentativa < 3) principal.postDelayed(() -> iniciarBuscaContatoWhatsApp(contato, requestId, tentativa + 1), 400L);
            else NativeVoiceBridge.emitirInteracao(requestId, "selecionar-contato", false,
                    "A tela de contatos do WhatsApp não ficou acessível; nada foi selecionado.", contato, "");
            return;
        }
        try {
            List<AccessibilityNodeInfo> campos = new ArrayList<>();
            coletarCamposDeBusca(raiz, campos, new int[]{0}, 0);
            if (campos.size() == 1) {
                AccessibilityNodeInfo campo = campos.get(0);
                try {
                    Bundle args = new Bundle();
                    args.putCharSequence(AccessibilityNodeInfo.ACTION_ARGUMENT_SET_TEXT_CHARSEQUENCE, contato);
                    campo.performAction(AccessibilityNodeInfo.ACTION_FOCUS);
                    if (!campo.performAction(AccessibilityNodeInfo.ACTION_SET_TEXT, args)) {
                        NativeVoiceBridge.emitirInteracao(requestId, "selecionar-contato", false,
                                "O campo de busca do WhatsApp recusou o nome; nenhum contato foi selecionado.", contato, "");
                        return;
                    }
                } finally { campo.recycle(); }
                principal.postDelayed(() -> selecionarResultadoContatoWhatsApp(contato, requestId, 0), 750L);
                return;
            }
            reciclar(campos);
            if (campos.size() > 1) {
                NativeVoiceBridge.emitirInteracao(requestId, "selecionar-contato", false,
                        "Encontrei mais de um campo de busca; não digitei o nome.", contato, "");
                return;
            }
            List<AccessibilityNodeInfo> botoes = new ArrayList<>();
            for (String rotulo : new String[]{"Pesquisar", "Buscar", "Search"}) {
                botoes = encontrarBotoesPorRotulo(raiz, rotulo);
                if (!botoes.isEmpty()) break;
            }
            if (botoes.size() == 1) {
                AccessibilityNodeInfo botao = botoes.get(0);
                boolean abriu = botao.performAction(AccessibilityNodeInfo.ACTION_CLICK);
                botao.recycle();
                if (abriu) {
                    principal.postDelayed(() -> iniciarBuscaContatoWhatsApp(contato, requestId, tentativa + 1), 450L);
                    return;
                }
            } else reciclar(botoes);
            NativeVoiceBridge.emitirInteracao(requestId, "selecionar-contato", false,
                    "Não encontrei uma busca única acessível do WhatsApp; nenhum contato foi selecionado.", contato, "");
        } finally { raiz.recycle(); }
    }

    private void selecionarResultadoContatoWhatsApp(String contato, String requestId, int tentativa) {
        if (!modoConversa || !estaAtiva() || !pacoteWhatsApp(pacoteAlvo)
                || !pacoteAlvo.equals(pacoteEmPrimeiroPlano())) {
            NativeVoiceBridge.emitirInteracao(requestId, "selecionar-contato", false,
                    "WhatsApp saiu de foco; não selecionei nenhum contato.", contato, "");
            return;
        }
        AccessibilityNodeInfo raiz = obterRaizDoAppAlvo();
        if (raiz == null) {
            if (tentativa < 3) principal.postDelayed(() -> selecionarResultadoContatoWhatsApp(contato, requestId, tentativa + 1), 350L);
            else NativeVoiceBridge.emitirInteracao(requestId, "selecionar-contato", false,
                    "Os resultados do WhatsApp não ficaram acessíveis; nada foi selecionado.", contato, "");
            return;
        }
        boolean clicado = false;
        try {
            List<AccessibilityNodeInfo> resultados = encontrarBotoesPorRotulo(raiz, contato);
            if (resultados.size() == 1) {
                AccessibilityNodeInfo resultado = resultados.get(0);
                clicado = resultado.performAction(AccessibilityNodeInfo.ACTION_CLICK);
                resultado.recycle();
            } else {
                reciclar(resultados);
            }
        } finally { raiz.recycle(); }
        if (!clicado) {
            NativeVoiceBridge.emitirInteracao(requestId, "selecionar-contato", false,
                    "Não encontrei um único resultado acessível com o nome exato; não selecionei contato algum.", contato, "");
            return;
        }
        principal.postDelayed(() -> verificarCabecalhoContatoWhatsApp(contato, requestId, 0), 350L);
    }

    private void verificarCabecalhoContatoWhatsApp(String contato, String requestId, int tentativa) {
        if (!modoConversa || !estaAtiva() || !pacoteWhatsApp(pacoteAlvo)
                || !pacoteAlvo.equals(pacoteEmPrimeiroPlano())) {
            NativeVoiceBridge.emitirInteracao(requestId, "selecionar-contato", false,
                    "WhatsApp saiu de foco; não preparei mensagem.", contato, "");
            return;
        }
        AccessibilityNodeInfo chat = obterRaizDoAppAlvo();
        if (chat == null) {
            if (tentativa < 3) principal.postDelayed(() -> verificarCabecalhoContatoWhatsApp(contato, requestId, tentativa + 1), 350L);
            else NativeVoiceBridge.emitirInteracao(requestId, "selecionar-contato", false,
                    "Não consegui validar o título do chat; não preparei mensagem.", contato, "");
            return;
        }
        String cabecalho;
        try { cabecalho = detectarCabecalho(chat); } finally { chat.recycle(); }
        if (!normalizar(cabecalho).equals(normalizar(contato))) {
            if (tentativa < 3) {
                principal.postDelayed(() -> verificarCabecalhoContatoWhatsApp(contato, requestId, tentativa + 1), 350L);
                return;
            }
            NativeVoiceBridge.emitirInteracao(requestId, "selecionar-contato", false,
                    "O título do chat não correspondeu exatamente ao nome solicitado; não preparei mensagem.", contato, "");
            return;
        }
        contatoSelecionado = contato;
        cabecalhoHistorico = cabecalho;
        NativeVoiceBridge.emitirInteracao(requestId, "selecionar-contato", true,
                "Contato único selecionado e título do chat conferido.", contato, "");
    }

    private void prepararMensagemWhatsAppNaUi(String texto, String requestId) {
        if (!modoConversa || !estaAtiva() || !pacoteWhatsApp(pacoteAlvo)
                || !pacoteAlvo.equals(pacoteEmPrimeiroPlano()) || contatoSelecionado == null) {
            NativeVoiceBridge.emitirInteracao(requestId, "preparar-mensagem", false,
                    "Não há um contato WhatsApp conferido em primeiro plano; nada foi inserido.", contatoSelecionado, texto);
            return;
        }
        AccessibilityNodeInfo raiz = obterRaizDoAppAlvo();
        if (raiz == null) {
            NativeVoiceBridge.emitirInteracao(requestId, "preparar-mensagem", false,
                    "A tela de mensagem não está acessível; nada foi inserido.", contatoSelecionado, texto);
            return;
        }
        String cabecalho;
        boolean inserido = false;
        String rotuloEnviar = "";
        try {
            cabecalho = detectarCabecalho(raiz);
            if (!normalizar(cabecalho).equals(normalizar(contatoSelecionado))) {
                NativeVoiceBridge.emitirInteracao(requestId, "preparar-mensagem", false,
                        "O chat aberto não corresponde ao contato conferido; nada foi inserido.", contatoSelecionado, texto);
                return;
            }
            AccessibilityNodeInfo campo = encontrarCampoEditavelUnico(raiz);
            if (campo == null || !textoDoCampo(campo).trim().isEmpty()) {
                if (campo != null) campo.recycle();
                NativeVoiceBridge.emitirInteracao(requestId, "preparar-mensagem", false,
                        "O campo de mensagem não é único e vazio; não substituí texto existente.", contatoSelecionado, texto);
                return;
            }
            try {
                Bundle args = new Bundle();
                args.putCharSequence(AccessibilityNodeInfo.ACTION_ARGUMENT_SET_TEXT_CHARSEQUENCE, texto);
                campo.performAction(AccessibilityNodeInfo.ACTION_FOCUS);
                inserido = campo.performAction(AccessibilityNodeInfo.ACTION_SET_TEXT, args);
            } finally { campo.recycle(); }
            if (inserido) rotuloEnviar = detectarBotaoDeEnvio();
        } finally { raiz.recycle(); }
        if (!inserido) {
            NativeVoiceBridge.emitirInteracao(requestId, "preparar-mensagem", false,
                    "O WhatsApp recusou o rascunho; nada foi enviado.", contatoSelecionado, texto);
            return;
        }
        if (!rotuloEnviar.isEmpty()) {
            envioPendente = new PendingSend(pacoteAlvo, rotuloEnviar, cabecalho, texto);
        } else {
            envioPendente = null; // revisão continua possível, envio permanece bloqueado.
        }
        NativeVoiceBridge.emitirInteracao(requestId, "preparar-mensagem", true,
                rotuloEnviar.isEmpty()
                        ? "Rascunho inserido no campo vazio. Não encontrei botão de envio único; o envio ficará bloqueado."
                        : "Rascunho inserido no campo vazio; ainda não enviado.", contatoSelecionado, texto);
    }

    static String extrairConsultaDeMidia(String frase) {
        String original = frase == null ? "" : frase.trim();
        String chave = original.toLowerCase(Locale.ROOT);
        String[] prefixos = {
                "jarvis, ", "jarvis ", "por favor, toque ", "por favor, toque em ", "por favor toque ", "por favor, ", "por favor ",
                "quero ouvir ", "quero escutar ", "quero tocar ", "quero assistir ", "quero ver ",
                "quero música de ", "quero musica de ", "quero vídeo ", "quero video ", "quero ", "queria ",
                "queria ouvir ", "queria escutar ", "quero uma música ", "quero uma musica ", "quero música ", "quero musica ",
                "gostaria de ouvir ", "gostaria de assistir ",
                "colocar pra tocar ", "coloca pra tocar ", "coloque pra tocar ", "bota pra tocar ", "bote pra tocar ",
                "toca o ", "tocar o ", "toque o ", "toca um ", "tocar um ", "toque um ",
                "colocar ", "coloca ", "colque ", "colcar ", "coloque ", "botar ", "bota ", "bote ",
                "toca ", "toque ", "tocar ", "ouvir ", "escutar ", "assistir ", "ver ", "reproduzir ",
                "buscar ", "pesquisar ", "procure por ", "procura por ", "procura só ", "pesquisa só ", "pesquisar só ", "busca só "
        };
        for (int rodada = 0; rodada < 2; rodada++) {
            boolean removeu = false;
            for (String prefixo : prefixos) {
                if (!chave.startsWith(prefixo)) continue;
                original = original.substring(prefixo.length()).trim();
                chave = original.toLowerCase(Locale.ROOT);
                removeu = true;
                break;
            }
            if (!removeu) break;
        }
        String[] limpadores = {"só o artista ", "so o artista ", "somente o artista ", "apenas o artista ",
                "o artista ", "artista ", "só ", "so ", "somente ", "apenas ", "outras músicas do ", "outras musicas do ", "outras músicas de ", "outras musicas de ",
                "outras músicas ", "outras musicas ", "músicas do artista ", "musicas do artista ",
                "músicas do ", "musicas do ", "músicas de ", "musicas de ", "músicas ", "musicas ",
                "uma música do ", "uma musica do ", "uma música de ", "uma musica de ",
                "música do ", "musica do ", "música de ", "musica de ", "a música do ", "a musica do ",
                "a música de ", "a musica de ", "uma música ", "a música ", "uma musica ", "a musica ",
                "música ", "musica ", "o vídeo do ", "o video do ", "um vídeo do ", "um video do ",
                "outros vídeos do ", "outros videos do ", "outros vídeos de ", "outros videos de ",
                "outros vídeos ", "outros videos ", "outro vídeo do ", "outro video do ",
                "vídeos do ", "videos do ", "vídeo do ", "video do ", "vídeo de ", "video de ",
                "o vídeo ", "um vídeo ", "vídeo ", "video ", "a faixa "};
        for (int rodada = 0; rodada < 2; rodada++) {
            boolean removeu = false;
            for (String artigo : limpadores) {
                if (!chave.startsWith(artigo)) continue;
                original = original.substring(artigo.length()).trim();
                chave = original.toLowerCase(Locale.ROOT);
                removeu = true;
                break;
            }
            if (!removeu) break;
        }
        return original.length() > 100 ? original.substring(0, 100).trim() : original;
    }

    private void executarComandoMediaNaUi(String comando, String requestId) {
        VoiceDiagnosticJournal.record(this, "acessibilidade", "comando_midia_recebido",
                "A camada de Acessibilidade começou a validar o alvo; texto do comando omitido.");
        if (!modoConversa || !estaAtiva() || pacoteAlvo == null || !pacoteAlvo.equals(pacoteEmPrimeiroPlano())) {
            VoiceDiagnosticJournal.record(this, "acessibilidade", "alvo_nao_validado",
                    "Conversa, sessão ou app em primeiro plano não corresponde ao alvo permitido.");
            JarvisListeningService.reportMediaResult(false);
            NativeVoiceBridge.emitirInteracao(requestId, "comando-midia", false,
                    "O app de mídia não está em foco; não executei o pedido.", "", "");
            return;
        }
        pedidoMediaId = requestId;
        VoiceDiagnosticJournal.setPhase(this, "acao_midia", "comando_midia_recebido");
        resultadoMedia = "Não reconheci um comando de mídia seguro; não acionei controles.";
        String chave = normalizar(comando);
        if (MediaResultChoice.isPlaylistRequest(chave)) {
            iniciarPlaylist(comando, requestId, 0);
            return;
        }
        int indiceEscolhido = MediaResultChoice.requestedIndex(chave);
        if (indiceEscolhido >= 0) {
            processarEscolhaResultadoPendente(requestId, comando, indiceEscolhido);
            return;
        }
        if (MediaResultChoice.isRepeatSearchCommand(chave)) {
            String consultaAnterior = consultaMediaAtual;
            if (consultaAnterior == null || consultaAnterior.trim().isEmpty()) {
                concluirComandoMedia(requestId, false,
                        "Ainda não tenho uma busca de mídia anterior para repetir. Diga o nome da música ou do vídeo.", comando);
                return;
            }
            VoiceDiagnosticJournal.record(this, "acessibilidade", "busca_anterior_repetida",
                    "Pedido explícito para repetir a última consulta de mídia; consulta omitida.");
            buscarEIniciarMusica(consultaAnterior, requestId, comando);
            return;
        }
        if (MediaResultChoice.isAnyMusicRequest(chave)) {
            VoiceDiagnosticJournal.record(this, "acessibilidade", "pedido_qualquer_musica_auto",
                    "O usuário autorizou escolha automática de um resultado musical nesta solicitação genérica.");
            buscarEIniciarMusica("musica", requestId, comando, true);
            return;
        }
        String categoria = contemAlgum(chave, "pausar", "pausa", "pause") ? "pausar"
                : contemAlgum(chave, "proxima", "próxima", "avancar", "avançar", "next", "pula", "pular", "troca", "trocar") ? "proxima"
                : contemAlgum(chave, "anterior", "voltar faixa", "previous") ? "anterior"
                : contemAlgum(chave, "abrir musica", "categoria musica", "mostrar musica") ? "categoria_musica"
                : "buscar_midia";
        VoiceDiagnosticJournal.record(this, "acessibilidade", "intent_" + categoria,
                "Intenção classificada localmente; termo/conteúdo omitido.");
        if (contemAlgum(chave, "pausar", "pausa", "pause")) controlarReproducao(false);
        else if (contemAlgum(chave, "continuar", "retomar", "reproduzir", "play", "tocar", "ouvir", "escutar", "assistir", "ver video")) {
            String termo = extrairConsultaDeMidia(comando);
            if (termo.isEmpty()) controlarReproducao(true);
            else {
                buscarEIniciarMusica(termo, requestId, comando);
                return;
            }
        } else if (contemAlgum(chave, "proxima", "próxima", "avancar", "avançar", "next", "pula", "pular", "pule", "troca", "trocar", "troque")) {
            if (consultaMediaAtual != null && !consultaMediaAtual.trim().isEmpty()) {
                buscarProximaOpcaoMedia(requestId, comando);
                return;
            }
            avancarFaixaMusical();
        }
        else if (contemAlgum(chave, "anterior", "voltar faixa", "previous")) voltarFaixaMusical();
        else if (contemAlgum(chave, "abrir musica", "categoria musica", "mostrar musica")) abrirCategoriaMusica();
        else {
            String termo = extrairConsultaDeMidia(comando);
            if (termo.isEmpty()) termo = comando;
            buscarEIniciarMusica(termo, requestId, comando);
            return;
        }
        principal.postDelayed(() -> {
            if (!requestId.equals(pedidoMediaId)) return;
            String resultado = resultadoMedia == null ? "O comando terminou sem confirmação; confira a tela do app." : resultadoMedia;
            JarvisListeningService.reportMediaResult(true);
            NativeVoiceBridge.emitirInteracao(requestId, "comando-midia", true, resultado, "", comando);
            pedidoMediaId = null;
        }, 1700L);
    }

    /** Search the requested title, then tap its uniquely matching visible result. */
    /**
     * Playlist: procura o nome na tela atual, abre "Biblioteca/Você" uma vez se
     * precisar, toca no item encontrado e só então aciona Aleatório ou Reproduzir tudo.
     * Nenhum toque por coordenadas e nenhuma repetição automática da busca.
     */
    private void iniciarPlaylist(String comando, String requestId, int tentativa) {
        if (!requestId.equals(pedidoMediaId)) return;
        if (!modoConversa || !estaAtiva() || pacoteAlvo == null || !pacoteAlvo.equals(pacoteEmPrimeiroPlano())) {
            concluirComandoMedia(requestId, false,
                    "O YouTube ReVanced não está em foco; não abri nenhuma playlist.", comando);
            return;
        }
        String chave = normalizar(comando);
        String nome = MediaResultChoice.playlistName(comando);
        boolean aleatorio = MediaResultChoice.playlistShuffle(chave);
        if (nome.isEmpty()) {
            VoiceDiagnosticJournal.record(this, "acessibilidade", "playlist_sem_nome",
                    "Pedido de playlist sem nome reconhecível; nenhum toque foi feito.");
            concluirComandoMedia(requestId, false,
                    "Entendi que é uma playlist, mas não peguei o nome. Diga, por exemplo: tocar a playlist 0.1 no modo aleatório.",
                    comando);
            return;
        }
        if (tentativa == 0) {
            VoiceDiagnosticJournal.record(this, "acessibilidade", "playlist_pedido_recebido",
                    "Pedido de playlist reconhecido; nome omitido; modo aleatório=" + (aleatorio ? "sim" : "não") + ".");
        }
        AccessibilityNodeInfo raiz = obterRaizDoAppAlvo();
        if (raiz == null) {
            if (tentativa < 2) {
                principal.postDelayed(() -> iniciarPlaylist(comando, requestId, tentativa + 1), 900L);
                return;
            }
            concluirComandoMedia(requestId, false,
                    "Não consegui ler a tela do YouTube para procurar a playlist; não toquei em nada.", comando);
            return;
        }
        try {
            AccessibilityNodeInfo item = encontrarItemDePlaylist(raiz, nome);
            if (item != null) {
                boolean tocado = item.performAction(AccessibilityNodeInfo.ACTION_CLICK);
                item.recycle();
                if (tocado) {
                    VoiceDiagnosticJournal.record(this, "acessibilidade", "playlist_aberta_por_nome",
                            "O item de playlist visível foi encontrado pelo nome e o ACTION_CLICK foi aceito.");
                    principal.postDelayed(() -> reproduzirPlaylistAberta(comando, requestId, aleatorio, 0), 1400L);
                    return;
                }
                VoiceDiagnosticJournal.record(this, "acessibilidade", "playlist_toque_recusado",
                        "O app recusou o ACTION_CLICK no item da playlist; nenhuma outra ação foi feita.");
            }
            if (tentativa == 0 && abrirAbaBiblioteca(raiz)) {
                VoiceDiagnosticJournal.record(this, "acessibilidade", "playlist_aba_biblioteca_aberta",
                        "A playlist não estava visível; abri a aba Biblioteca/Você por rótulo para listar as playlists.");
                principal.postDelayed(() -> iniciarPlaylist(comando, requestId, 1), 1300L);
                return;
            }
            if (tentativa < 2) {
                principal.postDelayed(() -> iniciarPlaylist(comando, requestId, tentativa + 1), 1000L);
                return;
            }
            VoiceDiagnosticJournal.record(this, "acessibilidade", "playlist_nao_encontrada",
                    "Nenhum item clicável com o nome da playlist ficou visível; não toquei em nada.");
            concluirComandoMedia(requestId, false,
                    "Não encontrei a playlist ‘" + limitar(nome, 60) + "’ na tela do YouTube. Não toquei em nada e não repeti a busca.",
                    comando);
        } catch (Throwable erro) {
            VoiceDiagnosticJournal.record(this, "acessibilidade", "falha_interna_recuperada_playlist",
                    "A procura da playlist foi interrompida por uma exceção interna; o serviço continuou ativo.");
            concluirComandoMedia(requestId, false,
                    "Tive uma falha interna ao procurar a playlist; nada foi tocado.", comando);
        } finally {
            raiz.recycle();
        }
    }

    private void reproduzirPlaylistAberta(String comando, String requestId, boolean aleatorio, int tentativa) {
        if (!requestId.equals(pedidoMediaId)) return;
        AccessibilityNodeInfo raiz = obterRaizDoAppAlvo();
        if (raiz == null) {
            if (tentativa < 2) {
                principal.postDelayed(() -> reproduzirPlaylistAberta(comando, requestId, aleatorio, tentativa + 1), 900L);
                return;
            }
            concluirComandoMedia(requestId, false,
                    "Abri a playlist, mas não consegui ler os controles para iniciar a reprodução.", comando);
            return;
        }
        try {
            String[] rotulos = aleatorio
                    ? new String[]{"Aleatório", "Aleatorio", "Shuffle", "Reproduzir tudo", "Play all"}
                    : new String[]{"Reproduzir tudo", "Play all", "Aleatório", "Aleatorio", "Shuffle"};
            for (String rotulo : rotulos) {
                List<AccessibilityNodeInfo> botoes = encontrarBotoesPorRotulo(raiz, rotulo);
                if (botoes.isEmpty()) continue;
                midiaAtivaAntesDoClique = audioDeMidiaAtivo();
                boolean acionado = botoes.get(0).performAction(AccessibilityNodeInfo.ACTION_CLICK);
                reciclar(botoes);
                if (acionado) {
                    VoiceDiagnosticJournal.record(this, "acessibilidade", "playlist_reproducao_acionada",
                            "Controle da playlist acionado por rótulo (" + (aleatorio ? "aleatório/embaralhar" : "reproduzir tudo") + "); playback ainda será verificado.");
                    principal.postDelayed(() -> confirmarPlaylist(comando, requestId, 0), 1600L);
                    return;
                }
            }
            if (tentativa < 2) {
                principal.postDelayed(() -> reproduzirPlaylistAberta(comando, requestId, aleatorio, tentativa + 1), 900L);
                return;
            }
            concluirComandoMedia(requestId, false,
                    "Abri a playlist, mas não achei o botão de reproduzir nem de aleatório; não toquei em outro item.", comando);
        } catch (Throwable erro) {
            VoiceDiagnosticJournal.record(this, "acessibilidade", "falha_interna_recuperada_playlist_botao",
                    "A leitura dos controles da playlist falhou por exceção interna; o serviço continuou ativo.");
            concluirComandoMedia(requestId, false,
                    "Tive uma falha interna ao iniciar a playlist; confira a tela do YouTube.", comando);
        } finally {
            raiz.recycle();
        }
    }

    private void confirmarPlaylist(String comando, String requestId, int tentativa) {
        if (!requestId.equals(pedidoMediaId)) return;
        boolean playerAtivo = controlePausarVisivel();
        boolean audioNovo = audioDeMidiaAtivo() && !midiaAtivaAntesDoClique;
        if (!playerAtivo && !audioNovo && tentativa < 3) {
            principal.postDelayed(() -> confirmarPlaylist(comando, requestId, tentativa + 1), 800L);
            return;
        }
        if (playerAtivo || audioNovo) {
            VoiceDiagnosticJournal.record(this, "acessibilidade",
                    playerAtivo ? "playlist_reproducao_confirmada_pelo_player" : "playlist_reproducao_confirmada_pelo_audio",
                    "Playlist iniciada e reprodução observada depois do toque; nada foi inferido do toque isolado.");
            String nome = limitar(MediaResultChoice.playlistName(comando), 60);
            concluirComandoMedia(requestId, true, true,
                    "Playlist ‘" + nome + "’ tocando, senhor.", comando);
            return;
        }
        VoiceDiagnosticJournal.record(this, "acessibilidade", "playlist_reproducao_nao_confirmada",
                "A playlist foi aberta e o controle acionado, mas não apareceu Pausar nem áudio novo; não declarei reprodução.");
        concluirComandoMedia(requestId, false,
                "Abri a playlist e acionei o controle, mas não consegui confirmar que a reprodução começou; confira a tela do YouTube.",
                comando);
    }

    private boolean abrirAbaBiblioteca(AccessibilityNodeInfo raiz) {
        for (String rotulo : new String[]{"Biblioteca", "Library", "Você", "You"}) {
            List<AccessibilityNodeInfo> abas = encontrarBotoesPorRotulo(raiz, rotulo);
            if (abas.size() != 1) {
                reciclar(abas);
                continue;
            }
            boolean aberta = abas.get(0).performAction(AccessibilityNodeInfo.ACTION_CLICK);
            reciclar(abas);
            if (aberta) return true;
        }
        return false;
    }

    private AccessibilityNodeInfo encontrarItemDePlaylist(AccessibilityNodeInfo no, String nome) {
        return encontrarItemDePlaylist(no, nome, new int[]{0}, 0);
    }

    private AccessibilityNodeInfo encontrarItemDePlaylist(AccessibilityNodeInfo no, String nome,
                                                          int[] contagem, int profundidade) {
        if (no == null || contagem[0]++ >= MAX_NOS || profundidade > 40) return null;
        try {
            if (no.isVisibleToUser() && no.isEnabled() && no.isClickable()
                    && !no.isEditable() && !no.isPassword()) {
                String rotulo = normalizar(rotuloDoNo(no));
                if (!rotulo.isEmpty() && rotulo.length() <= 120 && rotulo.contains(nome)
                        && !MediaResultChoice.isNavigationOrShelfLabel(rotulo)) {
                    return AccessibilityNodeInfo.obtain(no);
                }
            }
            for (int i = 0; i < no.getChildCount(); i++) {
                AccessibilityNodeInfo filho = no.getChild(i);
                if (filho == null) continue;
                try {
                    AccessibilityNodeInfo achado = encontrarItemDePlaylist(filho, nome, contagem, profundidade + 1);
                    if (achado != null) return achado;
                } finally {
                    filho.recycle();
                }
            }
        } catch (RuntimeException ignorado) {
            return null;
        }
        return null;
    }

    private void buscarEIniciarMusica(String termo, String requestId, String comandoOriginal) {
        // 0.105.92 — “coloca/toca <nome>” quer a primeira opção da lista, não uma
        // pergunta. A lista viva continua disponível para “segunda opção”.
        buscarEIniciarMusica(termo, requestId, comandoOriginal, true);
    }

    private void buscarEIniciarMusica(String termo, String requestId, String comandoOriginal,
                                      boolean selecaoAutomaticaAutorizada) {
        limparEscolhaResultadoPendente();
        if (termo == null || termo.trim().isEmpty()) {
            concluirComandoMedia(requestId, false, "Não identifiquei o nome da música; não pesquisei nem iniciei reprodução.", comandoOriginal);
            return;
        }
        consultaMediaAtual = termo.trim();
        consultaMediaAtualizadaEm = SystemClock.elapsedRealtime();
        indiceResultadoMediaAtual = -1;
        nivelConteinerMedia = 0;
        buscarOpcaoDaConsulta(consultaMediaAtual, 0, requestId, comandoOriginal, selecaoAutomaticaAutorizada);
    }

    private void buscarProximaOpcaoMedia(String requestId, String comandoOriginal) {
        if (consultaMediaAtual == null || consultaMediaAtual.trim().isEmpty()) {
            avancarFaixaMusical();
            return;
        }
        int proximoIndice = indiceResultadoMediaAtual + 1;
        VoiceDiagnosticJournal.record(this, "acessibilidade", "solicitada_proxima_opcao_" + proximoIndice,
                "Pedido da próxima opção; vou reler a lista atual sem reenviar a pesquisa.");
        selecionarResultadoDaBusca(consultaMediaAtual, comandoOriginal, requestId, 0, proximoIndice,
                true, null, false);
    }

    private void buscarOpcaoDaConsulta(String termo, int indice, String requestId, String comandoOriginal) {
        buscarOpcaoDaConsulta(termo, indice, requestId, comandoOriginal, false);
    }

    private void buscarOpcaoDaConsulta(String termo, int indice, String requestId, String comandoOriginal,
                                       boolean selecaoAutomaticaAutorizada) {
        pesquisarMusica(termo, true, enviado -> {
            if (!requestId.equals(pedidoMediaId)) return;
            if (!enviado) {
                concluirComandoMedia(requestId, false, resultadoMedia == null
                        ? "Não consegui enviar a busca; nenhuma música foi iniciada."
                        : resultadoMedia, comandoOriginal);
                return;
            }
            principal.postDelayed(() -> selecionarResultadoDaBusca(termo, comandoOriginal, requestId, 0, indice,
                    indice > 0, null, selecaoAutomaticaAutorizada), 750L);
        });
    }

    private void processarEscolhaResultadoPendente(String requestId, String comandoOriginal, int indice) {
        if (consultaMediaAguardandoEscolha != null) {
            if (SystemClock.elapsedRealtime() >= escolhaResultadoExpiraEm) {
                limparEscolhaResultadoPendente();
                concluirComandoMedia(requestId, false,
                        "A lista de escolha expirou; não toquei em nada nem repeti a pesquisa.", comandoOriginal);
                return;
            }
            // Não validar o ordinal pelo tamanho da lista capturada antes da rolagem:
            // uma nova página/mais variações pode ter aparecido. A seleção será
            // limitada contra a lista acessível atual em selecionarResultadoDaBusca.
            String termoPendente = consultaMediaAguardandoEscolha;
            List<String> assinaturasEsperadas = new ArrayList<>(assinaturasResultadosAguardandoEscolha);
            VoiceDiagnosticJournal.record(this, "acessibilidade", "escolha_resultado_recebida_" + indice,
                    "Escolha ordinal explícita recebida enquanto havia uma lista pendente; texto omitido.");
            selecionarResultadoDaBusca(termoPendente, comandoOriginal, requestId, 0, indice, true,
                    assinaturasEsperadas, false);
            return;
        }

        // Um resultado único pode ter recebido ACTION_CLICK sem que a tela
        // confirmasse a navegação. A fala ordinal explícita autoriza uma nova
        // avaliação somente da lista viva da busca recente, nunca uma nova busca.
        long agora = SystemClock.elapsedRealtime();
        if (!MediaResultChoice.canReevaluateCurrentQuery(consultaMediaAtual, agora,
                consultaMediaAtualizadaEm, VALIDADE_CONFIRMACAO_MS)) {
            VoiceDiagnosticJournal.record(this, "acessibilidade", "escolha_ordinal_sem_busca_recente",
                    "Escolha ordinal recebida sem busca recente elegível; nenhum clique foi feito.");
            concluirComandoMedia(requestId, false,
                    "Não há uma busca recente elegível para essa escolha. Não repeti a pesquisa nem toquei em nada.", comandoOriginal);
            return;
        }
        VoiceDiagnosticJournal.record(this, "acessibilidade", "escolha_ordinal_reavalia_lista_atual_" + indice,
                "Escolha explícita sem pergunta pendente; vou validar o ordinal somente contra resultados acessíveis atuais, sem reenviar busca.");
        selecionarResultadoDaBusca(consultaMediaAtual, comandoOriginal, requestId, 0, indice, true, null, false);
    }

    // Nenhuma falha interna deve fechar o app: a exceção vira resposta falada.
    private void selecionarResultadoDaBusca(String termo, String comandoOriginal, String requestId,
                                             int tentativa, int indiceDesejado, boolean escolhaExplicita,
                                             List<String> assinaturasEsperadas,
                                             boolean selecaoAutomaticaAutorizada) {
        try {
            selecionarResultadoDaBuscaInterno(termo, comandoOriginal, requestId, tentativa, indiceDesejado,
                    escolhaExplicita, assinaturasEsperadas, selecaoAutomaticaAutorizada);
        } catch (Throwable erro) {
            VoiceDiagnosticJournal.record(this, "acessibilidade", "falha_interna_recuperada_selecao",
                    "A seleção foi interrompida por uma exceção interna; o serviço continuou ativo.");
            try {
                concluirComandoMedia(requestId, false,
                        "Tive uma falha interna ao mexer na lista e parei sem repetir a busca. A interface continua funcionando.",
                        comandoOriginal);
            } catch (Throwable ignorado) {
                // Mesmo a resposta pode falhar; o importante é não derrubar o serviço.
            }
        }
    }

    private void selecionarResultadoDaBuscaInterno(String termo, String comandoOriginal, String requestId,
                                             int tentativa, int indiceDesejado, boolean escolhaExplicita,
                                             List<String> assinaturasEsperadas,
                                             boolean selecaoAutomaticaAutorizada) {
        if (!requestId.equals(pedidoMediaId)) return;
        if (!modoConversa || !estaAtiva() || pacoteAlvo == null || !pacoteAlvo.equals(pacoteEmPrimeiroPlano())) {
            concluirComandoMedia(requestId, false,
                    "A busca foi enviada, mas o YouTube ReVanced deixou de estar em foco; não selecionei um resultado.", comandoOriginal);
            return;
        }
        // A entrada da busca (teclado/sugestões) não é uma lista de faixas. Clicar
        // nela reabre a pesquisa e faz sumir as opções de música, então esperar sem tocar.
        if (tecladoDeBuscaVisivel() || sugestoesDeBuscaVisiveis()) {
            VoiceDiagnosticJournal.record(this, "acessibilidade", "entrada_busca_ainda_visivel_sem_clique",
                    "Teclado ou sugestões da busca ainda estão visíveis; aguardei a lista de resultados sem tocar.");
            if (tentativa < MAX_TENTATIVAS_LISTA_MIDIA) {
                principal.postDelayed(() -> selecionarResultadoDaBusca(termo, comandoOriginal, requestId,
                        tentativa + 1, indiceDesejado, escolhaExplicita, assinaturasEsperadas,
                        selecaoAutomaticaAutorizada), 600L);
                return;
            }
            VoiceDiagnosticJournal.record(this, "acessibilidade", "lista_nao_confirmada_sem_clique",
                    "A interface permaneceu na entrada da busca; não toquei em sugestão nem reenviei a pesquisa.");
            concluirComandoMedia(requestId, false,
                    "A pesquisa foi enviada, mas a tela continuou nas sugestões da busca; não toquei em nenhuma opção nem repeti a pesquisa.",
                    comandoOriginal);
            return;
        }
        AccessibilityNodeInfo raiz = obterRaizDoAppAlvo();
        if (raiz != null && !raiz.refresh()) {
            raiz.recycle();
            raiz = obterRaizDoAppAlvo();
        }
        if (raiz == null) {
            if (assinaturasEsperadas != null) limparEscolhaResultadoPendente();
            VoiceDiagnosticJournal.record(this, "acessibilidade", "arvore_indisponivel",
                    "O app alvo não forneceu uma árvore de Acessibilidade legível nesta tentativa.");
            concluirComandoMedia(requestId, false, "Não consegui reler a lista para verificar sua escolha; não toquei em nenhum resultado.", comandoOriginal);
            return;
        }
        String chaveTermo = normalizar(termo);
        List<AccessibilityNodeInfo> correspondencias = new ArrayList<>();
        boolean listaEstrutural;
        try {
            // A lista de faixas muda a cada pesquisa e os títulos não precisam
            // conter literalmente o termo digitado (ex.: "300 no site" → "300 no 7").
            // Reconhecer primeiro os cards pela estrutura de metadados de vídeo.
            int[] diagnostico = new int[4]; // 0 metadados, 1 sem clicável, 2 clicável sem título, 3 nós visitados
            coletarResultadosEstruturais(raiz, chaveTermo, correspondencias, new int[]{0}, 0, false, diagnostico);
            listaEstrutural = !correspondencias.isEmpty();
            if (!listaEstrutural) {
                coletarResultadosCorrespondentes(raiz, chaveTermo, correspondencias, new int[]{0}, 0, false);
                VoiceDiagnosticJournal.record(this, "acessibilidade",
                        "estrutura_sem_resultados_metadados_" + diagnostico[0]
                                + "_sem_clicavel_" + diagnostico[1] + "_clicavel_sem_titulo_" + diagnostico[2]
                                + "_nos_" + diagnostico[3],
                        "A varredura da lista terminou sem candidatos; os contadores separam árvore incompleta de card sem título legível. Nenhum título foi salvo.");
            }
        } finally {
            raiz.recycle();
        }
        removerResultadosDuplicadosPorTitulo(correspondencias, chaveTermo);
        ordenarResultadosDaBusca(correspondencias);
        VoiceDiagnosticJournal.record(this, "acessibilidade", "resultados_visiveis_" + correspondencias.size(),
                "Contagem de resultados acessíveis da busca; títulos incluídos apenas no diagnóstico opt-in.");
        if (listaEstrutural) {
            VoiceDiagnosticJournal.record(this, "acessibilidade", "lista_musicas_reconhecida_por_estrutura",
                    "Cards de vídeo identificados por título e metadados de visualizações, sem exigir que o título contenha o termo digitado.");
        }
        List<String> titulosVisiveis = new ArrayList<>();
        for (AccessibilityNodeInfo resultadoVisivel : correspondencias) {
            String titulo = tituloDoResultado(resultadoVisivel, chaveTermo);
            if (titulo != null && !titulo.trim().isEmpty()) titulosVisiveis.add(titulo.trim());
        }
        VoiceDiagnosticJournal.recordMediaTitles(this, "resultados YouTube", titulosVisiveis);
        List<String> assinaturasAtuais = assinaturaDosResultados(correspondencias, chaveTermo);
        if (assinaturasEsperadas != null && !assinaturasEsperadas.equals(assinaturasAtuais)) {
            // A escolha ordinal explícita vale para a lista viva da mesma consulta.
            // Rolar a tela altera os limites e os itens visíveis; isso não deve virar
            // um bloqueio pedindo nova autorização. Abaixo, o índice é validado
            // contra os candidatos atuais e só então é clicado.
            VoiceDiagnosticJournal.record(this, "acessibilidade", "lista_reavaliada_apos_mudanca",
                    "A lista acessível mudou após a pergunta; apliquei a escolha ordinal explícita aos resultados visíveis atuais da mesma consulta.");
        }
        // Um único candidato logo após o envio pode ser uma sugestão transitória da busca.
        // Sem escolha explícita ou autorização genérica, releio uma única vez (600 ms)
        // antes de clicar, sem repetir isso em todos os ciclos de espera da lista.
        if (correspondencias.size() == 1 && !escolhaExplicita && !selecaoAutomaticaAutorizada
                && tentativa == 0) {
            reciclar(correspondencias);
            principal.postDelayed(() -> selecionarResultadoDaBusca(termo, comandoOriginal, requestId,
                    tentativa + 1, indiceDesejado, escolhaExplicita, assinaturasEsperadas,
                    selecaoAutomaticaAutorizada), 600L);
            return;
        }
        if (indiceDesejado == 0 && MediaResultChoice.shouldAskBeforeClick(correspondencias.size(),
                escolhaExplicita || selecaoAutomaticaAutorizada || listaEstrutural)) {
            solicitarEscolhaResultado(requestId, termo, correspondencias, assinaturasAtuais, comandoOriginal);
            return;
        }
        if (correspondencias.size() <= indiceDesejado && tentativa < MAX_TENTATIVAS_LISTA_MIDIA) {
            reciclar(correspondencias);
            principal.postDelayed(() -> selecionarResultadoDaBusca(termo, comandoOriginal, requestId,
                    tentativa + 1, indiceDesejado, escolhaExplicita, assinaturasEsperadas,
                    selecaoAutomaticaAutorizada), 600L);
            return;
        }
        if (correspondencias.isEmpty() || indiceDesejado >= correspondencias.size()) {
            int quantidade = correspondencias.size();
            reciclar(correspondencias);
            VoiceDiagnosticJournal.record(this, "acessibilidade", "opcao_solicitada_indisponivel_" + indiceDesejado,
                    "A opção pedida não existe entre os resultados acessíveis; nenhum clique foi feito.");
            // 0.105.92 — a usuária não quer ouvir o texto técnico do que falhou:
            // o detalhe fica no journal e a fala é curta.
            concluirComandoMedia(requestId, false, quantidade == 0
                    ? "Não consegui abrir a música agora, senhor."
                    : "Não achei essa opção agora, senhor.", comandoOriginal);
            return;
        }
        limparEscolhaResultadoPendente();
        AccessibilityNodeInfo resultado = correspondencias.get(indiceDesejado);
        String tituloEscolhido = tituloDoResultado(resultado, chaveTermo).trim();
        // Estado observável antes do toque: só aceito o áudio ativo como prova de
        // reprodução quando ele começa depois do clique nesta tentativa.
        midiaAtivaAntesDoClique = audioDeMidiaAtivo();
        boolean tocado = resultado.performAction(AccessibilityNodeInfo.ACTION_CLICK);
        if (tocado) {
            VoiceDiagnosticJournal.record(this, "acessibilidade",
                    selecaoAutomaticaAutorizada ? "toque_automatico_aceito" : "toque_aceito",
                    "ACTION_CLICK solicitado no candidato de resultado; seleção ainda não confirmada.");
        } else {
            VoiceDiagnosticJournal.record(this, "acessibilidade", "toque_recusado",
                    "O app recusou o ACTION_CLICK do candidato; título omitido.");
        }
        reciclar(correspondencias);
        if (tocado) indiceResultadoMediaAtual = indiceDesejado;
        if (!tocado) {
            concluirComandoMedia(requestId, false, "Encontrei um candidato à faixa, mas o app recusou o toque; não confirmei seleção nem reprodução.", comandoOriginal);
            return;
        }
        principal.postDelayed(() -> verificarResultadoTocado(termo, comandoOriginal, requestId, indiceDesejado,
                tituloEscolhido, selecaoAutomaticaAutorizada, tocado, false, 0), 1100L);
    }

    private void verificarResultadoTocado(String termo, String comandoOriginal, String requestId,
                                          int indiceDesejado, String tituloEscolhido,
                                          boolean selecaoAutomaticaAutorizada,
                                          boolean cliqueAceito, boolean playlistIniciada, int tentativa) {
        try {
            verificarResultadoTocadoInterno(termo, comandoOriginal, requestId, indiceDesejado, tituloEscolhido,
                    selecaoAutomaticaAutorizada, cliqueAceito, playlistIniciada, tentativa);
        } catch (Throwable erro) {
            VoiceDiagnosticJournal.record(this, "acessibilidade", "falha_interna_recuperada_confirmacao",
                    "A confirmação do player foi interrompida por uma exceção interna; o serviço continuou ativo.");
            try {
                concluirComandoMedia(requestId, false,
                        "Tive uma falha interna ao conferir o player; não afirmo que a reprodução começou.",
                        comandoOriginal);
            } catch (Throwable ignorado) {
                // Sem derrubar o serviço por causa da resposta.
            }
        }
    }

    private void verificarResultadoTocadoInterno(String termo, String comandoOriginal, String requestId,
                                          int indiceDesejado, String tituloEscolhido,
                                          boolean selecaoAutomaticaAutorizada,
                                          boolean cliqueAceito, boolean playlistIniciada, int tentativa) {
        if (!requestId.equals(pedidoMediaId)) return;
        boolean tecladoVisivel = tecladoDeBuscaVisivel();
        boolean sugestoesVisiveis = sugestoesDeBuscaVisiveis();
        boolean playerAtivo = controlePausarVisivel();
        boolean audioIniciadoAposToque = audioDeMidiaAtivo() && !midiaAtivaAntesDoClique;
        // 0.105.94 — “menos é mais” abriu a playlist “TRILHA - Parte 1 (Ao Vivo)”
        // e o fluxo parou nela (prints de 02:43). Álbum/playlist/trilha é contêiner:
        // desce um nível e toca a primeira faixa. Sem faixa acionável, sai da página,
        // rola e toca a primeira opção abaixo do contêiner.
        boolean telaDeColecao = cliqueAceito && !tecladoVisivel && !sugestoesVisiveis
                && !playerAtivo && !audioIniciadoAposToque && paginaDeConteinerVisivel();
        if (telaDeColecao) {
            VoiceDiagnosticJournal.record(this, "acessibilidade",
                    "conteiner_de_midia_aberto_nivel_" + nivelConteinerMedia,
                    "A tela aberta é álbum/playlist/trilha, não uma faixa; vou tocar a primeira faixa da lista.");
            String tituloFaixa = nivelConteinerMedia < MAX_DESCIDAS_CONTEINER
                    ? tocarPrimeiraOpcaoDeLista(termo, null, "conteiner_primeira_faixa")
                    : null;
            if (tituloFaixa != null) {
                nivelConteinerMedia++;
                principal.postDelayed(() -> verificarResultadoTocado(termo, comandoOriginal, requestId,
                        indiceDesejado, tituloFaixa, selecaoAutomaticaAutorizada, cliqueAceito,
                        playlistIniciada, 0), 1300L);
                return;
            }
            sairDoConteinerETocarOpcaoAbaixo(termo, comandoOriginal, requestId, tituloEscolhido,
                    selecaoAutomaticaAutorizada);
            return;
        }
        boolean confirmadoPeloPlayer = MediaResultSelection.wasConfirmed(
                cliqueAceito, tecladoVisivel, sugestoesVisiveis, playerAtivo);
        // Reprodução em segundo plano: o ReVanced toca sem expor o player na árvore
        // do app. O fluxo de áudio de mídia ativo é um sinal observável do sistema,
        // e só vale quando começou depois deste toque.
        boolean confirmadoPeloAudio = cliqueAceito && !tecladoVisivel && !sugestoesVisiveis
                && audioIniciadoAposToque;
        // Última etapa honesta: a busca saiu da tela e a página do vídeo abriu,
        // mesmo sem controle de player acessível. Isso confirma a abertura, não o áudio.
        boolean paginaVideoAberta = cliqueAceito && !tecladoVisivel && !sugestoesVisiveis
                && !confirmadoPeloPlayer && !confirmadoPeloAudio && paginaDeVideoVisivel();
        if (!confirmadoPeloPlayer && !confirmadoPeloAudio && !paginaVideoAberta && tentativa > 0
                && cliqueAceito && !tecladoVisivel && !sugestoesVisiveis && paginaDeCanalVisivel()) {
            VoiceDiagnosticJournal.record(this, "acessibilidade", "pagina_de_canal_aberta_sem_video",
                    "O toque abriu a página de um canal, não um vídeo; nada foi declarado como reprodução.");
            concluirComandoMedia(requestId, false,
                    "O toque abriu a página de um canal, não um vídeo; não confirmei reprodução.", comandoOriginal);
            return;
        }
        if (!confirmadoPeloPlayer && !confirmadoPeloAudio && !paginaVideoAberta) {
            if (tentativa < MAX_TENTATIVAS_CONFIRMACAO_RESULTADO) {
                principal.postDelayed(() -> verificarResultadoTocado(termo, comandoOriginal, requestId,
                        indiceDesejado, tituloEscolhido, selecaoAutomaticaAutorizada, cliqueAceito,
                        playlistIniciada, tentativa + 1), INTERVALO_CONFIRMACAO_RESULTADO_MS);
                return;
            }
            boolean buscaAindaVisivel = tecladoVisivel || sugestoesVisiveis;
            if (!buscaAindaVisivel) {
                VoiceDiagnosticJournal.record(this, "acessibilidade", "player_fora_da_arvore_acessivel",
                        "A tela saiu da busca, mas não apareceu Pausar na árvore, não houve áudio novo e a página do vídeo não foi reconhecida; não declarei seleção nem reprodução.");
            }
            VoiceDiagnosticJournal.record(this, "acessibilidade",
                    buscaAindaVisivel ? "selecao_nao_confirmada_busca_visivel" : "selecao_nao_confirmada_sem_player",
                    buscaAindaVisivel
                            ? "Após aguardar a transição, a interface ainda expõe teclado/sugestões de busca; não declarei seleção nem playback."
                            : "Após aguardar a transição, não encontrei confirmação acessível de player; não declarei seleção nem playback.");
            concluirComandoMedia(requestId, false,
                    buscaAindaVisivel
                            ? "A tela continuou na busca depois do toque; não confirmei a seleção nem a reprodução. Não vou repetir a busca nem tocar em outro resultado sem sua autorização."
                            : "O toque foi aceito, mas ainda não encontrei o controle do player para confirmar a reprodução. Não vou repetir a busca nem tocar em outro resultado sem sua autorização.",
                    comandoOriginal);
            return;
        }
        String codigoSelecao = selecaoAutomaticaAutorizada
                ? "resultado_automatico_selecionado"
                : (indiceDesejado == 0 ? "primeira_opcao_selecionada" : "opcao_seguinte_selecionada_" + indiceDesejado);
        if (confirmadoPeloPlayer) {
            VoiceDiagnosticJournal.record(this, "acessibilidade", codigoSelecao,
                    playlistIniciada
                            ? "O controle Reproduzir tudo foi aceito e o player mostrou Pausar; reprodução confirmada."
                            : "O player mostrou Pausar após o clique; reprodução confirmada.");
        } else if (confirmadoPeloAudio) {
            VoiceDiagnosticJournal.record(this, "acessibilidade", "reproducao_confirmada_por_audio_em_segundo_plano",
                    "O sistema passou a reportar fluxo de áudio de mídia ativo depois deste toque; o player roda em segundo plano e não expõe Pausar na árvore. Reprodução confirmada pelo áudio, não pelo toque.");
        } else {
            VoiceDiagnosticJournal.record(this, "acessibilidade", "pagina_video_aberta_sem_player_acessivel",
                    "A busca saiu da tela e a página do vídeo abriu, mas não apareceu Pausar nem áudio novo; declarei apenas a abertura, sem afirmar reprodução.");
        }
        // 0.105.90 — a usuária pediu silêncio depois de um fluxo que deu certo.
        // O detalhe técnico continua nos journals; a fala fica curta e só aparece
        // quando algo não foi confirmado.
        boolean reproduzindo = confirmadoPeloPlayer || confirmadoPeloAudio;
        String tituloLimpo = tituloEscolhido == null ? "" : tituloEscolhido.trim();
        String nomeCurto = tituloLimpo.isEmpty() ? "" : " ‘" + limitar(tituloLimpo, 70) + "’";
        String mensagem;
        if (reproduzindo) {
            mensagem = (tituloLimpo.isEmpty() ? "Tocando agora, senhor." : "Tocando " + nomeCurto + ", senhor.");
        } else {
            mensagem = "Abri a página do vídeo, mas não consigo afirmar que o áudio já começou.";
        }
        concluirComandoMedia(requestId, true, reproduzindo, mensagem, comandoOriginal);
    }

    private boolean audioDeMidiaAtivo() {
        try {
            AudioManager audio = (AudioManager) getSystemService(Context.AUDIO_SERVICE);
            return audio != null && audio.isMusicActive();
        } catch (RuntimeException ignorado) {
            return false;
        }
    }

    /**
     * 0.105.90 — o print de 01:02 mostrou o JARVIS declarando “página do vídeo”
     * numa página de canal, onde só existia “Inscrever-se”. Página de canal não
     * é vídeo e nunca confirma reprodução.
     */
    private boolean paginaDeCanalVisivel() {
        AccessibilityNodeInfo raiz = obterRaizDoAppAlvo();
        if (raiz == null) return false;
        try {
            for (String rotulo : new String[]{"Curtir", "Like", "Compartilhar", "Share", "Salvar", "Comentários", "Comments"}) {
                List<AccessibilityNodeInfo> acoes = encontrarBotoesPorRotulo(raiz, rotulo);
                if (!acoes.isEmpty()) {
                    reciclar(acoes);
                    return false; // ações de vídeo presentes: não é só o cabeçalho do canal
                }
            }
            for (String rotulo : new String[]{"YouTube Music", "Ver canal", "View channel"}) {
                List<AccessibilityNodeInfo> achados = encontrarBotoesPorRotulo(raiz, rotulo);
                if (!achados.isEmpty()) {
                    reciclar(achados);
                    return true;
                }
            }
            return false;
        } catch (RuntimeException ignorado) {
            return false;
        } finally {
            raiz.recycle();
        }
    }

    private boolean paginaDeVideoVisivel() {
        AccessibilityNodeInfo raiz = obterRaizDoAppAlvo();
        if (raiz == null) return false;
        if (paginaDeCanalVisivel()) return false;
        try {
            for (String rotulo : new String[]{"Curtir", "Like", "Compartilhar", "Share",
                    "Inscrever-se", "Subscribe", "Salvar", "Comentários", "Comments"}) {
                List<AccessibilityNodeInfo> achados = encontrarBotoesPorRotulo(raiz, rotulo);
                if (!achados.isEmpty()) {
                    reciclar(achados);
                    return true;
                }
            }
            return false;
        } catch (RuntimeException ignorado) {
            return false;
        } finally {
            raiz.recycle();
        }
    }


    /**
     * 0.105.94 — página de álbum/playlist/trilha: o botão “Reproduzir tudo” é a
     * assinatura mais segura, e a linha “Álbum · 9 vídeos · 67.380 visualizações”
     * cobre as telas que não expõem o botão. A lista de resultados da busca não
     * exibe nenhuma das duas, então não há falso positivo ali.
     */
    private boolean paginaDeConteinerVisivel() {
        AccessibilityNodeInfo raiz = obterRaizDoAppAlvo();
        if (raiz == null) return false;
        try {
            List<AccessibilityNodeInfo> botoes = new ArrayList<>();
            for (String rotulo : new String[]{"Reproduzir tudo", "Play all", "Reproducir todo"}) {
                botoes = encontrarBotoesPorRotulo(raiz, rotulo);
                if (!botoes.isEmpty()) break;
            }
            if (!botoes.isEmpty()) {
                reciclar(botoes);
                return true;
            }
            return contemLinhaDeColecao(raiz, new int[]{0}, 0);
        } catch (RuntimeException ignorado) {
            return false;
        } finally {
            raiz.recycle();
        }
    }

    private boolean contemLinhaDeColecao(AccessibilityNodeInfo no, int[] contagem, int profundidade) {
        if (no == null || contagem[0]++ >= MAX_NOS_RESULTADOS || profundidade > 40) return false;
        try {
            if (no.isVisibleToUser() && MediaResultChoice.isCollectionMetadataLine(rotuloDoNo(no))) return true;
            for (int i = 0; i < no.getChildCount(); i++) {
                AccessibilityNodeInfo filho = no.getChild(i);
                if (filho == null) continue;
                try {
                    if (contemLinhaDeColecao(filho, contagem, profundidade + 1)) return true;
                } finally {
                    filho.recycle();
                }
            }
        } catch (RuntimeException ignorado) {
            // Nó invalidado no meio da leitura; seguir com o resto.
        }
        return false;
    }

    /**
     * Toca a primeira opção de uma lista de faixas na tela (a primeira da trilha,
     * ou a primeira abaixo do contêiner quando ele falhou). Devolve o título
     * tocado, ou null quando nada foi aceito.
     */
    private String tocarPrimeiraOpcaoDeLista(String termo, String tituloIgnorado, String codigoJournal) {
        AccessibilityNodeInfo raiz = obterRaizDoAppAlvo();
        if (raiz == null) return null;
        List<AccessibilityNodeInfo> cards = new ArrayList<>();
        try {
            coletarResultadosEstruturais(raiz, normalizar(termo), cards, new int[]{0}, 0, false, new int[4]);
        } catch (RuntimeException ignorado) {
            // Segue com os cards já coletados.
        } finally {
            raiz.recycle();
        }
        try {
            ordenarResultadosDaBusca(cards);
            String chaveIgnorada = normalizar(tituloIgnorado);
            for (AccessibilityNodeInfo card : cards) {
                // O cabeçalho do álbum também traz “67.380 visualizações”; ele não é
                // faixa e seria o primeiro candidato da própria página do contêiner.
                if (cardDescreveColecao(card)) continue;
                String titulo = tituloDoResultado(card, normalizar(termo));
                if (titulo == null || titulo.trim().isEmpty()) continue;
                String escolhido = titulo.trim();
                if (!chaveIgnorada.isEmpty() && normalizar(escolhido).equals(chaveIgnorada)) continue;
                midiaAtivaAntesDoClique = audioDeMidiaAtivo();
                boolean tocado = card.performAction(AccessibilityNodeInfo.ACTION_CLICK);
                VoiceDiagnosticJournal.record(this, "acessibilidade",
                        codigoJournal + "_" + (tocado ? "aceita" : "recusada"),
                        "ACTION_CLICK na primeira opção da lista aberta; título salvo apenas no diagnóstico opt-in.");
                // Um card pode recusar o clique e o seguinte aceitar; só desiste
                // depois de percorrer a lista visível.
                if (tocado) return escolhido;
            }
            VoiceDiagnosticJournal.record(this, "acessibilidade", codigoJournal + "_sem_opcao_acionavel",
                    "A lista aberta não ofereceu nenhuma faixa clicável; não toquei em nada.");
            return null;
        } finally {
            reciclar(cards);
        }
    }

    /**
     * Sem faixa acionável dentro do contêiner: sai da página, rola a tela uma vez
     * e toca a primeira opção abaixo do álbum/playlist/trilha — o que a usuária
     * pediu em 02:47.
     */
    private void sairDoConteinerETocarOpcaoAbaixo(String termo, String comandoOriginal, String requestId,
                                                  String tituloConteiner, boolean selecaoAutomaticaAutorizada) {
        boolean voltou = performGlobalAction(GLOBAL_ACTION_BACK);
        VoiceDiagnosticJournal.record(this, "acessibilidade",
                "conteiner_saida_" + (voltou ? "aceita" : "recusada") + "_para_opcao_abaixo",
                "Saí da página do contêiner para procurar a primeira opção abaixo dele; nenhuma faixa foi tocada ainda.");
        principal.postDelayed(() -> procurarOpcaoAbaixoDoConteiner(termo, comandoOriginal, requestId,
                tituloConteiner, selecaoAutomaticaAutorizada, 0), 1400L);
    }

    private void procurarOpcaoAbaixoDoConteiner(String termo, String comandoOriginal, String requestId,
                                                String tituloConteiner, boolean selecaoAutomaticaAutorizada,
                                                int rolagens) {
        if (!requestId.equals(pedidoMediaId)) return;
        if (pacoteAlvo == null || !pacoteAlvo.equals(pacoteEmPrimeiroPlano())) {
            concluirComandoMedia(requestId, false, "Não consegui abrir a música agora, senhor.", comandoOriginal);
            return;
        }
        if (paginaDeConteinerVisivel()) {
            VoiceDiagnosticJournal.record(this, "acessibilidade", "conteiner_ainda_aberto_apos_volta",
                    "A página do contêiner continuou aberta depois do BACK; parei sem tocar em outra tela.");
            concluirComandoMedia(requestId, false, "Não consegui abrir a música agora, senhor.", comandoOriginal);
            return;
        }
        String titulo = tocarPrimeiraOpcaoDeLista(termo, tituloConteiner, "conteiner_opcao_abaixo");
        if (titulo != null) {
            principal.postDelayed(() -> verificarResultadoTocado(termo, comandoOriginal, requestId, 0,
                    titulo, selecaoAutomaticaAutorizada, true, false, 0), 1300L);
            return;
        }
        if (rolagens < 1 && rolarConteudoParaBaixo()) {
            VoiceDiagnosticJournal.record(this, "acessibilidade", "conteiner_lista_rolada_para_baixo",
                    "Nenhuma opção abaixo do contêiner estava visível; rolei a lista uma vez.");
            principal.postDelayed(() -> procurarOpcaoAbaixoDoConteiner(termo, comandoOriginal, requestId,
                    tituloConteiner, selecaoAutomaticaAutorizada, rolagens + 1), 1200L);
            return;
        }
        VoiceDiagnosticJournal.record(this, "acessibilidade", "conteiner_sem_faixa_nem_opcao_abaixo",
                "O contêiner abriu sem faixa acionável e a lista abaixo não ofereceu outra música; parei sem novo toque.");
        concluirComandoMedia(requestId, false, "Não consegui abrir a música agora, senhor.", comandoOriginal);
    }

    /** Um card cuja subárvore descreve álbum/playlist/trilha é cabeçalho, não faixa. */
    private boolean cardDescreveColecao(AccessibilityNodeInfo card) {
        return contemLinhaDeColecao(card, new int[]{0}, 0);
    }

    /** Rolagem por ação de acessibilidade no nó rolável — sem gesto por coordenada. */
    private boolean rolarConteudoParaBaixo() {
        AccessibilityNodeInfo raiz = obterRaizDoAppAlvo();
        if (raiz == null) return false;
        try {
            AccessibilityNodeInfo rolavel = procurarNoRolavel(raiz, new int[]{0}, 0);
            if (rolavel == null) return false;
            try {
                return rolavel.performAction(AccessibilityNodeInfo.ACTION_SCROLL_FORWARD);
            } finally {
                rolavel.recycle();
            }
        } catch (RuntimeException ignorado) {
            return false;
        } finally {
            raiz.recycle();
        }
    }

    private AccessibilityNodeInfo procurarNoRolavel(AccessibilityNodeInfo no, int[] contagem, int profundidade) {
        if (no == null || contagem[0]++ >= MAX_NOS_RESULTADOS || profundidade > 40) return null;
        try {
            if (no.isVisibleToUser() && no.isScrollable()) return AccessibilityNodeInfo.obtain(no);
            for (int i = 0; i < no.getChildCount(); i++) {
                AccessibilityNodeInfo filho = no.getChild(i);
                if (filho == null) continue;
                try {
                    AccessibilityNodeInfo achado = procurarNoRolavel(filho, contagem, profundidade + 1);
                    if (achado != null) return achado;
                } finally {
                    filho.recycle();
                }
            }
        } catch (RuntimeException ignorado) {
            // Segue com os demais nós.
        }
        return null;
    }

    /**
     * 0.105.94 — o acionamento automático de “Reproduzir tudo” saiu do fluxo:
     * a usuária decidiu que, ao abrir um álbum/playlist/trilha, o JARVIS toca a
     * primeira faixa da lista. O método fica como utilidade para telas de coleção
     * sem lista exposta e é exercitado pelos contratos; nenhum rótulo de ação é
     * tocado no caminho normal.
     */
    private boolean acionarReproduzirTudoSeDisponivel() {
        AccessibilityNodeInfo raiz = obterRaizDoAppAlvo();
        if (raiz == null) return false;
        try {
            List<AccessibilityNodeInfo> botoes = new ArrayList<>();
            for (String rotulo : new String[]{"Reproduzir tudo", "Play all", "Reproducir todo"}) {
                botoes = encontrarBotoesPorRotulo(raiz, rotulo);
                if (!botoes.isEmpty()) break;
            }
            if (botoes.size() != 1) {
                reciclar(botoes);
                return false;
            }
            AccessibilityNodeInfo botao = botoes.get(0);
            boolean acionado = botao.performAction(AccessibilityNodeInfo.ACTION_CLICK);
            botao.recycle();
            if (acionado) {
                VoiceDiagnosticJournal.record(this, "acessibilidade", "playlist_reproduzir_tudo_aceito",
                        "Na página aberta do resultado, ACTION_CLICK em Reproduzir tudo foi aceito; playback ainda será verificado.");
            }
            return acionado;
        } finally {
            raiz.recycle();
        }
    }

    /** Um mesmo título pode aparecer em nós diferentes ao subir a árvore; mantém o primeiro. */
    private void removerResultadosDuplicadosPorTitulo(List<AccessibilityNodeInfo> resultados, String chaveTermo) {
        if (resultados.size() < 2) return;
        List<String> vistos = new ArrayList<>();
        List<AccessibilityNodeInfo> mantidos = new ArrayList<>();
        for (AccessibilityNodeInfo no : resultados) {
            String chave = normalizar(tituloDoResultado(no, chaveTermo));
            if (!chave.isEmpty() && vistos.contains(chave)) {
                no.recycle();
                continue;
            }
            if (!chave.isEmpty()) vistos.add(chave);
            mantidos.add(no);
        }
        resultados.clear();
        resultados.addAll(mantidos);
    }

    private List<String> assinaturaDosResultados(List<AccessibilityNodeInfo> resultados, String chaveTermo) {
        List<String> assinaturas = new ArrayList<>();
        for (AccessibilityNodeInfo resultado : resultados) {
            Rect limites = new Rect();
            resultado.getBoundsInScreen(limites);
            String rotulo = normalizar(tituloDoResultado(resultado, chaveTermo));
            String id = resultado.getViewIdResourceName();
            assinaturas.add(rotulo + "|" + (id == null ? "" : id) + "|" + limites.flattenToString());
        }
        return assinaturas;
    }

    private String tituloDoResultado(AccessibilityNodeInfo no, String chaveTermo) {
        try {
            String proprio = rotuloDoNo(no);
            if (MediaResultChoice.isVideoTitleCandidate(proprio, chaveTermo)) return proprio;
            String titulo = encontrarTituloEmSubarvore(no, chaveTermo, new int[]{0}, 0);
            if (titulo != null) return titulo;
            // 0.105.93 — reserva: o texto mais longo do card que não seja metadado
            // nem duração. É o que permite falar “Tocando ‘Set dos Casados…’” mesmo
            // quando o título tem emoji, “|” ou outro ruído que o filtro recusa.
            String reserva = textoDeTituloDoCard(no, chaveTermo);
            return reserva != null ? reserva : proprio;
        } catch (RuntimeException ignorado) {
            return "";
        }
    }

    private String encontrarTituloEmSubarvore(AccessibilityNodeInfo no, String chaveTermo,
                                              int[] contagem, int profundidade) {
        String[] melhor = new String[]{null};
        coletarMelhorTitulo(no, chaveTermo, melhor, contagem, profundidade);
        return melhor[0];
    }

    /**
     * 0.105.92 — o primeiro texto válido do card podia ser um rótulo curto de
     * interface, e não o título. Agora fica o texto válido mais longo, que é o
     * título de verdade (“Set dos Casados - MC Kevin, Davi, Hariel…”).
     */
    private void coletarMelhorTitulo(AccessibilityNodeInfo no, String chaveTermo, String[] melhor,
                                     int[] contagem, int profundidade) {
        if (no == null || contagem[0]++ >= MAX_NOS_TITULO || profundidade > 10) return;
        String rotulo = rotuloDoNo(no);
        if (no.isVisibleToUser() && MediaResultChoice.isVideoTitleCandidate(rotulo, chaveTermo)) {
            String limpo = rotulo.trim();
            if (melhor[0] == null || limpo.length() > melhor[0].length()) melhor[0] = limpo;
        }
        for (int i = 0; i < no.getChildCount(); i++) {
            AccessibilityNodeInfo filho = no.getChild(i);
            if (filho == null) continue;
            try {
                coletarMelhorTitulo(filho, chaveTermo, melhor, contagem, profundidade + 1);
            } catch (RuntimeException ignorado) {
                // Nó invalidado durante a leitura; não propagar falha ao serviço.
            } finally {
                filho.recycle();
            }
        }
    }

    /**
     * Texto de reserva para o título: o mais longo do card que não seja
     * metadados de vídeo, duração, sugestão de busca ou rótulo de ação.
     */
    private String textoDeTituloDoCard(AccessibilityNodeInfo no, String chaveTermo) {
        String[] melhor = new String[]{null};
        coletarTextoSemFiltro(no, chaveTermo, melhor, new int[]{0}, 0);
        return melhor[0];
    }

    private void coletarTextoSemFiltro(AccessibilityNodeInfo no, String chaveTermo, String[] melhor,
                                       int[] contagem, int profundidade) {
        if (no == null || contagem[0]++ >= MAX_NOS_TITULO || profundidade > 10) return;
        if (no.isVisibleToUser()) {
            String rotulo = rotuloDoNo(no);
            if (rotulo != null) {
                String limpo = rotulo.trim();
                boolean descartavel = limpo.isEmpty()
                        || limpo.length() < 4
                        || MediaResultChoice.isVideoMetadataLine(limpo)
                        || MediaResultChoice.isDurationLabel(limpo)
                        || MediaResultChoice.isSearchSuggestionLabel(limpo)
                        || MediaResultChoice.isNavigationOrShelfLabel(limpo)
                        || limpo.equalsIgnoreCase(chaveTermo);
                if (!descartavel && (melhor[0] == null || limpo.length() > melhor[0].length())) {
                    melhor[0] = limpo;
                }
            }
        }
        for (int i = 0; i < no.getChildCount(); i++) {
            AccessibilityNodeInfo filho = no.getChild(i);
            if (filho == null) continue;
            try {
                coletarTextoSemFiltro(filho, chaveTermo, melhor, contagem, profundidade + 1);
            } catch (RuntimeException ignorado) {
                // Nó invalidado durante a leitura; seguir com os demais.
            } finally {
                filho.recycle();
            }
        }
    }

    private void solicitarEscolhaResultado(String requestId, String termo,
                                            List<AccessibilityNodeInfo> resultados,
                                            List<String> assinaturas, String comandoOriginal) {
        int quantidade = resultados.size();
        reciclar(resultados);
        consultaMediaAguardandoEscolha = termo;
        assinaturasResultadosAguardandoEscolha = new ArrayList<>(assinaturas);
        escolhaResultadoExpiraEm = SystemClock.elapsedRealtime() + 90_000L;
        VoiceDiagnosticJournal.record(this, "acessibilidade", "resultados_ambiguos_" + quantidade,
                "Há mais de um resultado acessível; nenhum candidato foi clicado.");
        VoiceDiagnosticJournal.record(this, "acessibilidade", "escolha_resultado_solicitada",
                "Pergunta ordinal enviada ao usuário; a lista fica pendente temporariamente em memória.");
        String[] ordinais = {"primeira", "segunda", "terceira", "quarta"};
        StringBuilder instrucoes = new StringBuilder();
        StringBuilder listaDeResultados = new StringBuilder();
        for (int i = 0; i < quantidade && i < ordinais.length; i++) {
            if (i > 0) {
                instrucoes.append(i == quantidade - 1 ? " ou " : ", ");
                listaDeResultados.append("; ");
            }
            instrucoes.append("‘coloque a ").append(ordinais[i]).append(" opção’");
            String titulo = tituloDoResultado(resultados.get(i), normalizar(termo));
            if (titulo == null || titulo.trim().isEmpty()) titulo = "título não legível";
            listaDeResultados.append(ordinais[i]).append(": ‘").append(limitar(titulo.trim(), 90)).append("’");
        }
        String mensagem = "Encontrei " + quantidade + " resultados acessíveis, nesta ordem: "
                + listaDeResultados + ". Qual você quer? Diga "
                + instrucoes + ". Ainda não selecionei nenhuma faixa.";
        definirEstado(mensagem);
        if (!JarvisListeningService.reportMediaChoicePending()) {
            limparEscolhaResultadoPendente();
            String semEscuta = mensagem + " A escuta contínua não está ativa; não vou aceitar um ordinal sem ouvir você. Volte ao JARVIS e inicie a conversa novamente.";
            VoiceDiagnosticJournal.record(this, "acessibilidade", "lista_ordinal_sem_escuta_ativa",
                    "A lista não foi armada para seleção porque o serviço de conversa não confirmou escuta ativa.");
            NativeVoiceBridge.emitirInteracao(requestId, "comando-midia", false, semEscuta, "", comandoOriginal);
            if (leitorPronto) falarEmPartes(semEscuta);
            pedidoMediaId = null;
            return;
        }
        if (!anunciarEscolhaResultado(mensagem, requestId)) {
            limparEscolhaResultadoPendente();
            JarvisListeningService.reportMediaChoiceUnavailable();
            String semVoz = mensagem + " Não consegui ler a lista em voz alta. Nenhuma opção foi selecionada; volte ao JARVIS para conferir antes de escolher.";
            VoiceDiagnosticJournal.record(this, "acessibilidade", "lista_ordinal_voz_offline_indisponivel",
                    "A lista não foi armada para seleção porque o anúncio offline falhou.");
            NativeVoiceBridge.emitirInteracao(requestId, "comando-midia", false, semVoz, "", comandoOriginal);
            pedidoMediaId = null;
            return;
        }
        NativeVoiceBridge.emitirInteracao(requestId, "comando-midia", false, mensagem, "", comandoOriginal);
        pedidoMediaId = null;
    }

    private void limparEscolhaResultadoPendente() {
        consultaMediaAguardandoEscolha = null;
        assinaturasResultadosAguardandoEscolha.clear();
        escolhaResultadoExpiraEm = 0L;
    }

    private void ordenarResultadosDaBusca(List<AccessibilityNodeInfo> resultados) {
        Collections.sort(resultados, (primeiro, segundo) -> {
            Rect limitesPrimeiro = new Rect();
            Rect limitesSegundo = new Rect();
            primeiro.getBoundsInScreen(limitesPrimeiro);
            segundo.getBoundsInScreen(limitesSegundo);
            int porTopo = Integer.compare(limitesPrimeiro.top, limitesSegundo.top);
            return porTopo != 0 ? porTopo : Integer.compare(limitesPrimeiro.left, limitesSegundo.left);
        });
    }

    private void adicionarResultadoUnico(AccessibilityNodeInfo candidato, List<AccessibilityNodeInfo> encontrados) {
        Rect limites = new Rect();
        candidato.getBoundsInScreen(limites);
        for (AccessibilityNodeInfo existente : encontrados) {
            Rect limitesExistentes = new Rect();
            existente.getBoundsInScreen(limitesExistentes);
            if (!limites.isEmpty() && limites.equals(limitesExistentes)) return;
        }
        encontrados.add(AccessibilityNodeInfo.obtain(candidato));
    }

    static boolean isSearchSuggestionResourceId(String resourceId) {
        String id = resourceId == null ? "" : resourceId.toLowerCase(Locale.ROOT);
        String[] marcadoresDeSugestao = {
                "search_suggestion", "suggestion_item", "query_suggestion",
                "search_history", "recent_search", "typeahead"
        };
        for (String marcador : marcadoresDeSugestao) if (id.contains(marcador)) return true;
        return false;
    }

    private boolean sugestoesDeBuscaVisiveis() {
        AccessibilityNodeInfo raiz = obterRaizDoAppAlvo();
        if (raiz == null) return true;
        try {
            return contemSugestaoVisivel(raiz, new int[]{0}, 0);
        } finally {
            raiz.recycle();
        }
    }

    private boolean contemSugestaoVisivel(AccessibilityNodeInfo no, int[] contagem, int profundidade) {
        if (no == null || contagem[0]++ >= MAX_NOS || profundidade > 40) return false;
        if (no.isVisibleToUser() && isSearchSuggestionResourceId(no.getViewIdResourceName())) return true;
        for (int i = 0; i < no.getChildCount(); i++) {
            AccessibilityNodeInfo filho = no.getChild(i);
            if (filho == null) continue;
            try {
                if (contemSugestaoVisivel(filho, contagem, profundidade + 1)) return true;
            } finally {
                filho.recycle();
            }
        }
        return false;
    }

    private boolean resultadoContemConsulta(String rotulo, String termo) {
        String chaveRotulo = normalizar(rotulo);
        String chaveTermo = normalizar(termo);
        if (chaveRotulo.isEmpty() || chaveTermo.isEmpty()) return false;
        if (chaveRotulo.contains(chaveTermo)) return true;
        String compactoRotulo = chaveRotulo.replace(" ", "");
        String compactoTermo = chaveTermo.replace(" ", "");
        return compactoTermo.length() >= 4 && compactoRotulo.contains(compactoTermo);
    }

    private void coletarResultadosEstruturais(AccessibilityNodeInfo no, String chaveTermo,
                                              List<AccessibilityNodeInfo> encontrados,
                                              int[] contagem, int profundidade, boolean dentroDeSugestao,
                                              int[] diagnostico) {
        if (no == null || contagem[0]++ >= MAX_NOS_RESULTADOS
                || profundidade > MAX_PROFUNDIDADE_RESULTADOS || encontrados.size() > 3) return;
        diagnostico[3]++;
        boolean dentroDeSugestaoAtual = dentroDeSugestao
                || isSearchSuggestionResourceId(no.getViewIdResourceName());
        if (!dentroDeSugestaoAtual && no.isVisibleToUser()
                && MediaResultChoice.isVideoMetadataLine(rotuloDoNo(no))) {
            diagnostico[0]++;
            AccessibilityNodeInfo candidato = ancestralClicavelDoResultado(no, chaveTermo, diagnostico);
            if (candidato != null) {
                adicionarResultadoUnico(candidato, encontrados);
                candidato.recycle();
            }
        }
        for (int i = 0; i < no.getChildCount() && encontrados.size() <= 3; i++) {
            AccessibilityNodeInfo filho = no.getChild(i);
            if (filho == null) continue;
            try {
                coletarResultadosEstruturais(filho, chaveTermo, encontrados, contagem,
                        profundidade + 1, dentroDeSugestaoAtual, diagnostico);
            } catch (RuntimeException ignorado) {
                // Nó filho invalidado pela atualização da tela; seguir com os demais.
            } finally {
                filho.recycle();
            }
        }
    }

    /**
     * 0.105.93 — o relatório de 05:18 mostrou `metadados_3 … clicavel_sem_titulo_3`:
     * os três cards foram encontrados, o card clicável existia, mas nenhum título
     * passava no filtro estrito e todos eram descartados. A presença de
     * “visualizações” já é a assinatura de um card de vídeo (canal usa “inscritos”,
     * sugestão usa “Editar sugestão”, ação usa “Menu de ações”). Então:
     * 1) título válido → aceita;
     * 2) sem título válido, mas com texto legível que não é rótulo de ação → aceita;
     * 3) sem texto nenhum → aceita mesmo assim, contando no diagnóstico.
     */
    private AccessibilityNodeInfo ancestralClicavelDoResultado(AccessibilityNodeInfo no, String chaveTermo,
                                                                int[] diagnostico) {
        AccessibilityNodeInfo atual = AccessibilityNodeInfo.obtain(no);
        try {
            for (int nivel = 0; atual != null && nivel <= 8; nivel++) {
                if (isSearchSuggestionResourceId(atual.getViewIdResourceName())
                        || MediaResultChoice.isSearchSuggestionLabel(rotuloDoNo(atual))) {
                    return null;
                }
                if (atual.isVisibleToUser() && atual.isEnabled() && atual.isClickable()
                        && !atual.isEditable() && !atual.isPassword()) {
                    String titulo = tituloDoResultado(atual, chaveTermo);
                    if (MediaResultChoice.isVideoTitleCandidate(titulo, chaveTermo)) {
                        return AccessibilityNodeInfo.obtain(atual);
                    }
                    if (titulo != null && !titulo.trim().isEmpty()
                            && !MediaResultChoice.isNavigationOrShelfLabel(titulo)) {
                        diagnostico[2]++;
                        return AccessibilityNodeInfo.obtain(atual);
                    }
                    diagnostico[2]++;
                    return AccessibilityNodeInfo.obtain(atual);
                }
                AccessibilityNodeInfo pai = atual.getParent();
                atual.recycle();
                atual = pai;
            }
            diagnostico[1]++;
            return null;
        } catch (RuntimeException ignorado) {
            return null;
        } finally {
            if (atual != null) atual.recycle();
        }
    }


    private void coletarResultadosCorrespondentes(AccessibilityNodeInfo no, String termo,
                                                    List<AccessibilityNodeInfo> encontrados,
                                                    int[] contagem, int profundidade,
                                                    boolean dentroDeSugestao) {
        if (no == null || contagem[0]++ >= MAX_NOS || profundidade > 40 || encontrados.size() > 3) return;
        boolean dentroDeSugestaoAtual = dentroDeSugestao
                || isSearchSuggestionResourceId(no.getViewIdResourceName());
        if (!dentroDeSugestaoAtual && no.isVisibleToUser() && !no.isEditable() && !no.isPassword() && !termo.isEmpty()
                && !MediaResultChoice.isSearchSuggestionLabel(rotuloDoNo(no))
                && !MediaResultChoice.isQueryEchoCandidate(rotuloDoNo(no), termo)
                && resultadoContemConsulta(rotuloDoNo(no), termo)) {
            AccessibilityNodeInfo candidato = AccessibilityNodeInfo.obtain(no);
            try {
                // The title text is often inside a clickable result card whose own
                // label is empty. Walk only to its nearest clickable ancestor.
                for (int nivel = 0; candidato != null && nivel <= 8; nivel++) {
                    // Some YouTube versions expose the editable query as a clickable
                    // item labelled "Editar sugestão …" without a suggestion-like ID,
                    // or whose text merely repeats the typed query. Stop climbing here
                    // instead of treating that action as a video card.
                    if (isSearchSuggestionResourceId(candidato.getViewIdResourceName())
                            || MediaResultChoice.isSearchSuggestionLabel(rotuloDoNo(candidato))
                            || MediaResultChoice.isQueryEchoCandidate(rotuloDoNo(candidato), termo)) {
                        candidato.recycle();
                        candidato = null;
                        break;
                    }
                    if (candidato.isVisibleToUser() && candidato.isEnabled() && candidato.isClickable()
                            && !candidato.isEditable() && !candidato.isPassword()) {
                        adicionarResultadoUnico(candidato, encontrados);
                        break;
                    }
                    AccessibilityNodeInfo pai = candidato.getParent();
                    candidato.recycle();
                    candidato = pai;
                }
            } finally {
                if (candidato != null) candidato.recycle();
            }
        }
        for (int i = 0; i < no.getChildCount() && encontrados.size() <= 3; i++) {
            AccessibilityNodeInfo filho = no.getChild(i);
            if (filho == null) continue;
            try {
                coletarResultadosCorrespondentes(filho, termo, encontrados, contagem, profundidade + 1,
                        dentroDeSugestaoAtual);
            } finally {
                filho.recycle();
            }
        }
    }

    private boolean controlePausarVisivel() {
        if (contemControlePausarNaRaiz(obterRaizDoAppAlvo())) return true;
        // Em alguns apps de mídia o controle Pausar fica apenas no mini-player
        // da aba de notificações, fora da árvore do app em primeiro plano.
        return contemControlePausarNaJanelaDeNotificacao();
    }

    private boolean contemControlePausarNaRaiz(AccessibilityNodeInfo raiz) {
        if (raiz == null) return false;
        try {
            for (String rotulo : new String[]{"Pausar", "Pause", "Pause video", "Pausar vídeo"}) {
                List<AccessibilityNodeInfo> controles = encontrarBotoesPorRotulo(raiz, rotulo);
                if (!controles.isEmpty()) {
                    reciclar(controles);
                    return true;
                }
            }
            return false;
        } finally {
            raiz.recycle();
        }
    }

    private boolean contemControlePausarNaJanelaDeNotificacao() {
        List<AccessibilityWindowInfo> janelas = getWindows();
        if (janelas == null) return false;
        boolean encontrado = false;
        try {
            for (AccessibilityWindowInfo janela : janelas) {
                if (janela.getType() != AccessibilityWindowInfo.TYPE_SYSTEM) continue;
                if (contemControlePausarNaRaiz(janela.getRoot())) {
                    encontrado = true;
                    break;
                }
            }
        } catch (RuntimeException ignorado) {
            // Janelas transitórias podem desaparecer; não presumir reprodução.
        } finally {
            for (AccessibilityWindowInfo janela : janelas) janela.recycle();
        }
        return encontrado;
    }

    private void concluirComandoMedia(String requestId, boolean sucesso, String mensagem, String comandoOriginal) {
        concluirComandoMedia(requestId, sucesso, sucesso, mensagem, comandoOriginal);
    }

    /**
     * `confirmado` separa “a página abriu” de “a reprodução começou”. A conversa
     * só fica em silêncio quando a reprodução foi confirmada; sem confirmação, o
     * JARVIS fala uma frase curta em vez de fingir que tocou.
     */
    private void concluirComandoMedia(String requestId, boolean sucesso, boolean confirmado,
                                      String mensagem, String comandoOriginal) {
        if (!requestId.equals(pedidoMediaId)) return;
        resultadoMedia = mensagem;
        JarvisListeningService.reportMediaResult(sucesso);
        NativeVoiceBridge.emitirInteracao(requestId, "comando-midia", sucesso, confirmado, mensagem, "", comandoOriginal);
        pedidoMediaId = null;
    }

    private boolean estaAtiva() {
        if (!sessaoAtiva) return false;
        if (SystemClock.elapsedRealtime() >= sessaoAte) {
            principal.post(() -> encerrarSessaoNaUi("Sessão encerrada após cinco minutos."));
            return false;
        }
        return true;
    }

    private void iniciarSessaoNaUi() {
        if (instancia != this) return;
        if (sessaoAtiva) encerrarSessaoNaUi("Sessão reiniciada.");
        modoConversa = false;
        appDaConversa = null;
        contatoSelecionado = null;
        consultaMediaAtual = null;
        indiceResultadoMediaAtual = -1;
        sessaoAtiva = true;
        sessaoAte = SystemClock.elapsedRealtime() + DURACAO_SESSAO_MS;
        pacoteAlvo = null;
        nomeAppAlvo = null;
        youtubeReVancedConfirmado = false;
        limparDesinstalacaoPendente();
        cabecalhoHistorico = null;
        envioPendente = null;
        rascunhoPendente = null;
        limparHistorico();
        principal.removeCallbacks(encerrarPorTempo);
        principal.postDelayed(encerrarPorTempo, DURACAO_SESSAO_MS);
        definirEstado("Sessão manual ativa por até cinco minutos. "
                + (leitorPronto ? "Voz offline pronta. " : "Voz offline em português indisponível; confira Texto para voz nas configurações de Acessibilidade. ")
                + "Você também pode dizer ‘abrir WhatsApp’ ou ‘abrir YouTube’. Segurança local: ‘verificar celular’; para revisar remoção: ‘desinstalar [app]’ e depois ‘confirmar desinstalação de [app]’. Música: ‘coloque uma música do [artista]’, ‘toque funk’, ‘pula/troca’, ‘próxima música’ ou ‘música anterior’.");
    }

    private void encerrarSessaoNaUi(String motivo) {
        boolean haviaSessao = sessaoAtiva;
        sessaoAtiva = false;
        modoConversa = false;
        appDaConversa = null;
        contatoSelecionado = null;
        pedidoMediaId = null;
        resultadoMedia = null;
        consultaMediaAtual = null;
        indiceResultadoMediaAtual = -1;
        limparEscolhaResultadoPendente();
        sessaoAte = 0L;
        principal.removeCallbacks(encerrarPorTempo);
        principal.removeCallbacks(conferirAppEmFoco);
        principal.removeCallbacks(lerProximaPagina);
        pararReconhecimento();
        if (leitor != null) leitor.stop();
        limparHistorico();
        envioPendente = null;
        rascunhoPendente = null;
        pacoteAlvo = null;
        nomeAppAlvo = null;
        youtubeReVancedConfirmado = false;
        limparDesinstalacaoPendente();
        if (haviaSessao && motivo != null && !motivo.isEmpty()) {
            Toast.makeText(this, motivo, Toast.LENGTH_SHORT).show();
        }
    }

    private void conferirAppAlvo() {
        if (!estaAtiva() || pacoteAlvo == null) return;
        String atual = pacoteEmPrimeiroPlano();
        if (atual == null) return; // teclado ou janela do sistema: não leia nem clique nela.
        if (pacoteDeJanelaTransitoria(atual)) return; // painel de notificações/IME não é troca real do app-alvo.
        if (!getPackageName().equals(atual) && !pacoteAlvo.equals(atual)) {
            String motivo = "O app em foco mudou; a conversa por voz foi encerrada e nenhum rascunho foi enviado.";
            boolean eraConversa = modoConversa;
            encerrarSessaoNaUi(motivo);
            if (eraConversa) {
                NativeVoiceBridge.emitirConversaEncerrada(motivo);
                JarvisListeningService.stopFromUser(this, "target_app_changed");
            }
            return;
        }
        if (getPackageName().equals(atual)) {
            if (modoConversa) return; // a conversa continua; comandos de tela só funcionam quando o app-alvo volta ao foco.
            encerrarSessaoNaUi("Você voltou ao JARVIS; a sessão foi encerrada e o texto temporário foi apagado.");
            return;
        }
        if (cabecalhoHistorico != null) {
            AccessibilityNodeInfo raiz = obterRaizDoPacote(pacoteAlvo);
            if (raiz == null) return;
            String cabecalhoAtual;
            try {
                cabecalhoAtual = detectarCabecalho(raiz);
            } finally {
                raiz.recycle();
            }
            if (!cabecalhoHistorico.equals(cabecalhoAtual)) {
                encerrarSessaoNaUi("O título da conversa mudou; a sessão e o texto temporário foram apagados.");
            }
        }
    }

    /** The former accessibility panel has been removed from the interaction flow. */
    private void definirEstado(String mensagem) {
        // Chat-driven results replace the old persistent overlay. During a media
        // request, retain the latest accessibility-level outcome for the chat.
        if (modoConversa && pedidoMediaId != null && mensagem != null && !mensagem.trim().isEmpty()) {
            resultadoMedia = mensagem.trim();
        }
    }

    private void mostrarPainel(String titulo, String mensagem) {
        // Intentionally no-op: never create or display an accessibility overlay.
    }

    private void adicionarBotaoAoPainel(String rotulo, Runnable acao) {
        // Intentionally no-op: action confirmations must be presented in chat.
    }

    private void lerTelaAtual() {
        AccessibilityNodeInfo raiz = obterRaizDoAppAlvo();
        if (raiz == null) return;
        String texto;
        try {
            texto = extrairTextoVisivel(raiz, MAX_TEXTO_TELA);
        } finally {
            raiz.recycle();
        }
        if (texto.trim().isEmpty()) {
            definirEstado("O app não expôs texto acessível nesta tela; não usei captura de imagem.");
            return;
        }
        definirEstado("Texto acessível temporário. Ele fica neste painel e não é enviado ou salvo.");
        mostrarPainel("Texto acessível da tela · temporário", texto);
        if (leitorPronto) adicionarBotaoAoPainel("Ler em voz alta no aparelho", () -> falarEmPartes(texto));
        adicionarBotaoAoPainel("Apagar texto da tela", () -> {
            mostrarPainel("Texto apagado", "O texto desta tela foi removido do painel.");
            definirEstado("Texto temporário apagado.");
        });
        if (leitorPronto) falarEmPartes(texto);
    }

    private boolean configurarLeitorOffline() {
        if (leitor == null) return false;
        Set<Voice> vozes = leitor.getVoices();
        if (vozes == null) return false;
        Voice vozPortugues = null;
        for (Voice voz : vozes) {
            if (voz == null || voz.isNetworkConnectionRequired() || voz.getLocale() == null) continue;
            Locale idioma = voz.getLocale();
            if (!"pt".equalsIgnoreCase(idioma.getLanguage())) continue;
            if ("BR".equalsIgnoreCase(idioma.getCountry())) {
                vozPortugues = voz;
                break;
            }
            if (vozPortugues == null) vozPortugues = voz;
        }
        if (vozPortugues == null) return false;
        try {
            return leitor.setVoice(vozPortugues) == TextToSpeech.SUCCESS;
        } catch (RuntimeException erro) {
            return false;
        }
    }

    private void falarEmPartes(String texto) {
        if (leitor == null || !leitorPronto) {
            definirEstado("Não há voz offline em português instalada. Não usei síntese online.");
            return;
        }
        leitor.stop();
        List<String> partes = dividirTexto(texto, 2600);
        for (int i = 0; i < partes.size(); i++) {
            leitor.speak(partes.get(i), i == 0 ? TextToSpeech.QUEUE_FLUSH : TextToSpeech.QUEUE_ADD,
                    null, "jarvis-accessibility-" + i);
        }
    }

    private boolean anunciarEscolhaResultado(String mensagem, String requestId) {
        if (leitor == null || !leitorPronto || mensagem == null || mensagem.trim().isEmpty()) return false;
        String utteranceId = MEDIA_CHOICE_UTTERANCE_PREFIX + requestId;
        mediaChoiceUtteranceId = utteranceId;
        JarvisListeningService.pauseForAssistantSpeech(this);
        int resultado;
        try {
            resultado = leitor.speak(mensagem, TextToSpeech.QUEUE_FLUSH, null, utteranceId);
        } catch (RuntimeException erro) {
            resultado = TextToSpeech.ERROR;
        }
        if (resultado != TextToSpeech.SUCCESS) {
            mediaChoiceUtteranceId = null;
            JarvisListeningService.resumeAfterAssistantSpeech(this);
            return false;
        }
        VoiceDiagnosticJournal.record(this, "acessibilidade", "lista_ordinal_anuncio_iniciado",
                "A lista de opções foi enfileirada na voz offline antes de reabrir a escuta; títulos omitidos do diagnóstico.");
        return true;
    }

    private void finalizarAnuncioEscolhaMedia(String utteranceId, boolean concluido) {
        if (utteranceId == null || !utteranceId.startsWith(MEDIA_CHOICE_UTTERANCE_PREFIX)) return;
        principal.post(() -> {
            if (!utteranceId.equals(mediaChoiceUtteranceId)) return;
            mediaChoiceUtteranceId = null;
            if (concluido) {
                VoiceDiagnosticJournal.record(this, "acessibilidade", "lista_ordinal_anunciada",
                        "A síntese offline terminou de ler as opções; a conversa pode voltar a ouvir o ordinal.");
            } else {
                limparEscolhaResultadoPendente();
                VoiceDiagnosticJournal.record(this, "acessibilidade", "lista_ordinal_anuncio_falhou",
                        "A voz offline não terminou de ler as opções; a escolha pendente foi cancelada sem clique.");
                JarvisListeningService.reportMediaChoiceUnavailable();
            }
            JarvisListeningService.resumeAfterAssistantSpeech(this);
        });
    }

    private List<String> dividirTexto(String texto, int limite) {
        List<String> partes = new ArrayList<>();
        String restante = texto == null ? "" : texto.trim();
        while (!restante.isEmpty()) {
            if (restante.length() <= limite) {
                partes.add(restante);
                break;
            }
            int corte = restante.lastIndexOf('\n', limite);
            if (corte < limite / 2) corte = restante.lastIndexOf(' ', limite);
            if (corte < limite / 2) corte = limite;
            partes.add(restante.substring(0, corte).trim());
            restante = restante.substring(corte).trim();
        }
        return partes;
    }

    private void iniciarComandoDeVoz() {
        if (checkSelfPermission(Manifest.permission.RECORD_AUDIO) != android.content.pm.PackageManager.PERMISSION_GRANTED) {
            definirEstado("Comando de voz indisponível: permita o microfone no JARVIS. Os botões continuam funcionando.");
            return;
        }
        if (android.os.Build.VERSION.SDK_INT < 31 || !SpeechRecognizer.isOnDeviceRecognitionAvailable(this)) {
            definirEstado("Este aparelho não oferece reconhecimento de fala local disponível. Não usei serviço online.");
            return;
        }
        pararReconhecimento();
        try {
            reconhecedor = SpeechRecognizer.createOnDeviceSpeechRecognizer(this);
            reconhecedor.setRecognitionListener(new RecognitionListener() {
                @Override public void onReadyForSpeech(Bundle params) { definirEstado("Ouvindo um comando curto no aparelho…"); }
                @Override public void onBeginningOfSpeech() { }
                @Override public void onRmsChanged(float rmsdB) { }
                @Override public void onBufferReceived(byte[] buffer) { }
                @Override public void onEndOfSpeech() { definirEstado("Interpretando localmente…"); }
                @Override public void onError(int error) {
                    reconhecendo = false;
                    definirEstado(mensagemDoErroDeComando(error));
                    pararReconhecimento();
                }
                @Override public void onResults(Bundle resultados) {
                    reconhecendo = false;
                    ArrayList<String> frases = resultados == null ? null
                            : resultados.getStringArrayList(SpeechRecognizer.RESULTS_RECOGNITION);
                    String frase = frases == null || frases.isEmpty() ? "" : frases.get(0);
                    pararReconhecimento();
                    if (frase.trim().isEmpty()) {
                        definirEstado("Não reconheci uma ordem; nada foi executado.");
                        return;
                    }
                    interpretarComando(frase);
                }
                @Override public void onPartialResults(Bundle partialResults) { }
                @Override public void onEvent(int eventType, Bundle params) { }
            });
            Intent pedido = new Intent(RecognizerIntent.ACTION_RECOGNIZE_SPEECH);
            pedido.putExtra(RecognizerIntent.EXTRA_LANGUAGE_MODEL, RecognizerIntent.LANGUAGE_MODEL_FREE_FORM);
            pedido.putExtra(RecognizerIntent.EXTRA_LANGUAGE, "pt-BR");
            pedido.putExtra(RecognizerIntent.EXTRA_PARTIAL_RESULTS, false);
            pedido.putExtra(RecognizerIntent.EXTRA_MAX_RESULTS, 1);
            pedido.putExtra(EXTRA_PREFERIR_OFFLINE, true);
            reconhecendo = true;
            reconhecedor.startListening(pedido);
            principal.postDelayed(limiteComandoVoz, LIMITE_COMANDO_VOZ_MS);
        } catch (RuntimeException erro) {
            reconhecendo = false;
            pararReconhecimento();
            definirEstado("Não consegui iniciar o reconhecimento local; nada foi executado.");
        }
    }

    private void pararReconhecimento() {
        principal.removeCallbacks(limiteComandoVoz);
        if (reconhecedor == null) return;
        try {
            if (reconhecendo) reconhecedor.cancel();
        } catch (RuntimeException ignorado) {
            // O reconhecedor pode já ter encerrado.
        }
        try {
            reconhecedor.destroy();
        } catch (RuntimeException ignorado) {
            // Não há ação adicional necessária.
        }
        reconhecedor = null;
        reconhecendo = false;
    }

    private String mensagemDoErroDeComando(int error) {
        switch (error) {
            case SpeechRecognizer.ERROR_INSUFFICIENT_PERMISSIONS:
                return "O Android negou acesso ao microfone para o reconhecimento. Confira a permissão Microfone do JARVIS; nada foi executado.";
            case SpeechRecognizer.ERROR_LANGUAGE_NOT_SUPPORTED:
            case SpeechRecognizer.ERROR_LANGUAGE_UNAVAILABLE:
                return "O reconhecimento offline não encontrou o modelo de português (Brasil). Instale-o no serviço de voz do aparelho; nada foi executado.";
            case SpeechRecognizer.ERROR_NO_MATCH:
                return "Não entendi uma frase. Fale perto do microfone e tente novamente; nada foi executado.";
            case SpeechRecognizer.ERROR_SPEECH_TIMEOUT:
                return "Não detectei fala antes do tempo limite. Toque em Falar e tente novamente; nada foi executado.";
            case SpeechRecognizer.ERROR_RECOGNIZER_BUSY:
                return "O serviço offline de reconhecimento já está ocupado. Aguarde e tente novamente; nada foi executado.";
            case SpeechRecognizer.ERROR_AUDIO:
                return "O Android não conseguiu capturar o áudio. Confira o microfone e feche outros apps que o estejam usando; nada foi executado.";
            case SpeechRecognizer.ERROR_NETWORK:
            case SpeechRecognizer.ERROR_SERVER:
                return "O serviço de reconhecimento do aparelho falhou. O JARVIS não mudou para reconhecimento online; nada foi executado.";
            default:
                return "O reconhecimento offline falhou (código " + error + "). Nada foi executado.";
        }
    }

    private void interpretarComando(String frase) {
        if (!estaAtiva()) return;
        String comando = normalizar(frase)
                .replaceFirst("^(?:(?:ei|oi|jarvis|assistente|chat)\\s+)+", "")
                .trim();
        definirEstado("Comando ouvido no aparelho: " + limitar(frase.trim(), 100));

        if (comando.equals("fique em silencio") || comando.equals("desligar")
                || comando.equals("desligue") || comando.equals("mutar")
                || comando.equals("silenciar") || comando.equals("mudo")) {
            encerrarSessaoNaUi("Escuta e fala desligadas a pedido do usuário.");
            return;
        }
        if (contemAlgum(comando, "encerrar sessao", "parar sessao", "parar jarvis", "fechar leitura")) {
            encerrarSessaoNaUi("Sessão parada a pedido do usuário.");
            return;
        }
        if (contemAlgum(comando, "ler historico", "ler conversa", "leia a conversa", "historico desta conversa")) {
            confirmarLeituraDoHistorico();
            return;
        }
        if (contemAlgum(comando, "ler tela", "leia a tela", "ler esta tela", "o que aparece na tela", "o que tem na tela")) {
            lerTelaAtual();
            return;
        }
        if (comando.startsWith("escrever mensagem ") || comando.startsWith("redigir mensagem ")
                || comando.startsWith("preparar mensagem ") || comando.startsWith("enviar mensagem ")) {
            int separador = frase.indexOf(' ');
            String texto = separador < 0 ? "" : frase.substring(separador + 1).trim();
            texto = removerPrefixoMensagem(texto);
            if (normalizar(texto).startsWith("para ")) {
                definirEstado("Não troco de contato automaticamente. Abra o chat correto e repita ‘escrever mensagem’ seguido somente do texto.");
            } else if (texto.isEmpty()) {
                definirEstado("Diga: ‘escrever mensagem’ seguido do texto. O envio nunca é automático.");
            } else {
                confirmarInsercaoDeRascunho(texto);
            }
            return;
        }
        if (contemAlgum(comando, "verificar celular", "varrer celular", "analisar celular", "celular travando", "diagnosticar dispositivo", "verificar desempenho", "verificar aplicativos", "diagnosticar seguranca", "antivirus celular", "analisar apps")) {
            verificarAplicativosInstalados();
            return;
        }
        String confirmacaoDesinstalacao = extrairArgumento(comando, frase,
                "confirmar desinstalacao de ", "confirmar desinstalacao ");
        if (!confirmacaoDesinstalacao.isEmpty()) {
            confirmarDesinstalacao(confirmacaoDesinstalacao);
            return;
        }
        String appParaDesinstalar = extrairArgumento(comando, frase,
                "desinstalar aplicativo ", "desinstalar app ", "desinstalar ");
        if (!appParaDesinstalar.isEmpty()) {
            prepararDesinstalacao(appParaDesinstalar);
            return;
        }
        if (contemAlgum(comando, "abrir revanced", "abra revanced", "abre revanced",
                "abrir o revanced", "abrir youtube revanced", "abrir o youtube revanced",
                "entrar no youtube revanced", "entrar no revanced", "ir para o youtube revanced",
                "ir para youtube revanced", "acessar o youtube revanced", "acessar youtube revanced",
                "abrir youtube music revanced", "iniciar revanced", "inicie revanced")) {
            definirEstado("Para abrir YouTube ReVanced, peça pelo chat JARVIS e confirme a pergunta com um ‘sim’ explícito. Não abri nenhum app.");
            return;
        }
        if (contemAlgum(comando, "abrir whatsapp", "abra whatsapp", "abre whatsapp",
                "abrir o whatsapp", "abra o whatsapp", "abrir app whatsapp", "abrir o app whatsapp",
                "abrir aplicativo whatsapp", "abrir o aplicativo whatsapp", "iniciar whatsapp",
                "inicie whatsapp", "entrar no whatsapp", "entrar no app whatsapp", "ir para whatsapp",
                "ir para o whatsapp", "ir pro whatsapp", "acessar whatsapp", "acessar o whatsapp")) {
            definirEstado("Para abrir WhatsApp, peça pelo chat JARVIS e confirme a pergunta com um ‘sim’ explícito. Não abri nenhum app.");
            return;
        }
        if (contemAlgum(comando, "abrir youtube", "abra youtube", "abre youtube",
                "abrir o youtube", "abra o youtube", "abrir app youtube", "abrir o app youtube",
                "abrir aplicativo youtube", "abrir o aplicativo youtube", "iniciar youtube",
                "inicie youtube", "entrar no youtube", "entrar no app youtube", "ir para youtube",
                "ir para o youtube", "ir pro youtube", "acessar youtube", "acessar o youtube")) {
            definirEstado("Para abrir YouTube, peça pelo chat JARVIS e confirme a pergunta com um ‘sim’ explícito. Não abri nenhum app.");
            return;
        }
        if (contemAlgum(comando, "confirmar que e revanced", "confirmar revanced", "este e o revanced", "essa e a versao revanced")) {
            confirmarYouTubeReVanced();
            return;
        }
        if (comando.equals("abrir musica") || comando.equals("ir para musica")
                || comando.equals("mostrar musica") || comando.equals("categoria musica")
                || comando.equals("botar musica") || comando.equals("bota musica")
                || comando.equals("botar uma musica") || comando.equals("bota uma musica")
                || comando.equals("colocar musica") || comando.equals("coloca musica")
                || comando.equals("colocar uma musica") || comando.equals("coloca uma musica")
                || comando.equals("por musica") || comando.equals("poe musica")
                || comando.equals("por uma musica") || comando.equals("poe uma musica")
                || comando.equals("tocar musica") || comando.equals("tocar uma musica")
                || comando.equals("toca musica") || comando.equals("toca uma musica")
                || comando.equals("toque musica")) {
            abrirCategoriaMusica();
            return;
        }
        String selecao = extrairArgumento(comando, frase, "selecionar resultado ", "selecionar musica ", "tocar resultado ");
        if (!selecao.isEmpty()) {
            selecionarResultadoMusical(selecao);
            return;
        }
        String genero = extrairGeneroMusical(comando, frase);
        if (!genero.isEmpty()) {
            pesquisarMusica(genero);
            return;
        }
        if (contemAlgum(comando, "musica anterior", "faixa anterior", "voltar musica", "voltar faixa", "faixa passada")) {
            voltarFaixaMusical();
            return;
        }
        if (contemAlgum(comando, "proxima musica", "proxima faixa", "pular musica", "pular faixa", "faixa seguinte")) {
            avancarFaixaMusical();
            return;
        }
        if (comando.startsWith("clicar ") || comando.startsWith("toque em ")) {
            int separador = frase.indexOf(' ');
            String rotulo = separador < 0 ? "" : frase.substring(separador + 1).trim();
            if (normalizar(rotulo).startsWith("em ")) rotulo = rotulo.substring(3).trim();
            clicarPorRotulo(rotulo);
            return;
        }
        if (contemAlgum(comando, "proximo video", "proximo", "avancar video", "passar video", "deslizar para cima")) {
            avancarConteudo();
            return;
        }
        if (contemAlgum(comando, "pausar", "pause", "pausar video", "pausar filme")) {
            controlarReproducao(false);
            return;
        }
        if (contemAlgum(comando, "retomar", "reproduzir", "dar play", "continuar video")) {
            controlarReproducao(true);
            return;
        }
        if (comando.equals("cancelar")) {
            cancelarAcaoPendente();
            return;
        }
        definirEstado("Não reconheci. Segurança: ‘verificar celular’, ‘desinstalar [app]’ e depois ‘confirmar desinstalação de [app]’. Música: ‘coloque uma música do [artista]’, ‘toque funk’, ‘pula/troca’, ‘próxima música’ ou ‘música anterior’.");
    }

    private static final class AppEmRevisao {
        final String nome;
        final String pacote;
        final String instalador;
        final List<String> sinais;
        final List<String> permissoesSensiveis;

        AppEmRevisao(String nome, String pacote, String instalador, List<String> sinais,
                     List<String> permissoesSensiveis) {
            this.nome = nome;
            this.pacote = pacote;
            this.instalador = instalador;
            this.sinais = sinais;
            this.permissoesSensiveis = permissoesSensiveis;
        }
    }

    private void verificarAplicativosInstalados() {
        if (!estaAtiva()) return;
        limparDesinstalacaoPendente();
        String resumoDispositivo = resumirEstadoDoDispositivo();
        definirEstado("Verificação local em andamento. Não leio dados privados dos apps nem envio inventário pela rede.");
        new Thread(() -> {
            List<AppEmRevisao> revisao = new ArrayList<>();
            int quantidadeAplicativosUsuario = 0;
            try {
                PackageManager gerenciador = getPackageManager();
                List<PackageInfo> pacotes = gerenciador.getInstalledPackages(PackageManager.GET_PERMISSIONS);
                Set<String> acessibilidadeAtiva = new LinkedHashSet<>();
                Object servicoAcessibilidade = getSystemService(ACCESSIBILITY_SERVICE);
                if (servicoAcessibilidade instanceof android.view.accessibility.AccessibilityManager) {
                    android.view.accessibility.AccessibilityManager manager =
                            (android.view.accessibility.AccessibilityManager) servicoAcessibilidade;
                    List<AccessibilityServiceInfo> servicos = manager.getEnabledAccessibilityServiceList(
                            AccessibilityServiceInfo.FEEDBACK_ALL_MASK);
                    for (AccessibilityServiceInfo servico : servicos) {
                        if (servico.getResolveInfo() != null && servico.getResolveInfo().serviceInfo != null) {
                            acessibilidadeAtiva.add(servico.getResolveInfo().serviceInfo.packageName);
                        }
                    }
                }
                Set<String> administradores = new LinkedHashSet<>();
                Object politica = getSystemService(DEVICE_POLICY_SERVICE);
                if (politica instanceof DevicePolicyManager) {
                    List<ComponentName> ativos = ((DevicePolicyManager) politica).getActiveAdmins();
                    if (ativos != null) for (ComponentName componente : ativos) administradores.add(componente.getPackageName());
                }
                for (PackageInfo pacote : pacotes) {
                    if (pacote.applicationInfo == null || getPackageName().equals(pacote.packageName)) continue;
                    boolean aplicativoSistema = (pacote.applicationInfo.flags & ApplicationInfo.FLAG_SYSTEM) != 0;
                    if (aplicativoSistema) continue;
                    quantidadeAplicativosUsuario++;
                    List<String> sinais = new ArrayList<>();
                    List<String> permissoes = new ArrayList<>();
                    String instalador = "não identificado";
                    try {
                        String origem = gerenciador.getInstallSourceInfo(pacote.packageName).getInstallingPackageName();
                        if (origem != null && !origem.trim().isEmpty()) instalador = origem;
                    } catch (PackageManager.NameNotFoundException | RuntimeException ignorado) { }

                    boolean pediuPermissaoSensivel = false;
                    if (pacote.requestedPermissions != null) {
                        for (String permissao : pacote.requestedPermissions) {
                            String descricao = descricaoPermissaoSensivel(permissao);
                            if (descricao != null) {
                                pediuPermissaoSensivel = true;
                                if (permissoes.size() < 8) permissoes.add(descricao);
                            }
                        }
                    }
                    boolean fonteNaoIdentificada = "não identificado".equals(instalador);
                    if (acessibilidadeAtiva.contains(pacote.packageName)) sinais.add("serviço de acessibilidade ativado");
                    if (administradores.contains(pacote.packageName)) sinais.add("administrador do dispositivo ativo");
                    if (fonteNaoIdentificada && pediuPermissaoSensivel) {
                        sinais.add("origem da instalação não identificada e permissões sensíveis solicitadas");
                    }
                    if (!sinais.isEmpty()) {
                        String nome = String.valueOf(gerenciador.getApplicationLabel(pacote.applicationInfo));
                        revisao.add(new AppEmRevisao(nome, pacote.packageName, instalador, sinais, permissoes));
                    }
                }
                Collections.sort(revisao, (a, b) -> Integer.compare(b.sinais.size(), a.sinais.size()));
                final int totalApps = quantidadeAplicativosUsuario;
                principal.post(() -> mostrarResultadoVerificacao(revisao, totalApps, resumoDispositivo));
            } catch (RuntimeException erro) {
                principal.post(() -> definirEstado("O Android recusou a leitura do inventário de apps. Nenhum app foi alterado; confira as permissões e tente novamente."));
            }
        }, "jarvis-local-app-audit").start();
    }

    private String descricaoPermissaoSensivel(String permissao) {
        if (permissao == null) return null;
        switch (permissao) {
            case Manifest.permission.READ_SMS: return "ler SMS";
            case Manifest.permission.RECEIVE_SMS: return "receber SMS";
            case Manifest.permission.SEND_SMS: return "enviar SMS";
            case Manifest.permission.READ_CALL_LOG: return "ler histórico de chamadas";
            case Manifest.permission.RECORD_AUDIO: return "usar microfone";
            case Manifest.permission.CAMERA: return "usar câmera";
            case Manifest.permission.READ_CONTACTS: return "ler contatos";
            case Manifest.permission.ACCESS_FINE_LOCATION: return "localização precisa";
            case Manifest.permission.SYSTEM_ALERT_WINDOW: return "sobrepor outras janelas";
            case Manifest.permission.REQUEST_INSTALL_PACKAGES: return "solicitar instalação de apps";
            case Manifest.permission.RECEIVE_BOOT_COMPLETED: return "iniciar após reinicialização";
            case Manifest.permission.REQUEST_IGNORE_BATTERY_OPTIMIZATIONS: return "pedir exceção de otimização de bateria";
            default: return null;
        }
    }

    private String resumirEstadoDoDispositivo() {
        StringBuilder resumo = new StringBuilder("Estado do aparelho (instantâneo):\n");
        try {
            ActivityManager gerenciador = (ActivityManager) getSystemService(ACTIVITY_SERVICE);
            ActivityManager.MemoryInfo memoria = new ActivityManager.MemoryInfo();
            if (gerenciador != null) {
                gerenciador.getMemoryInfo(memoria);
                resumo.append("RAM disponível: ").append(formatarBytes(memoria.availMem))
                        .append(" de ").append(formatarBytes(memoria.totalMem))
                        .append(memoria.lowMemory ? " — Android sinaliza pouca memória.\n" : ".\n");
            } else {
                resumo.append("RAM: leitura indisponível.\n");
            }
        } catch (RuntimeException erro) {
            resumo.append("RAM: leitura indisponível.\n");
        }
        try {
            StatFs armazenamento = new StatFs(Environment.getDataDirectory().getAbsolutePath());
            long total = armazenamento.getTotalBytes();
            long livre = armazenamento.getAvailableBytes();
            resumo.append("Armazenamento livre: ").append(formatarBytes(livre))
                    .append(" de ").append(formatarBytes(total)).append(".\n");
            if (total > 0 && livre * 10L < total) resumo.append("Sinal: menos de 10% livre; isso pode contribuir para lentidão.\n");
        } catch (RuntimeException erro) {
            resumo.append("Armazenamento: leitura indisponível.\n");
        }
        try {
            PowerManager energia = (PowerManager) getSystemService(POWER_SERVICE);
            if (energia != null) {
                resumo.append("Economia de energia: ").append(energia.isPowerSaveMode() ? "ativada" : "desativada").append(".\n");
                int estadoTermico = energia.getCurrentThermalStatus();
                resumo.append("Estado térmico do Android: ").append(nomeEstadoTermico(estadoTermico)).append(".\n");
                if (estadoTermico >= PowerManager.THERMAL_STATUS_SEVERE) {
                    resumo.append("Sinal: o Android reporta calor severo, que pode reduzir o desempenho.\n");
                }
            }
        } catch (RuntimeException erro) {
            resumo.append("Energia/temperatura: leitura indisponível.\n");
        }
        try {
            Intent bateria = registerReceiver(null, new IntentFilter(Intent.ACTION_BATTERY_CHANGED));
            if (bateria != null) {
                int nivel = bateria.getIntExtra(BatteryManager.EXTRA_LEVEL, -1);
                int escala = bateria.getIntExtra(BatteryManager.EXTRA_SCALE, -1);
                if (nivel >= 0 && escala > 0) resumo.append("Bateria: ").append(Math.round(nivel * 100f / escala)).append("%. ");
                int temperaturaDecimos = bateria.getIntExtra(BatteryManager.EXTRA_TEMPERATURE, -1);
                if (temperaturaDecimos > 0) {
                    float celsius = temperaturaDecimos / 10f;
                    resumo.append("Temperatura informada pela bateria: ").append(String.format(Locale.ROOT, "%.1f °C", celsius)).append(".\n");
                    if (celsius >= 45f) resumo.append("Sinal: bateria quente; deixe o aparelho esfriar e evite jogos/carga intensa.\n");
                } else if (nivel >= 0 && escala > 0) {
                    resumo.append("Temperatura da bateria: leitura indisponível.\n");
                }
            } else {
                resumo.append("Bateria: leitura indisponível.\n");
            }
        } catch (RuntimeException erro) {
            resumo.append("Bateria: leitura indisponível.\n");
        }
        try {
            WindowManager janelas = (WindowManager) getSystemService(WINDOW_SERVICE);
            Display tela = janelas == null ? null : janelas.getDefaultDisplay();
            if (tela != null) resumo.append("Taxa de atualização reportada: ")
                    .append(String.format(Locale.ROOT, "%.0f Hz", tela.getRefreshRate())).append(".\n");
        } catch (RuntimeException erro) {
            resumo.append("Taxa de atualização: leitura indisponível.\n");
        }
        resumo.append("Este instantâneo não mede uso de CPU/GPU por app nem identifica sozinho a causa do lag.");
        return resumo.toString();
    }

    private String formatarBytes(long bytes) {
        if (bytes < 0) return "desconhecido";
        return String.format(Locale.ROOT, "%.1f GB", bytes / (1024d * 1024d * 1024d));
    }

    private String nomeEstadoTermico(int estadoTermico) {
        switch (estadoTermico) {
            case PowerManager.THERMAL_STATUS_NONE: return "normal";
            case PowerManager.THERMAL_STATUS_LIGHT: return "leve";
            case PowerManager.THERMAL_STATUS_MODERATE: return "moderado";
            case PowerManager.THERMAL_STATUS_SEVERE: return "severo";
            case PowerManager.THERMAL_STATUS_CRITICAL: return "crítico";
            case PowerManager.THERMAL_STATUS_EMERGENCY: return "emergência";
            case PowerManager.THERMAL_STATUS_SHUTDOWN: return "desligamento térmico iminente";
            default: return "indisponível";
        }
    }

    private void mostrarResultadoVerificacao(List<AppEmRevisao> revisao, int totalApps, String resumoDispositivo) {
        if (!estaAtiva()) return;
        StringBuilder relatorio = new StringBuilder();
        relatorio.append(resumoDispositivo).append("\n\n");
        relatorio.append("Apps de usuário examinados: ").append(totalApps).append(".\n");
        relatorio.append("Sinais para revisar: ").append(revisao.size()).append(".\n\n");
        if (revisao.isEmpty()) {
            relatorio.append("Não encontrei as combinações heurísticas configuradas. Isso não prova que o aparelho esteja livre de malware.\n\n");
        } else {
            int limite = Math.min(12, revisao.size());
            for (int i = 0; i < limite; i++) {
                AppEmRevisao app = revisao.get(i);
                relatorio.append("• ").append(app.nome).append("\n")
                        .append("  Pacote: ").append(app.pacote).append("\n")
                        .append("  Sinais: ").append(String.join(", ", app.sinais)).append("\n")
                        .append("  Instalador: ").append(app.instalador).append("\n");
                if (!app.permissoesSensiveis.isEmpty()) {
                    relatorio.append("  Permissões declaradas: ").append(String.join(", ", app.permissoesSensiveis)).append("\n");
                }
                relatorio.append("  Para ver mais: diga ‘desinstalar ").append(app.nome)
                        .append("’ para ler os detalhes antes de qualquer confirmação.\n\n");
            }
            if (revisao.size() > limite) relatorio.append("E mais ").append(revisao.size() - limite).append(" app(s) com sinais para revisar.\n\n");
        }
        relatorio.append("Aviso: permissões e origem não provam que um app seja malicioso. Esta versão não inspeciona processos, comportamento em execução ou dados privados de outros apps, e não consulta uma base de assinaturas de vírus.");
        mostrarPainel("Verificação local · não é diagnóstico definitivo", relatorio.toString());
        definirEstado("Verificação local concluída. Nada foi enviado, bloqueado ou desinstalado.");
        if (leitorPronto) falarEmPartes("Verificação local concluída. Foram examinados " + totalApps
                + " aplicativos de usuário e encontrados " + revisao.size()
                + " com sinais que merecem revisão. Isso não confirma vírus nem mineração.");
    }

    private void prepararDesinstalacao(String nomeOuPacote) {
        if (nomeOuPacote == null || nomeOuPacote.trim().isEmpty()) {
            definirEstado("Diga ‘desinstalar’ seguido do nome exato do app para mostrar as informações primeiro. Nada foi removido.");
            return;
        }
        String consulta = normalizar(nomeOuPacote);
        List<PackageInfo> correspondencias = new ArrayList<>();
        PackageManager gerenciador = getPackageManager();
        try {
            for (PackageInfo pacote : gerenciador.getInstalledPackages(PackageManager.GET_PERMISSIONS)) {
                if (pacote.applicationInfo == null || (pacote.applicationInfo.flags & ApplicationInfo.FLAG_SYSTEM) != 0) continue;
                String nome = String.valueOf(gerenciador.getApplicationLabel(pacote.applicationInfo));
                if (normalizar(nome).equals(consulta) || pacote.packageName.equalsIgnoreCase(nomeOuPacote.trim())) {
                    correspondencias.add(pacote);
                }
            }
        } catch (RuntimeException erro) {
            definirEstado("Não consegui verificar esse app no inventário local; nada foi removido.");
            return;
        }
        if (correspondencias.isEmpty()) {
            definirEstado("Não encontrei um app de usuário com esse nome exato. Nada foi removido.");
            return;
        }
        if (correspondencias.size() != 1) {
            StringBuilder nomes = new StringBuilder("Encontrei mais de um app com esse nome. Diga o nome exato ou pacote:\n");
            for (PackageInfo pacote : correspondencias) nomes.append("• ").append(pacote.packageName).append("\n");
            mostrarPainel("Escolha não ambígua · nada removido", nomes.toString());
            definirEstado("Nome ambíguo; nada foi removido.");
            return;
        }
        PackageInfo pacote = correspondencias.get(0);
        String nome = String.valueOf(gerenciador.getApplicationLabel(pacote.applicationInfo));
        String instalador = "não identificado";
        try {
            String origem = gerenciador.getInstallSourceInfo(pacote.packageName).getInstallingPackageName();
            if (origem != null && !origem.trim().isEmpty()) instalador = origem;
        } catch (PackageManager.NameNotFoundException | RuntimeException ignorado) { }
        List<String> permissoes = new ArrayList<>();
        if (pacote.requestedPermissions != null) {
            for (String permissao : pacote.requestedPermissions) {
                String descricao = descricaoPermissaoSensivel(permissao);
                if (descricao != null && permissoes.size() < 12) permissoes.add(descricao);
            }
        }
        pacoteDesinstalacaoPendente = pacote.packageName;
        nomeDesinstalacaoPendente = nome;
        desinstalacaoPendenteAte = SystemClock.elapsedRealtime() + VALIDADE_CONFIRMACAO_MS;
        String detalhes = "App: " + nome + "\nPacote: " + pacote.packageName + "\nInstalador: " + instalador
                + "\nPermissões sensíveis declaradas: " + (permissoes.isEmpty() ? "nenhuma da lista local" : String.join(", ", permissoes))
                + "\n\nEsses dados não provam que o app seja vírus. Nada foi removido."
                + "\nSe quiser continuar, diga ‘confirmar desinstalação de " + nome + "’ dentro de 90 segundos."
                + " O Android ainda mostrará a confirmação final e você precisará tocar em Desinstalar.";
        mostrarPainel("Revise antes de desinstalar", detalhes);
        definirEstado("Informações exibidas. Ainda não solicitei a desinstalação.");
        if (leitorPronto) falarEmPartes("Encontrei " + nome + ". Revise as informações no painel. Para continuar, diga confirmar desinstalação de " + nome + ".");
    }

    private void confirmarDesinstalacao(String nomeDitado) {
        if (pacoteDesinstalacaoPendente == null || nomeDesinstalacaoPendente == null
                || SystemClock.elapsedRealtime() >= desinstalacaoPendenteAte
                || !normalizar(nomeDitado).equals(normalizar(nomeDesinstalacaoPendente))) {
            limparDesinstalacaoPendente();
            definirEstado("Não há confirmação válida para esse app. Diga ‘desinstalar [nome exato]’ para revisar os detalhes primeiro. Nada foi removido.");
            return;
        }
        String pacote = pacoteDesinstalacaoPendente;
        String nome = nomeDesinstalacaoPendente;
        limparDesinstalacaoPendente();
        try {
            Intent intent = new Intent(Intent.ACTION_DELETE, Uri.parse("package:" + pacote));
            intent.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
            startActivity(intent);
            definirEstado("Abri a confirmação oficial do Android para " + nome + ". O JARVIS não desinstala em silêncio; confirme ou cancele no diálogo do sistema.");
        } catch (RuntimeException erro) {
            definirEstado("O Android não abriu a confirmação de desinstalação. Nada foi removido.");
        }
    }

    private void limparDesinstalacaoPendente() {
        pacoteDesinstalacaoPendente = null;
        nomeDesinstalacaoPendente = null;
        desinstalacaoPendenteAte = 0L;
    }

    private String extrairArgumento(String comando, String fraseOriginal, String... prefixos) {
        for (String prefixo : prefixos) {
            if (comando.startsWith(prefixo)) {
                int posicao = normalizar(fraseOriginal).indexOf(prefixo);
                if (posicao >= 0) return fraseOriginal.substring(Math.min(posicao + prefixo.length(), fraseOriginal.length())).trim();
            }
        }
        return "";
    }

    private String extrairGeneroMusical(String comando, String fraseOriginal) {
        String[] prefixos = {"tocar uma musica ", "tocar musica ", "tocar ", "toca uma musica ", "toca musica ", "toca ",
                "botar uma musica ", "bota uma musica ", "botar musica ", "bota musica ",
                "colocar uma musica ", "coloca uma musica ", "colocar musica ", "coloca musica ",
                "por uma musica ", "poe uma musica ", "por musica ", "poe musica ",
                "buscar musica ", "buscar ", "pesquisar musica ", "pesquisar ", "procurar musica ", "procurar "};
        for (String prefixo : prefixos) {
            if (comando.startsWith(prefixo)) {
                int posicao = normalizar(fraseOriginal).indexOf(prefixo);
                if (posicao >= 0) return fraseOriginal.substring(Math.min(posicao + prefixo.length(), fraseOriginal.length())).trim();
            }
        }
        return "";
    }

    private void abrirAppFixo(String nome, String[] pacotes) {
        if (!estaAtiva()) return;
        pacoteAlvo = null;
        nomeAppAlvo = null;
        cabecalhoHistorico = null;
        youtubeReVancedConfirmado = false;
        String pacote = null;
        Intent intent = null;
        for (String candidato : pacotes) {
            Intent disponivel = getPackageManager().getLaunchIntentForPackage(candidato);
            if (disponivel != null) {
                pacote = candidato;
                intent = disponivel;
                break;
            }
        }
        if (intent == null || pacote == null) {
            definirEstado("Não encontrei " + nome + " instalado. Nada foi aberto.");
            return;
        }
        intent.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
        try {
            startActivity(intent);
            pacoteAlvo = pacote;
            nomeAppAlvo = nome;
            youtubeReVancedConfirmado = false;
            cabecalhoHistorico = null;
            definirEstado("Abri " + nome + ". Só iniciei o aplicativo; não li conversas, enviei mensagens nem alterei conteúdo.");
        } catch (RuntimeException erro) {
            definirEstado("O Android não permitiu abrir " + nome + ". Nada foi executado no aplicativo.");
        }
    }

    private String localizarPacoteYouTubeReVanced() {
        String encontrado = null;
        for (ApplicationInfo info : getPackageManager().getInstalledApplications(0)) {
            CharSequence rotulo = getPackageManager().getApplicationLabel(info);
            String normalizado = rotulo == null ? "" : normalizar(rotulo.toString());
            if (!normalizado.contains("youtube") || !normalizado.contains("revanced")) continue;
            if (encontrado != null) return null; // não escolhe entre correspondências ambíguas
            encontrado = info.packageName;
        }
        return encontrado;
    }

    private boolean pacoteYouTubeReVanced(String pacote) {
        return pacote != null && pacote.equals(localizarPacoteYouTubeReVanced());
    }

    private boolean pacoteWhatsApp(String pacote) {
        return "com.whatsapp".equals(pacote) || "com.whatsapp.w4b".equals(pacote);
    }

    private void abrirYouTubeReVanced() {
        if (!estaAtiva()) return;
        String pacote = localizarPacoteYouTubeReVanced();
        Intent intent = pacote == null ? null : getPackageManager().getLaunchIntentForPackage(pacote);
        if (intent == null || pacote == null) {
            definirEstado("Não encontrei YouTube ReVanced instalado; nada foi aberto.");
            return;
        }
        intent.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
        pacoteAlvo = pacote;
        nomeAppAlvo = "YouTube ReVanced";
        youtubeReVancedConfirmado = false;
        cabecalhoHistorico = null;
        try {
            startActivity(intent);
            definirEstado("Abri YouTube ReVanced (" + pacote + "). Só iniciei esse pacote; não li nem alterei conteúdo.");
        } catch (RuntimeException erro) {
            pacoteAlvo = null;
            nomeAppAlvo = null;
            youtubeReVancedConfirmado = false;
            definirEstado("O Android não permitiu abrir YouTube ReVanced. Nada foi executado.");
        }
    }

    private void confirmarYouTubeReVanced() {
        if (!estaAtiva() || !pacoteYouTubeReVanced(pacoteAlvo)
                || !pacoteAlvo.equals(pacoteEmPrimeiroPlano())) {
            definirEstado("YouTube ReVanced não está em foco. Abra o app identificado e confirme visualmente antes de continuar.");
            return;
        }
        youtubeReVancedConfirmado = true;
        definirEstado("Confirmação registrada somente para esta sessão. Agora posso procurar os controles acessíveis de Música, gênero e próxima faixa; ainda verificarei o que a tela realmente expõe.");
    }

    private boolean exigirReVancedConfirmado() {
        if (modoConversa && "youtube".equals(appDaConversa)
                && "com.google.android.youtube".equals(pacoteAlvo)) return true;
        if (!pacoteYouTubeReVanced(pacoteAlvo) || !youtubeReVancedConfirmado) {
            definirEstado("Antes, abra o app com ‘abrir ReVanced’, confira visualmente que é mesmo o ReVanced e diga ‘confirmar ReVanced’. Nenhuma ação de música foi feita.");
            return false;
        }
        return true;
    }

    private void abrirCategoriaMusica() {
        if (!exigirReVancedConfirmado()) return;
        AccessibilityNodeInfo raiz = obterRaizDoAppAlvo();
        if (raiz == null) return;
        try {
            String[] rotulos = {"Música", "Music"};
            List<AccessibilityNodeInfo> encontrados = new ArrayList<>();
            for (String rotulo : rotulos) {
                encontrados = encontrarBotoesPorRotulo(raiz, rotulo);
                if (!encontrados.isEmpty()) break;
            }
            if (encontrados.size() != 1) {
                reciclar(encontrados);
                definirEstado(encontrados.isEmpty()
                        ? "Não encontrei um botão acessível e identificável da categoria Música nesta tela; nada foi clicado."
                        : "Há mais de um controle chamado Música; nada foi clicado para evitar abrir a opção errada.");
                return;
            }
            AccessibilityNodeInfo alvo = encontrados.get(0);
            boolean clicado = alvo.performAction(AccessibilityNodeInfo.ACTION_CLICK);
            alvo.recycle();
            definirEstado(clicado
                    ? "Toquei no controle acessível Música. Confira se a categoria abriu; ainda não selecionei nem iniciei uma faixa."
                    : "O app recusou o toque em Música; nada mais foi tentado.");
        } finally {
            raiz.recycle();
        }
    }

    private void selecionarResultadoMusical(String titulo) {
        if (!exigirReVancedConfirmado()) return;
        String alvoSolicitado = titulo == null ? "" : titulo.trim();
        if (alvoSolicitado.isEmpty() || alvoSolicitado.length() > 100) {
            definirEstado("Diga ‘selecionar resultado’ seguido do título exato visível. Nada foi clicado.");
            return;
        }
        AccessibilityNodeInfo raiz = obterRaizDoAppAlvo();
        if (raiz == null) return;
        try {
            List<AccessibilityNodeInfo> alvos = encontrarBotoesPorRotulo(raiz, alvoSolicitado);
            if (alvos.size() != 1) {
                reciclar(alvos);
                definirEstado(alvos.isEmpty()
                        ? "Não encontrei um resultado acessível com esse título exato; nada foi selecionado."
                        : "O título corresponde a mais de um controle; nada foi selecionado.");
                return;
            }
            AccessibilityNodeInfo alvo = alvos.get(0);
            boolean clicado = alvo.performAction(AccessibilityNodeInfo.ACTION_CLICK);
            alvo.recycle();
            definirEstado(clicado
                    ? "Toquei no resultado acessível ‘" + limitar(alvoSolicitado, 60) + "’. O clique não confirma que a faixa começou; confira o player."
                    : "O app recusou o toque no resultado; nada mais foi tentado.");
        } finally {
            raiz.recycle();
        }
    }

    private void pesquisarMusica(String consulta) {
        pesquisarMusica(consulta, true);
    }

    private void pesquisarMusica(String consulta, boolean podeAbrirBusca) {
        pesquisarMusica(consulta, podeAbrirBusca, null);
    }

    private void pesquisarMusica(String consulta, boolean podeAbrirBusca, Consumer<Boolean> aoEnviarBusca) {
        pesquisarMusica(consulta, podeAbrirBusca, aoEnviarBusca, 0);
    }

    private void pesquisarMusica(String consulta, boolean podeAbrirBusca, Consumer<Boolean> aoEnviarBusca, int tentativaCampoBusca) {
        pesquisarMusica(consulta, podeAbrirBusca, aoEnviarBusca, tentativaCampoBusca, 0);
    }

    /**
     * 0.105.91 — se a pessoa pausou no player e pede outra música, a tela do
     * vídeo não tem campo de busca. Antes o JARVIS desistia com “não encontrei
     * um campo de busca”; agora ele volta do player (ação global BACK, nunca
     * coordenada) e refaz a busca na tela anterior.
     */
    private void pesquisarMusica(String consulta, boolean podeAbrirBusca, Consumer<Boolean> aoEnviarBusca,
                                 int tentativaCampoBusca, int voltasDoPlayer) {
        VoiceDiagnosticJournal.setPhase(this, "acao_midia", "busca_midia_iniciada");
        VoiceDiagnosticJournal.record(this, "acessibilidade_busca", "tentativa", "Busca solicitada; termo omitido; tentativa de campo=" + tentativaCampoBusca + ".");
        if (!exigirReVancedConfirmado()) {
            VoiceDiagnosticJournal.record(this, "acessibilidade_busca", "alvo_nao_confirmado", "A proteção do app-alvo bloqueou a busca.");
            if (aoEnviarBusca != null) aoEnviarBusca.accept(false);
            return;
        }
        String termo = consulta == null ? "" : consulta.trim();
        if (termo.isEmpty() || termo.length() > 100) {
            VoiceDiagnosticJournal.record(this, "acessibilidade_busca", "termo_vazio_ou_longo", "Validação local recusou termo vazio ou acima do limite; texto omitido.");
            definirEstado("Diga um gênero ou termo curto, por exemplo: ‘tocar sertanejo’. Nada foi pesquisado.");
            if (aoEnviarBusca != null) aoEnviarBusca.accept(false);
            return;
        }
        AccessibilityNodeInfo raiz = obterRaizDoAppAlvo();
        if (raiz == null) {
            VoiceDiagnosticJournal.record(this, "acessibilidade_busca", "arvore_indisponivel", "Não foi possível obter a árvore acessível do app-alvo.");
            if (aoEnviarBusca != null) aoEnviarBusca.accept(false);
            return;
        }
        try {
            List<AccessibilityNodeInfo> campos = new ArrayList<>();
            coletarCamposDeBusca(raiz, campos, new int[]{0}, 0);
            int editaveisVisiveis = contarCamposEditaveisVisiveis(raiz, new int[]{0}, 0);
            VoiceDiagnosticJournal.record(this, "acessibilidade_busca", "campos_encontrados_" + campos.size(),
                    "Contagem de campos de busca acessíveis identificados semanticamente; nenhum rótulo nem valor foi salvo.");
            VoiceDiagnosticJournal.record(this, "acessibilidade_busca", "editaveis_visiveis_" + editaveisVisiveis,
                    "Contagem ampla de controles editáveis visíveis (não garante que sejam campos de busca); rótulos e valores omitidos.");
            if (campos.size() != 1) {
                boolean nenhumCampo = campos.isEmpty();
                reciclar(campos);
                if (nenhumCampo && podeAbrirBusca) {
                    List<AccessibilityNodeInfo> botoesBusca = encontrarBotoesDeBusca(raiz);
                    VoiceDiagnosticJournal.record(this, "acessibilidade_busca",
                            "botoes_semanticos_busca_" + botoesBusca.size(),
                            "Contagem de controles clicáveis identificados por rótulo ou ID semântico de busca; conteúdo omitido.");
                    if (botoesBusca.size() == 1) {
                        AccessibilityNodeInfo botao = botoesBusca.get(0);
                        boolean abriu = botao.performAction(AccessibilityNodeInfo.ACTION_CLICK);
                        botao.recycle();
                        VoiceDiagnosticJournal.record(this, "acessibilidade_busca", abriu ? "botao_busca_aberto" : "botao_busca_recusado",
                                "Ação semântica no botão único de abrir busca; rótulo omitido.");
                        if (abriu) {
                            definirEstado("Abri a busca. Vou procurar o campo de texto; ainda não enviei nem iniciei música.");
                            principal.postDelayed(() -> pesquisarMusica(termo, false, aoEnviarBusca), 650L);
                            return;
                        }
                    } else {
                        VoiceDiagnosticJournal.record(this, "acessibilidade_busca",
                                botoesBusca.isEmpty() ? "botao_busca_nao_encontrado" : "botao_busca_ambiguo",
                                "Não foi possível abrir a busca de forma inequívoca; nenhuma alternativa por coordenadas foi usada.");
                        reciclar(botoesBusca);
                    }
                }
                if (nenhumCampo && podeAbrirBusca && tentarSairDoPlayerParaBusca(voltasDoPlayer)) {
                    principal.postDelayed(() -> pesquisarMusica(termo, true, aoEnviarBusca, 0, voltasDoPlayer + 1), 900L);
                    return;
                }
                if (nenhumCampo && !podeAbrirBusca && tentativaCampoBusca < 3) {
                    principal.postDelayed(() -> pesquisarMusica(termo, false, aoEnviarBusca, tentativaCampoBusca + 1), 500L);
                    return;
                }
                definirEstado(nenhumCampo
                        ? "Não encontrei a busca do YouTube nesta tela, nem depois de voltar do player. Abra a busca e repita o pedido; nada foi digitado."
                        : "Encontrei mais de um campo de busca possível; nada foi digitado.");
                if (aoEnviarBusca != null) aoEnviarBusca.accept(false);
                return;
            }
            AccessibilityNodeInfo campo = campos.get(0);
            try {
                boolean foco = campo.performAction(AccessibilityNodeInfo.ACTION_FOCUS);
                VoiceDiagnosticJournal.record(this, "acessibilidade_busca", foco ? "foco_aceito" : "foco_recusado",
                        "Resultado de ACTION_FOCUS no único campo de busca; valor omitido.");
                Bundle argumentos = new Bundle();
                argumentos.putCharSequence(AccessibilityNodeInfo.ACTION_ARGUMENT_SET_TEXT_CHARSEQUENCE, termo);
                if (!campo.performAction(AccessibilityNodeInfo.ACTION_SET_TEXT, argumentos)) {
                    VoiceDiagnosticJournal.record(this, "acessibilidade_busca", "set_text_recusado", "ACTION_SET_TEXT foi recusado pelo campo único.");
                    definirEstado("O campo de busca não aceitou o termo; nada foi enviado.");
                    if (aoEnviarBusca != null) aoEnviarBusca.accept(false);
                    return;
                }
                VoiceDiagnosticJournal.record(this, "acessibilidade_busca", "set_text_aceito", "ACTION_SET_TEXT aceitou termo; valor não registrado.");
                definirEstado("O termo foi colocado no campo; aguardando a interface atualizar antes de solicitar a pesquisa.");
                principal.postDelayed(() -> submeterBuscaAposAtualizarCampo(aoEnviarBusca), 300L);
            } finally {
                campo.recycle();
            }
        } finally {
            raiz.recycle();
        }
    }

    private boolean tecladoDeBuscaVisivel() {
        List<AccessibilityWindowInfo> janelas = getWindows();
        if (janelas == null) return false;
        boolean visivel = false;
        for (AccessibilityWindowInfo janela : janelas) {
            try {
                if (janela.getType() == AccessibilityWindowInfo.TYPE_INPUT_METHOD) visivel = true;
            } catch (RuntimeException ignorado) {
                // Se a janela do IME não puder ser consultada, não presumir que a busca foi enviada.
            } finally {
                janela.recycle();
            }
        }
        return visivel;
    }

    private boolean acionarAcaoDeBuscaDoIme() {
        List<AccessibilityWindowInfo> janelas = getWindows();
        if (janelas == null) return false;
        String[] rotulos = {"Pesquisar", "Buscar", "Search", "Go", "Ir"};
        try {
            for (String rotulo : rotulos) {
                List<AccessibilityNodeInfo> acoes = new ArrayList<>();
                for (AccessibilityWindowInfo janela : janelas) {
                    try {
                        if (janela.getType() != AccessibilityWindowInfo.TYPE_INPUT_METHOD) continue;
                        AccessibilityNodeInfo raizIme = janela.getRoot();
                        if (raizIme == null) continue;
                        try {
                            acoes.addAll(encontrarBotoesPorRotulo(raizIme, rotulo));
                        } finally {
                            raizIme.recycle();
                        }
                    } catch (RuntimeException ignorado) {
                        // Janelas IME transitórias podem desaparecer; ausência/ambiguidade falha fechada.
                    }
                }
                if (acoes.size() == 1) {
                    boolean aceito = acoes.get(0).performAction(AccessibilityNodeInfo.ACTION_CLICK);
                    reciclar(acoes);
                    return aceito;
                }
                boolean ambiguo = acoes.size() > 1;
                reciclar(acoes);
                if (ambiguo) return false;
            }
        } finally {
            for (AccessibilityWindowInfo janela : janelas) janela.recycle();
        }
        return false;
    }

    /**
     * 0.105.91 — o ReVanced toca em segundo plano e o controle do player só
     * aparece fora do app (barra de mídia do sistema). Procurar “Pausar” apenas
     * na árvore do app não reconhece o player; aqui também valem a página do
     * vídeo e os controles da janela de sistema.
     */
    private boolean telaDoPlayerVisivel() {
        if (controleDeMidiaNaJanelaDeNotificacao()) {
            VoiceDiagnosticJournal.record(this, "acessibilidade_busca", "player_em_segundo_plano_reconhecido",
                    "Os controles de mídia aparecem na janela do sistema, não na árvore do app; o player existe e está ativo.");
            return true;
        }
        if (paginaDeVideoVisivel()) return true;
        AccessibilityNodeInfo raiz = obterRaizDoAppAlvo();
        if (raiz == null) return false;
        try {
            for (String rotulo : new String[]{"Pausar", "Pause", "Pausar vídeo", "Pause video",
                    "Reproduzir", "Play", "Reproduzir vídeo", "Retomar", "Resume"}) {
                List<AccessibilityNodeInfo> controles = encontrarBotoesPorRotulo(raiz, rotulo);
                if (!controles.isEmpty()) {
                    reciclar(controles);
                    return true;
                }
            }
            return false;
        } catch (RuntimeException ignorado) {
            return false;
        } finally {
            raiz.recycle();
        }
    }

    /**
     * A barra de mídia do sistema existe tanto tocando (“Pausar”) quanto pausada
     * (“Reproduzir”). Ela é a única prova acessível de player em segundo plano.
     */
    private boolean controleDeMidiaNaJanelaDeNotificacao() {
        List<AccessibilityWindowInfo> janelas = getWindows();
        if (janelas == null) return false;
        boolean encontrado = false;
        try {
            for (AccessibilityWindowInfo janela : janelas) {
                if (janela.getType() != AccessibilityWindowInfo.TYPE_SYSTEM) continue;
                AccessibilityNodeInfo raiz = janela.getRoot();
                if (raiz == null) continue;
                try {
                    for (String rotulo : new String[]{"Pausar", "Pause", "Reproduzir", "Play", "Retomar", "Resume"}) {
                        List<AccessibilityNodeInfo> controles = encontrarBotoesPorRotulo(raiz, rotulo);
                        if (!controles.isEmpty()) {
                            reciclar(controles);
                            encontrado = true;
                            break;
                        }
                    }
                } finally {
                    raiz.recycle();
                }
                if (encontrado) break;
            }
            return encontrado;
        } catch (RuntimeException ignorado) {
            return false;
        } finally {
            for (AccessibilityWindowInfo janela : janelas) janela.recycle();
        }
    }

    /**
     * Sai da tela do player com BACK para reabrir a busca. Usa somente ação
     * global do Android: nenhuma coordenada e nenhum gesto.
     */
    private boolean tentarSairDoPlayerParaBusca(int voltasDoPlayer) {
        if (voltasDoPlayer >= MAX_VOLTAS_DO_PLAYER_PARA_BUSCA) return false;
        if (!modoConversa || appDaConversa == null || !"youtube".equals(appDaConversa)) return false;
        if (!telaDoPlayerVisivel()) return false;
        try {
            boolean voltou = performGlobalAction(GLOBAL_ACTION_BACK);
            VoiceDiagnosticJournal.record(this, "acessibilidade_busca",
                    voltou ? "volta_do_player_para_busca_aceita" : "volta_do_player_para_busca_recusada",
                    "A tela do player não expõe campo de busca; tentativa de voltar com ação global do Android. Nenhuma coordenada foi usada.");
            return voltou;
        } catch (Throwable erro) {
            VoiceDiagnosticJournal.record(this, "acessibilidade_busca", "volta_do_player_para_busca_falhou",
                    "A ação global de voltar não pôde ser executada; nada foi digitado.");
            return false;
        }
    }

    private void submeterBuscaAposAtualizarCampo(Consumer<Boolean> aoEnviarBusca) {
        if (!exigirReVancedConfirmado()) {
            if (aoEnviarBusca != null) aoEnviarBusca.accept(false);
            return;
        }
        AccessibilityNodeInfo raiz = obterRaizDoAppAlvo();
        if (raiz == null) {
            VoiceDiagnosticJournal.record(this, "acessibilidade_busca", "arvore_indisponivel_apos_texto",
                    "A árvore não estava disponível após atualizar o campo; a pesquisa não foi presumida como enviada.");
            if (aoEnviarBusca != null) aoEnviarBusca.accept(false);
            return;
        }

        boolean tecladoVisivelAntes = tecladoDeBuscaVisivel();
        boolean acaoAceita = false;
        try {
            // O campo e os botões podem ser substituídos quando o app processa ACTION_SET_TEXT.
            // Releia a árvore e só ative uma ação de busca inequívoca.
            acaoAceita = acionarBotaoDeBusca(raiz);
            if (!acaoAceita) {
                boolean teclaImeAceita = acionarAcaoDeBuscaDoIme();
                VoiceDiagnosticJournal.record(this, "acessibilidade_busca",
                        teclaImeAceita ? "tecla_ime_busca_aceita" : "tecla_ime_busca_indisponivel",
                        "Tentativa semântica após atualização do campo; nenhum toque por coordenadas.");
                acaoAceita = teclaImeAceita;
            }
            if (!acaoAceita) {
                List<AccessibilityNodeInfo> camposAtuais = new ArrayList<>();
                coletarCamposDeBusca(raiz, camposAtuais, new int[]{0}, 0);
                if (camposAtuais.size() == 1) {
                    try {
                        boolean imeAceito = camposAtuais.get(0).performAction(
                                AccessibilityNodeInfo.AccessibilityAction.ACTION_IME_ENTER.getId());
                        VoiceDiagnosticJournal.record(this, "acessibilidade_busca",
                                imeAceito ? "ime_busca_acao_aceita" : "ime_busca_acao_recusada",
                                "ACTION_IME_ENTER no campo atualizado; ainda não confirma submissão.");
                        acaoAceita = imeAceito;
                    } finally {
                        reciclar(camposAtuais);
                    }
                } else {
                    reciclar(camposAtuais);
                    VoiceDiagnosticJournal.record(this, "acessibilidade_busca", "campo_alterado_ou_ambiguo",
                            "O campo deixou de ser único após a atualização; nenhuma ação foi tentada.");
                }
            }
        } finally {
            raiz.recycle();
        }
        VoiceDiagnosticJournal.record(this, "acessibilidade_busca",
                acaoAceita ? "acao_submissao_aceita" : "acao_submissao_recusada",
                "Ação solicitada após atualização do campo; a busca só será confirmada por transição observável.");
        definirEstado(acaoAceita
                ? "Solicitei a pesquisa após atualizar o campo; vou conferir a transição antes de procurar resultados."
                : "O termo está no campo, mas a interface não aceitou uma ação de pesquisa. Nada foi selecionado.");
        confirmarEnvioDaBusca(tecladoVisivelAntes, acaoAceita, aoEnviarBusca);
    }

    private void confirmarEnvioDaBusca(boolean tecladoVisivelAntes, boolean acaoAceita,
                                       Consumer<Boolean> aoEnviarBusca) {
        principal.postDelayed(() -> {
            boolean tecladoContinuaVisivel = tecladoDeBuscaVisivel();
            boolean envioObservado = MediaSearchSubmission.wasObserved(
                    acaoAceita, tecladoVisivelAntes, tecladoContinuaVisivel);
            VoiceDiagnosticJournal.record(this, "acessibilidade_busca",
                    envioObservado ? "busca_envio_observado" : "busca_envio_nao_confirmado",
                    envioObservado
                            ? "A ação foi aceita e a janela do teclado fechou após a submissão."
                            : "A API aceitou/recusou uma ação, mas não houve transição observável que confirme o envio.");
            definirEstado(envioObservado
                    ? "A pesquisa foi submetida: o teclado fechou. Vou procurar resultados acessíveis antes de tocar."
                    : "O termo continua no campo, mas não confirmei a submissão da busca. Não vou escolher resultado; toque na lupa de pesquisa e tente novamente.");
            if (aoEnviarBusca != null) aoEnviarBusca.accept(envioObservado);
        }, 500L);
    }

    private List<AccessibilityNodeInfo> encontrarBotoesDeBusca(AccessibilityNodeInfo raiz) {
        List<AccessibilityNodeInfo> encontrados = new ArrayList<>();
        coletarBotoesDeBusca(raiz, encontrados, new int[]{0}, 0);
        return encontrados;
    }

    private void coletarBotoesDeBusca(AccessibilityNodeInfo no, List<AccessibilityNodeInfo> encontrados,
                                      int[] contagem, int profundidade) {
        if (no == null || contagem[0]++ >= MAX_NOS || profundidade > 40 || encontrados.size() > 2) return;
        if (no.isVisibleToUser() && no.isEnabled() && no.isClickable()
                && !no.isEditable() && !no.isPassword() && rotuloOuIdIndicaAcaoDeBusca(no)) {
            adicionarNoUnico(encontrados, no);
        }
        for (int i = 0; i < no.getChildCount() && encontrados.size() <= 2; i++) {
            AccessibilityNodeInfo filho = no.getChild(i);
            if (filho == null) continue;
            try {
                coletarBotoesDeBusca(filho, encontrados, contagem, profundidade + 1);
            } finally {
                filho.recycle();
            }
        }
    }

    private boolean rotuloOuIdIndicaAcaoDeBusca(AccessibilityNodeInfo no) {
        String rotulo = normalizar(rotuloDoNo(no));
        boolean rotuloBusca = rotulo.matches("^(buscar|pesquisar|search|busca|pesquisa)( no youtube| youtube| videos| video| musica| music)?$");
        String id = normalizar(no.getViewIdResourceName());
        boolean idBusca = id.matches("(.* )?(search|buscar|pesquisar)( button| btn| icon| view| menu| action| box)?$");
        return rotuloBusca || idBusca;
    }

    private boolean acionarBotaoDeBusca(AccessibilityNodeInfo raiz) {
        List<AccessibilityNodeInfo> botoes = encontrarBotoesDeBusca(raiz);
        if (botoes.size() != 1) {
            reciclar(botoes);
            return false;
        }
        AccessibilityNodeInfo botao = botoes.get(0);
        boolean acionado = botao.performAction(AccessibilityNodeInfo.ACTION_CLICK);
        botao.recycle();
        return acionado;
    }

    private void coletarCamposDeBusca(AccessibilityNodeInfo no, List<AccessibilityNodeInfo> campos,
                                      int[] contagem, int profundidade) {
        if (no == null || contagem[0]++ >= MAX_NOS || profundidade > 40 || campos.size() > 4) return;
        if (no.isVisibleToUser() && no.isEnabled() && no.isEditable() && !no.isPassword()) {
            StringBuilder identificacao = new StringBuilder();
            CharSequence dica = no.getHintText();
            CharSequence descricao = no.getContentDescription();
            String id = no.getViewIdResourceName();
            if (dica != null) identificacao.append(dica).append(' ');
            if (descricao != null) identificacao.append(descricao).append(' ');
            if (id != null) identificacao.append(id).append(' ');
            String chave = normalizar(identificacao.toString());
            if (contemAlgum(chave, "buscar", "pesquisar", "search", "query")) {
                campos.add(AccessibilityNodeInfo.obtain(no));
            }
        }
        for (int i = 0; i < no.getChildCount() && campos.size() <= 4; i++) {
            AccessibilityNodeInfo filho = no.getChild(i);
            if (filho == null) continue;
            try {
                coletarCamposDeBusca(filho, campos, contagem, profundidade + 1);
            } finally {
                filho.recycle();
            }
        }
    }

    private int contarCamposEditaveisVisiveis(AccessibilityNodeInfo no, int[] contagem, int profundidade) {
        if (no == null || contagem[0]++ >= MAX_NOS || profundidade > 40) return 0;
        int encontrados = no.isVisibleToUser() && no.isEnabled() && no.isEditable() && !no.isPassword() ? 1 : 0;
        for (int i = 0; i < no.getChildCount(); i++) {
            AccessibilityNodeInfo filho = no.getChild(i);
            if (filho == null) continue;
            try {
                encontrados += contarCamposEditaveisVisiveis(filho, contagem, profundidade + 1);
            } finally {
                filho.recycle();
            }
        }
        return encontrados;
    }

    private void voltarFaixaMusical() {
        controlarFaixaMusical(false);
    }

    private void avancarFaixaMusical() {
        controlarFaixaMusical(true);
    }

    private void controlarFaixaMusical(boolean proxima) {
        if (!exigirReVancedConfirmado()) return;
        AccessibilityNodeInfo raiz = obterRaizDoAppAlvo();
        if (raiz == null) return;
        try {
            String[] rotulos = proxima
                    ? new String[]{"Próxima música", "Próxima faixa", "Avançar faixa", "Next track", "Next song", "Next"}
                    : new String[]{"Música anterior", "Faixa anterior", "Previous track", "Previous song", "Previous"};
            String acao = proxima ? "próxima faixa" : "faixa anterior";
            for (String rotulo : rotulos) {
                List<AccessibilityNodeInfo> alvos = encontrarBotoesPorRotulo(raiz, rotulo);
                if (alvos.size() == 1) {
                    AccessibilityNodeInfo alvo = alvos.get(0);
                    boolean clicado = alvo.performAction(AccessibilityNodeInfo.ACTION_CLICK);
                    alvo.recycle();
                    definirEstado(clicado
                            ? "Acionei o controle acessível ‘" + rotulo + "’. O JARVIS não consegue confirmar só pelo clique se a " + acao + " começou."
                            : "O app recusou o controle de " + acao + "; nada mais foi tentado.");
                    return;
                }
                if (alvos.size() > 1) {
                    reciclar(alvos);
                    definirEstado("O controle ‘" + rotulo + "’ não é único; não acionei " + acao + " para evitar a ação errada.");
                    return;
                }
            }
            definirEstado("Não encontrei um controle acessível específico de " + acao + ". Não fiz gesto de deslizar, pois ele poderia trocar de vídeo em vez de música.");
        } finally {
            raiz.recycle();
        }
    }

    private String removerPrefixoMensagem(String texto) {
        String limpo = texto.trim();
        String normalizado = normalizar(limpo);
        String[] prefixos = {"mensagem: ", "mensagem ", "dizendo ", "texto: "};
        for (String prefixo : prefixos) {
            if (normalizado.startsWith(prefixo)) {
                return limpo.substring(Math.min(prefixo.length(), limpo.length())).trim();
            }
        }
        return limpo;
    }

    private void avancarConteudo() {
        AccessibilityNodeInfo raiz = obterRaizDoAppAlvo();
        if (raiz == null) return;
        raiz.recycle();
        if (android.os.Build.VERSION.SDK_INT < 24) {
            definirEstado("O Android não oferece o gesto de deslizar nesta versão.");
            return;
        }
        int largura = getResources().getDisplayMetrics().widthPixels;
        int altura = getResources().getDisplayMetrics().heightPixels;
        Path caminho = new Path();
        caminho.moveTo(largura * 0.52f, altura * 0.82f);
        caminho.lineTo(largura * 0.52f, altura * 0.30f);
        GestureDescription gesto = new GestureDescription.Builder()
                .addStroke(new GestureDescription.StrokeDescription(caminho, 0, 360))
                .build();
        boolean enviado = dispatchGesture(gesto, new GestureResultCallback() {
            @Override public void onCompleted(GestureDescription description) {
                definirEstado("Gesto de avançar concluído no app selecionado.");
            }
            @Override public void onCancelled(GestureDescription description) {
                definirEstado("O app cancelou o gesto; nada mais foi tentado.");
            }
        }, principal);
        if (!enviado) definirEstado("O Android não aceitou o gesto; nada foi avançado.");
    }

    private void controlarReproducao(boolean retomar) {
        AccessibilityNodeInfo raiz = obterRaizDoAppAlvo();
        if (raiz == null) return;
        try {
            List<AccessibilityNodeInfo> correspondencias = encontrarBotoesSemanticos(raiz, retomar);
            if (correspondencias.isEmpty()) {
                definirEstado(retomar
                        ? "Não encontrei um botão acessível de reproduzir; nada foi clicado."
                        : "Não encontrei um botão acessível de pausar; nada foi clicado.");
                return;
            }
            if (correspondencias.size() > 1) {
                definirEstado("Há mais de um controle de reprodução; não cliquei para evitar o alvo errado.");
                reciclar(correspondencias);
                return;
            }
            AccessibilityNodeInfo alvo = correspondencias.get(0);
            boolean clicou = alvo.performAction(AccessibilityNodeInfo.ACTION_CLICK);
            alvo.recycle();
            definirEstado(clicou
                    ? (retomar ? "Reprodução acionada." : "Pausa acionada.")
                    : "O app recusou o clique acessível; nada mais foi tentado.");
        } finally {
            raiz.recycle();
        }
    }

    private List<AccessibilityNodeInfo> encontrarBotoesSemanticos(AccessibilityNodeInfo raiz, boolean retomar) {
        List<AccessibilityNodeInfo> encontrados = new ArrayList<>();
        visitarBotoes(raiz, encontrados, new int[]{0}, 0, retomar);
        return encontrados;
    }

    private void visitarBotoes(AccessibilityNodeInfo no, List<AccessibilityNodeInfo> encontrados,
                              int[] contagem, int profundidade, boolean retomar) {
        if (no == null || contagem[0]++ >= MAX_NOS || profundidade > 40 || encontrados.size() > 2) return;
        if (no.isVisibleToUser() && no.isEnabled() && no.isClickable() && !no.isPassword()) {
            String rotulo = rotuloDoNo(no);
            String chave = normalizar(rotulo);
            boolean corresponde = retomar
                    ? chave.contains("play") || chave.contains("reproduzir") || chave.contains("retomar")
                    : chave.contains("pause") || chave.contains("pausar") || chave.contains("pausa");
            if (corresponde && !rotulo.isEmpty()) adicionarNoUnico(encontrados, no);
        }
        for (int i = 0; i < no.getChildCount() && encontrados.size() <= 2; i++) {
            AccessibilityNodeInfo filho = no.getChild(i);
            if (filho == null) continue;
            try {
                visitarBotoes(filho, encontrados, contagem, profundidade + 1, retomar);
            } finally {
                filho.recycle();
            }
        }
    }

    private void mostrarAcoesAcessiveis() {
        AccessibilityNodeInfo raiz = obterRaizDoAppAlvo();
        if (raiz == null) return;
        Map<String, ClickLabel> rotulos = new LinkedHashMap<>();
        try {
            recolherRotulosClicaveis(raiz, rotulos, new int[]{0}, 0);
        } finally {
            raiz.recycle();
        }
        if (rotulos.isEmpty()) {
            definirEstado("Não encontrei controles com rótulos acessíveis nesta tela.");
            return;
        }
        mostrarPainel("Controles acessíveis", "Selecione o rótulo exato. Ações de apagar, pagar, transferir, ligar e semelhantes são bloqueadas.");
        int mostrados = 0;
        for (ClickLabel item : rotulos.values()) {
            if (mostrados >= 14) break;
            if (acaoBloqueada(item.texto)) continue;
            String rotulo = item.texto;
            if (item.quantidade > 1) {
                adicionarBotaoAoPainel(rotulo + " · repetido, não clicável", () -> definirEstado("O rótulo aparece mais de uma vez; não cliquei."));
            } else {
                adicionarBotaoAoPainel(rotulo, () -> clicarPorRotulo(rotulo));
            }
            mostrados++;
        }
        if (mostrados == 0) {
            adicionarBotaoAoPainel("Nenhuma ação permitida encontrada", () -> definirEstado("Nada foi clicado."));
        }
    }

    private void recolherRotulosClicaveis(AccessibilityNodeInfo no, Map<String, ClickLabel> rotulos,
                                           int[] contagem, int profundidade) {
        if (no == null || contagem[0]++ >= MAX_NOS || profundidade > 40 || rotulos.size() >= 40) return;
        if (no.isVisibleToUser() && no.isEnabled() && no.isClickable() && !no.isPassword()) {
            String rotulo = rotuloDoNo(no).trim();
            if (!rotulo.isEmpty() && rotulo.length() <= 80) {
                String chave = normalizar(rotulo);
                ClickLabel existente = rotulos.get(chave);
                if (existente == null) rotulos.put(chave, new ClickLabel(rotulo));
                else existente.quantidade++;
            }
        }
        for (int i = 0; i < no.getChildCount() && rotulos.size() < 40; i++) {
            AccessibilityNodeInfo filho = no.getChild(i);
            if (filho == null) continue;
            try {
                recolherRotulosClicaveis(filho, rotulos, contagem, profundidade + 1);
            } finally {
                filho.recycle();
            }
        }
    }

    private void clicarPorRotulo(String rotulo) {
        String consultado = rotulo == null ? "" : rotulo.trim();
        if (consultado.isEmpty()) return;
        if (acaoBloqueada(consultado)) {
            definirEstado("Esse tipo de ação está bloqueado nesta versão; nada foi clicado.");
            return;
        }
        if (acaoDeEnvioOuPublicacao(consultado)) {
            pedirConfirmacaoDeEnvio(consultado);
            return;
        }
        AccessibilityNodeInfo raiz = obterRaizDoAppAlvo();
        if (raiz == null) return;
        try {
            List<AccessibilityNodeInfo> alvos = encontrarBotoesPorRotulo(raiz, consultado);
            if (alvos.isEmpty()) {
                definirEstado("Não encontrei um controle acessível com esse rótulo; nada foi clicado.");
            } else if (alvos.size() > 1) {
                definirEstado("O rótulo não é único nesta tela; nada foi clicado.");
                reciclar(alvos);
            } else {
                AccessibilityNodeInfo alvo = alvos.get(0);
                boolean sucesso = alvo.performAction(AccessibilityNodeInfo.ACTION_CLICK);
                alvo.recycle();
                definirEstado(sucesso ? "Clique acessível executado." : "O app recusou o clique; nada mais foi tentado.");
            }
        } finally {
            raiz.recycle();
        }
    }

    private List<AccessibilityNodeInfo> encontrarBotoesPorRotulo(AccessibilityNodeInfo raiz, String rotulo) {
        List<AccessibilityNodeInfo> encontrados = new ArrayList<>();
        String consultado = normalizar(rotulo);
        visitarBotoesPorRotulo(raiz, consultado, encontrados, new int[]{0}, 0);
        return encontrados;
    }

    private void visitarBotoesPorRotulo(AccessibilityNodeInfo no, String consultado,
                                        List<AccessibilityNodeInfo> encontrados, int[] contagem, int profundidade) {
        if (no == null || contagem[0]++ >= MAX_NOS || profundidade > 40 || encontrados.size() > 2) return;
        if (no.isVisibleToUser() && no.isEnabled() && no.isClickable() && !no.isPassword()) {
            if (normalizar(rotuloDoNo(no)).equals(consultado)) adicionarNoUnico(encontrados, no);
        }
        for (int i = 0; i < no.getChildCount() && encontrados.size() <= 2; i++) {
            AccessibilityNodeInfo filho = no.getChild(i);
            if (filho == null) continue;
            try {
                visitarBotoesPorRotulo(filho, consultado, encontrados, contagem, profundidade + 1);
            } finally {
                filho.recycle();
            }
        }
    }

    private void adicionarNoUnico(List<AccessibilityNodeInfo> nos, AccessibilityNodeInfo no) {
        for (AccessibilityNodeInfo existente : nos) {
            if (existente.equals(no)) return;
        }
        nos.add(AccessibilityNodeInfo.obtain(no));
    }

    private void reciclar(List<AccessibilityNodeInfo> nos) {
        for (AccessibilityNodeInfo no : nos) no.recycle();
        nos.clear();
    }

    private void confirmarLeituraDoHistorico() {
        AccessibilityNodeInfo raiz = obterRaizDoAppAlvo();
        if (raiz == null) return;
        String cabecalho;
        boolean rolavel;
        try {
            cabecalho = detectarCabecalho(raiz);
            rolavel = temConteudoRolavel(raiz);
        } finally {
            raiz.recycle();
        }
        if (!rolavel) {
            definirEstado("Não encontrei uma lista rolável acessível. Não tentei varrer o app.");
            return;
        }
        if (cabecalho.isEmpty()) {
            definirEstado("Não consegui identificar um título de conversa confiável; não vou percorrer o histórico.");
            return;
        }
        String identificacao = "título visível: “" + cabecalho + "”";
        mostrarPainel("Ler uma conversa escolhida",
                "App: " + nomeAppAlvo + "\n" + identificacao
                        + "\n\nConfirme que você abriu o chat certo. Vou percorrer somente o conteúdo acessível deste app durante a sessão. A leitura fica temporária na memória do aparelho; não é enviada nem guardada como perfil.");
        adicionarBotaoAoPainel("Confirmar leitura desta conversa", () -> iniciarLeituraDoHistorico(cabecalho));
        adicionarBotaoAoPainel("Cancelar", () -> {
            limparHistorico();
            definirEstado("Leitura do histórico cancelada; nenhum texto foi guardado.");
        });
    }

    private void iniciarLeituraDoHistorico(String cabecalho) {
        limparHistorico();
        cabecalhoHistorico = cabecalho;
        lendoHistorico = true;
        definirEstado("Percorrendo somente a conversa selecionada. Nada será enviado ao PC ou ao Drive sem sua confirmação explícita.");
        mostrarPainel("Leitura do histórico ativa", "Somente o app/conversa que você abriu. Limites: cinco minutos, 80 telas e 20.000 caracteres acessíveis. A leitura permanece temporária; o envio ao PC e ao Drive exige uma confirmação separada.");
        adicionarBotaoAoPainel("Parar leitura", () -> finalizarLeituraDoHistorico(true));
        principal.post(lerProximaPagina);
    }

    private void lerProximaPaginaDoHistorico() {
        if (!estaAtiva() || !lendoHistorico) return;
        AccessibilityNodeInfo raiz = obterRaizDoAppAlvo();
        if (raiz == null) {
            finalizarLeituraDoHistorico(false);
            return;
        }
        boolean deveRolar;
        try {
            String cabecalhoAtual = detectarCabecalho(raiz);
            if (cabecalhoHistorico == null || !cabecalhoHistorico.equals(cabecalhoAtual)) {
                finalizarLeituraDoHistorico(true);
                return;
            }
            List<String> linhas = extrairLinhas(raiz, MAX_LINHAS_TELA);
            String pagina = String.join("\n", linhas);
            String assinatura = normalizar(pagina);
            if (assinatura.isEmpty() || !assinaturasHistorico.add(assinatura)) {
                paginasSemNovasLinhas++;
            } else {
                paginasSemNovasLinhas = 0;
                paginasHistorico.add(linhas);
                caracteresLidos += pagina.length();
            }
            paginasLidas++;

            deveRolar = paginasLidas < MAX_HISTORICO_PAGINAS
                    && caracteresLidos < MAX_HISTORICO_CARACTERES
                    && paginasSemNovasLinhas < 2;
            if (deveRolar) deveRolar = rolarParaMensagensAntigas(raiz);
        } finally {
            raiz.recycle();
        }

        if (deveRolar) {
            definirEstado("Histórico: " + paginasLidas + " telas acessíveis; nenhum dado foi enviado.");
            principal.postDelayed(lerProximaPagina, INTERVALO_HISTORICO_MS);
        } else {
            finalizarLeituraDoHistorico(false);
        }
    }

    private boolean rolarParaMensagensAntigas(AccessibilityNodeInfo raiz) {
        AccessibilityNodeInfo rolavel = encontrarNoRolavel(raiz, new int[]{0}, 0);
        if (rolavel != null) {
            boolean executou = rolavel.performAction(AccessibilityNodeInfo.ACTION_SCROLL_BACKWARD);
            rolavel.recycle();
            if (executou) return true;
        }
        if (android.os.Build.VERSION.SDK_INT < 24) return false;
        int largura = getResources().getDisplayMetrics().widthPixels;
        int altura = getResources().getDisplayMetrics().heightPixels;
        Path caminho = new Path();
        caminho.moveTo(largura * 0.52f, altura * 0.54f);
        caminho.lineTo(largura * 0.52f, altura * 0.80f);
        GestureDescription gesto = new GestureDescription.Builder()
                .addStroke(new GestureDescription.StrokeDescription(caminho, 0, 420))
                .build();
        return dispatchGesture(gesto, null, principal);
    }

    private AccessibilityNodeInfo encontrarNoRolavel(AccessibilityNodeInfo no, int[] contagem, int profundidade) {
        if (no == null || contagem[0]++ >= MAX_NOS || profundidade > 40) return null;
        if (no.isVisibleToUser() && no.isScrollable()) return AccessibilityNodeInfo.obtain(no);
        for (int i = 0; i < no.getChildCount(); i++) {
            AccessibilityNodeInfo filho = no.getChild(i);
            if (filho == null) continue;
            AccessibilityNodeInfo resultado;
            try {
                resultado = encontrarNoRolavel(filho, contagem, profundidade + 1);
            } finally {
                filho.recycle();
            }
            if (resultado != null) return resultado;
        }
        return null;
    }

    private boolean temConteudoRolavel(AccessibilityNodeInfo raiz) {
        AccessibilityNodeInfo rolavel = encontrarNoRolavel(raiz, new int[]{0}, 0);
        if (rolavel == null) return false;
        rolavel.recycle();
        return true;
    }

    private void finalizarLeituraDoHistorico(boolean cancelada) {
        principal.removeCallbacks(lerProximaPagina);
        boolean haviaLeitura = lendoHistorico;
        lendoHistorico = false;
        if (cancelada) {
            limparHistorico();
            definirEstado("Leitura interrompida; o texto temporário foi apagado.");
            return;
        }
        if (!haviaLeitura && paginasHistorico.isEmpty()) return;
        if (paginasHistorico.isEmpty()) {
            definirEstado("Não encontrei mensagens acessíveis nesta conversa; nenhum perfil foi criado.");
            limparHistorico();
            return;
        }
        List<String> cronologicas = new ArrayList<>();
        for (int i = paginasHistorico.size() - 1; i >= 0; i--) cronologicas.addAll(paginasHistorico.get(i));
        StringBuilder texto = new StringBuilder();
        boolean limiteAtingido = caracteresLidos >= MAX_HISTORICO_CARACTERES
                || paginasLidas >= MAX_HISTORICO_PAGINAS;
        for (String linha : cronologicas) {
            if (texto.length() > 0) texto.append('\n');
            if (texto.length() + linha.length() > MAX_HISTORICO_CARACTERES) {
                limiteAtingido = true;
                break;
            }
            texto.append(linha);
        }
        if (texto.toString().trim().isEmpty()) {
            definirEstado("Não encontrei texto de mensagem acessível; nada foi enviado ou salvo.");
            limparHistorico();
            return;
        }
        tituloTranscricao = detectarCabecalhoAtual();
        aplicativoTranscricao = nomeAppAlvo == null ? "App não identificado" : nomeAppAlvo;
        paginasTranscricaoConcluida = paginasLidas;
        transcricaoTruncada = limiteAtingido;
        transcricaoTemporaria = texto.toString();
        idGravacaoPendente = null;
        mostrarTranscricaoTemporaria();
    }

    private void mostrarTranscricaoTemporaria() {
        if (transcricaoTemporaria == null) return;
        String vinculo = tituloTranscricao == null || tituloTranscricao.isEmpty()
                ? "Cabeçalho não identificado; confira se este é o chat certo."
                : "Título visível: “" + tituloTranscricao + "” — confira se é a pessoa certa.";
        String limite = transcricaoTruncada
                ? "O limite de 80 telas ou 20.000 caracteres foi atingido; pode faltar parte do histórico."
                : "A rolagem acessível terminou; isso não garante que o app exponha todo o histórico.";
        mostrarPainel("Leitura concluída · temporária",
                "App: " + aplicativoTranscricao + "\n" + vinculo
                        + "\nTelas acessíveis: " + paginasTranscricaoConcluida
                        + "\nCaracteres acessíveis: " + transcricaoTemporaria.length()
                        + "\n\n" + limite
                        + "\nNada foi enviado ao PC/Drive ou associado a um perfil. Revise o texto antes de decidir.\n\n"
                        + transcricaoTemporaria);
        if (leitorPronto) adicionarBotaoAoPainel("Ler em voz alta no aparelho", () -> falarEmPartes(transcricaoTemporaria));
        adicionarBotaoAoPainel("Salvar transcrição no Drive", this::confirmarGravacaoNoDrive);
        adicionarBotaoAoPainel("Apagar agora", () -> {
            limparHistorico();
            mostrarPainel("Histórico apagado", "O texto temporário foi removido do aparelho. Nenhum arquivo foi criado.");
            definirEstado("Histórico temporário apagado.");
        });
        definirEstado("Leitura concluída. O texto ainda é temporário; salvar exige uma confirmação separada.");
    }

    private boolean conversaAindaEstaAberta() {
        if (!estaAtiva() || pacoteAlvo == null || !pacoteAlvo.equals(pacoteEmPrimeiroPlano())) return false;
        String tituloAtual = detectarCabecalhoAtual();
        return tituloTranscricao != null && !tituloTranscricao.isEmpty() && tituloTranscricao.equals(tituloAtual);
    }

    private void confirmarGravacaoNoDrive() {
        if (transcricaoTemporaria == null || transcricaoTemporaria.isEmpty()) return;
        if (!conversaAindaEstaAberta()) {
            encerrarSessaoNaUi("O app ou o título do chat mudou; não enviei nem salvei a transcrição.");
            return;
        }
        String avisoLimite = transcricaoTruncada
                ? "\nA transcrição atingiu o limite; ela pode estar incompleta."
                : "\nO histórico acessível pode não ser a conversa inteira.";
        mostrarPainel("Confirme a gravação no Google Drive",
                "Destino: pasta Conversas no Drive sincronizado do PC.\n"
                        + "App: " + aplicativoTranscricao + "\nTítulo visível: “" + tituloTranscricao + "”\n"
                        + "Caracteres: " + transcricaoTemporaria.length() + avisoLimite + "\n\n"
                        + "O JARVIS enviará este texto ao servidor JARVIS local somente agora, após este toque. O arquivo herda as permissões da pasta do Drive; confira se ela não está compartilhada. Se o servidor usar http://, a rede local não criptografa o texto; confirme que está em um Wi-Fi confiável. Não será enviado a uma IA.\n\n"
                        + "Linhas que claramente indiquem senha, PIN, CVV ou código e números de cartão detectáveis serão ocultados. A detecção não é infalível; revise o texto. Dados bancários comuns podem permanecer na transcrição.");
        adicionarBotaoAoPainel("Confirmar e salvar no Drive", this::enviarTranscricaoAoDrive);
        adicionarBotaoAoPainel("Voltar à transcrição", this::mostrarTranscricaoTemporaria);
        adicionarBotaoAoPainel("Apagar texto temporário", () -> {
            limparHistorico();
            mostrarPainel("Histórico apagado", "O texto temporário foi removido. Nada foi enviado ou gravado.");
            definirEstado("Histórico temporário apagado.");
        });
    }

    private URL urlDaRotaDeMemoria() throws Exception {
        String base = getSharedPreferences(MainActivity.PREFS, MODE_PRIVATE)
                .getString(MainActivity.CHAVE_SERVIDOR, "").trim();
        if (base.isEmpty()) throw new IOException("Configure primeiro o endereço do servidor JARVIS no app.");
        URI uri = new URI(base);
        String esquema = uri.getScheme() == null ? "" : uri.getScheme().toLowerCase(Locale.ROOT);
        if ((!"http".equals(esquema) && !"https".equals(esquema))
                || uri.getHost() == null || uri.getHost().isEmpty() || uri.getUserInfo() != null) {
            throw new IOException("O endereço do servidor JARVIS configurado não é válido.");
        }
        return new URL(uri.getScheme(), uri.getHost(), uri.getPort(), "/api/celular/memoria/conversa");
    }

    private void enviarTranscricaoAoDrive() {
        if (transcricaoTemporaria == null || transcricaoTemporaria.isEmpty()) return;
        if (!conversaAindaEstaAberta()) {
            encerrarSessaoNaUi("O app ou o título do chat mudou; não enviei nem salvei a transcrição.");
            return;
        }
        final URL endpoint;
        try {
            endpoint = urlDaRotaDeMemoria();
        } catch (Exception erro) {
            mostrarPainel("Não foi possível conectar ao Drive",
                    erro.getMessage() + "\nNenhum texto foi enviado; a transcrição continua temporária.");
            adicionarBotaoAoPainel("Voltar à transcrição", this::mostrarTranscricaoTemporaria);
            return;
        }
        if (idGravacaoPendente == null) idGravacaoPendente = UUID.randomUUID().toString();
        final String idPedido = idGravacaoPendente;
        final String corpo;
        try {
            JSONObject pedido = new JSONObject();
            pedido.put("requestId", idPedido);
            pedido.put("appName", aplicativoTranscricao);
            pedido.put("chatTitle", tituloTranscricao);
            pedido.put("text", transcricaoTemporaria);
            pedido.put("truncated", transcricaoTruncada);
            pedido.put("confirmed", true);
            corpo = pedido.toString();
        } catch (JSONException erro) {
            definirEstado("Não consegui preparar o arquivo; nada foi enviado.");
            return;
        }

        mostrarPainel("Gravando transcrição…", "Enviando o texto confirmado pela rede privada ao servidor JARVIS do PC. O conteúdo não vai para uma IA.");
        definirEstado("Gravando somente a conversa que você confirmou.");
        try {
            executorMemoria.execute(() -> executarGravacaoTranscricao(endpoint, corpo));
        } catch (RuntimeException erro) {
            definirEstado("O serviço não conseguiu iniciar a gravação; a transcrição continua temporária.");
            mostrarTranscricaoTemporaria();
        }
    }

    private void executarGravacaoTranscricao(URL endpoint, String corpo) {
        HttpURLConnection conexao = null;
        try {
            conexao = (HttpURLConnection) endpoint.openConnection();
            conexao.setRequestMethod("POST");
            conexao.setConnectTimeout(8000);
            conexao.setReadTimeout(20000);
            conexao.setInstanceFollowRedirects(false);
            conexao.setUseCaches(false);
            conexao.setDoOutput(true);
            conexao.setRequestProperty("Content-Type", "application/json; charset=utf-8");
            conexao.setRequestProperty("Accept", "application/json");
            String cookie = CookieManager.getInstance().getCookie(endpoint.toString());
            if (cookie != null && !cookie.isEmpty()) conexao.setRequestProperty("Cookie", cookie);
            byte[] bytes = corpo.getBytes(StandardCharsets.UTF_8);
            conexao.setFixedLengthStreamingMode(bytes.length);
            try (OutputStream saida = conexao.getOutputStream()) {
                saida.write(bytes);
                saida.flush();
            }

            int codigo = conexao.getResponseCode();
            String resposta = lerRespostaLimitada(conexao, codigo);
            JSONObject json = new JSONObject(resposta);
            if (codigo < 200 || codigo >= 300 || !json.optBoolean("ok", false)) {
                JSONObject erro = json.optJSONObject("error");
                String mensagem = erro == null ? "O servidor não confirmou a gravação." : erro.optString("message", "O servidor não confirmou a gravação.");
                throw new IOException(mensagem);
            }
            JSONObject resultado = json.optJSONObject("result");
            if (resultado == null) throw new IOException("O servidor respondeu sem confirmar o arquivo.");
            String arquivo = resultado.optString("arquivo", "transcrição");
            String revisar = resultado.optString("revisar_em", "daqui a 30 dias");
            boolean jaExistia = !resultado.optBoolean("criado", false);
            int trechosOcultados = resultado.optInt("conteudos_ocultados", 0);
            registrarLembreteDeRevisao();
            final String recibo = (jaExistia ? "O pedido já tinha sido gravado; não criei uma cópia duplicada. " : "Arquivo criado: ")
                    + arquivo + " na pasta Conversas. Revisar após " + revisar + "."
                    + (trechosOcultados > 0 ? " Trechos ocultados por possível credencial: " + trechosOcultados + "." : "")
                    + "\nO Drive para computador pode levar um tempo para sincronizar.";
            principal.post(() -> {
                if (instancia != this || !sessaoAtiva) return;
                limparHistorico();
                mostrarPainel("Gravação confirmada", recibo);
                definirEstado("Transcrição salva na pasta sincronizada; o lembrete de revisão é local e não apaga arquivos.");
            });
        } catch (Exception erro) {
            String mensagem = erro.getMessage();
            if (mensagem == null || mensagem.trim().isEmpty()) mensagem = "Falha de conexão ou resposta inesperada.";
            if (mensagem.length() > 220) mensagem = mensagem.substring(0, 220);
            final String motivo = mensagem;
            principal.post(() -> {
                if (instancia != this || !sessaoAtiva) return;
                mostrarPainel("Gravação não confirmada",
                        "Não consegui confirmar o resultado: " + motivo + "\n\nA transcrição continua temporária. Se tentar de novo, o mesmo identificador será usado para evitar duplicatas.");
                adicionarBotaoAoPainel("Tentar novamente com segurança", this::enviarTranscricaoAoDrive);
                adicionarBotaoAoPainel("Voltar à transcrição", this::mostrarTranscricaoTemporaria);
                definirEstado("Revise a pasta Conversas antes de repetir; uma gravação já recebida não será duplicada.");
            });
        } finally {
            if (conexao != null) conexao.disconnect();
        }
    }

    private String lerRespostaLimitada(HttpURLConnection conexao, int codigo) throws IOException {
        InputStream fluxo = codigo >= 400 ? conexao.getErrorStream() : conexao.getInputStream();
        if (fluxo == null) return "{}";
        try (InputStream entrada = fluxo; ByteArrayOutputStream buffer = new ByteArrayOutputStream()) {
            byte[] bloco = new byte[2048];
            int lidos;
            while ((lidos = entrada.read(bloco)) != -1) {
                if (buffer.size() + lidos > MAX_RESPOSTA_REDE_BYTES) {
                    throw new IOException("A resposta do servidor passou do limite seguro.");
                }
                buffer.write(bloco, 0, lidos);
            }
            return new String(buffer.toByteArray(), StandardCharsets.UTF_8);
        }
    }

    private void registrarLembreteDeRevisao() {
        SharedPreferences preferencias = getSharedPreferences(MainActivity.PREFS, MODE_PRIVATE);
        long proximaRevisao = System.currentTimeMillis() + TimeUnit.DAYS.toMillis(DIAS_PARA_REVISAO);
        long existente = preferencias.getLong(MainActivity.CHAVE_REVISAO_MEMORIAS, 0L);
        if (existente > 0L) proximaRevisao = Math.min(existente, proximaRevisao);
        preferencias.edit().putLong(MainActivity.CHAVE_REVISAO_MEMORIAS, proximaRevisao).apply();
    }

    private String detectarCabecalhoAtual() {
        AccessibilityNodeInfo raiz = obterRaizDoAppAlvo();
        if (raiz == null) return "";
        try {
            return detectarCabecalho(raiz);
        } finally {
            raiz.recycle();
        }
    }

    private void limparHistorico() {
        principal.removeCallbacks(lerProximaPagina);
        lendoHistorico = false;
        paginasLidas = 0;
        caracteresLidos = 0;
        paginasSemNovasLinhas = 0;
        assinaturasHistorico.clear();
        paginasHistorico.clear();
        cabecalhoHistorico = null;
        paginasTranscricaoConcluida = 0;
        transcricaoTruncada = false;
        transcricaoTemporaria = null;
        tituloTranscricao = null;
        aplicativoTranscricao = null;
        idGravacaoPendente = null;
    }

    private void confirmarInsercaoDeRascunho(String texto) {
        if (texto.length() > 1500) {
            definirEstado("O rascunho ficou grande demais para uma ação segura; nada foi inserido.");
            return;
        }
        AccessibilityNodeInfo raiz = obterRaizDoAppAlvo();
        if (raiz == null) return;
        String cabecalho;
        boolean campoVazio;
        try {
            cabecalho = detectarCabecalho(raiz);
            AccessibilityNodeInfo campo = encontrarCampoEditavelUnico(raiz);
            campoVazio = campo != null && textoDoCampo(campo).trim().isEmpty();
            if (campo != null) campo.recycle();
        } finally {
            raiz.recycle();
        }
        if (!campoVazio) {
            definirEstado("Não encontrei um campo de mensagem único e vazio. Não substituí nenhum rascunho existente.");
            return;
        }
        rascunhoPendente = new PendingDraft(pacoteAlvo, cabecalho, texto);
        String destinatario = cabecalho.isEmpty() ? "cabeçalho não identificado; confira o chat aberto" : "título visível (confira): “" + cabecalho + "”";
        mostrarPainel("Rascunho · ainda não inserido", "App: " + nomeAppAlvo + "\n" + destinatario + "\n\nTexto exato:\n" + texto
                + "\n\nInserir apenas no campo vazio não envia a mensagem.");
        adicionarBotaoAoPainel("Inserir rascunho", this::inserirRascunhoPendente);
        adicionarBotaoAoPainel("Cancelar", () -> {
            rascunhoPendente = null;
            definirEstado("Rascunho cancelado; nada foi inserido.");
        });
    }

    private void inserirRascunhoPendente() {
        PendingDraft rascunho = rascunhoPendente;
        rascunhoPendente = null;
        if (rascunho == null || SystemClock.elapsedRealtime() >= rascunho.expiraEm
                || !rascunho.pacote.equals(pacoteAlvo)) {
            definirEstado("O rascunho expirou; nada foi inserido.");
            return;
        }
        AccessibilityNodeInfo raiz = obterRaizDoAppAlvo();
        if (raiz == null) return;
        boolean inserido = false;
        String cabecalhoAtual;
        try {
            cabecalhoAtual = detectarCabecalho(raiz);
            if (!rascunho.cabecalho.isEmpty() && !rascunho.cabecalho.equals(cabecalhoAtual)) {
                definirEstado("O título do chat mudou; não inseri o rascunho.");
                return;
            }
            AccessibilityNodeInfo campo = encontrarCampoEditavelUnico(raiz);
            if (campo == null) {
                definirEstado("O campo de mensagem deixou de ser único; não inseri o rascunho.");
                return;
            }
            try {
                if (!textoDoCampo(campo).trim().isEmpty()) {
                    definirEstado("O campo já contém texto. Não substituí o rascunho existente.");
                    return;
                }
                Bundle argumentos = new Bundle();
                argumentos.putCharSequence(AccessibilityNodeInfo.ACTION_ARGUMENT_SET_TEXT_CHARSEQUENCE, rascunho.texto);
                campo.performAction(AccessibilityNodeInfo.ACTION_FOCUS);
                inserido = campo.performAction(AccessibilityNodeInfo.ACTION_SET_TEXT, argumentos);
            } finally {
                campo.recycle();
            }
        } finally {
            raiz.recycle();
        }
        if (!inserido) {
            definirEstado("O app não aceitou o preenchimento acessível. Nada foi enviado.");
            return;
        }
        definirEstado("Rascunho inserido no campo. Ainda não enviei nada.");
        String rotuloEnviar = detectarBotaoDeEnvio();
        if (rotuloEnviar.isEmpty()) {
            mostrarPainel("Rascunho pronto · não enviado", "O texto está no campo do app. Não encontrei um botão de envio acessível, então não consigo confirmar nem clicar nele. Revise antes de qualquer envio.");
            adicionarBotaoAoPainel("Manter rascunho", () -> definirEstado("Rascunho mantido no app; não foi enviado."));
            return;
        }
        pedirConfirmacaoDeEnvio(rotuloEnviar);
    }

    private void pedirConfirmacaoDeEnvio(String rotuloBotao) {
        AccessibilityNodeInfo raiz = obterRaizDoAppAlvo();
        if (raiz == null) return;
        String texto;
        String cabecalho;
        try {
            AccessibilityNodeInfo campo = encontrarCampoEditavelUnico(raiz);
            if (campo == null) {
                definirEstado("Não consigo verificar um campo de texto único; não permitirei o envio automático.");
                return;
            }
            try {
                texto = textoDoCampo(campo).trim();
            } finally {
                campo.recycle();
            }
            cabecalho = detectarCabecalho(raiz);
        } finally {
            raiz.recycle();
        }
        if (texto.isEmpty()) {
            definirEstado("O campo está vazio ou inacessível; nada foi enviado.");
            return;
        }
        envioPendente = new PendingSend(pacoteAlvo, rotuloBotao, cabecalho, texto);
        String destinatario = cabecalho.isEmpty() ? "cabeçalho não identificado; confira o destinatário" : "título visível (confira): “" + cabecalho + "”";
        mostrarPainel("Confirmação necessária · envio", "App: " + nomeAppAlvo + "\nBotão: " + rotuloBotao
                + "\n" + destinatario + "\n\nTexto exato que será enviado:\n" + texto
                + "\n\nNada será enviado até você tocar em ‘Confirmar envio’. A confirmação vale somente para esta ação.");
        adicionarBotaoAoPainel("Confirmar envio", this::executarEnvioConfirmado);
        adicionarBotaoAoPainel("Cancelar envio", this::cancelarAcaoPendente);
    }

    private void executarEnvioConfirmado() {
        envioAcionadoComSucesso = false;
        PendingSend pendente = envioPendente;
        envioPendente = null;
        if (pendente == null || SystemClock.elapsedRealtime() >= pendente.expiraEm
                || !pendente.pacote.equals(pacoteAlvo)) {
            definirEstado("A confirmação expirou; nada foi enviado.");
            return;
        }
        AccessibilityNodeInfo raiz = obterRaizDoAppAlvo();
        if (raiz == null) return;
        try {
            AccessibilityNodeInfo campo = encontrarCampoEditavelUnico(raiz);
            if (campo == null) {
                definirEstado("O campo de mensagem mudou; nada foi enviado.");
                return;
            }
            String textoAtual;
            try {
                textoAtual = textoDoCampo(campo).trim();
            } finally {
                campo.recycle();
            }
            String cabecalhoAtual = detectarCabecalho(raiz);
            if (!pendente.texto.equals(textoAtual)
                    || (!pendente.cabecalho.isEmpty() && !pendente.cabecalho.equals(cabecalhoAtual))) {
                definirEstado("O texto ou o chat mudou desde a confirmação; nada foi enviado. Confira e peça uma nova confirmação.");
                return;
            }
            List<AccessibilityNodeInfo> alvos = encontrarBotoesPorRotulo(raiz, pendente.rotuloBotao);
            if (alvos.size() != 1) {
                reciclar(alvos);
                definirEstado("O botão de envio não está mais único; nada foi enviado.");
                return;
            }
            AccessibilityNodeInfo alvo = alvos.get(0);
            boolean sucesso = alvo.performAction(AccessibilityNodeInfo.ACTION_CLICK);
            alvo.recycle();
            envioAcionadoComSucesso = sucesso;
            definirEstado(sucesso ? "Envio acionado após sua confirmação individual." : "O app recusou o clique; não tentei outro controle.");
        } finally {
            raiz.recycle();
        }
    }

    private String detectarBotaoDeEnvio() {
        AccessibilityNodeInfo raiz = obterRaizDoAppAlvo();
        if (raiz == null) return "";
        Map<String, ClickLabel> rotulos = new LinkedHashMap<>();
        try {
            recolherRotulosClicaveis(raiz, rotulos, new int[]{0}, 0);
        } finally {
            raiz.recycle();
        }
        String encontrado = "";
        for (ClickLabel item : rotulos.values()) {
            if (!acaoDeEnvioOuPublicacao(item.texto)) continue;
            if (item.quantidade != 1 || !encontrado.isEmpty()) return "";
            encontrado = item.texto;
        }
        return encontrado;
    }

    private void cancelarAcaoPendente() {
        envioPendente = null;
        rascunhoPendente = null;
        limparDesinstalacaoPendente();
        definirEstado("Ação pendente cancelada; nada foi enviado nem desinstalado.");
    }

    private boolean acaoDeEnvioOuPublicacao(String rotulo) {
        String chave = normalizar(rotulo);
        return contemAlgum(chave, "enviar", "send", "postar", "publicar", "publish", "compartilhar", "share", "send message");
    }

    private boolean acaoBloqueada(String rotulo) {
        String chave = normalizar(rotulo);
        return contemAlgum(chave,
                "apagar", "excluir", "deletar", "delete", "remover", "remove", "limpar historico",
                "pagar", "pay", "transferir", "transfer", "comprar", "purchase", "buy",
                "ligar", "call", "bloquear", "block", "denunciar", "report");
    }

    private AccessibilityNodeInfo encontrarCampoEditavelUnico(AccessibilityNodeInfo raiz) {
        List<AccessibilityNodeInfo> editaveis = new ArrayList<>();
        coletarCamposEditaveis(raiz, editaveis, new int[]{0}, 0);
        if (editaveis.size() == 1) return editaveis.get(0);
        List<AccessibilityNodeInfo> focados = new ArrayList<>();
        for (AccessibilityNodeInfo campo : editaveis) {
            if (campo.isFocused()) focados.add(campo);
            else campo.recycle();
        }
        if (focados.size() == 1) return focados.get(0);
        reciclar(focados);
        return null;
    }

    private void coletarCamposEditaveis(AccessibilityNodeInfo no, List<AccessibilityNodeInfo> campos,
                                        int[] contagem, int profundidade) {
        if (no == null || contagem[0]++ >= MAX_NOS || profundidade > 40 || campos.size() > 8) return;
        if (no.isVisibleToUser() && no.isEnabled() && no.isEditable() && !no.isPassword()
                && pareceCampoDeMensagem(no)) {
            campos.add(AccessibilityNodeInfo.obtain(no));
        }
        for (int i = 0; i < no.getChildCount() && campos.size() <= 8; i++) {
            AccessibilityNodeInfo filho = no.getChild(i);
            if (filho == null) continue;
            try {
                coletarCamposEditaveis(filho, campos, contagem, profundidade + 1);
            } finally {
                filho.recycle();
            }
        }
    }

    private boolean pareceCampoDeMensagem(AccessibilityNodeInfo campo) {
        StringBuilder descricao = new StringBuilder();
        CharSequence dica = campo.getHintText();
        CharSequence acessivel = campo.getContentDescription();
        String id = campo.getViewIdResourceName();
        if (dica != null) descricao.append(dica).append(' ');
        if (acessivel != null) descricao.append(acessivel).append(' ');
        if (id != null) descricao.append(id).append(' ');
        String chave = normalizar(descricao.toString());
        return contemAlgum(chave, "mensagem", "message", "reply", "resposta", "comentario", "comment",
                "legenda", "caption", "write a post", "post description", "message input", "chat input")
                || (chave.contains("whatsapp") && chave.contains("entry"));
    }

    private String textoDoCampo(AccessibilityNodeInfo campo) {
        CharSequence texto = campo.getText();
        return texto == null ? "" : texto.toString();
    }

    private String detectarCabecalho(AccessibilityNodeInfo raiz) {
        List<CandidatoCabecalho> candidatos = new ArrayList<>();
        recolherCabecalhos(raiz, candidatos, new int[]{0}, 0);
        if (candidatos.isEmpty()) return "";
        Collections.sort(candidatos, (a, b) -> Integer.compare(a.topo, b.topo));
        return candidatos.get(0).texto;
    }

    private static final class CandidatoCabecalho {
        final String texto;
        final int topo;
        CandidatoCabecalho(String texto, int topo) { this.texto = texto; this.topo = topo; }
    }

    private void recolherCabecalhos(AccessibilityNodeInfo no, List<CandidatoCabecalho> candidatos,
                                     int[] contagem, int profundidade) {
        if (no == null || contagem[0]++ >= MAX_NOS || profundidade > 40 || candidatos.size() >= 30) return;
        if (no.isVisibleToUser() && !no.isPassword()) {
            CharSequence valor = no.getText();
            if (valor == null || valor.toString().trim().isEmpty()) valor = no.getContentDescription();
            if (valor != null) {
                String texto = valor.toString().replaceAll("\\s+", " ").trim();
                if (!texto.isEmpty() && texto.length() <= 80 && !rotuloGenerico(texto)) {
                    Rect limites = new Rect();
                    no.getBoundsInScreen(limites);
                    if (limites.top >= 0 && limites.top <= dp(180)) candidatos.add(new CandidatoCabecalho(texto, limites.top));
                }
            }
        }
        for (int i = 0; i < no.getChildCount(); i++) {
            AccessibilityNodeInfo filho = no.getChild(i);
            if (filho == null) continue;
            try {
                recolherCabecalhos(filho, candidatos, contagem, profundidade + 1);
            } finally {
                filho.recycle();
            }
        }
    }

    private boolean rotuloGenerico(String texto) {
        String chave = normalizar(texto);
        return contemAlgum(chave, "whatsapp", "instagram", "tiktok", "mensagens", "message", "back", "voltar",
                "mais opcoes", "more options", "video call", "chamada de video", "online", "digitando", "search", "pesquisar");
    }

    private List<String> extrairLinhas(AccessibilityNodeInfo raiz, int maxLinhas) {
        LinkedHashSet<String> linhas = new LinkedHashSet<>();
        coletarTexto(raiz, linhas, new int[]{0}, 0, maxLinhas);
        return new ArrayList<>(linhas);
    }

    private String extrairTextoVisivel(AccessibilityNodeInfo raiz, int limite) {
        List<String> linhas = extrairLinhas(raiz, MAX_LINHAS_TELA);
        StringBuilder resultado = new StringBuilder();
        for (String linha : linhas) {
            if (resultado.length() > 0) resultado.append('\n');
            int restante = limite - resultado.length();
            if (restante <= 0) break;
            resultado.append(linha, 0, Math.min(linha.length(), restante));
        }
        return resultado.toString();
    }

    private void coletarTexto(AccessibilityNodeInfo no, Set<String> linhas, int[] contagem,
                               int profundidade, int maxLinhas) {
        if (no == null || contagem[0]++ >= MAX_NOS || profundidade > 40 || linhas.size() >= maxLinhas) return;
        if (no.isVisibleToUser() && !no.isPassword()) {
            adicionarLinha(no.getText(), linhas);
            adicionarLinha(no.getContentDescription(), linhas);
            if (android.os.Build.VERSION.SDK_INT >= 26) adicionarLinha(no.getHintText(), linhas);
        }
        for (int i = 0; i < no.getChildCount() && linhas.size() < maxLinhas; i++) {
            AccessibilityNodeInfo filho = no.getChild(i);
            if (filho == null) continue;
            try {
                coletarTexto(filho, linhas, contagem, profundidade + 1, maxLinhas);
            } finally {
                filho.recycle();
            }
        }
    }

    private void adicionarLinha(CharSequence valor, Set<String> linhas) {
        if (valor == null) return;
        String texto = valor.toString().replaceAll("\\s+", " ").trim();
        if (!texto.isEmpty() && texto.length() <= MAX_TEXTO_TELA) linhas.add(texto);
    }

    private String rotuloDoNo(AccessibilityNodeInfo no) {
        CharSequence valor = no.getText();
        if (valor == null || valor.toString().trim().isEmpty()) valor = no.getContentDescription();
        return valor == null ? "" : valor.toString().replaceAll("\\s+", " ").trim();
    }

    private AccessibilityNodeInfo obterRaizDoAppAlvo() {
        if (!estaAtiva()) return null;
        String atual = pacoteEmPrimeiroPlano();
        if (atual == null || atual.isEmpty() || getPackageName().equals(atual)) {
            definirEstado("Abra o app escolhido; o JARVIS não lê a própria tela nem janelas do sistema.");
            return null;
        }
        if (pacoteAlvo == null) {
            pacoteAlvo = atual;
            nomeAppAlvo = nomeDoApp(atual);
            definirEstado("App selecionado para esta sessão: " + nomeAppAlvo + ". Mudar de app encerra a sessão.");
        } else if (!pacoteAlvo.equals(atual)) {
            encerrarSessaoNaUi("O app mudou; a sessão foi encerrada e o texto temporário foi apagado.");
            return null;
        }
        return obterRaizDoPacote(pacoteAlvo);
    }

    private AccessibilityNodeInfo obterRaizDoPacote(String pacote) {
        if (pacote == null) return null;
        List<AccessibilityWindowInfo> janelas = getWindows();
        if (janelas != null) {
            for (AccessibilityWindowInfo janela : janelas) {
                try {
                    if (janela.getType() != AccessibilityWindowInfo.TYPE_APPLICATION) continue;
                    AccessibilityNodeInfo raiz = janela.getRoot();
                    if (raiz == null) continue;
                    CharSequence pacoteRaiz = raiz.getPackageName();
                    if (pacoteRaiz != null && pacote.equals(pacoteRaiz.toString()) && raiz.isVisibleToUser()) {
                        return raiz;
                    }
                    raiz.recycle();
                } finally {
                    janela.recycle();
                }
            }
        }
        AccessibilityNodeInfo ativa = getRootInActiveWindow();
        if (ativa == null) return null;
        CharSequence pacoteRaiz = ativa.getPackageName();
        if (pacoteRaiz != null && pacote.equals(pacoteRaiz.toString())) return ativa;
        ativa.recycle();
        return null;
    }

    private String pacoteEmPrimeiroPlano() {
        List<AccessibilityWindowInfo> janelas = getWindows();
        if (janelas != null) {
            String pacoteAtivo = null;
            for (AccessibilityWindowInfo janela : janelas) {
                try {
                    if (janela.getType() == AccessibilityWindowInfo.TYPE_ACCESSIBILITY_OVERLAY || !janela.isActive()) continue;
                    if (janela.getType() != AccessibilityWindowInfo.TYPE_APPLICATION) return null;
                    AccessibilityNodeInfo raiz = janela.getRoot();
                    if (raiz == null) return null;
                    CharSequence nome = raiz.getPackageName();
                    pacoteAtivo = nome == null ? null : nome.toString();
                    raiz.recycle();
                    break;
                } catch (RuntimeException ignorado) {
                    return null;
                } finally {
                    janela.recycle();
                }
            }
            if (pacoteAtivo != null) return pacoteAtivo;
        }
        AccessibilityNodeInfo raiz = getRootInActiveWindow();
        if (raiz == null) return null;
        CharSequence nome = raiz.getPackageName();
        String resultado = nome == null ? null : nome.toString();
        raiz.recycle();
        return resultado;
    }

    private boolean pacoteDeJanelaTransitoria(String pacote) {
        if (pacote == null) return false;
        String normalizado = pacote.trim().toLowerCase(Locale.ROOT);
        return "com.android.systemui".equals(normalizado)
                || "com.google.android.permissioncontroller".equals(normalizado)
                || "com.android.permissioncontroller".equals(normalizado)
                || "com.google.android.inputmethod.latin".equals(normalizado)
                || "com.android.inputmethod.latin".equals(normalizado)
                || "com.samsung.android.honeyboard".equals(normalizado)
                || "com.touchtype.swiftkey".equals(normalizado);
    }

    private String nomeDoApp(String pacote) {
        try {
            CharSequence nome = getPackageManager().getApplicationLabel(getPackageManager().getApplicationInfo(pacote, 0));
            return nome == null ? pacote : nome.toString();
        } catch (Exception ignorado) {
            return pacote;
        }
    }

    private String normalizar(String valor) {
        if (valor == null) return "";
        String semAcentos = Normalizer.normalize(valor, Normalizer.Form.NFD).replaceAll("\\p{M}+", "");
        return semAcentos.toLowerCase(Locale.ROOT).replaceAll("[^a-z0-9]+", " ").trim();
    }

    private boolean contemAlgum(String texto, String... candidatos) {
        for (String candidato : candidatos) if (texto.contains(candidato)) return true;
        return false;
    }

    private String limitar(String texto, int tamanho) {
        if (texto == null || texto.length() <= tamanho) return texto == null ? "" : texto;
        return texto.substring(0, tamanho) + "…";
    }

    private String removerEspacos(String valor) {
        return valor == null ? "" : valor.replaceAll("\\s+", " ").trim();
    }

    private int dp(int valor) {
        return Math.round(valor * getResources().getDisplayMetrics().density);
    }
}
