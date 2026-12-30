package com.vitoralexandre.jarvis;

import android.Manifest;
import android.accessibilityservice.AccessibilityServiceInfo;
import android.content.ComponentName;
import android.content.Context;
import android.content.pm.PackageManager;
import android.os.Build;
import android.os.Handler;
import android.os.Looper;
import android.view.accessibility.AccessibilityManager;

import org.json.JSONArray;
import org.json.JSONException;
import org.json.JSONObject;

import java.io.File;
import java.io.FileInputStream;
import java.io.FileOutputStream;
import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.text.SimpleDateFormat;
import java.util.Date;
import java.util.LinkedHashMap;
import java.util.Locale;
import java.util.TimeZone;
import java.util.UUID;
import java.util.concurrent.TimeUnit;
import java.util.zip.ZipEntry;
import java.util.zip.ZipOutputStream;

/**
 * Local, bounded opt-in journal for diagnosing the Android voice/action pipeline.
 * During an explicitly started session it stores recognized speech, visible media
 * result titles, and up to 1 MiB of CAMCORDER PCM in app-private files. It does not
 * scrape screen dumps, contacts, messages, tokens, cookies, or device IDs; recognized
 * speech itself can of course contain private words. Nothing is uploaded automatically;
 * clearing diagnostics deletes the session files.
 */
final class VoiceDiagnosticJournal {
    private static final String PREFS = "jarvis-voice-diagnostics";
    private static final String KEY_EVENTS = "events";
    private static final String KEY_ENABLED = "enabled";
    private static final String KEY_STARTED_AT = "started_at";
    private static final String KEY_PEAK_MAX = "pcm_peak_max";
    private static final String KEY_PCM_SAMPLES = "pcm_samples";
    private static final String KEY_PCM_ZERO = "pcm_zero_samples";
    private static final String KEY_LEVEL_LOGGED_AT = "level_logged_at";
    private static final String KEY_SESSION_ID = "session_id";
    private static final String KEY_EVENT_SEQUENCE = "event_sequence";
    private static final String KEY_PHASE = "phase";
    private static final String KEY_ATTEMPT_COUNTER = "attempt_counter";
    private static final String KEY_ATTEMPT_ID = "attempt_id";
    private static final String KEY_ATTEMPT_PCM_PEAK = "attempt_pcm_peak";
    private static final String KEY_ATTEMPT_PCM_SAMPLES = "attempt_pcm_samples";
    private static final String KEY_ATTEMPT_PCM_ZERO = "attempt_pcm_zero";
    private static final String KEY_DETAILED_CAPTURE = "detailed_capture";
    private static final String KEY_AUDIO_BYTES = "detailed_audio_bytes";
    private static final String KEY_TEXT_BYTES = "detailed_text_bytes";
    private static final String KEY_TEXT_RECORDS = "detailed_text_records";
    private static final long RETENTION_MS = TimeUnit.HOURS.toMillis(24);
    private static final int MAX_EVENTS = 300;
    private static final int MAX_EVENT_TEXT = 140;
    private static final int MAX_DETAILED_TEXT_RECORDS = 300;
    private static final long MAX_DETAILED_TEXT_BYTES = 512L * 1024L;
    private static final long MAX_DETAILED_AUDIO_BYTES = 1L * 1024L * 1024L;
    private static final int MAX_CAPTURE_TEXT_CHARS = 800;
    private static AudioCapture activeAudioCapture;
    private static final long PROGRESS_EVENT_SAMPLE_MS = 1_500L;
    private static final int MAX_PROGRESS_KEYS = 128;
    private static final Object LOCK = new Object();
    private static final LinkedHashMap<String, Long> PROGRESS_EVENT_LAST_AT = new LinkedHashMap<>();
    private static final Handler EXPIRY_HANDLER = new Handler(Looper.getMainLooper());
    private static Runnable expiryTask;

    private VoiceDiagnosticJournal() { }

    static void reset(Context context) {
        synchronized (LOCK) {
            PROGRESS_EVENT_LAST_AT.clear();
            Context appContext = context.getApplicationContext();
            android.content.SharedPreferences previous = context.getSharedPreferences(PREFS, Context.MODE_PRIVATE);
            closeActiveAudioLocked();
            deleteAllSessionFiles(context);
            deleteShareArchives(context);
            long now = System.currentTimeMillis();
            String sessionId = UUID.randomUUID().toString().substring(0, 8);
            previous.edit().clear()
                    .putBoolean(KEY_ENABLED, true)
                    .putBoolean(KEY_DETAILED_CAPTURE, true)
                    .putLong(KEY_STARTED_AT, now)
                    .putString(KEY_SESSION_ID, sessionId)
                    .putString(KEY_PHASE, "inicial")
                    .putLong(KEY_AUDIO_BYTES, 0L)
                    .putLong(KEY_TEXT_BYTES, 0L)
                    .putInt(KEY_TEXT_RECORDS, 0)
                    .apply();
            ensureSessionDirectory(context, sessionId);
            appendLocked(context, "diagnostico", "iniciado_detalhado",
                    "Registro local detalhado consentido: transcrições, títulos de mídia e trechos de áudio CAMCORDER; retenção máxima 24 h, envio manual apenas.");
            if (expiryTask != null) EXPIRY_HANDLER.removeCallbacks(expiryTask);
            expiryTask = () -> {
                synchronized (LOCK) {
                    android.content.SharedPreferences prefs = appContext.getSharedPreferences(PREFS, Context.MODE_PRIVATE);
                    if (prefs.getLong(KEY_STARTED_AT, 0L) == now) {
                        closeActiveAudioLocked();
                        deleteSessionFiles(appContext, sessionId);
                        deleteShareArchives(appContext);
                        prefs.edit().clear().apply();
                    }
                    expiryTask = null;
                }
            };
            EXPIRY_HANDLER.postDelayed(expiryTask, RETENTION_MS);
        }
    }

