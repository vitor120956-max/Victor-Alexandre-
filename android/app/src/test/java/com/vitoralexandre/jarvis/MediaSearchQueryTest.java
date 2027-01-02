package com.vitoralexandre.jarvis;

import org.junit.Test;

import static org.junit.Assert.assertEquals;
import static org.junit.Assert.assertFalse;
import static org.junit.Assert.assertTrue;

public class MediaSearchQueryTest {
    @Test public void extractsAskedTrackAcrossCommonSpeechVariants() {
        assertEquals("300 no set de J Vila",
                JarvisAccessibilityService.extrairConsultaDeMidia("colcar 300 no set de J Vila"));
        assertEquals("300 no sete de J Vila",
                JarvisAccessibilityService.extrairConsultaDeMidia("colocar 300 no sete de J Vila"));
    }

    @Test public void rejectsActionMenuLabelsAsTrackTitles() {
        // Relato físico de 01:02 na 0.105.89: o JARVIS tocou no botão de três pontos
        // e anunciou "selecionei a primeira opção acessível ('Menu de ações')".
        assertTrue(MediaResultChoice.isNavigationOrShelfLabel("Menu de ações"));
        assertTrue(MediaResultChoice.isNavigationOrShelfLabel("Mais opções"));
        assertFalse(MediaResultChoice.isVideoTitleCandidate("Menu de ações", "sorriso maroto"));
        assertFalse(MediaResultChoice.isVideoTitleCandidate("Mais opções", "sorriso maroto"));
        assertTrue(MediaResultChoice.isVideoTitleCandidate(
                "Sorriso Maroto As Antigas e As Melhores | Estação/Stations", "sorriso maroto"));
        // Card de canal (print de 01:02) não pode virar faixa.
        assertFalse(MediaResultChoice.isVideoTitleCandidate("@SorrisoMaroto", "sorriso maroto"));
        assertFalse(MediaResultChoice.isVideoTitleCandidate(
                "Sorriso Maroto · 5,03 mi de inscritos", "sorriso maroto"));
    }

    @Test public void playsAiSuggestionWithSongAndArtist() {
        // O fluxo de recomendação fala "música e artista" e envia o mesmo par como comando de mídia.
        assertEquals("Tom de Voz Marília Mendonça",
                JarvisAccessibilityService.extrairConsultaDeMidia("tocar Tom de Voz Marília Mendonça"));
        assertEquals("Evidências Chitãozinho & Xororó",
                JarvisAccessibilityService.extrairConsultaDeMidia("tocar Evidências Chitãozinho & Xororó"));
    }

    @Test public void supportsArtistOnlyAndOtherArtistMediaRequests() {
        assertEquals("J Vila", JarvisAccessibilityService.extrairConsultaDeMidia("música de J Vila"));
        assertEquals("J Vila", JarvisAccessibilityService.extrairConsultaDeMidia("músicas de J Vila"));
        assertEquals("J Vila", JarvisAccessibilityService.extrairConsultaDeMidia("pesquisar só o artista J Vila"));
        assertEquals("J Vila", JarvisAccessibilityService.extrairConsultaDeMidia("coloque outras músicas do J Vila"));
        assertEquals("J Vila", JarvisAccessibilityService.extrairConsultaDeMidia("quero outras músicas do J Vila"));
        assertEquals("J Vila", JarvisAccessibilityService.extrairConsultaDeMidia("colocar vídeo do J Vila"));
        assertEquals("J Vila", JarvisAccessibilityService.extrairConsultaDeMidia("quero outro vídeo do J Vila"));
    }

    @Test public void excludesSearchHistoryAndSuggestionRowsFromVideoResultCandidates() {
        assertTrue(JarvisAccessibilityService.isSearchSuggestionResourceId(
                "com.google.android.youtube:id/search_suggestion_item"));
        assertTrue(JarvisAccessibilityService.isSearchSuggestionResourceId(
                "com.google.android.youtube:id/search_history_row"));
        assertTrue(JarvisAccessibilityService.isSearchSuggestionResourceId(
                "com.google.android.youtube:id/typeahead_result"));
        assertFalse(JarvisAccessibilityService.isSearchSuggestionResourceId(
                "com.google.android.youtube:id/video_title"));
        assertTrue(MediaResultChoice.isSearchSuggestionLabel("Editar sugestão 300 no site"));
        assertTrue(MediaResultChoice.isSearchSuggestionLabel("Edit suggestion: 300 no site"));
        assertFalse(MediaResultChoice.isSearchSuggestionLabel("300 no site"));
        assertFalse(MediaResultChoice.isSearchSuggestionLabel("Sugestão de música"));
    }

