from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from server.ai import AIRequest
from server.atualizacao import VERSAO
from server.app import create_app
from server.skill_registry import build_registry


class FakeProvider:
    def __init__(self, configured: bool = True) -> None:
        self._configured = configured
        self.last_request: AIRequest | None = None

    @property
    def configured(self) -> bool:
        return self._configured

    def status(self):  # type: ignore[no-untyped-def]
        return {"configured": self._configured, "provider": "Provedor de teste", "model": "fake", "external": True}

    async def generate(self, request: AIRequest) -> str:
        self.last_request = request
        return "Resposta externa de teste."


@pytest.fixture()
def client(tmp_path: Path):
    provider = FakeProvider()
    registry = build_registry(tmp_path / "files")
    app = create_app(ai_provider=provider, registry=registry)
    with TestClient(app) as test_client:
        test_client.provider = provider  # type: ignore[attr-defined]
        test_client.files_root = registry.files_root  # type: ignore[attr-defined]
        yield test_client


def test_health_and_catalog(client: TestClient):
    health = client.get("/api/health")
    assert health.status_code == 200
    assert health.json()["version"] == VERSAO
    assert health.json()["skills"] == 388
    catalog = client.get("/api/skills").json()["skills"]
    assert {skill["id"] for skill in catalog} >= {
        "text.analyze", "files.write", "system.status", "legal.search", "legal.article", "legal.sources",
        "document.read", "document.create", "pdf.merge", "files.organize", "meeting.analyze", "changelog.generate", "random.pick",
        "engineering.spec", "engineering.plan", "engineering.tests", "engineering.review", "engineering.threat-model", "engineering.webvitals", "engineering.adr", "engineering.release",
        "reverse.inspect", "reverse.layout", "reverse.strings", "reverse.entropy", "reverse.javascript", "reverse.compare",
        "lean.ladder", "lean.review", "lean.audit", "lean.debt",
        "agency.roster", "agency.board", "agency.budget", "agency.watchdog", "agency.permissions", "agency.defaults",
        "studio.contract", "studio.contrast", "studio.critique", "studio.artifact", "studio.defaults",
    }
    write = next(skill for skill in catalog if skill["id"] == "files.write")
    assert write["requiresConfirmation"] is True
    assert write["inputSchema"]["properties"]["content"]["format"] == "textarea"


def test_python_skills_execute_real_work(client: TestClient):
    analysis = client.post("/api/skills/text.analyze/execute", json={"parameters": {"text": "Jarvis organiza tarefas. Jarvis preserva memórias."}}).json()
    assert analysis["ok"] is True
    assert analysis["result"]["words"] == 6
    assert analysis["result"]["sentences"] == 2
    calculation = client.post("/api/skills/data.calculate/execute", json={"parameters": {"expression": "(42 + 8) / 2"}}).json()
    assert calculation["result"]["result"] == 25
    injection = client.post("/api/skills/data.calculate/execute", json={"parameters": {"expression": "__import__('os').system('id')"}}).json()
    assert injection["ok"] is False


def test_file_skill_requires_confirmation_and_stays_in_sandbox(client: TestClient):
    parameters = {"path": "notas/arquitetura.md", "content": "# Núcleo\nSkill Python."}
    refused = client.post("/api/skills/files.write/execute", json={"parameters": parameters}).json()
    assert refused["error"]["code"] == "CONFIRMATION_REQUIRED"
    dry_run = client.post("/api/skills/files.write/execute", json={"parameters": parameters, "dryRun": True}).json()
    assert dry_run["result"]["wouldWrite"] == "notas/arquitetura.md"
    written = client.post("/api/skills/files.write/execute", json={"parameters": parameters, "confirmed": True}).json()
    assert written["ok"] is True
    read = client.post("/api/skills/files.read/execute", json={"parameters": {"path": "notas/arquitetura.md"}}).json()
    assert "Skill Python" in read["result"]["content"]
    traversal = client.post("/api/skills/files.read/execute", json={"parameters": {"path": "../../.env"}}).json()
    assert traversal["ok"] is False


