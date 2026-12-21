package com.vitoralexandre.jarvis;

import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.app.Service;
import android.content.Intent;
import android.content.pm.ServiceInfo;
import android.os.Build;
import android.os.IBinder;

import com.chaquo.python.Python;
import com.chaquo.python.android.AndroidPlatform;

import java.io.File;
import java.io.FileOutputStream;
import java.io.InputStream;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;

/** Backend local embutido no APK. A notificação deixa explícito quando o serviço está ativo. */
public final class JarvisBackendService extends Service {
    private static final String CANAL = "jarvis_backend_local";
    private static final int NOTIFICACAO = 8042;
    private static final String PACOTE_BACKEND = "jarvis-backend.zip";
    private static final String ACAO_PARAR = "com.vitoralexandre.jarvis.PARAR_BACKEND";
    private static final int PORTA_SERVIDOR = BuildConfig.DEBUG ? 18000 : 8000;
    private final ExecutorService executor = Executors.newSingleThreadExecutor();
    private volatile boolean iniciando;

    public static void iniciar(android.content.Context context) {
        Intent intent = new Intent(context, JarvisBackendService.class);
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
            context.startForegroundService(intent);
        } else {
            context.startService(intent);
        }
    }

    public static void parar(android.content.Context context) {
        context.stopService(new Intent(context, JarvisBackendService.class));
    }

    @Override
    public void onCreate() {
        super.onCreate();
        criarCanal();
        iniciarNotificacao("Preparando o servidor local…");
    }

    @Override
    public int onStartCommand(Intent intent, int flags, int startId) {
        if (intent != null && ACAO_PARAR.equals(intent.getAction())) {
            stopSelf();
            return START_NOT_STICKY;
        }
        if (!iniciando) {
            iniciando = true;
            executor.execute(() -> {
                try {
                    File archive = copiarPacoteInterno();
                    if (!Python.isStarted()) Python.start(new AndroidPlatform(getApplicationContext()));
                    Python.getInstance().getModule("jarvis_android").callAttr(
                            "run_server", getFilesDir().getAbsolutePath(), archive.getAbsolutePath(), PORTA_SERVIDOR);
                } catch (Throwable erro) {
                    atualizarNotificacao("Não foi possível iniciar o servidor. Abra o JARVIS para ver o diagnóstico.");
                    android.util.Log.e("JarvisBackend", "Falha ao iniciar backend embutido", erro);
                    stopSelf();
                }
            });
        }
        return START_STICKY;
    }

    private File copiarPacoteInterno() throws Exception {
        File destino = new File(getFilesDir(), PACOTE_BACKEND);
        File temporario = new File(getFilesDir(), PACOTE_BACKEND + ".tmp");
        try (InputStream input = getAssets().open(PACOTE_BACKEND);
             FileOutputStream output = new FileOutputStream(temporario)) {
            byte[] buffer = new byte[32 * 1024];
            int lidos;
            while ((lidos = input.read(buffer)) != -1) output.write(buffer, 0, lidos);
            output.getFD().sync();
        }
        if (destino.exists() && !destino.delete()) throw new IllegalStateException("Não foi possível substituir o pacote antigo do backend.");
        if (!temporario.renameTo(destino)) throw new IllegalStateException("Não foi possível preparar o pacote interno do backend.");
        return destino;
    }

    private void criarCanal() {
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
            NotificationChannel channel = new NotificationChannel(
                    CANAL, "Servidor local do JARVIS", NotificationManager.IMPORTANCE_LOW);
            channel.setDescription("Indica quando o backend local do JARVIS está ativo.");
            getSystemService(NotificationManager.class).createNotificationChannel(channel);
        }
    }

    private Notification construirNotificacao(String texto) {
        Intent abrir = new Intent(this, MainActivity.class);
        PendingIntent pending = PendingIntent.getActivity(this, 0, abrir,
                PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_IMMUTABLE);
        Intent parar = new Intent(this, JarvisBackendService.class).setAction(ACAO_PARAR);
        PendingIntent acaoParar = PendingIntent.getService(this, 1, parar,
                PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_IMMUTABLE);
        Notification.Builder builder = Build.VERSION.SDK_INT >= Build.VERSION_CODES.O
                ? new Notification.Builder(this, CANAL)
                : new Notification.Builder(this);
        return builder.setSmallIcon(android.R.drawable.stat_notify_sync)
                .setContentTitle("JARVIS — servidor neste celular")
                .setContentText(texto)
                .setContentIntent(pending)
                .addAction(android.R.drawable.ic_media_pause, "Parar servidor", acaoParar)
                .setOngoing(true)
                .build();
    }

    private void iniciarNotificacao(String texto) {
        Notification notification = construirNotificacao(texto);
        if (Build.VERSION.SDK_INT >= 34) {
            startForeground(NOTIFICACAO, notification, ServiceInfo.FOREGROUND_SERVICE_TYPE_SPECIAL_USE);
        } else {
            startForeground(NOTIFICACAO, notification);
        }
    }

    private void atualizarNotificacao(String texto) {
        getSystemService(NotificationManager.class).notify(NOTIFICACAO, construirNotificacao(texto));
    }

    @Override
    public void onDestroy() {
        executor.shutdownNow();
        if (Python.isStarted()) {
            try {
                Python.getInstance().getModule("jarvis_android").callAttr("stop_server");
            } catch (Throwable erro) {
                android.util.Log.w("JarvisBackend", "Encerramento do servidor Python", erro);
            }
        }
        stopForeground(STOP_FOREGROUND_REMOVE);
        super.onDestroy();
    }

    @Override
    public IBinder onBind(Intent intent) {
        return null;
    }
}