    static boolean isEnabled(Context context) {
        if (context == null) return false;
        synchronized (LOCK) { return activePrefs(context) != null; }
    }

    static void record(Context context, String stage, String code, String detail) {
        if (context == null) return;
        synchronized (LOCK) {
            android.content.SharedPreferences prefs = activePrefs(context);
            if (prefs == null) return;
            if (isProgressEvent(stage, code)) {
                long now = System.currentTimeMillis();
                String key = prefs.getString(KEY_SESSION_ID, "") + ":"
                        + prefs.getString(KEY_ATTEMPT_ID, "") + ":" + stage + ":" + code;
                Long previous = PROGRESS_EVENT_LAST_AT.get(key);
                if (previous != null && now - previous < PROGRESS_EVENT_SAMPLE_MS) return;
                PROGRESS_EVENT_LAST_AT.put(key, now);
                while (PROGRESS_EVENT_LAST_AT.size() > MAX_PROGRESS_KEYS) {
                    PROGRESS_EVENT_LAST_AT.remove(PROGRESS_EVENT_LAST_AT.keySet().iterator().next());
                }
            }
            appendLocked(context, stage, code, detail);
        }
    }

    /** Store recognized words only during an explicitly enabled diagnostic session. */
    static void recordRecognizedSpeech(Context context, String source, String recognizedText) {
        if (context == null || recognizedText == null || recognizedText.trim().isEmpty()) return;
        synchronized (LOCK) {
            android.content.SharedPreferences prefs = activePrefs(context);
            if (prefs == null || !prefs.getBoolean(KEY_DETAILED_CAPTURE, false)) return;
            String safeSource = sanitize(source, 40);
            String text = sanitize(recognizedText.trim(), MAX_CAPTURE_TEXT_CHARS);
            appendLocked(context, "fala_reconhecida", safeSource, "Texto: " + text);
            appendDetailedTextLocked(context, "fala_reconhecida", safeSource, text);
        }
    }

    /** Store visible result titles, not page contents, while detailed diagnostics are enabled. */
    static void recordMediaTitles(Context context, String source, java.util.List<String> titles) {
        if (context == null || titles == null || titles.isEmpty()) return;
        synchronized (LOCK) {
            android.content.SharedPreferences prefs = activePrefs(context);
            if (prefs == null || !prefs.getBoolean(KEY_DETAILED_CAPTURE, false)) return;
            StringBuilder detail = new StringBuilder();
            JSONArray titleArray = new JSONArray();
            for (int i = 0; i < titles.size() && i < 20; i++) {
                String title = sanitize(titles.get(i), 180);
                if (title.isEmpty()) continue;
                titleArray.put(title);
                if (detail.length() > 0) detail.append(" | ");
                detail.append(titleArray.length()).append(". ").append(title);
            }
            if (detail.length() == 0) return;
            String safeSource = sanitize(source, 40);
            appendLocked(context, "titulos_midia", safeSource, detail.toString());
            appendDetailedTextLocked(context, "titulos_midia", safeSource, titleArray.toString());
        }
    }

    /** Start a bounded local PCM excerpt; input is written only during this diagnostic session. */
    static void beginAudioCapture(Context context, String source) {
        if (context == null) return;
        synchronized (LOCK) {
            android.content.SharedPreferences prefs = activePrefs(context);
            if (prefs == null || !prefs.getBoolean(KEY_DETAILED_CAPTURE, false)) return;
            closeActiveAudioLocked();
            File directory = ensureSessionDirectory(context, prefs.getString(KEY_SESSION_ID, ""));
            if (directory == null) return;
            try {
                File audioFile = new File(directory, "speech-audio.pcm");
                activeAudioCapture = new AudioCapture(audioFile, sanitize(source, 40));
                appendLocked(context, "audio_diagnostico", "cattura_iniziata",
                        "Estratto PCM local temporário; limite total aproximado de 30 s em 16 kHz mono; sem envio automático.");
            } catch (IOException ignored) {
                activeAudioCapture = null;
                appendLocked(context, "audio_diagnostico", "cattura_indisponivel", "Não foi possível iniciar o arquivo de áudio local.");
            }
        }
    }

    static void appendAudioCapture(Context context, byte[] data, int offset, int length) {
        if (context == null || data == null || length <= 0 || offset < 0 || offset + length > data.length) return;
        synchronized (LOCK) {
            android.content.SharedPreferences prefs = activePrefs(context);
            if (prefs == null || !prefs.getBoolean(KEY_DETAILED_CAPTURE, false) || activeAudioCapture == null) return;
            long current = Math.max(prefs.getLong(KEY_AUDIO_BYTES, 0L), activeAudioCapture.file.length());
            long remaining = MAX_DETAILED_AUDIO_BYTES - current;
            if (remaining <= 0L) {
                closeActiveAudioLocked();
                return;
            }
            int writeLength = (int) Math.min((long) length, remaining);
            try {
                activeAudioCapture.write(data, offset, writeLength);
                long total = current + writeLength;
                prefs.edit().putLong(KEY_AUDIO_BYTES, total).apply();
                if (writeLength < length || total >= MAX_DETAILED_AUDIO_BYTES) closeActiveAudioLocked();
            } catch (IOException ignored) {
                closeActiveAudioLocked();
                appendLocked(context, "audio_diagnostico", "erro_gravacao", "Falha ao gravar áudio temporário local.");
            }
        }
    }

