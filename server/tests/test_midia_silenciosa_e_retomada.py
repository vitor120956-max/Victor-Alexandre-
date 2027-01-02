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
