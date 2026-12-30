"""Contrato estático do fluxo de recomendação musical por voz.

Guarda as decisões combinadas: abertura curta do YouTube, aviso antes da
sugestão, um único dado de contexto sorteado, "IA fora do ar" quando não há
resposta e espera da fala da pessoa depois de uma recusa.
"""
from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CONTEXTO = ROOT / "src/context/AppContext.tsx"
MODULO = ROOT / "src/lib/recomendacaoMidia.ts"


def _contexto() -> str:
    return CONTEXTO.read_text(encoding="utf-8")


def test_abertura_do_youtube_nao_anuncia_playlist_nem_pede_sugestao():
    fonte = _contexto()
    assert "Qual música ou vídeo deseja ouvir agora?" in fonte
    assert "Também posso abrir uma playlist" not in fonte
    assert "Se quiser uma sugestão" not in fonte


def test_pedido_de_recomendacao_avisa_antes_e_usa_ia():
    fonte = _contexto()
    assert "Procurando recomendações para hoje" in fonte
    bloco = fonte[fonte.index("const pedirRecomendacaoDeMusica"):]
    bloco = bloco[:bloco.index("const responderConversaAppAndroid")]
    assert bloco.index("Procurando recomendações para hoje") < bloco.index("requestAIChat")
    assert "extrairSugestaoDaIA" in bloco
    assert "escolherIntroducao" in bloco
    assert "montarFraseSugestao" in bloco
    assert "IA fora do ar" in bloco
    assert "Então o que deseja ouvir hoje" in bloco


def test_sim_toca_pelo_fluxo_de_midia_e_nao_espera_nova_fala():
    fonte = _contexto()
    bloco = fonte[fonte.index("if (conversa.fase === 'midia' && sugestaoPendenteRef.current)"):]
    bloco = bloco[:bloco.index("if (conversa.fase === 'midia' && detectarPedidoDeRecomendacao")]
    assert "respostaDeConfirmacaoDaSugestao" in bloco
    assert "comandoParaTocarSugestao" in bloco
    assert "executarComandoMedia" in bloco
    assert "sugestaoPendenteRef.current = null" in bloco
    assert "Então o que deseja ouvir hoje" in bloco


def test_um_unico_dado_de_contexto_por_sugestao():
    fonte = MODULO.read_text(encoding="utf-8")
    bloco = fonte[fonte.index("export function escolherIntroducao"):]
    bloco = bloco[:bloco.index("export function montarFraseSugestao")]
    assert bloco.count("sortear()") == 1
    assert "opcoes[indice]()" in bloco
    assert "opcoes.push" in bloco
    for dado in ("Nesta manhã", "Nesta tarde", "Nesta noite", "Como hoje é", "graus agora"):
        assert dado in fonte
