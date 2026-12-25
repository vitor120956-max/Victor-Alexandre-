package com.vitoralexandre.jarvis;

import android.media.MediaExtractor;
import android.media.MediaFormat;
import android.media.MediaMuxer;
import android.util.Log;

import org.json.JSONObject;

import java.io.File;
import java.nio.ByteBuffer;
import java.util.ArrayList;
import java.util.List;

/** Remux MP4-compatible media on Android, where no desktop FFmpeg executable exists. */
public final class NativeVideoSplitter {
    private static final String TAG = "JarvisVideoSplit";
    private static final long MIN_SEGMENT_US = 500_000L;
    private static final int MAX_SAMPLE_BYTES = 32 * 1024 * 1024;

    private NativeVideoSplitter() {}

    /** Returns duration and a nearby video sync-frame boundary, without writing files. */
    public static String inspectVideo(String inputPath) throws Exception {
        MediaInfo info = inspect(inputPath);
        JSONObject result = new JSONObject();
        result.put("duration_us", info.durationUs);
        result.put("cut_us", info.cutUs);
        result.put("duration_seconds", info.durationUs / 1_000_000.0);
        result.put("cut_seconds", info.cutUs / 1_000_000.0);
        return result.toString();
    }

    /** Writes two MP4 containers, preserving the source. Output files must not exist. */
    public static String splitVideo(String inputPath, String firstPath, String secondPath) throws Exception {
        File input = new File(inputPath);
        File first = new File(firstPath);
        File second = new File(secondPath);
        if (!input.isFile()) throw new IllegalArgumentException("O vídeo local não existe.");
        if (first.exists() || second.exists()) throw new IllegalArgumentException("Uma das saídas já existe; nada foi sobrescrito.");
        MediaInfo info = inspect(inputPath);
        boolean firstCreated = false;
        boolean secondCreated = false;
        try {
            copySegment(inputPath, firstPath, 0L, info.cutUs);
            firstCreated = true;
            copySegment(inputPath, secondPath, info.cutUs, info.durationUs + 1L);
            secondCreated = true;
            JSONObject result = new JSONObject();
            result.put("duration_us", info.durationUs);
            result.put("cut_us", info.cutUs);
            result.put("first_bytes", first.length());
            result.put("second_bytes", second.length());
            return result.toString();
        } catch (Exception error) {
            if (firstCreated || first.exists()) first.delete();
            if (secondCreated || second.exists()) second.delete();
            throw error;
        }
    }

    private static MediaInfo inspect(String inputPath) throws Exception {
        MediaExtractor extractor = new MediaExtractor();
        try {
            extractor.setDataSource(inputPath);
            int videoTrack = -1;
            long durationUs = 0L;
            for (int i = 0; i < extractor.getTrackCount(); i++) {
                MediaFormat format = extractor.getTrackFormat(i);
                String mime = format.getString(MediaFormat.KEY_MIME);
                if (mime != null && mime.startsWith("video/")) {
                    videoTrack = i;
                    if (format.containsKey(MediaFormat.KEY_DURATION)) {
                        durationUs = Math.max(durationUs, format.getLong(MediaFormat.KEY_DURATION));
                    }
                }
            }
            if (videoTrack < 0) throw new IllegalArgumentException("Não encontrei faixa de vídeo compatível no arquivo.");
            if (durationUs <= 0) throw new IllegalArgumentException("O Android não informou a duração deste vídeo.");
            extractor.selectTrack(videoTrack);
            long midpoint = durationUs / 2;
            long before = -1L;
            long after = -1L;
            while (true) {
                int track = extractor.getSampleTrackIndex();
                if (track < 0) break;
                long time = extractor.getSampleTime();
                int flags = extractor.getSampleFlags();
                if (time >= 0 && (flags & MediaExtractor.SAMPLE_FLAG_SYNC) != 0) {
                    if (time <= midpoint) before = time;
                    if (time >= midpoint) { after = time; break; }
                }
                if (!extractor.advance()) break;
            }
            long cutUs;
            if (before < 0) cutUs = after;
            else if (after < 0) cutUs = before;
            else cutUs = midpoint - before <= after - midpoint ? before : after;
            if (cutUs < MIN_SEGMENT_US || durationUs - cutUs < MIN_SEGMENT_US) {
                throw new IllegalArgumentException("Não há um ponto de quadro-chave adequado perto do meio; use um vídeo mais longo ou recodificado.");
            }
            return new MediaInfo(durationUs, cutUs);
        } finally {
            extractor.release();
        }
    }