    @Test public void rejectsQueryEchoAsVideoCandidate() {
        assertTrue(MediaResultChoice.isQueryEchoCandidate("300 no site", "300 no site"));
        assertTrue(MediaResultChoice.isQueryEchoCandidate("  300  NO  site! ", "300 no site"));
        assertFalse(MediaResultChoice.isQueryEchoCandidate("300 no site - Set dos Casados", "300 no site"));
        assertFalse(MediaResultChoice.isQueryEchoCandidate("Set dos Casados - MC J Vila", "300 no site"));
        assertFalse(MediaResultChoice.isQueryEchoCandidate("", "300 no site"));
    }

    @Test public void recognizesAlbumPlaylistAndTrilhaAsContainerLines() {
        // Print de 02:43 (0.105.94): a página da trilha mostra
        // "Álbum · 9 vídeos · 67.380 visualizações" — contêiner, não faixa.
        assertTrue(MediaResultChoice.isCollectionMetadataLine("Álbum · 9 vídeos · 67.380 visualizações"));
        assertTrue(MediaResultChoice.isCollectionMetadataLine("Playlist · 12 vídeos"));
        assertTrue(MediaResultChoice.isCollectionMetadataLine("Trilha • 8 faixas"));
        assertFalse(MediaResultChoice.isCollectionMetadataLine("Playlist · Atualizado há 4 dias"));
        assertFalse(MediaResultChoice.isCollectionMetadataLine("MC GP • 74 mi de visualizações • há 2 anos"));
        assertFalse(MediaResultChoice.isCollectionMetadataLine("Grupo Menos É Mais - Cadê a Localização"));
    }

    @Test public void recognizesVideoListStructureRegardlessOfQueryText() {
        assertTrue(MediaResultChoice.isVideoMetadataLine("MC GP • 74 mi de visualizações • há 2 anos"));
        assertTrue(MediaResultChoice.isVideoMetadataLine("MC GP · 50 mil visualizações · há 1 dia"));
        assertTrue(MediaResultChoice.isVideoMetadataLine("Artist Name - 12 views - 3 weeks ago"));
        assertFalse(MediaResultChoice.isVideoMetadataLine("300 no site"));
        assertTrue(MediaResultChoice.isDurationLabel("3:53"));
        assertTrue(MediaResultChoice.isDurationLabel("2:49"));
        assertTrue(MediaResultChoice.isDurationLabel("2 minutos e 49 segundos"));
        assertTrue(MediaResultChoice.isDurationLabel("11 minutos e 20 segundos"));
        assertTrue(MediaResultChoice.isDurationLabel("1 hora e 5 minutos"));
        assertTrue(MediaResultChoice.isDurationLabel("4 minutes 12 seconds"));
        assertFalse(MediaResultChoice.isDurationLabel("300 no site"));
        assertFalse(MediaResultChoice.isDurationLabel("Set dos Casados - MC Kevin, Davi, Hariel"));

        String opcao1 = "MC GP, MC J VILA, MC LUUKY - 300 no 7 (DJ YURI PEDRADA) [VIDEOCLIPE OFICIAL] ativei o modo";
        String opcao2 = "MC GP - 300 no 7 (DJ YURI PEDRADA)";
        assertTrue(MediaResultChoice.isVideoTitleCandidate(opcao1, "300 no site"));
        assertTrue(MediaResultChoice.isVideoTitleCandidate(opcao2, "300 no site"));
        assertTrue(MediaResultChoice.isVideoTitleCandidate("Outra Artista - Nova Música Oficial", "qualquer outra faixa"));
        assertFalse(MediaResultChoice.isVideoTitleCandidate("300 no site", "300 no site"));
        assertFalse(MediaResultChoice.isVideoTitleCandidate("Editar sugestão 300 no site", "300 no site"));
        assertFalse(MediaResultChoice.isVideoTitleCandidate("MC GP • 74 mi de visualizações • há 2 anos", "300 no site"));
        assertFalse(MediaResultChoice.isVideoTitleCandidate("3:53", "300 no site"));
        assertFalse(MediaResultChoice.isVideoTitleCandidate("2 minutos e 49 segundos", "colocar 300 no 7"));
        assertFalse(MediaResultChoice.isVideoTitleCandidate("10 minutos e 44 segundos", "coloque 7 dos casados"));
        assertTrue(MediaResultChoice.isVideoTitleCandidate(
                "Set dos Casados - MC Kevin, Davi, Hariel, Don Juan, Kapela, Marks, G15, Ryan SP, Gaab (GR6 Explode)",
                "coloque 7 dos casados"));
        assertFalse(MediaResultChoice.isVideoTitleCandidate("Início", "300 no site"));
    }

