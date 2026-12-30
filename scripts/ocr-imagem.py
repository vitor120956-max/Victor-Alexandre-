#!/usr/bin/env python3
"""OCR de imagem dentro do JARVIS.

Por que este arquivo existe: o agente do PC não tem percepção visual de
imagens (o modelo da sessão não interpreta conteúdo visual). A saída, em vez
de dizer "não consigo", é criar uma ferramenta dentro do JARVIS que extrai o
texto da imagem — roda localmente, offline, sem serviço externo.

Uso:
    python scripts/ocr-imagem.py imagem.png
    python scripts/ocr-imagem.py imagem.png --json
    python scripts/ocr-imagem.py imagem.png --limpar 0.5

Dependência: `rapidocr-onnxruntime` (pip install rapidocr-onnxruntime). Os
modelos de reconhecimento ficam embarcados no pacote — não precisa de rede
no primeiro uso nem de um serviço de OCR em nuvem. cv2/numpy vêm junto.

Melhoria 0.105.78: ordena os trechos por posicao (topo -> baixo, esquerda ->
direita) e agrupa por linha, devolvendo um texto legível.

Melhoria 0.105.79: analisá de CORES. Para cada trecho, calcula a cor dos
pixels do texto e classifica: "escuro" (preto, texto normal/ativo),
"cinza" (texto dessaturado — comum em estado DESBILITADO do Windows), ou
"claro" (branco/colorido claro). Assim o agente distingue um item normal de
um item acinzentado/desativado, que tem o mesmo texto mas estado diferente.
"""
from __future__ import annotations

import argparse
import colorsys
import json
import sys
from pathlib import Path


def _centro(caixa: list) -> tuple[float, float]:
    """Ponto central de uma caixa [[x,y],...] para ordenação."""
    xs = [float(p[0]) for p in caixa]
    ys = [float(p[1]) for p in caixa]
    return (sum(xs) / len(xs), sum(ys) / len(ys))


def _pixels_da_caixa(img, caixa: list):
    """Corta a imagem dentro da caixa e devolve (h, w, 3) em BGR."""
    xs = [float(p[0]) for p in caixa]
    ys = [float(p[1]) for p in caixa]
    x0, x1 = max(0, int(min(xs))), int(max(xs))
    y0, y1 = max(0, int(min(ys))), int(max(ys))
    h, w = img.shape[:2]
    x0, x1 = min(x0, w - 1), min(x1, w - 1)
    y0, y1 = min(y0, h - 1), min(y1, h - 1)
    if x1 <= x0 or y1 <= y0:
        return None
    return img[y0:y1 + 1, x0:x1 + 1]


def _detectar_cores_destaque(img, caixa: list) -> list[str]:
    """Detecta cores destacadas (icones, setas, indicadores) dentro da caixa.

    Pixels coloridos e SATURADOS (S alto, V alto) formam icones/setas/
    indicadores. O anti-aliasing do texto e ruido tem saturacao baixa — sao
    excluidos. Uma cor só conta como destaque se ocupar uma proporção mínima
    da caixa (≥ 2%), para não marcar toda linha com todas as cores.
    """
    import numpy as np
    import cv2

    recorte = _pixels_da_caixa(img, caixa)
    if recorte is None or recorte.size == 0:
        return []

    hsv = cv2.cvtColor(recorte, cv2.COLOR_BGR2HSV)
    h = hsv[..., 0].astype(int)
    sat = hsv[..., 1].astype(int)
    val = hsv[..., 2].astype(int)

    # Cores sólidas de icones/setas: saturadas e claras (não anti-aliasing).
    masc = (sat > 60) & (val > 60)
    total = recorte.shape[0] * recorte.shape[1]
    if masc.sum() == 0 or total == 0:
        return []

    # Limiar de proporção: a cor deve ocupar ≥ 2% da caixa.
    limiar = max(1, int(total * 0.02))

    h_v = h[masc]

    def _nome(hue: int) -> str:
        # OpenCV: H em 0-180. Vermelho ~0-10 e 170-180; amarelo ~20-35;
        # verde ~35-90; azul ~100-130; roxo ~130-160.
        if (hue <= 10) or (hue >= 170):
            return "vermelho"
        if 20 <= hue <= 35:
            return "amarelo"
        if 35 < hue <= 90:
            return "verde"
        if 100 <= hue <= 130:
            return "azul"
        if 130 < hue <= 160:
            return "roxo"
        return "outra"

    contagem: dict[str, int] = {}
    for hue in h_v:
        nome = _nome(int(hue))
        contagem[nome] = contagem.get(nome, 0) + 1
    # Só devolve cores que passam no limiar de proporção.
    return sorted(
        [nome for nome, cnt in contagem.items() if cnt >= limiar],
        key=lambda k: contagem[k], reverse=True,
    )