def test_document_creation_requires_confirmation_and_supports_download(client: TestClient):
    parameters = {"format": "pdf", "path": "documentos/relatorio.pdf", "title": "Relatório", "content": "Texto com acentuação."}
    refused = client.post("/api/skills/document.create/execute", json={"parameters": parameters}).json()
    assert refused["error"]["code"] == "CONFIRMATION_REQUIRED"
    dry = client.post("/api/skills/document.create/execute", json={"parameters": parameters, "dryRun": True}).json()
    assert dry["ok"] is True and dry["result"]["dryRun"] is True
    created = client.post("/api/skills/document.create/execute", json={"parameters": parameters, "confirmed": True}).json()
    assert created["ok"] is True
    assert created["result"]["downloadUrl"].startswith("/api/files/download?path=")
    extracted = client.post("/api/skills/document.read/execute", json={"parameters": {"path": "documentos/relatorio.pdf"}}).json()
    assert "Texto com acentuação" in extracted["result"]["text"]
    downloaded = client.get(created["result"]["downloadUrl"])
    assert downloaded.status_code == 200
    assert downloaded.content.startswith(b"%PDF")
    assert "attachment" in downloaded.headers["content-disposition"]


def test_upload_is_confirmed_constrained_and_downloadable(client: TestClient):
    payload = b"%PDF-1.4\nconteudo de teste"
    refused = client.post("/api/files/upload", files={"upload": ("nota.pdf", payload, "application/pdf")}, data={"directory": "uploads"})
    assert refused.status_code == 400
    assert refused.json()["error"]["code"] == "CONFIRMATION_REQUIRED"
    uploaded = client.post("/api/files/upload", files={"upload": ("nota.pdf", payload, "application/pdf")}, data={"directory": "uploads", "confirmed": "true"})
    assert uploaded.status_code == 200
    assert uploaded.json()["path"] == "uploads/nota.pdf"
    downloaded = client.get(uploaded.json()["downloadUrl"])
    assert downloaded.content == payload
    invalid = client.post("/api/files/upload", files={"upload": ("../../.env", b"secret", "text/plain")}, data={"confirmed": "true"})
    assert invalid.status_code == 400
    traversal = client.get("/api/files/download?path=../../.env")
    assert traversal.status_code == 400


def test_video_baixar_requires_confirmation_and_returns_downloadable_media(client: TestClient, monkeypatch):
    from server import biblioteca

    parametros = {
        "url": "https://www.youtube.com/watch?v=abcdefghijk",
        "tipo": "video",
        "navegador_cookies": "edge",
    }
    refused = client.post("/api/skills/video.baixar/execute", json={"parameters": parametros}).json()
    assert refused["error"]["code"] == "CONFIRMATION_REQUIRED"
    dry = client.post("/api/skills/video.baixar/execute", json={"parameters": parametros, "dryRun": True}).json()
    assert dry["ok"] is True and dry["result"]["dryRun"] is True
    assert dry["result"]["cookies"] == "sessão local do edge"

    arquivo = client.files_root / "videos" / "video-test.mp4"
    arquivo.parent.mkdir(parents=True)
    arquivo.write_bytes(b"media bytes")
    monkeypatch.setattr(biblioteca, "baixar_midia_video", lambda *args, **kwargs: {
        "arquivo": str(arquivo), "nome": arquivo.name, "extensao": ".mp4",
        "bytes": arquivo.stat().st_size, "sha256": "a" * 64, "tipo": "video",
        "cookies_usados": True, "navegador_cookies": "edge",
    })
    result = client.post(
        "/api/skills/video.baixar/execute",
        json={"parameters": parametros, "confirmed": True},
    ).json()
    assert result["ok"] is True
    assert result["result"]["downloadUrl"].startswith("/api/files/download?")
    downloaded = client.get(result["result"]["downloadUrl"])
    assert downloaded.status_code == 200 and downloaded.content == b"media bytes"


