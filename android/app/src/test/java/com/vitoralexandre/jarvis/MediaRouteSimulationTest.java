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

    /** Synthetic PCM source; frames are accepted only while permission and capture are active. */
    private static final class SimulatedMicrophone {
        boolean permissionGranted = true;
        boolean running;
        boolean pausedForTts;
        int acceptedFrames;
        double peak;

        boolean start() {
            running = permissionGranted;
            return running;
        }

        void feed(short[] samples) {
            if (!running || pausedForTts || samples == null) return;
            for (short sample : samples) {
                acceptedFrames++;
                peak = Math.max(peak, Math.abs((int) sample) / 32768.0);
            }
        }

        void pauseForTts() { pausedForTts = true; }
        void resumeAfterTts() { pausedForTts = false; }
        boolean isListening() { return running && !pausedForTts; }
    }

    /** Scripted offline ASR callbacks. Text is scenario input, never inferred from the PCM. */
    private static final class SimulatedOfflineAsr {
        final List<String> partials = new java.util.ArrayList<>();
        String finalText = "";
        boolean onlineFallbackUsed;

        boolean replay(SimulatedMicrophone microphone, String partial, String result) {
            if (microphone == null || !microphone.isListening()) return false;
            microphone.feed(new short[]{0, 4096, 8192, 2048});
            if (partial != null && !partial.trim().isEmpty()) partials.add(partial.trim());
            finalText = result == null ? "" : result.trim();
            return !finalText.isEmpty();
        }

        boolean finalResultIsMediaCommand() {
            return JarvisListeningService.isMediaRequest(finalText);
        }
    }

    /** TTS callback simulator: records the utterance and models pause, completion, and resume. */
    private static final class SimulatedOfflineTts {
        String lastUtterance = "";
        int completedUtterances;
        boolean available = true;

        boolean speak(String text, SimulatedMicrophone microphone, boolean completes) {
            if (!available || text == null || text.trim().isEmpty()) return false;
            lastUtterance = text.trim();
            microphone.pauseForTts();
            microphone.feed(new short[]{12000, 16000}); // assistant audio must not be captured as a user command
            if (completes) completedUtterances++;
            microphone.resumeAfterTts();
            return completes;
        }
    }

    /** Mock YouTube ReVanced window with a real search/IME transition and an accessible result list. */
    private static final class SimulatedMediaScreen {
        String searchField = "";
        String submittedQuery = "";
        List<String> accessibleResults = Collections.emptyList();
        boolean keyboardVisible = true;
        boolean searchSuggestionsVisible;
        boolean playerPauseVisible;
        int searchSubmissions;
        int clickedIndex = -1;

        boolean typeSearch(String text) {
            searchField = text == null ? "" : text;
            keyboardVisible = true;
            return !searchField.isEmpty();
        }

        boolean submitSearch(boolean searchActionAccepted) {
            boolean keyboardBefore = keyboardVisible;
            if (searchActionAccepted) keyboardVisible = false;
            boolean submitted = MediaSearchSubmission.wasObserved(
                    searchActionAccepted, keyboardBefore, keyboardVisible);
            if (submitted) {
                submittedQuery = searchField;
                searchSubmissions++;
                searchSuggestionsVisible = false;
            }
            return submitted;
        }

        void showResults(List<String> results) {
            accessibleResults = new java.util.ArrayList<>(results);
            searchSuggestionsVisible = false;
        }

        boolean clickAccessibleResult(int index, boolean appAcceptsClick, boolean playerStarts) {
            if (!appAcceptsClick || index < 0 || index >= accessibleResults.size()) return false;
            clickedIndex = index;
            if (playerStarts) playerPauseVisible = true;
            return true;
        }
    }

    @Test public void replaysMicrophoneAsrScreenTtsOrdinalAndPlayerAsOneRoute() {
        SimulatedMicrophone microphone = new SimulatedMicrophone();
        SimulatedOfflineAsr asr = new SimulatedOfflineAsr();
        SimulatedOfflineTts tts = new SimulatedOfflineTts();
        SimulatedMediaScreen screen = new SimulatedMediaScreen();
        assertTrue(microphone.start());

        assertTrue(asr.replay(microphone, "tocar 300 no sete", "tocar 300 no sete de J Vila"));
        assertTrue(microphone.peak > 0.0);
        assertTrue(asr.finalResultIsMediaCommand());
        int capturedBeforeTts = microphone.acceptedFrames;

        String query = JarvisAccessibilityService.extrairConsultaDeMidia(asr.finalText);
        assertTrue(screen.typeSearch(query));
        assertTrue(screen.submitSearch(true));
        assertEquals(query, screen.submittedQuery);
        screen.showResults(Arrays.asList("300 no Sete — ao vivo", "300 — J Vila"));
        assertTrue(MediaResultChoice.shouldAskBeforeClick(screen.accessibleResults.size(), false));
        assertEquals(-1, screen.clickedIndex);

        assertTrue(tts.speak("Primeira: 300 no Sete ao vivo. Segunda: 300 — J Vila. Qual você escolhe?",
                microphone, true));
        assertEquals(capturedBeforeTts, microphone.acceptedFrames);
        assertTrue(microphone.isListening());
        assertTrue(tts.lastUtterance.contains("Segunda"));

        assertTrue(asr.replay(microphone, "coloque a segunda", "coloque a segunda opcao"));
        assertEquals(1, MediaResultChoice.requestedIndex(asr.finalText));
        // The accessible live list changed after the prompt; use its current order without resubmitting.
        screen.showResults(Arrays.asList("300 no Sete — ao vivo", "300 — J Vila", "300 — remix"));
        assertTrue(screen.clickAccessibleResult(1, true, true));
        assertTrue(MediaResultSelection.wasConfirmed(true, screen.keyboardVisible,
                screen.searchSuggestionsVisible, screen.playerPauseVisible));
        assertEquals(1, screen.clickedIndex);
        assertEquals(1, screen.searchSubmissions);
        assertFalse(asr.onlineFallbackUsed);
    }

    @Test public void simulatedMicrophonePermissionAndTtsFailureNeverProduceAnOrdinalChoice() {
        SimulatedMicrophone deniedMic = new SimulatedMicrophone();
        deniedMic.permissionGranted = false;
        assertFalse(deniedMic.start());
        SimulatedOfflineAsr asr = new SimulatedOfflineAsr();
        assertFalse(asr.replay(deniedMic, "tocar música", "tocar música"));

        SimulatedMicrophone microphone = new SimulatedMicrophone();
        assertTrue(microphone.start());
        SimulatedOfflineTts tts = new SimulatedOfflineTts();
        tts.available = false;
        assertFalse(tts.speak("Escolha uma opção", microphone, true));
        assertTrue(microphone.isListening());
        SimulatedPhone phone = preparedPhone();
        phone.finishAnnouncement(false);
        assertFalse(phone.choose("coloque a segunda opcao", Arrays.asList("A", "B"),
                QUERY_TIME_MS + 1_000L, true, false, false, true));
        assertEquals(-1, phone.clickedIndex);
    }

    @Test public void simulatedImeMustCloseAndPlayerMustAppearBeforeRouteReportsSuccess() {
        SimulatedMediaScreen screen = new SimulatedMediaScreen();
        assertTrue(screen.typeSearch("300 no sete de J Vila"));
        assertFalse(screen.submitSearch(false));
        assertTrue(screen.keyboardVisible);
        assertEquals(0, screen.searchSubmissions);

        assertTrue(screen.submitSearch(true));
        screen.showResults(Arrays.asList("resultado 1", "resultado 2"));
        assertTrue(screen.clickAccessibleResult(1, true, false));
        assertFalse(MediaResultSelection.wasConfirmed(true, screen.keyboardVisible,
                screen.searchSuggestionsVisible, screen.playerPauseVisible));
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
