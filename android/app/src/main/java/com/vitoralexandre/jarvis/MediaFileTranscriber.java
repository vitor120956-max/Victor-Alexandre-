package com.vitoralexandre.jarvis;

import android.content.ContentResolver;
import android.content.Context;
import android.database.Cursor;
import android.media.AudioFormat;
import android.media.MediaCodec;
import android.media.MediaExtractor;
import android.media.MediaFormat;
import android.net.Uri;
import android.os.Handler;
import android.os.Looper;
import android.os.ParcelFileDescriptor;
import android.provider.OpenableColumns;
import android.speech.RecognitionListener;
import android.speech.RecognizerIntent;
import android.speech.SpeechRecognizer;

import org.json.JSONException;
import org.json.JSONObject;

import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.io.OutputStream;
import java.nio.ByteBuffer;
import java.nio.ByteOrder;
import java.util.ArrayList;
import java.util.Locale;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;

/** Transcribes a user-selected audio/video file locally, without saving decoded audio. */
final class MediaFileTranscriber {
    interface Listener { void onEvent(JSONObject event); }

    private static final int TARGET_RATE = 16_000;
    private static final int MAX_SECONDS = 180;
    private static final long MAX_FILE_BYTES = 120L * 1024L * 1024L;
    private static final int SEGMENT_SECONDS = 20;
    private static final String EXTRA_AUDIO_SOURCE = "android.speech.extra.AUDIO_SOURCE";
    private static final String EXTRA_AUDIO_SOURCE_CHANNEL_COUNT = "android.speech.extra.AUDIO_SOURCE_CHANNEL_COUNT";
    private static final String EXTRA_AUDIO_SOURCE_ENCODING = "android.speech.extra.AUDIO_SOURCE_ENCODING";
    private static final String EXTRA_AUDIO_SOURCE_SAMPLING_RATE = "android.speech.extra.AUDIO_SOURCE_SAMPLING_RATE";
    private static final String EXTRA_PREFER_OFFLINE = "android.speech.extra.PREFER_OFFLINE";

    private final Context context;
    private final Listener listener;
    private final Handler main = new Handler(Looper.getMainLooper());
    private final ExecutorService decoder = Executors.newSingleThreadExecutor(runnable -> {
        Thread thread = new Thread(runnable, "jarvis-media-transcription");
        thread.setDaemon(true);
        return thread;
    });
    private volatile boolean active;
    private String fileName = "gravação";
    private byte[] pcm16Mono;
    private int nextOffsetBytes;
    private final StringBuilder transcript = new StringBuilder();
    private SpeechRecognizer recognizer;
    private ParcelFileDescriptor pipeRead;
    private ParcelFileDescriptor pipeWrite;

    MediaFileTranscriber(Context context, Listener listener) {
        this.context = context.getApplicationContext();
        this.listener = listener;
    }

    void transcribe(Uri uri) {
        if (uri == null || active) return;
        active = true;
        fileName = readDisplayName(uri);
        transcript.setLength(0);
        emit("transcricao-midia-status", "Preparando o áudio de " + fileName + " no aparelho.", null);
        decoder.execute(() -> {
            try {
                byte[] decoded = decodeToPcm16Mono(uri);
                main.post(() -> {
                    if (!active) return;
                    pcm16Mono = decoded;
                    nextOffsetBytes = 0;
                    emit("transcricao-midia-status", "Áudio extraído sem salvar arquivo. Reconhecendo offline em trechos…", null);
                    transcribeNextSegment();
                });
            } catch (Exception error) {
                main.post(() -> fail(error.getMessage() == null ? "Não consegui extrair o áudio deste arquivo." : error.getMessage()));
            }
        });
    }

    void cancel() {
        main.post(() -> finish(false));
    }

    void destroy() {
        active = false;
        decoder.shutdownNow();
        main.post(() -> finish(false));
    }

