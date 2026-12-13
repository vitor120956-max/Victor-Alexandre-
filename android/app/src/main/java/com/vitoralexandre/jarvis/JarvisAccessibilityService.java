package com.vitoralexandre.jarvis;

import android.Manifest;
import android.accessibilityservice.AccessibilityService;
import android.accessibilityservice.AccessibilityServiceInfo;
import android.accessibilityservice.GestureDescription;
import android.content.Intent;
import android.graphics.Path;
import android.graphics.PixelFormat;
import android.graphics.Rect;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.os.SystemClock;
import android.speech.RecognitionListener;
import android.speech.RecognizerIntent;
import android.speech.SpeechRecognizer;
import android.speech.tts.TextToSpeech;
import android.speech.tts.Voice;
import android.view.Gravity;
import android.view.View;
import android.view.WindowManager;
import android.view.accessibility.AccessibilityEvent;
import android.view.accessibility.AccessibilityNodeInfo;
import android.view.accessibility.AccessibilityWindowInfo;
import android.widget.Button;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.TextView;
import android.widget.Toast;

import java.text.Normalizer;
import java.util.ArrayList;
import java.util.Collections;
import java.util.LinkedHashMap;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.Set;

/**
 * Sessão explícita de leitura e ações acessíveis do JARVIS.
 *
 * A árvore de acessibilidade só é consultada quando o usuário toca um controle
 * do painel ou pede uma ação por voz. Não há captura de pixels/vídeo, registro
 * em arquivo, envio para a API nem memória persistente. O texto temporário e os
 * rascunhos são apagados ao encerrar a sessão (máximo de cinco minutos).
 */
public final class JarvisAccessibilityService extends AccessibilityService {
    private static final long DURACAO_SESSAO_MS = 5 * 60 * 1000L;
    private static final long VALIDADE_CONFIRMACAO_MS = 90 * 1000L;
    private static final long INTERVALO_HISTORICO_MS = 520L;
    private static final long LIMITE_COMANDO_VOZ_MS = 15000L;
    private static final int MAX_NOS = 600;
    private static final int MAX_TEXTO_TELA = 12000;
    private static final int MAX_HISTORICO_PAGINAS = 60;
    private static final int MAX_HISTORICO_CARACTERES = 3000;
    private static final int MAX_LINHAS_TELA = 160;
    private static final String EXTRA_PREFERIR_OFFLINE = "android.speech.extra.PREFER_OFFLINE";

    private static volatile JarvisAccessibilityService instancia;

    private final Handler principal = new Handler(Looper.getMainLooper());
    private boolean reconhecendo;
    private final Runnable encerrarPorTempo = () -> encerrarSessaoNaUi("Sessão encerrada após cinco minutos.");
    private final Runnable conferirAppEmFoco = this::conferirAppAlvo;
    private final Runnable lerProximaPagina = this::lerProximaPaginaDoHistorico;
    private final Runnable limiteComandoVoz = () -> {
        if (reconhecendo) {
            pararReconhecimento();
            definirEstado("O comando de voz atingiu o limite de 15 segundos; nada foi executado.");
        }
    };

    private volatile boolean sessaoAtiva;
    private long sessaoAte;
    private String pacoteAlvo;
    private String nomeAppAlvo;
    private String cabecalhoHistorico;
    private boolean lendoHistorico;
    private int paginasLidas;
    private int caracteresLidos;
    private int paginasSemNovasLinhas;
    private final Set<String> assinaturasHistorico = new LinkedHashSet<>();
    private final List<List<String>> paginasHistorico = new ArrayList<>();

    private WindowManager gerenciadorDeJanelas;
    private LinearLayout painel;
    private LinearLayout linhaDeBotoesA;
    private LinearLayout linhaDeBotoesB;
    private LinearLayout conteudoPainel;
    private ScrollView areaConteudo;
    private TextView estado;
    private boolean painelExpandido = true;

    private TextToSpeech leitor;
    private boolean leitorPronto;
    private SpeechRecognizer reconhecedor;
    private PendingSend envioPendente;
    private PendingDraft rascunhoPendente;

    private static final class PendingSend {
        final String pacote;
        final String rotuloBotao;
        final String cabecalho;
        final String texto;
        final long expiraEm;

        PendingSend(String pacote, String rotuloBotao, String cabecalho, String texto) {
            this.pacote = pacote;
            this.rotuloBotao = rotuloBotao;
            this.cabecalho = cabecalho;
            this.texto = texto;
            this.expiraEm = SystemClock.elapsedRealtime() + VALIDADE_CONFIRMACAO_MS;
        }
    }

    private static final class PendingDraft {
        final String pacote;
        final String cabecalho;
        final String texto;
        final long expiraEm;

        PendingDraft(String pacote, String cabecalho, String texto) {
            this.pacote = pacote;
            this.cabecalho = cabecalho;
            this.texto = texto;
            this.expiraEm = SystemClock.elapsedRealtime() + VALIDADE_CONFIRMACAO_MS;
        }
    }

    private static final class ClickLabel {
        final String texto;
        int quantidade = 1;

        ClickLabel(String texto) {
            this.texto = texto;
        }
    }

    @Override
    protected void onServiceConnected() {
        super.onServiceConnected();
        instancia = this;
        gerenciadorDeJanelas = (WindowManager) getSystemService(WINDOW_SERVICE);

        AccessibilityServiceInfo info = getServiceInfo();
        if (info != null) {
            info.eventTypes = AccessibilityEvent.TYPE_WINDOW_STATE_CHANGED
                    | AccessibilityEvent.TYPE_WINDOW_CONTENT_CHANGED
                    | AccessibilityEvent.TYPE_WINDOWS_CHANGED;
            info.feedbackType = AccessibilityServiceInfo.FEEDBACK_GENERIC;
            info.notificationTimeout = 180;
            info.flags |= AccessibilityServiceInfo.FLAG_RETRIEVE_INTERACTIVE_WINDOWS;
            setServiceInfo(info);
        }

        leitor = new TextToSpeech(this, resultado -> {
            leitorPronto = resultado == TextToSpeech.SUCCESS && configurarLeitorOffline();
        });
    }

    @Override
    public void onAccessibilityEvent(AccessibilityEvent evento) {
        if (!estaAtiva() || evento == null) return;
        int tipo = evento.getEventType();
        if (tipo == AccessibilityEvent.TYPE_WINDOW_STATE_CHANGED
                || tipo == AccessibilityEvent.TYPE_WINDOWS_CHANGED
                || (tipo == AccessibilityEvent.TYPE_WINDOW_CONTENT_CHANGED && cabecalhoHistorico != null)) {
            principal.removeCallbacks(conferirAppEmFoco);
            principal.postDelayed(conferirAppEmFoco, 220L);
        }
        // Mudanças de conteúdo não são copiadas nem guardadas em segundo plano.
        // O texto só é lido em resposta a um toque ou comando do usuário.
    }

    @Override
    public void onInterrupt() {
        principal.post(() -> encerrarSessaoNaUi("O Android interrompeu o Serviço de Acessibilidade; a sessão foi limpa."));
    }

    @Override
    public void onDestroy() {
        principal.removeCallbacksAndMessages(null);
        encerrarSessaoNaUi("Serviço desconectado.");
        if (leitor != null) {
            leitor.stop();
            leitor.shutdown();
            leitor = null;
        }
        if (instancia == this) instancia = null;
        super.onDestroy();
    }

    public static boolean servicoConectado() {
        return instancia != null;
    }

    public static boolean sessaoEstaAtiva() {
        JarvisAccessibilityService atual = instancia;
        return atual != null && atual.estaAtiva();
    }

    public static boolean iniciarSessao() {
        JarvisAccessibilityService atual = instancia;
        if (atual == null) return false;
        atual.principal.post(atual::iniciarSessaoNaUi);
        return true;
    }

    public static void pararSessao() {
        JarvisAccessibilityService atual = instancia;
        if (atual != null) atual.principal.post(() -> atual.encerrarSessaoNaUi("Sessão parada a pedido do usuário."));
    }

    private boolean estaAtiva() {
        if (!sessaoAtiva) return false;
        if (SystemClock.elapsedRealtime() >= sessaoAte) {
            principal.post(() -> encerrarSessaoNaUi("Sessão encerrada após cinco minutos."));
            return false;
        }
        return true;
    }

