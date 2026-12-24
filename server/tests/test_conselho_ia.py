from __future__ import annotations

import asyncio
from typing import Any

import pytest

from server import conselho_ia as conselho
from server import chaves, provedores


class RespostaFalsa:
    chamadas: list[tuple[str, str, dict[str, Any]]]

    def __init__(self, *, base_url: str, model: str, api_keys: list[str], provider_name: str) -> None:
        self.base_url = base_url
        self.model = model
        self.api_keys = api_keys
        self.provider_name = provider_name
        self.local = False

    async def generate(self, request):
        self.chamadas.append((self.provider_name, self.model, {
            "message": request.message,
            "material": request.material,
            "history": request.history,
            "context": request.context,
            "keys": self.api_keys,
        }))
        return f"resposta de {self.provider_name}/{self.model}"


@pytest.fixture(autouse=True)
def providers_config(monkeypatch: pytest.MonkeyPatch) -> None:
    RespostaFalsa.chamadas = []
    chaves_por_provedor = {
        "JARVIS_CHAVES_GROQ": "gsk-secret-groq",
        "JARVIS_CHAVES_GOOGLE": "AIza-secret-google",
        "JARVIS_CHAVES_OPENROUTER": "sk-or-secret-router",
    }
    monkeypatch.setattr(chaves, "ler_valor", lambda nome: chaves_por_provedor.get(nome, ""))
    monkeypatch.setattr(chaves, "estado", lambda: {
        "provedor_id": "", "base": "", "local": False,
    })
    monkeypatch.setattr(conselho, "OpenAICompatibleProvider", RespostaFalsa)


def _participante(provedor: str, modelo: str) -> dict[str, str]:
    return {"provedor": provedor, "modelo": modelo}


def test_catalogo_nao_expoe_chaves_e_indica_provedores_configurados():
    catalogo = conselho.catalogo()
    groq = next(p for p in catalogo["provedores"] if p["id"] == "groq")
    google = next(p for p in catalogo["provedores"] if p["id"] == "google")
    assert groq["pronto"] is True
    assert google["pronto"] is True
    assert "gsk-secret-groq" not in repr(catalogo)
    assert "AIza-secret-google" not in repr(catalogo)
    assert {modo["id"] for modo in catalogo["modos"]} == {"paralelo_avaliador", "redator_critico"}


def test_chamadas_remotas_sao_barradas_antes_de_qualquer_rede_sem_confirmacao():
    req = conselho.ConselhoRequest(
        pedido="Compare as abordagens de teste",
        modo="paralelo_avaliador",
        participantes=[_participante("groq", "llama-3.1-8b-instant"), _participante("google", "gemini-2.5-flash")],
        avaliador=_participante("groq", "llama-3.1-8b-instant"),
        confirmar_remoto=False,
    )
    with pytest.raises(conselho.ConselhoError, match="Nenhuma chamada foi feita") as erro:
        asyncio.run(conselho.executar(req))
    assert erro.value.code == "CONFIRMACAO_REMOTA"
    assert RespostaFalsa.chamadas == []


def test_paralelo_avalia_respostas_e_nao_envia_memoria_historico_ou_arquivos():
    req = conselho.ConselhoRequest(
        pedido="Explique duas opções de backup local",
        modo="paralelo_avaliador",
        participantes=[_participante("groq", "llama-3.1-8b-instant"), _participante("google", "gemini-2.5-flash")],
        avaliador=_participante("google", "gemini-2.5-flash"),
        confirmar_remoto=True,
    )
    resultado = asyncio.run(conselho.executar(req))
    assert len(resultado["respostas"]) == 2
    assert resultado["sintese"] == "resposta de Google Gemini/gemini-2.5-flash"
    assert resultado["remotos"] == ["Google Gemini", "Groq"]
    assert len(RespostaFalsa.chamadas) == 3
    assert all(not chamada[2]["history"] and chamada[2]["context"] is None for chamada in RespostaFalsa.chamadas)
    assert all("Explique duas opções" in chamada[2]["message"] for chamada in RespostaFalsa.chamadas[:2])
    assert "resposta de Groq" in RespostaFalsa.chamadas[2][2]["material"]
    assert all(chamada[2]["keys"] for chamada in RespostaFalsa.chamadas)


def test_fluxo_redator_critico_sintese_roda_em_ordem_e_com_tres_modelos():
    req = conselho.ConselhoRequest(
        pedido="Esboce uma rotina de estudo",
        modo="redator_critico",
        participantes=[
            _participante("groq", "llama-3.1-8b-instant"),
            _participante("google", "gemini-2.5-flash"),
            _participante("openrouter", "deepseek/deepseek-chat-v3-0324:free"),
        ],
        confirmar_remoto=True,
    )
    resultado = asyncio.run(conselho.executar(req))
    assert [etapa["papel"] for etapa in resultado["etapas"]] == ["redator", "crítico", "síntese"]
    assert [chamada[0] for chamada in RespostaFalsa.chamadas] == ["Groq", "Google Gemini", "OpenRouter"]
    assert "resposta de Groq" in RespostaFalsa.chamadas[1][2]["material"]
    assert "resposta de Google Gemini" in RespostaFalsa.chamadas[2][2]["material"]


def test_modelos_locais_distintos_nao_exigem_confirmacao_remota(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("JARVIS_AI_BASE_URL", "http://127.0.0.1:11434/v1")
    monkeypatch.setenv("JARVIS_AI_MODEL", "qwen2.5:7b")
    monkeypatch.setattr(conselho, "_modelos_locais", lambda _base: ["qwen2.5:7b", "llama3.2:3b"])
    req = conselho.ConselhoRequest(
        pedido="Resuma a diferença entre RAM e disco",
        modo="paralelo_avaliador",
        participantes=[_participante("local", "qwen2.5:7b"), _participante("local", "llama3.2:3b")],
        avaliador=_participante("local", "qwen2.5:7b"),
    )
    resultado = asyncio.run(conselho.executar(req))
    assert resultado["remotos"] == []
    assert resultado["sintese"].startswith("resposta de Modelo local")
    assert len(RespostaFalsa.chamadas) == 3
    assert all(chamada[2]["keys"] == [] for chamada in RespostaFalsa.chamadas)


def test_recusa_modelo_fora_da_lista_e_url_arbitraria():
    with pytest.raises(conselho.ConselhoError, match="catálogo permitido"):
        conselho._resolver(conselho.Participante(provedor="http://127.0.0.1:9000", modelo="anything"))
    with pytest.raises(conselho.ConselhoError, match="atalhos conhecidos"):
        conselho._resolver(conselho.Participante(provedor="groq", modelo="inventado"))


def test_modo_sequencial_exige_tres_modelos_distintos():
    req = conselho.ConselhoRequest(
        pedido="Revise um plano",
        modo="redator_critico",
        participantes=[_participante("groq", "llama-3.1-8b-instant"), _participante("google", "gemini-2.5-flash")],
        confirmar_remoto=True,
    )
    with pytest.raises(conselho.ConselhoError, match="exatamente três"):
        asyncio.run(conselho.executar(req))
