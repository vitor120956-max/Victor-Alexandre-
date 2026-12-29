package com.vitoralexandre.jarvis;

import org.junit.Test;

import java.util.Arrays;
import java.util.Collections;
import java.util.List;

import static org.junit.Assert.assertEquals;
import static org.junit.Assert.assertFalse;
import static org.junit.Assert.assertTrue;

/**
 * Deterministic replay of the media-command decisions from the owner's recorded routes.
 * It exercises production parsers and fail-closed gates without a real microphone, YouTube
 * account, network, Accessibility service, or physical-device side effects.
 */
public class MediaRouteSimulationTest {
    private static final long QUERY_TIME_MS = 10_000L;
    private static final long QUERY_MAX_AGE_MS = 90_000L;

    private static final class SimulatedPhone {
        String query;
        long queryUpdatedAtMs;
        int searchesSubmitted;
        int clickedIndex = -1;
        boolean listenerActive = true;
        boolean offlineSpeechAvailable = true;
        boolean speechCompleted;
        boolean choicePending;

        boolean requestSearch(String spokenCommand, boolean imeVisibleBefore, boolean imeVisibleAfter) {
            String parsed = JarvisAccessibilityService.extrairConsultaDeMidia(spokenCommand);
            if (parsed == null || parsed.trim().isEmpty()) return false;
            boolean submitted = MediaSearchSubmission.wasObserved(true, imeVisibleBefore, imeVisibleAfter);
            if (!submitted) return false;
            query = parsed;
            queryUpdatedAtMs = QUERY_TIME_MS;
            searchesSubmitted++;
            return true;
        }

        boolean askForChoice(List<String> visibleResults) {
            if (query == null || searchesSubmitted == 0) return false;
            if (!MediaResultChoice.shouldAskBeforeClick(visibleResults.size(), false)) return false;
            if (!listenerActive || !offlineSpeechAvailable) return false;
            choicePending = true;
            // The listening service is paused while the offline announcement plays.
            listenerActive = false;
            return true;
        }

        void finishAnnouncement(boolean completed) {
            speechCompleted = completed;
            choicePending = completed;
            // The real route resumes recognition after TTS finishes or is interrupted.
            listenerActive = true;
        }

        boolean choose(String spokenOrdinal, List<String> currentVisibleResults,
                       long nowMs, boolean clickAccepted,
                       boolean imeVisible, boolean suggestionsVisible, boolean playerPauseVisible) {
            int index = MediaResultChoice.requestedIndex(spokenOrdinal);
            if (!choicePending || !listenerActive || !speechCompleted || index < 0) return false;
            if (!MediaResultChoice.canReevaluateCurrentQuery(
                    query, nowMs, queryUpdatedAtMs, QUERY_MAX_AGE_MS)) return false;
            // The ordinal is checked against the live list, not the older announced snapshot.
            if (index >= currentVisibleResults.size() || !clickAccepted) return false;
            clickedIndex = index;
            choicePending = false;
            return MediaResultSelection.wasConfirmed(
                    clickAccepted, imeVisible, suggestionsVisible, playerPauseVisible);
        }
    }

    @Test public void replaysAmbiguousSearchAnnouncementOrdinalAndChangedLiveListWithoutSearchingAgain() {
        SimulatedPhone phone = new SimulatedPhone();
        assertTrue(phone.requestSearch("tocar 300 no sete de J Vila", true, false));
        int originalSearchCount = phone.searchesSubmitted;
        List<String> announcedResults = Arrays.asList("300 no Sete — versão ao vivo", "300 — J Vila");

        assertTrue(phone.askForChoice(announcedResults));
        assertEquals(-1, phone.clickedIndex); // No result is clicked while JARVIS is speaking.
        assertFalse(phone.listenerActive);
        phone.finishAnnouncement(true);
        assertTrue(phone.listenerActive);

        List<String> currentResults = Arrays.asList(
                "300 no Sete — versão ao vivo", "300 — J Vila", "300 no Sete — remix");
        assertTrue(phone.choose("coloque a segunda opcao", currentResults,
                QUERY_TIME_MS + 1_000L, true, false, false, true));
        assertEquals(1, phone.clickedIndex);
        assertEquals(originalSearchCount, phone.searchesSubmitted);
    }

