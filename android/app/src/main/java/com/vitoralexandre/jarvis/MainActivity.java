package com.vitoralexandre.jarvis;

import android.accessibilityservice.AccessibilityServiceInfo;
import android.app.Activity;
import android.app.ActivityManager;
import android.app.AlertDialog;
import android.app.role.RoleManager;
import android.app.AppOpsManager;
import android.content.ComponentName;
import android.content.Intent;
import android.content.pm.PackageInfo;
import android.content.pm.PackageManager;
import android.content.pm.ResolveInfo;
import android.content.pm.ServiceInfo;
import android.content.pm.Signature;
import android.content.res.XmlResourceParser;
import android.app.usage.UsageStats;
import android.app.usage.UsageStatsManager;
import android.graphics.Bitmap;
import android.graphics.Color;
import android.net.Uri;
import android.os.Build;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.provider.Settings;
import android.service.voice.VoiceInteractionService;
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

import org.json.JSONObject;

import java.io.File;
import java.io.FileOutputStream;
import java.io.InputStream;
import java.security.MessageDigest;
import java.net.HttpURLConnection;
import java.net.URL;
import java.util.ArrayList;
import java.util.Collections;
import java.util.Comparator;
import java.util.HashMap;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.concurrent.FutureTask;
import java.util.concurrent.TimeUnit;

/**
 * O próprio JARVIS em uma WebView controlada. A interface e a API continuam
 * vindo do servidor escolhido pelo dono; voz e sessão de Acessibilidade são nativas.
 */
public final class MainActivity extends Activity {
    static final int PEDIR_MICROFONE = 7314;
    private static final int PEDIR_ASSISTENTE_DIGITAL = 7317;
    private static final int PEDIR_ARQUIVO_PARA_ANALISE = 7316;
    private static final int PEDIR_MIDIA_PARA_TRANSCRICAO = 7320;
    private static final int PEDIR_MICROFONE_ESCUTA_CONTINUA = 7318;
    private static final int PEDIR_NOTIFICACOES_ESCUTA_CONTINUA = 7319;
    private static final long LIMITE_ARQUIVO_ANALISE_BYTES = 100L * 1024L * 1024L;
    private static final int PORTA_SERVIDOR_EMBUTIDO = BuildConfig.DEBUG ? 18000 : 8000;
    private static final String SERVIDOR_LOCAL_EMBUTIDO = "http://127.0.0.1:" + PORTA_SERVIDOR_EMBUTIDO;
    private static final long PRAZO_SERVIDOR_EMBUTIDO_MS = 45_000L;
    private static volatile MainActivity atividadeAtiva;
    private final Handler handlerPrincipal = new Handler(Looper.getMainLooper());
    static final String PREFS = "jarvis-android";
    private static final String CHAVE_DESATIVADO_POR_FINANCEIRO = "accessibility_auto_disabled_finance";
    private static final String CHAVE_NOME_APP_FINANCEIRO = "accessibility_auto_disabled_finance_name";
    private static final String ACTION_VOICE_INTERACTION = "android.service.voice.VoiceInteractionService";
    static final String CHAVE_SERVIDOR = "servidor";
    static final String CHAVE_REVISAO_MEMORIAS = "revisao-memorias-drive-em";
    private static final int COR_FUNDO = Color.rgb(10, 13, 12);

    private WebView webView;
    private TextView servidorLabel;
    private Uri origemConfiavel;
    private boolean lembreteMemoriasMostradoNestaAbertura;
    private boolean dialogoMemoriaAberto;
    private boolean dialogoServidorAberto;
    private boolean verificacaoAtualizacaoIniciada;
    private boolean aguardandoRetornoAcessoUso;
    private int geracaoConexao;
    private NativeVoiceBridge ponteDeVoz;