    static void endAudioCapture(Context context, String reason) {
        if (context == null) return;
        synchronized (LOCK) {
            if (activeAudioCapture == null) return;
            String source = activeAudioCapture.source;
            closeActiveAudioLocked();
            if (activePrefs(context) != null) {
                appendLocked(context, "audio_diagnostico", "cattura_finalizada",
                        sanitize(source + "; motivo=" + sanitize(reason, 60), MAX_EVENT_TEXT));
            }
        }
    }

    private static boolean isProgressEvent(String stage, String code) {
        if (stage == null || code == null) return false;
        return ("captura_pcm".equals(stage) && "nivel".equals(code))
                || ("reconhecedor".equals(stage) && ("resultado_parcial".equals(code) || "texto_parcial".equals(code)))
                || ("ponte_nativa".equals(stage) && ("recebeu_nivel".equals(code) || "recebeu_parcial".equals(code)))
                || ("webview".equals(stage) && code.startsWith("despacho_iniciado_"));
    }

    static void setPhase(Context context, String phase, String reasonCode) {
        if (context == null) return;
        String safePhase = phase == null ? "indefinida" : phase.trim();
        if (!safePhase.matches("(inicial|solicitacao_abertura|confirmacao|abertura_app|pos_abertura|acao_midia|encerramento|indefinida)")) {
            safePhase = "indefinida";
        }
        synchronized (LOCK) {
            android.content.SharedPreferences prefs = activePrefs(context);
            if (prefs == null) return;
            String previous = prefs.getString(KEY_PHASE, "inicial");
            if (safePhase.equals(previous)) return;
            prefs.edit().putString(KEY_PHASE, safePhase).apply();
            appendLocked(context, "fase", safePhase, "Transição da fase do fluxo; motivo=" + safeCode(reasonCode) + ".");
        }
    }

    static void beginAttempt(Context context) {
        if (context == null) return;
        synchronized (LOCK) {
            android.content.SharedPreferences prefs = activePrefs(context);
            if (prefs == null) return;
            int number = prefs.getInt(KEY_ATTEMPT_COUNTER, 0) + 1;
            String attemptId = String.format(Locale.ROOT, "T%02d", number);
            prefs.edit().putInt(KEY_ATTEMPT_COUNTER, number)
                    .putString(KEY_ATTEMPT_ID, attemptId)
                    .putFloat(KEY_ATTEMPT_PCM_PEAK, 0.0f)
                    .putLong(KEY_ATTEMPT_PCM_SAMPLES, 0L)
                    .putLong(KEY_ATTEMPT_PCM_ZERO, 0L)
                    .apply();
            appendLocked(context, "tentativa", "iniciada", "Nova tentativa correlacionada; PCM por tentativa reiniciado.");
        }
    }

    static void endAttempt(Context context, String outcome, String origin) {
        if (context == null) return;
        synchronized (LOCK) {
            android.content.SharedPreferences prefs = activePrefs(context);
            if (prefs == null) return;
            String attemptId = prefs.getString(KEY_ATTEMPT_ID, "");
            if (attemptId.isEmpty()) return;
            double peak = prefs.getFloat(KEY_ATTEMPT_PCM_PEAK, 0.0f);
            long samples = prefs.getLong(KEY_ATTEMPT_PCM_SAMPLES, 0L);
            long zero = prefs.getLong(KEY_ATTEMPT_PCM_ZERO, 0L);
            appendLocked(context, "tentativa", safeCode(outcome), String.format(Locale.ROOT,
                    "Tentativa %s encerrada; origem=%s; PCM pico=%.1f%%, intervalos=%d, zeros=%d.",
                    attemptId, safeCode(origin), peak * 100.0, samples, zero));
        }
    }

    /** Keep PCM evidence useful without writing hundreds of level events per attempt. */
    static void recordPcmLevel(Context context, double peak) {
        if (context == null) return;
        synchronized (LOCK) {
            long now = System.currentTimeMillis();
            android.content.SharedPreferences prefs = activePrefs(context);
            if (prefs == null) return;
            double safePeak = Double.isFinite(peak) ? Math.max(0.0, Math.min(1.0, peak)) : 0.0;
            double previousMax = prefs.getFloat(KEY_PEAK_MAX, 0.0f);
            long samples = prefs.getLong(KEY_PCM_SAMPLES, 0L) + 1L;
            long zero = prefs.getLong(KEY_PCM_ZERO, 0L) + (safePeak <= 0.0 ? 1L : 0L);
            double attemptPreviousMax = prefs.getFloat(KEY_ATTEMPT_PCM_PEAK, 0.0f);
            long attemptSamples = prefs.getLong(KEY_ATTEMPT_PCM_SAMPLES, 0L) + 1L;
            long attemptZero = prefs.getLong(KEY_ATTEMPT_PCM_ZERO, 0L) + (safePeak <= 0.0 ? 1L : 0L);
            prefs.edit()
                    .putFloat(KEY_PEAK_MAX, (float) Math.max(previousMax, safePeak))
                    .putLong(KEY_PCM_SAMPLES, samples)
                    .putLong(KEY_PCM_ZERO, zero)
                    .putFloat(KEY_ATTEMPT_PCM_PEAK, (float) Math.max(attemptPreviousMax, safePeak))
                    .putLong(KEY_ATTEMPT_PCM_SAMPLES, attemptSamples)
                    .putLong(KEY_ATTEMPT_PCM_ZERO, attemptZero)
                    .apply();
            if (now - prefs.getLong(KEY_LEVEL_LOGGED_AT, 0L) >= 2000L) {
                prefs.edit().putLong(KEY_LEVEL_LOGGED_AT, now).apply();
                appendLocked(context, "captura_pcm", "nivel", String.format(Locale.ROOT,
                        "pico=%.1f%%; tentativa pico=%.1f%%, intervalos=%d, zeros=%d; sessão pico=%.1f%%, intervalos=%d, zeros=%d",
                        safePeak * 100.0, Math.max(attemptPreviousMax, safePeak) * 100.0,
                        attemptSamples, attemptZero, Math.max(previousMax, safePeak) * 100.0, samples, zero));
            }
        }
    }

