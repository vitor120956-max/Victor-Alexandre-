package com.vitoralexandre.jarvis;

import android.accessibilityservice.AccessibilityServiceInfo;
import android.app.Activity;
import android.app.AlertDialog;
import android.content.ComponentName;
import android.content.Intent;
import android.content.pm.PackageManager;
import android.graphics.Color;
import android.net.Uri;
import android.os.Bundle;
import android.provider.Settings;
import android.text.InputType;
import android.view.Gravity;
import android.view.ViewGroup;
import android.view.accessibility.AccessibilityManager;
import android.webkit.PermissionRequest;
import android.webkit.SslErrorHandler;
import android.webkit.WebChromeClient;
import android.webkit.WebResourceRequest;
import android.webkit.WebSettings;
import androidx.webkit.WebViewAssetLoader;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import android.widget.Button;
import android.widget.EditText;
import android.widget.LinearLayout;
import android.widget.TextView;
import android.widget.Toast;

import java.util.List;
import java.util.Locale;

/**
 * O próprio JARVIS em uma WebView controlada. A interface e a API continuam
 * vindo do servidor escolhido pelo dono; voz e sessão de Acessibilidade são nativas.
 */
public final class MainActivity extends Activity {
    static final int PEDIR_MICROFONE = 7314;
    private static final int PEDIR_MICROFONE_ACESSIBILIDADE = 7315;
    static final String PREFS = "jarvis-android";
    static final String CHAVE_SERVIDOR = "servidor";
    static final String CHAVE_MODO = "modo";
    static final String MODO_CELULAR = "celular";
    static final String MODO_PC = "pc";
    static final String CHAVE_REVISAO_MEMORIAS = "revisao-memorias-drive-em";
    private static final String URL_APP_LOCAL = "https://appassets.androidplatform.net/assets/jarvis/index.html";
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
    private NativeVoiceBridge ponteDeVoz;
    private NativeSpeechOutput ponteDeSaidaDeVoz;
    private NativeDriveStorageBridge ponteDrive;
    private WebViewAssetLoader assetLoader;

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
        barra.addView(botaoAcessibilidade, new LinearLayout.LayoutParams(ViewGroup.LayoutParams.WRAP_CONTENT, dp(44)));
        raiz.addView(barra, new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT));

        assetLoader = new WebViewAssetLoader.Builder()
                .addPathHandler("/assets/", new WebViewAssetLoader.AssetsPathHandler(this))
                .build();

        webView = new WebView(this);
        webView.setBackgroundColor(COR_FUNDO);
        configurarWebView(webView);
        raiz.addView(webView, new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, 0, 1));
        setContentView(raiz);

        ponteDeVoz = new NativeVoiceBridge(this, webView);
        webView.addJavascriptInterface(ponteDeVoz, "jarvisAndroidVoice");
        ponteDeSaidaDeVoz = new NativeSpeechOutput(this, webView);
        webView.addJavascriptInterface(ponteDeSaidaDeVoz, "jarvisAndroidTts");
        ponteDrive = new NativeDriveStorageBridge(this, webView);
        webView.addJavascriptInterface(ponteDrive, "jarvisAndroidDrive");

        android.content.SharedPreferences preferencias = getSharedPreferences(PREFS, MODE_PRIVATE);
        String salvo = preferencias.getString(CHAVE_SERVIDOR, "");
        String modo = preferencias.getString(CHAVE_MODO, salvo.isEmpty() ? MODO_CELULAR : MODO_PC);
        if (MODO_PC.equals(modo) && !salvo.isEmpty()) {
            conectar(salvo);
        } else {
            carregarModoCelular();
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
            public android.webkit.WebResourceResponse shouldInterceptRequest(WebView target, WebResourceRequest request) {
                return assetLoader.shouldInterceptRequest(request.getUrl());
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

    private void verificarAtualizacaoUmaVez() {
        if (verificacaoAtualizacaoIniciada || isFinishing() || dialogoServidorAberto || dialogoMemoriaAberto) return;
        verificacaoAtualizacaoIniciada = true;
        AppUpdater.verificarAoAbrir(this);
    }

    private void mostrarDialogoDoServidor() {
        EditText campo = new EditText(this);
        campo.setSingleLine(true);
        campo.setInputType(InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_VARIATION_URI);
        campo.setHint("http://IP-DO-PC:8000");
        campo.setText(getSharedPreferences(PREFS, MODE_PRIVATE).getString(CHAVE_SERVIDOR, ""));
        campo.setSelectAllOnFocus(true);

        AlertDialog dialogo = new AlertDialog.Builder(this)
                .setTitle("Conectar ao JARVIS")
                .setMessage("O JARVIS pode abrir a interface local do celular sem o PC. Para usar também o servidor do PC, informe o endereço dele (por exemplo, http://192.168.15.8:8000). A fala continua sendo reconhecida no aparelho.")
                .setView(campo)
                .setPositiveButton("Conectar ao PC", null)
                .setNegativeButton("Usar só o celular", (dialog, which) -> confirmarModoCelular())
                .create();
        dialogo.setOnShowListener(ignored -> dialogo.getButton(AlertDialog.BUTTON_POSITIVE).setOnClickListener(view -> {
            String informado = campo.getText().toString().trim();
            if (!urlDeServidorPermitida(informado)) {
                campo.setError("Use HTTPS ou um endereço HTTP da rede local do PC.");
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

    private void confirmarModoCelular() {
        android.content.SharedPreferences preferencias = getSharedPreferences(PREFS, MODE_PRIVATE);
        String servidorSalvo = preferencias.getString(CHAVE_SERVIDOR, "");
        String modoSalvo = preferencias.getString(CHAVE_MODO, servidorSalvo.isEmpty() ? MODO_CELULAR : MODO_PC);
        if (!MODO_PC.equals(modoSalvo) || servidorSalvo.isEmpty()) {
            carregarModoCelular();
            return;
        }
        new AlertDialog.Builder(this)
                .setTitle("Trocar para o armazenamento local")
                .setMessage("O modo celular usa uma origem segura própria do APK. Por isso, os dados locais guardados pela interface no endereço do PC não aparecem automaticamente aqui; eles continuam no modo PC. Antes de trocar, exporte um backup se quiser levar esses dados. Quer abrir o modo celular mesmo assim?")
                .setPositiveButton("Abrir modo celular", (dialog, which) -> carregarModoCelular())
                .setNegativeButton("Continuar no PC", null)
                .show();
    }

    private void carregarModoCelular() {
        origemConfiavel = Uri.parse("https://appassets.androidplatform.net");
        getSharedPreferences(PREFS, MODE_PRIVATE).edit().putString(CHAVE_MODO, MODO_CELULAR).apply();
        servidorLabel.setText("Modo celular");
        webView.loadUrl(URL_APP_LOCAL);
    }

    private void conectar(String valor) {
        if (!urlDeServidorPermitida(valor)) {
            Toast.makeText(this, "Endereço do servidor inválido.", Toast.LENGTH_LONG).show();
            mostrarDialogoDoServidor();
            return;
        }
        Uri uri = Uri.parse(valor);
        origemConfiavel = uri;
        getSharedPreferences(PREFS, MODE_PRIVATE).edit()
                .putString(CHAVE_SERVIDOR, valor)
                .putString(CHAVE_MODO, MODO_PC)
                .apply();
        servidorLabel.setText("PC · " + uri.getHost() + (uri.getPort() > 0 ? ":" + uri.getPort() : ""));
        webView.loadUrl(valor);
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
    protected void onActivityResult(int requestCode, int resultCode, Intent data) {
        super.onActivityResult(requestCode, resultCode, data);
        if ((requestCode == NativeDriveStorageBridge.REQUEST_PICK_DRIVE_FOLDER
                || requestCode == NativeDriveStorageBridge.REQUEST_CREATE_DRIVE_FOLDER) && ponteDrive != null) {
            ponteDrive.onFolderPickerResult(requestCode, resultCode, data);
        }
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
    protected void onResume() {
        super.onResume();
        atualizarBotaoAcessibilidade();
        if (AppUpdater.retomarInstalacaoSeAutorizada(this)) return;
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
        if (ponteDeSaidaDeVoz != null) ponteDeSaidaDeVoz.destruir();
        if (webView != null) {
            webView.stopLoading();
            webView.removeJavascriptInterface("jarvisAndroidVoice");
            webView.removeJavascriptInterface("jarvisAndroidTts");
            webView.destroy();
        }
        super.onDestroy();
    }

    private int dp(int valor) {
        return Math.round(valor * getResources().getDisplayMetrics().density);
    }
}
