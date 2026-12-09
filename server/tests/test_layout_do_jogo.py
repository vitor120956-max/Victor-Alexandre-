"""0.105.0 — o layout que o JARVIS lê da tela (`layout_do_jogo`).

O que este arquivo prova: que os anéis finos e claros (o analógico e os
botões) são achados no meio de um cenário colorido e barulhento, que o maior
deles vira o analógico, e que o que **não** é controle — traço comprido, disco
cheio, anel colorido, interface do topo — fica de fora.

A tela de mentira é desenhada aqui, pixel a pixel, no mesmo formato da foto
que o `adb exec-out screencap -p` devolve. A tela real do dono (uma luta do
Shadow Fight Arena, 927×423) foi usada para escolher os limiares, mas não
entra no repositório: é imagem de jogo, e o teste não precisa dela.
"""
from __future__ import annotations

import io
import random

import pytest
from PIL import Image, ImageDraw

from server import layout_do_jogo as layout

# (fx, fy, raio em fração da largura, raio em fração da altura)
ANALOGICO = (0.2, 0.7, 0.11, 0.2)
BOTOES = [
    (0.87, 0.54, 0.05, 0.09),
    (0.8, 0.69, 0.042, 0.089),
    (0.9, 0.74, 0.045, 0.094),
    (0.83, 0.89, 0.044, 0.091),
]


def tela_de_mentira(
    *,
    largura: int = 1280,
    altura: int = 592,
    analogico: tuple[float, float, float, float] | None = ANALOGICO,
    botoes: list[tuple[float, float, float, float]] | None = None,
    cenario: bool = True,
    semente: int = 7,
) -> bytes:
    """Uma tela de jogo com os controles desenhados por cima.

    O cenário é um mosaico de cores e barras (para o traço claro ter com o que
    se confundir); os controles são anéis de 3 px quase brancos.
    """
    sorteio = random.Random(semente)
    imagem = Image.new("RGB", (largura, altura), (40, 70, 35))
    desenho = ImageDraw.Draw(imagem)
    if cenario:
        for _ in range(900):
            x = sorteio.randrange(-40, largura)
            y = sorteio.randrange(-40, altura)
            w = sorteio.randrange(4, 90)
            h = sorteio.randrange(4, 160)
            # Escuro como o chão de uma luta: o anel claro tem de se destacar.
            # (Um anel por cima de uma área clara some, e o JARVIS não o vê —
            # é o mesmo limite que ele tem com o jogo de verdade.)
            cor = (
                sorteio.randrange(20, 150),
                sorteio.randrange(40, 160),
                sorteio.randrange(10, 120),
            )
            desenho.rectangle((x, y, x + w, y + h), fill=cor)
        # Barras de vida e ícones do topo: a interface do jogo.
        desenho.rectangle((largura * 0.15, altura * 0.06, largura * 0.45, altura * 0.09), fill=(240, 200, 40))
        desenho.rectangle((largura * 0.55, altura * 0.06, largura * 0.85, altura * 0.09), fill=(60, 200, 230))
        # Um disco cheio e claro (o miolo do analógico, dentro do anel) e um
        # anel colorido.
        desenho.ellipse(
            (
                (ANALOGICO[0] - 0.035) * largura,
                (ANALOGICO[1] - 0.075) * altura,
                (ANALOGICO[0] + 0.035) * largura,
                (ANALOGICO[1] + 0.075) * altura,
            ),
            fill=(215, 215, 215),
        )
        desenho.ellipse(
            (largura * 0.44, altura * 0.4, largura * 0.56, altura * 0.6), outline=(30, 220, 250), width=3
        )
        # Um traço comprido e claro: não é anel.
        desenho.line((largura * 0.3, altura * 0.95, largura * 0.7, altura * 0.95), fill=(230, 230, 230), width=3)
    # O traço do controle acompanha a resolução da tela (como no aparelho: em
    # 2340 px o anel é mais grosso que em 640).
    traco = max(2, round(3 * largura / 1280))
    for anel in [analogico] if analogico else []:
        fx, fy, rx, ry = anel
        desenho.ellipse(
            ((fx - rx) * largura, (fy - ry) * altura, (fx + rx) * largura, (fy + ry) * altura),
            outline=(235, 235, 235),
            width=traco,
        )
    for fx, fy, rx, ry in BOTOES if botoes is None else botoes:
        desenho.ellipse(
            ((fx - rx) * largura, (fy - ry) * altura, (fx + rx) * largura, (fy + ry) * altura),
            outline=(235, 235, 235),
            width=traco,
        )
    saida = io.BytesIO()
    imagem.save(saida, "PNG")
    return saida.getvalue()


