"""Contratos do silêncio após mídia confirmada e da retomada da conversa do YouTube.

Relato físico da 0.105.89 (01:02): o JARVIS narrou “Pesquisei ‘300 no site’,
selecionei a primeira opção acessível (‘Menu de ações’)… o player roda em
segundo plano…”, coisa que a usuária não quer ouvir; e, depois de passar pelo
chat do JARVIS, voltar ao ReVanced deixou de ser reconhecido como conversa de
mídia. Estes testes guardam as duas decisões.
"""
from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
JAVA = ROOT / "android/app/src/main/java/com/vitoralexandre/jarvis"
CONTEXTO = ROOT / "src/context/AppContext.tsx"
PONTE = JAVA / "NativeVoiceBridge.java"
ACESSIBILIDADE = JAVA / "JarvisAccessibilityService.java"
ESCUTA = JAVA / "JarvisListeningService.java"
ESCOLHA = JAVA / "MediaResultChoice.java"


def test_sucesso_confirmado_nao_e_falado():
    contexto = CONTEXTO.read_text(encoding="utf-8")
    assert "const silencioso = evento.ok && evento.confirmado !== false;" in contexto
    # O anúncio de início (“vou procurar isso agora”) também não é narrado.
    assert "appendJarvisMessage(evento.mensagem, 'local', false);" in contexto
    assert "if (falarAlto) speak(content);" in contexto


def test_resultado_carrega_confirmacao_de_reproducao():
    ponte = PONTE.read_text(encoding="utf-8")
    acessibilidade = ACESSIBILIDADE.read_text(encoding="utf-8")
    assert 'bridge.put(event, "confirmado", confirmado.booleanValue());' in ponte
    assert "NativeVoiceBridge.emitirInteracao(requestId, \"comando-midia\", sucesso, confirmado, mensagem" in acessibilidade
    assert 'mensagem = (tituloLimpo.isEmpty() ? "Tocando agora, senhor."' in acessibilidade
    assert 'concluirComandoMedia(requestId, true, true,' in acessibilidade


def test_pagina_de_canal_nao_e_declarada_como_video():
    acessibilidade = ACESSIBILIDADE.read_text(encoding="utf-8")
    bloco = acessibilidade[acessibilidade.index("private boolean paginaDeCanalVisivel()"):]
    bloco = bloco[:bloco.index("private boolean paginaDeVideoVisivel()")]
    for rotulo in ("YouTube Music", "Ver canal", "Curtir", "Compartilhar"):
        assert rotulo in bloco
    assert "if (paginaDeCanalVisivel()) return false;" in acessibilidade
    assert "pagina_de_canal_aberta_sem_video" in acessibilidade


def test_botoes_de_acao_nao_viram_titulo_de_faixa():
    escolha = ESCOLHA.read_text(encoding="utf-8")
    for rotulo in ('"menu de acoes"', '"mais opcoes"', '"menu de opcoes"'):
        assert rotulo in escolha


def test_conversa_de_midia_retoma_quando_youtube_volta_ao_foco():
    acessibilidade = ACESSIBILIDADE.read_text(encoding="utf-8")
    escuta = ESCUTA.read_text(encoding="utf-8")
    assert "static boolean conversaDeMidiaYouTubeAtiva()" in acessibilidade
    assert "static boolean rearmarConversaDeMidiaYouTube()" in acessibilidade
    assert "CHAVE_MIDIA_YOUTUBE_EM" in acessibilidade
    assert '"conversa_de_midia_retomada"' in acessibilidade
    assert "private boolean conversaDeMidiaAtiva()" in escuta
    assert "boolean conversaMidia = conversaDeMidiaAtiva();" in escuta
    assert "JarvisAccessibilityService.rearmarConversaDeMidiaYouTube()" in escuta