    @Test public void parsesPlaylistRequestsByNameAndShuffle() {
        assertTrue(MediaResultChoice.isPlaylistRequest("colocar entrar na playlist 0.1 no modo aleatorio"));
        assertTrue(MediaResultChoice.isPlaylistRequest("coloque a playlist favoritas"));
        assertTrue(MediaResultChoice.isPlaylistRequest("playlist 0.1"));
        assertTrue(MediaResultChoice.isPlaylistRequest("entrar na playlist sertanejo"));
        assertFalse(MediaResultChoice.isPlaylistRequest("qual a melhor musica de marilia mendonca"));
        assertFalse(MediaResultChoice.isPlaylistRequest("tocar tom de voz de marilia mendonca"));

        assertEquals("0 1", MediaResultChoice.playlistName("colocar entrar na playlist 0.1 no modo aleatorio"));
        assertEquals("favoritas", MediaResultChoice.playlistName("coloque a playlist favoritas no shuffle"));
        assertEquals("sertanejo", MediaResultChoice.playlistName("entrar na playlist sertanejo"));
        assertEquals("", MediaResultChoice.playlistName("qual a melhor musica de marilia mendonca"));

        assertTrue(MediaResultChoice.playlistShuffle("colocar a playlist 0.1 no modo aleatorio"));
        assertTrue(MediaResultChoice.playlistShuffle("playlist favoritas no shuffle"));
        assertFalse(MediaResultChoice.playlistShuffle("colocar a playlist 0.1"));
    }

    @Test public void recommendationQuestionsAreNotTreatedAsSongNames() {
        assertFalse(MediaResultChoice.isBareMediaName("qual a melhor musica de marilia mendonca"));
        assertFalse(MediaResultChoice.isBareMediaName("qual musica voce me recomenda para hoje"));
        assertFalse(MediaResultChoice.isBareMediaName("me recomenda uma musica para hoje"));
        assertTrue(MediaResultChoice.isBareMediaName("tom de voz marilia mendonca"));
    }

    @Test public void recognizesCardsThatShowLiveViewersInsteadOfViewCounts() {
        assertTrue(MediaResultChoice.isVideoMetadataLine("Marília Mendonça ✓ · 77 assistindo"));
        assertTrue(MediaResultChoice.isVideoMetadataLine("LEGENDA FUNK · 1,2 mil assistindo agora"));
        assertTrue(MediaResultChoice.isVideoMetadataLine("Ao vivo agora · 340 watching"));
        assertTrue(MediaResultChoice.isVideoMetadataLine("Artista · transmitindo ao vivo · 1,2 mil assistindo"));
        assertFalse(MediaResultChoice.isVideoMetadataLine("@mariliamendoncareal · 27,8 mi de inscritos · 308 vídeos"));
        assertFalse(MediaResultChoice.isVideoMetadataLine("LEGENDA FUNK"));
        assertFalse(MediaResultChoice.isVideoMetadataLine("Assistidos"));

        assertTrue(MediaResultChoice.isVideoTitleCandidate("Marília Mendonça para Sempre", "marilia mendonca"));
        assertTrue(MediaResultChoice.isVideoTitleCandidate(
                "MARÍLIA MENDONÇA MELHOR MÚSICA 2024", "marilia mendonca"));
    }

    @Test public void acceptsSongNameWithoutVerbOnlyInsideYoutubeMediaConversation() {
        assertTrue(MediaResultChoice.isBareMediaName("tom de voz de marilia mendonca"));
        assertTrue(MediaResultChoice.isBareMediaName("set dos casados mc kevin"));
        assertFalse(MediaResultChoice.isBareMediaName("qual e a melhor musica dela"));
        assertFalse(MediaResultChoice.isBareMediaName("voce conhece marilia mendonca"));
        assertFalse(MediaResultChoice.isBareMediaName("oi"));
        assertFalse(MediaResultChoice.isBareMediaName("sim"));
        assertFalse(MediaResultChoice.isBareMediaName("queria saber sobre marilia"));
    }

