"""0.105.0 — ver o layout que o jogo mostra na tela do celular.

O dono pediu: *"a ideia é o jarvis ver o layout q o jogo dá e ele mesmo montar
as configurações, ai se eu quiser mudar o botão ou arrumar a posição vc deixa
disponível"*.

Este módulo é só a **leitura**: recebe uma foto da tela (PNG, na rotação de
agora) e devolve onde estão o analógico e os botões. Quem decide o que fazer
com isso é `jogo_no_celular` (que monta a proposta e grava) e a tela (que
deixa o dono mudar tudo antes de aplicar).

## Como ele enxerga

Os controles de um jogo de toque são **traços claros e finos** por cima de uma
imagem cheia de cor: um anel grande do analógico e anéis menores dos botões.
Um limiar de brilho simples não serve — foi o primeiro protótipo, e só achou
um botão, porque o cenário também é claro. O que separa os dois é a **largura
do traço**:

1. a foto é reduzida para 640 px de largura (o traço fica com 1 a 3 px);
2. a **abertura** (mínimo e depois máximo de 9 px) apaga tudo que é mais largo
   que 9 px — o cenário, os bonecos, o disco do analógico;
3. o que sobra é o top-hat: os traços finos. Fica só o que é claro **e**
   quase sem cor (os controles são brancos ou cinza-claros; o cenário é
   colorido);
4. os traços são agrupados em componentes conexos, e cada um é medido: caixa,
   raio médio, desvio do raio e preenchimento. (Fechar as frestas com uma
   dilatação foi tentado: o anel se junta com o ícone de dentro e o conjunto
   deixa de ser redondo. Sem dilatação, cada anel fica com o que é dele.)

Um anel é um componente **redondo**: a caixa é quase quadrada, o preenchimento
é baixo (é um anel, não um disco) e o desvio do raio é pequeno (todos os pontos
estão à mesma distância do centro). O maior anel é o analógico; os outros, com
raio de botão, são os botões.

O que ele **não** promete: achar todo botão. Um botão cujo anel esteja
quebrado ou coberto (o polegar do dono por cima, um ícone que encosta no anel)
não fecha a conta de redondo, e fica de fora — a tela diz quantos achou e o
dono aponta o que faltar. Errar para menos é o lado seguro: um falso botão
viraria uma tecla que toca o nada.
"""

from __future__ import annotations

import io
import math
import time
from collections import deque
from typing import Any

try:
    from PIL import Image, ImageChops, ImageFilter
except ImportError:  # PIL/Pillow pode não ter wheel Android no runtime embutido.
    Image = ImageChops = ImageFilter = None  # type: ignore[assignment]

# A foto é reduzida para esta largura: os traços dos controles ficam com 1 a 3
# px, e a análise inteira leva um quarto de segundo em Python puro.
LARGURA_DA_ANALISE = 640
# A abertura apaga o que for mais largo que isto (em px da imagem reduzida).
TAMANHO_DO_FILTRO = 9
# Quão mais claro que o fundo o traço precisa ser, e quão sem cor.
LIMIAR_DO_TRACO = 28
SATURACAO_MAXIMA = 50
# Um componente menor que isto é poeira.
AREA_MINIMA = 20

# Um componente é redondo quando a caixa é quase quadrada, o raio varia pouco e
# o preenchimento é de anel (com ou sem um ícone dentro).
PROPORCAO_MINIMA = 0.78
PROPORCAO_MAXIMA = 1.28
DESVIO_MAXIMO = 0.22
PREENCHIMENTO_MAXIMO = 0.45

# Os controles ficam na parte de baixo da tela; a de cima é a interface do
# jogo (barras de vida, ícones de menu).
TOPO_DOS_CONTROLES = 0.2
# O raio de um botão e o do analógico, como fração do menor lado da tela.
RAIO_MINIMO_DO_BOTAO = 0.03
RAIO_MAXIMO_DO_BOTAO = 0.13
RAIO_MINIMO_DO_ANALOGICO = 0.13
RAIO_MAXIMO_DO_ANALOGICO = 0.5
# Dois componentes com o centro a menos disto um do outro são o mesmo botão
# (o anel e o ícone de dentro).
SOBREPOSICAO = 0.6