def test_engineering_skills_return_local_evidence_without_external_actions(client: TestClient):
    catalog = client.get("/api/skills").json()["skills"]
    engineering = [skill for skill in catalog if skill["id"].startswith("engineering.")]
    assert len(engineering) == 8
    assert all(not skill["sideEffects"] and not skill["requiresConfirmation"] for skill in engineering)
    review = client.post("/api/skills/engineering.review/execute", json={"parameters": {"code": "eval(entrada)", "language": "python"}}).json()
    assert review["ok"] is True
    assert review["result"]["counts"]["critical"] == 1
    assert review["result"]["codeExecuted"] is False
    vitals = client.post("/api/skills/engineering.webvitals/execute", json={"parameters": {"lcpMs": 2600, "inpMs": 180, "cls": 0.05, "source": "lab"}}).json()
    assert vitals["result"]["overall"] == "needs-improvement"
    assert vitals["result"]["measurementTaken"] is False
    invalid = client.post("/api/skills/engineering.plan/execute", json={"parameters": {"title": "   ", "requirements": "A", "testCommand": "npm test", "buildCommand": "npm run build"}}).json()
    assert invalid["ok"] is False
    assert invalid["error"]["code"] == "SKILL_ERROR"


def test_persistent_planning_requires_confirmation_and_recovers_bundle(client: TestClient):
    catalog = client.get("/api/skills").json()["skills"]
    planning = [skill for skill in catalog if skill["id"].startswith("planning.")]
    assert len(planning) == 5
    writes = [skill for skill in planning if skill["id"] in {"planning.create", "planning.update"}]
    assert all(skill["requiresConfirmation"] and skill["dryRunSupported"] for skill in writes)

    parameters = {
        "planId": "plano-api", "title": "Plano pela API", "goal": "Validar recuperação.",
        "phases": "Base | arquivos criados\nEntrega | gate verificado", "requirements": "Sem histórico externo",
    }
    refused = client.post("/api/skills/planning.create/execute", json={"parameters": parameters}).json()
    assert refused["error"]["code"] == "CONFIRMATION_REQUIRED"
    dry = client.post("/api/skills/planning.create/execute", json={"parameters": parameters, "dryRun": True}).json()
    assert dry["ok"] is True and len(dry["result"]["wouldWrite"]) == 3
    created = client.post("/api/skills/planning.create/execute", json={"parameters": parameters, "confirmed": True}).json()
    assert created["ok"] is True

    resumed = client.post("/api/skills/planning.resume/execute", json={"parameters": {"planId": "plano-api"}}).json()
    assert resumed["result"]["historyRead"] is False
    update = {
        "planId": "plano-api", "expectedSha256": resumed["result"]["sha256"],
        "phase": 1, "status": "complete", "nextStep": "", "evidence": "API E2E passou",
        "noteType": "test", "note": "Fluxo confirmado",
    }
    update_refused = client.post("/api/skills/planning.update/execute", json={"parameters": update}).json()
    assert update_refused["error"]["code"] == "CONFIRMATION_REQUIRED"
    update_dry = client.post("/api/skills/planning.update/execute", json={"parameters": update, "dryRun": True}).json()
    assert update_dry["result"]["dryRun"] is True
    updated = client.post("/api/skills/planning.update/execute", json={"parameters": update, "confirmed": True}).json()
    assert updated["ok"] is True and updated["result"]["currentPhase"] == 2
    downloaded = client.get(updated["result"]["downloadUrls"]["task_plan.md"])
    assert downloaded.status_code == 200
    assert "Status:** complete" in downloaded.text
    gate = client.post("/api/skills/planning.gate/execute", json={"parameters": {"planId": "plano-api"}}).json()
    assert gate["result"]["gate"]["complete"] is False
    assert gate["result"]["gate"]["commandsExecuted"] is False


def test_legal_skills_return_corpus_text_and_official_sources(client: TestClient):
    sources = client.post("/api/skills/legal.sources/execute", json={"parameters": {}}).json()
    assert sources["ok"] is True
    assert sources["result"]["documentCount"] == 8
    assert sources["result"]["articleCount"] > 4_000
    assert sources["result"]["upstream"]["commit"] == "15eb09b618ff08a38c4dfee06a91bd139d093f5d"

    article = client.post("/api/skills/legal.article/execute", json={
        "parameters": {"documentId": "cdc", "article": "49"},
    }).json()
    assert article["ok"] is True
    assert article["result"]["article"] == "Art. 49."
    assert "7 dias" in article["result"]["text"]
    assert article["result"]["source"].startswith(("https://www.planalto.gov.br/", "https://normas.leg.br/"))
    assert "informativo" in article["result"]["notice"].lower()

    search = client.post("/api/skills/legal.search/execute", json={
        "parameters": {"query": "arrependimento do consumidor", "documentId": "cdc", "limit": 3},
    }).json()
    assert search["ok"] is True
    assert search["result"]["results"][0]["article"] == "Art. 49."
    assert len(search["result"]["results"]) <= 3