    /** Opens only Google OAuth/Cloud Console URLs requested by the embedded backend. */
    public static boolean abrirUrlGoogle(String endereco) {
        MainActivity activity = atividadeAtiva;
        if (activity == null || endereco == null) return false;
        Uri uri;
        try {
            uri = Uri.parse(endereco);
        } catch (RuntimeException erro) {
            return false;
        }
        String host = uri.getHost();
        if (!"https".equals(uri.getScheme()) || uri.getPort() != -1 || uri.getUserInfo() != null
                || !("accounts.google.com".equals(host) || "console.cloud.google.com".equals(host))) {
            return false;
        }
        FutureTask<Boolean> abrir = new FutureTask<>(() -> {
            if (activity.isFinishing() || activity.isDestroyed()) return false;
            try {
                activity.startActivity(new Intent(Intent.ACTION_VIEW, uri));
                return true;
            } catch (RuntimeException erro) {
                return false;
            }
        });
        activity.runOnUiThread(abrir);
        try {
            return abrir.get(5, TimeUnit.SECONDS);
        } catch (InterruptedException erro) {
            Thread.currentThread().interrupt();
            return false;
        } catch (Exception erro) {
            return false;
        }
    }

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        atividadeAtiva = this;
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

        Button assistente = new Button(this);
        assistente.setText("Assist.");
        assistente.setTextSize(11);
        assistente.setContentDescription("Selecionar o JARVIS como assistente digital padrão do Android");
        assistente.setOnClickListener(view -> abrirConfiguracoesAssistente());
        barra.addView(assistente, new LinearLayout.LayoutParams(ViewGroup.LayoutParams.WRAP_CONTENT, dp(44)));