def test_busca_funciona_depois_de_pausar_no_player():
    """Relato físico de 0.105.89: pediu música, pausou, pediu outra e o JARVIS
    respondeu que não havia encontrado a aba de pesquisa."""
    acessibilidade = ACESSIBILIDADE.read_text(encoding="utf-8")
    assert "MAX_VOLTAS_DO_PLAYER_PARA_BUSCA = 2" in acessibilidade
    assert "private boolean telaDoPlayerVisivel()" in acessibilidade
    assert "private boolean tentarSairDoPlayerParaBusca(int voltasDoPlayer)" in acessibilidade
    assert "performGlobalAction(GLOBAL_ACTION_BACK)" in acessibilidade
    assert "volta_do_player_para_busca_aceita" in acessibilidade

    # O player do ReVanced toca em segundo plano: os controles ficam na janela
    # do sistema, não na árvore do app. Sem isso, o JARVIS não “via” o player.
    assert "private boolean controleDeMidiaNaJanelaDeNotificacao()" in acessibilidade
    assert "player_em_segundo_plano_reconhecido" in acessibilidade
    jogador = acessibilidade[acessibilidade.index("private boolean telaDoPlayerVisivel()"):]
    jogador = jogador[:jogador.index("private boolean controleDeMidiaNaJanelaDeNotificacao()")]
    assert "controleDeMidiaNaJanelaDeNotificacao()" in jogador
    assert "paginaDeVideoVisivel()" in jogador

    bloco = acessibilidade[acessibilidade.index("private boolean tentarSairDoPlayerParaBusca("):]
    bloco = bloco[:bloco.index("private void submeterBuscaAposAtualizarCampo(")]
    assert "dispatchGesture" not in bloco and "GestureDescription" not in bloco
    assert "telaDoPlayerVisivel()" in bloco

    busca = acessibilidade[acessibilidade.index("private void pesquisarMusica(String consulta, boolean podeAbrirBusca, Consumer<Boolean> aoEnviarBusca,\n                                 int tentativaCampoBusca, int voltasDoPlayer)"):]
    busca = busca[:busca.index("private boolean telaDoPlayerVisivel()")]
    assert "tentarSairDoPlayerParaBusca(voltasDoPlayer)" in busca
    assert "voltasDoPlayer + 1" in busca
    # A saída do player acontece antes de desistir da busca.
    assert busca.index("tentarSairDoPlayerParaBusca") < busca.index("Não encontrei a busca do YouTube")


def test_lista_de_resultados_e_lida_na_tela_cheia_e_toca_a_primeira_opcao():
    """Relatório de 04:40 (0.105.91): a busca foi enviada e a tela tinha resultados
    (prints), mas o JARVIS registrou `resultados_visiveis_0` treze vezes e não tocou
    na primeira música. Ele também narrou o texto técnico que a usuária recusou."""
    acessibilidade = ACESSIBILIDADE.read_text(encoding="utf-8")

    # 1) A varredura da lista não pode parar nos 600 nós da árvore de busca.
    assert "MAX_NOS_RESULTADOS = 4000" in acessibilidade
    assert "MAX_PROFUNDIDADE_RESULTADOS = 60" in acessibilidade
    coleta = acessibilidade[acessibilidade.index("private void coletarResultadosEstruturais("):]
    coleta = coleta[:coleta.index("private void coletarResultadosCorrespondentes(")]
    assert "MAX_NOS_RESULTADOS" in coleta and "MAX_NOS\b" not in coleta
    assert "diagnostico[0]++" in coleta and "diagnostico[3]++" in coleta
    assert "estrutura_sem_resultados_metadados_" in acessibilidade

    # 2) O título falado é o mais longo (título real), não o primeiro rótulo do card.
    assert "private void coletarMelhorTitulo(" in acessibilidade
    melhor = acessibilidade[acessibilidade.index("private void coletarMelhorTitulo("):]
    melhor = melhor[:melhor.index("private void solicitarEscolhaResultado(")]
    assert "limpo.length() > melhor[0].length()" in melhor

    # 3) Pedido explícito (“coloca X”) toca a primeira opção; lista estrutural
    #    também dispensa a pergunta ordinal.
    assert "buscarEIniciarMusica(termo, requestId, comandoOriginal, true);" in acessibilidade
    assert "escolhaExplicita || selecaoAutomaticaAutorizada || listaEstrutural" in acessibilidade

    # 4) Falha fala curto; o detalhe técnico fica no journal.
    assert "Não consegui abrir a música agora, senhor." in acessibilidade
    assert "Já enviei a pesquisa e reli a tela" not in acessibilidade


