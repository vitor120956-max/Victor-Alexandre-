package com.vitoralexandre.jarvis;

import android.Manifest;
import android.app.ActivityManager;
import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.app.Service;
import android.content.Context;
import android.content.Intent;
import android.content.pm.PackageManager;
import android.content.pm.ServiceInfo;
import android.os.Build;
import android.os.Handler;
import android.os.IBinder;

import org.json.JSONArray;
import org.json.JSONObject;

import java.text.Normalizer;
import java.util.List;
import java.util.Locale;
import java.util.UUID;

/**
 * User-started foreground owner of CAMCORDER capture and on-device speech recognition.
 * The Activity/WebView may go to the background while an approved external-app conversation remains active.
 * Removing the JARVIS task from recents is treated as an explicit stop and releases the capture.
 * Audio exists only in a short-lived RAM pipe; it is not stored or sent to a network.
 */
public final class JarvisListeningService extends Service implements CamcorderSpeechCapture.Listener {
    private static final String CHANNEL_ID = "jarvis_microphone_listening";
    private static final int NOTIFICATION_ID = 8051;
    private static final String ACTION_START = "com.vitoralexandre.jarvis.ESCUTA_START";
    private static final String ACTION_CONVERSATION_START = "com.vitoralexandre.jarvis.CONVERSA_START";
    private static final String ACTION_RECOGNITION_START = "com.vitoralexandre.jarvis.RECOGNITION_START";
    private static final String ACTION_RECOGNITION_STOP = "com.vitoralexandre.jarvis.RECOGNITION_STOP";
    private static final String ACTION_RECOGNITION_CANCEL = "com.vitoralexandre.jarvis.RECOGNITION_CANCEL";
    private static final String ACTION_ASSISTANT_SPEECH_START = "com.vitoralexandre.jarvis.ASSISTANT_SPEECH_START";
    private static final String ACTION_ASSISTANT_SPEECH_END = "com.vitoralexandre.jarvis.ASSISTANT_SPEECH_END";
    private static final String ACTION_STOP = "com.vitoralexandre.jarvis.ESCUTA_STOP";
    private static final String KEY_STATE = "escuta_fgs_state";
    private static final String KEY_DIAGNOSTIC = "escuta_fgs_diagnostic";
    private static final String KEY_ROUTE = "escuta_fgs_route";
    private static final String KEY_MICROPHONES = "escuta_fgs_microphones";
    private static final String KEY_PEAK = "escuta_fgs_peak";
    private static final String KEY_UPDATED_AT = "escuta_fgs_updated_at";
    private static final long RESTART_DELAY_MS = 350L;
    private static final long INITIAL_CONVERSATION_DELAY_MS = 6500L;
    private static volatile JarvisListeningService activeService;

    private final Handler main = new Handler(android.os.Looper.getMainLooper());
    private volatile String failureDiagnostic;
    private volatile boolean stopRequestedByUser;
    private volatile boolean conversationMode;
    private volatile boolean recognitionRequested;
    private volatile boolean assistantSpeaking;
    private volatile boolean mediaCommandInProgress;
    private volatile String activeMediaRequestId;
    private volatile boolean foregroundStarted;
    private final Runnable mediaCommandTimeout = () -> {
        if (!mediaCommandInProgress) return;
        mediaCommandInProgress = false;
        String requestId = activeMediaRequestId;
        activeMediaRequestId = null;
        String message = "O comando de mídia demorou demais; confira o app antes de tentar novamente.";
        recordScreenDiagnostic(this, "Mídia demorou", message);
        updateNotification(message);
        if (requestId != null && !requestId.trim().isEmpty()) {
            NativeVoiceBridge.emitirInteracao(requestId, "comando-midia", false, message, "", "");
        }
        scheduleRestart();
    };
    private String appName = "JARVIS";
    private String language = "pt-BR";
    private CamcorderSpeechCapture capture;
    private final Runnable restartCapture = () -> {
        if (!assistantSpeaking && !mediaCommandInProgress && recognitionRequested
                && (conversationMode || !stopRequestedByUser)) startCaptureSession();
    };

    /** Start a visible foreground conversation before opening an external app. */
    static boolean startConversation(Context context, String targetApp) {
        if (context.checkSelfPermission(Manifest.permission.RECORD_AUDIO) != PackageManager.PERMISSION_GRANTED) {
            recordScreenDiagnostic(context, "Bloqueada", "Permissão de microfone ausente; conversa em segundo plano não iniciada.");
            return false;
        }
        Intent intent = new Intent(context, JarvisListeningService.class)
                .setAction(ACTION_CONVERSATION_START)
                .putExtra("app_name", targetApp == null ? "outro app" : targetApp.trim());
        return startForegroundServiceSafely(context, intent, "O Android recusou iniciar a conversa em foreground.");
    }

    /** Explicit user action from the continuous-listening control. */
    static boolean startFromUser(Context context) {
        if (context.checkSelfPermission(Manifest.permission.RECORD_AUDIO) != PackageManager.PERMISSION_GRANTED) {
            recordScreenDiagnostic(context, "Bloqueada", "Permissão RECORD_AUDIO ausente; escuta não iniciada.");
            return false;
        }
        return startForegroundServiceSafely(context,
                new Intent(context, JarvisListeningService.class).setAction(ACTION_START),
                "O Android recusou iniciar a escuta foreground.");
    }

