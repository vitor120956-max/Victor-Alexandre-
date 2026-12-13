package com.vitoralexandre.jarvis;

import android.app.Activity;
import android.app.AlertDialog;
import android.content.Context;
import android.content.Intent;
import android.content.SharedPreferences;
import android.content.pm.PackageInfo;
import android.content.pm.PackageManager;
import android.content.pm.Signature;
import android.net.Uri;
import android.os.Build;
import android.provider.Settings;
import android.util.Log;
import android.widget.Toast;

import androidx.core.content.FileProvider;

import org.json.JSONObject;

import java.io.BufferedInputStream;
import java.io.BufferedOutputStream;
import java.io.ByteArrayOutputStream;
import java.io.File;
import java.io.FileInputStream;
import java.io.FileOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.lang.ref.WeakReference;
import java.net.URL;
import java.security.MessageDigest;
import java.util.HashSet;
import java.util.Locale;
import java.util.Set;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.atomic.AtomicBoolean;

import javax.net.ssl.HttpsURLConnection;

/** Verifica uma release pública e entrega a instalação ao instalador do Android. */
final class AppUpdater {
    private static final String TAG = "JarvisUpdater";
    private static final String ENDPOINT_MANIFESTO =
            "https://github.com/vitor120956-max/Victor-Alexandre-/releases/download/android-latest/android-update.json";
    private static final String URL_BASE_RELEASES =
            "https://github.com/vitor120956-max/Victor-Alexandre-/releases/download/";
    private static final String URL_PAGINA_RELEASES =
            "https://github.com/vitor120956-max/Victor-Alexandre-/releases/tag/";
    private static final String ASSET_APK = "jarvis-android.apk";
    private static final String PREF_PENDENTE = "jarvis-update-pendente";
    private static final long TAMANHO_MAXIMO_MANIFESTO = 256L * 1024L;
    private static final long TAMANHO_MAXIMO_APK = 120L * 1024L * 1024L;
    private static final int TEMPO_CONEXAO_MS = 10_000;
    private static final int TEMPO_LEITURA_MS = 45_000;

    private static final ExecutorService EXECUTOR = Executors.newSingleThreadExecutor(runnable -> {
        Thread thread = new Thread(runnable, "jarvis-app-update");
        thread.setDaemon(true);
        return thread;
    });
    private static final AtomicBoolean VERIFICANDO = new AtomicBoolean(false);

    private AppUpdater() {}

    static void verificarAoAbrir(Activity activity) {
        if (activity == null || activity.isFinishing() || !VERIFICANDO.compareAndSet(false, true)) return;
        WeakReference<Activity> referencia = new WeakReference<>(activity);
        Context contexto = activity.getApplicationContext();
        EXECUTOR.execute(() -> {
            try {
                Atualizacao atualizacao = buscarAtualizacao(contexto);
                Activity tela = referencia.get();
                if (atualizacao != null && tela != null && !tela.isFinishing() && !tela.isDestroyed()) {
                    tela.runOnUiThread(() -> mostrarPergunta(tela, atualizacao));
                }
            } catch (Exception erro) {
                // Falha de rede ou ausência de release não deve impedir o app de abrir.
                Log.w(TAG, "Não foi possível consultar atualizações", erro);
            } finally {
                VERIFICANDO.set(false);
            }
        });
    }