def test_legal_skills_validate_document_article_and_limits(client: TestClient):
    missing = client.post("/api/skills/legal.article/execute", json={
        "parameters": {"documentId": "constituicao", "article": "9999"},
    }).json()
    assert missing["ok"] is False
    assert "não possui o artigo" in missing["error"]["message"]
    invalid_document = client.post("/api/skills/legal.search/execute", json={
        "parameters": {"query": "privacidade", "documentId": "desconhecido"},
    }).json()
    assert invalid_document["ok"] is False
    excessive_limit = client.post("/api/skills/legal.search/execute", json={
        "parameters": {"query": "privacidade", "limit": 99},
    }).json()
    assert excessive_limit["ok"] is False
    assert "Parâmetros inválidos" in excessive_limit["error"]["message"]


def test_ai_route_uses_provider_without_exposing_secrets(client: TestClient):
    status = client.get("/api/ai/status").json()
    assert status["configured"] is True
    response = client.post("/api/ai/chat", json={
        "message": "Explique o próximo passo",
        "history": [{"role": "user", "content": "Olá"}],
        "context": {"tasks": [{"title": "Revisar núcleo"}]},
    })
    assert response.status_code == 200
    assert response.json()["content"] == "Resposta externa de teste."
    assert client.provider.last_request.context["tasks"][0]["title"] == "Revisar núcleo"  # type: ignore[attr-defined]
    assert "api_key" not in response.text.lower()


def test_maker_gera_rascunho_de_pagina_sem_executa_lo(client: TestClient):
    response = client.post("/api/maker/gerar", json={"modo": "pagina", "pedido": "Página de robô com olhos azuis"})
    assert response.status_code == 200
    body = response.json()["result"]
    assert body["modo"] == "pagina"
    assert body["codigo"] == "Resposta externa de teste."
    assert "nada foi executado" in body["nota"]
    assert "não inclua rastreamento" in client.provider.last_request.message  # type: ignore[attr-defined]
    assert "Página de robô com olhos azuis" in client.provider.last_request.message  # type: ignore[attr-defined]


def test_maker_gera_rascunho_de_firmware_com_limites(client: TestClient):
    response = client.post("/api/maker/gerar", json={"modo": "firmware", "pedido": "Piscar olhos no OLED"})
    assert response.status_code == 200
    pedido = client.provider.last_request.message  # type: ignore[attr-defined]
    assert "ESP32 DevKit V1" in pedido
    assert "não será compilado nem enviado" in pedido
    assert response.json()["result"]["modo"] == "firmware"


def test_maker_recusa_modo_invalido(client: TestClient):
    response = client.post("/api/maker/gerar", json={"modo": "shell", "pedido": "execute comandos"})
    assert response.status_code == 422


def test_maker_sem_ia_configurada_e_explicito(tmp_path: Path):
    app = create_app(ai_provider=FakeProvider(False), registry=build_registry(tmp_path / "files"))
    with TestClient(app) as client:
        response = client.post("/api/maker/gerar", json={"modo": "pagina", "pedido": "Página simples"})
        assert response.status_code == 503
        assert response.json()["error"]["code"] == "AI_NOT_CONFIGURED"


def test_unconfigured_ai_is_explicit(tmp_path: Path):
    app = create_app(ai_provider=FakeProvider(False), registry=build_registry(tmp_path / "files"))
    with TestClient(app) as client:
        response = client.post("/api/ai/chat", json={"message": "Olá"})
        assert response.status_code == 503
        assert response.json()["error"]["code"] == "AI_NOT_CONFIGURED"


# --------------------------------------- 0.79.0: cota e skill antes do modelo

