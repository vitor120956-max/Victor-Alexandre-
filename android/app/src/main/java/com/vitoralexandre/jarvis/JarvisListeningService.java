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
import android.media.AudioDeviceInfo;
import android.media.AudioFormat;
import android.media.AudioRecord;
import android.media.MediaRecorder;
import android.media.MicrophoneInfo;
import android.os.Build;
import android.os.IBinder;

import java.io.IOException;
import java.util.List;
import java.util.Locale;

/**
 * Explicitly user-started foreground microphone service, stage 1 only.
 * Audio is read into a short-lived RAM buffer, measured, and discarded; this
 * service does not transcribe, persist audio, or send it anywhere.
 */
public final class JarvisListeningService extends Service {
    private static final String CHANNEL_ID = "jarvis_microphone_listening";
    private static final int NOTIFICATION_ID = 8051;
    private static final String ACTION_START = "com.vitoralexandre.jarvis.ESCUTA_START";
    private static final String ACTION_CONVERSATION_START = "com.vitoralexandre.jarvis.CONVERSA_START";
    private static final String ACTION_STOP = "com.vitoralexandre.jarvis.ESCUTA_STOP";
    private static final int SAMPLE_RATE = 16000;
    private static final int CHANNEL_MASK = AudioFormat.CHANNEL_IN_MONO;
    private static final int ENCODING = AudioFormat.ENCODING_PCM_16BIT;
    private static final long DIAGNOSTIC_INTERVAL_MS = 1000;
    private static final String KEY_STATE = "escuta_fgs_state";
    private static final String KEY_DIAGNOSTIC = "escuta_fgs_diagnostic";
    private static final String KEY_ROUTE = "escuta_fgs_route";
    private static final String KEY_MICROPHONES = "escuta_fgs_microphones";
    private static final String KEY_PEAK = "escuta_fgs_peak";
    private static final String KEY_UPDATED_AT = "escuta_fgs_updated_at";

    private volatile boolean capturing;
    private volatile AudioRecord recorder;
    private volatile Thread captureThread;
    private volatile String failureDiagnostic;
    private volatile boolean stopRequestedByUser;
    private volatile boolean conversationMode;