    private static Atualizacao buscarAtualizacao(Context contexto) throws Exception {
        byte[] manifestoBytes = requisitarBytes(ENDPOINT_MANIFESTO, TAMANHO_MAXIMO_MANIFESTO);
        JSONObject manifesto = new JSONObject(new String(manifestoBytes, java.nio.charset.StandardCharsets.UTF_8));

        String pacote = manifesto.getString("packageName");
        int codigo = manifesto.getInt("versionCode");
        String nomeVersao = manifesto.getString("versionName");
        String tag = manifesto.getString("releaseTag");
        String sha256 = manifesto.getString("sha256").toLowerCase(Locale.ROOT);

        if (!contexto.getPackageName().equals(pacote)) throw new IOException("O manifesto é de outro pacote.");
        if (codigo <= BuildConfig.VERSION_CODE || codigo <= 0) return null;
        if (!nomeVersao.matches("[0-9]+(?:\\.[0-9]+){1,3}(?:-[A-Za-z0-9.-]+)?")) {
            throw new IOException("O nome da versão não tem o formato esperado.");
        }
        if (!tag.matches("android-v[0-9]+(?:\\.[0-9]+){1,3}(?:-[A-Za-z0-9.-]+)?")
                || !tag.equals("android-v" + nomeVersao)) {
            throw new IOException("A tag da release não corresponde à versão.");
        }
        if (!sha256.matches("[a-f0-9]{64}")) throw new IOException("O SHA-256 informado é inválido.");

        String apkUrl = URL_BASE_RELEASES + tag + "/" + ASSET_APK;
        return new Atualizacao(codigo, nomeVersao, tag, apkUrl, sha256);
    }

    private static byte[] requisitarBytes(String endereco, long limite) throws Exception {
        URL url = new URL(endereco);
        if (!"https".equalsIgnoreCase(url.getProtocol()) || !hostGitHubPermitido(url.getHost())) {
            throw new IOException("Origem de atualização não permitida.");
        }
        HttpsURLConnection conexao = (HttpsURLConnection) url.openConnection();
        conexao.setRequestMethod("GET");
        conexao.setConnectTimeout(TEMPO_CONEXAO_MS);
        conexao.setReadTimeout(TEMPO_LEITURA_MS);
        conexao.setInstanceFollowRedirects(true);
        conexao.setRequestProperty("Accept", "application/json");
        conexao.setRequestProperty("Cache-Control", "no-cache");
        conexao.setRequestProperty("Pragma", "no-cache");
        conexao.setRequestProperty("User-Agent", "JARVIS-Android-Updater");
        try {
            int status = conexao.getResponseCode();
            validarURLFinal(conexao);
            if (status != HttpsURLConnection.HTTP_OK) throw new IOException("GitHub respondeu HTTP " + status + ".");
            long anunciado = conexao.getContentLengthLong();
            if (anunciado > limite) throw new IOException("O manifesto de atualização é grande demais.");
            try (InputStream entrada = new BufferedInputStream(conexao.getInputStream());
                 ByteArrayOutputStream saida = new ByteArrayOutputStream()) {
                copiarLimitado(entrada, saida, limite);
                return saida.toByteArray();
            }
        } finally {
            conexao.disconnect();
        }
    }

    private static void mostrarPergunta(Activity activity, Atualizacao atualizacao) {
        if (activity.isFinishing() || activity.isDestroyed()) return;
        new AlertDialog.Builder(activity)
                .setTitle("Atualização do JARVIS disponível")
                .setMessage("Versão instalada: " + BuildConfig.VERSION_NAME + "\n"
                        + "Nova versão: " + atualizacao.nomeVersao + "\n\n"
                        + "Deseja baixar agora? O instalador do Android pedirá confirmação antes de atualizar.")
                .setPositiveButton("Sim, atualizar", (dialog, which) -> baixarEInstalar(activity, atualizacao))
                .setNegativeButton("Agora não", null)
                .show();
    }

    private static void baixarEInstalar(Activity activity, Atualizacao atualizacao) {
        if (activity.isFinishing() || activity.isDestroyed()) return;
        Toast.makeText(activity, "Baixando atualização do JARVIS…", Toast.LENGTH_LONG).show();
        WeakReference<Activity> referencia = new WeakReference<>(activity);
        Context contexto = activity.getApplicationContext();
        EXECUTOR.execute(() -> {
            File apk = null;
            try {
                apk = baixarApk(contexto, atualizacao);
                conferirApk(contexto, apk, atualizacao);
                File arquivoPronto = apk;
                Activity tela = referencia.get();
                if (tela != null && !tela.isFinishing() && !tela.isDestroyed()) {
                    tela.runOnUiThread(() -> abrirInstalador(tela, arquivoPronto));
                }
            } catch (AssinaturaDiferenteException erro) {
                if (apk != null) apk.delete();
                Activity tela = referencia.get();
                if (tela != null && !tela.isFinishing() && !tela.isDestroyed()) {
                    tela.runOnUiThread(() -> mostrarMigracaoDaAssinatura(tela, atualizacao));
                }
            } catch (Exception erro) {
                if (apk != null) apk.delete();
                Log.w(TAG, "Falha ao baixar/verificar a atualização", erro);
                Activity tela = referencia.get();
                if (tela != null && !tela.isFinishing() && !tela.isDestroyed()) {
                    tela.runOnUiThread(() -> Toast.makeText(tela,
                            "Não consegui validar a atualização. O JARVIS instalado não foi alterado.",
                            Toast.LENGTH_LONG).show());
                }
            }
        });
    }

