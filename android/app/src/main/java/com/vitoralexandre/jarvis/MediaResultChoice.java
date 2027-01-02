package com.vitoralexandre.jarvis;

import java.text.Normalizer;
import java.util.Locale;

/** Parses explicit media-choice phrases; callers still validate the live UI result list before clicking. */
final class MediaResultChoice {
    private MediaResultChoice() {}

    static boolean shouldAskBeforeClick(int resultCount, boolean explicitChoice) {
        return resultCount > 1 && !explicitChoice;
    }

    /** Reject YouTube's editable search-suggestion accessibility action as a media result. */
    static boolean isSearchSuggestionLabel(String label) {
        if (label == null) return false;
        String normalized = Normalizer.normalize(label.trim().toLowerCase(Locale.ROOT), Normalizer.Form.NFD)
                .replaceAll("\\p{M}+", "").replaceAll("[^a-z0-9 ]", " ")
                .replaceAll("\\s+", " ").trim();
        String[] prefixes = {
                "editar sugestao", "edit suggestion", "modify suggestion",
                "editar pesquisa", "editar consulta", "edit search query", "edit query"
        };
        for (String prefix : prefixes) {
            if (normalized.equals(prefix) || normalized.startsWith(prefix + " ")) return true;
        }
        return false;
    }

    /**
     * Reject a candidate whose label merely echoes the typed query (search-history
     * row, query suggestion or editable search box) instead of naming a video/track.
     */
    static boolean isQueryEchoCandidate(String label, String query) {
        String chaveRotulo = normalizeLabel(label);
        String chaveTermo = normalizeLabel(query);
        return !chaveRotulo.isEmpty() && chaveRotulo.equals(chaveTermo);
    }

    private static String normalizeLabel(String valor) {
        if (valor == null) return "";
        return Normalizer.normalize(valor.trim().toLowerCase(Locale.ROOT), Normalizer.Form.NFD)
                .replaceAll("\\p{M}+", "").replaceAll("[^a-z0-9 ]", " ")
                .replaceAll("\\s+", " ").trim();
    }

    /**
     * Reconhece a linha de metadados de um card de vídeo, inclusive quando o card
     * mostra público ao vivo em vez de visualizações ("Marília Mendonça · 77 assistindo").
     */
    static boolean isVideoMetadataLine(String label) {
        String norm = normalizeLabel(label);
        if (norm.length() < 8 || norm.length() > 300) return false;
        if (norm.contains("inscrito") || norm.contains("inscritos") || norm.contains("subscriber")) return false;
        boolean mencionaPublico = norm.contains("visualizacoes")
                || norm.contains("views") || norm.contains("vistas")
                || norm.contains("assistindo") || norm.contains("watching")
                || norm.contains("ao vivo") || norm.contains("transmitindo")
                || norm.contains("streaming") || norm.contains("estreia")
                || norm.contains("premiere") || norm.contains("live now");
        return mencionaPublico && norm.matches(".*\\d.*");
    }

    /**
     * 0.105.94 — página/card de contêiner: álbum, playlist ou trilha.
     * O print de 02:43 mostrou o JARVIS parando em “TRILHA - Parte 1 (Ao Vivo)”
     * (“Álbum · 9 vídeos · 67.380 visualizações”). Contêiner não é faixa, mas
     * também não é erro: é um nível a descer.
     */
    static boolean isCollectionMetadataLine(String label) {
        String norm = normalizeLabel(label);
        if (norm.length() < 8 || norm.length() > 300) return false;
        boolean colecao = norm.contains("album") || norm.contains("playlist") || norm.contains("trilha");
        boolean quantidade = norm.contains("video") || norm.contains("videos")
                || norm.contains("faixa") || norm.contains("faixas") || norm.contains("musica");
        return colecao && quantidade;
    }

    /** Recognizes duration badges such as "3:53" and spoken durations such as "2 minutos e 49 segundos". */
    static boolean isDurationLabel(String label) {
        if (label == null) return false;
        String texto = label.trim().toLowerCase(Locale.ROOT);
        if (texto.matches("\\d{1,2}:\\d{2}(:\\d{2})?")) return true;
        String norm = normalizeLabel(texto);
        return norm.matches("(?:\\d+\\s*(?:hora|horas|minuto|minutos|segundo|segundos"
                + "|hour|hours|minute|minutes|second|seconds)\\s*(?:e\\s+)?)+");
    }

    /** A video title is not metadata, a duration badge, a suggestion, a query echo or a navigation label. */
    static boolean isVideoTitleCandidate(String label, String query) {
        if (label == null) return false;
        String titulo = label.trim();
        if (titulo.length() < 6 || titulo.length() > 300) return false;
        if (isSearchSuggestionLabel(titulo) || isQueryEchoCandidate(titulo, query)
                || isVideoMetadataLine(titulo) || isDurationLabel(titulo)) return false;
        String norm = normalizeLabel(titulo);
        if (isNavigationOrShelfLabel(norm)) return false;
        // Card de canal: nome começando com “@” ou linha de inscritos não é faixa.
        if (titulo.startsWith("@")) return false;
        if (norm.contains("inscritos") || norm.contains("subscribers")) return false;
        return true;
    }