    static String report(Context context) {
        if (context == null) return "Relatório de diagnóstico indisponível.";
        synchronized (LOCK) {
            JSONArray events = readAndPruneLocked(context);
            android.content.SharedPreferences prefs = context.getSharedPreferences(PREFS, Context.MODE_PRIVATE);
            double peak = prefs.getFloat(KEY_PEAK_MAX, 0.0f);
            long samples = prefs.getLong(KEY_PCM_SAMPLES, 0L);
            long zero = prefs.getLong(KEY_PCM_ZERO, 0L);
            String appVersion = "desconhecida";
            try {
                appVersion = context.getPackageManager().getPackageInfo(context.getPackageName(), 0).versionName;
            } catch (PackageManager.NameNotFoundException ignored) { }
            boolean micPermission = context.checkSelfPermission(Manifest.permission.RECORD_AUDIO)
                    == PackageManager.PERMISSION_GRANTED;
            StringBuilder out = new StringBuilder("JARVIS — diagnóstico local de voz e ações\n")
                    .append("Gerado: ").append(timestamp(System.currentTimeMillis())).append('\n')
                    .append("App: ").append(safe(appVersion)).append(" · Android API ").append(Build.VERSION.SDK_INT).append('\n')
                    .append("Permissão de microfone: ").append(micPermission ? "concedida" : "não concedida").append('\n')
                    .append("Serviço de escuta em execução: ").append(JarvisListeningService.isRunning(context) ? "sim" : "não").append('\n')
                    .append("Estado atual: ").append(safe(JarvisListeningService.screenStatus(context))).append('\n')
                    .append("Acessibilidade habilitada: ").append(accessibilityEnabled(context) ? "sim" : "não").append('\n')
                    .append("Serviço de Acessibilidade conectado: ").append(JarvisAccessibilityService.servicoConectado() ? "sim" : "não").append('\n')
                    .append(String.format(Locale.ROOT, "PCM observado nesta janela: pico máximo %.1f%%; %d intervalos medidos; %d intervalos em zero.\n",
                            peak * 100.0, samples, zero))
                    .append("Sessão local: ").append(safe(prefs.getString(KEY_SESSION_ID, "indisponível")))
                    .append(" · sequência, fase e tentativa associados quando disponíveis.\n")
                    .append("Retenção: até 24 h no armazenamento privado do app; falas reconhecidas e títulos ficam no relatório, e há um trecho PCM local limitado a 1 MiB (~30 s; 16 bits com sinal, little-endian, mono, 16 kHz). Nada é enviado automaticamente.\n")
                    .append("Áudio local: ").append(prefs.getLong(KEY_AUDIO_BYTES, 0L)).append(" bytes PCM em files/voice-diagnostics/")
                    .append(safe(prefs.getString(KEY_SESSION_ID, ""))).append("/speech-audio.pcm (se houve captura).\n")
                    .append("Transcrições reconhecidas e títulos de resultados (conteúdo opt-in):\n")
                    .append(readDetailedText(context, prefs))
                    .append("Análise automática: ").append(analisar(events, peak, samples)).append("\n");
            String ultimoFechamento = JarvisCrashGuard.ultimoFechamento(context);
            if (!ultimoFechamento.isEmpty()) {
                out.append("Último fechamento inesperado registrado (sem fala e sem tela):\n")
                        .append(ultimoFechamento).append("\n");
            }
            out.append("Eventos (mais antigo primeiro):\n");
            if (events.length() == 0) out.append("(nenhum evento registrado)\n");
            for (int i = 0; i < events.length(); i++) {
                JSONObject event = events.optJSONObject(i);
                if (event == null) continue;
                long at = event.optLong("at", 0L);
                out.append(timestamp(at)).append(" | #").append(event.optInt("seq", 0))
                        .append(" | fase=").append(event.optString("phase", "?"))
                        .append(" | tentativa=").append(event.optString("attempt", "—"))
                        .append(" | ").append(event.optString("stage", "?"))
                        .append(" | ").append(event.optString("code", "?"))
                        .append(" | ").append(event.optString("detail", "")).append('\n');
            }
            return out.toString();
        }
    }

    static File createShareArchive(Context context) {
        if (context == null) return null;
        synchronized (LOCK) {
            android.content.SharedPreferences prefs = activePrefs(context);
            if (prefs == null) return null;
            String sessionId = prefs.getString(KEY_SESSION_ID, "");
            File sessionDir = sessionDirectory(context, sessionId);
            if (sessionDir == null) return null;
            File audio = new File(sessionDir, "speech-audio.pcm");
            deleteShareArchives(context);
            File shareDirectory = new File(context.getCacheDir(), "diagnostic-shares");
            if (!shareDirectory.isDirectory() && !shareDirectory.mkdirs()) return null;
            File archive = new File(shareDirectory, "jarvis-diagnostico-" + sessionId + ".zip");
            try (ZipOutputStream zip = new ZipOutputStream(new FileOutputStream(archive))) {
                zip.putNextEntry(new ZipEntry("relatorio.txt"));
                zip.write(report(context).getBytes(StandardCharsets.UTF_8));
                zip.closeEntry();
                if (audio.isFile() && audio.length() > 0L) {
                    zip.putNextEntry(new ZipEntry("speech-audio.pcm"));
                    try (FileInputStream input = new FileInputStream(audio)) {
                        byte[] buffer = new byte[8192];
                        int read;
                        while ((read = input.read(buffer)) != -1) zip.write(buffer, 0, read);
                    }
                    zip.closeEntry();
                }
                return archive;
            } catch (IOException ignored) {
                archive.delete();
                return null;
            }
        }
    }