def _classificar_cor(img, caixa: list) -> dict:
    """Classifica a cor do texto e detecta cores destacadas (icones/setas).

    Devolve:
    - cor: classificação do TEXTO (escuro/cinza/claro/colorido)
    - cores_destaque: cores de icones/setas presentes (verde, azul, ...)
    - hex: cor média do texto
    - possivel_desabilitado: True se o texto for cinza
    """
    import numpy as np
    import cv2

    recorte = _pixels_da_caixa(img, caixa)
    if recorte is None or recorte.size == 0:
        return {"cor": "desconhecida", "hex": "", "cores_destaque": [], "classificacao": "desconhecida"}

    hsv = cv2.cvtColor(recorte, cv2.COLOR_BGR2HSV)
    v = hsv[..., 2].astype(float)
    s_chan = hsv[..., 1].astype(float)

    media_v = float(v.mean())
    fundo_claro = media_v > 140  # fundo branco/claro -> texto é escuro

    if fundo_claro:
        masc_texto = v <= 180
    else:
        masc_texto = v >= 100

    if masc_texto.sum() == 0:
        masc_texto = v <= (180 if fundo_claro else 100)
    if masc_texto.sum() == 0:
        masc_texto = np.ones_like(v, dtype=bool)

    bgr = recorte[masc_texto]
    b, g, r = bgr[:, 0].mean(), bgr[:, 1].mean(), bgr[:, 2].mean()
    r, g, b = int(round(r)), int(round(g)), int(round(b))
    hex_cor = f"#{r:02x}{g:02x}{b:02x}"
    h, s, val = colorsys.rgb_to_hsv(r / 255.0, g / 255.0, b / 255.0)
    s_pct, val_pct = int(round(s * 100)), int(round(val * 100))

    if fundo_claro:
        if val_pct < 55:
            classificacao = "escuro"
        elif s_pct < 40 and val_pct >= 70:
            classificacao = "cinza"
        elif s_pct >= 40:
            classificacao = "colorido"
        else:
            classificacao = "incerto"
    else:
        if val_pct >= 70 and s_pct < 40:
            classificacao = "claro"
        elif val_pct < 50:
            classificacao = "escuro"
        else:
            classificacao = "incerto"

    return {
        "cor": classificacao,
        "hex": hex_cor,
        "rgb": [r, g, b],
        "hsv": [int(round(h * 100)), s_pct, val_pct],
        "cores_destaque": _detectar_cores_destaque(img, caixa),
        "possivel_desabilitado": classificacao == "cinza",
    }


def _préprocessar(img) -> tuple:
    """Preprocessa a imagem para melhorar a leitura de texto em fundos
    coloridos/variados (baloes, paineis, capturas de tela com fundo colorido).

    A binarizacao adaptativaisola o texto do fundo: separa os tracos do texto
    do fundo colorido, nivelando o contraste. Devolve a imagem binarizada em
    BGR (para o OCR) e a imagem em grayscale (para o calculo de contraste).
    """
    import cv2
    import numpy as np

    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    # Binariazacao adaptativa: cada region é binarizada conforme sua luz local,
    # lidando com fundo colorido/variado melhor que um threshold global.
    binaria = cv2.adaptiveThreshold(
        gray, 255, cv2.THRESH_BINARY, cv2.ADAPTIVE_THRESH_MEAN_C, 31, 15
    )
    # Volta para BGR para o RapidOCR (ele aceita gray ou BGR).
    binaria_bgr = cv2.cvtColor(binaria, cv2.COLOR_GRAY2BGR)
    return binaria_bgr, gray


def _calcular_contraste(img_gray, caixa: list) -> dict:
    """Calcula o contraste entre texto e fundo dentro da caixa.

    Robusta a qualquer cor de fundo (baloes coloridos, paineis): mede a faixa
    de brilho dentro da caixa — a diferenca entre o pixel mais claro e o mais
    escuro. Faixa grande = texto e fundo bem diferentes (alto contraste,
    texto legivel); faixa pequena = texto e fundo similares (baixo contraste,
    texto dificil de ler, ex.: texto da mesma cor do fundo).
    """
    import numpy as np

    recorte = _pixels_da_caixa(img_gray, caixa)
    if recorte is None or recorte.size == 0:
        return {"contraste": "desconhecido", "contraste_pct": -1, "texto_dificil": False}

    vals = recorte.astype(float)
    p10, p90 = float(np.percentile(vals, 10)), float(np.percentile(vals, 90))
    amplitude = p90 - p10
    contraste_pct = int(round(amplitude / 255.0 * 100))

    if contraste_pct >= 50:
        qualidade = "alto"
    elif contraste_pct >= 25:
        qualidade = "medio"
    else:
        qualidade = "baixo"
    return {
        "contraste": qualidade,
        "contraste_pct": contraste_pct,
        "texto_dificil": qualidade == "baixo",
    }


