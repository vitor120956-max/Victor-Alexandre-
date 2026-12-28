package com.vitoralexandre.jarvis;

import java.util.Locale;

/** Parses ordinal choices only; the caller must also have a live pending result list. */
final class MediaResultChoice {
    private MediaResultChoice() {}

    static boolean shouldAskBeforeClick(int resultCount, boolean explicitChoice) {
        return resultCount > 1 && !explicitChoice;
    }

    static boolean isRepeatSearchCommand(String normalizedCommand) {
        if (normalizedCommand == null) return false;
        String command = normalizedCommand.trim().toLowerCase(Locale.ROOT).replaceAll("\\s+", " ");
        switch (command) {
            case "pesquisar novamente": case "buscar novamente": case "pesquisa novamente": case "busca novamente":
            case "pesquisar de novo": case "buscar de novo": case "pesquisa de novo": case "busca de novo":
            case "repetir pesquisa": case "repetir busca": case "refazer pesquisa": case "refazer busca":
                return true;
            default:
                return false;
        }
    }

    static boolean isSelectionCommand(String normalizedCommand) {
        if (normalizedCommand == null) return false;
        String command = normalizedCommand.trim().toLowerCase(Locale.ROOT);
        boolean explicitVerb = command.matches("^(?:por favor )?(?:selecione|selecionar|escolha|escolher|toque|tocar|coloque|coloca|colocar|bota|bote|botar|poe|ponha)\\s+.*$");
        boolean namesOption = command.matches(".*\\b(?:opcao|resultado|faixa)\\b.*");
        return requestedIndex(command) >= 0 && (explicitVerb || namesOption);
    }

    /** Returns a zero-based option index, or -1 when the command is not an ordinal choice. */
    static int requestedIndex(String normalizedCommand) {
        if (normalizedCommand == null) return -1;
        String command = normalizedCommand.trim().toLowerCase(Locale.ROOT).replaceAll("\\s+", " ");
        command = command.replaceFirst("^(?:por favor )?(?:selecione|selecionar|escolha|escolher|toque|tocar|coloque|coloca|colocar|bota|bote|botar|poe|ponha)\\s+", "");
        command = command.replaceFirst("^(?:a|o|na|no)\\s+", "");
        command = command.replaceFirst("^(?:opcao|resultado|faixa)\\s+(?:numero\\s+)?", "");
        command = command.replaceFirst("\\s+(?:opcao|resultado|faixa)$", "");
        command = command.replaceFirst("^numero\\s+", "");
        switch (command) {
            case "primeira": case "primeiro": case "1": case "1a": case "um": case "uma": return 0;
            case "segunda": case "segundo": case "2": case "2a": case "dois": case "duas": return 1;
            case "terceira": case "terceiro": case "3": case "3a": case "tres": return 2;
            case "quarta": case "quarto": case "4": case "4a": case "quatro": return 3;
            default: return -1;
        }
    }
}