    private static void copySegment(String inputPath, String outputPath, long startUs, long endUs) throws Exception {
        MediaExtractor extractor = new MediaExtractor();
        MediaMuxer muxer = null;
        boolean muxerStarted = false;
        try {
            extractor.setDataSource(inputPath);
            int[] outputTracks = new int[extractor.getTrackCount()];
            java.util.Arrays.fill(outputTracks, -1);
            boolean hasVideo = false;
            for (int i = 0; i < extractor.getTrackCount(); i++) {
                MediaFormat format = extractor.getTrackFormat(i);
                String mime = format.getString(MediaFormat.KEY_MIME);
                if (mime == null || !(mime.startsWith("video/") || mime.startsWith("audio/"))) continue;
                try {
                    outputTracks[i] = i; // Remapped below after adding supported tracks.
                    extractor.selectTrack(i);
                    hasVideo |= mime.startsWith("video/");
                } catch (RuntimeException unsupportedTrack) {
                    outputTracks[i] = -1;
                    Log.w(TAG, "Skipping unsupported media track " + mime, unsupportedTrack);
                }
            }
            if (!hasVideo) throw new IllegalArgumentException("O Android não conseguiu abrir uma faixa de vídeo para MP4.");
            muxer = new MediaMuxer(outputPath, MediaMuxer.OutputFormat.MUXER_OUTPUT_MPEG_4);
            int outputCount = 0;
            for (int i = 0; i < extractor.getTrackCount(); i++) {
                if (outputTracks[i] < 0) continue;
                try {
                    outputTracks[i] = muxer.addTrack(extractor.getTrackFormat(i));
                    outputCount++;
                } catch (RuntimeException unsupportedTrack) {
                    outputTracks[i] = -1;
                    Log.w(TAG, "Skipping track not supported by MP4 muxer", unsupportedTrack);
                }
            }
            if (outputCount == 0) throw new IllegalArgumentException("Não há faixas que o Android consiga gravar em MP4.");
            muxer.start();
            muxerStarted = true;
            ByteBuffer buffer = ByteBuffer.allocateDirect(4 * 1024 * 1024);
            android.media.MediaCodec.BufferInfo sampleInfo = new android.media.MediaCodec.BufferInfo();
            boolean wroteVideo = false;
            while (true) {
                int inputTrack = extractor.getSampleTrackIndex();
                if (inputTrack < 0) break;
                long timeUs = extractor.getSampleTime();
                if (timeUs >= endUs) break;
                if (timeUs >= startUs && outputTracks[inputTrack] >= 0) {
                    long sampleSize = extractor.getSampleSize();
                    if (sampleSize > MAX_SAMPLE_BYTES) throw new IllegalArgumentException("Uma amostra do vídeo excede o limite seguro de 32 MiB.");
                    if (sampleSize > buffer.capacity()) buffer = ByteBuffer.allocateDirect((int) sampleSize);
                    buffer.clear();
                    int size = extractor.readSampleData(buffer, 0);
                    if (size < 0) throw new IllegalArgumentException("Não consegui ler uma amostra do vídeo.");
                    sampleInfo.set(0, size, Math.max(0L, timeUs - startUs), extractor.getSampleFlags());
                    muxer.writeSampleData(outputTracks[inputTrack], buffer, sampleInfo);
                    String mime = extractor.getTrackFormat(inputTrack).getString(MediaFormat.KEY_MIME);
                    if (mime != null && mime.startsWith("video/")) wroteVideo = true;
                }
                if (!extractor.advance()) break;
            }
            if (!wroteVideo) throw new IllegalArgumentException("Uma das partes ficou sem quadros de vídeo.");
        } finally {
            if (muxer != null) {
                if (muxerStarted) {
                    try { muxer.stop(); } catch (RuntimeException error) { Log.w(TAG, "Muxer stop", error); }
                }
                muxer.release();
            }
            extractor.release();
        }
    }

    private static final class MediaInfo {
        final long durationUs;
        final long cutUs;
        MediaInfo(long durationUs, long cutUs) { this.durationUs = durationUs; this.cutUs = cutUs; }
    }
}