def _ocr(imagem: Path):
    """Roda o OCR e devolve (trechos, img_cv2, img_gray).

    O OCR roda na imagem PRE-PROCESADA (binariazacao adaptativa) para melhor
    leitura de texto em fundos coloridos/variados. A imagem original e o
    grayscale sao mantidos para a análise de cor e contraste.
    """
    try:
        from rapidocr_onnxruntime import RapidOCR
    except ImportError as exc:
        raise SystemExit(
            "Falta a dependência de OCR. Rode: "
            "pip install rapidocr-onnxruntime"
        ) from exc

    if not imagem.is_file():
        raise SystemExit(f"Imagem não existe: {imagem}")

    import cv2
    img = cv2.imread(str(imagem))
    if img is None:
        raise SystemExit(f"Não deu para ler a imagem: {imagem}")

    img_preparada, img_gray = _préprocessar(img)

    # Segundo path temporario com a imagem pre-processada.
    tmp = Path("/tmp/_jarvis_ocr_preparada.png")
    cv2.imwrite(str(tmp), img_preparada)

    engine = RapidOCR()
    resultado, _ = engine(str(tmp))
    if not resultado:
        return [], img, img_gray

    trechos: list[dict] = []
    for item in resultado:
        caixa, texto, conf = item[0], item[1], float(item[2])
        cor = _classificar_cor(img, caixa)
        contraste = _calcular_contraste(img_gray, caixa)
        trechos.append(
            {
                "texto": texto,
                "confianca": round(conf, 3),
                "caixa": [[round(float(x), 1), round(float(y), 1)] for x, y in caixa],
                "cor": cor["cor"],
                "hex": cor["hex"],
                "cores_destaque": cor.get("cores_destaque", []),
                "possivel_desabilitado": cor.get("possivel_desabilitado", False),
                "contraste": contraste["contraste"],
                "contraste_pct": contraste.get("contraste_pct", -1),
                "texto_dificil": contraste.get("texto_dificil", False),
            }
        )
    return trechos, img, img_gray


def _ordenar_e_agrupar(trechos: list[dict], tolerancia_y: float = 18.0) -> list[list[dict]]:
    """Ordena por posicao e agrupa em linhas."""
    ordenado = sorted(trechos, key=lambda t: (_centro(t["caixa"])[1], _centro(t["caixa"])[0]))
    linhas: list[list[dict]] = []
    for trecho in ordenado:
        cy = _centro(trecho["caixa"])[1]
        if linhas and abs(cy - _centro(linhas[-1][0]["caixa"])[1]) <= tolerancia_y:
            linhas[-1].append(trecho)
        else:
            linhas.append([trecho])
    for linha in linhas:
        linha.sort(key=lambda t: _centro(t["caixa"])[0])
    return [l for l in linhas if l]


def _cli(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Extrai texto e cor de imagem (OCR local).")
    parser.add_argument("imagem", type=Path, help="Caminho da imagem (png/jpg).")
    parser.add_argument("--json", action="store_true", help="Imprime JSON com os trechos + cor.")
    parser.add_argument(
        "--limpar", type=float, default=0.0, metavar="CONF",
        help="Remove trechos com confianca abaixo do valor (ex.: 0.5).",
    )
    args = parser.parse_args(argv)

    trechos, _img, _img_gray = _ocr(args.imagem)

    if args.limpar > 0:
        trechos = [t for t in trechos if t["confianca"] >= args.limpar]

    if args.json:
        print(json.dumps({"imagem": str(args.imagem), "trechos": trechos}, ensure_ascii=False, indent=2))
        return 0

    if not trechos:
        print("Nenhum texto detectado na imagem.")
        return 0

    # Texto limpo + marcação de cor e contraste por linha.
    for linha in _ordenar_e_agrupar(trechos):
        texto = " ".join(t["texto"].strip() for t in linha if t["texto"].strip())
        # Cor do texto: marca se algum trecho for "cinza" (desabilitado).
        desabilitado = any(t["possivel_desabilitado"] for t in linha)
        # Cor dominante de destaque (icones/setas): a cor mais frequente entre
        # os trechos da linha. Mostra a cor principal do ícone, não todas.
        cores_linha: list[str] = []
        for t in linha:
            for c in t.get("cores_destaque", []):
                if c not in cores_linha:
                    cores_linha.append(c)
        # Contraste: marca se algum trecho for "baixo" (texto dificil de ler).
        dificil = any(t.get("texto_dificil") for t in linha)
        marcas: list[str] = []
        if desabilitado:
            marcas.append("cinza/possivel desabilitado")
        if cores_linha:
            marcas.append(cores_linha[0])  # cor dominante do icone
        if dificil:
            marcas.append("contraste baixo")
        marca = f"  [{', '.join(marcas)}]" if marcas else ""
        print(f"{texto}{marca}")
    return 0


if __name__ == "__main__":
    raise SystemExit(_cli())