    private static File baixarApk(Context contexto, Atualizacao atualizacao) throws Exception {
        URL url = new URL(atualizacao.urlApk);
        if (!"https".equalsIgnoreCase(url.getProtocol()) || !"github.com".equalsIgnoreCase(url.getHost())) {
            throw new IOException("A URL do APK não é uma release HTTPS do GitHub.");
        }
        File pasta = new File(contexto.getFilesDir(), "updates");
        if (!pasta.isDirectory() && !pasta.mkdirs()) throw new IOException("Não consegui preparar a pasta temporária.");
        File parcial = new File(pasta, ASSET_APK + ".part");
        File finalizado = new File(pasta, ASSET_APK);

        HttpsURLConnection conexao = (HttpsURLConnection) url.openConnection();
        conexao.setRequestMethod("GET");
        conexao.setConnectTimeout(TEMPO_CONEXAO_MS);
        conexao.setReadTimeout(TEMPO_LEITURA_MS);
        conexao.setInstanceFollowRedirects(true);
        conexao.setRequestProperty("User-Agent", "JARVIS-Android-Updater");
        try {
            int status = conexao.getResponseCode();
            validarURLFinal(conexao);
            if (status != HttpsURLConnection.HTTP_OK) throw new IOException("O download respondeu HTTP " + status + ".");
            long anunciado = conexao.getContentLengthLong();
            if (anunciado > TAMANHO_MAXIMO_APK) throw new IOException("O tamanho da APK não é aceitável.");
            long copiados;
            try (InputStream entrada = new BufferedInputStream(conexao.getInputStream());
                 FileOutputStream arquivo = new FileOutputStream(parcial);
                 OutputStream saida = new BufferedOutputStream(arquivo)) {
                copiados = copiarLimitado(entrada, saida, TAMANHO_MAXIMO_APK);
                saida.flush();
                arquivo.getFD().sync();
            }
            if (copiados <= 0L || (anunciado > 0L && copiados != anunciado)) {
                throw new IOException("O download da APK ficou incompleto.");
            }
            if (!atualizacao.sha256.equals(sha256(parcial))) throw new IOException("O SHA-256 da APK não confere.");
            if (finalizado.exists() && !finalizado.delete()) throw new IOException("Não consegui substituir a APK temporária.");
            if (!parcial.renameTo(finalizado)) throw new IOException("Não consegui finalizar o arquivo temporário.");
            return finalizado;
        } catch (Exception erro) {
            parcial.delete();
            throw erro;
        } finally {
            conexao.disconnect();
        }
    }

    private static void conferirApk(Context contexto, File apk, Atualizacao atualizacao) throws Exception {
        PackageManager gerente = contexto.getPackageManager();
        PackageManager.PackageInfoFlags flags = PackageManager.PackageInfoFlags.of(PackageManager.GET_SIGNING_CERTIFICATES);
        PackageInfo arquivo = gerente.getPackageArchiveInfo(apk.getAbsolutePath(), flags);
        if (arquivo == null || !contexto.getPackageName().equals(arquivo.packageName)) {
            throw new IOException("A APK baixada não pertence ao JARVIS.");
        }
        if (arquivo.getLongVersionCode() != atualizacao.codigoVersao
                || !atualizacao.nomeVersao.equals(arquivo.versionName)) {
            throw new IOException("A versão da APK não corresponde ao manifesto.");
        }
        PackageInfo instalado = gerente.getPackageInfo(contexto.getPackageName(), flags);
        if (!mesmaAssinatura(instalado, arquivo)) throw new AssinaturaDiferenteException();
    }

