package com.vitoralexandre.jarvis;

/** Fail-closed evidence gate for deciding whether a clicked candidate opened a playing result. */
final class MediaResultSelection {
    private MediaResultSelection() {}

    static boolean wasConfirmed(boolean clickAccepted, boolean imeVisible,
                                boolean searchSuggestionsVisible, boolean playerPauseVisible) {
        return clickAccepted && !imeVisible && !searchSuggestionsVisible && playerPauseVisible;
    }
}
