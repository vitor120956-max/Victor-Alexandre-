package com.vitoralexandre.jarvis;

import androidx.test.ext.junit.runners.AndroidJUnit4;
import androidx.test.rule.ActivityTestRule;
import androidx.test.platform.app.InstrumentationRegistry;

import android.app.UiAutomation;
import android.view.accessibility.AccessibilityNodeInfo;
import android.view.accessibility.AccessibilityWindowInfo;

import java.util.List;
import java.util.Locale;

import org.junit.Rule;
import org.junit.Test;
import org.junit.runner.RunWith;

import static org.junit.Assert.assertEquals;
import static org.junit.Assert.assertTrue;
import static androidx.test.espresso.Espresso.onView;
import static androidx.test.espresso.action.ViewActions.click;
import static androidx.test.espresso.action.ViewActions.pressImeActionButton;
import static androidx.test.espresso.action.ViewActions.scrollTo;
import static androidx.test.espresso.assertion.ViewAssertions.matches;
import static androidx.test.espresso.matcher.ViewMatchers.isDisplayed;
import static androidx.test.espresso.matcher.ViewMatchers.withHint;
import static androidx.test.espresso.matcher.ViewMatchers.withText;
import static org.hamcrest.Matchers.containsString;

@RunWith(AndroidJUnit4.class)
public class MediaRouteSimulatorInstrumentedTest {
    @Rule public final ActivityTestRule<MediaRouteSimulatorActivity> activity =
            new ActivityTestRule<>(MediaRouteSimulatorActivity.class);

    @Test public void emulatorReplaysScreenSyntheticMicrophoneAsrTtsAndSeparatePlayerConfirmation() {
        onView(withText("Iniciar microfone simulado")).perform(scrollTo(), click());
        onView(withText("Microfone simulado: ouvindo")).perform(scrollTo()).check(matches(isDisplayed()));

        onView(withText("Injetar fala simulada: tocar 300 no sete")).perform(scrollTo(), click());
        onView(withText(containsString("ASR simulado · parcial: “tocar 300 no sete”")))
                .perform(scrollTo()).check(matches(isDisplayed()));
        onView(withText("Editar sugestão")).perform(scrollTo(), click());
        onView(withText("Sugestão editável exibida (não é resultado de mídia)"))
                .perform(scrollTo()).check(matches(isDisplayed()));
        onView(withHint("Busca da música")).perform(scrollTo(), pressImeActionButton());
        onView(withText(containsString("Busca enviada: “300 no sete de J Vila”")))
                .perform(scrollTo()).check(matches(isDisplayed()));
        onView(withText("Exibir resultados acessíveis")).perform(scrollTo(), click());
        onView(withText(containsString("Resultados acessíveis: 2"))).perform(scrollTo()).check(matches(isDisplayed()));

        onView(withText("Anunciar opções (TTS simulado)")).perform(scrollTo(), click());
        onView(withText("Microfone simulado: pausado durante TTS")).perform(scrollTo()).check(matches(isDisplayed()));
        onView(withText("Simular fala durante TTS (deve ser ignorada)")).perform(scrollTo(), click());
        onView(withText("PCM sintético capturado: 12 quadros")).perform(scrollTo()).check(matches(isDisplayed()));

        onView(withText("Concluir fala do JARVIS")).perform(scrollTo(), click());
        onView(withText("Microfone simulado: ouvindo após TTS")).perform(scrollTo()).check(matches(isDisplayed()));
        onView(withText("Injetar fala simulada: segunda opção")).perform(scrollTo(), click());
        onView(withText("Resultado selecionado 2; player ainda não confirmado"))
                .perform(scrollTo()).check(matches(isDisplayed()));
        onView(withText("Confirmar player (mostrar Pausar)")).perform(scrollTo(), click());
        onView(withText("Player: Pausar visível · reprodução confirmada do resultado 2"))
                .perform(scrollTo()).check(matches(isDisplayed()));
        onView(withText("Pausar")).perform(scrollTo()).check(matches(isDisplayed()));
    }

    @Test public void partialWithEmptyFinalNeverSubmitsSearchOrSelectsMedia() {
        onView(withText("Iniciar microfone simulado")).perform(scrollTo(), click());
        onView(withText("Injetar parcial + final vazio/no-match")).perform(scrollTo(), click());
        onView(withText(containsString("ASR simulado · parcial: “colocar música”")))
                .perform(scrollTo()).check(matches(isDisplayed()));
        onView(withText("Busca: não enviada (parcial não é comando)"))
                .perform(scrollTo()).check(matches(isDisplayed()));
        onView(withText("ASR final: vazio · no-match · nenhum comando encaminhado"))
                .perform(scrollTo()).check(matches(isDisplayed()));
        onView(withText("Exibir resultados acessíveis")).perform(scrollTo(), click());
        onView(withText("Busca: resultados bloqueados até observar o envio"))
                .perform(scrollTo()).check(matches(isDisplayed()));
    }