    static void clear(Context context) {
        if (context == null) return;
        synchronized (LOCK) {
            android.content.SharedPreferences prefs = context.getSharedPreferences(PREFS, Context.MODE_PRIVATE);
            closeActiveAudioLocked();
            deleteAllSessionFiles(context);
            deleteShareArchives(context);
            prefs.edit().clear().apply();
            if (expiryTask != null) EXPIRY_HANDLER.removeCallbacks(expiryTask);
            expiryTask = null;
        }
    }

    private static void appendDetailedTextLocked(Context context, String kind, String source, String text) {
        android.content.SharedPreferences prefs = activePrefs(context);
        if (prefs == null || prefs.getInt(KEY_TEXT_RECORDS, 0) >= MAX_DETAILED_TEXT_RECORDS) return;
        byte[] bytes = (timestamp(System.currentTimeMillis()) + " | " + sanitize(kind, 40)
                + " | " + sanitize(source, 40) + " | " + sanitizeText(text, MAX_CAPTURE_TEXT_CHARS) + "\n")
                .getBytes(StandardCharsets.UTF_8);
        long current = prefs.getLong(KEY_TEXT_BYTES, 0L);
        if (current + bytes.length > MAX_DETAILED_TEXT_BYTES) return;
        File directory = ensureSessionDirectory(context, prefs.getString(KEY_SESSION_ID, ""));
        if (directory == null) return;
        File details = new File(directory, "recognized-text.txt");
        try (FileOutputStream stream = new FileOutputStream(details, true)) {
            stream.write(bytes);
            prefs.edit().putLong(KEY_TEXT_BYTES, current + bytes.length)
                    .putInt(KEY_TEXT_RECORDS, prefs.getInt(KEY_TEXT_RECORDS, 0) + 1).apply();
        } catch (IOException ignored) {
            appendLocked(context, "diagnostico", "texto_detalhado_indisponivel", "Não foi possível guardar mais um registro detalhado local.");
        }
    }

    private static String readDetailedText(Context context, android.content.SharedPreferences prefs) {
        File directory = sessionDirectory(context, prefs.getString(KEY_SESSION_ID, ""));
        File details = directory == null ? null : new File(directory, "recognized-text.txt");
        if (details == null || !details.isFile()) return "(nenhuma fala/título detalhado foi registrado)\n";
        byte[] buffer = new byte[(int) Math.min(MAX_DETAILED_TEXT_BYTES, details.length())];
        try (FileInputStream stream = new FileInputStream(details)) {
            int offset = 0;
            while (offset < buffer.length) {
                int read = stream.read(buffer, offset, buffer.length - offset);
                if (read < 0) break;
                offset += read;
            }
            return new String(buffer, 0, offset, StandardCharsets.UTF_8);
        } catch (IOException ignored) {
            return "(não foi possível ler os detalhes locais)\n";
        }
    }

    private static File ensureSessionDirectory(Context context, String sessionId) {
        File directory = sessionDirectory(context, sessionId);
        if (directory == null) return null;
        return directory.isDirectory() || directory.mkdirs() ? directory : null;
    }

    private static File sessionDirectory(Context context, String sessionId) {
        if (context == null || sessionId == null || !sessionId.matches("[a-f0-9]{8}")) return null;
        return new File(new File(context.getFilesDir(), "voice-diagnostics"), sessionId);
    }

    private static void deleteSessionFiles(Context context, String sessionId) {
        File directory = sessionDirectory(context, sessionId);
        if (directory == null || !directory.exists()) return;
        File[] files = directory.listFiles();
        if (files != null) for (File file : files) {
            if (file.isFile()) file.delete();
        }
        directory.delete();
        File parent = directory.getParentFile();
        if (parent != null && parent.isDirectory()) {
            File[] remaining = parent.listFiles();
            if (remaining != null && remaining.length == 0) parent.delete();
        }
    }

    private static void deleteAllSessionFiles(Context context) {
        if (context == null) return;
        File root = new File(context.getFilesDir(), "voice-diagnostics");
        File[] sessions = root.listFiles();
        if (sessions != null) for (File session : sessions) {
            if (!session.isDirectory()) {
                session.delete();
                continue;
            }
            File[] files = session.listFiles();
            if (files != null) for (File file : files) if (file.isFile()) file.delete();
            session.delete();
        }
        root.delete();
    }

    private static void deleteShareArchives(Context context) {
        if (context == null) return;
        File directory = new File(context.getCacheDir(), "diagnostic-shares");
        File[] archives = directory.listFiles();
        if (archives != null) for (File archive : archives) if (archive.isFile()) archive.delete();
        directory.delete();
    }

    private static void closeActiveAudioLocked() {
        if (activeAudioCapture == null) return;
        try { activeAudioCapture.close(); } catch (IOException ignored) { }
        activeAudioCapture = null;
    }

    private static String sanitize(String value, int maximum) {
        if (value == null) return "";
        String clean = value.replaceAll("[\\r\\n\\t\\p{Cntrl}]", " ").replaceAll("\\s+", " ").trim();
        clean = clean.replaceAll("(?i)(bearer\\s+)[a-z0-9._~+/-]+=*", "$1[REDACTED]")
                .replaceAll("(?i)(api[_ -]?key|access[_ -]?token|refresh[_ -]?token|password|senha|otp|mfa)(\\s*[:=]\\s*)[^ ,;]+", "$1$2[REDACTED]");
        return clean.length() > maximum ? clean.substring(0, maximum) : clean;
    }

    private static String sanitizeText(String value, int maximum) {
        return sanitize(value, maximum);
    }

