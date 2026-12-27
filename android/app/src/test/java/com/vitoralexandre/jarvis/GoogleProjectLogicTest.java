package com.vitoralexandre.jarvis;

import org.junit.Test;

import java.util.Arrays;
import java.util.Collections;

import static org.junit.Assert.*;

public class GoogleProjectLogicTest {
    private static GoogleProjectLogic.Bounds box(int left, int top, int right, int bottom) {
        return new GoogleProjectLogic.Bounds(left, top, right, bottom);
    }

    @Test public void rejoinsSplitPortugueseLabelAndProjectDefault() {
        GoogleProjectLogic.Match match = GoogleProjectLogic.findProjectNameTarget(Arrays.asList(
                new GoogleProjectLogic.Snippet("Nome", box(20, 100, 65, 120)),
                new GoogleProjectLogic.Snippet("do", box(68, 100, 84, 120)),
                new GoogleProjectLogic.Snippet("projeto *", box(87, 100, 160, 120)),
                new GoogleProjectLogic.Snippet("My", box(22, 130, 47, 152)),
                new GoogleProjectLogic.Snippet("Project", box(50, 130, 112, 152)),
                new GoogleProjectLogic.Snippet("22080", box(116, 130, 174, 152))
        ), "JARVIS Workspace");

        assertTrue(match.sawLabel());
        assertTrue(match.hasUniqueTarget());
        assertEquals(22, match.target.left);
        assertEquals(174, match.target.right);
    }

    @Test public void rejectsDuplicateValueOrLabelAsAmbiguous() {
        GoogleProjectLogic.Match match = GoogleProjectLogic.findProjectNameTarget(Arrays.asList(
                new GoogleProjectLogic.Snippet("Nome do projeto", box(10, 100, 180, 122)),
                new GoogleProjectLogic.Snippet("My Project 22080", box(12, 130, 180, 154)),
                new GoogleProjectLogic.Snippet("My Project 22080", box(220, 130, 390, 154))
        ), "JARVIS Workspace");

        assertFalse(match.hasUniqueTarget());
        assertEquals(2, match.valueCount);
        assertNull(match.target);
    }

    @Test public void targetMustBeInsideOnlyTheMatchedEditableNode() {
        GoogleProjectLogic.Bounds target = box(20, 20, 40, 40);
        assertTrue(box(20, 20, 41, 41).containsCenterOf(target)); // center is inside
        assertTrue(box(30, 30, 50, 50).containsCenterOf(target)); // left/top boundary is inclusive
        assertFalse(box(31, 20, 50, 40).containsCenterOf(target)); // center is left of node
        assertFalse(box(20, 31, 40, 50).containsCenterOf(target)); // center is above node
        assertFalse(box(0, 0, 30, 40).containsCenterOf(target)); // right edge excludes center
        assertFalse(box(0, 0, 40, 30).containsCenterOf(target)); // bottom edge excludes center
    }

    @Test public void acceptedActionIsNotEnoughWithoutExactReadback() {
        assertFalse(GoogleProjectLogic.nameConfirmed("JARVIS Workspace", "My Project 22080"));
        assertFalse(GoogleProjectLogic.nameConfirmed("JARVIS Workspace", null));
        assertFalse(GoogleProjectLogic.nameConfirmed("JARVIS Workspace", " JARVIS Workspace "));
        assertTrue(GoogleProjectLogic.nameConfirmed("JARVIS Workspace", "JARVIS Workspace"));
    }

    @Test public void setTextRetriesAreBoundedAndCancellationInvalidatesSession() {
        assertTrue(GoogleProjectLogic.mayAttemptSetText(0));
        assertTrue(GoogleProjectLogic.mayAttemptSetText(2));
        assertFalse(GoogleProjectLogic.mayAttemptSetText(3));
        assertFalse(GoogleProjectLogic.sessionIsCurrent(7, 7, 7));
        assertFalse(GoogleProjectLogic.sessionIsCurrent(7, 8, 0));
        assertTrue(GoogleProjectLogic.sessionIsCurrent(8, 8, 7));
    }

    @Test public void uniqueAccessibilityFieldIsRequiredNoLooseFallback() {
        GoogleProjectLogic.Match noLabel = GoogleProjectLogic.findProjectNameTarget(
                Collections.singletonList(new GoogleProjectLogic.Snippet("My Project 22080", box(20, 130, 180, 154))),
                "JARVIS Workspace");
        assertFalse(noLabel.hasUniqueTarget());
        assertEquals(0, noLabel.labelCount);
    }
}