    private void iniciarSessaoNaUi() {
        if (instancia != this) return;
        if (sessaoAtiva) encerrarSessaoNaUi("Sessão reiniciada.");
        sessaoAtiva = true;
        sessaoAte = SystemClock.elapsedRealtime() + DURACAO_SESSAO_MS;
        pacoteAlvo = null;
        nomeAppAlvo = null;
        cabecalhoHistorico = null;
        envioPendente = null;
        rascunhoPendente = null;
        limparHistorico();
        principal.removeCallbacks(encerrarPorTempo);
        principal.postDelayed(encerrarPorTempo, DURACAO_SESSAO_MS);
        criarPainel();
        definirEstado("Sessão manual ativa por até cinco minutos. Abra o app desejado e use os controles do JARVIS.");
    }

    private void encerrarSessaoNaUi(String motivo) {
        boolean haviaSessao = sessaoAtiva;
        sessaoAtiva = false;
        sessaoAte = 0L;
        principal.removeCallbacks(encerrarPorTempo);
        principal.removeCallbacks(conferirAppEmFoco);
        principal.removeCallbacks(lerProximaPagina);
        pararReconhecimento();
        if (leitor != null) leitor.stop();
        limparHistorico();
        envioPendente = null;
        rascunhoPendente = null;
        pacoteAlvo = null;
        nomeAppAlvo = null;
        removerPainel();
        if (haviaSessao && motivo != null && !motivo.isEmpty()) {
            Toast.makeText(this, motivo, Toast.LENGTH_SHORT).show();
        }
    }

    private void conferirAppAlvo() {
        if (!estaAtiva() || pacoteAlvo == null) return;
        String atual = pacoteEmPrimeiroPlano();
        if (atual == null) return; // teclado ou janela do sistema: não leia nem clique nela.
        if (!getPackageName().equals(atual) && !pacoteAlvo.equals(atual)) {
            encerrarSessaoNaUi("O app em foco mudou; a sessão foi encerrada e o texto temporário foi apagado.");
            return;
        }
        if (getPackageName().equals(atual)) {
            encerrarSessaoNaUi("Você voltou ao JARVIS; a sessão foi encerrada e o texto temporário foi apagado.");
            return;
        }
        if (cabecalhoHistorico != null) {
            AccessibilityNodeInfo raiz = obterRaizDoPacote(pacoteAlvo);
            if (raiz == null) return;
            String cabecalhoAtual;
            try {
                cabecalhoAtual = detectarCabecalho(raiz);
            } finally {
                raiz.recycle();
            }
            if (!cabecalhoHistorico.equals(cabecalhoAtual)) {
                encerrarSessaoNaUi("O título da conversa mudou; a sessão e o texto temporário foram apagados.");
            }
        }
    }

    private void criarPainel() {
        if (gerenciadorDeJanelas == null || painel != null) return;
        painel = new LinearLayout(this);
        painel.setOrientation(LinearLayout.VERTICAL);
        painel.setPadding(dp(8), dp(6), dp(8), dp(8));
        painel.setBackgroundColor(0xEE101512);
        painel.setElevation(dp(10));

        TextView titulo = new TextView(this);
        titulo.setText("JARVIS · sessão temporária   ▾");
        titulo.setTextColor(0xFFFFFFFF);
        titulo.setTextSize(13);
        titulo.setPadding(dp(8), dp(5), dp(8), dp(5));
        titulo.setOnClickListener(view -> alternarPainel());
        painel.addView(titulo, new LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.WRAP_CONTENT));