    private byte[] decodeToPcm16Mono(Uri uri) throws Exception {
        long announcedSize = readSize(uri);
        if (announcedSize > MAX_FILE_BYTES) throw new IOException("O arquivo excede o limite local de 120 MiB.");
        if (!SpeechRecognizer.isOnDeviceRecognitionAvailable(context)) {
            throw new IOException("O Android não oferece reconhecimento de fala offline neste aparelho.");
        }

        MediaExtractor extractor = new MediaExtractor();
        MediaCodec codec = null;
        ByteArrayOutputStream monoPcm = new ByteArrayOutputStream();
        try {
            extractor.setDataSource(context, uri, null);
            int audioTrack = -1;
            MediaFormat inputFormat = null;
            for (int index = 0; index < extractor.getTrackCount(); index++) {
                MediaFormat candidate = extractor.getTrackFormat(index);
                String mime = candidate.getString(MediaFormat.KEY_MIME);
                if (mime != null && mime.startsWith("audio/")) {
                    audioTrack = index;
                    inputFormat = candidate;
                    break;
                }
            }
            if (audioTrack < 0 || inputFormat == null) throw new IOException("Este MP4 não contém uma faixa de áudio reconhecível.");
            if (inputFormat.containsKey(MediaFormat.KEY_DURATION)
                    && inputFormat.getLong(MediaFormat.KEY_DURATION) > MAX_SECONDS * 1_000_000L) {
                throw new IOException("Por segurança, a transcrição local aceita até 3 minutos por arquivo.");
            }

            extractor.selectTrack(audioTrack);
            String mime = inputFormat.getString(MediaFormat.KEY_MIME);
            codec = MediaCodec.createDecoderByType(mime);
            codec.configure(inputFormat, null, null, 0);
            codec.start();

            MediaCodec.BufferInfo info = new MediaCodec.BufferInfo();
            boolean inputEnded = false;
            boolean outputEnded = false;
            int sampleRate = inputFormat.containsKey(MediaFormat.KEY_SAMPLE_RATE)
                    ? inputFormat.getInteger(MediaFormat.KEY_SAMPLE_RATE) : 0;
            int channels = inputFormat.containsKey(MediaFormat.KEY_CHANNEL_COUNT)
                    ? inputFormat.getInteger(MediaFormat.KEY_CHANNEL_COUNT) : 0;
            long lastProgressAt = android.os.SystemClock.elapsedRealtime();

            while (!outputEnded) {
                if (!inputEnded) {
                    int inputIndex = codec.dequeueInputBuffer(10_000);
                    if (inputIndex >= 0) {
                        ByteBuffer inputBuffer = codec.getInputBuffer(inputIndex);
                        if (inputBuffer == null) throw new IOException("O decodificador não disponibilizou um buffer de entrada.");
                        inputBuffer.clear();
                        int size = extractor.readSampleData(inputBuffer, 0);
                        if (size < 0) {
                            codec.queueInputBuffer(inputIndex, 0, 0, 0, MediaCodec.BUFFER_FLAG_END_OF_STREAM);
                            inputEnded = true;
                        } else {
                            long time = extractor.getSampleTime();
                            codec.queueInputBuffer(inputIndex, 0, size, Math.max(0, time), 0);
                            extractor.advance();
                        }
                    }
                }

                int outputIndex = codec.dequeueOutputBuffer(info, 10_000);
                if (outputIndex == MediaCodec.INFO_OUTPUT_FORMAT_CHANGED) {
                    MediaFormat outputFormat = codec.getOutputFormat();
                    if (outputFormat.containsKey(MediaFormat.KEY_SAMPLE_RATE)) sampleRate = outputFormat.getInteger(MediaFormat.KEY_SAMPLE_RATE);
                    if (outputFormat.containsKey(MediaFormat.KEY_CHANNEL_COUNT)) channels = outputFormat.getInteger(MediaFormat.KEY_CHANNEL_COUNT);
                    int encoding = outputFormat.containsKey(MediaFormat.KEY_PCM_ENCODING)
                            ? outputFormat.getInteger(MediaFormat.KEY_PCM_ENCODING) : AudioFormat.ENCODING_PCM_16BIT;
                    if (encoding != AudioFormat.ENCODING_PCM_16BIT) throw new IOException("O decodificador retornou áudio PCM incompatível com o reconhecedor local.");
                    if (sampleRate <= 0 || channels <= 0 || channels > 8) throw new IOException("O formato da faixa de áudio não é compatível.");
                } else if (outputIndex >= 0) {
                    ByteBuffer output = codec.getOutputBuffer(outputIndex);
                    if (output != null && info.size > 0) {
                        output.position(info.offset);
                        output.limit(info.offset + info.size);
                        appendDownmixedPcm16(monoPcm, output.slice().order(ByteOrder.LITTLE_ENDIAN), channels);
                        lastProgressAt = android.os.SystemClock.elapsedRealtime();
                        if (monoPcm.size() > 32L * 1024L * 1024L) throw new IOException("O áudio decodificado excede o limite de memória de 32 MiB.");
                    }
                    outputEnded = (info.flags & MediaCodec.BUFFER_FLAG_END_OF_STREAM) != 0;
                    codec.releaseOutputBuffer(outputIndex, false);
                }
                if (android.os.SystemClock.elapsedRealtime() - lastProgressAt > 30_000L) {
                    throw new IOException("O decodificador de áudio ficou sem progresso por 30 segundos.");
                }
            }
            if (sampleRate <= 0 || channels <= 0 || monoPcm.size() == 0) throw new IOException("A faixa de áudio veio vazia ou sem formato PCM válido.");
            if ((long) monoPcm.size() / 2 > (long) sampleRate * MAX_SECONDS) {
                throw new IOException("Por segurança, a transcrição local aceita até 3 minutos por arquivo.");
            }
            return resampleTo16k(monoPcm.toByteArray(), sampleRate);
        } finally {
            try { extractor.release(); } catch (RuntimeException ignored) { }
            if (codec != null) {
                try { codec.stop(); } catch (RuntimeException ignored) { }
                try { codec.release(); } catch (RuntimeException ignored) { }
            }
            monoPcm.reset();
        }
    }

