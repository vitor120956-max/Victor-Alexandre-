package com.vitoralexandre.jarvis;

import java.text.Normalizer;
import java.util.ArrayList;
import java.util.Comparator;
import java.util.List;
import java.util.Locale;
import java.util.regex.Pattern;

/** Pure matching and safety rules for the Google project-name field. */
final class GoogleProjectLogic {
    static final int MAX_SET_TEXT_ATTEMPTS = 3;
    private static final Pattern DEFAULT_PROJECT_NAME = Pattern.compile("^(?:my project|meu projeto)\\s+\\d+$");

    private GoogleProjectLogic() {}

    static final class Bounds {
        final int left, top, right, bottom;

        Bounds(int left, int top, int right, int bottom) {
            this.left = left;
            this.top = top;
            this.right = right;
            this.bottom = bottom;
        }

        int width() { return Math.max(0, right - left); }
        int height() { return Math.max(0, bottom - top); }
        int centerX() { return left + (right - left) / 2; }
        int centerY() { return top + (bottom - top) / 2; }

        Bounds union(Bounds other) {
            return new Bounds(Math.min(left, other.left), Math.min(top, other.top),
                    Math.max(right, other.right), Math.max(bottom, other.bottom));
        }

        boolean containsCenterOf(Bounds target) {
            return target != null && left <= target.centerX() && target.centerX() < right
                    && top <= target.centerY() && target.centerY() < bottom;
        }
    }

    static final class Snippet {
        final String text;
        final Bounds bounds;

        Snippet(String text, Bounds bounds) {
            this.text = text == null ? "" : text;
            this.bounds = bounds;
        }
    }

    static final class Match {
        final int labelCount;
        final int valueCount;
        final Bounds target;

        Match(int labelCount, int valueCount, Bounds target) {
            this.labelCount = labelCount;
            this.valueCount = valueCount;
            this.target = target;
        }

        boolean hasUniqueTarget() { return labelCount == 1 && valueCount == 1 && target != null; }
        boolean sawLabel() { return labelCount > 0; }
    }

    static Match findProjectNameTarget(List<Snippet> input, String expectedName) {
        List<Snippet> snippets = new ArrayList<>();
        for (Snippet item : input) {
            if (item != null && item.bounds != null && !item.text.trim().isEmpty()) snippets.add(item);
        }
        snippets.addAll(horizontalCombinations(snippets));

        List<Bounds> labels = new ArrayList<>();
        for (Snippet snippet : snippets) {
            if (isProjectNameLabel(normalize(snippet.text))) addUnique(labels, snippet.bounds);
        }
        if (labels.size() != 1) return new Match(labels.size(), 0, null);
        Bounds label = labels.get(0);

        String expected = normalize(expectedName);
        List<Bounds> values = new ArrayList<>();
        for (Snippet snippet : snippets) {
            String value = normalize(snippet.text);
            if (!nearLabel(snippet.bounds, label)) continue;
            if (value.isEmpty() || value.contains("project id") || value.contains("id do projeto")) continue;
            if ((!expected.isEmpty() && value.equals(expected)) || DEFAULT_PROJECT_NAME.matcher(value).matches()) {
                addUnique(values, snippet.bounds);
            }
        }
        return new Match(labels.size(), values.size(), values.size() == 1 ? values.get(0) : null);
    }

    static boolean mayAttemptSetText(int completedAttempts) {
        return completedAttempts >= 0 && completedAttempts < MAX_SET_TEXT_ATTEMPTS;
    }

    static boolean nameConfirmed(String expected, String actual) {
        return expected != null && actual != null && expected.equals(actual);
    }

    static boolean sessionIsCurrent(long expected, long current, long cancelled) {
        return expected > 0 && expected == current && expected != cancelled;
    }

    private static List<Snippet> horizontalCombinations(List<Snippet> input) {
        List<Snippet> result = new ArrayList<>();
        List<Snippet> sorted = new ArrayList<>(input);
        sorted.sort(Comparator.comparingInt((Snippet item) -> item.bounds.centerY())
                .thenComparingInt(item -> item.bounds.left));
        for (int start = 0; start < sorted.size(); start++) {
            StringBuilder text = new StringBuilder();
            Bounds union = null;
            Snippet previous = null;
            for (int end = start; end < sorted.size() && end < start + 7; end++) {
                Snippet item = sorted.get(end);
                if (previous != null) {
                    int height = Math.max(1, Math.max(previous.bounds.height(), item.bounds.height()));
                    int gap = item.bounds.left - previous.bounds.right;
                    if (Math.abs(item.bounds.centerY() - previous.bounds.centerY()) > Math.max(24, height * 2)
                            || gap > Math.max(36, height * 3) || gap < -height) break;
                }
                if (text.length() > 0) text.append(' ');
                text.append(item.text);
                union = union == null ? item.bounds : union.union(item.bounds);
                if (end > start) result.add(new Snippet(text.toString(), union));
                previous = item;
            }
        }
        return result;
    }

    private static boolean isProjectNameLabel(String text) {
        return text.contains("nome do projeto") || text.contains("nome projeto")
                || text.contains("nome de projeto") || text.contains("project name");
    }

    private static boolean nearLabel(Bounds candidate, Bounds label) {
        int height = Math.max(1, label.height());
        boolean below = candidate.centerY() > label.centerY()
                && candidate.top >= label.top - height
                && candidate.top <= label.bottom + Math.max(120, height * 10)
                && candidate.left <= label.right + Math.max(90, label.width() / 2)
                && candidate.right >= label.left - Math.max(40, label.width() / 4);
        boolean right = candidate.left >= label.right - Math.max(8, height / 2)
                && Math.abs(candidate.centerY() - label.centerY()) <= Math.max(42, height * 2);
        return below || right;
    }

    private static void addUnique(List<Bounds> output, Bounds candidate) {
        for (Bounds existing : output) if (overlapAtLeast70Percent(existing, candidate)) return;
        output.add(candidate);
    }

    private static boolean overlapAtLeast70Percent(Bounds a, Bounds b) {
        int width = Math.max(0, Math.min(a.right, b.right) - Math.max(a.left, b.left));
        int height = Math.max(0, Math.min(a.bottom, b.bottom) - Math.max(a.top, b.top));
        long intersection = (long) width * height;
        long smaller = Math.min((long) a.width() * a.height(), (long) b.width() * b.height());
        return smaller > 0 && intersection * 100 >= smaller * 70;
    }

    private static String normalize(String value) {
        if (value == null) return "";
        return Normalizer.normalize(value, Normalizer.Form.NFD).replaceAll("\\p{M}+", "")
                .toLowerCase(Locale.ROOT).replaceAll("[^a-z0-9]+", " ").trim();
    }
}