    private static boolean mesmaAssinatura(PackageInfo instalado, PackageInfo arquivo) throws Exception {
        if (instalado.signingInfo == null || arquivo.signingInfo == null) return false;
        Signature[] assinaturasInstaladas = instalado.signingInfo.getApkContentsSigners();
        Signature[] assinaturasDoArquivo = arquivo.signingInfo.getApkContentsSigners();
        if (assinaturasInstaladas == null || assinaturasDoArquivo == null
                || assinaturasInstaladas.length == 0 || assinaturasDoArquivo.length == 0) return false;
        Set<String> hashesInstalados = new HashSet<>();
        Set<String> hashesDoArquivo = new HashSet<>();
        for (Signature assinatura : assinaturasInstaladas) hashesInstalados.add(sha256(assinatura.toByteArray()));
        for (Signature assinatura : assinaturasDoArquivo) hashesDoArquivo.add(sha256(assinatura.toByteArray()));
        return hashesInstalados.equals(hashesDoArquivo);
    }

    private static void mostrarMigracaoDaAssinatura(Activity activity, Atualizacao atualizacao) {
        if (activity.isFinishing() || activity.isDestroyed()) return;
        new AlertDialog.Builder(activity)
                .setTitle("Instalação limpa necessária")
                .setMessage("O Android detectou uma assinatura diferente e não permite atualizar esta instalação por cima. "
                        + "Para migrar, baixe a APK estável pela página da release, remova o JARVIS atual e instale essa APK. "
                        + "Isso apaga as preferências locais, inclusive o endereço do servidor; anote-o antes. "
                        + "Depois da migração, as versões assinadas pela mesma chave poderão atualizar por cima.")
                .setPositiveButton("Abrir a versão", (dialog, which) -> abrirRelease(activity, atualizacao.tagRelease))
                .setNegativeButton("Agora não", null)
                .show();
    }

    private static void abrirRelease(Activity activity, String tag) {
        try {
            Uri uri = Uri.parse(URL_PAGINA_RELEASES + tag);
            Intent intent = new Intent(Intent.ACTION_VIEW, uri);
            activity.startActivity(intent);
        } catch (RuntimeException erro) {
            Toast.makeText(activity, "Não consegui abrir a página pública da versão.", Toast.LENGTH_LONG).show();
        }
    }

