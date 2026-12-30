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


def _classificar_cor(img, caixa: list) -> dict:
    """Classifica a cor do texto dentro da caixa.

    UI clara (Windows): texto preto/normal tem brilho (V) baixo; texto
    desabilitado é cinza (V alto, saturação baixa). Texto branco aparece em
    fundo escuro (UI escura). Devolve cor hex, rgb, hsv e a classificacao.
    """
    import numpy as np
    import cv2

    recorte = _pixels_da_caixa(img, caixa)
    if recorte is None or recorte.size == 0:
        return {"cor": "desconhecida", "hex": "", "classificacao": "desconhecida"}

    hsv = cv2.cvtColor(recorte, cv2.COLOR_BGR2HSV)
    v = hsv[..., 2].astype(float)
    s_chan = hsv[..., 1].astype(float)

    # Pixelos de texto: em UI clara, o texto é mais escuro que o fundo.
    # Exclui o fundo quase-branco (V > 200) e pega os pixelos mais escuros.
    # Em UI escura, o texto é claro (V alto) sobre fundo escuro — detecta-se
    # pelo fundo: se a maioria da caixa é escura, inverte a logica.
    media_v = float(v.mean())
    fundo_claro = media_v > 140  # fundo branco/claro -> texto é escuro

    if fundo_claro:
        masc_texto = v <= 180
    else:
        # UI escura: texto é claro (V alto). Pega os pixelos mais claros.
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

    # Classificacao:
    # UI clara: texto preto -> V baixo ("escuro", normal). Cinza -> V alto, S baixa.
    # UI escura: texto branco/claro -> V alto, S baixa ("claro", normal).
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
        "possivel_desabilitado": classificacao == "cinza",
    }


def _ocr(imagem: Path):
    """Roda o OCR e devolve (trechos, img_cv2). img é a imagem em BGR."""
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

    engine = RapidOCR()
    resultado, _ = engine(str(imagem))
    if not resultado:
        return [], img

    trechos: list[dict] = []
    for item in resultado:
        caixa, texto, conf = item[0], item[1], float(item[2])
        cor = _classificar_cor(img, caixa)
        trechos.append(
            {
                "texto": texto,
                "confianca": round(conf, 3),
                "caixa": [[round(float(x), 1), round(float(y), 1)] for x, y in caixa],
                "cor": cor["cor"],
                "hex": cor["hex"],
                "possivel_desabilitado": cor.get("possivel_desabilitado", False),
            }
        )
    return trechos, img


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

    trechos, _img = _ocr(args.imagem)

    if args.limpar > 0:
        trechos = [t for t in trechos if t["confianca"] >= args.limpar]

    if args.json:
        print(json.dumps({"imagem": str(args.imagem), "trechos": trechos}, ensure_ascii=False, indent=2))
        return 0

    if not trechos:
        print("Nenhum texto detectado na imagem.")
        return 0

    # Texto limpo + marcação de cor por linha.
    for linha in _ordenar_e_agrupar(trechos):
        texto = " ".join(t["texto"].strip() for t in linha if t["texto"].strip())
        # Cor dominante da linha: marca se algum trecho for "cinza" (desabilitado).
        cores = [t["cor"] for t in linha]
        desabilitado = any(t["possivel_desabilitado"] for t in linha)
        marca = "  [cinza/possivel desabilitado]" if desabilitado else ""
        print(f"{texto}{marca}")
    return 0


if __name__ == "__main__":
    raise SystemExit(_cli())