def test_o_status_da_cota_vem_no_endpoint(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    """A tela precisa do campo `saude` para avisar antes de acabar."""
    from server.ai import OpenAICompatibleProvider

    monkeypatch.delenv("JARVIS_AI_API_KEY", raising=False)
    monkeypatch.setenv("JARVIS_AI_BASE_URL", "https://api.groq.com/openai/v1")
    monkeypatch.setenv("JARVIS_AI_MODEL", "llama-3.3-70b-versatile")
    app = create_app(ai_provider=OpenAICompatibleProvider(), registry=build_registry(tmp_path / "files"))
    with TestClient(app) as client:
        saude = client.get("/api/ai/status").json()["saude"]
    assert saude["situacao"] == "sem_chave"
    assert saude["aviso"] is None
    assert saude["chaves"] == []


def test_a_rota_do_agente_aceita_somente_skill(client: TestClient):
    """O chat com IA ligada manda a primeira passada só para a skill."""
    resposta = client.post(
        "/api/agente/executar",
        json={"pedido": "me fala sobre a origem do universo", "somenteSkill": True},
    )
    assert resposta.status_code == 200
    assert resposta.json()["result"]["acao"] in {"nada", "sugerir", "web"}


def test_o_teste_das_chaves_devolve_o_status_da_cota(client: TestClient, monkeypatch: pytest.MonkeyPatch):
    from server import chaves

    monkeypatch.setattr(
        chaves,
        "testar",
        lambda indice=None: {"ok": True, "resultados": [], "boas": 0, "total": 0, "resumo": "nada"},
    )
    resposta = client.post("/api/ai/chaves/testar", json={})
    assert resposta.status_code == 200
    assert resposta.json()["status"]["provider"] == "Provedor de teste"


# ------------------------------- 0.79.1: modelo na tela e tela velha visível

def test_a_rota_de_modelos_lista_o_catalogo(client: TestClient, tmp_path, monkeypatch):
    from server import chaves

    arquivo = tmp_path / ".env"
    arquivo.write_text(
        "JARVIS_AI_PROVIDER=Groq\r\n"
        "JARVIS_AI_BASE_URL=https://api.groq.com/openai/v1\r\n"
        "JARVIS_AI_MODEL=llama-3.3-70b-versatile\r\n",
        encoding="utf-8",
    )
    monkeypatch.setattr(chaves, "ENV_CAMINHO", arquivo)
    dados = client.get("/api/ai/modelos").json()["result"]
    assert dados["modelo"] == "llama-3.3-70b-versatile"
    assert any(item["atual"] for item in dados["opcoes"])
    assert all("quando" in item for item in dados["opcoes"])


def test_trocar_modelo_recarrega_o_provedor(client: TestClient, tmp_path, monkeypatch):
    from server import chaves

    arquivo = tmp_path / ".env"
    arquivo.write_text(
        "JARVIS_AI_PROVIDER=Groq\r\n"
        "JARVIS_AI_BASE_URL=https://api.groq.com/openai/v1\r\n"
        "JARVIS_AI_MODEL=llama-3.3-70b-versatile\r\n",
        encoding="utf-8",
    )
    monkeypatch.setattr(chaves, "ENV_CAMINHO", arquivo)
    recarregou = {"vezes": 0}

    class ProvedorQueRecarrega(FakeProvider):
        def recarregar(self) -> None:
            recarregou["vezes"] += 1

    app = create_app(ai_provider=ProvedorQueRecarrega(), registry=build_registry(tmp_path / "files"))
    with TestClient(app) as client_novo:
        resposta = client_novo.post("/api/ai/modelo", json={"modelo": "llama-3.1-8b-instant"})
    assert resposta.status_code == 200
    assert "JARVIS_AI_MODEL=llama-3.1-8b-instant" in arquivo.read_text(encoding="utf-8")
    assert recarregou["vezes"] == 1


def test_modelo_invalido_responde_400(client: TestClient, tmp_path, monkeypatch):
    from server import chaves

    monkeypatch.setattr(chaves, "ENV_CAMINHO", tmp_path / ".env")
    resposta = client.post("/api/ai/modelo", json={"modelo": "nome com espaço"})
    assert resposta.status_code == 400
    assert resposta.json()["error"]["code"] == "MODELO_INVALIDO"


def test_a_rota_de_interface_diz_qual_tela_esta_servida(client: TestClient):
    dados = client.get("/api/interface/estado").json()["result"]
    assert "servida" in dados and "desatualizada" in dados
    assert any(item["pasta"] in {"dist", "web-dist"} for item in dados["candidatas"])
