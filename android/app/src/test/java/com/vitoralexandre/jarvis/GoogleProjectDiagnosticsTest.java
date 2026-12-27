package com.vitoralexandre.jarvis;

import org.junit.Test;

import static org.junit.Assert.*;

public class GoogleProjectDiagnosticsTest {
    @Test public void traceIsBoundedAndCollapsesRepeatedPollingStages() {
        GoogleProjectDiagnostics diagnostics = new GoogleProjectDiagnostics();
        diagnostics.reset(1_000L);
        diagnostics.record(1_100L, GoogleProjectDiagnostics.Stage.ACTIVE_WINDOW,
                GoogleProjectDiagnostics.Outcome.WAITING);
        diagnostics.record(1_200L, GoogleProjectDiagnostics.Stage.ACTIVE_WINDOW,
                GoogleProjectDiagnostics.Outcome.WAITING);

        String summary = diagnostics.summary(1_250L);
        assertTrue(summary.contains("stage=ACTIVE_WINDOW;outcome=WAITING;elapsed_ms=250"));
        assertTrue(summary.contains("ACTIVE_WINDOW:WAITING@100x2"));
        assertEquals(2, diagnostics.eventCount()); // SESSION plus one collapsed repeated stage
    }

    @Test public void traceOnlySerializesAllowlistedCodesAndNumericCounts() {
        GoogleProjectDiagnostics diagnostics = new GoogleProjectDiagnostics();
        diagnostics.reset(500L);
        diagnostics.setCount(GoogleProjectDiagnostics.Counter.OCR_LABELS, 1);
        diagnostics.setCount(GoogleProjectDiagnostics.Counter.OCR_VALUES, 0);
        diagnostics.record(700L, GoogleProjectDiagnostics.Stage.OCR_MATCH,
                GoogleProjectDiagnostics.Outcome.NOT_MATCHED);

        String summary = diagnostics.summary(900L);
        assertTrue(summary.contains("ocr_labels:1"));
        assertTrue(summary.contains("ocr_values:0"));
        assertTrue(summary.contains("stage=OCR_MATCH;outcome=NOT_MATCHED;elapsed_ms=400"));
        assertFalse(summary.contains("Project ID"));
        assertFalse(summary.contains("email"));
    }

    @Test public void detailSnapshotIsBoundedAndResetBetweenAttempts() {
        GoogleProjectDiagnostics diagnostics = new GoogleProjectDiagnostics();
        diagnostics.reset(0L);
        diagnostics.setScreenText("x".repeat(GoogleProjectDiagnostics.MAX_SCREEN_TEXT_CHARS + 50));
        diagnostics.setProjectNameValue("JARVIS Workspace");
        diagnostics.setProjectId("jarvis-cloud-123");
        diagnostics.addResourceId("com.google:id/project-name");
        assertEquals(GoogleProjectDiagnostics.MAX_SCREEN_TEXT_CHARS, diagnostics.screenText().length());
        assertEquals("JARVIS Workspace", diagnostics.projectNameValue());
        assertEquals("jarvis-cloud-123", diagnostics.projectId());
        assertEquals(1, diagnostics.resourceIds().size());

        diagnostics.reset(10L);
        assertEquals("", diagnostics.screenText());
        assertEquals("", diagnostics.projectNameValue());
        assertEquals("", diagnostics.projectId());
        assertTrue(diagnostics.resourceIds().isEmpty());
    }

    @Test public void traceRetainsOnlyTheLatestMaximumNumberOfEvents() {
        GoogleProjectDiagnostics diagnostics = new GoogleProjectDiagnostics();
        diagnostics.reset(0L);
        for (int i = 0; i < GoogleProjectDiagnostics.MAX_EVENTS + 8; i++) {
            diagnostics.record(i + 1L, GoogleProjectDiagnostics.Stage.OCR_CAPTURE,
                    (i % 2 == 0) ? GoogleProjectDiagnostics.Outcome.ACCEPTED
                            : GoogleProjectDiagnostics.Outcome.FAILED);
        }

        String summary = diagnostics.summary(100L);
        assertTrue(summary.contains("elapsed_ms=100"));
        assertFalse(summary.contains("SESSION:STARTED@0x1"));
        assertTrue(summary.length() < 4_000);
    }
}
