package com.vitoralexandre.jarvis;

import androidx.test.ext.junit.runners.AndroidJUnit4;
import androidx.test.rule.ActivityTestRule;

import org.junit.Rule;
import org.junit.Test;
import org.junit.runner.RunWith;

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

    @Test public void emulatorReplaysScreenSyntheticMicrophoneAsrTtsAndSecondResultPlayback() {
        onView(withText("Iniciar microfone simulado")).perform(scrollTo(), click());
        onView(withText("Microfone simulado: ouvindo")).perform(scrollTo()).check(matches(isDisplayed()));

        onView(withText("Injetar fala simulada: tocar 300 no sete")).perform(scrollTo(), click());
        onView(withText(containsString("ASR simulado · parcial: “tocar 300 no sete”")))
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
        onView(withText(containsString("Player: tocando resultado 2"))).perform(scrollTo()).check(matches(isDisplayed()));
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
