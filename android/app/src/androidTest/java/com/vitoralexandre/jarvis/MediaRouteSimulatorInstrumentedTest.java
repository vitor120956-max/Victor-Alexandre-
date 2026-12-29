package com.vitoralexandre.jarvis;

import androidx.test.ext.junit.runners.AndroidJUnit4;
import androidx.test.rule.ActivityTestRule;
import androidx.test.platform.app.InstrumentationRegistry;

import android.app.UiAutomation;
import android.view.accessibility.AccessibilityNodeInfo;

import java.util.List;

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

        final String[] labels = {""};
        InstrumentationRegistry.getInstrumentation().runOnMainSync(() -> {
            labels[0] = textVisibleToAccessibility(accessibility, "Editar sugestão") + "\n"
                    + textVisibleToAccessibility(accessibility, "Resultado 1:") + "\n"
                    + textVisibleToAccessibility(accessibility, "Resultado 2:");
        });
        assertTrue("Android Accessibility should expose the edit-suggestion label",
                labels[0].contains("Editar sugestão"));
        assertTrue("Android Accessibility should expose both synthetic result cards",
                labels[0].contains("Resultado 1: 300 no Sete")
                        && labels[0].contains("Resultado 2: 300 — J Vila"));

        int ordinalIndex = MediaResultChoice.requestedIndex("coloque a segunda opção");
        assertEquals("Production ordinal parsing maps the second result to index 1", 1, ordinalIndex);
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

    private String textVisibleToAccessibility(UiAutomation accessibility, String query) {
        AccessibilityNodeInfo root = accessibility.getRootInActiveWindow();
        if (root == null) return "";
        List<AccessibilityNodeInfo> matches = null;
        try {
            matches = root.findAccessibilityNodeInfosByText(query);
            StringBuilder text = new StringBuilder();
            for (AccessibilityNodeInfo node : matches) {
                CharSequence label = node.getText();
                if (label == null) continue;
                if (text.length() > 0) text.append('\n');
                text.append(label);
            }
            return text.toString();
        } finally {
            if (matches != null) for (AccessibilityNodeInfo node : matches) node.recycle();
            root.recycle();
        }
    }

    private boolean clickAccessibleResult(UiAutomation accessibility, String prefix) {
        AccessibilityNodeInfo root = accessibility.getRootInActiveWindow();
        if (root == null) return false;
        List<AccessibilityNodeInfo> matches = null;
        try {
            matches = root.findAccessibilityNodeInfosByText(prefix);
            AccessibilityNodeInfo target = null;
            for (AccessibilityNodeInfo node : matches) {
                CharSequence label = node.getText();
                if (label == null || !label.toString().trim().startsWith(prefix)) continue;
                if (target != null) return false;
                target = node;
            }
            return target != null && target.isClickable()
                    && target.performAction(AccessibilityNodeInfo.ACTION_CLICK);
        } finally {
            if (matches != null) for (AccessibilityNodeInfo node : matches) node.recycle();
            root.recycle();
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