    @Test public void rejectsChannelShelvesAndPlayerActionsAsSongTitles() {
        assertTrue(MediaResultChoice.isNavigationOrShelfLabel("Canais de collab"));
        assertTrue(MediaResultChoice.isNavigationOrShelfLabel("Acessar o canal LEGENDA FUNK"));
        assertTrue(MediaResultChoice.isNavigationOrShelfLabel("Ver todos"));
        assertTrue(MediaResultChoice.isNavigationOrShelfLabel("Reproduzir tudo"));
        assertTrue(MediaResultChoice.isNavigationOrShelfLabel("Shorts"));
        assertFalse(MediaResultChoice.isNavigationOrShelfLabel("LEGENDA FUNK"));

        assertFalse(MediaResultChoice.isVideoTitleCandidate("Canais de collab", "7 dos casados"));
        assertFalse(MediaResultChoice.isVideoTitleCandidate("Acessar o canal LEGENDA FUNK", "7 dos casados"));
        assertTrue(MediaResultChoice.isVideoTitleCandidate(
                "Set dos Casados - MC Kevin, Davi, Hariel, Don Juan, Kapela, Marks, G15, Ryan SP, Gaab",
                "7 dos casados"));
    }

    @Test public void doesNotConfirmPlaybackWhileSearchOrKeyboardRemainsVisible() {
        assertFalse(MediaResultSelection.wasConfirmed(true, true, false, true));
        assertFalse(MediaResultSelection.wasConfirmed(true, false, true, true));
        assertFalse(MediaResultSelection.wasConfirmed(true, false, false, false));
        assertFalse(MediaResultSelection.wasConfirmed(false, false, false, true));
        assertTrue(MediaResultSelection.wasConfirmed(true, false, false, true));
    }

    @Test public void acceptedAccessibilityActionDoesNotProveSearchSubmissionWhileImeRemainsOpen() {
        assertFalse(MediaSearchSubmission.wasObserved(true, true, true));
        assertFalse(MediaSearchSubmission.wasObserved(false, true, false));
        assertFalse(MediaSearchSubmission.wasObserved(true, false, false));
        assertTrue(MediaSearchSubmission.wasObserved(true, true, false));
    }

    @Test public void recognizesOpenEndedMusicGenresAndSetNames() {
        assertTrue(JarvisListeningService.isMediaRequest("tocar mega funk"));
        assertTrue(JarvisListeningService.isMediaRequest("tocar o set dos casados"));
        assertTrue(JarvisListeningService.isMediaRequest("coloca pra tocar mega funk"));
        assertEquals("mega funk", JarvisAccessibilityService.extrairConsultaDeMidia("tocar mega funk"));
        assertEquals("set dos casados", JarvisAccessibilityService.extrairConsultaDeMidia("tocar o set dos casados"));
        assertEquals("mega funk", JarvisAccessibilityService.extrairConsultaDeMidia("coloca pra tocar mega funk"));
    }

    @Test public void recognizesColocarMusicaWithOrWithoutWakeWordAndExtractsItsTitle() {
        assertTrue(JarvisListeningService.isMediaRequest("colocar a música tal"));
        assertTrue(JarvisListeningService.isMediaRequest("jarvis colocar tal música"));
        assertEquals("tal", JarvisAccessibilityService.extrairConsultaDeMidia("colocar a música tal"));
        assertEquals("tal música", JarvisAccessibilityService.extrairConsultaDeMidia("Jarvis, colocar tal música"));
    }

    @Test public void recognizesNaturalMediaRequestsWithoutWakeWord() {
        assertTrue(JarvisListeningService.isMediaRequest("tocar j vila"));
        assertTrue(JarvisListeningService.isMediaRequest("tocar 300 no set"));
        assertTrue(JarvisListeningService.isMediaRequest("colocar 300 no set"));
        assertTrue(JarvisListeningService.isMediaRequest("musica de j vila"));
        assertTrue(JarvisListeningService.isMediaRequest("video do j vila"));
        assertTrue(JarvisListeningService.isMediaRequest("jarvis tocar j vila"));
        assertFalse(JarvisListeningService.isMediaRequest("j vila"));
    }