    private static void appendDownmixedPcm16(ByteArrayOutputStream target, ByteBuffer source, int channels) throws IOException {
        if (channels <= 0) throw new IOException("O decodificador ainda não informou os canais de áudio.");
        int frameBytes = channels * 2;
        int frames = source.remaining() / frameBytes;
        for (int frame = 0; frame < frames; frame++) {
            int sum = 0;
            for (int channel = 0; channel < channels; channel++) sum += source.getShort();
            short mono = (short) Math.max(Short.MIN_VALUE, Math.min(Short.MAX_VALUE, sum / channels));
            target.write(mono & 0xff);
            target.write((mono >>> 8) & 0xff);
        }
    }

    private static byte[] resampleTo16k(byte[] source, int sourceRate) throws IOException {
        if (sourceRate == TARGET_RATE) return source;
        if (sourceRate < 8_000 || sourceRate > 192_000) throw new IOException("A taxa de amostragem da faixa não é compatível.");
        int sourceFrames = source.length / 2;
        int outputFrames = (int) (((long) sourceFrames * TARGET_RATE) / sourceRate);
        if (outputFrames <= 0) throw new IOException("A faixa de áudio é curta demais para transcrever.");
        ByteArrayOutputStream output = new ByteArrayOutputStream(outputFrames * 2);
        ByteBuffer input = ByteBuffer.wrap(source).order(ByteOrder.LITTLE_ENDIAN);
        for (int out = 0; out < outputFrames; out++) {
            double position = (double) out * sourceRate / TARGET_RATE;
            int first = Math.min((int) position, sourceFrames - 1);
            int second = Math.min(first + 1, sourceFrames - 1);
            double fraction = position - first;
            short a = input.getShort(first * 2);
            short b = input.getShort(second * 2);
            int sample = (int) Math.round(a + (b - a) * fraction);
            output.write(sample & 0xff);
            output.write((sample >>> 8) & 0xff);
        }
        return output.toByteArray();
    }