    private static final class AudioCapture {
        final File file;
        final FileOutputStream output;
        final String source;
        AudioCapture(File file, String source) throws IOException {
            this.file = file;
            this.output = new FileOutputStream(file, true);
            this.source = source;
        }
        void write(byte[] data, int offset, int length) throws IOException {
            output.write(data, offset, length);
            output.flush();
        }
        void close() throws IOException { output.close(); }
    }

    private static android.content.SharedPreferences activePrefs(Context context) {
        android.content.SharedPreferences prefs = context.getSharedPreferences(PREFS, Context.MODE_PRIVATE);
        long started = prefs.getLong(KEY_STARTED_AT, 0L);
        if (!prefs.getBoolean(KEY_ENABLED, false) || started <= 0L
                || System.currentTimeMillis() - started >= RETENTION_MS) {
            if (prefs.getBoolean(KEY_ENABLED, false)) {
                String expiredSession = prefs.getString(KEY_SESSION_ID, "");
                closeActiveAudioLocked();
                deleteSessionFiles(context, expiredSession);
                deleteShareArchives(context);
                prefs.edit().clear().apply();
            }
            return null;
        }
        return prefs;
    }

    private static void appendLocked(Context context, String stage, String code, String detail) {
        android.content.SharedPreferences prefs = activePrefs(context);
        if (prefs == null) return;
        JSONArray events = readAndPruneLocked(context);
        JSONObject event = new JSONObject();
        try {
            int sequence = prefs.getInt(KEY_EVENT_SEQUENCE, 0) + 1;
            prefs.edit().putInt(KEY_EVENT_SEQUENCE, sequence).apply();
            event.put("at", System.currentTimeMillis());
            event.put("seq", sequence);
            event.put("session", safe(prefs.getString(KEY_SESSION_ID, "")));
            event.put("phase", safe(prefs.getString(KEY_PHASE, "inicial")));
            event.put("attempt", safe(prefs.getString(KEY_ATTEMPT_ID, "")));
            event.put("stage", safe(stage));
            event.put("code", safe(code));
            event.put("detail", safe(detail));
            events.put(event);
        } catch (JSONException ignored) { return; }
        JSONArray bounded = new JSONArray();
        int start = Math.max(0, events.length() - MAX_EVENTS);
        for (int i = start; i < events.length(); i++) {
            JSONObject item = events.optJSONObject(i);
            if (item != null) bounded.put(item);
        }
        prefs.edit().putString(KEY_EVENTS, bounded.toString()).apply();
    }

    private static JSONArray readAndPruneLocked(Context context) {
        android.content.SharedPreferences prefs = activePrefs(context);
        if (prefs == null) return new JSONArray();
        JSONArray old;
        try { old = new JSONArray(prefs.getString(KEY_EVENTS, "[]")); }
        catch (JSONException ignored) { old = new JSONArray(); }
        long cutoff = System.currentTimeMillis() - RETENTION_MS;
        JSONArray fresh = new JSONArray();
        int start = Math.max(0, old.length() - MAX_EVENTS);
        for (int i = start; i < old.length(); i++) {
            JSONObject event = old.optJSONObject(i);
            if (event != null && event.optLong("at", 0L) >= cutoff) fresh.put(event);
        }
        if (fresh.length() != old.length()) prefs.edit().putString(KEY_EVENTS, fresh.toString()).apply();
        return fresh;
    }