    /**
     * Rejeita rótulos de navegação, prateleiras de canais e ações do player que
     * aparecem no meio da lista de resultados (ex.: “Canais de collab”,
     * “Acessar o canal LEGENDA FUNK”) e não são faixas.
     */
    static boolean isNavigationOrShelfLabel(String label) {
        String norm = normalizeLabel(label);
        if (norm.isEmpty()) return true;
        String[] exatos = {
                "inicio", "inscricoes", "notificacoes", "voce", "pesquisar", "buscar",
                "historico", "casa", "explorar", "biblioteca", "home", "subscriptions", "search",
                "canais de collab", "canais em alta", "shorts", "playlists", "mix", "ver todos",
                "mostrar mais", "reproduzir tudo", "inscrever se", "inscrito", "inscrever",
                "compartilhar", "salvar", "curtir", "like", "share", "save", "downloads",
                "comentarios", "comments", "proximo", "anterior", "patrocinado", "publicidade",
                "channels", "collab channels", "trending channels",
                // 0.105.90: botões de ação aparecem como "primeiro acessível" no card
                // e não são faixas. O print de 01:02 mostrou "Menu de ações".
                "menu de acoes", "menu de acao", "menu de opcoes", "mais opcoes",
                "mais acoes", "more options", "actions", "opcoes", "acoes", "menu",
                "youtube music", "abrir menu"
        };
        for (String item : exatos) if (norm.equals(item)) return true;
        String[] trechos = {
                "acessar o canal", "acessar canal", "ver o canal", "abrir o canal",
                "canais de collab", "canais em alta", "ir para o canal", "visit channel",
                "view channel", "go to channel", "canal verificado", "inscrever se no canal",
                "menu de acoes", "menu de acao", "menu de opcoes", "mais opcoes",
                "abrir o menu", "abrir menu", "opcoes do video", "acoes do video"
        };
        for (String trecho : trechos) if (norm.contains(trecho)) return true;
        // Prateleiras e cabeçalhos costumam terminar em "canal" ou "canais".
        return norm.equals("canal") || norm.equals("canais") || norm.endsWith(" canais");
    }

    /**
     * Em conversa de mídia do YouTube, aceita o nome dito sem verbo ("tom de voz de
     * Marília Mendonça"), mas nunca frases de conversa/pergunta.
     */
    static boolean isBareMediaName(String normalized) {
        if (normalized == null) return false;
        String command = normalized.trim()
                .replaceFirst("^jarvis\\s+", "")
                .replaceFirst("^por favor\\s+", "")
                .trim();
        if (command.isEmpty()) return false;
        if (command.length() < 4 || command.length() > 90) return false;
        String[] palavras = command.split("\\s+");
        if (palavras.length < 2 || palavras.length > 8) return false;
        String[] iniciosDeConversa = {
                "que ", "qual ", "quais ", "quem ", "como ", "quando ", "onde ", "porque ", "por que ",
                "voce ", "vc ", "me ", "pode ", "consegue ", "conseguiu ", "quanto ", "quantos ",
                "o que ", "esta ", "ta ", "tudo ", "bom ", "boa ", "oi", "ola", "obrigado", "obrigada",
                "valeu", "sim", "nao", "ok", "beleza", "foi ", "era ", "tem ", "tinha ", "queria saber",
                "me explica", "explica", "fala sobre", "conta sobre", "o que voce", "o que vc"
        };
        for (String inicio : iniciosDeConversa) {
            if (command.equals(inicio.trim()) || command.startsWith(inicio)) return false;
        }
        int palavrasComConteudo = 0;
        for (String palavra : palavras) if (palavra.length() >= 3) palavrasComConteudo++;
        return palavrasComConteudo >= 2;
    }

    /** Reconhece pedidos de playlist: "colocar a playlist 0.1 no modo aleatório", "entrar na playlist X". */
    static boolean isPlaylistRequest(String normalized) {
        if (normalized == null) return false;
        String command = normalized.trim().replaceFirst("^jarvis\\s+", "").replaceFirst("^por favor\\s+", "");
        if (!command.contains("playlist") && !command.contains("play list") && !command.contains("lista de reproducao")) {
            return false;
        }
        String[] verbos = {
                "colocar ", "coloca ", "coloque ", "colque ", "colcar ", "botar ", "bota ", "bote ",
                "entrar ", "entra ", "entre ", "abrir ", "abre ", "abra ", "tocar ", "toca ", "toque ",
                "ouvir ", "escutar ", "reproduzir ", "reproduza ", "por ", "poe ", "poem ", "iniciar ",
                "inicia ", "comecar ", "comeca ", "play "
        };
        for (String verbo : verbos) if (command.startsWith(verbo)) return true;
        return command.startsWith("playlist ") || command.startsWith("minha playlist ")
                || command.startsWith("na playlist ") || command.startsWith("no modo aleatorio");
    }