    @Test public void doesNotArmAnOrdinalWhenConversationListeningIsInactive() {
        SimulatedPhone phone = new SimulatedPhone();
        assertTrue(phone.requestSearch("tocar 300 no sete de J Vila", true, false));
        phone.listenerActive = false;

        assertFalse(phone.askForChoice(Arrays.asList("resultado A", "resultado B")));
        assertFalse(phone.choicePending);
        assertEquals(-1, phone.clickedIndex);
    }

    @Test public void doesNotArmAnOrdinalWhenOfflineAnnouncementIsUnavailable() {
        SimulatedPhone phone = new SimulatedPhone();
        assertTrue(phone.requestSearch("tocar 300 no sete de J Vila", true, false));
        phone.offlineSpeechAvailable = false;

        assertFalse(phone.askForChoice(Arrays.asList("resultado A", "resultado B")));
        assertFalse(phone.choicePending);
        assertEquals(-1, phone.clickedIndex);
    }

    @Test public void failedAnnouncementCancelsPendingChoiceBeforeRecognitionResumes() {
        SimulatedPhone phone = new SimulatedPhone();
        assertTrue(phone.requestSearch("tocar 300 no sete de J Vila", true, false));
        assertTrue(phone.askForChoice(Arrays.asList("resultado A", "resultado B")));
        phone.finishAnnouncement(false);

        assertTrue(phone.listenerActive);
        assertFalse(phone.choose("coloque a segunda opcao", Arrays.asList("resultado A", "resultado B"),
                QUERY_TIME_MS + 1_000L, true, false, false, true));
        assertEquals(-1, phone.clickedIndex);
    }

    @Test public void rejectsOrdinalWhenTheSearchWasNotActuallySubmitted() {
        SimulatedPhone phone = new SimulatedPhone();
        // A successful ACTION_SET_TEXT while the keyboard remains open is not a search submission.
        assertFalse(phone.requestSearch("tocar 300 no sete de J Vila", true, true));
        assertEquals(0, phone.searchesSubmitted);
        assertFalse(phone.askForChoice(Arrays.asList("resultado A", "resultado B")));
        assertEquals(-1, phone.clickedIndex);
    }

    @Test public void rejectsExpiredQueryAndUnavailableCurrentOrdinalWithoutClicking() {
        SimulatedPhone expired = preparedPhone();
        assertFalse(expired.choose("coloque a segunda opcao", Arrays.asList("A", "B"),
                QUERY_TIME_MS + QUERY_MAX_AGE_MS + 1L, true, false, false, true));
        assertEquals(-1, expired.clickedIndex);

        SimulatedPhone shortList = preparedPhone();
        assertFalse(shortList.choose("coloque a segunda opcao", Collections.singletonList("A"),
                QUERY_TIME_MS + 1_000L, true, false, false, true));
        assertEquals(-1, shortList.clickedIndex);
    }

    @Test public void acceptedClickWithoutObservedPlayerDoesNotClaimPlayback() {
        SimulatedPhone phone = preparedPhone();
        assertFalse(phone.choose("coloque a segunda opcao", Arrays.asList("A", "B"),
                QUERY_TIME_MS + 1_000L, true, false, false, false));
        // A tap may have been accepted, but the route reports success only with player evidence.
        assertEquals(1, phone.clickedIndex);
    }

    @Test public void visibleKeyboardOrSearchSuggestionsBlockPlaybackConfirmation() {
        SimulatedPhone keyboard = preparedPhone();
        assertFalse(keyboard.choose("coloque a segunda opcao", Arrays.asList("A", "B"),
                QUERY_TIME_MS + 1_000L, true, true, false, true));

        SimulatedPhone suggestions = preparedPhone();
        assertFalse(suggestions.choose("coloque a segunda opcao", Arrays.asList("A", "B"),
                QUERY_TIME_MS + 1_000L, true, false, true, true));
    }

    private static SimulatedPhone preparedPhone() {
        SimulatedPhone phone = new SimulatedPhone();
        assertTrue(phone.requestSearch("tocar 300 no sete de J Vila", true, false));
        assertTrue(phone.askForChoice(Arrays.asList("resultado A", "resultado B")));
        phone.finishAnnouncement(true);
        return phone;
    }
}
