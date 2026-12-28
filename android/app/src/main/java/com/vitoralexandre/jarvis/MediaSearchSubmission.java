package com.vitoralexandre.jarvis;

/** Pure gate: an accepted Android action is not proof that the search was submitted. */
final class MediaSearchSubmission {
    private MediaSearchSubmission() {}

    static boolean wasObserved(boolean actionAccepted, boolean imeVisibleBefore, boolean imeVisibleAfter) {
        return actionAccepted && imeVisibleBefore && !imeVisibleAfter;
    }
}