    private static String analisar(JSONArray events, double peak, long samples) {
        boolean captureStarted = contains(events, "captura", "tentativa_iniciada");
        boolean partialResult = containsCode(events, "resultado_parcial") || containsCode(events, "texto_parcial");
        boolean asrCallback = containsStage(events, "reconhecedor")
                && (partialResult || containsCode(events, "resultado_final")
                || containsCode(events, "callback_erro_"));
        boolean finalResult = containsCode(events, "resultado_final") || containsCode(events, "texto_final");
        boolean emptyFinal = containsCode(events, "resultado_final_vazio");
        boolean noMatch = containsCode(events, "no-match") || containsCode(events, "callback_erro_7");
        boolean bridgeFinalDelivered = containsCode(events, "recebeu_resultado");
        boolean webFinalReceived = containsCode(events, "recebido_resultado");
        boolean webCallbackFailed = containsCode(events, "falha_sem_transcricao")
                || containsCode(events, "resultado_vazio");
        boolean webCallbackSucceeded = containsCode(events, "resultado_final_entregue")
                || containsCode(events, "resultado_recuperado")
                || containsCode(events, "pedido_abertura_recuperado")
                || containsCode(events, "confirmacao_recuperada_parcial")
                || containsCode(events, "comando_midia_recuperado_parcial");
        boolean conversationHandled = containsCodePrefix(events, "entrada_");
        boolean accessibilityRequested = containsCode(events, "pedido_encaminhado")
                || containsCode(events, "comando_midia_recebido");
        boolean actionFailed = containsCode(events, "falhou")
                || containsCode(events, "acao_reportada_como_falha")
                || containsCode(events, "toque_recusado") || containsCode(events, "alvo_nao_validado")
                || containsCode(events, "arvore_indisponivel") || containsCode(events, "set_text_recusado");
        boolean actionFinished = containsStageCodePrefix(events, "acao_app", "resultado_")
                || containsCode(events, "acao_midia_concluida")
                || containsCode(events, "acao_reportada_como_sucesso")
                || containsCode(events, "toque_aceito") || actionFailed;
        boolean appOpenReported = contains(events, "abertura_app", "aberto");
        boolean postOpenFailure = containsPhaseCode(events, "pos_abertura", "resultado_final_vazio")
                || containsPhaseCode(events, "pos_abertura", "no-match")
                || containsPhaseCode(events, "pos_abertura", "falha_sem_transcricao");
        boolean postOpenFinal = containsPhaseCode(events, "pos_abertura", "resultado_final")
                || containsPhaseCode(events, "pos_abertura", "texto_final")
                || containsPhaseCode(events, "pos_abertura", "resultado_final_entregue");
        boolean postOpenAction = containsPhaseCode(events, "pos_abertura", "pedido_encaminhado")
                || containsPhaseCode(events, "pos_abertura", "comando_midia_recebido")
                || containsPhaseCode(events, "pos_abertura", "acao_midia_concluida");

        if (samples == 0L) {
            return captureStarted
                    ? "uma tentativa CAMCORDER foi marcada, mas nenhum bloco PCM foi medido nesta janela; a captura não chegou a fornecer amostras ao monitor."
                    : "não há blocos PCM nem marcador de tentativa nesta janela; o diagnóstico não consegue dizer se a escuta começou. Não conclua falha do microfone sem uma tentativa observada.";
        }
        String captureContext = captureStarted ? "" : " O marcador de início não está nesta janela; o diário pode ter começado depois da tentativa, embora tenha medido PCM.";
        if (peak <= 0.0) {
            return "há blocos PCM medidos, mas todos os intervalos observados estavam em zero; investigar o sinal CAMCORDER antes do ASR." + captureContext;
        }
        if (peak < 0.02 && !asrCallback) {
            return String.format(Locale.ROOT, "foram medidos blocos PCM, mas o pico máximo foi baixo (%.1f%%) e ainda não há callback do reconhecedor. Isso não prova se houve fala; conferir a tentativa e o sinal CAMCORDER.", peak * 100.0) + captureContext;
        }
        if (appOpenReported && postOpenFailure && !postOpenFinal && !postOpenAction && !accessibilityRequested) {
            return "o fluxo de abertura do app foi registrado. Depois da abertura, CAMCORDER/ASR teve falha sem resultado final utilizável; não há pedido pós-abertura confirmado para Acessibilidade. A falha observável desta fase é anterior ao roteamento, portanto não atribua a ausência de ação à Acessibilidade. Confira os IDs de sessão/tentativa, fase e origem do encerramento abaixo." + captureContext;
        }
        if (partialResult && !finalResult && !webCallbackSucceeded && !accessibilityRequested
                && (emptyFinal || noMatch || webCallbackFailed)) {
            return "CAMCORDER entregou PCM e o ASR enviou um ou mais resultados parciais, mas não há resultado final utilizável; o diário também registra final vazio/no-match ou callback sem transcrição. A falha observável está na finalização/entrega do texto ASR, antes da interpretação e do roteamento. Parciais não foram tratados como comando final." + captureContext;
        }
        if ((emptyFinal || noMatch || webCallbackFailed) && !finalResult
                && !webCallbackSucceeded && !conversationHandled && !accessibilityRequested) {
            return "há evidência de falha sem transcrição final utilizável (final vazio/no-match/callback sem transcrição); não há confirmação de texto encaminhado à interpretação. A primeira etapa a investigar é a finalização do ASR." + captureContext;
        }
        if (!asrCallback) {
            return "há blocos PCM chegando, porém nenhum callback parcial/final/erro do reconhecedor foi registrado nesta janela; investigar a ligação do PCM ao ASR offline." + captureContext;
        }
        if (finalResult && !bridgeFinalDelivered && !webFinalReceived && !conversationHandled) {
            return "o ASR produziu resultado final, mas não há confirmação de entrega desse resultado à ponte; níveis/parciais recebidos não contam como entrega do resultado final.";
        }
        if (bridgeFinalDelivered && !webFinalReceived && !conversationHandled) {
            return "o resultado final chegou à ponte nativa, mas a WebView não confirmou recebimento do evento final; investigar Activity e listener JS.";
        }
        if ((webFinalReceived || finalResult) && !webCallbackSucceeded && !conversationHandled && !accessibilityRequested) {
            return "a interface recebeu evento/resultado, mas não há confirmação positiva de callback nem entrada na conversa; conferir os códigos do callback antes de atribuir a falha ao roteamento.";
        }
        if ((webCallbackSucceeded || conversationHandled) && !accessibilityRequested && !actionFinished) {
            boolean onlyPartialRecovery = containsCode(events, "pedido_abertura_recuperado")
                    || containsCode(events, "confirmacao_recuperada_parcial")
                    || containsCode(events, "comando_midia_recuperado_parcial");
            if (onlyPartialRecovery && !finalResult) {
                return "há callback de recuperação de parcial allowlisted, mas isso não prova resultado ASR final nem ação concluída. Verifique separadamente se a abertura foi aceita e se houve um resultado final na fase seguinte; não classifique a falta de Acessibilidade como falha de roteamento sem um pedido final correspondente.";
            }
            return "há confirmação positiva de resultado no callback/conversa, mas não há etapa de Acessibilidade; verifique primeiro a fase e a categoria da intenção. A ausência de etapa não prova roteamento incorreto se a intenção não exigia Acessibilidade.";
        }
        boolean partialRecoveryOnly = !finalResult && (containsCode(events, "pedido_abertura_recuperado")
                || containsCode(events, "confirmacao_recuperada_parcial")
                || containsCode(events, "comando_midia_recuperado_parcial"));
        if (accessibilityRequested && partialRecoveryOnly && (emptyFinal || noMatch || webCallbackFailed)) {
            if (actionFailed) {
                return "o ASR não registrou resultado final utilizável (final vazio/no-match); um parcial recuperável foi aceito como rota limitada e há confirmação independente de que um pedido chegou à Acessibilidade. A ação falhou depois desse encaminhamento, conforme os eventos; isso não converte o parcial em final ASR nem prova seleção/reprodução. Investigue separadamente a recuperação allowlisted e a árvore/ação acessível.";
            }
            return "o ASR não registrou resultado final utilizável (final vazio/no-match); um parcial recuperável foi aceito como rota limitada e há confirmação independente de que um pedido chegou à Acessibilidade. Isso localiza o avanço do fluxo, mas não converte o parcial em final ASR nem prova ação concluída. Verifique os eventos da busca e do resultado separadamente.";
        }
        if (accessibilityRequested && !actionFinished) {
            return "o pedido chegou à Acessibilidade, mas não há resultado final registrado; investigar espera, foco do app ou término da ação.";
        }
        if (containsCode(events, "selecao_nao_confirmada_busca_visivel")
                || containsCode(events, "lista_nao_confirmada_sem_clique")) {
            return "a busca foi enviada, mas a interface continuou exibindo teclado/sugestões de busca; a falha observável está na passagem da entrada da busca para a lista de resultados/candidato, não na validação do app nem na reprodução. Nenhuma seleção nem reprodução foi declarada.";
        }
        if (actionFailed) {
            return "a falha observável ocorreu depois do encaminhamento, na validação do app/alvo ou na execução da ação; os eventos abaixo mostram a evidência específica, sem inferir que a reprodução começou.";
        }
        if (containsCodePrefix(events, "resultados_visiveis_") && !containsCode(events, "toque_aceito")) {
            return "a tela foi lida, mas não houve toque aceito; verificar quantidade/identificação do resultado. Nenhum toque cego foi tentado.";
        }
        if (actionFinished) return "há conclusão da etapa de ação registrada; conferir os códigos finais para ver se o controle confirmou sucesso ou falha.";
        if (!captureStarted) {
            return "há sinal PCM e callbacks registrados, mas o marcador de início CAMCORDER não está nesta janela; o diário pode ter começado depois da tentativa. Use os timestamps e códigos abaixo, sem concluir que a captura não ocorreu.";
        }
        return "a trilha chegou ao ASR, mas ainda não contém marcadores suficientes para localizar uma única causa; os eventos abaixo delimitam a próxima etapa.";
    }