    private static void abrirInstalador(Activity activity, File apk) {
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O
                && !activity.getPackageManager().canRequestPackageInstalls()) {
            SharedPreferences prefs = activity.getSharedPreferences(MainActivity.PREFS, Context.MODE_PRIVATE);
            prefs.edit().putString(PREF_PENDENTE, apk.getAbsolutePath()).apply();
            new AlertDialog.Builder(activity)
                    .setTitle("Permitir instalação do JARVIS")
                    .setMessage("O Android exige que você permita instalações iniciadas pelo JARVIS. "
                            + "Depois de ativar a opção para este app, volte aqui; a atualização será aberta no instalador do Android.")
                    .setPositiveButton("Abrir Configurações", (dialog, which) -> {
                        try {
                            Intent intent = new Intent(Settings.ACTION_MANAGE_UNKNOWN_APP_SOURCES,
                                    Uri.parse("package:" + activity.getPackageName()));
                            activity.startActivity(intent);
                        } catch (RuntimeException erro) {
                            Toast.makeText(activity, "Não consegui abrir a configuração de instalação.", Toast.LENGTH_LONG).show();
                        }
                    })
                    .setNegativeButton("Agora não", (dialog, which) -> prefs.edit().remove(PREF_PENDENTE).apply())
                    .show();
            return;
        }
        abrirInstaladorAutorizado(activity, apk);
    }

    static boolean retomarInstalacaoSeAutorizada(Activity activity) {
        if (activity == null || activity.isFinishing() || activity.isDestroyed()) return false;
        SharedPreferences prefs = activity.getSharedPreferences(MainActivity.PREFS, Context.MODE_PRIVATE);
        String caminho = prefs.getString(PREF_PENDENTE, "");
        if (caminho.isEmpty()) return false;
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O
                && !activity.getPackageManager().canRequestPackageInstalls()) return false;
        prefs.edit().remove(PREF_PENDENTE).apply();
        File apk = new File(caminho);
        if (!apk.isFile()) {
            Toast.makeText(activity, "O arquivo temporário da atualização não está mais disponível.", Toast.LENGTH_LONG).show();
            return true;
        }
        abrirInstaladorAutorizado(activity, apk);
        return true;
    }

    private static void abrirInstaladorAutorizado(Activity activity, File apk) {
        try {
            Uri uri = FileProvider.getUriForFile(activity,
                    activity.getPackageName() + ".updates", apk);
            Intent intent = new Intent(Intent.ACTION_VIEW);
            intent.setDataAndType(uri, "application/vnd.android.package-archive");
            intent.addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION);
            activity.startActivity(intent);
            Toast.makeText(activity, "Confirme a instalação na tela do Android.", Toast.LENGTH_LONG).show();
        } catch (Exception erro) {
            Log.w(TAG, "Não consegui abrir o instalador do Android", erro);
            Toast.makeText(activity, "Não consegui abrir o instalador do Android.", Toast.LENGTH_LONG).show();
        }
    }

    private static void validarURLFinal(HttpsURLConnection conexao) throws IOException {
        URL finalUrl = conexao.getURL();
        if (!"https".equalsIgnoreCase(finalUrl.getProtocol()) || !hostGitHubPermitido(finalUrl.getHost())) {
            throw new IOException("O redirecionamento saiu dos domínios HTTPS do GitHub.");
        }
    }

    private static boolean hostGitHubPermitido(String host) {
        if (host == null) return false;
        String normalizado = host.toLowerCase(Locale.ROOT);
        return "github.com".equals(normalizado)
                || "release-assets.githubusercontent.com".equals(normalizado)
                || "objects.githubusercontent.com".equals(normalizado);
    }

    private static long copiarLimitado(InputStream entrada, OutputStream saida, long limite) throws IOException {
        byte[] buffer = new byte[16 * 1024];
        long total = 0L;
        int lidos;
        while ((lidos = entrada.read(buffer)) != -1) {
            total += lidos;
            if (total > limite) throw new IOException("O arquivo excede o limite permitido.");
            saida.write(buffer, 0, lidos);
        }
        return total;
    }

    private static String sha256(File arquivo) throws Exception {
        MessageDigest digest = MessageDigest.getInstance("SHA-256");
        try (InputStream entrada = new FileInputStream(arquivo)) {
            byte[] buffer = new byte[16 * 1024];
            int lidos;
            while ((lidos = entrada.read(buffer)) != -1) digest.update(buffer, 0, lidos);
        }
        return hexadecimal(digest.digest());
    }

    private static String sha256(byte[] dados) throws Exception {
        return hexadecimal(MessageDigest.getInstance("SHA-256").digest(dados));
    }

    private static String hexadecimal(byte[] dados) {
        StringBuilder texto = new StringBuilder(dados.length * 2);
        for (byte item : dados) texto.append(String.format(Locale.ROOT, "%02x", item & 0xff));
        return texto.toString();
    }

    private static final class Atualizacao {
        final int codigoVersao;
        final String nomeVersao;
        final String tagRelease;
        final String urlApk;
        final String sha256;

        Atualizacao(int codigoVersao, String nomeVersao, String tagRelease, String urlApk, String sha256) {
            this.codigoVersao = codigoVersao;
            this.nomeVersao = nomeVersao;
            this.tagRelease = tagRelease;
            this.urlApk = urlApk;
            this.sha256 = sha256;
        }
    }

    private static final class AssinaturaDiferenteException extends IOException {
        AssinaturaDiferenteException() {
            super("A assinatura da APK não corresponde à instalação atual.");
        }
    }
}
