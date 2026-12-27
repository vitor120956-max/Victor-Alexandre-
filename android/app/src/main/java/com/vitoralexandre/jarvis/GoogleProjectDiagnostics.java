package com.vitoralexandre.jarvis;

import java.util.ArrayDeque;
import java.util.ArrayList;
import java.util.Deque;
import java.util.EnumMap;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Map;
import java.util.Set;

/**
 * Bounded trace for the assisted Google project flow. The event stream is
 * limited to allowlisted stage/outcome codes, elapsed time, and counters.
 * Separately, a bounded snapshot can hold visible Cloud Console text, the
 * specifically identified project-name value, generated Project ID, and UI
 * resource IDs. Callers must never pass passwords, MFA codes, tokens, cookies,
 * or values from login/credential fields.
 */
final class GoogleProjectDiagnostics {
    static final int MAX_EVENTS = 24;
    static final int MAX_SCREEN_TEXT_CHARS = 12_000;
    static final int MAX_FIELD_VALUE_CHARS = 120;
    static final int MAX_RESOURCE_IDS = 12;
    static final int MAX_RESOURCE_ID_CHARS = 160;

    enum Stage {
        SESSION, URL_OPEN, UI_READY, ACTIVE_WINDOW, CLOUD_PAGE, SIGN_IN,
        CREATE_FORM, ACCESSIBILITY_FIELD, OCR_CAPTURE, OCR_MATCH,
        FIELD_GESTURE, SET_TEXT, READBACK, CREATE_BUTTON, CREATE_CLICK,
        PROJECT_ID, COMPLETE, CANCELLED, TIMEOUT, ERROR
    }

    enum Outcome {
        STARTED, ACCEPTED, REJECTED, BLOCKED_ACTIVE, AVAILABLE, MISSING,
        DETECTED, NOT_DETECTED, UNIQUE, NONE, AMBIGUOUS, MATCHED,
        NOT_MATCHED, DISPATCHED, CONFIRMED, UNCONFIRMED, VISIBLE,
        NOT_VISIBLE, WAITING, FAILED
    }

    enum Counter {
        POLL_TICKS, ROOT_MISSING, BROWSER_CHECKS, ACCESSIBILITY_LABELS,
        EDITABLE_NODES, OCR_ATTEMPTS, OCR_LABELS, OCR_VALUES,
        OCR_UNIQUE_TARGET, OCR_POSITION_NODE_MATCHES, SET_TEXT_ATTEMPTS,
        SET_TEXT_ACCEPTED, READBACK_EXACT, CREATE_BUTTONS, CREATE_CLICKS,
        CREATE_CLICK_ACCEPTED, PROJECT_ID_VISIBLE
    }

    private static final class Event {
        final long elapsedMs;
        final Stage stage;
        final Outcome outcome;
        int repeats = 1;

        Event(long elapsedMs, Stage stage, Outcome outcome) {
            this.elapsedMs = elapsedMs;
            this.stage = stage;
            this.outcome = outcome;
        }
    }

    private final Deque<Event> events = new ArrayDeque<>();
    private final EnumMap<Counter, Integer> counters = new EnumMap<>(Counter.class);
    private final Set<String> resourceIds = new LinkedHashSet<>();
    private long startedAtMs;
    private String screenText = "";
    private String projectNameValue = "";
    private String projectId = "";
    private Stage latestStage = Stage.SESSION;
    private Outcome latestOutcome = Outcome.STARTED;

    synchronized void reset(long nowElapsedMs) {
        events.clear();
        counters.clear();
        resourceIds.clear();
        screenText = "";
        projectNameValue = "";
        projectId = "";
        startedAtMs = nowElapsedMs;
        latestStage = Stage.SESSION;
        latestOutcome = Outcome.STARTED;
        record(nowElapsedMs, Stage.SESSION, Outcome.STARTED);
    }

    synchronized void record(long nowElapsedMs, Stage stage, Outcome outcome) {
        if (stage == null || outcome == null) return;
        long relative = Math.max(0L, nowElapsedMs - startedAtMs);
        Event previous = events.peekLast();
        if (previous != null && previous.stage == stage && previous.outcome == outcome) {
            previous.repeats++;
        } else {
            while (events.size() >= MAX_EVENTS) events.removeFirst();
            events.addLast(new Event(relative, stage, outcome));
        }
        latestStage = stage;
        latestOutcome = outcome;
    }

    synchronized void setCount(Counter counter, int value) {
        if (counter == null) return;
        counters.put(counter, Math.max(0, value));
    }

    synchronized void increment(Counter counter) {
        if (counter == null) return;
        counters.put(counter, count(counter) + 1);
    }

    synchronized int count(Counter counter) {
        Integer value = counters.get(counter);
        return value == null ? 0 : value;
    }

    synchronized void setScreenText(String value) {
        if (value == null) return;
        screenText = value.length() <= MAX_SCREEN_TEXT_CHARS
                ? value : value.substring(0, MAX_SCREEN_TEXT_CHARS);
    }

    synchronized void appendScreenText(String value) {
        if (value == null || value.isEmpty()) return;
        String combined = screenText.isEmpty() ? value : screenText + "\n[OCR local]\n" + value;
        screenText = combined.length() <= MAX_SCREEN_TEXT_CHARS
                ? combined : combined.substring(0, MAX_SCREEN_TEXT_CHARS);
    }

    synchronized void setProjectNameValue(String value) {
        if (value == null) return;
        projectNameValue = value.length() <= MAX_FIELD_VALUE_CHARS
                ? value : value.substring(0, MAX_FIELD_VALUE_CHARS);
    }

    synchronized void setProjectId(String value) {
        if (value == null) return;
        projectId = value.length() <= MAX_FIELD_VALUE_CHARS
                ? value : value.substring(0, MAX_FIELD_VALUE_CHARS);
    }

    synchronized void addResourceId(String value) {
        if (value == null || value.trim().isEmpty() || resourceIds.size() >= MAX_RESOURCE_IDS) return;
        String id = value.trim();
        resourceIds.add(id.length() <= MAX_RESOURCE_ID_CHARS
                ? id : id.substring(0, MAX_RESOURCE_ID_CHARS));
    }

    synchronized String screenText() { return screenText; }
    synchronized String projectNameValue() { return projectNameValue; }
    synchronized String projectId() { return projectId; }
    synchronized List<String> resourceIds() { return new ArrayList<>(resourceIds); }

    /** Stable, compact summary suitable for a local error message or state endpoint. */
    synchronized String summary(long nowElapsedMs) {
        StringBuilder output = new StringBuilder(512);
        output.append("stage=").append(latestStage.name())
                .append(";outcome=").append(latestOutcome.name())
                .append(";elapsed_ms=").append(Math.max(0L, nowElapsedMs - startedAtMs))
                .append(";counts=");
        boolean first = true;
        for (Counter counter : Counter.values()) {
            if (!first) output.append(',');
            first = false;
            output.append(counter.name().toLowerCase(java.util.Locale.ROOT))
                    .append(':').append(count(counter));
        }
        output.append(";trace=");
        first = true;
        for (Event event : events) {
            if (!first) output.append('|');
            first = false;
            output.append(event.stage.name()).append(':').append(event.outcome.name())
                    .append('@').append(event.elapsedMs).append("x").append(event.repeats);
        }
        return output.toString();
    }

    synchronized int eventCount() {
        return events.size();
    }

    synchronized Map<Counter, Integer> counterSnapshot() {
        return new EnumMap<>(counters);
    }
}
