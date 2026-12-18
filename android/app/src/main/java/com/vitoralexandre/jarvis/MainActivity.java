package com.vitoralexandre.jarvis;

import android.accessibilityservice.AccessibilityServiceInfo;
import android.app.Activity;
import android.app.AlertDialog;
import android.app.AppOpsManager;
import android.content.ComponentName;
import android.content.Intent;
import android.content.pm.PackageInfo;
import android.content.pm.PackageManager;
import android.content.pm.Signature;
import android.app.usage.UsageStats;
import android.app.usage.UsageStatsManager;
import android.graphics.Color;
import android.net.Uri;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.provider.Settings;
import android.text.InputType;
import android.view.Gravity;
import android.view.View;
import android.view.ViewGroup;
import android.view.accessibility.AccessibilityManager;
import android.webkit.CookieManager;
import android.webkit.PermissionRequest;
import android.webkit.SslErrorHandler;
import android.webkit.WebChromeClient;
import android.webkit.WebResourceRequest;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import android.widget.Button;
import android.widget.EditText;
import android.widget.LinearLayout;
import android.widget.TextView;
import android.widget.Toast;

import java.io.File;
import java.io.FileOutputStream;
import java.io.InputStream;
import java.security.MessageDigest;
import java.net.InetSocketAddress;
import java.net.Socket;
import java.util.ArrayList;
import java.util.Collections;
import java.util.Comparator;
import java.util.HashMap;
import java.util.List;
import java.util.Locale;
import java.util.Map;

/**
 * O próprio JARVIS em uma WebView controlada. A interface e a API continuam
 * vindo do servidor escolhido pelo dono; voz e sessão de Acessibilidade são nativas.
 */
public final class MainActivity extends Activity {
    static final int PEDIR_MICROFONE = 7314;
    private static final int PEDIR_MICROFONE_ACESSIBILIDADE = 7315;
    private static final int PEDIR_ARQUIVO_PARA_ANALISE = 7316;
    private static final long LIMITE_ARQUIVO_ANALISE_BYTES = 100L * 1024L * 1024L;
    private static final String SERVIDOR_LOCAL_EMBUTIDO = "http://127.0.0.1:8000";
    private static final long PRAZO_SERVIDOR_EMBUTIDO_MS = 45_000L;
    private final Handler handlerPrincipal = new Handler(Looper.getMainLooper());
    static final String PREFS = "jarvis-android";
    private static final String CHAVE_DESATIVADO_POR_FINANCEIRO = "accessibility_auto_disabled_finance";
    private static final String CHAVE_NOME_APP_FINANCEIRO = "accessibility_auto_disabled_finance_name";
    static final String CHAVE_SERVIDOR = "servidor";
    static final String CHAVE_REVISAO_MEMORIAS = "revisao-memorias-drive-em";
    private static final int COR_FUNDO = Color.rgb(10, 13, 12);

    private WebView webView;
    private TextView servidorLabel;
    private Button botaoAcessibilidade;
    private Uri origemConfiavel;
    private boolean aguardandoConfiguracoesAcessibilidade;
    private boolean iniciarSessaoAposMicrofone;
    private boolean lembreteMemoriasMostradoNestaAbertura;
    private boolean dialogoMemoriaAberto;
    private boolean dialogoServidorAberto;
    private boolean verificacaoAtualizacaoIniciada;
    private boolean aguardandoRetornoAcessoUso;
    private int geracaoConexao;
    private NativeVoiceBridge ponteDeVoz;

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        getWindow().setStatusBarColor(COR_FUNDO);
        getWindow().setNavigationBarColor(COR_FUNDO);

        LinearLayout raiz = new LinearLayout(this);
        raiz.setOrientation(LinearLayout.VERTICAL);
        raiz.setBackgroundColor(COR_FUNDO);

        LinearLayout barra = new LinearLayout(this);
        barra.setOrientation(LinearLayout.HORIZONTAL);
        barra.setGravity(Gravity.CENTER_VERTICAL);
        barra.setPadding(dp(14), dp(6), dp(10), dp(6));
        barra.setBackgroundColor(Color.rgb(16, 21, 19));

