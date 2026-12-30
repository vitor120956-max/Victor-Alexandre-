package com.vitoralexandre.jarvis;

import android.content.Context;
import android.content.pm.PackageManager;
import android.os.Build;

import java.io.File;
import java.io.FileInputStream;
import java.io.FileOutputStream;
import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.text.SimpleDateFormat;
import java.util.Date;
import java.util.Locale;
import java.util.TimeZone;

/**
 * Guarda o último fechamento inesperado no armazenamento privado do app para que o
 * relatório de diagnóstico mostre a causa real, em vez de depender de logcat externo.
 * Não captura tela, fala nem dados de terceiros: apenas versão, thread, exceção e pilha.
 */
final class JarvisCrashGuard {
    private static final String ARQUIVO = "last-crash.txt";
    private static final int MAX_CARACTERES = 6000;
    private static final int MAX_FRAMES = 14;
    private static Context appContext;
    private static boolean instalado;

    private JarvisCrashGuard() { }

    /** Idempotente: pode ser chamado por Activity e por cada serviço. */
    static void install(Context context) {
        if (context == null) return;
        Context app = context.getApplicationContext();
        if (app != null) appContext = app;
        if (instalado) return;
        instalado = true;
        final Thread.UncaughtExceptionHandler anterior = Thread.getDefaultUncaughtExceptionHandler();
        Thread.setDefaultUncaughtExceptionHandler((thread, erro) -> {
            try {
                registrar(erro, thread);
            } catch (Throwable ignorado) {
                // Nunca esconder o fechamento original por causa do registro.
            }
            if (anterior != null) anterior.uncaughtException(thread, erro);
        });
    }

    private static File arquivo(Context context) {
        File dir = new File(context.getFilesDir(), "voice-diagnostics");
        if (!dir.exists() && !dir.mkdirs()) return null;
        return new File(dir, ARQUIVO);
    }

    private static void registrar(Throwable erro, Thread thread) {
        Context ctx = appContext;
        if (ctx == null || erro == null) return;
        File destino = arquivo(ctx);
        if (destino == null) return;

        StringBuilder texto = new StringBuilder();
        texto.append("Fechamento inesperado em ").append(agora()).append('\n');
        texto.append("App: ").append(versao(ctx)).append(" · Android API ").append(Build.VERSION.SDK_INT).append('\n');
        texto.append("Thread: ").append(thread == null || thread.getName() == null ? "?" : thread.getName()).append('\n');
        texto.append("Exceção: ").append(erro.getClass().getName()).append('\n');
        if (erro.getMessage() != null) texto.append("Mensagem: ").append(limitar(erro.getMessage(), 400)).append('\n');
        int frames = 0;
        for (StackTraceElement frame : erro.getStackTrace()) {
            if (frames++ >= MAX_FRAMES) break;
            texto.append("  em ").append(frame.toString()).append('\n');
        }
        Throwable causa = erro.getCause();
        int nivel = 0;
        while (causa != null && nivel++ < 3) {
            texto.append("Causa: ").append(causa.getClass().getName());
            if (causa.getMessage() != null) texto.append(" — ").append(limitar(causa.getMessage(), 300));
            texto.append('\n');
            causa = causa.getCause();
        }
        String ultimoTipo = erro.getClass().getSimpleName();
        texto.append("Classificação: ").append(classificar(erro)).append(" (").append(ultimoTipo).append(")\n");

        File temporario = new File(destino.getAbsolutePath() + ".tmp");
        try (FileOutputStream saida = new FileOutputStream(temporario)) {
            saida.write(texto.toString().getBytes(StandardCharsets.UTF_8));
        } catch (IOException ignorado) {
            return;
        }
        if (destino.exists() && !destino.delete()) {
            // Mantém o conteúdo novo em arquivo temporário; a leitura tenta os dois.
        }
        if (!temporario.renameTo(destino)) {
            // Sem permissão de renomear: mantém o temporário como fonte de leitura.
        }
    }

    private static String classificar(Throwable erro) {
        if (erro instanceof OutOfMemoryError) return "memória insuficiente ao ler a árvore ou o áudio";
        if (erro instanceof StackOverflowError) return "recursão profunda na varredura de nós";
        if (erro instanceof NullPointerException) return "referência nula (nó acessível reciclado ou janela fechada)";
        if (erro instanceof IllegalStateException) return "estado inválido do serviço ou da árvore de Acessibilidade";
        if (erro instanceof SecurityException) return "permissão negada em tempo de execução";
        if (erro instanceof java.util.concurrent.RejectedExecutionException) return "execução recusada após encerramento";
        return "exceção não mapeada";
    }

    /** Último fechamento registrado, ou vazio se não houver. */
    static String ultimoFechamento(Context context) {
        if (context == null) return "";
        File destino = arquivo(context);
        if (destino == null) return "";
        File temporario = new File(destino.getAbsolutePath() + ".tmp");
        String conteudo = ler(temporario);
        if (conteudo.isEmpty()) conteudo = ler(destino);
        return limitar(conteudo, MAX_CARACTERES);
    }

    static boolean houveFechamento(Context context) {
        return !ultimoFechamento(context).isEmpty();
    }

    static void limpar(Context context) {
        if (context == null) return;
        File destino = arquivo(context);
        if (destino == null) return;
        new File(destino.getAbsolutePath() + ".tmp").delete();
        destino.delete();
    }

    private static String ler(File arquivo) {
        if (arquivo == null || !arquivo.isFile() || arquivo.length() <= 0L) return "";
        try (FileInputStream entrada = new FileInputStream(arquivo)) {
            byte[] dados = new byte[(int) Math.min(arquivo.length(), MAX_CARACTERES * 4L)];
            int lidos = entrada.read(dados);
            if (lidos <= 0) return "";
            return new String(dados, 0, lidos, StandardCharsets.UTF_8).trim();
        } catch (IOException ignorado) {
            return "";
        }
    }

    private static String versao(Context context) {
        try {
            String nome = context.getPackageManager().getPackageInfo(context.getPackageName(), 0).versionName;
            return nome == null ? "desconhecida" : nome;
        } catch (PackageManager.NameNotFoundException ignorado) {
            return "desconhecida";
        }
    }

    private static String agora() {
        SimpleDateFormat formato = new SimpleDateFormat("yyyy-MM-dd HH:mm:ss.SSS 'UTC'", Locale.ROOT);
        formato.setTimeZone(TimeZone.getTimeZone("UTC"));
        return formato.format(new Date());
    }

    private static String limitar(String texto, int maximo) {
        if (texto == null) return "";
        String limpo = texto.replace('\u0000', ' ').trim();
        return limpo.length() <= maximo ? limpo : limpo.substring(0, maximo) + "…";
    }
}
