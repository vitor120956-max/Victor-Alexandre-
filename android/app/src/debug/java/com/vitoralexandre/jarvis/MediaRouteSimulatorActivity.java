package com.vitoralexandre.jarvis;

import android.app.Activity;
import android.os.Bundle;
import android.view.View;
import android.view.ViewGroup;
import android.view.inputmethod.EditorInfo;
import android.view.inputmethod.InputMethodManager;
import android.content.Context;
import android.widget.Button;
import android.widget.EditText;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.TextView;

import java.util.ArrayList;
import java.util.Arrays;
import java.util.List;

/** Debug-only Android UI fixture used by instrumented emulator tests. It never opens the real mic. */
public final class MediaRouteSimulatorActivity extends Activity {
    private final List<String> results = new ArrayList<>();
    private final List<Button> resultButtons = new ArrayList<>();
    private LinearLayout root;
    private LinearLayout resultsPanel;
    private TextView microphoneState;
    private TextView pcmState;
    private TextView asrState;
    private TextView searchState;
    private TextView ttsState;
    private TextView playerState;
    private TextView partialState;
    private Button playerPauseControl;
    private EditText searchField;
    private boolean microphonePermission = true;
    private boolean microphoneActive;
    private boolean ttsSpeaking;
    private boolean searchSubmitted;
    private boolean keyboardVisible = true;
    private boolean searchSuggestionsVisible;
    private boolean playerPauseVisible;
    private int capturedPcmFrames;
    private String recognizedFinal = "";
    private String activeQuery = "";
    private int selectedIndex = -1;

    @Override protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        ScrollView scroll = new ScrollView(this);
        root = new LinearLayout(this);
        root.setOrientation(LinearLayout.VERTICAL);
        root.setPadding(32, 32, 32, 32);
        scroll.addView(root);
        setContentView(scroll);

        addLabel("JARVIS · emulador instrumentado · mídia simulada");
        microphoneState = addStatus("Microfone simulado: desligado");
        pcmState = addStatus("PCM sintético capturado: 0 quadros");
        asrState = addStatus("ASR simulado: aguardando comando");
        searchState = addStatus("Busca: não enviada");
        ttsState = addStatus("TTS simulado: ocioso");
        playerState = addStatus("Player: parado");
        partialState = addStatus("ASR final: aguardando");