    @Test public void androidAccessibilityTreeReadsSyntheticSearchAndPlayerScreen() {
        UiAutomation accessibility = InstrumentationRegistry.getInstrumentation().getUiAutomation();
        onView(withText("Iniciar microfone simulado")).perform(scrollTo(), click());
        onView(withText("Injetar fala simulada: tocar 300 no sete")).perform(scrollTo(), click());
        onView(withText("Editar sugestão")).perform(scrollTo(), click());
        onView(withHint("Busca da música")).perform(scrollTo(), pressImeActionButton());
        onView(withText("Exibir resultados acessíveis")).perform(scrollTo(), click());

        onView(withText("Editar sugestão")).perform(scrollTo());
        final String[] suggestionLabel = {""};
        InstrumentationRegistry.getInstrumentation().runOnMainSync(() ->
                suggestionLabel[0] = textVisibleToAccessibility(accessibility, "Editar sugestão"));
        assertTrue("Android Accessibility should expose the edit-suggestion label: " + suggestionLabel[0],
                suggestionLabel[0].contains("editar sugestão"));

        onView(withText(containsString("Resultado 1: 300 no Sete"))).perform(scrollTo());
        final String[] resultLabels = {""};
        InstrumentationRegistry.getInstrumentation().runOnMainSync(() -> {
            resultLabels[0] = textVisibleToAccessibility(accessibility, "Resultado 1:") + "\n"
                    + textVisibleToAccessibility(accessibility, "Resultado 2:");
        });
        assertTrue("Android Accessibility should expose both synthetic result cards: " + resultLabels[0],
                resultLabels[0].contains("resultado 1: 300 no sete")
                        && resultLabels[0].contains("resultado 2: 300 — j vila"));

        int ordinalIndex = MediaResultChoice.requestedIndex("coloque a segunda opção");
        assertEquals("Production ordinal parsing maps the second result to index 1", 1, ordinalIndex);
        onView(withText(containsString("Resultado 2: 300 — J Vila"))).perform(scrollTo());
        final boolean[] clicked = {false};
        InstrumentationRegistry.getInstrumentation().runOnMainSync(() ->
                clicked[0] = clickAccessibleResult(accessibility, "Resultado " + (ordinalIndex + 1) + ":"));
        assertTrue("Android Accessibility should click the ordinal result card", clicked[0]);
        onView(withText("Resultado selecionado 2; player ainda não confirmado"))
                .perform(scrollTo()).check(matches(isDisplayed()));
        onView(withText("Confirmar player (mostrar Pausar)")).perform(scrollTo(), click());
        onView(withText("Player: Pausar visível · reprodução confirmada do resultado 2"))
                .perform(scrollTo()).check(matches(isDisplayed()));
        onView(withText("Pausar")).perform(scrollTo()).check(matches(isDisplayed()));
    }

    private List<AccessibilityNodeInfo> accessibilityMatches(UiAutomation accessibility, String query) {
        List<AccessibilityNodeInfo> matches = new java.util.ArrayList<>();
        try {
            accessibility.waitForIdle(1000, 5000);
        } catch (Exception timeout) {
            throw new AssertionError("Android accessibility tree did not become idle", timeout);
        }
        List<AccessibilityWindowInfo> windows = accessibility.getWindows();
        if (windows != null) {
            for (AccessibilityWindowInfo window : windows) {
                AccessibilityNodeInfo root = window.getRoot();
                if (root == null) continue;
                try {
                    List<AccessibilityNodeInfo> found = root.findAccessibilityNodeInfosByText(query);
                    if (found != null) matches.addAll(found);
                } finally {
                    root.recycle();
                }
            }
            for (AccessibilityWindowInfo window : windows) window.recycle();
        }
        if (matches.isEmpty()) {
            AccessibilityNodeInfo root = accessibility.getRootInActiveWindow();
            if (root != null) {
                try {
                    List<AccessibilityNodeInfo> found = root.findAccessibilityNodeInfosByText(query);
                    if (found != null) matches.addAll(found);
                } finally {
                    root.recycle();
                }
            }
        }
        return matches;
    }

    private String textVisibleToAccessibility(UiAutomation accessibility, String query) {
        List<AccessibilityNodeInfo> matches = accessibilityMatches(accessibility, query);
        try {
            StringBuilder text = new StringBuilder();
            for (AccessibilityNodeInfo node : matches) {
                CharSequence label = node.getText();
                if (label == null) continue;
                if (text.length() > 0) text.append('\n');
                text.append(label.toString().toLowerCase(Locale.ROOT));
            }
            return text.toString();
        } finally {
            for (AccessibilityNodeInfo node : matches) node.recycle();
        }
    }

    private boolean clickAccessibleResult(UiAutomation accessibility, String prefix) {
        List<AccessibilityNodeInfo> matches = accessibilityMatches(accessibility, prefix);
        try {
            AccessibilityNodeInfo target = null;
            for (AccessibilityNodeInfo node : matches) {
                CharSequence label = node.getText();
                if (label == null || !label.toString().trim().toLowerCase(Locale.ROOT)
                        .startsWith(prefix.toLowerCase(Locale.ROOT))) continue;
                if (target != null) return false;
                target = node;
            }
            return target != null && target.isClickable()
                    && target.performAction(AccessibilityNodeInfo.ACTION_CLICK);
        } finally {
            for (AccessibilityNodeInfo node : matches) node.recycle();
        }
    }

    @Test public void emulatorHonorsSimulatedMicrophonePermissionDenial() {
        onView(withText("Revogar permissão simulada")).perform(scrollTo(), click());
        onView(withText("Iniciar microfone simulado")).perform(scrollTo(), click());
        onView(withText("Microfone simulado: bloqueado (permissão negada)"))
                .perform(scrollTo()).check(matches(isDisplayed()));
        onView(withText("Injetar fala simulada: tocar 300 no sete")).perform(scrollTo(), click());
        onView(withText("ASR simulado: não executado (microfone indisponível)"))
                .perform(scrollTo()).check(matches(isDisplayed()));
    }
}