# ── 1. o que ele acha ────────────────────────────────────────────────────────
def test_achei_o_analogico_e_os_quatro_botoes():
    lido = layout.detectar(tela_de_mentira())
    assert lido["ok"] is True
    assert (lido["largura"], lido["altura"]) == (1280, 592)
    analogico = lido["analogico"]
    assert analogico is not None
    assert analogico["fx"] == pytest.approx(ANALOGICO[0], abs=0.01)
    assert analogico["fy"] == pytest.approx(ANALOGICO[1], abs=0.01)
    assert analogico["raio"] == pytest.approx(ANALOGICO[2], abs=0.01)
    assert analogico["raio_fy"] == pytest.approx(ANALOGICO[3], abs=0.015)
    assert analogico["grande"] is False

    assert len(lido["botoes"]) == len(BOTOES)
    for achado, (fx, fy, _rx, _ry) in zip(lido["botoes"], BOTOES):
        assert achado["fx"] == pytest.approx(fx, abs=0.01)
        assert achado["fy"] == pytest.approx(fy, abs=0.01)
        assert achado["grande"] is False
    assert "um analógico e 4 botões" in lido["resposta"]
    assert lido["tempo_s"] >= 0


def test_o_que_nao_e_controle_fica_de_fora():
    """Disco cheio, anel colorido, barra de vida e traço comprido não viram
    botão — e o miolo do analógico não vira um segundo controle."""
    lido = layout.detectar(tela_de_mentira())
    centros = [(item["fx"], item["fy"]) for item in lido["botoes"]]
    assert not any(0.42 < fx < 0.58 and 0.38 < fy < 0.62 for fx, fy in centros), "anel colorido"
    assert not any(fy < 0.15 for _fx, fy in centros), "interface do topo"
    assert not any(abs(fx - ANALOGICO[0]) < 0.1 and abs(fy - ANALOGICO[1]) < 0.1 for fx, fy in centros)


def test_os_botoes_saem_em_ordem_de_leitura():
    lido = layout.detectar(tela_de_mentira())
    posicoes = [(item["fy"], item["fx"]) for item in lido["botoes"]]
    assert posicoes == sorted(posicoes)


def test_a_tela_pode_estar_em_qualquer_resolucao():
    """O mapa é em fração da tela: 1280, 2340 ou 640 têm de dar o mesmo."""
    base = layout.detectar(tela_de_mentira(largura=1280, altura=592))
    grande = layout.detectar(tela_de_mentira(largura=2340, altura=1080))
    pequena = layout.detectar(tela_de_mentira(largura=640, altura=296))
    for outro in (grande, pequena):
        assert outro["analogico"]["fx"] == pytest.approx(base["analogico"]["fx"], abs=0.015)
        assert outro["analogico"]["fy"] == pytest.approx(base["analogico"]["fy"], abs=0.02)
        assert [b["fx"] for b in outro["botoes"]] == pytest.approx(
            [b["fx"] for b in base["botoes"]], abs=0.015
        )


def test_sem_controle_nenhum_a_resposta_e_vazia_e_nao_levanta():
    lido = layout.detectar(tela_de_mentira(analogico=None, botoes=[]))
    assert lido["analogico"] is None
    assert lido["botoes"] == []
    assert "Não achei nenhum controle" in lido["resposta"]


def test_so_botoes_sem_analogico():
    lido = layout.detectar(tela_de_mentira(analogico=None))
    assert lido["analogico"] is None
    assert len(lido["botoes"]) == len(BOTOES)
    assert "4 botões" in lido["resposta"]


def test_um_botao_so():
    lido = layout.detectar(tela_de_mentira(analogico=None, botoes=[BOTOES[0]]))
    assert len(lido["botoes"]) == 1
    assert "1 botão" in lido["resposta"]


def test_anel_grande_demais_vira_o_analogico_mesmo_a_direita():
    """Jogo de duas alavancas: o maior anel é o analógico; o outro, grande,
    entra como botão marcado — a tela deixa o dono trocar o tipo."""
    segundo = (0.8, 0.7, 0.1, 0.19)
    lido = layout.detectar(tela_de_mentira(botoes=[segundo]))
    assert lido["analogico"]["fx"] == pytest.approx(ANALOGICO[0], abs=0.01)
    grandes = [item for item in lido["botoes"] if item["grande"]]
    assert len(grandes) == 1
    assert grandes[0]["fx"] == pytest.approx(segundo[0], abs=0.01)


# ── 2. o que ele não consegue ler ────────────────────────────────────────────
def test_bytes_que_nao_sao_imagem():
    with pytest.raises(layout.LayoutError) as erro:
        layout.detectar(b"isto nao e um png")
    assert "não pôde ser aberta" in str(erro.value)


def test_imagem_minima_demais():
    saida = io.BytesIO()
    Image.new("RGB", (4, 4)).save(saida, "PNG")
    with pytest.raises(layout.LayoutError) as erro:
        layout.detectar(saida.getvalue())
    assert "pequena demais" in str(erro.value)


# ── 3. as regras de redondo ──────────────────────────────────────────────────
def test_redondo_exige_caixa_quadrada_anel_fino_e_raio_estavel():
    anel = {"largura": 50, "altura": 50, "desvio": 0.05, "preenchimento": 0.12}
    assert layout._redondo(anel) is True
    assert layout._redondo({**anel, "largura": 50, "altura": 20}) is False, "traço comprido"
    assert layout._redondo({**anel, "desvio": 0.5}) is False, "raio que varia"
    assert layout._redondo({**anel, "preenchimento": 0.8}) is False, "disco cheio"