    /** Start one foreground-owned recognition attempt from the visible voice UI. */
    static boolean startRecognition(Context context, String language) {
        if (context.checkSelfPermission(Manifest.permission.RECORD_AUDIO) != PackageManager.PERMISSION_GRANTED) {
            recordScreenDiagnostic(context, "Bloqueada", "Permissão RECORD_AUDIO ausente; reconhecimento CAMCORDER não iniciado.");
            return false;
        }
        Intent intent = new Intent(context, JarvisListeningService.class)
                .setAction(ACTION_RECOGNITION_START)
                .putExtra("language", language == null ? "pt-BR" : language);
        return startForegroundServiceSafely(context, intent, "O Android recusou iniciar o reconhecedor foreground.");
    }

    private static boolean startForegroundServiceSafely(Context context, Intent intent, String fallback) {
        try {
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) context.startForegroundService(intent);
            else context.startService(intent);
            return true;
        } catch (RuntimeException error) {
            recordScreenDiagnostic(context, "Falha ao iniciar", fallback + " " + safeMessage(error));
            return false;
        }
    }

    static void stopRecognition(Context context) {
        sendServiceCommand(context, ACTION_RECOGNITION_STOP, "reconhecimento_parar");
    }

    /** Cancel only an existing service-owned attempt; never resurrect a destroyed service for late WebView cleanup. */
    static void cancelRecognition(Context context) {
        JarvisListeningService service = activeService;
        if (service == null) {
            VoiceDiagnosticJournal.record(context, "servico_comando", "cancel_ignorado_servico_inativo",
                    "Cancelamento tardio da ponte ignorado; nenhum serviço ativo foi iniciado.");
            return;
        }
        service.main.post(() -> service.handleRecognitionCancel("ponte_cancelamento"));
    }

    private void handleRecognitionCancel(String origin) {
        if (activeService != this) {
            VoiceDiagnosticJournal.record(this, "servico", "cancel_ignorado_servico_encerrado",
                    "Cancelamento da ponte chegou após o serviço deixar de ser o proprietário ativo.");
            return;
        }
        VoiceDiagnosticJournal.record(this, "servico", "cancelamento_processado",
                "Cancelamento recebido; origem=" + origin + ".");
        if (conversationMode) {
            // A conversa foreground é dona da captura e não pode ser encerrada por cleanup da WebView.
            VoiceDiagnosticJournal.record(this, "servico", "cancel_ignorado_conversa_ativa",
                    "A sessão contínua foreground permanece ativa; cancelamento da WebView não a interrompe.");
            return;
        }
        recognitionRequested = false;
        if (capture != null) capture.cancel("recognition_cancel", origin);
        stopSelf();
    }

    /** Pause capture while Android TTS speaks, so the recognizer cannot treat JARVIS's reply as a user order. */
    static void pauseForAssistantSpeech(Context context) {
        if (isRunning(context)) sendServiceCommand(context, ACTION_ASSISTANT_SPEECH_START, "tts_inicio");
    }

    /** Resume the user-started conversation after the last TTS chunk has finished or was interrupted. */
    static void resumeAfterAssistantSpeech(Context context) {
        if (isRunning(context)) sendServiceCommand(context, ACTION_ASSISTANT_SPEECH_END, "tts_fim");
    }

    /** Notification and in-app stop both turn off capture and remove the foreground service. */
    static void stopFromUser(Context context) {
        stopFromUser(context, "origem_nao_classificada");
    }

    static void stopFromUser(Context context, String origin) {
        sendServiceCommand(context, ACTION_STOP, origin);
    }

    private static void sendServiceCommand(Context context, String action, String origin) {
        try {
            String safeOrigin = origin == null || !origin.matches("[a-z0-9_-]{1,48}")
                    ? "origem_nao_classificada" : origin;
            Intent command = new Intent(context, JarvisListeningService.class)
                    .setAction(action).putExtra("diagnostic_origin", safeOrigin);
            VoiceDiagnosticJournal.record(context, "servico_comando", actionCode(action),
                    "Comando solicitado pela origem=" + safeOrigin + ".");
            context.startService(command);
        } catch (RuntimeException error) {
            recordScreenDiagnostic(context, "Falha ao controlar", "Não consegui encaminhar o controle do microfone: " + safeMessage(error));
        }
    }

    private static String actionCode(String action) {
        if (ACTION_STOP.equals(action)) return "stop";
        if (ACTION_RECOGNITION_CANCEL.equals(action)) return "recognition_cancel";
        if (ACTION_RECOGNITION_STOP.equals(action)) return "recognition_stop";
        if (ACTION_ASSISTANT_SPEECH_START.equals(action)) return "assistant_speech_start";
        if (ACTION_ASSISTANT_SPEECH_END.equals(action)) return "assistant_speech_end";
        return "service_command";
    }

    static boolean isRunning(Context context) {
        ActivityManager manager = (ActivityManager) context.getSystemService(Context.ACTIVITY_SERVICE);
        if (manager == null) return false;
        try {
            List<ActivityManager.RunningServiceInfo> services = manager.getRunningServices(Integer.MAX_VALUE);
            for (ActivityManager.RunningServiceInfo service : services) {
                if (service.service != null && JarvisListeningService.class.getName().equals(service.service.getClassName())) return true;
            }
        } catch (RuntimeException ignored) { }
        return false;
    }

    static boolean isMarkedActive(Context context) {
        String state = context.getSharedPreferences(MainActivity.PREFS, MODE_PRIVATE).getString(KEY_STATE, "");
        return "Preparando".equals(state) || "Ouvindo".equals(state) || "Conversando".equals(state)
                || "Reconhecendo".equals(state);
    }

    static void recordScreenDiagnostic(Context context, String state, String diagnostic) {
        context.getSharedPreferences(MainActivity.PREFS, MODE_PRIVATE).edit()
                .putString(KEY_STATE, state)
                .putString(KEY_DIAGNOSTIC, diagnostic)
                .putLong(KEY_UPDATED_AT, System.currentTimeMillis())
                .apply();
    }

    static String diagnostics(Context context) {
        return context.getSharedPreferences(MainActivity.PREFS, MODE_PRIVATE)
                .getString(KEY_DIAGNOSTIC, "A escuta contínua ainda não foi iniciada.");
    }

    static String screenStatus(Context context) {
        return context.getSharedPreferences(MainActivity.PREFS, MODE_PRIVATE).getString(KEY_STATE, "Desligada");
    }

    /** Keep media-action feedback visible even while the WebView is behind another app. */
    static void reportMediaResult(boolean success) {
        JarvisListeningService service = activeService;
        if (service == null) return;
        VoiceDiagnosticJournal.record(service, "acao_midia", success ? "concluida" : "falhou",
                "A camada de controle de mídia reportou o resultado; confira o evento de Acessibilidade correspondente.");
        service.main.post(() -> {
            if (!service.conversationMode) return;
            service.main.removeCallbacks(service.mediaCommandTimeout);
            service.mediaCommandInProgress = false;
            service.activeMediaRequestId = null;
            String message = success
                    ? "Pedido de mídia processado; confira se a reprodução começou."
                    : "O pedido de mídia não foi executado; volte ao JARVIS para ver o motivo.";
            recordScreenDiagnostic(service, success ? "Mídia processada" : "Mídia não executada", message);
            service.updateNotification(message);
            service.scheduleRestart();
        });
    }

    /** Resume listening after asking the user to choose; this is pending input, not a failed action. */
    static boolean reportMediaChoicePending() {
        JarvisListeningService service = activeService;
        if (service == null || !service.conversationMode || !service.recognitionRequested) return false;
        VoiceDiagnosticJournal.record(service, "acao_midia", "aguardando_escolha_resultado",
                "A busca retornou múltiplos candidatos; aguardando escolha explícita sem clicar em nenhum.");
        service.main.post(() -> {
            if (!service.conversationMode || !service.recognitionRequested || service.stopRequestedByUser) return;
            service.main.removeCallbacks(service.mediaCommandTimeout);
            service.mediaCommandInProgress = false;
            service.activeMediaRequestId = null;
            recordScreenDiagnostic(service, "Aguardando escolha", "A lista será lida em voz alta; o microfone retomará depois da leitura.");
            service.updateNotification("Lendo as opções; a escuta será retomada em seguida.");
        });
        return true;
    }

    /** Never keep an ordinal armed if the prompt could not be presented or the listener is gone. */
    static void reportMediaChoiceUnavailable() {
        JarvisListeningService service = activeService;
        if (service == null) return;
        service.main.post(() -> {
            if (!service.conversationMode || service.stopRequestedByUser) return;
            service.main.removeCallbacks(service.mediaCommandTimeout);
            service.mediaCommandInProgress = false;
            service.activeMediaRequestId = null;
            recordScreenDiagnostic(service, "Opções não anunciadas",
                    "Não consegui apresentar a lista ou manter a escuta. Nenhum resultado foi selecionado; volte ao JARVIS para conferir.");
            service.updateNotification("Não consegui ler as opções · nenhum resultado selecionado · volte ao JARVIS.");
            service.scheduleRestart();
        });
    }

    private void reportMediaRequestReceived(String requestId) {
        VoiceDiagnosticJournal.record(this, "acao_midia", "comando_aceito_pelo_filtro",
                "O resultado final correspondeu ao filtro de mídia do app alvo.");
        activeMediaRequestId = requestId;
        mediaCommandInProgress = true;
        main.removeCallbacks(restartCapture);
        main.removeCallbacks(mediaCommandTimeout);
        main.postDelayed(mediaCommandTimeout, 20_000L);
        VoiceDiagnosticJournal.setPhase(this, "acao_midia", "pedido_midia_aceito");
        if (capture != null && capture.isActive()) capture.cancel("media_action", "filtro_midia");
        String message = "Pedido de mídia reconhecido; verificando o app aberto…";
        recordScreenDiagnostic(this, "Executando mídia", message);
        updateNotification(message);
    }

    @Override public void onCreate() {
        super.onCreate();
        JarvisCrashGuard.install(this);
        activeService = this;
        createNotificationChannel();
        capture = new CamcorderSpeechCapture(this, this);
    }

    @Override public int onStartCommand(Intent intent, int flags, int startId) {
        String action = intent == null ? null : intent.getAction();
        String diagnosticOrigin = intent == null ? "servico_recriado" : intent.getStringExtra("diagnostic_origin");
        if (diagnosticOrigin == null || !diagnosticOrigin.matches("[a-z0-9_-]{1,48}")) diagnosticOrigin = "origem_nao_informada";
        String actionCode = ACTION_CONVERSATION_START.equals(action) ? "conversation_start"
                : ACTION_START.equals(action) ? "listening_start"
                : ACTION_RECOGNITION_START.equals(action) ? "recognition_start"
                : ACTION_RECOGNITION_STOP.equals(action) ? "recognition_stop"
                : ACTION_RECOGNITION_CANCEL.equals(action) ? "recognition_cancel"
                : ACTION_ASSISTANT_SPEECH_START.equals(action) ? "assistant_speech_start"
                : ACTION_ASSISTANT_SPEECH_END.equals(action) ? "assistant_speech_end"
                : ACTION_STOP.equals(action) ? "stop" : (action == null ? "recreated" : "other");
        VoiceDiagnosticJournal.record(this, "servico", actionCode,
                "Comando recebido pelo serviço foreground; origem=" + diagnosticOrigin + ".");
        if (ACTION_ASSISTANT_SPEECH_START.equals(action)) {
            if (conversationMode) {
                assistantSpeaking = true;
                main.removeCallbacks(restartCapture);
                if (capture != null && capture.isActive()) capture.cancel("tts_pause", diagnosticOrigin);
                recordScreenDiagnostic(this, "Falando", "Microfone em pausa enquanto o JARVIS fala; nenhuma fala do assistente será interpretada como ordem.");
                updateNotification("JARVIS falando · microfone pausado até a resposta terminar.");
            }
            return conversationMode ? START_STICKY : START_NOT_STICKY;
        }
        if (ACTION_ASSISTANT_SPEECH_END.equals(action)) {
            if (conversationMode && assistantSpeaking) {
                assistantSpeaking = false;
                recordScreenDiagnostic(this, "Retomando", "Resposta do JARVIS terminou; retomando a escuta CAMCORDER.");
                updateNotification("Retomando a escuta CAMCORDER local…");
                scheduleRestart();
            }
            return conversationMode ? START_STICKY : START_NOT_STICKY;
        }
        if (ACTION_STOP.equals(action)) {
            VoiceDiagnosticJournal.setPhase(this, "encerramento", diagnosticOrigin);
            VoiceDiagnosticJournal.record(this, "servico", "stop_aceito",
                    "Serviço aceitou solicitação de parada; origem=" + diagnosticOrigin + ".");
            stopRequestedByUser = true;
            recognitionRequested = false;
            conversationMode = false;
            assistantSpeaking = false;
            mediaCommandInProgress = false;
            main.removeCallbacks(restartCapture);
            main.removeCallbacks(mediaCommandTimeout);
            if (capture != null) capture.cancel("service_stop", diagnosticOrigin);
            JarvisAccessibilityService.pararSessao();
            recordScreenDiagnostic(this, "Desligada", "Escuta e conversa encerradas explicitamente pelo usuário.");
            stopSelf(startId);
            return START_NOT_STICKY;
        }
        if (ACTION_RECOGNITION_STOP.equals(action)) {
            if (capture != null) capture.stopAndFinalize();
            return conversationMode ? START_STICKY : START_NOT_STICKY;
        }
        if (ACTION_RECOGNITION_CANCEL.equals(action)) {
            handleRecognitionCancel(diagnosticOrigin);
            return conversationMode ? START_STICKY : START_NOT_STICKY;
        }

        boolean newConversation = ACTION_CONVERSATION_START.equals(action);
        boolean startListening = ACTION_START.equals(action);
        boolean startRecognition = ACTION_RECOGNITION_START.equals(action);
        if (!newConversation && !startListening && !startRecognition) {
            if (intent == null && conversationMode && recognitionRequested) {
                // Best-effort service recreation while the user-started session remains active.
                return START_STICKY;
            }
            recordScreenDiagnostic(this, "Desligada", "Serviço não iniciado: nenhuma ação explícita de escuta foi solicitada.");
            stopSelf(startId);
            return START_NOT_STICKY;
        }
        if (checkSelfPermission(Manifest.permission.RECORD_AUDIO) != PackageManager.PERMISSION_GRANTED) {
            failureDiagnostic = "Permissão RECORD_AUDIO ausente; captura CAMCORDER não iniciada.";
            recordScreenDiagnostic(this, "Bloqueada", failureDiagnostic);
            stopSelf(startId);
            return START_NOT_STICKY;
        }

        if (newConversation) {
            VoiceDiagnosticJournal.record(this, "conversa", "iniciada_apos_abertura",
                    "O pedido de abertura do app foi encaminhado para uma conversa contextual.");
            conversationMode = true;
            assistantSpeaking = false;
            mediaCommandInProgress = false;
            main.removeCallbacks(mediaCommandTimeout);
            recognitionRequested = true; // service fallback starts even if the Activity is later destroyed
            appName = safeAppName(intent == null ? null : intent.getStringExtra("app_name"));
            language = "pt-BR";
        } else if (startListening) {
            VoiceDiagnosticJournal.setPhase(this, "inicial", "listening_start");
            conversationMode = true;
            recognitionRequested = true;
            appName = "JARVIS";
            language = "pt-BR";
        } else if (startRecognition) {
            VoiceDiagnosticJournal.setPhase(this, "inicial", "recognition_start");
            recognitionRequested = true;
            if (intent != null && intent.hasExtra("language")) language = safeLanguage(intent.getStringExtra("language"));
        }
        stopRequestedByUser = false;
        if (!promoteToForeground(startId)) return START_NOT_STICKY;

        if (newConversation) {
            VoiceDiagnosticJournal.record(this, "captura", "primeira_tentativa_agendada",
                    "A primeira tentativa foi agendada após a janela de fala do JARVIS.");
            updateNotification("Conversa ativa em " + appName + " · CAMCORDER local; diga ‘Jarvis pare’ para interromper.");
            main.removeCallbacks(restartCapture);
            main.postDelayed(restartCapture, INITIAL_CONVERSATION_DELAY_MS);
        } else if (recognitionRequested && (capture == null || !capture.isActive())) {
            startCaptureSession();
        } else {
            updateNotification(conversationMode
                    ? "Sessão ativa em " + appName + " · reconhecimento CAMCORDER local pronto."
                    : "Reconhecimento local CAMCORDER ativo.");
        }
        return conversationMode ? START_STICKY : START_NOT_STICKY;
    }

    private boolean promoteToForeground(int startId) {
        try {
            String state = conversationMode ? "Conversando" : "Preparando";
            recordScreenDiagnostic(this, state, conversationMode
                    ? "Sessão foreground ativa; o reconhecedor CAMCORDER pertence a este serviço, não à Activity."
                    : "Sessão foreground de reconhecimento CAMCORDER solicitada pelo usuário.");
            Notification notification = buildNotification(conversationMode
                    ? "Conversa ativa · CAMCORDER local · diga ‘Jarvis pare’ para interromper."
                    : "Preparando reconhecimento CAMCORDER offline…");
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.Q) {
                startForeground(NOTIFICATION_ID, notification, ServiceInfo.FOREGROUND_SERVICE_TYPE_MICROPHONE);
            } else {
                startForeground(NOTIFICATION_ID, notification);
            }
            foregroundStarted = true;
            VoiceDiagnosticJournal.record(this, "servico", "foreground_ativo",
                    "Android aceitou o serviço foreground de microfone.");
            return true;
        } catch (RuntimeException error) {
            failureDiagnostic = "Falha ao promover o serviço para foreground microphone: " + safeMessage(error);
            conversationMode = false;
            recognitionRequested = false;
            recordScreenDiagnostic(this, "Falha ao iniciar", failureDiagnostic);
            stopSelf(startId);
            return false;
        }
    }

    private void startCaptureSession() {
        main.removeCallbacks(restartCapture);
        if (capture == null || capture.isActive() || !recognitionRequested || assistantSpeaking || mediaCommandInProgress) return;
        if (checkSelfPermission(Manifest.permission.RECORD_AUDIO) != PackageManager.PERMISSION_GRANTED) {
            failureDiagnostic = "Permissão RECORD_AUDIO revogada durante a sessão.";
            recordScreenDiagnostic(this, "Bloqueada", failureDiagnostic);
            updateNotification(failureDiagnostic);
            return;
        }
        VoiceDiagnosticJournal.record(this, "captura", "iniciando_camcorder", "Permissão concedida; iniciando AudioRecord CAMCORDER e ASR offline.");
        recordScreenDiagnostic(this, "Reconhecendo", "Captura CAMCORDER e ASR offline ativos no JarvisListeningService, independentes da Activity/WebView.");
        updateNotification("Ouvindo pelo CAMCORDER · reconhecimento offline no serviço foreground.");
        capture.start(language);
    }

    private void scheduleRestart() {
        if (!conversationMode || !recognitionRequested || stopRequestedByUser || assistantSpeaking || mediaCommandInProgress) {
            VoiceDiagnosticJournal.record(this, "captura_retry", "nao_agendado",
                    "Retry bloqueado por estado de conversa, parada, fala do assistente ou ação em andamento.");
            return;
        }
        VoiceDiagnosticJournal.record(this, "captura_retry", "agendado", "Nova tentativa CAMCORDER agendada após 350 ms.");
        main.removeCallbacks(restartCapture);
        main.postDelayed(restartCapture, RESTART_DELAY_MS);
    }

    private boolean isYouTubeMediaConversation() {
        if (!conversationMode || appName == null) return false;
        String target = Normalizer.normalize(appName.toLowerCase(Locale.ROOT), Normalizer.Form.NFD)
                .replaceAll("\\p{M}+", "");
        return target.contains("youtube");
    }

    /**
     * 0.105.90 — a conversa de mídia do YouTube não pode depender só do alvo
     * desta escuta. Se a pessoa passou pelo chat do JARVIS (que troca o alvo
     * para “JARVIS”) e voltou ao ReVanced, o pedido de música continua sendo
     * mídia: retoma a conversa registrada pela Acessibilidade, com o ReVanced
     * realmente em primeiro plano.
     */
    private boolean conversaDeMidiaAtiva() {
        if (isYouTubeMediaConversation()) return true;
        if (JarvisAccessibilityService.conversaDeMidiaYouTubeAtiva()) return true;
        return JarvisAccessibilityService.rearmarConversaDeMidiaYouTube();
    }

    static boolean isMediaRequest(String normalized) {
        String command = normalized == null ? "" : normalized.trim().replaceFirst("^jarvis\\s+", "");
        if (MediaResultChoice.isRepeatSearchCommand(command)) return true;
        if (MediaResultChoice.isPlaylistRequest(command)) return true;
        if (MediaResultChoice.isAnyMusicRequest(command)) return true;
        if (MediaResultChoice.isSelectionCommand(command)) return true;
        String[] prefixes = {
                "toca ", "toque ", "tocar ", "coloca pra tocar ", "colocar pra tocar ", "coloque pra tocar ", "bota pra tocar ", "bote pra tocar ", "coloca ", "coloque ", "colocar ", "colque ", "colcar ", "botar ", "bota ",
                "reproduzir ", "reproduza ", "assistir ", "ver video ", "quero ouvir ", "quero escutar ", "queria ouvir ", "queria escutar ",
                "quero musica ", "quero uma musica ", "gostaria de ouvir ", "gostaria de escutar ", "por musica ", "uma musica ",
                "musica ", "buscar musica ", "buscar ", "pesquisar musica ", "pesquisar ", "procurar ", "procure musica ", "procura musica ",
                "musica de ", "musicas de ", "video de ", "video do ", "outras musicas do "
        };
        for (String prefix : prefixes) if (command.startsWith(prefix)) return command.length() > prefix.length();
        String[] skipPrefixes = {"pula", "pular", "pule", "troca", "trocar", "troque"};
        for (String prefix : skipPrefixes) if (command.equals(prefix) || command.startsWith(prefix + " ")) return true;
        return command.matches("^(pausar|pausa|pause|play|continuar|retomar|proxima|anterior)( musica| faixa)?$");
    }

    @Override public void onVoiceEvent(JSONObject event) {
        if (event == null) return;
        main.post(() -> {
            String type = event.optString("tipo", "");
            if ("resultado".equals(type) || "parcial".equals(type)) {
                String text = event.optString("texto", "").trim();
                VoiceDiagnosticJournal.record(this, "reconhecedor", type.equals("resultado") ? "texto_final" : "texto_parcial",
                        "O ASR devolveu " + text.length() + " caracteres; conteúdo de fala omitido do relatório.");
                String normalized = Normalizer.normalize(text.toLowerCase(Locale.ROOT), Normalizer.Form.NFD)
                        .replaceAll("\\p{M}+", "").replaceAll("[^a-z0-9 ]", " ").trim().replaceAll("\\s+", " ");
                if ("parcial".equals(type) && conversationMode && "jarvis".equals(normalized)) {
                    NativeVoiceBridge.interruptForWakeCommand("ativar", text);
                    return;
                }
                if ("resultado".equals(type)) {
                    if (normalized.matches("jarvis (pare|para|parar|pare de falar)|pare jarvis|para jarvis")) {
                        NativeVoiceBridge.interruptForWakeCommand("parar", text);
                        return;
                    }
                    if (normalized.matches("(jarvis )?voce esta ai( jarvis)?") || "jarvis".equals(normalized)) {
                        NativeVoiceBridge.interruptForWakeCommand("presente", text);
                        return;
                    }
                    boolean conversaMidia = conversaDeMidiaAtiva();
                    boolean pedidoMidia = isMediaRequest(normalized);
                    if (!pedidoMidia && conversaMidia && MediaResultChoice.isBareMediaName(normalized)) {
                        // Nome dito sem verbo ("tom de voz de Marília Mendonça") na conversa do YouTube.
                        pedidoMidia = true;
                        VoiceDiagnosticJournal.record(this, "roteamento", "consulta_de_midia_por_nome",
                                "Consulta de mídia reconhecida sem verbo de ação, dentro da conversa do YouTube; texto omitido.");
                    }
                    VoiceDiagnosticJournal.record(this, "roteamento", conversaMidia
                                    ? (pedidoMidia ? "comando_de_midia" : "comando_fora_do_filtro_de_midia")
                                    : "resultado_encaminhado_ao_chat",
                            "Classificação do resultado final; texto reconhecido omitido do relatório.");
                    if (conversaMidia && pedidoMidia) {
                        String requestId = UUID.randomUUID().toString();
                        if (!JarvisAccessibilityService.acessibilidadeDisponivel(this)) {
                            reportMediaRequestReceived(requestId);
                            NativeVoiceBridge.iniciarInteracaoMedia(requestId, "Entendi, senhor. Não consigo controlar a mídia até a Acessibilidade estar ativa.");
                            reportMediaResult(false);
                            NativeVoiceBridge.emitirInteracao(requestId, "comando-midia", false,
                                    "A Acessibilidade do JARVIS está desligada ou desconectada. Nada foi executado. Ative JARVIS em Configurações → Acessibilidade e volte ao app para tentar novamente.", "", "");
                            return;
                        }
                        reportMediaRequestReceived(requestId);
                        NativeVoiceBridge.iniciarInteracaoMedia(requestId, "Entendido, senhor. Vou procurar isso agora.");
                        VoiceDiagnosticJournal.record(this, "acessibilidade", "pedido_encaminhado",
                                "O comando passou pelo filtro de mídia e foi encaminhado ao serviço de Acessibilidade.");
                        if (JarvisAccessibilityService.executarComandoMedia(text, requestId)) return;
                        reportMediaResult(false);
                        NativeVoiceBridge.emitirInteracao(requestId, "comando-midia", false,
                                "Não consegui encaminhar o pedido ao controle de mídia. Confira se a Acessibilidade do JARVIS está ativa; não iniciei música.", "", text);
                        return;
                    }
                }
            }
            if ("pronto".equals(type)) {
                String rota = event.optString("rota", "Android não informou a rota física");
                JSONArray microfonesAtivos = event.optJSONArray("microfones");
                int quantidadeMicrofones = microfonesAtivos == null ? 0 : microfonesAtivos.length();
                VoiceDiagnosticJournal.record(this, "captura", "pcm_e_asr_prontos",
                        rota.contains("não informou")
                                ? "AudioRecord/ASR iniciados; Android não informou rota física; microfones ativos listados=" + quantidadeMicrofones + "."
                                : "AudioRecord/ASR iniciados; Android informou uma rota física; microfones ativos listados=" + quantidadeMicrofones + ".");
            } else if ("nivel".equals(type)) {
                VoiceDiagnosticJournal.recordPcmLevel(this, event.optDouble("nivel", 0.0));
            } else if ("erro".equals(type)) {
                VoiceDiagnosticJournal.record(this, "captura_erro", event.optString("codigo", "erro"),
                        "Falha devolvida pelo capturador ou pelo reconhecedor local.");
            }
            NativeVoiceBridge.deliverServiceEvent(event);
            if ("pronto".equals(type)) {
                String route = event.optString("rota", "Android não informou a rota física");
                String microphones = event.optJSONArray("microfones") == null ? "" : event.optJSONArray("microfones").toString();
                saveCaptureDiagnostic("Reconhecendo", "Reconhecimento offline ativo; AudioRecord solicitou CAMCORDER.", route, microphones, 0.0);
            } else if ("nivel".equals(type)) {
                double peak = event.optDouble("nivel", 0.0);
                String route = getSharedPreferences(MainActivity.PREFS, MODE_PRIVATE).getString(KEY_ROUTE, "Android não informou a rota física");
                String microphones = getSharedPreferences(MainActivity.PREFS, MODE_PRIVATE).getString(KEY_MICROPHONES, "");
                saveCaptureDiagnostic("Reconhecendo", peak > 0.0 ? "AudioRecord CAMCORDER fornece sinal PCM ao ASR offline." : "AudioRecord CAMCORDER ativo; nível PCM zero neste intervalo.", route, microphones, peak);
            } else if ("estado".equals(type)) {
                recordScreenDiagnostic(this, "Reconhecendo", event.optString("mensagem", "Reconhecimento local ativo."));
            } else if ("erro".equals(type)) {
                failureDiagnostic = event.optString("mensagem", "Falha na captura CAMCORDER.");
                recordScreenDiagnostic(this, conversationMode ? "Retomando" : "Falha na captura", failureDiagnostic);
                updateNotification(conversationMode ? "Falha recuperável; tentando CAMCORDER novamente…" : "Falha na captura CAMCORDER.");
            }
        });
    }

    @Override public void onCaptureEnded(boolean finalResult) {
        main.post(() -> {
            // cancel() also reports an ended capture; do not let that queued callback
            // overwrite the explicit stop state or schedule any post-close work.
            if (stopRequestedByUser) return;
            if (conversationMode && recognitionRequested && !stopRequestedByUser) {
                scheduleRestart();
            } else if (!conversationMode) {
                recognitionRequested = false;
                recordScreenDiagnostic(this, finalResult ? "Pronto" : "Interrompida",
                        finalResult ? "Reconhecimento finalizado; nenhum áudio foi salvo." : "Tentativa CAMCORDER finalizada.");
                stopSelf();
            }
        });
    }

    private String safeAppName(String value) {
        return value == null || value.trim().isEmpty() ? "outro app" : value.trim();
    }

    private String safeLanguage(String value) {
        return value == null || value.trim().isEmpty() ? "pt-BR" : value.trim();
    }

    private void saveCaptureDiagnostic(String state, String diagnostic, String route, String microphones, double peak) {
        getSharedPreferences(MainActivity.PREFS, MODE_PRIVATE).edit()
                .putString(KEY_STATE, state)
                .putString(KEY_DIAGNOSTIC, diagnostic)
                .putString(KEY_ROUTE, route)
                .putString(KEY_MICROPHONES, microphones)
                .putFloat(KEY_PEAK, (float) peak)
                .putLong(KEY_UPDATED_AT, System.currentTimeMillis())
                .apply();
    }

    private void createNotificationChannel() {
        NotificationChannel channel = new NotificationChannel(CHANNEL_ID, "Escuta contínua do JARVIS", NotificationManager.IMPORTANCE_LOW);
        channel.setDescription("Notificação fixa enquanto a captura CAMCORDER e o reconhecimento local do JARVIS estão ativos.");
        channel.setLockscreenVisibility(Notification.VISIBILITY_PUBLIC);
        getSystemService(NotificationManager.class).createNotificationChannel(channel);
    }

    private Notification buildNotification(String text) {
        Intent openIntent = new Intent(this, MainActivity.class);
        PendingIntent content = PendingIntent.getActivity(this, 0, openIntent,
                PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_IMMUTABLE);
        Intent stopIntent = new Intent(this, JarvisListeningService.class)
                .setAction(ACTION_STOP).putExtra("diagnostic_origin", "notification_action");
        PendingIntent stop = PendingIntent.getService(this, 8052, stopIntent,
                PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_IMMUTABLE);
        return new Notification.Builder(this, CHANNEL_ID)
                .setSmallIcon(android.R.drawable.ic_btn_speak_now)
                .setContentTitle(conversationMode ? "JARVIS — Conversa ativa" : "JARVIS — Reconhecimento local")
                .setContentText(text)
                .setContentIntent(content)
                .setCategory(Notification.CATEGORY_SERVICE)
                .setOngoing(true)
                .setOnlyAlertOnce(true)
                .setVisibility(Notification.VISIBILITY_PUBLIC)
                .addAction(android.R.drawable.ic_media_pause, conversationMode ? "Encerrar conversa" : "Desligar escuta", stop)
                .build();
    }

    private void updateNotification(String text) {
        NotificationManager manager = getSystemService(NotificationManager.class);
        manager.notify(NOTIFICATION_ID, buildNotification(text));
    }

    @Override public void onTaskRemoved(Intent rootIntent) {
        // Swiping JARVIS away from Recents is an explicit close, not permission to
        // leave the microphone running invisibly. Switching to an approved target app
        // does not remove this task, so contextual voice remains active in that flow.
        VoiceDiagnosticJournal.setPhase(this, "encerramento", "tarefa_removida");
        VoiceDiagnosticJournal.record(this, "servico", "stop_aceito", "Tarefa do JARVIS removida; encerramento deliberado pelo ciclo de vida da Activity.");
        stopRequestedByUser = true;
        recognitionRequested = false;
        conversationMode = false;
        assistantSpeaking = false;
        mediaCommandInProgress = false;
        main.removeCallbacks(restartCapture);
        main.removeCallbacks(mediaCommandTimeout);
        if (capture != null) capture.cancel("task_removed", "tarefa_removida");
        JarvisAccessibilityService.pararSessao();
        recordScreenDiagnostic(this, "Desligada", "Tarefa do JARVIS removida; captura e conversa encerradas.");
        stopSelf();
        super.onTaskRemoved(rootIntent);
    }

    @Override public void onDestroy() {
        if (activeService == this) activeService = null;
        main.removeCallbacks(restartCapture);
        main.removeCallbacks(mediaCommandTimeout);
        boolean stoppedByUser = stopRequestedByUser;
        boolean wasConversation = conversationMode;
        VoiceDiagnosticJournal.record(this, "servico", stoppedByUser ? "on_destroy_apos_stop" : "on_destroy_sem_stop_explicito",
                stoppedByUser
                        ? "O serviço foi destruído após receber solicitação explícita de parada."
                        : "O serviço foi destruído sem flag de parada explícita; a causa Android/ciclo de vida não está determinada.");
        conversationMode = false;
        recognitionRequested = false;
        if (capture != null) {
            capture.cancel("service_destroy", stoppedByUser ? "apos_stop_explicito" : "sem_stop_explicito");
            capture = null;
        }
        if (stoppedByUser) recordScreenDiagnostic(this, "Desligada", "Escuta desligada pelo usuário.");
        else if (failureDiagnostic != null) recordScreenDiagnostic(this, "Falha na captura", failureDiagnostic);
        else if (wasConversation) recordScreenDiagnostic(this, "Interrompida", "O Android encerrou o serviço foreground; a sessão precisa ser reativada pelo usuário.");
        if (foregroundStarted) {
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.N) stopForeground(STOP_FOREGROUND_REMOVE);
            else stopForeground(true);
        }
        super.onDestroy();
    }

    @Override public IBinder onBind(Intent intent) { return null; }

    private static String safeMessage(Throwable error) {
        String message = error.getMessage();
        return message == null || message.trim().isEmpty() ? error.getClass().getSimpleName() : message;
    }
}