    private void transcribeNextSegment() {
        if (!active || pcm16Mono == null) return;
        if (nextOffsetBytes >= pcm16Mono.length) {
            if (transcript.length() == 0) fail("O reconhecedor offline não encontrou fala clara neste arquivo.");
            else {
                JSONObject event = new JSONObject();
                put(event, "tipo", "transcricao-midia");
                put(event, "arquivo", fileName);
                put(event, "texto", transcript.toString().trim());
                emit(event);
                finish(false);
            }
            return;
        }
        int segmentBytes = SEGMENT_SECONDS * TARGET_RATE * 2;
        int end = Math.min(pcm16Mono.length, nextOffsetBytes + segmentBytes);
        byte[] segment = new byte[end - nextOffsetBytes];
        System.arraycopy(pcm16Mono, nextOffsetBytes, segment, 0, segment.length);
        nextOffsetBytes = end;
        int segmentNumber = (nextOffsetBytes + segmentBytes - 1) / segmentBytes;
        int segmentCount = (pcm16Mono.length + segmentBytes - 1) / segmentBytes;
        emit("transcricao-midia-status", "Reconhecendo trecho " + segmentNumber + " de " + segmentCount + " offline…", null);
        try {
            ParcelFileDescriptor[] pipe = ParcelFileDescriptor.createPipe();
            pipeRead = pipe[0];
            pipeWrite = pipe[1];
            recognizer = SpeechRecognizer.createOnDeviceSpeechRecognizer(context);
            recognizer.setRecognitionListener(new RecognitionListener() {
                @Override public void onReadyForSpeech(android.os.Bundle params) { }
                @Override public void onBeginningOfSpeech() { }
                @Override public void onRmsChanged(float rmsdB) { }
                @Override public void onBufferReceived(byte[] buffer) { }
                @Override public void onEndOfSpeech() { }
                @Override public void onPartialResults(android.os.Bundle partialResults) { }
                @Override public void onEvent(int eventType, android.os.Bundle params) { }
                @Override public void onResults(android.os.Bundle results) {
                    ArrayList<String> found = results == null ? null : results.getStringArrayList(SpeechRecognizer.RESULTS_RECOGNITION);
                    if (found != null && !found.isEmpty() && found.get(0) != null && !found.get(0).trim().isEmpty()) {
                        if (transcript.length() > 0) transcript.append(' ');
                        transcript.append(found.get(0).trim());
                    }
                    closeRecognitionSegment();
                    main.postDelayed(MediaFileTranscriber.this::transcribeNextSegment, 120L);
                }
                @Override public void onError(int error) {
                    closeRecognitionSegment();
                    if (error == SpeechRecognizer.ERROR_NO_MATCH || error == SpeechRecognizer.ERROR_SPEECH_TIMEOUT) {
                        main.postDelayed(MediaFileTranscriber.this::transcribeNextSegment, 120L);
                    } else {
                        fail(recognitionError(error));
                    }
                }
            });
            android.content.Intent request = new android.content.Intent(RecognizerIntent.ACTION_RECOGNIZE_SPEECH);
            request.putExtra(RecognizerIntent.EXTRA_LANGUAGE_MODEL, RecognizerIntent.LANGUAGE_MODEL_FREE_FORM);
            request.putExtra(RecognizerIntent.EXTRA_LANGUAGE, "pt-BR");
            request.putExtra(RecognizerIntent.EXTRA_PARTIAL_RESULTS, false);
            request.putExtra(RecognizerIntent.EXTRA_MAX_RESULTS, 1);
            request.putExtra(EXTRA_PREFER_OFFLINE, true);
            request.putExtra(EXTRA_AUDIO_SOURCE, pipeRead);
            request.putExtra(EXTRA_AUDIO_SOURCE_CHANNEL_COUNT, 1);
            request.putExtra(EXTRA_AUDIO_SOURCE_ENCODING, AudioFormat.ENCODING_PCM_16BIT);
            request.putExtra(EXTRA_AUDIO_SOURCE_SAMPLING_RATE, TARGET_RATE);
            recognizer.startListening(request);
            ParcelFileDescriptor writeEnd = pipeWrite;
            decoder.execute(() -> writeSegment(writeEnd, segment));
        } catch (Exception error) {
            closeRecognitionSegment();
            fail("Não consegui iniciar o reconhecedor offline para este trecho: " + safeMessage(error));
        }
    }

    private void writeSegment(ParcelFileDescriptor destination, byte[] bytes) {
        if (destination == null) return;
        try (OutputStream output = new ParcelFileDescriptor.AutoCloseOutputStream(destination)) {
            output.write(bytes);
            output.flush();
        } catch (IOException error) {
            main.post(() -> {
                if (active) fail("O fluxo de áudio PCM para o reconhecedor offline foi interrompido.");
            });
        } finally {
            java.util.Arrays.fill(bytes, (byte) 0);
        }
    }