    private static boolean contains(JSONArray events, String stage, String code) {
        for (int i = 0; i < events.length(); i++) {
            JSONObject event = events.optJSONObject(i);
            if (event != null && stage.equals(event.optString("stage")) && code.equals(event.optString("code"))) return true;
        }
        return false;
    }

    private static boolean containsPhaseCode(JSONArray events, String phase, String code) {
        for (int i = 0; i < events.length(); i++) {
            JSONObject event = events.optJSONObject(i);
            if (event != null && phase.equals(event.optString("phase"))
                    && code.equals(event.optString("code"))) return true;
        }
        return false;
    }

    private static boolean containsStage(JSONArray events, String stage) {
        for (int i = 0; i < events.length(); i++) {
            JSONObject event = events.optJSONObject(i);
            if (event != null && stage.equals(event.optString("stage"))) return true;
        }
        return false;
    }

    private static boolean containsStageCodePrefix(JSONArray events, String stage, String prefix) {
        for (int i = 0; i < events.length(); i++) {
            JSONObject event = events.optJSONObject(i);
            if (event != null && stage.equals(event.optString("stage"))
                    && event.optString("code", "").startsWith(prefix)) return true;
        }
        return false;
    }

    private static boolean containsCode(JSONArray events, String code) {
        for (int i = 0; i < events.length(); i++) {
            JSONObject event = events.optJSONObject(i);
            if (event != null && code.equals(event.optString("code"))) return true;
        }
        return false;
    }

    private static boolean containsCodePrefix(JSONArray events, String prefix) {
        for (int i = 0; i < events.length(); i++) {
            JSONObject event = events.optJSONObject(i);
            if (event != null && event.optString("code", "").startsWith(prefix)) return true;
        }
        return false;
    }

    private static boolean accessibilityEnabled(Context context) {
        AccessibilityManager manager = (AccessibilityManager) context.getSystemService(Context.ACCESSIBILITY_SERVICE);
        if (manager == null) return false;
        ComponentName expected = new ComponentName(context, JarvisAccessibilityService.class);
        for (AccessibilityServiceInfo info : manager.getEnabledAccessibilityServiceList(AccessibilityServiceInfo.FEEDBACK_ALL_MASK)) {
            if (info.getResolveInfo() == null || info.getResolveInfo().serviceInfo == null) continue;
            ComponentName actual = new ComponentName(info.getResolveInfo().serviceInfo.packageName,
                    info.getResolveInfo().serviceInfo.name);
            if (expected.equals(actual)) return true;
        }
        return false;
    }

    private static String safeCode(String value) {
        if (value == null || !value.matches("[a-z0-9_-]{1,48}")) return "origem_nao_classificada";
        return value;
    }

    private static String safe(String value) {
        if (value == null) return "";
        String clean = value.replaceAll("[\\r\\n\\t\\p{Cntrl}]", " ").replaceAll("\\s+", " ").trim();
        // Redact common credential-like values defensively. Detailed transcript/title
        // text is written only by the explicit diagnostic capture methods above.
        clean = clean.replaceAll("(?i)(bearer\\s+)[a-z0-9._~+/-]+=*", "$1[REDACTED]")
                .replaceAll("(?i)(api[_ -]?key|access[_ -]?token|refresh[_ -]?token|password|senha|otp|mfa)(\\s*[:=]\\s*)[^ ,;]+", "$1$2[REDACTED]");
        return clean.length() > MAX_EVENT_TEXT ? clean.substring(0, MAX_EVENT_TEXT) : clean;
    }

    private static String timestamp(long millis) {
        SimpleDateFormat format = new SimpleDateFormat("yyyy-MM-dd HH:mm:ss.SSS 'UTC'", Locale.ROOT);
        format.setTimeZone(TimeZone.getTimeZone("UTC"));
        return format.format(new Date(millis));
    }
}