    @Test public void recognizesGenericAnyMusicRequestsAsExplicitAutomaticChoiceAuthorization() {
        assertTrue(MediaResultChoice.isAnyMusicRequest("tocar qualquer música"));
        assertTrue(MediaResultChoice.isAnyMusicRequest("Jarvis, bota uma música aleatória"));
        assertTrue(MediaResultChoice.isAnyMusicRequest("qualquer faixa"));
        assertFalse(MediaResultChoice.isAnyMusicRequest("tocar qualquer música do MC J Vila"));
        assertFalse(MediaResultChoice.isAnyMusicRequest("tocar 300 no 7"));
        assertTrue(JarvisListeningService.isMediaRequest("tocar qualquer música"));
        assertTrue(JarvisListeningService.isMediaRequest("qualquer música"));
    }

    @Test public void asksBeforeClickingWhenSeveralResultsExistAndParsesExplicitOrdinalChoices() {
        assertTrue(MediaResultChoice.shouldAskBeforeClick(4, false));
        assertTrue(MediaResultChoice.shouldAskBeforeClick(2, false));
        assertFalse(MediaResultChoice.shouldAskBeforeClick(1, false));
        assertFalse(MediaResultChoice.shouldAskBeforeClick(4, true));
        assertEquals(0, MediaResultChoice.requestedIndex("selecione a primeira opcao"));
        assertEquals(1, MediaResultChoice.requestedIndex("escolha a segunda opcao"));
        assertEquals(2, MediaResultChoice.requestedIndex("opcao numero 3"));
        assertEquals(3, MediaResultChoice.requestedIndex("toque na quarta opcao"));
        assertEquals(0, MediaResultChoice.requestedIndex("coloque a primeira opcao"));
        assertEquals(1, MediaResultChoice.requestedIndex("bota a segunda opcao"));
        assertTrue(MediaResultChoice.isSelectionCommand("coloque a primeira opcao"));
        assertTrue(JarvisListeningService.isMediaRequest("coloque a primeira opcao"));
        assertEquals(0, MediaResultChoice.requestedIndex("primeira"));
        assertFalse(MediaResultChoice.isSelectionCommand("primeira"));
        assertTrue(JarvisListeningService.isMediaRequest("selecione a primeira opcao"));
        assertTrue(JarvisListeningService.isMediaRequest("escolha a segunda opcao"));
        assertFalse(JarvisListeningService.isMediaRequest("primeira"));
    }

    @Test public void rechecksAnExplicitOrdinalOnlyAgainstARecentActiveQuery() {
        assertTrue(MediaResultChoice.canReevaluateCurrentQuery("sete dos casados", 12_000L, 11_500L, 90_000L));
        assertFalse(MediaResultChoice.canReevaluateCurrentQuery("sete dos casados", 102_000L, 11_500L, 90_000L));
        assertFalse(MediaResultChoice.canReevaluateCurrentQuery(" ", 12_000L, 11_500L, 90_000L));
        assertFalse(MediaResultChoice.canReevaluateCurrentQuery(null, 12_000L, 11_500L, 90_000L));
        assertFalse(MediaResultChoice.canReevaluateCurrentQuery("sete dos casados", 10_000L, 11_500L, 90_000L));
    }

    @Test public void repeatsThePreviousSearchOnlyForExplicitRetryPhrases() {
        assertTrue(MediaResultChoice.isRepeatSearchCommand("pesquisar novamente"));
        assertTrue(MediaResultChoice.isRepeatSearchCommand("buscar de novo"));
        assertTrue(MediaResultChoice.isRepeatSearchCommand("repetir busca"));
        assertFalse(MediaResultChoice.isRepeatSearchCommand("pesquisar mega funk novamente"));
        assertTrue(JarvisListeningService.isMediaRequest("pesquisar novamente"));
        assertTrue(JarvisListeningService.isMediaRequest("buscar de novo"));
    }

    @Test public void preservesPlainArtistOrTitleQueries() {
        assertEquals("MC J Vila", JarvisAccessibilityService.extrairConsultaDeMidia("MC J Vila"));
        assertEquals("300 no 7", JarvisAccessibilityService.extrairConsultaDeMidia("300 no 7"));
    }
}