    private void closeRecognitionSegment() {
        SpeechRecognizer currentRecognizer = recognizer;
        recognizer = null;
        if (currentRecognizer != null) {
            try { currentRecognizer.cancel(); } catch (RuntimeException ignored) { }
            try { currentRecognizer.destroy(); } catch (RuntimeException ignored) { }
        }
        closeQuietly(pipeRead);
        closeQuietly(pipeWrite);
        pipeRead = null;
        pipeWrite = null;
    }

    private void fail(String message) {
        if (!active) return;
        emit("transcricao-midia-erro", message, null);
        finish(true);
    }

    private void finish(boolean cancel) {
        active = false;
        closeRecognitionSegment();
        byte[] audio = pcm16Mono;
        pcm16Mono = null;
        if (audio != null) java.util.Arrays.fill(audio, (byte) 0);
        transcript.setLength(0);
        if (cancel) emit("transcricao-midia-status", "Transcrição cancelada.", null);
    }

    private String readDisplayName(Uri uri) {
        try (Cursor cursor = context.getContentResolver().query(uri, new String[]{OpenableColumns.DISPLAY_NAME}, null, null, null)) {
            if (cursor != null && cursor.moveToFirst()) {
                int column = cursor.getColumnIndex(OpenableColumns.DISPLAY_NAME);
                if (column >= 0) {
                    String name = cursor.getString(column);
                    if (name != null && !name.trim().isEmpty()) return name.trim();
                }
            }
        } catch (Exception ignored) { }
        return "gravação";
    }

    private long readSize(Uri uri) {
        ContentResolver resolver = context.getContentResolver();
        try (Cursor cursor = resolver.query(uri, new String[]{OpenableColumns.SIZE}, null, null, null)) {
            if (cursor != null && cursor.moveToFirst()) {
                int column = cursor.getColumnIndex(OpenableColumns.SIZE);
                if (column >= 0 && !cursor.isNull(column)) return cursor.getLong(column);
            }
        } catch (Exception ignored) { }
        return -1L;
    }

    private String recognitionError(int code) {
        switch (code) {
            case SpeechRecognizer.ERROR_LANGUAGE_NOT_SUPPORTED:
            case SpeechRecognizer.ERROR_LANGUAGE_UNAVAILABLE:
                return "O modelo offline pt-BR não está disponível no aparelho. Nenhum áudio foi enviado à rede.";
            case SpeechRecognizer.ERROR_INSUFFICIENT_PERMISSIONS:
                return "O Android não autorizou o reconhecedor local.";
            case SpeechRecognizer.ERROR_RECOGNIZER_BUSY:
                return "O reconhecedor offline está ocupado. Feche outra escuta e tente novamente.";
            case SpeechRecognizer.ERROR_NETWORK:
            case SpeechRecognizer.ERROR_SERVER:
                return "O reconhecedor offline falhou; não houve fallback nem envio do áudio à nuvem.";
            case SpeechRecognizer.ERROR_AUDIO:
                return "O reconhecedor offline não conseguiu ler o áudio PCM.";
            default:
                return "Falha do reconhecedor offline (código " + code + "); nenhum áudio foi enviado à rede.";
        }
    }

    private void emit(String type, String message, String ignored) {
        JSONObject event = new JSONObject();
        put(event, "tipo", type);
        if (message != null) put(event, "mensagem", message);
        emit(event);
    }

    private void emit(JSONObject event) {
        if (listener != null) listener.onEvent(event);
    }

    private void put(JSONObject event, String key, Object value) {
        try { event.put(key, value); } catch (JSONException ignored) { }
    }

    private static void closeQuietly(ParcelFileDescriptor descriptor) {
        if (descriptor != null) try { descriptor.close(); } catch (IOException ignored) { }
    }

    private static String safeMessage(Throwable error) {
        String message = error.getMessage();
        return message == null || message.trim().isEmpty() ? error.getClass().getSimpleName() : message;
    }
}
