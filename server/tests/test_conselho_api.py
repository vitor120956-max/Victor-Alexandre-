from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from server import conselho_ia
from server import chaves
from server.app import create_app
from server.skill_registry import build_registry


class ProvedorFake:
    chamadas: list[dict[str, Any]] = []

    def __init__(self, *, base_url: str, model: str, api_keys: list[str], provider_name: str) -> None:
        self.provider_name = provider_name
        self.model = model
        self.api_keys = api_keys
        self.local = False

    async def generate(self, request):
        self.chamadas.append({"provedor": self.provider_name, "modelo": self.model, "message": request.message, "material": request.material})
        return f"{self.provider_name} respondeu"


@pytest.fixture()
def client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    ProvedorFake.chamadas = []
    valores = {
        "JARVIS_CHAVES_GROQ": "gsk-nao-vazar-groq",
        "JARVIS_CHAVES_GOOGLE": "AIza-nao-vazar-google",
        "JARVIS_CHAVES_OPENROUTER": "sk-or-nao-vazar-router",
    }
    monkeypatch.setattr(chaves, "ler_valor", lambda nome: valores.get(nome, ""))
    monkeypatch.setattr(chaves, "estado", lambda: {"provedor_id": "", "base": "", "local": False})
    monkeypatch.setattr(conselho_ia, "OpenAICompatibleProvider", ProvedorFake)
    app = create_app(registry=build_registry(tmp_path / "files"))
    with TestClient(app) as test_client:
        yield test_client


def _payload(confirmar: bool) -> dict[str, Any]:
    return {
        "pedido": "Compare duas formas de organizar arquivos",
        "modo": "paralelo_avaliador",
        "participantes": [
            {"provedor": "groq", "modelo": "llama-3.1-8b-instant"},
            {"provedor": "google", "modelo": "gemini-2.5-flash"},
        ],
        "avaliador": {"provedor": "groq", "modelo": "llama-3.1-8b-instant"},
        "confirmar_remoto": confirmar,
    }


def test_catalogo_do_conselho_mostra_estado_sem_revelar_segredos(client: TestClient):
    response = client.get("/api/ai/conselho/catalogo")
    assert response.status_code == 200
    texto = response.text
    assert "Groq" in texto and "Google Gemini" in texto
    assert "gsk-nao-vazar-groq" not in texto
    assert "AIza-nao-vazar-google" not in texto


def test_api_bloqueia_chamadas_remotas_ate_confirmar_e_depois_executa(client: TestClient):
    barrada = client.post("/api/ai/conselho", json=_payload(False))
    assert barrada.status_code == 409
    assert barrada.json()["error"]["code"] == "CONFIRMACAO_REMOTA"
    assert ProvedorFake.chamadas == []

    aprovada = client.post("/api/ai/conselho", json=_payload(True))
    assert aprovada.status_code == 200
    resultado = aprovada.json()["result"]
    assert resultado["sintese"] == "Groq respondeu"
    assert len(resultado["respostas"]) == 2
    assert len(ProvedorFake.chamadas) == 3
    assert "AIza-nao-vazar-google" not in aprovada.text
    assert "gsk-nao-vazar-groq" not in aprovada.text