        estado = new TextView(this);
        estado.setTextColor(0xFFE0E8E2);
        estado.setTextSize(11);
        estado.setMaxLines(2);
        estado.setPadding(dp(8), dp(2), dp(8), dp(5));
        painel.addView(estado, new LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.WRAP_CONTENT));

        linhaDeBotoesA = new LinearLayout(this);
        linhaDeBotoesA.setOrientation(LinearLayout.HORIZONTAL);
        linhaDeBotoesB = new LinearLayout(this);
        linhaDeBotoesB.setOrientation(LinearLayout.HORIZONTAL);
        painel.addView(linhaDeBotoesA, new LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.WRAP_CONTENT));
        painel.addView(linhaDeBotoesB, new LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.WRAP_CONTENT));

        adicionarBotao(linhaDeBotoesA, "Falar", this::iniciarComandoDeVoz);
        adicionarBotao(linhaDeBotoesA, "Ler tela", this::lerTelaAtual);
        adicionarBotao(linhaDeBotoesA, "Histórico", this::confirmarLeituraDoHistorico);
        adicionarBotao(linhaDeBotoesB, "Pausar", () -> controlarReproducao(false));
        adicionarBotao(linhaDeBotoesB, "Próximo", this::avancarConteudo);
        adicionarBotao(linhaDeBotoesB, "Ações", this::mostrarAcoesAcessiveis);
        adicionarBotao(linhaDeBotoesB, "Parar", () -> encerrarSessaoNaUi("Sessão parada a pedido do usuário."));

        areaConteudo = new ScrollView(this);
        areaConteudo.setFillViewport(true);
        areaConteudo.setVisibility(View.GONE);
        conteudoPainel = new LinearLayout(this);
        conteudoPainel.setOrientation(LinearLayout.VERTICAL);
        conteudoPainel.setPadding(dp(6), dp(5), dp(6), dp(5));
        areaConteudo.addView(conteudoPainel, new ScrollView.LayoutParams(
                ScrollView.LayoutParams.MATCH_PARENT, ScrollView.LayoutParams.WRAP_CONTENT));
        painel.addView(areaConteudo, new LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.MATCH_PARENT, dp(180)));

        int largura = Math.min(getResources().getDisplayMetrics().widthPixels - dp(12), dp(440));
        WindowManager.LayoutParams parametros = new WindowManager.LayoutParams(
                Math.max(dp(280), largura),
                WindowManager.LayoutParams.WRAP_CONTENT,
                WindowManager.LayoutParams.TYPE_ACCESSIBILITY_OVERLAY,
                WindowManager.LayoutParams.FLAG_NOT_FOCUSABLE
                        | WindowManager.LayoutParams.FLAG_NOT_TOUCH_MODAL
                        | WindowManager.LayoutParams.FLAG_LAYOUT_IN_SCREEN,
                PixelFormat.TRANSLUCENT);
        parametros.gravity = Gravity.TOP | Gravity.CENTER_HORIZONTAL;
        parametros.y = dp(44);
        try {
            gerenciadorDeJanelas.addView(painel, parametros);
            painelExpandido = true;
        } catch (RuntimeException erro) {
            painel = null;
            linhaDeBotoesA = null;
            linhaDeBotoesB = null;
            estado = null;
            areaConteudo = null;
            conteudoPainel = null;
            encerrarSessaoNaUi("O Android não permitiu abrir o painel de interação.");
        }
    }

    private void adicionarBotao(LinearLayout linha, String rotulo, Runnable acao) {
        Button botao = new Button(this);
        botao.setText(rotulo);
        botao.setAllCaps(false);
        botao.setTextSize(10);
        botao.setMinWidth(0);
        botao.setMinimumWidth(0);
        botao.setMinHeight(dp(36));
        botao.setPadding(dp(2), 0, dp(2), 0);
        botao.setOnClickListener(view -> {
            if (estaAtiva()) acao.run();
        });
        linha.addView(botao, new LinearLayout.LayoutParams(0, dp(42), 1f));
    }

    private void alternarPainel() {
        if (painel == null) return;
        painelExpandido = !painelExpandido;
        int visibilidade = painelExpandido ? View.VISIBLE : View.GONE;
        if (estado != null) estado.setVisibility(visibilidade);
        if (linhaDeBotoesA != null) linhaDeBotoesA.setVisibility(visibilidade);
        if (linhaDeBotoesB != null) linhaDeBotoesB.setVisibility(visibilidade);
        if (areaConteudo != null && !painelExpandido) areaConteudo.setVisibility(View.GONE);
    }

    private void removerPainel() {
        if (painel != null && gerenciadorDeJanelas != null) {
            try {
                gerenciadorDeJanelas.removeViewImmediate(painel);
            } catch (RuntimeException ignorado) {
                // A janela pode já ter sido removida pelo sistema.
            }
        }
        painel = null;
        linhaDeBotoesA = null;
        linhaDeBotoesB = null;
        conteudoPainel = null;
        areaConteudo = null;
        estado = null;
    }

    private void definirEstado(String mensagem) {
        if (estado != null) estado.setText(mensagem);
    }

    private void mostrarPainel(String titulo, String mensagem) {
        if (painel == null || conteudoPainel == null || areaConteudo == null) return;
        painelExpandido = true;
        if (estado != null) estado.setVisibility(View.VISIBLE);
        if (linhaDeBotoesA != null) linhaDeBotoesA.setVisibility(View.VISIBLE);
        if (linhaDeBotoesB != null) linhaDeBotoesB.setVisibility(View.VISIBLE);
        areaConteudo.setVisibility(View.VISIBLE);
        conteudoPainel.removeAllViews();

        TextView cabecalho = new TextView(this);
        cabecalho.setText(titulo);
        cabecalho.setTextColor(0xFFFFFFFF);
        cabecalho.setTextSize(13);
        cabecalho.setPadding(dp(5), dp(5), dp(5), dp(6));
        conteudoPainel.addView(cabecalho);

        TextView corpo = new TextView(this);
        corpo.setText(mensagem);
        corpo.setTextColor(0xFFE6EDE8);
        corpo.setTextSize(12);
        corpo.setTextIsSelectable(false);
        corpo.setPadding(dp(5), dp(3), dp(5), dp(8));
        conteudoPainel.addView(corpo);
    }

    private void adicionarBotaoAoPainel(String rotulo, Runnable acao) {
        if (conteudoPainel == null) return;
        Button botao = new Button(this);
        botao.setText(rotulo);
        botao.setAllCaps(false);
        botao.setTextSize(12);
        botao.setMinHeight(dp(42));
        botao.setOnClickListener(view -> {
            if (estaAtiva()) acao.run();
        });
        conteudoPainel.addView(botao, new LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.WRAP_CONTENT));
    }

    private void lerTelaAtual() {
        AccessibilityNodeInfo raiz = obterRaizDoAppAlvo();
        if (raiz == null) return;
        String texto;
        try {
            texto = extrairTextoVisivel(raiz, MAX_TEXTO_TELA);
        } finally {
            raiz.recycle();
        }
        if (texto.trim().isEmpty()) {
            definirEstado("O app não expôs texto acessível nesta tela; não usei captura de imagem.");
            return;
        }
        definirEstado("Texto acessível temporário. Ele fica neste painel e não é enviado ou salvo.");
        mostrarPainel("Texto acessível da tela · temporário", texto);
        if (leitorPronto) adicionarBotaoAoPainel("Ler em voz alta no aparelho", () -> falarEmPartes(texto));
        adicionarBotaoAoPainel("Apagar texto da tela", () -> {
            mostrarPainel("Texto apagado", "O texto desta tela foi removido do painel.");
            definirEstado("Texto temporário apagado.");
        });
        if (leitorPronto) falarEmPartes(texto);
    }

    private boolean configurarLeitorOffline() {
        if (leitor == null) return false;
        Set<Voice> vozes = leitor.getVoices();
        if (vozes == null) return false;
        Voice vozPortugues = null;
        for (Voice voz : vozes) {
            if (voz == null || voz.isNetworkConnectionRequired() || voz.getLocale() == null) continue;
            Locale idioma = voz.getLocale();
            if (!"pt".equalsIgnoreCase(idioma.getLanguage())) continue;
            if ("BR".equalsIgnoreCase(idioma.getCountry())) {
                vozPortugues = voz;
                break;
            }
            if (vozPortugues == null) vozPortugues = voz;
        }
        if (vozPortugues == null) return false;
        try {
            return leitor.setVoice(vozPortugues) == TextToSpeech.SUCCESS;
        } catch (RuntimeException erro) {
            return false;
        }
    }

    private void falarEmPartes(String texto) {
        if (leitor == null || !leitorPronto) {
            definirEstado("Não há voz offline em português instalada. Não usei síntese online.");
            return;
        }
        leitor.stop();
        List<String> partes = dividirTexto(texto, 2600);
        for (int i = 0; i < partes.size(); i++) {
            leitor.speak(partes.get(i), i == 0 ? TextToSpeech.QUEUE_FLUSH : TextToSpeech.QUEUE_ADD,
                    null, "jarvis-accessibility-" + i);
        }
    }

    private List<String> dividirTexto(String texto, int limite) {
        List<String> partes = new ArrayList<>();
        String restante = texto == null ? "" : texto.trim();
        while (!restante.isEmpty()) {
            if (restante.length() <= limite) {
                partes.add(restante);
                break;
            }
            int corte = restante.lastIndexOf('\n', limite);
            if (corte < limite / 2) corte = restante.lastIndexOf(' ', limite);
            if (corte < limite / 2) corte = limite;
            partes.add(restante.substring(0, corte).trim());
            restante = restante.substring(corte).trim();
        }
        return partes;
    }

    private void iniciarComandoDeVoz() {
        if (checkSelfPermission(Manifest.permission.RECORD_AUDIO) != android.content.pm.PackageManager.PERMISSION_GRANTED) {
            definirEstado("Comando de voz indisponível: permita o microfone no JARVIS. Os botões continuam funcionando.");
            return;
        }
        if (android.os.Build.VERSION.SDK_INT < 31 || !SpeechRecognizer.isOnDeviceRecognitionAvailable(this)) {
            definirEstado("Este aparelho não oferece reconhecimento de fala local disponível. Não usei serviço online.");
            return;
        }
        pararReconhecimento();
        try {
            reconhecedor = SpeechRecognizer.createOnDeviceSpeechRecognizer(this);
            reconhecedor.setRecognitionListener(new RecognitionListener() {
                @Override public void onReadyForSpeech(Bundle params) { definirEstado("Ouvindo um comando curto no aparelho…"); }
                @Override public void onBeginningOfSpeech() { }
                @Override public void onRmsChanged(float rmsdB) { }
                @Override public void onBufferReceived(byte[] buffer) { }
                @Override public void onEndOfSpeech() { definirEstado("Interpretando localmente…"); }
                @Override public void onError(int error) {
                    reconhecendo = false;
                    definirEstado("Não consegui reconhecer o comando offline; nada foi executado.");
                    pararReconhecimento();
                }
                @Override public void onResults(Bundle resultados) {
                    reconhecendo = false;
                    ArrayList<String> frases = resultados == null ? null
                            : resultados.getStringArrayList(SpeechRecognizer.RESULTS_RECOGNITION);
                    String frase = frases == null || frases.isEmpty() ? "" : frases.get(0);
                    pararReconhecimento();
                    if (frase.trim().isEmpty()) {
                        definirEstado("Não reconheci uma ordem; nada foi executado.");
                        return;
                    }
                    interpretarComando(frase);
                }
                @Override public void onPartialResults(Bundle partialResults) { }
                @Override public void onEvent(int eventType, Bundle params) { }
            });
            Intent pedido = new Intent(RecognizerIntent.ACTION_RECOGNIZE_SPEECH);
            pedido.putExtra(RecognizerIntent.EXTRA_LANGUAGE_MODEL, RecognizerIntent.LANGUAGE_MODEL_FREE_FORM);
            pedido.putExtra(RecognizerIntent.EXTRA_LANGUAGE, "pt-BR");
            pedido.putExtra(RecognizerIntent.EXTRA_PARTIAL_RESULTS, false);
            pedido.putExtra(RecognizerIntent.EXTRA_MAX_RESULTS, 1);
            pedido.putExtra(EXTRA_PREFERIR_OFFLINE, true);
            reconhecendo = true;
            reconhecedor.startListening(pedido);
            principal.postDelayed(limiteComandoVoz, LIMITE_COMANDO_VOZ_MS);
        } catch (RuntimeException erro) {
            reconhecendo = false;
            pararReconhecimento();
            definirEstado("Não consegui iniciar o reconhecimento local; nada foi executado.");
        }
    }

    private void pararReconhecimento() {
        principal.removeCallbacks(limiteComandoVoz);
        if (reconhecedor == null) return;
        try {
            if (reconhecendo) reconhecedor.cancel();
        } catch (RuntimeException ignorado) {
            // O reconhecedor pode já ter encerrado.
        }
        try {
            reconhecedor.destroy();
        } catch (RuntimeException ignorado) {
            // Não há ação adicional necessária.
        }
        reconhecedor = null;
        reconhecendo = false;
    }

    private void interpretarComando(String frase) {
        if (!estaAtiva()) return;
        String comando = normalizar(frase);
        definirEstado("Comando ouvido no aparelho: " + limitar(frase.trim(), 100));

        if (contemAlgum(comando, "encerrar sessao", "parar sessao", "parar jarvis", "fechar leitura")) {
            encerrarSessaoNaUi("Sessão parada a pedido do usuário.");
            return;
        }
        if (contemAlgum(comando, "ler historico", "ler conversa", "leia a conversa", "historico desta conversa")) {
            confirmarLeituraDoHistorico();
            return;
        }
        if (contemAlgum(comando, "ler tela", "leia a tela", "ler esta tela", "o que aparece na tela", "o que tem na tela")) {
            lerTelaAtual();
            return;
        }
        if (comando.startsWith("escrever mensagem ") || comando.startsWith("redigir mensagem ")
                || comando.startsWith("preparar mensagem ") || comando.startsWith("enviar mensagem ")) {
            int separador = frase.indexOf(' ');
            String texto = separador < 0 ? "" : frase.substring(separador + 1).trim();
            texto = removerPrefixoMensagem(texto);
            if (normalizar(texto).startsWith("para ")) {
                definirEstado("Não troco de contato automaticamente. Abra o chat correto e repita ‘escrever mensagem’ seguido somente do texto.");
            } else if (texto.isEmpty()) {
                definirEstado("Diga: ‘escrever mensagem’ seguido do texto. O envio nunca é automático.");
            } else {
                confirmarInsercaoDeRascunho(texto);
            }
            return;
        }
        if (comando.startsWith("clicar ") || comando.startsWith("toque em ")) {
            int separador = frase.indexOf(' ');
            String rotulo = separador < 0 ? "" : frase.substring(separador + 1).trim();
            if (normalizar(rotulo).startsWith("em ")) rotulo = rotulo.substring(3).trim();
            clicarPorRotulo(rotulo);
            return;
        }
        if (contemAlgum(comando, "proximo video", "proximo", "avancar video", "passar video", "deslizar para cima")) {
            avancarConteudo();
            return;
        }
        if (contemAlgum(comando, "pausar", "pause", "pausar video", "pausar filme")) {
            controlarReproducao(false);
            return;
        }
        if (contemAlgum(comando, "retomar", "reproduzir", "dar play", "continuar video")) {
            controlarReproducao(true);
            return;
        }
        if (comando.equals("cancelar")) {
            cancelarAcaoPendente();
            return;
        }
        definirEstado("Não reconheci essa ordem. Tente: ler tela, ler histórico, pausar, próximo, clicar [rótulo] ou escrever mensagem [texto].");
    }

    private String removerPrefixoMensagem(String texto) {
        String limpo = texto.trim();
        String normalizado = normalizar(limpo);
        String[] prefixos = {"mensagem: ", "mensagem ", "dizendo ", "texto: "};
        for (String prefixo : prefixos) {
            if (normalizado.startsWith(prefixo)) {
                return limpo.substring(Math.min(prefixo.length(), limpo.length())).trim();
            }
        }
        return limpo;
    }

    private void avancarConteudo() {
        AccessibilityNodeInfo raiz = obterRaizDoAppAlvo();
        if (raiz == null) return;
        raiz.recycle();
        if (android.os.Build.VERSION.SDK_INT < 24) {
            definirEstado("O Android não oferece o gesto de deslizar nesta versão.");
            return;
        }
        int largura = getResources().getDisplayMetrics().widthPixels;
        int altura = getResources().getDisplayMetrics().heightPixels;
        Path caminho = new Path();
        caminho.moveTo(largura * 0.52f, altura * 0.82f);
        caminho.lineTo(largura * 0.52f, altura * 0.30f);
        GestureDescription gesto = new GestureDescription.Builder()
                .addStroke(new GestureDescription.StrokeDescription(caminho, 0, 360))
                .build();
        boolean enviado = dispatchGesture(gesto, new GestureResultCallback() {
            @Override public void onCompleted(GestureDescription description) {
                definirEstado("Gesto de avançar concluído no app selecionado.");
            }
            @Override public void onCancelled(GestureDescription description) {
                definirEstado("O app cancelou o gesto; nada mais foi tentado.");
            }
        }, principal);
        if (!enviado) definirEstado("O Android não aceitou o gesto; nada foi avançado.");
    }

    private void controlarReproducao(boolean retomar) {
        AccessibilityNodeInfo raiz = obterRaizDoAppAlvo();
        if (raiz == null) return;
        try {
            List<AccessibilityNodeInfo> correspondencias = encontrarBotoesSemanticos(raiz, retomar);
            if (correspondencias.isEmpty()) {
                definirEstado(retomar
                        ? "Não encontrei um botão acessível de reproduzir; nada foi clicado."
                        : "Não encontrei um botão acessível de pausar; nada foi clicado.");
                return;
            }
            if (correspondencias.size() > 1) {
                definirEstado("Há mais de um controle de reprodução; não cliquei para evitar o alvo errado.");
                reciclar(correspondencias);
                return;
            }
            AccessibilityNodeInfo alvo = correspondencias.get(0);
            boolean clicou = alvo.performAction(AccessibilityNodeInfo.ACTION_CLICK);
            alvo.recycle();
            definirEstado(clicou
                    ? (retomar ? "Reprodução acionada." : "Pausa acionada.")
                    : "O app recusou o clique acessível; nada mais foi tentado.");
        } finally {
            raiz.recycle();
        }
    }

    private List<AccessibilityNodeInfo> encontrarBotoesSemanticos(AccessibilityNodeInfo raiz, boolean retomar) {
        List<AccessibilityNodeInfo> encontrados = new ArrayList<>();
        visitarBotoes(raiz, encontrados, new int[]{0}, 0, retomar);
        return encontrados;
    }

    private void visitarBotoes(AccessibilityNodeInfo no, List<AccessibilityNodeInfo> encontrados,
                              int[] contagem, int profundidade, boolean retomar) {
        if (no == null || contagem[0]++ >= MAX_NOS || profundidade > 40 || encontrados.size() > 2) return;
        if (no.isVisibleToUser() && no.isEnabled() && no.isClickable() && !no.isPassword()) {
            String rotulo = rotuloDoNo(no);
            String chave = normalizar(rotulo);
            boolean corresponde = retomar
                    ? chave.contains("play") || chave.contains("reproduzir") || chave.contains("retomar")
                    : chave.contains("pause") || chave.contains("pausar") || chave.contains("pausa");
            if (corresponde && !rotulo.isEmpty()) adicionarNoUnico(encontrados, no);
        }
        for (int i = 0; i < no.getChildCount() && encontrados.size() <= 2; i++) {
            AccessibilityNodeInfo filho = no.getChild(i);
            if (filho == null) continue;
            try {
                visitarBotoes(filho, encontrados, contagem, profundidade + 1, retomar);
            } finally {
                filho.recycle();
            }
        }
    }

    private void mostrarAcoesAcessiveis() {
        AccessibilityNodeInfo raiz = obterRaizDoAppAlvo();
        if (raiz == null) return;
        Map<String, ClickLabel> rotulos = new LinkedHashMap<>();
        try {
            recolherRotulosClicaveis(raiz, rotulos, new int[]{0}, 0);
        } finally {
            raiz.recycle();
        }
        if (rotulos.isEmpty()) {
            definirEstado("Não encontrei controles com rótulos acessíveis nesta tela.");
            return;
        }
        mostrarPainel("Controles acessíveis", "Selecione o rótulo exato. Ações de apagar, pagar, transferir, ligar e semelhantes são bloqueadas.");
        int mostrados = 0;
        for (ClickLabel item : rotulos.values()) {
            if (mostrados >= 14) break;
            if (acaoBloqueada(item.texto)) continue;
            String rotulo = item.texto;
            if (item.quantidade > 1) {
                adicionarBotaoAoPainel(rotulo + " · repetido, não clicável", () -> definirEstado("O rótulo aparece mais de uma vez; não cliquei."));
            } else {
                adicionarBotaoAoPainel(rotulo, () -> clicarPorRotulo(rotulo));
            }
            mostrados++;
        }
        if (mostrados == 0) {
            adicionarBotaoAoPainel("Nenhuma ação permitida encontrada", () -> definirEstado("Nada foi clicado."));
        }
    }

    private void recolherRotulosClicaveis(AccessibilityNodeInfo no, Map<String, ClickLabel> rotulos,
                                           int[] contagem, int profundidade) {
        if (no == null || contagem[0]++ >= MAX_NOS || profundidade > 40 || rotulos.size() >= 40) return;
        if (no.isVisibleToUser() && no.isEnabled() && no.isClickable() && !no.isPassword()) {
            String rotulo = rotuloDoNo(no).trim();
            if (!rotulo.isEmpty() && rotulo.length() <= 80) {
                String chave = normalizar(rotulo);
                ClickLabel existente = rotulos.get(chave);
                if (existente == null) rotulos.put(chave, new ClickLabel(rotulo));
                else existente.quantidade++;
            }
        }
        for (int i = 0; i < no.getChildCount() && rotulos.size() < 40; i++) {
            AccessibilityNodeInfo filho = no.getChild(i);
            if (filho == null) continue;
            try {
                recolherRotulosClicaveis(filho, rotulos, contagem, profundidade + 1);
            } finally {
                filho.recycle();
            }
        }
    }

    private void clicarPorRotulo(String rotulo) {
        String consultado = rotulo == null ? "" : rotulo.trim();
        if (consultado.isEmpty()) return;
        if (acaoBloqueada(consultado)) {
            definirEstado("Esse tipo de ação está bloqueado nesta versão; nada foi clicado.");
            return;
        }
        if (acaoDeEnvioOuPublicacao(consultado)) {
            pedirConfirmacaoDeEnvio(consultado);
            return;
        }
        AccessibilityNodeInfo raiz = obterRaizDoAppAlvo();
        if (raiz == null) return;
        try {
            List<AccessibilityNodeInfo> alvos = encontrarBotoesPorRotulo(raiz, consultado);
            if (alvos.isEmpty()) {
                definirEstado("Não encontrei um controle acessível com esse rótulo; nada foi clicado.");
            } else if (alvos.size() > 1) {
                definirEstado("O rótulo não é único nesta tela; nada foi clicado.");
                reciclar(alvos);
            } else {
                AccessibilityNodeInfo alvo = alvos.get(0);
                boolean sucesso = alvo.performAction(AccessibilityNodeInfo.ACTION_CLICK);
                alvo.recycle();
                definirEstado(sucesso ? "Clique acessível executado." : "O app recusou o clique; nada mais foi tentado.");
            }
        } finally {
            raiz.recycle();
        }
    }

    private List<AccessibilityNodeInfo> encontrarBotoesPorRotulo(AccessibilityNodeInfo raiz, String rotulo) {
        List<AccessibilityNodeInfo> encontrados = new ArrayList<>();
        String consultado = normalizar(rotulo);
        visitarBotoesPorRotulo(raiz, consultado, encontrados, new int[]{0}, 0);
        return encontrados;
    }

    private void visitarBotoesPorRotulo(AccessibilityNodeInfo no, String consultado,
                                        List<AccessibilityNodeInfo> encontrados, int[] contagem, int profundidade) {
        if (no == null || contagem[0]++ >= MAX_NOS || profundidade > 40 || encontrados.size() > 2) return;
        if (no.isVisibleToUser() && no.isEnabled() && no.isClickable() && !no.isPassword()) {
            if (normalizar(rotuloDoNo(no)).equals(consultado)) adicionarNoUnico(encontrados, no);
        }
        for (int i = 0; i < no.getChildCount() && encontrados.size() <= 2; i++) {
            AccessibilityNodeInfo filho = no.getChild(i);
            if (filho == null) continue;
            try {
                visitarBotoesPorRotulo(filho, consultado, encontrados, contagem, profundidade + 1);
            } finally {
                filho.recycle();
            }
        }
    }

    private void adicionarNoUnico(List<AccessibilityNodeInfo> nos, AccessibilityNodeInfo no) {
        for (AccessibilityNodeInfo existente : nos) {
            if (existente.equals(no)) return;
        }
        nos.add(AccessibilityNodeInfo.obtain(no));
    }

    private void reciclar(List<AccessibilityNodeInfo> nos) {
        for (AccessibilityNodeInfo no : nos) no.recycle();
        nos.clear();
    }

    private void confirmarLeituraDoHistorico() {
        AccessibilityNodeInfo raiz = obterRaizDoAppAlvo();
        if (raiz == null) return;
        String cabecalho;
        boolean rolavel;
        try {
            cabecalho = detectarCabecalho(raiz);
            rolavel = temConteudoRolavel(raiz);
        } finally {
            raiz.recycle();
        }
        if (!rolavel) {
            definirEstado("Não encontrei uma lista rolável acessível. Não tentei varrer o app.");
            return;
        }
        if (cabecalho.isEmpty()) {
            definirEstado("Não consegui identificar um título de conversa confiável; não vou percorrer o histórico.");
            return;
        }
        String identificacao = "título visível: “" + cabecalho + "”";
        mostrarPainel("Ler uma conversa escolhida",
                "App: " + nomeAppAlvo + "\n" + identificacao
                        + "\n\nConfirme que você abriu o chat certo. Vou percorrer somente o conteúdo acessível deste app durante a sessão. A leitura fica temporária na memória do aparelho; não é enviada nem guardada como perfil.");
        adicionarBotaoAoPainel("Confirmar leitura desta conversa", () -> iniciarLeituraDoHistorico(cabecalho));
        adicionarBotaoAoPainel("Cancelar", () -> {
            limparHistorico();
            definirEstado("Leitura do histórico cancelada; nenhum texto foi guardado.");
        });
    }

    private void iniciarLeituraDoHistorico(String cabecalho) {
        limparHistorico();
        cabecalhoHistorico = cabecalho;
        lendoHistorico = true;
        definirEstado("Percorrendo a conversa selecionada. Toque em Parar para interromper e apagar o texto temporário.");
        mostrarPainel("Leitura do histórico ativa", "Somente o app/conversa que você abriu. Limite: cinco minutos e 3.000 caracteres acessíveis. Não há gravação ou envio.");
        adicionarBotaoAoPainel("Parar leitura", () -> finalizarLeituraDoHistorico(true));
        principal.post(lerProximaPagina);
    }

    private void lerProximaPaginaDoHistorico() {
        if (!estaAtiva() || !lendoHistorico) return;
        AccessibilityNodeInfo raiz = obterRaizDoAppAlvo();
        if (raiz == null) {
            finalizarLeituraDoHistorico(false);
            return;
        }
        boolean deveRolar;
        try {
            String cabecalhoAtual = detectarCabecalho(raiz);
            if (cabecalhoHistorico == null || !cabecalhoHistorico.equals(cabecalhoAtual)) {
                finalizarLeituraDoHistorico(true);
                return;
            }
            List<String> linhas = extrairLinhas(raiz, MAX_LINHAS_TELA);
            String pagina = String.join("\n", linhas);
            String assinatura = normalizar(pagina);
            if (assinatura.isEmpty() || !assinaturasHistorico.add(assinatura)) {
                paginasSemNovasLinhas++;
            } else {
                paginasSemNovasLinhas = 0;
                paginasHistorico.add(linhas);
                caracteresLidos += pagina.length();
            }
            paginasLidas++;

            deveRolar = paginasLidas < MAX_HISTORICO_PAGINAS
                    && caracteresLidos < MAX_HISTORICO_CARACTERES
                    && paginasSemNovasLinhas < 2;
            if (deveRolar) deveRolar = rolarParaMensagensAntigas(raiz);
        } finally {
            raiz.recycle();
        }

        if (deveRolar) {
            definirEstado("Histórico: " + paginasLidas + " telas acessíveis; nenhum dado foi enviado.");
            principal.postDelayed(lerProximaPagina, INTERVALO_HISTORICO_MS);
        } else {
            finalizarLeituraDoHistorico(false);
        }
    }

    private boolean rolarParaMensagensAntigas(AccessibilityNodeInfo raiz) {
        AccessibilityNodeInfo rolavel = encontrarNoRolavel(raiz, new int[]{0}, 0);
        if (rolavel != null) {
            boolean executou = rolavel.performAction(AccessibilityNodeInfo.ACTION_SCROLL_BACKWARD);
            rolavel.recycle();
            if (executou) return true;
        }
        if (android.os.Build.VERSION.SDK_INT < 24) return false;
        int largura = getResources().getDisplayMetrics().widthPixels;
        int altura = getResources().getDisplayMetrics().heightPixels;
        Path caminho = new Path();
        caminho.moveTo(largura * 0.52f, altura * 0.54f);
        caminho.lineTo(largura * 0.52f, altura * 0.80f);
        GestureDescription gesto = new GestureDescription.Builder()
                .addStroke(new GestureDescription.StrokeDescription(caminho, 0, 420))
                .build();
        return dispatchGesture(gesto, null, principal);
    }

    private AccessibilityNodeInfo encontrarNoRolavel(AccessibilityNodeInfo no, int[] contagem, int profundidade) {
        if (no == null || contagem[0]++ >= MAX_NOS || profundidade > 40) return null;
        if (no.isVisibleToUser() && no.isScrollable()) return AccessibilityNodeInfo.obtain(no);
        for (int i = 0; i < no.getChildCount(); i++) {
            AccessibilityNodeInfo filho = no.getChild(i);
            if (filho == null) continue;
            AccessibilityNodeInfo resultado;
            try {
                resultado = encontrarNoRolavel(filho, contagem, profundidade + 1);
            } finally {
                filho.recycle();
            }
            if (resultado != null) return resultado;
        }
        return null;
    }

    private boolean temConteudoRolavel(AccessibilityNodeInfo raiz) {
        AccessibilityNodeInfo rolavel = encontrarNoRolavel(raiz, new int[]{0}, 0);
        if (rolavel == null) return false;
        rolavel.recycle();
        return true;
    }

    private void finalizarLeituraDoHistorico(boolean cancelada) {
        principal.removeCallbacks(lerProximaPagina);
        boolean haviaLeitura = lendoHistorico;
        lendoHistorico = false;
        if (cancelada) {
            limparHistorico();
            definirEstado("Leitura interrompida; o texto temporário foi apagado.");
            return;
        }
        if (!haviaLeitura && paginasHistorico.isEmpty()) return;
        if (paginasHistorico.isEmpty()) {
            definirEstado("Não encontrei mensagens acessíveis nesta conversa; nenhum perfil foi criado.");
            limparHistorico();
            return;
        }
        List<String> cronologicas = new ArrayList<>();
        for (int i = paginasHistorico.size() - 1; i >= 0; i--) cronologicas.addAll(paginasHistorico.get(i));
        StringBuilder texto = new StringBuilder();
        for (String linha : cronologicas) {
            if (texto.length() > 0) texto.append('\n');
            if (texto.length() + linha.length() > MAX_HISTORICO_CARACTERES) break;
            texto.append(linha);
        }
        String titulo = detectarCabecalhoAtual();
        String vinculo = titulo.isEmpty() ? "cabeçalho não identificado" : "título visível “" + titulo + "” — confirme se é a pessoa certa";
        mostrarPainel("Leitura concluída · temporária",
                "App: " + nomeAppAlvo + "\n" + vinculo + "\nTelas acessíveis: " + paginasLidas
                        + "\nCaracteres acessíveis: " + texto.length()
                        + "\n\nNada foi enviado, associado a um perfil ou salvo. Texto temporário:\n\n" + texto);
        if (leitorPronto) adicionarBotaoAoPainel("Ler em voz alta no aparelho", () -> falarEmPartes(texto.toString()));
        adicionarBotaoAoPainel("Apagar agora", () -> {
            limparHistorico();
            mostrarPainel("Histórico apagado", "O texto temporário foi removido.");
            definirEstado("Histórico temporário apagado.");
        });
        definirEstado("Leitura concluída. Confira o título do chat; não criei memória persistente.");
    }

    private String detectarCabecalhoAtual() {
        AccessibilityNodeInfo raiz = obterRaizDoAppAlvo();
        if (raiz == null) return "";
        try {
            return detectarCabecalho(raiz);
        } finally {
            raiz.recycle();
        }
    }

    private void limparHistorico() {
        principal.removeCallbacks(lerProximaPagina);
        lendoHistorico = false;
        paginasLidas = 0;
        caracteresLidos = 0;
        paginasSemNovasLinhas = 0;
        assinaturasHistorico.clear();
        paginasHistorico.clear();
        cabecalhoHistorico = null;
    }

    private void confirmarInsercaoDeRascunho(String texto) {
        if (texto.length() > 1500) {
            definirEstado("O rascunho ficou grande demais para uma ação segura; nada foi inserido.");
            return;
        }
        AccessibilityNodeInfo raiz = obterRaizDoAppAlvo();
        if (raiz == null) return;
        String cabecalho;
        boolean campoVazio;
        try {
            cabecalho = detectarCabecalho(raiz);
            AccessibilityNodeInfo campo = encontrarCampoEditavelUnico(raiz);
            campoVazio = campo != null && textoDoCampo(campo).trim().isEmpty();
            if (campo != null) campo.recycle();
        } finally {
            raiz.recycle();
        }
        if (!campoVazio) {
            definirEstado("Não encontrei um campo de mensagem único e vazio. Não substituí nenhum rascunho existente.");
            return;
        }
        rascunhoPendente = new PendingDraft(pacoteAlvo, cabecalho, texto);
        String destinatario = cabecalho.isEmpty() ? "cabeçalho não identificado; confira o chat aberto" : "título visível (confira): “" + cabecalho + "”";
        mostrarPainel("Rascunho · ainda não inserido", "App: " + nomeAppAlvo + "\n" + destinatario + "\n\nTexto exato:\n" + texto
                + "\n\nInserir apenas no campo vazio não envia a mensagem.");
        adicionarBotaoAoPainel("Inserir rascunho", this::inserirRascunhoPendente);
        adicionarBotaoAoPainel("Cancelar", () -> {
            rascunhoPendente = null;
            definirEstado("Rascunho cancelado; nada foi inserido.");
        });
    }

    private void inserirRascunhoPendente() {
        PendingDraft rascunho = rascunhoPendente;
        rascunhoPendente = null;
        if (rascunho == null || SystemClock.elapsedRealtime() >= rascunho.expiraEm
                || !rascunho.pacote.equals(pacoteAlvo)) {
            definirEstado("O rascunho expirou; nada foi inserido.");
            return;
        }
        AccessibilityNodeInfo raiz = obterRaizDoAppAlvo();
        if (raiz == null) return;
        boolean inserido = false;
        String cabecalhoAtual;
        try {
            cabecalhoAtual = detectarCabecalho(raiz);
            if (!rascunho.cabecalho.isEmpty() && !rascunho.cabecalho.equals(cabecalhoAtual)) {
                definirEstado("O título do chat mudou; não inseri o rascunho.");
                return;
            }
            AccessibilityNodeInfo campo = encontrarCampoEditavelUnico(raiz);
            if (campo == null) {
                definirEstado("O campo de mensagem deixou de ser único; não inseri o rascunho.");
                return;
            }
            try {
                if (!textoDoCampo(campo).trim().isEmpty()) {
                    definirEstado("O campo já contém texto. Não substituí o rascunho existente.");
                    return;
                }
                Bundle argumentos = new Bundle();
                argumentos.putCharSequence(AccessibilityNodeInfo.ACTION_ARGUMENT_SET_TEXT_CHARSEQUENCE, rascunho.texto);
                campo.performAction(AccessibilityNodeInfo.ACTION_FOCUS);
                inserido = campo.performAction(AccessibilityNodeInfo.ACTION_SET_TEXT, argumentos);
            } finally {
                campo.recycle();
            }
        } finally {
            raiz.recycle();
        }
        if (!inserido) {
            definirEstado("O app não aceitou o preenchimento acessível. Nada foi enviado.");
            return;
        }
        definirEstado("Rascunho inserido no campo. Ainda não enviei nada.");
        String rotuloEnviar = detectarBotaoDeEnvio();
        if (rotuloEnviar.isEmpty()) {
            mostrarPainel("Rascunho pronto · não enviado", "O texto está no campo do app. Não encontrei um botão de envio acessível, então não consigo confirmar nem clicar nele. Revise antes de qualquer envio.");
            adicionarBotaoAoPainel("Manter rascunho", () -> definirEstado("Rascunho mantido no app; não foi enviado."));
            return;
        }
        pedirConfirmacaoDeEnvio(rotuloEnviar);
    }

    private void pedirConfirmacaoDeEnvio(String rotuloBotao) {
        AccessibilityNodeInfo raiz = obterRaizDoAppAlvo();
        if (raiz == null) return;
        String texto;
        String cabecalho;
        try {
            AccessibilityNodeInfo campo = encontrarCampoEditavelUnico(raiz);
            if (campo == null) {
                definirEstado("Não consigo verificar um campo de texto único; não permitirei o envio automático.");
                return;
            }
            try {
                texto = textoDoCampo(campo).trim();
            } finally {
                campo.recycle();
            }
            cabecalho = detectarCabecalho(raiz);
        } finally {
            raiz.recycle();
        }
        if (texto.isEmpty()) {
            definirEstado("O campo está vazio ou inacessível; nada foi enviado.");
            return;
        }
        envioPendente = new PendingSend(pacoteAlvo, rotuloBotao, cabecalho, texto);
        String destinatario = cabecalho.isEmpty() ? "cabeçalho não identificado; confira o destinatário" : "título visível (confira): “" + cabecalho + "”";
        mostrarPainel("Confirmação necessária · envio", "App: " + nomeAppAlvo + "\nBotão: " + rotuloBotao
                + "\n" + destinatario + "\n\nTexto exato que será enviado:\n" + texto
                + "\n\nNada será enviado até você tocar em ‘Confirmar envio’. A confirmação vale somente para esta ação.");
        adicionarBotaoAoPainel("Confirmar envio", this::executarEnvioConfirmado);
        adicionarBotaoAoPainel("Cancelar envio", this::cancelarAcaoPendente);
    }

    private void executarEnvioConfirmado() {
        PendingSend pendente = envioPendente;
        envioPendente = null;
        if (pendente == null || SystemClock.elapsedRealtime() >= pendente.expiraEm
                || !pendente.pacote.equals(pacoteAlvo)) {
            definirEstado("A confirmação expirou; nada foi enviado.");
            return;
        }
        AccessibilityNodeInfo raiz = obterRaizDoAppAlvo();
        if (raiz == null) return;
        try {
            AccessibilityNodeInfo campo = encontrarCampoEditavelUnico(raiz);
            if (campo == null) {
                definirEstado("O campo de mensagem mudou; nada foi enviado.");
                return;
            }
            String textoAtual;
            try {
                textoAtual = textoDoCampo(campo).trim();
            } finally {
                campo.recycle();
            }
            String cabecalhoAtual = detectarCabecalho(raiz);
            if (!pendente.texto.equals(textoAtual)
                    || (!pendente.cabecalho.isEmpty() && !pendente.cabecalho.equals(cabecalhoAtual))) {
                definirEstado("O texto ou o chat mudou desde a confirmação; nada foi enviado. Confira e peça uma nova confirmação.");
                return;
            }
            List<AccessibilityNodeInfo> alvos = encontrarBotoesPorRotulo(raiz, pendente.rotuloBotao);
            if (alvos.size() != 1) {
                reciclar(alvos);
                definirEstado("O botão de envio não está mais único; nada foi enviado.");
                return;
            }
            AccessibilityNodeInfo alvo = alvos.get(0);
            boolean sucesso = alvo.performAction(AccessibilityNodeInfo.ACTION_CLICK);
            alvo.recycle();
            definirEstado(sucesso ? "Envio acionado após sua confirmação individual." : "O app recusou o clique; não tentei outro controle.");
        } finally {
            raiz.recycle();
        }
    }

    private String detectarBotaoDeEnvio() {
        AccessibilityNodeInfo raiz = obterRaizDoAppAlvo();
        if (raiz == null) return "";
        Map<String, ClickLabel> rotulos = new LinkedHashMap<>();
        try {
            recolherRotulosClicaveis(raiz, rotulos, new int[]{0}, 0);
        } finally {
            raiz.recycle();
        }
        String encontrado = "";
        for (ClickLabel item : rotulos.values()) {
            if (!acaoDeEnvioOuPublicacao(item.texto)) continue;
            if (item.quantidade != 1 || !encontrado.isEmpty()) return "";
            encontrado = item.texto;
        }
        return encontrado;
    }

    private void cancelarAcaoPendente() {
        envioPendente = null;
        rascunhoPendente = null;
        definirEstado("Ação cancelada; nada foi enviado.");
    }

    private boolean acaoDeEnvioOuPublicacao(String rotulo) {
        String chave = normalizar(rotulo);
        return contemAlgum(chave, "enviar", "send", "postar", "publicar", "publish", "compartilhar", "share", "send message");
    }

    private boolean acaoBloqueada(String rotulo) {
        String chave = normalizar(rotulo);
        return contemAlgum(chave,
                "apagar", "excluir", "deletar", "delete", "remover", "remove", "limpar historico",
                "pagar", "pay", "transferir", "transfer", "comprar", "purchase", "buy",
                "ligar", "call", "bloquear", "block", "denunciar", "report");
    }

    private AccessibilityNodeInfo encontrarCampoEditavelUnico(AccessibilityNodeInfo raiz) {
        List<AccessibilityNodeInfo> editaveis = new ArrayList<>();
        coletarCamposEditaveis(raiz, editaveis, new int[]{0}, 0);
        if (editaveis.size() == 1) return editaveis.get(0);
        List<AccessibilityNodeInfo> focados = new ArrayList<>();
        for (AccessibilityNodeInfo campo : editaveis) {
            if (campo.isFocused()) focados.add(campo);
            else campo.recycle();
        }
        if (focados.size() == 1) return focados.get(0);
        reciclar(focados);
        return null;
    }

    private void coletarCamposEditaveis(AccessibilityNodeInfo no, List<AccessibilityNodeInfo> campos,
                                        int[] contagem, int profundidade) {
        if (no == null || contagem[0]++ >= MAX_NOS || profundidade > 40 || campos.size() > 8) return;
        if (no.isVisibleToUser() && no.isEnabled() && no.isEditable() && !no.isPassword()
                && pareceCampoDeMensagem(no)) {
            campos.add(AccessibilityNodeInfo.obtain(no));
        }
        for (int i = 0; i < no.getChildCount() && campos.size() <= 8; i++) {
            AccessibilityNodeInfo filho = no.getChild(i);
            if (filho == null) continue;
            try {
                coletarCamposEditaveis(filho, campos, contagem, profundidade + 1);
            } finally {
                filho.recycle();
            }
        }
    }

    private boolean pareceCampoDeMensagem(AccessibilityNodeInfo campo) {
        StringBuilder descricao = new StringBuilder();
        CharSequence dica = campo.getHintText();
        CharSequence acessivel = campo.getContentDescription();
        String id = campo.getViewIdResourceName();
        if (dica != null) descricao.append(dica).append(' ');
        if (acessivel != null) descricao.append(acessivel).append(' ');
        if (id != null) descricao.append(id).append(' ');
        String chave = normalizar(descricao.toString());
        return contemAlgum(chave, "mensagem", "message", "reply", "resposta", "comentario", "comment",
                "legenda", "caption", "write a post", "post description", "message input", "chat input")
                || (chave.contains("whatsapp") && chave.contains("entry"));
    }

    private String textoDoCampo(AccessibilityNodeInfo campo) {
        CharSequence texto = campo.getText();
        return texto == null ? "" : texto.toString();
    }

    private String detectarCabecalho(AccessibilityNodeInfo raiz) {
        List<CandidatoCabecalho> candidatos = new ArrayList<>();
        recolherCabecalhos(raiz, candidatos, new int[]{0}, 0);
        if (candidatos.isEmpty()) return "";
        Collections.sort(candidatos, (a, b) -> Integer.compare(a.topo, b.topo));
        return candidatos.get(0).texto;
    }

    private static final class CandidatoCabecalho {
        final String texto;
        final int topo;
        CandidatoCabecalho(String texto, int topo) { this.texto = texto; this.topo = topo; }
    }

    private void recolherCabecalhos(AccessibilityNodeInfo no, List<CandidatoCabecalho> candidatos,
                                     int[] contagem, int profundidade) {
        if (no == null || contagem[0]++ >= MAX_NOS || profundidade > 40 || candidatos.size() >= 30) return;
        if (no.isVisibleToUser() && !no.isPassword()) {
            CharSequence valor = no.getText();
            if (valor == null || valor.toString().trim().isEmpty()) valor = no.getContentDescription();
            if (valor != null) {
                String texto = valor.toString().replaceAll("\\s+", " ").trim();
                if (!texto.isEmpty() && texto.length() <= 80 && !rotuloGenerico(texto)) {
                    Rect limites = new Rect();
                    no.getBoundsInScreen(limites);
                    if (limites.top >= 0 && limites.top <= dp(180)) candidatos.add(new CandidatoCabecalho(texto, limites.top));
                }
            }
        }
        for (int i = 0; i < no.getChildCount(); i++) {
            AccessibilityNodeInfo filho = no.getChild(i);
            if (filho == null) continue;
            try {
                recolherCabecalhos(filho, candidatos, contagem, profundidade + 1);
            } finally {
                filho.recycle();
            }
        }
    }

    private boolean rotuloGenerico(String texto) {
        String chave = normalizar(texto);
        return contemAlgum(chave, "whatsapp", "instagram", "tiktok", "mensagens", "message", "back", "voltar",
                "mais opcoes", "more options", "video call", "chamada de video", "online", "digitando", "search", "pesquisar");
    }

    private List<String> extrairLinhas(AccessibilityNodeInfo raiz, int maxLinhas) {
        LinkedHashSet<String> linhas = new LinkedHashSet<>();
        coletarTexto(raiz, linhas, new int[]{0}, 0, maxLinhas);
        return new ArrayList<>(linhas);
    }

    private String extrairTextoVisivel(AccessibilityNodeInfo raiz, int limite) {
        List<String> linhas = extrairLinhas(raiz, MAX_LINHAS_TELA);
        StringBuilder resultado = new StringBuilder();
        for (String linha : linhas) {
            if (resultado.length() > 0) resultado.append('\n');
            int restante = limite - resultado.length();
            if (restante <= 0) break;
            resultado.append(linha, 0, Math.min(linha.length(), restante));
        }
        return resultado.toString();
    }

    private void coletarTexto(AccessibilityNodeInfo no, Set<String> linhas, int[] contagem,
                               int profundidade, int maxLinhas) {
        if (no == null || contagem[0]++ >= MAX_NOS || profundidade > 40 || linhas.size() >= maxLinhas) return;
        if (no.isVisibleToUser() && !no.isPassword()) {
            adicionarLinha(no.getText(), linhas);
            adicionarLinha(no.getContentDescription(), linhas);
            if (android.os.Build.VERSION.SDK_INT >= 26) adicionarLinha(no.getHintText(), linhas);
        }
        for (int i = 0; i < no.getChildCount() && linhas.size() < maxLinhas; i++) {
            AccessibilityNodeInfo filho = no.getChild(i);
            if (filho == null) continue;
            try {
                coletarTexto(filho, linhas, contagem, profundidade + 1, maxLinhas);
            } finally {
                filho.recycle();
            }
        }
    }

    private void adicionarLinha(CharSequence valor, Set<String> linhas) {
        if (valor == null) return;
        String texto = valor.toString().replaceAll("\\s+", " ").trim();
        if (!texto.isEmpty() && texto.length() <= MAX_TEXTO_TELA) linhas.add(texto);
    }

    private String rotuloDoNo(AccessibilityNodeInfo no) {
        CharSequence valor = no.getText();
        if (valor == null || valor.toString().trim().isEmpty()) valor = no.getContentDescription();
        return valor == null ? "" : valor.toString().replaceAll("\\s+", " ").trim();
    }

    private AccessibilityNodeInfo obterRaizDoAppAlvo() {
        if (!estaAtiva()) return null;
        String atual = pacoteEmPrimeiroPlano();
        if (atual == null || atual.isEmpty() || getPackageName().equals(atual)) {
            definirEstado("Abra o app escolhido; o JARVIS não lê a própria tela nem janelas do sistema.");
            return null;
        }
        if (pacoteAlvo == null) {
            pacoteAlvo = atual;
            nomeAppAlvo = nomeDoApp(atual);
            definirEstado("App selecionado para esta sessão: " + nomeAppAlvo + ". Mudar de app encerra a sessão.");
        } else if (!pacoteAlvo.equals(atual)) {
            encerrarSessaoNaUi("O app mudou; a sessão foi encerrada e o texto temporário foi apagado.");
            return null;
        }
        return obterRaizDoPacote(pacoteAlvo);
    }

    private AccessibilityNodeInfo obterRaizDoPacote(String pacote) {
        if (pacote == null) return null;
        List<AccessibilityWindowInfo> janelas = getWindows();
        if (janelas != null) {
            for (AccessibilityWindowInfo janela : janelas) {
                try {
                    if (janela.getType() != AccessibilityWindowInfo.TYPE_APPLICATION) continue;
                    AccessibilityNodeInfo raiz = janela.getRoot();
                    if (raiz == null) continue;
                    CharSequence pacoteRaiz = raiz.getPackageName();
                    if (pacoteRaiz != null && pacote.equals(pacoteRaiz.toString()) && raiz.isVisibleToUser()) {
                        return raiz;
                    }
                    raiz.recycle();
                } finally {
                    janela.recycle();
                }
            }
        }
        AccessibilityNodeInfo ativa = getRootInActiveWindow();
        if (ativa == null) return null;
        CharSequence pacoteRaiz = ativa.getPackageName();
        if (pacoteRaiz != null && pacote.equals(pacoteRaiz.toString())) return ativa;
        ativa.recycle();
        return null;
    }

    private String pacoteEmPrimeiroPlano() {
        List<AccessibilityWindowInfo> janelas = getWindows();
        if (janelas != null) {
            String pacoteAtivo = null;
            for (AccessibilityWindowInfo janela : janelas) {
                try {
                    if (janela.getType() == AccessibilityWindowInfo.TYPE_ACCESSIBILITY_OVERLAY || !janela.isActive()) continue;
                    if (janela.getType() != AccessibilityWindowInfo.TYPE_APPLICATION) return null;
                    AccessibilityNodeInfo raiz = janela.getRoot();
                    if (raiz == null) return null;
                    CharSequence nome = raiz.getPackageName();
                    pacoteAtivo = nome == null ? null : nome.toString();
                    raiz.recycle();
                    break;
                } catch (RuntimeException ignorado) {
                    return null;
                } finally {
                    janela.recycle();
                }
            }
            if (pacoteAtivo != null) return pacoteAtivo;
        }
        AccessibilityNodeInfo raiz = getRootInActiveWindow();
        if (raiz == null) return null;
        CharSequence nome = raiz.getPackageName();
        String resultado = nome == null ? null : nome.toString();
        raiz.recycle();
        return resultado;
    }

    private String nomeDoApp(String pacote) {
        try {
            CharSequence nome = getPackageManager().getApplicationLabel(getPackageManager().getApplicationInfo(pacote, 0));
            return nome == null ? pacote : nome.toString();
        } catch (Exception ignorado) {
            return pacote;
        }
    }

    private String normalizar(String valor) {
        if (valor == null) return "";
        String semAcentos = Normalizer.normalize(valor, Normalizer.Form.NFD).replaceAll("\\p{M}+", "");
        return semAcentos.toLowerCase(Locale.ROOT).replaceAll("[^a-z0-9]+", " ").trim();
    }

    private boolean contemAlgum(String texto, String... candidatos) {
        for (String candidato : candidatos) if (texto.contains(candidato)) return true;
        return false;
    }

    private String limitar(String texto, int tamanho) {
        if (texto == null || texto.length() <= tamanho) return texto == null ? "" : texto;
        return texto.substring(0, tamanho) + "…";
    }

    private String removerEspacos(String valor) {
        return valor == null ? "" : valor.replaceAll("\\s+", " ").trim();
    }

    private int dp(int valor) {
        return Math.round(valor * getResources().getDisplayMetrics().density);
    }
}