# ── a segunda leitura: o disco do analógico e o anel em volta dele ───────────
# 0.105.0 — o print do dono mostrou um jogo cujo anel é um traço fino e
# transparente por cima de um cenário cheio de cor: o traço se quebra em
# pedaços (e se junta com o cenário), e a leitura por componente — que exige um
# anel inteiro e redondo — não o vê. O que não se quebra é o **disco** do
# analógico: claro, sem cor e cheio. Em volta dele, o anel é o raio em que o
# traço aparece em mais direções. É por aí que o JARVIS passa a ver esse tipo
# de controle — e só quando a primeira leitura não achou analógico nenhum.
BRILHO_DO_DISCO = 100
SATURACAO_DO_DISCO = 80
PREENCHIMENTO_DO_DISCO = 0.6
PROPORCAO_DO_DISCO = (0.75, 1.33)
AREA_MINIMA_DO_DISCO = 60
# A abertura que apaga da máscara os riscos finos e claros (um talo de bambu
# por cima do disco) antes de medir a forma.
ABERTURA_DO_DISCO = 5
# A fração das direções (de 180) em que o traço precisa aparecer no anel — e
# o quanto ele tem de se destacar da média dos outros raios (num cenário cheio
# de risco, qualquer círculo pega um pouco de traço).
COBERTURA_MINIMA_DO_ANEL = 0.6
CONTRASTE_MINIMO_DO_ANEL = 0.2
# O mesmo, com a máscara larga (traço mais fraco e mais cor): o anel
# transparente aparece inteiro nela, mas o cenário também — então o anel tem de
# se destacar mais, e o traço estreito ainda tem de aparecer em parte.
LIMIAR_DO_TRACO_LARGO = 18
SATURACAO_LARGA = 110
COBERTURA_MINIMA_LARGA = 0.75
CONTRASTE_MINIMO_LARGO = 0.3
COBERTURA_MINIMA_ESTREITA = 0.35
# O anel fica entre 1,5 e 6 vezes o raio do disco.
FAIXA_DO_ANEL = (1.5, 6.0)


class LayoutError(RuntimeError):
    """A foto da tela não pôde ser lida."""


def _dados(imagem: Image.Image) -> list[Any]:
    """Os pixels de uma imagem do Pillow como lista.

    `getdata` foi trocado por `get_flattened_data` no Pillow 13; o `hasattr`
    deixa o módulo funcionar nas duas versões.
    """
    if hasattr(imagem, "get_flattened_data"):
        return list(imagem.get_flattened_data())
    return list(imagem.getdata())  # pragma: no cover - Pillow antigo