        addButton("Iniciar microfone simulado", v -> startMicrophone());
        addButton("Revogar permissão simulada", v -> revokeMicrophonePermission());
        addButton("Injetar fala simulada: tocar 300 no sete", v -> simulateMusicRequest());
        addButton("Injetar parcial + final vazio/no-match", v -> simulateEmptyFinal());
        searchField = new EditText(this);
        searchField.setSingleLine(true);
        searchField.setImeOptions(EditorInfo.IME_ACTION_SEARCH);
        searchField.setHint("Busca da música");
        searchField.setOnEditorActionListener((view, actionId, event) -> {
            if (actionId == EditorInfo.IME_ACTION_SEARCH) {
                submitSearch();
                return true;
            }
            return false;
        });
        root.addView(searchField, matchWidth());
        addButton("Editar sugestão", v -> {
            searchSuggestionsVisible = true;
            searchState.setText("Sugestão editável exibida (não é resultado de mídia)");
        });
        addButton("Enviar busca", v -> submitSearch());
        addButton("Exibir resultados acessíveis", v -> showResults());
        resultsPanel = new LinearLayout(this);
        resultsPanel.setOrientation(LinearLayout.VERTICAL);
        root.addView(resultsPanel, matchWidth());
        addButton("Anunciar opções (TTS simulado)", v -> announceChoices());
        addButton("Concluir fala do JARVIS", v -> finishTts());
        addButton("Injetar fala simulada: segunda opção", v -> simulateOrdinal());
        addButton("Confirmar player (mostrar Pausar)", v -> confirmPlayer());
        playerPauseControl = new Button(this);
        playerPauseControl.setText("Pausar");
        playerPauseControl.setVisibility(View.GONE);
        root.addView(playerPauseControl, matchWidth());
        addButton("Simular fala durante TTS (deve ser ignorada)", v -> feedSyntheticPcm());
    }

    private void startMicrophone() {
        if (!microphonePermission) {
            microphoneState.setText("Microfone simulado: bloqueado (permissão negada)");
            return;
        }
        microphoneActive = true;
        microphoneState.setText("Microfone simulado: ouvindo");
        feedSyntheticPcm();
    }

    private void revokeMicrophonePermission() {
        microphonePermission = false;
        microphoneActive = false;
        microphoneState.setText("Microfone simulado: permissão negada");
    }

    private void simulateMusicRequest() {
        if (!microphoneActive || ttsSpeaking) {
            asrState.setText("ASR simulado: não executado (microfone indisponível)");
            return;
        }
        feedSyntheticPcm();
        String partial = "tocar 300 no sete";
        recognizedFinal = "tocar 300 no sete de J Vila";
        if (!JarvisListeningService.isMediaRequest(recognizedFinal)) {
            asrState.setText("ASR simulado: comando não reconhecido como mídia");
            return;
        }
        String query = JarvisAccessibilityService.extrairConsultaDeMidia(recognizedFinal);
        searchField.setText(query);
        keyboardVisible = true;
        searchField.requestFocus();
        InputMethodManager inputMethod = (InputMethodManager) getSystemService(Context.INPUT_METHOD_SERVICE);
        if (inputMethod != null) inputMethod.showSoftInput(searchField, InputMethodManager.SHOW_IMPLICIT);
        asrState.setText("ASR simulado · parcial: “" + partial + "” · final: “" + recognizedFinal + "”");
        activeQuery = query;
    }

    private void simulateEmptyFinal() {
        if (!microphoneActive || ttsSpeaking) {
            asrState.setText("ASR simulado: callback final vazio sem sessão de microfone");
            return;
        }
        feedSyntheticPcm();
        recognizedFinal = "";
        searchSubmitted = false;
        partialState.setText("ASR final: vazio · no-match · nenhum comando encaminhado");
        asrState.setText("ASR simulado · parcial: “colocar música” · callback final vazio/no-match");
        searchState.setText("Busca: não enviada (parcial não é comando)");
    }

    private void submitSearch() {
        boolean imeWasVisible = keyboardVisible;
        keyboardVisible = false;
        InputMethodManager inputMethod = (InputMethodManager) getSystemService(Context.INPUT_METHOD_SERVICE);
        if (inputMethod != null) inputMethod.hideSoftInputFromWindow(searchField.getWindowToken(), 0);
        searchSubmitted = MediaSearchSubmission.wasObserved(true, imeWasVisible, keyboardVisible)
                && !searchField.getText().toString().trim().isEmpty();
        if (!searchSubmitted) {
            searchState.setText("Busca: não enviada (IME ainda visível ou consulta vazia)");
            return;
        }
        activeQuery = searchField.getText().toString().trim();
        searchState.setText("Busca enviada: “" + activeQuery + "”");
    }

    private void showResults() {
        if (!searchSubmitted) {
            searchState.setText("Busca: resultados bloqueados até observar o envio");
            return;
        }
        results.clear();
        results.addAll(Arrays.asList("300 no Sete — ao vivo", "300 — J Vila"));
        searchSuggestionsVisible = false;
        rebuildResults();
        searchState.setText("Resultados acessíveis: " + results.size());
    }

    private void announceChoices() {
        if (!microphoneActive || results.size() < 2) {
            ttsState.setText("TTS simulado: lista não anunciada; microfone/ambiguidade indisponível");
            return;
        }
        ttsSpeaking = true;
        microphoneActive = false;
        ttsState.setText("TTS simulado: lendo primeira e segunda opções");
        microphoneState.setText("Microfone simulado: pausado durante TTS");
    }

    private void finishTts() {
        if (!ttsSpeaking) return;
        ttsSpeaking = false;
        ttsState.setText("TTS simulado: fala concluída");
        if (microphonePermission) {
            microphoneActive = true;
            microphoneState.setText("Microfone simulado: ouvindo após TTS");
        }
    }

    private void simulateOrdinal() {
        if (!microphoneActive || ttsSpeaking) {
            asrState.setText("ASR simulado: ordinal não recebido (microfone pausado)");
            return;
        }
        feedSyntheticPcm();
        String ordinal = "coloque a segunda opcao";
        int index = MediaResultChoice.requestedIndex(ordinal);
        recognizedFinal = ordinal;
        asrState.setText("ASR simulado · final: “" + ordinal + "”");
        if (index < 0 || index >= results.size()) {
            playerState.setText("Player: escolha não existe na lista atual");
            return;
        }
        selectedIndex = index;
        Button candidate = resultButtons.get(index);
        candidate.setText("Selecionado: " + results.get(index));
        playerPauseVisible = false;
        playerPauseControl.setVisibility(View.GONE);
        boolean confirmed = MediaResultSelection.wasConfirmed(true, keyboardVisible,
                searchSuggestionsVisible, playerPauseVisible);
        playerState.setText(confirmed
                ? "Player: tocando resultado " + (index + 1) + " — “" + results.get(index) + "”"
                : "Resultado selecionado " + (index + 1) + "; player ainda não confirmado");
    }

    private void confirmPlayer() {
        if (selectedIndex < 0 || selectedIndex >= results.size()) {
            playerState.setText("Player: sem resultado selecionado");
            return;
        }
        playerPauseVisible = true;
        playerPauseControl.setVisibility(View.VISIBLE);
        boolean confirmed = MediaResultSelection.wasConfirmed(true, keyboardVisible,
                searchSuggestionsVisible, playerPauseVisible);
        playerState.setText(confirmed
                ? "Player: Pausar visível · reprodução confirmada do resultado " + (selectedIndex + 1)
                : "Player: seleção existe, mas reprodução não confirmada");
    }

    private void feedSyntheticPcm() {
        if (!microphoneActive || ttsSpeaking) return;
        short[] samples = {0, 4096, 8192, 2048, -4096, 12000};
        capturedPcmFrames += samples.length;
        pcmState.setText("PCM sintético capturado: " + capturedPcmFrames + " quadros");
    }

    private void rebuildResults() {
        resultsPanel.removeAllViews();
        resultButtons.clear();
        for (int i = 0; i < results.size(); i++) {
            final int index = i;
            Button item = new Button(this);
            item.setText("Resultado " + (i + 1) + ": " + results.get(i));
            item.setOnClickListener(v -> {
                selectedIndex = index;
                playerPauseVisible = false;
                playerPauseControl.setVisibility(View.GONE);
                playerState.setText("Resultado selecionado " + (index + 1) + "; player ainda não confirmado");
            });
            resultButtons.add(item);
            resultsPanel.addView(item, matchWidth());
        }
    }

    private TextView addLabel(String text) {
        TextView view = new TextView(this);
        view.setText(text);
        view.setTextSize(20);
        root.addView(view, matchWidth());
        return view;
    }

    private TextView addStatus(String text) {
        TextView view = new TextView(this);
        view.setText(text);
        view.setTextSize(16);
        root.addView(view, matchWidth());
        return view;
    }

    private void addButton(String text, View.OnClickListener listener) {
        Button button = new Button(this);
        button.setText(text);
        button.setOnClickListener(listener);
        root.addView(button, matchWidth());
    }

    private LinearLayout.LayoutParams matchWidth() {
        return new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT,
                ViewGroup.LayoutParams.WRAP_CONTENT);
    }
}
