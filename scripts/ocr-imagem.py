#!/usr/bin/env python3
"""OCR de imagem dentro do JARVIS.

Por que este arquivo existe: o agente do PC não tem percepção visual de
imagens (o modelo da sessão não interpreta conteúdo visual). A saída, em vez
de dizer "não consigo", é criar uma ferramenta dentro do JARVIS que extrai o
texto da imagem — roda localmente, offline, sem serviço externo.

Uso:
    python scripts/ocr-imagem.py imagem.png
    python scripts/ocr-imagem.py imagem.png --json

Dependência: `rapidocr-onnxruntime` (pip install rapidocr-onnxruntime). Os
modelos de reconhecimento ficam embarcados no pacote — não precisa de rede
no primeiro uso nem de um serviço de OCR em nuvem.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path


def _ocr(imagem: Path) -> list[dict]:
    """Roda o OCR e devolve a lista de trechos (texto + caixa + confiança)."""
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
    # resultado: lista de [caixa, texto, confiança]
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
    args = parser.parse_args(argv)

    trechos = _ocr(args.imagem)

    if args.json:
        import json

        print(json.dumps({"imagem": str(args.imagem), "trechos": trechos}, ensure_ascii=False, indent=2))
        return 0

    if not trechos:
        print("Nenhuma texto detectado na imagem.")
        return 0

    for t in trechos:
        print(t["texto"])
    return 0


if __name__ == "__main__":
    raise SystemExit(_cli())