def _componentes(mascara: bytearray, largura: int, altura: int) -> list[dict[str, Any]]:
    """Os grupos de pixels vizinhos, cada um com a sua forma medida."""
    visto = bytearray(largura * altura)
    achados: list[dict[str, Any]] = []
    for inicio in range(largura * altura):
        if not mascara[inicio] or visto[inicio]:
            continue
        fila = deque([inicio])
        visto[inicio] = 1
        pontos: list[int] = []
        while fila:
            atual = fila.popleft()
            pontos.append(atual)
            x, y = atual % largura, atual // largura
            for dy in (-1, 0, 1):
                for dx in (-1, 0, 1):
                    nx, ny = x + dx, y + dy
                    if 0 <= nx < largura and 0 <= ny < altura:
                        vizinho = ny * largura + nx
                        if mascara[vizinho] and not visto[vizinho]:
                            visto[vizinho] = 1
                            fila.append(vizinho)
        area = len(pontos)
        if area < AREA_MINIMA:
            continue
        xs = [p % largura for p in pontos]
        ys = [p // largura for p in pontos]
        x0, x1, y0, y1 = min(xs), max(xs), min(ys), max(ys)
        caixa_l, caixa_a = x1 - x0 + 1, y1 - y0 + 1
        cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
        distancias = [math.hypot(x - cx, y - cy) for x, y in zip(xs, ys)]
        raio = sum(distancias) / area
        desvio = math.sqrt(sum((d - raio) ** 2 for d in distancias) / area) / max(raio, 1e-6)
        achados.append({
            "area": area,
            "x": cx,
            "y": cy,
            "largura": caixa_l,
            "altura": caixa_a,
            "raio": raio,
            "desvio": round(desvio, 3),
            "preenchimento": round(area / (caixa_l * caixa_a), 3),
            "raio_x": caixa_l / 2,
            "raio_y": caixa_a / 2,
        })
    return achados


def _redondo(item: dict[str, Any]) -> bool:
    proporcao = item["largura"] / max(1, item["altura"])
    return (
        PROPORCAO_MINIMA <= proporcao <= PROPORCAO_MAXIMA
        and item["desvio"] <= DESVIO_MAXIMO
        and item["preenchimento"] <= PREENCHIMENTO_MAXIMO
    )


def _discos(pixels: list[Any], cinzas: list[Any], largura: int, altura: int) -> list[dict[str, Any]]:
    """Os discos claros e sem cor: o miolo do analógico, um ícone redondo…"""
    mascara = bytearray(largura * altura)
    for indice, (r, g, b) in enumerate(pixels):
        if cinzas[indice] >= BRILHO_DO_DISCO and max(r, g, b) - min(r, g, b) <= SATURACAO_DO_DISCO:
            mascara[indice] = 1
    # Um risco fino e claro por cima do disco (um talo de bambu) faria o disco
    # virar um borrão sem forma: a abertura apaga o risco e deixa o disco.
    imagem = Image.frombytes("L", (largura, altura), bytes(255 if ponto else 0 for ponto in mascara))
    aberta = imagem.filter(ImageFilter.MinFilter(ABERTURA_DO_DISCO)).filter(
        ImageFilter.MaxFilter(ABERTURA_DO_DISCO)
    )
    mascara = bytearray(1 if valor >= 128 else 0 for valor in _dados(aberta))
    achados: list[dict[str, Any]] = []
    for item in _componentes(mascara, largura, altura):
        proporcao = item["largura"] / max(1, item["altura"])
        if item["area"] < AREA_MINIMA_DO_DISCO:
            continue
        if not PROPORCAO_DO_DISCO[0] <= proporcao <= PROPORCAO_DO_DISCO[1]:
            continue
        if item["preenchimento"] < PREENCHIMENTO_DO_DISCO:
            continue  # um anel ou um risco, não um disco
        achados.append(item)
    return achados


def _cobertura_do_anel(
    mascara: bytearray, largura: int, altura: int, centro_x: float, centro_y: float, raio: int
) -> float:
    """A fração das direções (de 180) em que há traço a `raio` do centro."""
    achados = 0
    for passo in range(180):
        angulo = 2 * math.pi * passo / 180
        cosseno, seno = math.cos(angulo), math.sin(angulo)
        for ajuste in (-1, 0, 1):
            x = round(centro_x + (raio + ajuste) * cosseno)
            y = round(centro_y + (raio + ajuste) * seno)
            if 0 <= x < largura and 0 <= y < altura and mascara[y * largura + x]:
                achados += 1
                break
    return achados / 180


def _melhor_anel(
    mascara: bytearray, largura: int, altura: int, centro_x: float, centro_y: float, inicio: int, fim: int
) -> tuple[float, int, float]:
    """`(cobertura, raio, mediana)` do raio com mais traço em volta do centro."""
    coberturas = [
        (_cobertura_do_anel(mascara, largura, altura, centro_x, centro_y, raio), raio)
        for raio in range(inicio, fim + 1)
    ]
    ordenadas = sorted(cobertura for cobertura, _raio in coberturas)
    cobertura, raio = max(coberturas)
    return cobertura, raio, ordenadas[len(ordenadas) // 2]


def _acertar_o_anel(
    mascara: bytearray, largura: int, altura: int, centro_x: float, centro_y: float, raio: int, cobertura: float
) -> dict[str, Any]:
    """O centro do disco pode estar um pixel fora: acerta pelo próprio anel."""
    for _volta in range(3):
        melhor = (cobertura, centro_x, centro_y, raio)
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                for dr in (-1, 0, 1):
                    if dx == 0 and dy == 0 and dr == 0:
                        continue
                    candidata = _cobertura_do_anel(
                        mascara, largura, altura, centro_x + dx, centro_y + dy, raio + dr
                    )
                    if candidata > melhor[0]:
                        melhor = (candidata, centro_x + dx, centro_y + dy, raio + dr)
        if melhor[1:] == (centro_x, centro_y, raio):
            break
        cobertura, centro_x, centro_y, raio = melhor
    return {"x": centro_x, "y": centro_y, "raio": float(raio), "cobertura": round(cobertura, 3)}


def _anel_em_volta(
    mascara: bytearray,
    largura: int,
    altura: int,
    disco: dict[str, Any],
    raio_minimo: float,
    raio_maximo: float,
    mascara_larga: bytearray | None = None,
) -> dict[str, Any] | None:
    """O anel em volta do disco: o raio em que o traço aparece em mais direções.

    Devolve `{"x", "y", "raio", "cobertura"}` — no formato dos componentes, para
    entrar na mesma lista — ou `None` quando não há anel. Primeiro na máscara
    estreita (a do traço forte e sem cor); se o anel transparente não fecha
    nela, na larga, onde ele tem de se destacar mais do cenário.
    """
    centro_x, centro_y = float(disco["x"]), float(disco["y"])
    raio_do_disco = (float(disco["raio_x"]) + float(disco["raio_y"])) / 2
    inicio = max(int(raio_minimo), int(raio_do_disco * FAIXA_DO_ANEL[0]))
    fim = min(int(raio_maximo), int(raio_do_disco * FAIXA_DO_ANEL[1]))
    if fim < inicio:
        return None
    cobertura, raio, mediana = _melhor_anel(mascara, largura, altura, centro_x, centro_y, inicio, fim)
    if cobertura >= COBERTURA_MINIMA_DO_ANEL and cobertura - mediana >= CONTRASTE_MINIMO_DO_ANEL:
        return _acertar_o_anel(mascara, largura, altura, centro_x, centro_y, raio, cobertura)
    if mascara_larga is None:
        return None
    cobertura, raio, mediana = _melhor_anel(mascara_larga, largura, altura, centro_x, centro_y, inicio, fim)
    if (
        cobertura >= COBERTURA_MINIMA_LARGA
        and cobertura - mediana >= CONTRASTE_MINIMO_LARGO
        and _cobertura_do_anel(mascara, largura, altura, centro_x, centro_y, raio) >= COBERTURA_MINIMA_ESTREITA
    ):
        return _acertar_o_anel(mascara_larga, largura, altura, centro_x, centro_y, raio, cobertura)
    return None


def detectar(png: bytes) -> dict[str, Any]:
    """O analógico e os botões que a foto da tela mostra.

    Devolve frações da tela (0 a 1), o mesmo espaço do mapa de teclas. Nunca
    levanta por causa do conteúdo: uma tela sem controle nenhum é uma resposta
    válida (`analogico: None`, `botoes: []`). Levanta `LayoutError` só quando
    os bytes não são uma imagem.
    """
    if Image is None:
        raise LayoutError("A análise visual de layout precisa de Pillow, que não está empacotado neste Android.")
    inicio = time.monotonic()
    try:
        imagem = Image.open(io.BytesIO(png))
        imagem.load()
        imagem = imagem.convert("RGB")
    except Exception as exc:  # noqa: BLE001 - qualquer falha de decodificação
        raise LayoutError(f"A foto da tela não pôde ser aberta: {exc}") from exc

    largura_real, altura_real = imagem.size
    if largura_real < 8 or altura_real < 8:
        raise LayoutError("A foto da tela é pequena demais para ler o layout.")

    largura = min(LARGURA_DA_ANALISE, largura_real)
    altura = max(1, round(altura_real * largura / largura_real))
    pequena = imagem.resize((largura, altura), Image.BILINEAR)
    cinza = pequena.convert("L")
    abertura = cinza.filter(ImageFilter.MinFilter(TAMANHO_DO_FILTRO)).filter(
        ImageFilter.MaxFilter(TAMANHO_DO_FILTRO)
    )
    traco = _dados(ImageChops.subtract(cinza, abertura))
    pixels = _dados(pequena)
    mascara = bytearray(largura * altura)
    for indice, (r, g, b) in enumerate(pixels):
        if traco[indice] >= LIMIAR_DO_TRACO and max(r, g, b) - min(r, g, b) <= SATURACAO_MAXIMA:
            mascara[indice] = 1
    menor = min(largura, altura)
    candidatos = []
    for item in _componentes(mascara, largura, altura):
        if not _redondo(item):
            continue
        fracao_y = item["y"] / altura
        fracao_raio = item["raio"] / menor
        if fracao_y < TOPO_DOS_CONTROLES:
            continue
        if not RAIO_MINIMO_DO_BOTAO <= fracao_raio <= RAIO_MAXIMO_DO_ANALOGICO:
            continue
        candidatos.append(item)

    # O maior anel é o analógico — desde que tenha tamanho de analógico.
    candidatos.sort(key=lambda item: -item["largura"] * item["altura"])
    analogico: dict[str, Any] | None = None
    if candidatos and candidatos[0]["raio"] / menor >= RAIO_MINIMO_DO_ANALOGICO:
        analogico = candidatos.pop(0)

    # 0.105.0 — a segunda leitura: o disco do analógico com o anel em volta.
    if analogico is None:
        # Os maiores discos primeiro (o do analógico é um dos maiores), e só os
        # doze maiores: cada um custa uma volta de raios, e a rota tem 45 s.
        discos = sorted(_discos(pixels, _dados(cinza), largura, altura), key=lambda item: -item["area"])[:12]
        mascara_larga = bytearray(largura * altura)
        for indice, (r, g, b) in enumerate(pixels):
            if traco[indice] >= LIMIAR_DO_TRACO_LARGO and max(r, g, b) - min(r, g, b) <= SATURACAO_LARGA:
                mascara_larga[indice] = 1
        for disco in discos:
            if disco["y"] / altura < TOPO_DOS_CONTROLES:
                continue
            anel = _anel_em_volta(
                mascara, largura, altura, disco,
                RAIO_MINIMO_DO_ANALOGICO * menor, RAIO_MAXIMO_DO_ANALOGICO * menor,
                mascara_larga,
            )
            if anel is None:
                continue
            if analogico is None or anel["raio"] > analogico["raio"]:
                analogico = {
                    "x": anel["x"], "y": anel["y"],
                    "raio": anel["raio"], "raio_x": anel["raio"], "raio_y": anel["raio"],
                    "desvio": 0.0, "grande": False,
                }

    # O resto, do maior para o menor, sem contar duas vezes o mesmo botão.
    botoes: list[dict[str, Any]] = []
    for item in candidatos:
        fracao_raio = item["raio"] / menor
        if fracao_raio > RAIO_MAXIMO_DO_BOTAO:
            # Grande demais para botão: é um segundo analógico (jogo de duas
            # alavancas) ou um botão gigante. Entra como botão, e a tela deixa
            # o dono trocar o tipo.
            grande = True
        else:
            grande = False
        if any(
            math.hypot(item["x"] - outro["x"], item["y"] - outro["y"])
            < SOBREPOSICAO * max(item["raio"], outro["raio"])
            for outro in botoes
        ):
            continue
        botoes.append({**item, "grande": grande})

    def para_tela(item: dict[str, Any]) -> dict[str, Any]:
        return {
            "fx": round(item["x"] / largura, 4),
            "fy": round(item["y"] / altura, 4),
            "raio": round(item["raio_x"] / largura, 4),
            "raio_fy": round(item["raio_y"] / altura, 4),
            "desvio": item["desvio"],
            "grande": bool(item.get("grande", False)),
        }

    botoes.sort(key=lambda item: (item["y"], item["x"]))
    resposta = _resposta(analogico is not None, len(botoes))
    return {
        "ok": True,
        "largura": largura_real,
        "altura": altura_real,
        "analogico": para_tela(analogico) if analogico else None,
        "botoes": [para_tela(item) for item in botoes],
        "resposta": resposta,
        "tempo_s": round(time.monotonic() - inicio, 3),
    }


def _resposta(tem_analogico: bool, botoes: int) -> str:
    if not tem_analogico and not botoes:
        return (
            "Não achei nenhum controle com cara de analógico ou de botão nesta "
            "tela. Aponte os botões na imagem (ou use “Aprender do meu toque”)."
        )
    partes = []
    if tem_analogico:
        partes.append("um analógico")
    if botoes:
        partes.append(f"{botoes} bot{'ão' if botoes == 1 else 'ões'}")
    return (
        "Achei " + " e ".join(partes) + " na tela do jogo. Confira na imagem: "
        "o que não for controle, tire; o que faltar, aponte."
    )
