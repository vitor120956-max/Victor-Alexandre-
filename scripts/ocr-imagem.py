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
no primeiro uso nem de um serviço de OCR em nuvem.

Melhoria (0.105.78): o RapidOCR devolve os trechos na ordem de detecção, que
não é a ordem de leitura — ficava bagunçado, com sidebar e conteúdo misturados.
Agora os trechos são ordenados por posição (topo -> baixo, esquerda -> direita),
agrupados por linha e devolvidos como um texto limpo e legível.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path


def _centro(caixa: list) -> tuple[float, float]:
    """Ponto central de uma caixa [[x,y],...] para ordenação."""
    xs = [float(p[0]) for p in caixa]
    ys = [float(p[1]) for p in caixa]
    return (sum(xs) / len(xs), sum(ys) / len(ys))


def _ordenar_e_agrupar(trechos: list[dict], tolerancia_y: float = 18.0) -> list[str]:
    """Ordena os trechos por posição e agrupa em linhas legíveis.

    Ordena por y (topo -> baixo), depois por x (esquerda -> direita). Trechos
    cujo centro y está dentro de `tolerancia_y` do mesmo linha são juntos na
    mesma linha, separados por espaço. Linhas distintas são linhas distintas.
    """
    ordenado = sorted(trechos, key=lambda t: (_centro(t["caixa"])[1], _centro(t["caixa"])[0]))
    linhas: list[list[dict]] = []
    for trecho in ordenado:
        cy = _centro(trecho["caixa"])[1]
        if linhas and abs(cy - _centro(linhas[-1][0]["caixa"])[1]) <= tolerancia_y:
            linhas[-1].append(trecho)
        else:
            linhas.append([trecho])
    # Cada linha: junta os textos na ordem de x.
    textos_linha: list[str] = []
    for linha in linhas:
        linha_ordenada = sorted(linha, key=lambda t: _centro(t["caixa"])[0])
        textos_linha.append(" ".join(t["texto"].strip() for t in linha_ordenada if t["texto"].strip()))
    return [l for l in textos_linha if l]


def _ocr(imagem: Path) -> list[dict]:
    """Roda o OCR e devolve a lista de trechos (texto + caixa + confianca)."""
    try:
        from rapidocr_onnxruntime import RapidOCR
    except ImportError as exc:  # dependência faltando
        raise SystemExit(
            "Falta a dependência de OCR. Rode: "
            "pip install rapidocr-onnxruntime"
        ) from exc

    if not imagem.is_file():
        raise SystemExit(f"Imagem não existe: {imagem}")

    engine = RapidOCR()
    resultado, _ = engine(str(imagem))
    if not resultado:
        return []
    # resultado: lista de [caixa, texto, confianca]
    trechos: list[dict] = []
    for item in resultado:
        caixa, texto, conf = item[0], item[1], float(item[2])
        trechos.append(
            {
                "texto": texto,
                "confianca": round(conf, 3),
                "caixa": [[round(float(x), 1), round(float(y), 1)] for x, y in caixa],
            }
        )
    return trechos


def _cli(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Extrai texto de imagem (OCR local).")
    parser.add_argument("imagem", type=Path, help="Caminho da imagem (png/jpg).")
    parser.add_argument("--json", action="store_true", help="Imprime JSON com os trechos.")
    parser.add_argument(
        "--limpar", type=float, default=0.0, metavar="CONF",
        help="Remove trechos com confianca abaixo do valor (ex.: 0.5).",
    )
    args = parser.parse_args(argv)

    trechos = _ocr(args.imagem)

    if args.limpar > 0:
        trechos = [t for t in trechos if t["confianca"] >= args.limpar]

    if args.json:
        print(json.dumps({"imagem": str(args.imagem), "trechos": trechos}, ensure_ascii=False, indent=2))
        return 0

    if not trechos:
        print("Nenhum texto detectado na imagem.")
        return 0

    # Texto limpo: ordenado por posição, agrupado por linha (a melhoria).
    for linha in _ordenar_e_agrupar(trechos):
        print(linha)
    return 0


if __name__ == "__main__":
    raise SystemExit(_cli())
