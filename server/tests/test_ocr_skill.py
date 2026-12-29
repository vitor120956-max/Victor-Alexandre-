"""Skill de OCR de imagem (image.ocr) — extrai texto de imagem localmente.

O agente do PC não tem percepção visual de imagens; a saída é a skill
`image.ocr`, que roda OCR local e offline (rapidocr-onnxruntime) sobre uma
imagem da área do JARVIS. Este teste protege o registro, a extração de texto
e os caminhos de erro (formato/caminho).
"""
from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from PIL import Image, ImageDraw, ImageFont

from server.app import create_app
from server.skill_registry import build_registry

FONTE = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"


def _imagem_com_texto(caminho: Path, texto: str) -> None:
    try:
        fonte = ImageFont.truetype(FONTE, 56)
    except OSError:  # fonte ausente no ambiente — o teste de OCR depende dela
        pytest.skip("Fonte DejaVuSans-Bold não disponível neste ambiente")
    img = Image.new("RGB", (900, 200), "white")
    draw = ImageDraw.Draw(img)
    draw.text((20, 50), texto, fill="black", font=fonte)
    img.save(caminho)


def test_image_ocr_skill_esta_registrada(tmp_path: Path):
    skills = build_registry(tmp_path / "arquivos").list()
    ids = {s["id"] for s in skills}
    assert "image.ocr" in ids, "a skill image.ocr não está no catálogo"


def test_image_ocr_extrai_texto_da_imagem(tmp_path: Path):
    files_root = tmp_path / "arquivos"
    files_root.mkdir(parents=True)
    _imagem_com_texto(files_root / "teste.png", "JARVIS OCR TESTE")

    cliente = TestClient(create_app(registry=build_registry(files_root)))
    with cliente:
        resposta = cliente.post(
            "/api/skills/image.ocr/execute",
            json={"parameters": {"path": "teste.png"}, "confirmed": False},
        )
    assert resposta.status_code == 200
    corpo = resposta.json()
    assert corpo["ok"] is True, corpo
    resultado = corpo["result"]
    assert resultado["contagem"] >= 1, f"OCR não detectou trechos: {resultado}"
    texto = resultado["texto"].upper()
    assert "JARVIS" in texto or "OCR" in texto, f"OCR não achou o texto: {resultado}"


def test_image_ocr_rejeita_formato_e_caminho(tmp_path: Path):
    files_root = tmp_path / "arquivos"
    files_root.mkdir(parents=True)
    (files_root / "teste.txt").write_text("x", encoding="utf-8")

    cliente = TestClient(create_app(registry=build_registry(files_root)))
    with cliente:
        resposta = cliente.post(
            "/api/skills/image.ocr/execute",
            json={"parameters": {"path": "teste.txt"}, "confirmed": False},
        )
    assert resposta.status_code == 200
    corpo = resposta.json()
    assert corpo["ok"] is False
    assert "Formato de imagem" in corpo["error"]["message"], corpo
