package com.vitoralexandre.jarvis;

import android.app.Activity;
import android.app.AlertDialog;
import android.graphics.Color;
import android.net.Uri;
import android.os.Bundle;
import android.text.InputType;
import android.view.Gravity;
import android.view.ViewGroup;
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

import java.util.Locale;

/**
 * O próprio JARVIS em uma WebView controlada. A interface e a API continuam
 * vindo do servidor JARVIS informado pelo dono; só a captação de voz é nativa.
 */
public final class MainActivity extends Activity {
    static final int PEDIR_MICROFONE = 7314;
    private static final String PREFS = "jarvis-android";
    private static final String CHAVE_SERVIDOR = "servidor";
    private static final int COR_FUNDO = Color.rgb(10, 13, 12);

    private WebView webView;
    private TextView servidorLabel;
    private Uri origemConfiavel;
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

    private void mostrarDialogoDoServidor() {
        EditText campo = new EditText(this);
        campo.setSingleLine(true);
        campo.setInputType(InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_VARIATION_URI);
        campo.setHint("http://IP-DO-PC:8000");
        campo.setText(getSharedPreferences(PREFS, MODE_PRIVATE).getString(CHAVE_SERVIDOR, ""));
        campo.setSelectAllOnFocus(true);

        AlertDialog dialogo = new AlertDialog.Builder(this)
                .setTitle("Conectar ao JARVIS")
                .setMessage("Digite o endereço do servidor JARVIS no PC. No celular, use o IP local do PC, não localhost (por exemplo, http://192.168.1.20:8000). A fala será reconhecida no aparelho; o texto transcrito segue para esse servidor.")
                .setView(campo)
                .setPositiveButton("Conectar", null)
                .setNegativeButton("Agora não", (dialog, which) -> {
                    if (origemConfiavel == null) {
                        servidorLabel.setText("Servidor não definido");
                    }
                })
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

    private void conectar(String valor) {
        if (!urlDeServidorPermitida(valor)) {
            Toast.makeText(this, "Endereço do servidor inválido.", Toast.LENGTH_LONG).show();
            mostrarDialogoDoServidor();
            return;
        }
        Uri uri = Uri.parse(valor);
        origemConfiavel = uri;
        getSharedPreferences(PREFS, MODE_PRIVATE).edit().putString(CHAVE_SERVIDOR, valor).apply();
        servidorLabel.setText(uri.getHost() + (uri.getPort() > 0 ? ":" + uri.getPort() : ""));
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
    public void onRequestPermissionsResult(int requestCode, String[] permissions, int[] grantResults) {
        super.onRequestPermissionsResult(requestCode, permissions, grantResults);
        if (requestCode == PEDIR_MICROFONE && ponteDeVoz != null) {
            boolean permitido = grantResults.length > 0 && grantResults[0] == android.content.pm.PackageManager.PERMISSION_GRANTED;
            ponteDeVoz.resultadoDaPermissaoDeAudio(permitido);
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