        Button servidor = new Button(this);
        servidor.setText("Servidor");
        servidor.setTextSize(11);
        servidor.setOnClickListener(view -> mostrarDialogoDoServidor());
        barra.addView(servidor, new LinearLayout.LayoutParams(ViewGroup.LayoutParams.WRAP_CONTENT, dp(44)));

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
        processarCompartilhamentoPagina(getIntent());
    }

    @Override
    protected void onNewIntent(Intent intent) {
        super.onNewIntent(intent);
        setIntent(intent);
        processarCompartilhamentoPagina(intent);
    }

    private void processarCompartilhamentoPagina(Intent intent) {
        if (intent == null || !Intent.ACTION_SEND.equals(intent.getAction())) return;
        Object extra = intent.getExtras() == null ? null : intent.getExtras().get(Intent.EXTRA_TEXT);
        if (!(extra instanceof CharSequence)) {
            Toast.makeText(this, "O app de origem não compartilhou texto legível.", Toast.LENGTH_LONG).show();
            return;
        }
        String texto = extra.toString().replace(String.valueOf((char) 0), "").trim();
        if (texto.isEmpty()) return;
        if (texto.length() > 12000) texto = texto.substring(0, 12000);
        final String compartilhado = texto;
        new AlertDialog.Builder(this)
                .setTitle("Revisar conteúdo compartilhado")
                .setMessage("O JARVIS receberá somente o texto/URL que o app de origem compartilhou. Nada será enviado ao chat até você revisar e tocar em Enviar. Senhas, cookies e histórico não são lidos.")
                .setNegativeButton("Cancelar", (dialog, which) -> dialog.dismiss())
                .setPositiveButton("Revisar no JARVIS", (dialog, which) -> {
                    if (ponteDeVoz != null) ponteDeVoz.compartilharPagina(compartilhado);
                })
                .show();
    }

    private void configurarWebView(WebView view) {
        WebSettings settings = view.getSettings();
        settings.setUserAgentString(settings.getUserAgentString() + " JARVISAndroidNative/1");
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
            public void onPageStarted(WebView target, String url, Bitmap favicon) {
                if (ponteDeVoz != null) ponteDeVoz.setWebPageReady(false);
            }

            @Override
            public void onPageFinished(WebView target, String url) {
                if (ponteDeVoz != null) ponteDeVoz.setWebPageReady(true);
            }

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

    private void abrirConfiguracoesAssistente() {
        RoleManager roles = (RoleManager) getSystemService(ROLE_SERVICE);
        if (roles != null && roles.isRoleAvailable(RoleManager.ROLE_ASSISTANT)) {
            if (roles.isRoleHeld(RoleManager.ROLE_ASSISTANT)) {
                Toast.makeText(this, "O JARVIS já é o assistente digital padrão.", Toast.LENGTH_LONG).show();
                return;
            }
            try {
                startActivityForResult(roles.createRequestRoleIntent(RoleManager.ROLE_ASSISTANT), PEDIR_ASSISTENTE_DIGITAL);
                return;
            } catch (RuntimeException indisponivel) {
                // Tenta a rota de Configurações abaixo em firmwares que não aceitam
                // a solicitação direta do RoleManager.
            }
        }
        try {
            startActivity(new Intent(Settings.ACTION_VOICE_INPUT_SETTINGS));
        } catch (RuntimeException indisponivel) {
            try {
                startActivity(new Intent(Settings.ACTION_MANAGE_DEFAULT_APPS_SETTINGS));
            } catch (RuntimeException erro) {
                Toast.makeText(this, "Abra Configurações do Android → Apps padrão → Assistente digital e selecione JARVIS, se estiver disponível.", Toast.LENGTH_LONG).show();
            }
        }
    }

    boolean acessibilidadeDoJarvisAtivaAgora() {
        // Consulta o estado reportado pelo Android a cada ação. A instância conectada
        // também é necessária: serviço marcado como habilitado, mas ainda desconectado,
        // não pode agir.
        return servicoAcessibilidadeHabilitado() && JarvisAccessibilityService.servicoConectado();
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

    void abrirConfiguracoesAcessibilidade() {
        Toast.makeText(this, "A Acessibilidade do JARVIS está desligada. Ative-a para continuar.", Toast.LENGTH_LONG).show();
        try {
            startActivity(new Intent(Settings.ACTION_ACCESSIBILITY_SETTINGS));
        } catch (RuntimeException erro) {
            Toast.makeText(this, "Não consegui abrir Configurações → Acessibilidade.", Toast.LENGTH_LONG).show();
        }
    }

    private void mostrarCentroSeguranca() {
        new AlertDialog.Builder(this)
                .setTitle("Diagnóstico local do JARVIS")
                .setMessage("As consultas ficam no aparelho. O acesso de uso é opcional e mostra tempo em primeiro plano, não consumo de CPU/GPU. APKs/arquivos escolhidos (até 100 MB) são lidos localmente, sem instalar nem enviar.")
                .setItems(new String[]{
                        "Escuta contínua (Etapa 1)",
                        "Diagnóstico do assistente digital",
                        "Preparar para abrir um app bancário",
                        "Apps usados nas últimas 24 horas",
                        "Escolher APK/arquivo para analisar",
                        "Abrir uso da bateria do Android",
                        "Abrir Samsung Members"
                }, (dialog, item) -> {
                    if (item == 0) mostrarControlesEscutaContinua();
                    else if (item == 1) mostrarDiagnosticoAssistenteDigital();
                    else if (item == 2) prepararAppBancario();
                    else if (item == 3) abrirOuMostrarAppsUsados();
                    else if (item == 4) escolherArquivoParaAnalise();
                    else if (item == 5) abrirResumoBateria();
                    else abrirSamsungMembers();
                })
                .setNegativeButton("Fechar", null)
                .show();
    }

    private void mostrarDiagnosticoAssistenteDigital() {
        boolean jarvisEncontrado = false;
        boolean metaDataLida = false;
        boolean supportsAssist = false;
        String nomeServicoEsperado = getPackageName() + ".JarvisVoiceInteractionService";
        Intent intent = new Intent(ACTION_VOICE_INTERACTION);
        List<ResolveInfo> servicos;
        try {
            servicos = getPackageManager().queryIntentServices(intent, PackageManager.GET_META_DATA);
        } catch (RuntimeException erro) {
            servicos = Collections.emptyList();
        }

        for (ResolveInfo resultado : servicos) {
            ServiceInfo servico = resultado.serviceInfo;
            if (servico == null || !getPackageName().equals(servico.packageName)
                    || !(nomeServicoEsperado.equals(servico.name)
                    || (".JarvisVoiceInteractionService".equals(servico.name)))) continue;
            jarvisEncontrado = true;
            if (servico.metaData == null || !servico.metaData.containsKey(VoiceInteractionService.SERVICE_META_DATA)) continue;
            int recursoXml = servico.metaData.getInt(VoiceInteractionService.SERVICE_META_DATA, 0);
            if (recursoXml == 0) continue;
            XmlResourceParser parser = null;
            try {
                parser = servico.loadXmlMetaData(getPackageManager(), VoiceInteractionService.SERVICE_META_DATA);
                if (parser == null) continue;
                int evento;
                do {
                    evento = parser.next();
                } while (evento != XmlResourceParser.START_TAG && evento != XmlResourceParser.END_DOCUMENT);
                if (evento == XmlResourceParser.START_TAG
                        && "voice-interaction-service".equals(parser.getName())) {
                    metaDataLida = true;
                    supportsAssist = "true".equalsIgnoreCase(parser.getAttributeValue(
                            "http://schemas.android.com/apk/res/android", "supportsAssist"));
                }
            } catch (Exception ignorado) {
                metaDataLida = false;
                supportsAssist = false;
            } finally {
                if (parser != null) parser.close();
            }
            break;
        }

        String mensagem = "Consulta local a VoiceInteractionService\n"
                + "JARVIS aparece na consulta: " + (jarvisEncontrado ? "Sim" : "Não") + "\n"
                + "Meta-data " + VoiceInteractionService.SERVICE_META_DATA + " lida: " + (metaDataLida ? "Sim" : "Não") + "\n"
                + "XML declara supportsAssist=true: " + (metaDataLida && supportsAssist ? "Sim" : "Não")
                + "\n\nEste diagnóstico apenas consulta o serviço declarado. A escolha do assistente continua sendo feita pelo Android.";
        new AlertDialog.Builder(this)
                .setTitle("Diagnóstico do assistente digital")
                .setMessage(mensagem)
                .setPositiveButton("OK", null)
                .show();
    }

    private void mostrarControlesEscutaContinua() {
        String status = JarvisListeningService.screenStatus(this);
        if (JarvisListeningService.isMarkedActive(this) && !JarvisListeningService.isRunning(this)) {
            String diagnostic = "O serviço estava marcado como ativo, mas não está em execução. O Android pode tê-lo encerrado; tente iniciar novamente manualmente.";
            JarvisListeningService.recordScreenDiagnostic(this, "Interrompida", diagnostic);
            status = "Interrompida";
        }
        final String statusAtual = status;
        new AlertDialog.Builder(this)
                .setTitle("Escuta contínua · " + statusAtual)
                .setMessage("Etapa 1 apenas mantém o microfone ativo e descarta os buffers de áudio na memória. Não grava áudio, não transcreve e não envia áudio à nuvem. Para esta etapa, inicie somente por toque explícito; o serviço não reinicia após reboot.")
                .setItems(new String[]{"Ligar escuta", "Desligar escuta", "Ver diagnóstico local"}, (dialog, item) -> {
                    if (item == 0) solicitarPermissoesEIniciarEscuta();
                    else if (item == 1) {
                        JarvisListeningService.stopFromUser(this, "controle_escuta_manual");
                        Toast.makeText(this, "Solicitação para desligar a escuta enviada.", Toast.LENGTH_SHORT).show();
                    } else mostrarDiagnosticoEscuta();
                })
                .setNegativeButton("Fechar", null)
                .show();
    }

    private void solicitarPermissoesEIniciarEscuta() {
        if (checkSelfPermission(android.Manifest.permission.RECORD_AUDIO) != PackageManager.PERMISSION_GRANTED) {
            requestPermissions(new String[]{android.Manifest.permission.RECORD_AUDIO}, PEDIR_MICROFONE_ESCUTA_CONTINUA);
            return;
        }
        solicitarPermissaoNotificacaoEIniciarEscuta();
    }

    private void solicitarPermissaoNotificacaoEIniciarEscuta() {
        if (Build.VERSION.SDK_INT >= 33 && checkSelfPermission("android.permission.POST_NOTIFICATIONS") != PackageManager.PERMISSION_GRANTED) {
            requestPermissions(new String[]{"android.permission.POST_NOTIFICATIONS"}, PEDIR_NOTIFICACOES_ESCUTA_CONTINUA);
            return;
        }
        iniciarEscutaContinua();
    }

    private void iniciarEscutaContinua() {
        if (JarvisListeningService.startFromUser(this)) {
            Toast.makeText(this, "Iniciando escuta local. Confira a notificação e o diagnóstico.", Toast.LENGTH_LONG).show();
        } else {
            Toast.makeText(this, "Não foi possível iniciar a escuta. Consulte o diagnóstico local.", Toast.LENGTH_LONG).show();
        }
    }

    private void mostrarDiagnosticoEscuta() {
        String status = JarvisListeningService.screenStatus(this);
        if (JarvisListeningService.isMarkedActive(this) && !JarvisListeningService.isRunning(this)) {
            String diagnostic = "O serviço estava marcado como ativo, mas não está em execução. O Android pode tê-lo encerrado; tente iniciar novamente manualmente.";
            JarvisListeningService.recordScreenDiagnostic(this, "Interrompida", diagnostic);
            status = "Interrompida";
        }
        String diagnostic = JarvisListeningService.diagnostics(this);
        new AlertDialog.Builder(this)
                .setTitle("Diagnóstico da escuta · " + status)
                .setMessage(diagnostic + "\n\nO diagnóstico é local e não contém áudio.")
                .setPositiveButton("OK", null)
                .show();
    }

    private void prepararAppBancario() {
        new AlertDialog.Builder(this)
                .setTitle("Compatibilidade com apps bancários")
                .setMessage("O JARVIS não consegue esconder o pacote nem desligar sozinho um Serviço de Acessibilidade autorizado pelo Android. Alguns bancos bloqueiam qualquer serviço desse tipo, mesmo sem uma sessão ativa. Posso parar a sessão e o servidor local e abrir a configuração do Android; desligue manualmente o Serviço do JARVIS antes de abrir o banco. O banco ainda pode aplicar uma lista de bloqueio própria.")
                .setPositiveButton("Parar e abrir Acessibilidade", (dialog, which) -> {
                    JarvisBackendService.parar(this);
                    try {
                        startActivity(new Intent(Settings.ACTION_ACCESSIBILITY_SETTINGS));
                    } catch (RuntimeException erro) {
                        Toast.makeText(this, "Abra Configurações → Acessibilidade e desligue JARVIS manualmente.", Toast.LENGTH_LONG).show();
                    }
                })
                .setNeutralButton("Só parar servidor", (dialog, which) -> {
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
        return "http".equalsIgnoreCase(uri.getScheme()) && porta == PORTA_SERVIDOR_EMBUTIDO
                && ("127.0.0.1".equals(host) || "localhost".equals(host) || "::1".equals(host));
    }

    private String lerSegredoInstalacaoIntegrado() throws java.io.IOException {
        File arquivo = new File(getFilesDir(), "JARVIS/storage/installation-token.txt");
        try (java.io.FileInputStream input = new java.io.FileInputStream(arquivo);
             java.io.ByteArrayOutputStream output = new java.io.ByteArrayOutputStream()) {
            byte[] buffer = new byte[256];
            int lidos;
            while ((lidos = input.read(buffer)) != -1) output.write(buffer, 0, lidos);
            String segredo = new String(output.toByteArray(), java.nio.charset.StandardCharsets.US_ASCII).trim();
            if (segredo.length() < 40) throw new java.io.IOException("Segredo de instalação ausente ou inválido.");
            return segredo;
        }
    }

    /**
     * Retorna null somente quando o servidor confirma a autenticação desta instalação.
     * Os códigos de falha são categorias fixas; nunca incluem o token nem o corpo HTTP.
     */
    private String verificarBackendIntegrado(String url, String segredo) {
        HttpURLConnection conexao = null;
        try {
            Uri status = Uri.parse(url).buildUpon().path("/api/auth/status").clearQuery().fragment(null).build();
            conexao = (HttpURLConnection) new URL(status.toString()).openConnection(java.net.Proxy.NO_PROXY);
            conexao.setInstanceFollowRedirects(false);
            conexao.setRequestMethod("GET");
            conexao.setConnectTimeout(700);
            conexao.setReadTimeout(700);
            conexao.setUseCaches(false);
            conexao.setRequestProperty("Accept", "application/json");
            // O segredo só segue do processo nativo ao backend do próprio loopback;
            // nunca é colocado na URL, no HTML, no log ou em resposta da API.
            conexao.setRequestProperty("X-Jarvis-Installation-Token", segredo);
            int statusHttp = conexao.getResponseCode();
            if (statusHttp != HttpURLConnection.HTTP_OK) return "http_" + statusHttp;
            try (java.io.InputStream input = conexao.getInputStream();
                 java.io.ByteArrayOutputStream output = new java.io.ByteArrayOutputStream()) {
                byte[] buffer = new byte[512];
                int lidos;
                while ((lidos = input.read(buffer)) != -1 && output.size() < 8192) output.write(buffer, 0, lidos);
                JSONObject resposta = new JSONObject(new String(output.toByteArray(), java.nio.charset.StandardCharsets.UTF_8));
                if (!resposta.optBoolean("required", false)) return "auth_nao_exigida";
                if (!resposta.optBoolean("authenticated", false)) return "token_recusado";
                return null;
            }
        } catch (java.net.ConnectException erro) {
            return "sem_resposta";
        } catch (java.net.SocketTimeoutException erro) {
            return "tempo_esgotado";
        } catch (org.json.JSONException erro) {
            return "resposta_invalida";
        } catch (Exception erro) {
            return "erro_de_rede";
        } finally {
            if (conexao != null) conexao.disconnect();
        }
    }

    private void aguardarServidorIntegrado(String url, long inicio, int conexaoAtual) {
        new Thread(() -> {
            boolean autenticado = false;
            String ultimoEstado = "iniciando";
            while (!isFinishing() && System.currentTimeMillis() - inicio < PRAZO_SERVIDOR_EMBUTIDO_MS) {
                try {
                    // O backend cria esse arquivo durante o bootstrap Python. Não
                    // encerrar a checagem se o primeiro poll vencer a criação.
                    String segredo = lerSegredoInstalacaoIntegrado();
                    String estado = verificarBackendIntegrado(url, segredo);
                    if (estado == null) {
                        autenticado = true;
                        break;
                    }
                    ultimoEstado = estado;
                } catch (java.io.IOException erro) {
                    ultimoEstado = "token_local_indisponivel";
                }
                try { Thread.sleep(300); } catch (InterruptedException interrompido) {
                    Thread.currentThread().interrupt();
                    break;
                }
            }
            boolean servidorAutenticado = autenticado;
            String estadoFinal = ultimoEstado;
            handlerPrincipal.post(() -> {
                if (isFinishing() || webView == null || conexaoAtual != geracaoConexao) return;
                if (servidorAutenticado) {
                    servidorLabel.setText("Servidor neste app");
                    carregarServidorIntegradoAutenticado(url);
                } else {
                    servidorLabel.setText("Servidor local não validado");
                    android.util.Log.w("JarvisBackend", "Gate integrado recusado; categoria=" + estadoFinal);
                    mostrarFalhaServidorIntegrado(url, estadoFinal);
                }
            });
        }, "jarvis-backend-ready").start();
    }

    private void mostrarFalhaServidorIntegrado(String url, String categoria) {
        String detalhe;
        if ("sem_resposta".equals(categoria)) {
            detalhe = "Nenhum servidor respondeu em 127.0.0.1:" + PORTA_SERVIDOR_EMBUTIDO + ". O servidor integrado pode ter parado durante a inicialização.";
        } else if ("tempo_esgotado".equals(categoria)) {
            detalhe = "O servidor local não respondeu a tempo. A inicialização pode ter travado ou estar muito lenta.";
        } else if ("token_recusado".equals(categoria)) {
            detalhe = "Um backend respondeu, mas não reconheceu a sessão privada desta instalação.";
        } else if ("auth_nao_exigida".equals(categoria)) {
            detalhe = "A porta respondeu com um backend sem a autenticação obrigatória do JARVIS; pode ser outro servidor local.";
        } else if (categoria != null && categoria.startsWith("http_")) {
            detalhe = "O servidor respondeu com HTTP " + categoria.substring(5) + ", sem confirmar a sessão desta instalação.";
        } else if ("token_local_indisponivel".equals(categoria)) {
            detalhe = "O arquivo privado de autenticação ainda não foi criado pelo servidor integrado.";
        } else if ("resposta_invalida".equals(categoria)) {
            detalhe = "A resposta da porta local não tinha o formato esperado do JARVIS.";
        } else {
            detalhe = "O servidor integrado não confirmou a sessão privada desta instalação (" + categoria + ").";
        }
        new AlertDialog.Builder(this)
                .setTitle("Servidor local não validado")
                .setMessage(detalhe + "\n\nNão informe o segredo do Termux. Se o Termux não estiver rodando um servidor, toque em Tentar novamente; seus dados não serão apagados.")
                .setPositiveButton("Tentar novamente", (dialog, which) -> conectar(url))
                .setNegativeButton("Fechar", null)
                .show();
    }

    private void carregarServidorIntegradoAutenticado(String url) {
        final String segredo;
        try {
            segredo = lerSegredoInstalacaoIntegrado();
        } catch (Exception erro) {
            servidorLabel.setText("Sessão local indisponível");
            Toast.makeText(this, "O acesso privado do servidor integrado não está disponível. Não informe segredo do Termux.", Toast.LENGTH_LONG).show();
            android.util.Log.e("JarvisBackend", "Segredo privado do servidor integrado indisponível", erro);
            return;
        }
        CookieManager cookies = CookieManager.getInstance();
        cookies.setAcceptCookie(true);
        String valor = "jarvis_install=" + segredo + "; Path=/; HttpOnly; SameSite=Strict"
                + (url.startsWith("https://") ? "; Secure" : "");
        cookies.setCookie(url, valor, sucesso -> handlerPrincipal.post(() -> {
            if (webView == null || isFinishing()) return;
            String armazenados = cookies.getCookie(url);
            boolean cookiePrivadoPresente = armazenados != null && armazenados.contains("jarvis_install=" + segredo);
            if (!Boolean.TRUE.equals(sucesso) || !cookiePrivadoPresente) {
                servidorLabel.setText("Sessão local não configurada");
                Toast.makeText(this,
                        "O Android não conseguiu ativar a sessão privada. Não digite o segredo do Termux; tente reiniciar o JARVIS.",
                        Toast.LENGTH_LONG).show();
                return;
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
        if (requestCode == PEDIR_MICROFONE_ESCUTA_CONTINUA) {
            boolean permitido = grantResults.length > 0 && grantResults[0] == PackageManager.PERMISSION_GRANTED;
            if (permitido) solicitarPermissaoNotificacaoEIniciarEscuta();
            else {
                JarvisListeningService.recordScreenDiagnostic(this, "Bloqueada", "Permissão de microfone negada; a escuta contínua não foi iniciada.");
                Toast.makeText(this, "Permissão de microfone necessária. A escuta não foi iniciada.", Toast.LENGTH_LONG).show();
            }
            return;
        }
        if (requestCode == PEDIR_NOTIFICACOES_ESCUTA_CONTINUA) {
            boolean permitido = grantResults.length > 0 && grantResults[0] == PackageManager.PERMISSION_GRANTED;
            if (permitido) iniciarEscutaContinua();
            else {
                JarvisListeningService.recordScreenDiagnostic(this, "Bloqueada", "Permissão de notificações negada; a escuta não foi iniciada para preservar a notificação fixa de controle.");
                Toast.makeText(this, "Permita notificações para iniciar a escuta com controle visível.", Toast.LENGTH_LONG).show();
            }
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
        if (requestCode == PEDIR_ASSISTENTE_DIGITAL) {
            RoleManager roles = (RoleManager) getSystemService(ROLE_SERVICE);
            boolean selecionado = roles != null && roles.isRoleHeld(RoleManager.ROLE_ASSISTANT);
            Toast.makeText(this, selecionado
                    ? "JARVIS definido como assistente digital padrão."
                    : "O Android não definiu o JARVIS como assistente digital.", Toast.LENGTH_LONG).show();
            return;
        }
        if (requestCode == PEDIR_ARQUIVO_PARA_ANALISE && resultCode == RESULT_OK && data != null && data.getData() != null) {
            analisarArquivoLocal(data.getData());
            return;
        }
        if (requestCode == PEDIR_MIDIA_PARA_TRANSCRICAO && resultCode == RESULT_OK && data != null && data.getData() != null) {
            if (ponteDeVoz != null) ponteDeVoz.transcreverArquivoSelecionado(data.getData());
        }
    }

    void abrirSeletorDeMidiaParaTranscricao() {
        if (isFinishing() || isDestroyed()) return;
        Intent seletor = new Intent(Intent.ACTION_OPEN_DOCUMENT);
        seletor.addCategory(Intent.CATEGORY_OPENABLE);
        seletor.setType("video/mp4");
        try {
            startActivityForResult(seletor, PEDIR_MIDIA_PARA_TRANSCRICAO);
        } catch (RuntimeException erro) {
            Toast.makeText(this, "Não consegui abrir o seletor de arquivos do Android.", Toast.LENGTH_LONG).show();
        }
    }

    @Override
    protected void onPause() {
        if (ponteDeVoz != null) ponteDeVoz.setActivityResumed(false);
        super.onPause();
    }

    @Override
    protected void onResume() {
        super.onResume();
        if (ponteDeVoz != null) ponteDeVoz.setActivityResumed(true);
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
        mostrarLembreteDeRevisaoDasMemorias();
        verificarAtualizacaoUmaVez();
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
        // If the user exits JARVIS (Back/close), stop its foreground microphone
        // session. Merely switching to an approved external app does not finish this Activity.
        if (isFinishing() && JarvisListeningService.isRunning(this)) JarvisListeningService.stopFromUser(this, "activity_exit");
        if (ponteDeVoz != null) ponteDeVoz.destruir();
        if (webView != null) {
            webView.stopLoading();
            webView.removeJavascriptInterface("jarvisAndroidVoice");
            webView.destroy();
        }
        if (atividadeAtiva == this) atividadeAtiva = null;
        super.onDestroy();
    }

    private int dp(int valor) {
        return Math.round(valor * getResources().getDisplayMetrics().density);
    }
}