def test_card_com_metadados_de_video_e_aceito_mesmo_sem_titulo_no_filtro():
    """Relatório de 05:18 (0.105.92): `metadados_3 … clicavel_sem_titulo_3` — os
    três cards eram encontrados e descartados porque o título não passava no
    filtro estrito. O card com “visualizações” é a prova estrutural de vídeo."""
    acessibilidade = ACESSIBILIDADE.read_text(encoding="utf-8")
    bloco = acessibilidade[acessibilidade.index("private AccessibilityNodeInfo ancestralClicavelDoResultado("):]
    bloco = bloco[:bloco.index("private void coletarResultadosCorrespondentes(")]

    # 1) título válido continua sendo o caminho preferido
    assert "MediaResultChoice.isVideoTitleCandidate(titulo, chaveTermo)" in bloco
    # 2) sem título no filtro, o card é aceito (o metadado já provou que é vídeo)
    assert bloco.count("return AccessibilityNodeInfo.obtain(atual);") >= 2
    assert "diagnostico[2]++" in bloco

    # 3) título de reserva: texto mais longo do card, sem metadado/duração/ação
    assert "private String textoDeTituloDoCard(" in acessibilidade
    assert "private void coletarTextoSemFiltro(" in acessibilidade
    reserva = acessibilidade[acessibilidade.index("private void coletarTextoSemFiltro("):]
    reserva = reserva[:reserva.index("private void solicitarEscolhaResultado(")]
    for descarte in ("isVideoMetadataLine", "isDurationLabel", "isSearchSuggestionLabel", "isNavigationOrShelfLabel"):
        assert descarte in reserva
    assert "limpo.length() > melhor[0].length()" in reserva


def test_album_playlist_ou_trilha_aberta_toca_a_primeira_faixa_da_lista():
    """Prints de 02:43 (0.105.94): o pedido “menos é mais” abriu a playlist
    “TRILHA - Parte 1 (Ao Vivo)” e o fluxo parou nela. Contêiner não é faixa:
    desce um nível e toca a primeira faixa; sem faixa, sai, rola e pega a
    primeira opção abaixo do contêiner."""
    acessibilidade = ACESSIBILIDADE.read_text(encoding="utf-8")
    verificacao = acessibilidade[acessibilidade.index("private void verificarResultadoTocadoInterno("):]
    verificacao = verificacao[:verificacao.index("private boolean acionarReproduzirTudoSeDisponivel()")]

    assert "paginaDeConteinerVisivel()" in verificacao
    assert "conteiner_de_midia_aberto_nivel_" in verificacao
    assert "tocarPrimeiraOpcaoDeLista(termo, null, \"conteiner_primeira_faixa\")" in verificacao
    assert "sairDoConteinerETocarOpcaoAbaixo(" in verificacao
    # “Reproduzir tudo” é rótulo de ação e deixou de ser acionado automaticamente.
    assert "&& acionarReproduzirTudoSeDisponivel())" not in verificacao

    assert "MediaResultChoice.isCollectionMetadataLine" in acessibilidade
    assert "private boolean cardDescreveColecao(" in acessibilidade
    assert "if (cardDescreveColecao(card)) continue;" in acessibilidade

    saida = acessibilidade[acessibilidade.index("private void sairDoConteinerETocarOpcaoAbaixo("):]
    saida = saida[:saida.index("private void procurarOpcaoAbaixoDoConteiner(")]
    assert "GLOBAL_ACTION_BACK" in saida
    assert "procurarOpcaoAbaixoDoConteiner(" in saida

    abaixo = acessibilidade[acessibilidade.index("private void procurarOpcaoAbaixoDoConteiner("):]
    abaixo = abaixo[:abaixo.index("private boolean rolarConteudoParaBaixo()")]
    assert "conteiner_ainda_aberto_apos_volta" in abaixo
    assert "conteiner_opcao_abaixo" in abaixo
    assert "rolarConteudoParaBaixo()" in abaixo
    # Rolagem por ação de acessibilidade, nunca gesto por coordenada.
    assert "ACTION_SCROLL_FORWARD" in acessibilidade
    rolagem = acessibilidade[acessibilidade.index("private boolean rolarConteudoParaBaixo()"):]
    rolagem = rolagem[:rolagem.index("private AccessibilityNodeInfo procurarNoRolavel(")]
    assert "procurarNoRolavel(raiz" in rolagem
    assert "MotionEvent" not in rolagem and "gesture" not in rolagem.lower()