    /** Start a visible microphone foreground session before handing off to an external app. */
    static boolean startConversation(Context context, String appName) {
        if (context.checkSelfPermission(Manifest.permission.RECORD_AUDIO) != PackageManager.PERMISSION_GRANTED) {
            recordScreenDiagnostic(context, "Bloqueada", "A permissão de microfone não foi concedida; a conversa por voz em segundo plano não começou.");
            return false;
        }
        Intent intent = new Intent(context, JarvisListeningService.class)
                .setAction(ACTION_CONVERSATION_START)
                .putExtra("app_name", appName == null ? "outro app" : appName.trim());
        try {
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) context.startForegroundService(intent);
            else context.startService(intent);
            return true;
        } catch (RuntimeException error) {
            recordScreenDiagnostic(context, "Falha ao iniciar", "O Android recusou a sessão de voz em segundo plano: " + safeMessage(error));
            return false;
        }
    }

    /** Called only from the visible activity after explicit button action and permission checks. */
    static boolean startFromUser(Context context) {
        if (context.checkSelfPermission(Manifest.permission.RECORD_AUDIO) != PackageManager.PERMISSION_GRANTED) {
            recordScreenDiagnostic(context, "Bloqueada", "Permissão RECORD_AUDIO ausente; o serviço não foi iniciado.");
            return false;
        }
        Intent intent = new Intent(context, JarvisListeningService.class).setAction(ACTION_START);
        try {
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) context.startForegroundService(intent);
            else context.startService(intent);
            return true;
        } catch (RuntimeException error) {
            String detail = "O Android recusou o início do serviço: " + safeMessage(error);
            recordScreenDiagnostic(context, "Falha ao iniciar", detail);
            return false;
        }
    }

    /** The notification action and the in-app control both use the same explicit stop path. */
    static void stopFromUser(Context context) {
        Intent intent = new Intent(context, JarvisListeningService.class).setAction(ACTION_STOP);
        try {
            context.startService(intent);
        } catch (RuntimeException error) {
            recordScreenDiagnostic(context, "Falha ao desligar", "Não consegui encaminhar o comando de parada: " + safeMessage(error));
        }
    }

    static boolean isRunning(Context context) {
        ActivityManager manager = (ActivityManager) context.getSystemService(Context.ACTIVITY_SERVICE);
        if (manager == null) return false;
        try {
            List<ActivityManager.RunningServiceInfo> services = manager.getRunningServices(Integer.MAX_VALUE);
            for (ActivityManager.RunningServiceInfo service : services) {
                if (service.service != null && JarvisListeningService.class.getName().equals(service.service.getClassName())) return true;
            }
        } catch (RuntimeException ignored) {
            // The persisted state below remains available for a best-effort diagnosis.
        }
        return false;
    }

    static boolean isMarkedActive(Context context) {
        String state = context.getSharedPreferences(MainActivity.PREFS, MODE_PRIVATE).getString(KEY_STATE, "");
        return "Preparando".equals(state) || "Ouvindo".equals(state) || "Conversando".equals(state);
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
        return context.getSharedPreferences(MainActivity.PREFS, MODE_PRIVATE)
                .getString(KEY_STATE, "Desligada");
    }

    @Override
    public void onCreate() {
        super.onCreate();
        createNotificationChannel();
    }

    @Override
    public int onStartCommand(Intent intent, int flags, int startId) {
        String action = intent == null ? null : intent.getAction();
        if (ACTION_STOP.equals(action)) {
            stopRequestedByUser = true;
            conversationMode = false;
            stopCapture();
            JarvisAccessibilityService.pararSessao();
            recordScreenDiagnostic(this, "Desligada", "Escuta e conversa em segundo plano encerradas pelo usuário.");
            stopSelf(startId);
            return START_NOT_STICKY;
        }

        boolean novaConversa = ACTION_CONVERSATION_START.equals(action);
        if (!novaConversa && !ACTION_START.equals(action)) {
            recordScreenDiagnostic(this, "Desligada", "O serviço não foi iniciado: falta uma ação explícita enviada pelo usuário.");
            stopSelf(startId);
            return START_NOT_STICKY;
        }

        if (checkSelfPermission(Manifest.permission.RECORD_AUDIO) != PackageManager.PERMISSION_GRANTED) {
            failureDiagnostic = "Permissão RECORD_AUDIO ausente; sessão de microfone não iniciada.";
            recordScreenDiagnostic(this, "Bloqueada", failureDiagnostic);
            stopSelf(startId);
            return START_NOT_STICKY;
        }

        if (novaConversa) {
            conversationMode = true;
            stopCapture(); // NativeVoiceBridge owns the CAMCORDER PCM capture; this FGS only keeps its background use authorized.
        } else {
            conversationMode = false;
            if (capturing) {
                updateNotification();
                return START_NOT_STICKY;
            }
        }

        try {
            String appName = intent == null ? "outro app" : intent.getStringExtra("app_name");
            String detail = novaConversa
                    ? "Sessão de conversa por voz ativa em " + (appName == null ? "outro app" : appName) + ". A captura de reconhecimento usa CAMCORDER no NativeVoiceBridge; áudio não é guardado nem enviado."
                    : "Permissão de microfone concedida; iniciando serviço foreground do tipo microphone.";
            recordScreenDiagnostic(this, novaConversa ? "Conversando" : "Preparando", detail);
            Notification notification = buildNotification(novaConversa
                    ? "Conversa ativa · fale naturalmente; diga ‘silenciar’ para parar."
                    : "Preparando a escuta local…");
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.Q) {
                startForeground(NOTIFICATION_ID, notification, ServiceInfo.FOREGROUND_SERVICE_TYPE_MICROPHONE);
            } else {
                startForeground(NOTIFICATION_ID, notification);
            }
        } catch (RuntimeException error) {
            failureDiagnostic = "Falha ao promover para foreground microphone: " + safeMessage(error);
            conversationMode = false;
            recordScreenDiagnostic(this, "Falha ao iniciar", failureDiagnostic);
            stopSelf(startId);
            return START_NOT_STICKY;
        }

        if (novaConversa) return START_NOT_STICKY;
        startCapture();
        return START_NOT_STICKY;
    }

    private void stopCapture() {
        capturing = false;
        AudioRecord current = recorder;
        recorder = null;
        Thread thread = captureThread;
        captureThread = null;
        if (current != null) {
            try {
                if (current.getRecordingState() == AudioRecord.RECORDSTATE_RECORDING) current.stop();
            } catch (RuntimeException ignored) { }
        }
        if (thread != null && thread != Thread.currentThread()) {
            try { thread.join(350L); } catch (InterruptedException error) { Thread.currentThread().interrupt(); }
        }
        if (current != null) {
            try { current.release(); } catch (RuntimeException ignored) { }
        }
    }

    private void startCapture() {
        try {
            int minimum = AudioRecord.getMinBufferSize(SAMPLE_RATE, CHANNEL_MASK, ENCODING);
            if (minimum <= 0) throw new IllegalStateException("getMinBufferSize retornou " + minimum);
            int frameBuffer = Math.max(minimum, SAMPLE_RATE * 2 / 4);
            AudioRecord next = new AudioRecord.Builder()
                    .setAudioSource(MediaRecorder.AudioSource.MIC)
                    .setAudioFormat(new AudioFormat.Builder()
                            .setSampleRate(SAMPLE_RATE)
                            .setChannelMask(CHANNEL_MASK)
                            .setEncoding(ENCODING)
                            .build())
                    .setBufferSizeInBytes(frameBuffer)
                    .build();
            if (next.getState() != AudioRecord.STATE_INITIALIZED) {
                next.release();
                throw new IllegalStateException("AudioRecord não chegou ao estado STATE_INITIALIZED");
            }
            next.startRecording();
            if (next.getRecordingState() != AudioRecord.RECORDSTATE_RECORDING) {
                next.release();
                throw new IllegalStateException("AudioRecord não iniciou RECORDSTATE_RECORDING");
            }

            recorder = next;
            capturing = true;
            failureDiagnostic = null;
            String route = describeRoute(next);
            String microphones = describeMicrophones(next);
            saveCaptureDiagnostic("Ouvindo", "Foreground microphone ativo; nenhum áudio é transcrito, gravado em disco ou enviado à rede.", route, microphones, 0);
            updateNotification();

            Thread thread = new Thread(() -> readAndDiscard(next), "jarvis-background-mic");
            thread.setPriority(Thread.NORM_PRIORITY - 1);
            captureThread = thread;
            thread.start();
        } catch (SecurityException error) {
            fail("Permissão negada ao inicializar AudioRecord: " + safeMessage(error));
        } catch (RuntimeException error) {
            fail("Inicialização do microfone falhou: " + safeMessage(error));
        }
    }

    private void readAndDiscard(AudioRecord source) {
        byte[] transientPcm = new byte[4096];
        long lastDiagnosticAt = 0;
        while (capturing) {
            final int count;
            try {
                count = source.read(transientPcm, 0, transientPcm.length, AudioRecord.READ_BLOCKING);
            } catch (RuntimeException error) {
                if (capturing) fail("Leitura do microfone interrompida: " + safeMessage(error));
                break;
            }
            if (count > 0) {
                double peak = peakPcm16(transientPcm, count);
                long now = System.currentTimeMillis();
                if (now - lastDiagnosticAt >= DIAGNOSTIC_INTERVAL_MS) {
                    lastDiagnosticAt = now;
                    saveCaptureDiagnostic("Ouvindo", "Foreground microphone ativo; buffers de áudio transitórios descartados em RAM.",
                            describeRoute(source), describeMicrophones(source), peak);
                }
            } else if (count < 0 && capturing) {
                fail("AudioRecord.read retornou erro " + count + "; o serviço parou a captura.");
                break;
            }
        }
        java.util.Arrays.fill(transientPcm, (byte) 0);
    }

    private void fail(String diagnostic) {
        if (!capturing && failureDiagnostic != null) return;
        failureDiagnostic = diagnostic;
        capturing = false;
        recordScreenDiagnostic(this, "Falha na captura", diagnostic);
        updateNotification("Falha na captura — abra o JARVIS para ver o diagnóstico.");
        stopSelf();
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

    private String describeRoute(AudioRecord current) {
        try {
            AudioDeviceInfo device = current.getRoutedDevice();
            if (device == null) return "Android não informou a rota física.";
            return device.getProductName() + " (tipo " + device.getType() + ")";
        } catch (RuntimeException error) {
            return "Falha ao consultar rota de áudio: " + safeMessage(error);
        }
    }

    private String describeMicrophones(AudioRecord current) {
        if (Build.VERSION.SDK_INT < Build.VERSION_CODES.P) return "API de microfones ativos indisponível.";
        StringBuilder result = new StringBuilder();
        try {
            for (MicrophoneInfo microphone : current.getActiveMicrophones()) {
                if (result.length() > 0) result.append("; ");
                result.append("id=").append(microphone.getId())
                        .append(", tipo=").append(microphone.getType())
                        .append(", posição=").append(microphone.getLocation());
            }
        } catch (IOException | RuntimeException error) {
            return "Android não expôs microfones ativos: " + safeMessage(error);
        }
        return result.length() == 0 ? "Android não informou microfones ativos." : result.toString();
    }

    private double peakPcm16(byte[] data, int length) {
        int peak = 0;
        for (int i = 0; i + 1 < length; i += 2) {
            short sample = (short) (((data[i + 1] & 0xff) << 8) | (data[i] & 0xff));
            peak = Math.max(peak, Math.abs((int) sample));
        }
        return peak / 32768.0;
    }

    private void createNotificationChannel() {
        NotificationChannel channel = new NotificationChannel(CHANNEL_ID, "Escuta contínua do JARVIS", NotificationManager.IMPORTANCE_LOW);
        channel.setDescription("Notificação fixa enquanto o microfone local do JARVIS está ativo.");
        channel.setLockscreenVisibility(Notification.VISIBILITY_PUBLIC);
        getSystemService(NotificationManager.class).createNotificationChannel(channel);
    }

    private Notification buildNotification(String text) {
        Intent openIntent = new Intent(this, MainActivity.class);
        PendingIntent content = PendingIntent.getActivity(this, 0, openIntent,
                PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_IMMUTABLE);
        Intent stopIntent = new Intent(this, JarvisListeningService.class).setAction(ACTION_STOP);
        PendingIntent stop = PendingIntent.getService(this, 8052, stopIntent,
                PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_IMMUTABLE);
        return new Notification.Builder(this, CHANNEL_ID)
                .setSmallIcon(android.R.drawable.ic_btn_speak_now)
                .setContentTitle(conversationMode ? "JARVIS — Conversa ativa" : "JARVIS — Ouvindo")
                .setContentText(text)
                .setContentIntent(content)
                .setCategory(Notification.CATEGORY_SERVICE)
                .setOngoing(true)
                .setOnlyAlertOnce(true)
                .setVisibility(Notification.VISIBILITY_PUBLIC)
                .addAction(android.R.drawable.ic_media_pause, conversationMode ? "Encerrar conversa" : "Desligar escuta", stop)
                .build();
    }

    private void updateNotification() {
        updateNotification("Ouvindo · processamento local ainda não ativado");
    }

    private void updateNotification(String text) {
        NotificationManager manager = getSystemService(NotificationManager.class);
        manager.notify(NOTIFICATION_ID, buildNotification(text));
    }

    @Override
    public void onTaskRemoved(Intent rootIntent) {
        recordScreenDiagnostic(this, conversationMode ? "Conversando" : capturing ? "Ouvindo" : screenStatus(this),
                conversationMode
                        ? "Tarefa do app removida; o serviço foreground permanece, mas a captura de reconhecimento é mantida pelo NativeVoiceBridge e não foi validada após destruição da Activity."
                        : capturing ? "Tarefa do app removida; serviço foreground continua ativo." : diagnostics(this));
        super.onTaskRemoved(rootIntent);
    }

    @Override
    public void onDestroy() {
        boolean wasCapturing = capturing;
        boolean wasConversation = conversationMode;
        capturing = false;
        conversationMode = false;
        AudioRecord current = recorder;
        recorder = null;
        if (current != null) {
            try {
                if (current.getRecordingState() == AudioRecord.RECORDSTATE_RECORDING) current.stop();
            } catch (RuntimeException ignored) { }
            current.release();
        }
        if (stopRequestedByUser) {
            recordScreenDiagnostic(this, "Desligada", "Escuta desligada pelo usuário.");
        } else if (failureDiagnostic != null) {
            recordScreenDiagnostic(this, "Falha na captura", failureDiagnostic);
        } else if (wasConversation || wasCapturing) {
            recordScreenDiagnostic(this, "Interrompida", "O sistema encerrou o serviço de microfone; não foi uma ordem do usuário.");
        }
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.N) stopForeground(STOP_FOREGROUND_REMOVE);
        else stopForeground(true);
        super.onDestroy();
    }

    @Override
    public IBinder onBind(Intent intent) {
        return null;
    }

    private static String safeMessage(Throwable error) {
        String message = error.getMessage();
        return message == null || message.trim().isEmpty() ? error.getClass().getSimpleName() : message;
    }
}
