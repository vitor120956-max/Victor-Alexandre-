package com.vitoralexandre.jarvis;

import androidx.test.ext.junit.runners.AndroidJUnit4;
import androidx.test.rule.ActivityTestRule;
import androidx.test.platform.app.InstrumentationRegistry;

import android.os.ParcelFileDescriptor;

import org.junit.Rule;
import org.junit.Test;
import org.junit.runner.RunWith;

import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.io.InputStream;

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

    @Test public void realAccessibilityServiceReadsSyntheticSearchAndPlayerScreen() throws Exception {
        String packageName = InstrumentationRegistry.getInstrumentation().getTargetContext().getPackageName();
        String component = packageName + "/com.vitoralexandre.jarvis.JarvisAccessibilityService";
        String previousServices = shell("settings get secure enabled_accessibility_services").trim();
        String previousEnabled = shell("settings get secure accessibility_enabled").trim();
        String enabledServices = previousServices.isEmpty() || "null".equals(previousServices)
                ? component : previousServices + ":" + component;
        try {
            shell("settings put secure enabled_accessibility_services '" + enabledServices + "'");
            shell("settings put secure accessibility_enabled 1");
            long deadline = System.currentTimeMillis() + 8000L;
            while (!JarvisAccessibilityService.servicoConectado() && System.currentTimeMillis() < deadline) {
                Thread.sleep(100L);
            }
            assertTrue("Android did not connect the real JARVIS AccessibilityService",
                    JarvisAccessibilityService.servicoConectado());

            onView(withText("Iniciar microfone simulado")).perform(scrollTo(), click());
            onView(withText("Injetar fala simulada: tocar 300 no sete")).perform(scrollTo(), click());
            onView(withText("Editar sugestão")).perform(scrollTo(), click());
            onView(withHint("Busca da música")).perform(scrollTo(), pressImeActionButton());
            onView(withText("Exibir resultados acessíveis")).perform(scrollTo(), click());

            final String[] textoAcessivel = {""};
            InstrumentationRegistry.getInstrumentation().runOnMainSync(() ->
                    textoAcessivel[0] = JarvisAccessibilityService.lerTelaAtivaParaTeste());
            assertTrue("Real accessibility tree should expose the edit-suggestion label",
                    textoAcessivel[0].contains("Editar sugestão"));
            assertTrue("Real accessibility tree should expose both synthetic search results",
                    textoAcessivel[0].contains("Resultado 1: 300 no Sete")
                            && textoAcessivel[0].contains("Resultado 2: 300 — J Vila"));

            final boolean[] selecionadoPorAcessibilidade = {false};
            InstrumentationRegistry.getInstrumentation().runOnMainSync(() ->
                    selecionadoPorAcessibilidade[0] = JarvisAccessibilityService
                            .selecionarResultadoOrdinalParaTeste("coloque a segunda opção"));
            assertTrue("The real service should click the ordinal result through its accessibility tree",
                    selecionadoPorAcessibilidade[0]);
            onView(withText("Resultado selecionado 2; player ainda não confirmado"))
                    .perform(scrollTo()).check(matches(isDisplayed()));
            onView(withText("Confirmar player (mostrar Pausar)")).perform(scrollTo(), click());
            onView(withText("Player: Pausar visível · reprodução confirmada do resultado 2"))
                    .perform(scrollTo()).check(matches(isDisplayed()));
            onView(withText("Pausar")).perform(scrollTo()).check(matches(isDisplayed()));
        } finally {
            if (previousServices.isEmpty() || "null".equals(previousServices)) {
                shell("settings delete secure enabled_accessibility_services");
            } else {
                shell("settings put secure enabled_accessibility_services '" + previousServices + "'");
            }
            shell("settings put secure accessibility_enabled " + ("1".equals(previousEnabled) ? "1" : "0"));
        }
    }

    private String shell(String command) throws IOException {
        ParcelFileDescriptor descriptor = InstrumentationRegistry.getInstrumentation()
                .getUiAutomation().executeShellCommand(command);
        try (InputStream input = new ParcelFileDescriptor.AutoCloseInputStream(descriptor);
             ByteArrayOutputStream output = new ByteArrayOutputStream()) {
            byte[] buffer = new byte[1024];
            int count;
            while ((count = input.read(buffer)) >= 0) output.write(buffer, 0, count);
            return output.toString("UTF-8");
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