    /** Nome da playlist dito depois da palavra "playlist", sem o pedido de modo aleatório. */
    static String playlistName(String frase) {
        if (frase == null) return "";
        String texto = frase.trim();
        String minusculo = texto.toLowerCase(Locale.ROOT);
        int posicao = minusculo.indexOf("playlist");
        int tamanho = "playlist".length();
        if (posicao < 0) {
            posicao = minusculo.indexOf("play list");
            tamanho = "play list".length();
        }
        if (posicao < 0) {
            posicao = minusculo.indexOf("lista de reprodução");
            tamanho = "lista de reprodução".length();
        }
        if (posicao < 0) return "";
        String resto = texto.substring(Math.min(posicao + tamanho, texto.length())).trim();
        String chave = normalizeLabel(resto);
        String[] cortes = {"no modo aleatorio", "modo aleatorio", "aleatoria", "aleatorio",
                "no aleatorio", "embaralhada", "embaralhado", "no shuffle", "shuffle", "random"};
        for (String corte : cortes) {
            int achou = chave.indexOf(corte);
            if (achou > 0) {
                chave = chave.substring(0, achou).trim();
                break;
            }
        }
        chave = chave.replaceFirst("^(a|o|as|os|minha|meu|sua|seu|da|do|de)\\s+", "").trim();
        return chave;
    }

    /** Pediu para tocar a playlist no modo aleatório? */
    static boolean playlistShuffle(String normalized) {
        if (normalized == null) return false;
        String chave = normalizeLabel(normalized);
        return chave.contains("aleatori") || chave.contains("embaralhad")
                || chave.contains("shuffle") || chave.contains("random");
    }

    /** An explicit ordinal may re-evaluate the active query only while that query is still recent. */
    static boolean canReevaluateCurrentQuery(String query, long nowMs, long queryUpdatedAtMs, long maxAgeMs) {
        return query != null && !query.trim().isEmpty()
                && queryUpdatedAtMs > 0L && nowMs >= queryUpdatedAtMs
                && maxAgeMs >= 0L && nowMs - queryUpdatedAtMs <= maxAgeMs;
    }

    /** True only when the speaker explicitly delegates the choice of a generic song. */
    static boolean isAnyMusicRequest(String normalizedCommand) {
        if (normalizedCommand == null) return false;
        String command = Normalizer.normalize(normalizedCommand.trim().toLowerCase(Locale.ROOT), Normalizer.Form.NFD)
                .replaceAll("\\p{M}+", "").replaceAll("[^a-z0-9 ]", " ").replaceAll("\\s+", " ").trim();
        if (command.startsWith("jarvis ")) command = command.substring("jarvis ".length()).trim();
        if (command.startsWith("por favor ")) command = command.substring("por favor ".length()).trim();
        String[] prefixes = {"quero ouvir ", "quero escutar ", "quero tocar ", "quero ",
                "toca ", "toque ", "tocar ", "coloca ", "coloque ", "colocar ",
                "bota ", "bote ", "botar ", "reproduza ", "reproduzir "};
        for (String prefix : prefixes) {
            if (command.startsWith(prefix)) {
                command = command.substring(prefix.length()).trim();
                break;
            }
        }
        switch (command) {
            case "qualquer musica": case "musica qualquer": case "uma musica qualquer":
            case "qualquer faixa": case "faixa qualquer": case "musica aleatoria":
            case "uma musica aleatoria": case "qualquer musica aleatoria":
                return true;
            default:
                return false;
        }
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
        String command = normalizeChoiceCommand(normalizedCommand);
        boolean explicitVerb = command.matches("^(?:por favor )?(?:selecione|selecionar|escolha|escolher|toque|tocar|coloque|coloca|colocar|bota|bote|botar|poe|ponha)\\s+.*$");
        boolean namesOption = command.matches(".*\\b(?:opcao|resultado|faixa)\\b.*");
        return requestedIndex(command) >= 0 && (explicitVerb || namesOption);
    }

    /** Returns a zero-based option index, or -1 when the command is not an ordinal choice. */
    static int requestedIndex(String normalizedCommand) {
        if (normalizedCommand == null) return -1;
        String command = normalizeChoiceCommand(normalizedCommand);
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

    private static String normalizeChoiceCommand(String command) {
        return Normalizer.normalize(command.trim().toLowerCase(Locale.ROOT), Normalizer.Form.NFD)
                .replaceAll("\\p{M}+", "").replaceAll("[^a-z0-9 ]", " ")
                .replaceAll("\\s+", " ").trim();
    }
}