        TextView titulo = new TextView(this);
        titulo.setText("JARVIS");
        titulo.setTextColor(Color.WHITE);
        titulo.setTextSize(14);
        titulo.setLetterSpacing(0.12f);
        barra.addView(titulo, new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1));

        servidorLabel = new TextView(this);
        servidorLabel.setText("Servidor não definido");
        servidorLabel.setTextColor(Color.LTGRAY);
        servidorLabel.setTextSize(11);
        servidorLabel.setMaxLines(1);
        barra.addView(servidorLabel, new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 2));

        Button servidor = new Button(this);
        servidor.setText("Servidor");
        servidor.setTextSize(11);
        servidor.setOnClickListener(view -> mostrarDialogoDoServidor());
        barra.addView(servidor, new LinearLayout.LayoutParams(ViewGroup.LayoutParams.WRAP_CONTENT, dp(44)));

        botaoAcessibilidade = new Button(this);
        botaoAcessibilidade.setText("Tela");
        botaoAcessibilidade.setTextSize(11);
        botaoAcessibilidade.setContentDescription("Iniciar ou parar sessão manual de leitura e interação com outro app");
        botaoAcessibilidade.setOnClickListener(view -> alternarSessaoAcessibilidade());
        if (BuildConfig.BANK_SAFE_EDITION) botaoAcessibilidade.setVisibility(View.GONE);
        barra.addView(botaoAcessibilidade, new LinearLayout.LayoutParams(ViewGroup.LayoutParams.WRAP_CONTENT, dp(44)));

        Button botaoSeguranca = new Button(this);
        botaoSeguranca.setText("Seg.");
        botaoSeguranca.setTextSize(11);
        botaoSeguranca.setContentDescription("Abrir ferramentas locais de segurança e diagnóstico");
        botaoSeguranca.setOnClickListener(view -> mostrarCentroSeguranca());
        if (BuildConfig.BANK_SAFE_EDITION) botaoSeguranca.setVisibility(View.GONE);
        barra.addView(botaoSeguranca, new LinearLayout.LayoutParams(ViewGroup.LayoutParams.WRAP_CONTENT, dp(44)));

        raiz.addView(barra, new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT));

        webView = new WebView(this);
        webView.setBackgroundColor(COR_FUNDO);
        configurarWebView(webView);
        raiz.addView(webView, new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, 0, 1));
        setContentView(raiz);

        ponteDeVoz = new NativeVoiceBridge(this, webView);
        webView.addJavascriptInterface(ponteDeVoz, "jarvisAndroidVoice");

        String salvo = getSharedPreferences(PREFS, MODE_PRIVATE).getString(CHAVE_SERVIDOR, "");
        if (salvo.isEmpty()) {
            mostrarDialogoDoServidor();
        } else {
            conectar(salvo);
        }
    }

    private void configurarWebView(WebView view) {
        WebSettings settings = view.getSettings();
        settings.setJavaScriptEnabled(true);
        settings.setDomStorageEnabled(true);
        settings.setAllowFileAccess(false);
        settings.setAllowContentAccess(false);
        settings.setSupportZoom(false);
        settings.setMixedContentMode(WebSettings.MIXED_CONTENT_NEVER_ALLOW);
        settings.setJavaScriptCanOpenWindowsAutomatically(false);
        settings.setSafeBrowsingEnabled(true);

        view.setWebViewClient(new WebViewClient() {
            @Override
            public boolean shouldOverrideUrlLoading(WebView target, WebResourceRequest request) {
                Uri url = request.getUrl();
                // A bridge JavaScriptInterface is visible to frames in WebView.
                // Block iframe navigations so an embedded third-party origin
                // cannot call the microphone bridge.
                if (!request.isForMainFrame()) return true;
                if (mesmaOrigem(url, origemConfiavel)) return false;
                // O objeto JavaScript nativo fica disponível só enquanto a WebView
                // permanece no servidor JARVIS escolhido. Links externos não recebem
                // acesso à ponte nem abrem dentro deste app.
                return true;
            }

            @Override
            public void onReceivedSslError(WebView target, SslErrorHandler handler, android.net.http.SslError error) {
                handler.cancel();
                Toast.makeText(MainActivity.this, "Certificado HTTPS inválido; conexão bloqueada.", Toast.LENGTH_LONG).show();
            }
        });

        view.setWebChromeClient(new WebChromeClient() {
            @Override
            public void onPermissionRequest(PermissionRequest request) {
                // O microfone é aberto somente pela ponte nativa, após o toque no
                // botão do JARVIS. A página não recebe permissões de mídia próprias.
                request.deny();
            }
        });
    }

    private void alternarSessaoAcessibilidade() {
        if (JarvisAccessibilityService.sessaoEstaAtiva()) {
            JarvisAccessibilityService.pararSessao();
            atualizarBotaoAcessibilidade();
            Toast.makeText(this, "Sessão de leitura/interação encerrada.", Toast.LENGTH_SHORT).show();
            return;
        }
        if (!servicoAcessibilidadeHabilitado()) {
            mostrarAvisoAcessibilidade();
            return;
        }
        pedirMicrofoneOpcional();
    }

    private boolean servicoAcessibilidadeHabilitado() {
        AccessibilityManager manager = (AccessibilityManager) getSystemService(ACCESSIBILITY_SERVICE);
        if (manager == null) return false;
        ComponentName esperado = new ComponentName(this, JarvisAccessibilityService.class);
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

    private void mostrarAvisoAcessibilidade() {
        new AlertDialog.Builder(this)
                .setTitle("Permitir leitura e interação")
                .setMessage("O Android exige que você habilite o Serviço de Acessibilidade do JARVIS nas Configurações. A permissão é ampla no sistema; o JARVIS foi limitado a uma sessão iniciada por você, de até cinco minutos e a um app escolhido. Só consulta texto/controles acessíveis quando você pede; não tira prints nem grava vídeo. O texto permanece no aparelho, exceto se você revisar e confirmar “Salvar transcrição no Drive”; nesse caso, segue ao servidor JARVIS local do PC para a pasta sincronizada do Drive, sem passar por IA. Depois que você selecionar o app, mudar de app encerra a sessão. Para enviar ou publicar, ele mostra o texto e exige uma confirmação individual.")
                .setPositiveButton("Abrir Configurações", (dialog, which) -> {
                    aguardandoConfiguracoesAcessibilidade = true;
                    try {
                        startActivity(new Intent(Settings.ACTION_ACCESSIBILITY_SETTINGS));
                    } catch (RuntimeException erro) {
                        aguardandoConfiguracoesAcessibilidade = false;
                        Toast.makeText(this, "Não consegui abrir as Configurações de Acessibilidade.", Toast.LENGTH_LONG).show();
                    }
                })
                .setNegativeButton("Cancelar", null)
                .show();
    }

    private void pedirMicrofoneOpcional() {
        if (checkSelfPermission(android.Manifest.permission.RECORD_AUDIO) == PackageManager.PERMISSION_GRANTED) {
            iniciarSessaoManual(4);
            return;
        }
        new AlertDialog.Builder(this)
                .setTitle("Comando de voz (opcional)")
                .setMessage("Os botões Ler tela, Histórico, Pausar e Próximo funcionam sem microfone. Para falar comandos no painel flutuante, o JARVIS usa o reconhecedor local do Android; não envia nem grava o áudio. Você pode continuar só com toques.")
                .setPositiveButton("Permitir voz", (dialog, which) -> {
                    iniciarSessaoAposMicrofone = true;
                    requestPermissions(new String[]{android.Manifest.permission.RECORD_AUDIO}, PEDIR_MICROFONE_ACESSIBILIDADE);
                })
                .setNegativeButton("Continuar sem voz", (dialog, which) -> iniciarSessaoManual(4))
                .show();
    }

    private void iniciarSessaoManual(int tentativas) {
        if (isFinishing()) return;
        if (JarvisAccessibilityService.iniciarSessao()) {
            if (botaoAcessibilidade != null) botaoAcessibilidade.setText("Parar");
            new android.os.Handler(getMainLooper()).postDelayed(this::atualizarBotaoAcessibilidade, 250L);
            Toast.makeText(this, "Sessão ativa. Abra o app escolhido e use o painel JARVIS.", Toast.LENGTH_LONG).show();
            return;
        }
        if (tentativas > 0) {
            new android.os.Handler(getMainLooper()).postDelayed(() -> iniciarSessaoManual(tentativas - 1), 350L);
            return;
        }
        Toast.makeText(this, "O Serviço de Acessibilidade ainda não conectou. Confira a permissão e tente novamente.", Toast.LENGTH_LONG).show();
    }

    private void atualizarBotaoAcessibilidade() {
        if (botaoAcessibilidade == null) return;
        boolean ativa = JarvisAccessibilityService.sessaoEstaAtiva();
        botaoAcessibilidade.setText(ativa ? "Parar" : "Tela");
        botaoAcessibilidade.setContentDescription(ativa
                ? "Parar a sessão de leitura e interação"
                : "Iniciar sessão manual de leitura e interação com outro app");
    }

    private void mostrarCentroSeguranca() {
        new AlertDialog.Builder(this)
                .setTitle("Diagnóstico local do JARVIS")
                .setMessage("As consultas ficam no aparelho. O acesso de uso é opcional e mostra tempo em primeiro plano, não consumo de CPU/GPU. APKs/arquivos escolhidos (até 100 MB) são lidos localmente, sem instalar nem enviar.")
                .setItems(new String[]{
                        "Preparar para abrir um app bancário",
                        "Apps usados nas últimas 24 horas",
                        "Escolher APK/arquivo para analisar",
                        "Abrir uso da bateria do Android",
                        "Abrir Samsung Members"
                }, (dialog, item) -> {
                    if (item == 0) prepararAppBancario();
                    else if (item == 1) abrirOuMostrarAppsUsados();
                    else if (item == 2) escolherArquivoParaAnalise();
                    else if (item == 3) abrirResumoBateria();
                    else abrirSamsungMembers();
                })
                .setNegativeButton("Fechar", null)
                .show();
    }

    private void prepararAppBancario() {
        new AlertDialog.Builder(this)
                .setTitle("Compatibilidade com apps bancários")
                .setMessage("O JARVIS não consegue esconder o pacote nem desligar sozinho um Serviço de Acessibilidade autorizado pelo Android. Alguns bancos bloqueiam qualquer serviço desse tipo, mesmo sem uma sessão ativa. Posso parar a sessão e o servidor local e abrir a configuração do Android; desligue manualmente o Serviço do JARVIS antes de abrir o banco. O banco ainda pode aplicar uma lista de bloqueio própria.")
                .setPositiveButton("Parar e abrir Acessibilidade", (dialog, which) -> {
                    JarvisAccessibilityService.pararSessao();
                    JarvisBackendService.parar(this);
                    try {
                        startActivity(new Intent(Settings.ACTION_ACCESSIBILITY_SETTINGS));
                    } catch (RuntimeException erro) {
                        Toast.makeText(this, "Abra Configurações → Acessibilidade e desligue JARVIS manualmente.", Toast.LENGTH_LONG).show();
                    }
                })
                .setNeutralButton("Só parar servidor", (dialog, which) -> {
                    JarvisAccessibilityService.pararSessao();
                    JarvisBackendService.parar(this);
                    Toast.makeText(this, "Sessão e servidor local encerrados. Para bancos que bloqueiam acessibilidade, desligue o serviço nas Configurações.", Toast.LENGTH_LONG).show();
                })
                .setNegativeButton("Cancelar", null)
                .show();
    }

    private void abrirOuMostrarAppsUsados() {
        if (temAcessoUso()) {
            mostrarAppsUsados();
            return;
        }
        new AlertDialog.Builder(this)
                .setTitle("Acesso de uso opcional")
                .setMessage("O Android precisa que você habilite manualmente o acesso de uso para o JARVIS. Isso informa quais apps foram usados e por quanto tempo; não revela CPU/GPU nem prova mineração. O relatório fica local.")
                .setPositiveButton("Abrir Configurações", (dialog, which) -> {
                    try {
                        aguardandoRetornoAcessoUso = true;
                        startActivity(new Intent(Settings.ACTION_USAGE_ACCESS_SETTINGS));
                    } catch (RuntimeException erro) {
                        aguardandoRetornoAcessoUso = false;
                        Toast.makeText(this, "Não foi possível abrir o acesso de uso do Android.", Toast.LENGTH_LONG).show();
                    }
                })
                .setNegativeButton("Cancelar", null)
                .show();
    }

    private boolean temAcessoUso() {
        try {
            AppOpsManager appOps = (AppOpsManager) getSystemService(APP_OPS_SERVICE);
            return appOps != null && appOps.checkOpNoThrow(
                    AppOpsManager.OPSTR_GET_USAGE_STATS, android.os.Process.myUid(), getPackageName()) == AppOpsManager.MODE_ALLOWED;
        } catch (RuntimeException erro) {
            return false;
        }
    }

    private void mostrarAppsUsados() {
        try {
            UsageStatsManager usageManager = (UsageStatsManager) getSystemService(USAGE_STATS_SERVICE);
            if (usageManager == null) {
                Toast.makeText(this, "O Android não disponibilizou estatísticas de uso.", Toast.LENGTH_LONG).show();
                return;
            }
            long agora = System.currentTimeMillis();
            List<UsageStats> itens = usageManager.queryUsageStats(
                    UsageStatsManager.INTERVAL_DAILY, agora - 24L * 60L * 60L * 1000L, agora);
            Map<String, Long> tempos = new HashMap<>();
            if (itens != null) {
                for (UsageStats item : itens) {
                    if (item == null || item.getPackageName() == null) continue;
                    long tempo = Math.max(0L, item.getTotalTimeInForeground());
                    if (tempo > 0) tempos.put(item.getPackageName(), tempos.getOrDefault(item.getPackageName(), 0L) + tempo);
                }
            }
            List<Map.Entry<String, Long>> ordenados = new ArrayList<>(tempos.entrySet());
            Collections.sort(ordenados, (a, b) -> Long.compare(b.getValue(), a.getValue()));
            StringBuilder texto = new StringBuilder("Tempo em primeiro plano nas últimas 24 horas (aproximado):\n\n");
            int exibidos = 0;
            PackageManager pm = getPackageManager();
            for (Map.Entry<String, Long> item : ordenados) {
                if (exibidos >= 12) break;
                String nome;
                try {
                    nome = String.valueOf(pm.getApplicationLabel(pm.getApplicationInfo(item.getKey(), 0)));
                } catch (PackageManager.NameNotFoundException erro) {
                    nome = item.getKey();
                }
                texto.append("• ").append(nome).append(" — ").append(formatarDuracao(item.getValue())).append("\n");
                exibidos++;
            }
            if (exibidos == 0) texto.append("O Android não retornou uso para esse intervalo.\n");
            texto.append("\nIsto não mede gasto de bateria, processamento ou mineração; confira a tela de bateria do sistema para consumo por app.");
            new AlertDialog.Builder(this).setTitle("Uso de apps · local")
                    .setMessage(texto.toString()).setPositiveButton("OK", null).show();
        } catch (RuntimeException erro) {
            Toast.makeText(this, "Não consegui ler as estatísticas de uso; nenhuma informação foi enviada.", Toast.LENGTH_LONG).show();
        }
    }

    private String formatarDuracao(long millis) {
        long minutos = millis / 60000L;
        long horas = minutos / 60L;
        minutos %= 60L;
        return horas > 0 ? horas + " h " + minutos + " min" : minutos + " min";
    }

    private void escolherArquivoParaAnalise() {
        Intent intent = new Intent(Intent.ACTION_OPEN_DOCUMENT);
        intent.addCategory(Intent.CATEGORY_OPENABLE);
        intent.setType("*/*");
        try {
            startActivityForResult(intent, PEDIR_ARQUIVO_PARA_ANALISE);
        } catch (RuntimeException erro) {
            Toast.makeText(this, "O seletor de arquivos do Android não abriu.", Toast.LENGTH_LONG).show();
        }
    }

    private void abrirResumoBateria() {
        try {
            // A ação existe no Android, mas não é exposta como constante pública
            // pelo SDK compileSdk 35; use o nome oficial da ação diretamente.
            startActivity(new Intent("android.intent.action.POWER_USAGE_SUMMARY"));
        } catch (RuntimeException erro) {
            try {
                startActivity(new Intent(Settings.ACTION_BATTERY_SAVER_SETTINGS));
            } catch (RuntimeException erroSecundario) {
                Toast.makeText(this, "Abra Configurações → Bateria para conferir o consumo por app.", Toast.LENGTH_LONG).show();
            }
        }
    }

    private void abrirSamsungMembers() {
        Intent intent = getPackageManager().getLaunchIntentForPackage("com.samsung.android.voc");
        if (intent == null) {
            Toast.makeText(this, "Samsung Members não foi encontrado. Abra-o pela lista de apps ou use Configurações → Assistência do aparelho → Diagnóstico.", Toast.LENGTH_LONG).show();
            return;
        }
        try {
            startActivity(intent);
        } catch (RuntimeException erro) {
            Toast.makeText(this, "Não consegui abrir o Samsung Members.", Toast.LENGTH_LONG).show();
        }
    }

    private void analisarArquivoLocal(Uri uri) {
        new Thread(() -> {
            File arquivoTemporario = null;
            String resultado;
            try {
                String nome = nomeArquivo(uri);
                String tipo = getContentResolver().getType(uri);
                boolean apk = (tipo != null && "application/vnd.android.package-archive".equalsIgnoreCase(tipo))
                        || (nome != null && nome.toLowerCase(Locale.ROOT).endsWith(".apk"));
                MessageDigest digest = MessageDigest.getInstance("SHA-256");
                InputStream entrada = getContentResolver().openInputStream(uri);
                if (entrada == null) throw new java.io.IOException("Não consegui abrir o arquivo selecionado.");
                FileOutputStream copiaApk = null;
                long bytes = 0L;
                try (InputStream input = entrada) {
                    if (apk) {
                        arquivoTemporario = File.createTempFile("jarvis-analysis-", ".apk", getCacheDir());
                        copiaApk = new FileOutputStream(arquivoTemporario);
                    }
                    byte[] buffer = new byte[32768];
                    int lidos;
                    while ((lidos = input.read(buffer)) != -1) {
                        bytes += lidos;
                        if (bytes > LIMITE_ARQUIVO_ANALISE_BYTES) {
                            throw new java.io.IOException("O limite local de análise é 100 MB.");
                        }
                        digest.update(buffer, 0, lidos);
                        if (copiaApk != null) copiaApk.write(buffer, 0, lidos);
                    }
                    if (copiaApk != null) copiaApk.flush();
                } finally {
                    if (copiaApk != null) copiaApk.close();
                }
                StringBuilder relatorio = new StringBuilder();
                relatorio.append("Arquivo: ").append(nome == null ? "nome indisponível" : nome)
                        .append("\nTipo: ").append(tipo == null ? "desconhecido" : tipo)
                        .append("\nTamanho: ").append(formatarBytesLocal(bytes))
                        .append("\nSHA-256: ").append(hexadecimal(digest.digest()));
                if (apk && arquivoTemporario != null) acrescentarDadosDoApk(relatorio, arquivoTemporario);
                relatorio.append("\n\nAnálise local de metadados/hash; não comparada com base de malware. Um hash ou assinatura válido não prova que o arquivo é seguro. Nada foi instalado nem enviado.");
                resultado = relatorio.toString();
            } catch (Exception erro) {
                resultado = "Não consegui analisar o arquivo selecionado: " + (erro.getMessage() == null ? "erro de leitura" : erro.getMessage())
                        + "\nNenhum arquivo foi instalado ou enviado.";
            } finally {
                if (arquivoTemporario != null && arquivoTemporario.exists()) arquivoTemporario.delete();
            }
            String finalResultado = resultado;
            runOnUiThread(() -> new AlertDialog.Builder(this).setTitle("Resultado local · sem veredito antivírus")
                    .setMessage(finalResultado).setPositiveButton("Fechar", null).show());
        }, "jarvis-file-analysis").start();
    }

    private String nomeArquivo(Uri uri) {
        try (android.database.Cursor cursor = getContentResolver().query(uri,
                new String[]{android.provider.OpenableColumns.DISPLAY_NAME}, null, null, null)) {
            if (cursor != null && cursor.moveToFirst()) return cursor.getString(0);
        } catch (RuntimeException ignorado) { }
        return uri.getLastPathSegment();
    }

    private void acrescentarDadosDoApk(StringBuilder relatorio, File apk) {
        PackageInfo info = getPackageManager().getPackageArchiveInfo(apk.getAbsolutePath(),
                PackageManager.GET_PERMISSIONS | PackageManager.GET_SIGNING_CERTIFICATES);
        if (info == null) {
            relatorio.append("\nO Android não conseguiu ler o manifesto do APK.");
            return;
        }
        relatorio.append("\nPacote no manifesto: ").append(info.packageName)
                .append("\nVersão: ").append(info.versionName == null ? "desconhecida" : info.versionName);
        if (info.requestedPermissions != null && info.requestedPermissions.length > 0) {
            relatorio.append("\nPermissões declaradas: ").append(info.requestedPermissions.length);
        }
        if (info.signingInfo != null) {
            Signature[] assinantes = info.signingInfo.getApkContentsSigners();
            for (int i = 0; assinantes != null && i < assinantes.length && i < 2; i++) {
                try {
                    byte[] fingerprint = MessageDigest.getInstance("SHA-256").digest(assinantes[i].toByteArray());
                    relatorio.append("\nCertificado do assinante (SHA-256): ").append(hexadecimal(fingerprint));
                } catch (java.security.NoSuchAlgorithmException ignorado) { }
            }
        }
    }

    private String formatarBytesLocal(long bytes) {
        return String.format(Locale.ROOT, "%.1f MB", bytes / (1024d * 1024d));
    }

    private String hexadecimal(byte[] bytes) {
        StringBuilder saida = new StringBuilder(bytes.length * 2);
        for (byte valor : bytes) saida.append(String.format(Locale.ROOT, "%02x", valor & 0xff));
        return saida.toString();
    }

    private void verificarAtualizacaoUmaVez() {
        if (BuildConfig.BANK_SAFE_EDITION || verificacaoAtualizacaoIniciada || isFinishing() || dialogoServidorAberto || dialogoMemoriaAberto) return;
        verificacaoAtualizacaoIniciada = true;
        AppUpdater.verificarAoAbrir(this);
    }

    private void mostrarDialogoDoServidor() {
        EditText campo = new EditText(this);
        campo.setSingleLine(true);
        campo.setInputType(InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_VARIATION_URI);
        campo.setHint(BuildConfig.BANK_SAFE_EDITION
                ? "https://servidor-do-jarvis ou endereço do PC"
                : "http://127.0.0.1:8000 (servidor integrado)");
        String enderecoSalvo = getSharedPreferences(PREFS, MODE_PRIVATE).getString(CHAVE_SERVIDOR, "");
        campo.setText(enderecoSalvo.isEmpty()
                ? (BuildConfig.BANK_SAFE_EDITION ? "" : SERVIDOR_LOCAL_EMBUTIDO)
                : enderecoSalvo);
        campo.setSelectAllOnFocus(true);

        AlertDialog.Builder construtor = new AlertDialog.Builder(this)
                .setTitle(BuildConfig.BANK_SAFE_EDITION ? "JARVIS — edição compatível" : "Servidor do JARVIS")
                .setMessage(BuildConfig.BANK_SAFE_EDITION
                        ? "Esta edição não declara o Serviço de Acessibilidade, não inicia o servidor local e não lê a lista/uso de outros apps. Informe um backend HTTPS ou um PC na sua rede. Isso reduz permissões, mas não pode obrigar um banco a aceitar o pacote JARVIS se ele usar uma lista de bloqueio própria."
                        : "O JARVIS pode iniciar o servidor Python embutido neste APK — não precisa instalar Termux nem clonar o repositório. O serviço roda neste aparelho e aparece na notificação enquanto ativo. Para usar um PC ou servidor na nuvem, informe o endereço dele.")
                .setView(campo)
                .setPositiveButton("Conectar", null)
                .setNegativeButton("Agora não", (dialog, which) -> {
                    if (origemConfiavel == null) servidorLabel.setText("Servidor não definido");
                });
        if (!BuildConfig.BANK_SAFE_EDITION) {
            construtor.setNeutralButton("Iniciar neste app", (dialog, which) -> conectar(SERVIDOR_LOCAL_EMBUTIDO));
        }
        AlertDialog dialogo = construtor.create();
        dialogo.setOnShowListener(ignored -> dialogo.getButton(AlertDialog.BUTTON_POSITIVE).setOnClickListener(view -> {
            String informado = campo.getText().toString().trim();
            if (BuildConfig.BANK_SAFE_EDITION && servidorIntegrado(informado)) {
                campo.setError("Esta edição não inclui servidor local. Informe o endereço HTTPS/PC do backend.");
                return;
            }
            if (!urlDeServidorPermitida(informado)) {
                campo.setError("Use HTTPS, localhost/127.0.0.1 ou um IP privado da rede local.");
                return;
            }
            dialogo.dismiss();
            conectar(informado);
        }));
        dialogoServidorAberto = true;
        dialogo.setOnDismissListener(ignored -> {
            dialogoServidorAberto = false;
            verificarAtualizacaoUmaVez();
        });
        dialogo.show();
    }

    private boolean urlDeServidorPermitida(String valor) {
        try {
            Uri uri = Uri.parse(valor);
            String esquema = uri.getScheme() == null ? "" : uri.getScheme().toLowerCase(Locale.ROOT);
            String host = uri.getHost();
            if ((!"http".equals(esquema) && !"https".equals(esquema)) || host == null || host.isEmpty()) return false;
            if (uri.getUserInfo() != null) return false;
            return "https".equals(esquema) || hostHttpLocalPermitido(host.toLowerCase(Locale.ROOT));
        } catch (RuntimeException erro) {
            return false;
        }
    }

    private boolean hostHttpLocalPermitido(String host) {
        // Loopback aponta para o próprio Android: permite conectar ao backend
        // iniciado pelo usuário no Termux, sem expor a porta à rede Wi-Fi.
        if ("localhost".equals(host) || "127.0.0.1".equals(host) || "::1".equals(host)) return true;
        if (host.endsWith(".local") || host.endsWith(".lan") || host.endsWith(".home.arpa")) return true;
        String[] partes = host.split("\\.");
        if (partes.length != 4) return false;
        try {
            int a = Integer.parseInt(partes[0]);
            int b = Integer.parseInt(partes[1]);
            int c = Integer.parseInt(partes[2]);
            int d = Integer.parseInt(partes[3]);
            if (a < 0 || a > 255 || b < 0 || b > 255 || c < 0 || c > 255 || d < 0 || d > 255) return false;
            return a == 10 || (a == 192 && b == 168) || (a == 172 && b >= 16 && b <= 31);
        } catch (NumberFormatException erro) {
            return false;
        }
    }

    private void conectar(String valor) {
        if (BuildConfig.BANK_SAFE_EDITION && servidorIntegrado(valor)) {
            getSharedPreferences(PREFS, MODE_PRIVATE).edit().remove(CHAVE_SERVIDOR).apply();
            origemConfiavel = null;
            servidorLabel.setText("Servidor externo necessário");
            mostrarDialogoDoServidor();
            Toast.makeText(this, "A edição compatível não embute nem inicia o servidor local.", Toast.LENGTH_LONG).show();
            return;
        }
        if (!urlDeServidorPermitida(valor)) {
            Toast.makeText(this, "Endereço do servidor inválido.", Toast.LENGTH_LONG).show();
            mostrarDialogoDoServidor();
            return;
        }
        Uri uri = Uri.parse(valor);
        origemConfiavel = uri;
        getSharedPreferences(PREFS, MODE_PRIVATE).edit().putString(CHAVE_SERVIDOR, valor).apply();
        servidorLabel.setText(uri.getHost() + (uri.getPort() > 0 ? ":" + uri.getPort() : ""));
        int conexaoAtual = ++geracaoConexao;
        if (servidorIntegrado(valor)) {
            servidorLabel.setText("Servidor iniciando…");
            JarvisBackendService.iniciar(this);
            aguardarServidorIntegrado(valor, System.currentTimeMillis(), conexaoAtual);
        } else {
            JarvisBackendService.parar(this);
            webView.loadUrl(valor);
        }
    }

    private boolean servidorIntegrado(String valor) {
        Uri uri = Uri.parse(valor);
        String host = uri.getHost() == null ? "" : uri.getHost().toLowerCase(Locale.ROOT);
        int porta = uri.getPort() == -1 ? 80 : uri.getPort();
        return "http".equalsIgnoreCase(uri.getScheme()) && porta == 8000
                && ("127.0.0.1".equals(host) || "localhost".equals(host) || "::1".equals(host));
    }

    private void aguardarServidorIntegrado(String url, long inicio, int conexaoAtual) {
        new Thread(() -> {
            boolean pronto = false;
            while (!isFinishing() && System.currentTimeMillis() - inicio < PRAZO_SERVIDOR_EMBUTIDO_MS) {
                try (Socket socket = new Socket()) {
                    socket.connect(new InetSocketAddress("127.0.0.1", 8000), 350);
                    pronto = true;
                    break;
                } catch (Exception ignorado) {
                    try { Thread.sleep(300); } catch (InterruptedException interrompido) {
                        Thread.currentThread().interrupt();
                        break;
                    }
                }
            }
            boolean servidorPronto = pronto;
            handlerPrincipal.post(() -> {
                if (isFinishing() || webView == null || conexaoAtual != geracaoConexao) return;
                if (servidorPronto) {
                    servidorLabel.setText("Servidor neste app");
                    carregarServidorIntegradoAutenticado(url);
                } else {
                    servidorLabel.setText("Servidor não iniciou");
                    Toast.makeText(this,
                            "O servidor integrado não abriu a porta local. Confira espaço livre e abra as Configurações do JARVIS para o diagnóstico.",
                            Toast.LENGTH_LONG).show();
                }
            });
        }, "jarvis-backend-ready").start();
    }

    private void carregarServidorIntegradoAutenticado(String url) {
        File arquivo = new File(getFilesDir(), "JARVIS/storage/installation-token.txt");
        String segredo;
        try (java.io.FileInputStream input = new java.io.FileInputStream(arquivo);
             java.io.ByteArrayOutputStream output = new java.io.ByteArrayOutputStream()) {
            byte[] buffer = new byte[256];
            int lidos;
            while ((lidos = input.read(buffer)) != -1) output.write(buffer, 0, lidos);
            segredo = new String(output.toByteArray(), java.nio.charset.StandardCharsets.US_ASCII).trim();
        } catch (Exception erro) {
            Toast.makeText(this, "Não consegui ler o segredo privado do backend Android.", Toast.LENGTH_LONG).show();
            android.util.Log.e("JarvisBackend", "Segredo de instalação não encontrado no armazenamento privado", erro);
            webView.loadUrl(url);
            return;
        }
        if (segredo.length() < 40) {
            Toast.makeText(this, "O segredo privado do backend Android está inválido.", Toast.LENGTH_LONG).show();
            webView.loadUrl(url);
            return;
        }
        CookieManager cookies = CookieManager.getInstance();
        cookies.setAcceptCookie(true);
        String valor = "jarvis_install=" + segredo + "; Path=/; HttpOnly; SameSite=Strict"
                + (url.startsWith("https://") ? "; Secure" : "");
        cookies.setCookie(url, valor, sucesso -> handlerPrincipal.post(() -> {
            if (webView == null || isFinishing()) return;
            if (!Boolean.TRUE.equals(sucesso)) {
                Toast.makeText(this, "Não consegui instalar a sessão segura do backend.", Toast.LENGTH_LONG).show();
            }
            cookies.flush();
            webView.loadUrl(url);
        }));
    }

    private boolean mesmaOrigem(Uri a, Uri b) {
        if (a == null || b == null) return false;
        String esquemaA = a.getScheme() == null ? "" : a.getScheme().toLowerCase(Locale.ROOT);
        String esquemaB = b.getScheme() == null ? "" : b.getScheme().toLowerCase(Locale.ROOT);
        String hostA = a.getHost() == null ? "" : a.getHost().toLowerCase(Locale.ROOT);
        String hostB = b.getHost() == null ? "" : b.getHost().toLowerCase(Locale.ROOT);
        int portaA = a.getPort() == -1 ? ("https".equals(esquemaA) ? 443 : 80) : a.getPort();
        int portaB = b.getPort() == -1 ? ("https".equals(esquemaB) ? 443 : 80) : b.getPort();
        return esquemaA.equals(esquemaB) && hostA.equals(hostB) && portaA == portaB;
    }

    void pedirPermissaoDeAudio() {
        requestPermissions(new String[]{android.Manifest.permission.RECORD_AUDIO}, PEDIR_MICROFONE);
    }

    @Override
    public void onRequestPermissionsResult(int requestCode, String[] permissions, int[] grantResults) {
        super.onRequestPermissionsResult(requestCode, permissions, grantResults);
        if (requestCode == PEDIR_MICROFONE_ACESSIBILIDADE && iniciarSessaoAposMicrofone) {
            iniciarSessaoAposMicrofone = false;
            // A interação por toque continua disponível mesmo se o microfone for negado.
            iniciarSessaoManual(4);
            return;
        }
        if (requestCode == PEDIR_MICROFONE && ponteDeVoz != null) {
            boolean permitido = grantResults.length > 0 && grantResults[0] == android.content.pm.PackageManager.PERMISSION_GRANTED;
            ponteDeVoz.resultadoDaPermissaoDeAudio(permitido);
        }
    }

    @Override
    protected void onActivityResult(int requestCode, int resultCode, Intent data) {
        super.onActivityResult(requestCode, resultCode, data);
        if (requestCode == PEDIR_ARQUIVO_PARA_ANALISE && resultCode == RESULT_OK && data != null && data.getData() != null) {
            analisarArquivoLocal(data.getData());
        }
    }

    @Override
    protected void onResume() {
        super.onResume();
        atualizarBotaoAcessibilidade();
        if (AppUpdater.retomarInstalacaoSeAutorizada(this)) return;
        if (mostrarAvisoDesativacaoFinanceira()) {
            verificarAtualizacaoUmaVez();
            return;
        }
        if (aguardandoRetornoAcessoUso) {
            aguardandoRetornoAcessoUso = false;
            if (temAcessoUso()) mostrarAppsUsados();
            else Toast.makeText(this, "Acesso de uso não foi habilitado; nenhuma estatística foi lida.", Toast.LENGTH_LONG).show();
            return;
        }
        if (!aguardandoConfiguracoesAcessibilidade) {
            mostrarLembreteDeRevisaoDasMemorias();
            verificarAtualizacaoUmaVez();
            return;
        }
        aguardandoConfiguracoesAcessibilidade = false;
        if (servicoAcessibilidadeHabilitado()) {
            pedirMicrofoneOpcional();
        } else {
            Toast.makeText(this, "A permissão não foi habilitada; nenhuma sessão foi iniciada.", Toast.LENGTH_LONG).show();
        }
    }

    private boolean mostrarAvisoDesativacaoFinanceira() {
        android.content.SharedPreferences preferencias = getSharedPreferences(PREFS, MODE_PRIVATE);
        if (!preferencias.getBoolean(CHAVE_DESATIVADO_POR_FINANCEIRO, false) || isFinishing()) return false;
        String nomeApp = preferencias.getString(CHAVE_NOME_APP_FINANCEIRO, "app financeiro detectado");
        preferencias.edit()
                .remove(CHAVE_DESATIVADO_POR_FINANCEIRO)
                .remove(CHAVE_NOME_APP_FINANCEIRO)
                .apply();

        new AlertDialog.Builder(this)
                .setTitle("Acessibilidade desligada ao abrir " + nomeApp)
                .setMessage("O JARVIS detectou um app financeiro e pediu ao Android para desligar o Serviço de Acessibilidade. O Android não permite que o JARVIS o reative sozinho ao sair do banco. Para recuperar as funções de leitura e interação, reative JARVIS manualmente em Configurações → Acessibilidade. A detecção usa o nome/pacote do app e pode não reconhecer todos os bancos ou pode classificar um app incorretamente; o banco ainda pode bloquear o pacote JARVIS.")
                .setPositiveButton("Abrir Acessibilidade", (dialog, which) -> {
                    try {
                        startActivity(new Intent(Settings.ACTION_ACCESSIBILITY_SETTINGS));
                    } catch (RuntimeException erro) {
                        Toast.makeText(this, "Abra Configurações → Acessibilidade e reative JARVIS manualmente.", Toast.LENGTH_LONG).show();
                    }
                })
                .setNegativeButton("Depois", null)
                .show();
        return true;
    }

    private void mostrarLembreteDeRevisaoDasMemorias() {
        if (lembreteMemoriasMostradoNestaAbertura || isFinishing()) return;
        android.content.SharedPreferences preferencias = getSharedPreferences(PREFS, MODE_PRIVATE);
        long revisarEm = preferencias.getLong(CHAVE_REVISAO_MEMORIAS, 0L);
        if (revisarEm <= 0L || System.currentTimeMillis() < revisarEm) return;
        lembreteMemoriasMostradoNestaAbertura = true;

        AlertDialog dialogo = new AlertDialog.Builder(this)
                .setTitle("Revisar conversas do Drive")
                .setMessage("Já passaram 30 dias desde uma transcrição salva. Abra a pasta Conversas no Google Drive, escolha o que deseja manter e apague o que não for necessário. O JARVIS não apaga arquivos sozinho nem lê a pasta em segundo plano. Confira também se a sincronização terminou.")
                .setPositiveButton("Abrir Google Drive", (dialog, which) -> abrirDriveParaRevisao())
                .setNeutralButton("Adiar 7 dias", (dialog, which) -> preferencias.edit()
                        .putLong(CHAVE_REVISAO_MEMORIAS, System.currentTimeMillis() + 7L * 24L * 60L * 60L * 1000L)
                        .apply())
                .setNegativeButton("Já revisei", (dialog, which) -> preferencias.edit()
                        .remove(CHAVE_REVISAO_MEMORIAS)
                        .apply())
                .create();
        dialogoMemoriaAberto = true;
        dialogo.setOnDismissListener(ignored -> {
            dialogoMemoriaAberto = false;
            verificarAtualizacaoUmaVez();
        });
        dialogo.show();
    }

    private void abrirDriveParaRevisao() {
        try {
            startActivity(new Intent(Intent.ACTION_VIEW, Uri.parse("https://drive.google.com/drive/my-drive")));
        } catch (RuntimeException erro) {
            Toast.makeText(this, "Não consegui abrir o Google Drive. Procure a pasta Conversas manualmente.", Toast.LENGTH_LONG).show();
        }
    }

    @Override
    public void onBackPressed() {
        if (webView != null && webView.canGoBack()) {
            webView.goBack();
            return;
        }
        super.onBackPressed();
    }

    @Override
    protected void onDestroy() {
        JarvisAccessibilityService.pararSessao();
        if (ponteDeVoz != null) ponteDeVoz.destruir();
        if (webView != null) {
            webView.stopLoading();
            webView.removeJavascriptInterface("jarvisAndroidVoice");
            webView.destroy();
        }
        super.onDestroy();
    }

    private int dp(int valor) {
        return Math.round(valor * getResources().getDisplayMetrics().density);
    }
}
