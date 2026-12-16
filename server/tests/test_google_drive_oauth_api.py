from __future__ import annotations

import json
from pathlib import Path

from fastapi.testclient import TestClient

from server import app as app_module
from server import drive_organizer, google_drive_accounts
from server.app import create_app
from server.skill_registry import build_registry

# Montagem fragmentada para que secret scanners não confundam fixtures com credenciais reais.
TEST_CLIENT_ID = "123456789012-" + "abcdefghijklmnopqrstuv" + ".apps.googleusercontent.com"
TEST_CLIENT_SECRET = "GOCSPX-" + "test_secret-value-0123456789"


class FakeOAuth:
    def __init__(self) -> None:
        self.canceled: list[str] = []

    def iniciar(self, rotulo: str) -> dict[str, str]:
        return {"url": "https://accounts.google.com/test?code=not-a-real-code", "rotulo": rotulo, "state": "hidden-state"}

    def concluir(self, *, state: str, code: str) -> dict:
        assert state == "valid-state"
        assert code == "one-time-code"
        return {"conta": {"id": "x", "rotulo": "pessoal"}, "cofre": {}}

    def cancelar(self, state: str) -> None:
        self.canceled.append(state)

    def trocar_token(self, conta_id: str) -> str:
        assert conta_id == "11111111-1111-4111-8111-111111111111"
        return "access-token-never-returned"


def make_client(tmp_path: Path, monkeypatch):
    monkeypatch.setattr(app_module, "PROJECT_ROOT", tmp_path)
    monkeypatch.setattr(google_drive_accounts, "caminho_cofre", lambda *_: tmp_path / "drive-vault.enc")
    monkeypatch.setattr(google_drive_accounts, "caminho_config_oauth_local", lambda *_: tmp_path / "perfil-local" / "google-drive-oauth.json")
    monkeypatch.setenv("JARVIS_GOOGLE_OAUTH_CLIENT_ID", "test-client-id")
    monkeypatch.setenv("JARVIS_GOOGLE_OAUTH_CLIENT_SECRET", "test-client-secret")
    monkeypatch.setenv("JARVIS_GOOGLE_OAUTH_REDIRECT_URI", google_drive_accounts.REDIRECT_URI_PADRAO)
    monkeypatch.setenv("JARVIS_HOST_TOKEN_SILENCIOSO", "1")
    app = create_app(registry=build_registry(tmp_path / "files"))
    return app, TestClient(app, follow_redirects=False)


def _oauth_web_json(*, redirect_uri: str = google_drive_accounts.REDIRECT_URI_PADRAO) -> bytes:
    return json.dumps({"web": {
        "client_id": TEST_CLIENT_ID,
        "client_secret": TEST_CLIENT_SECRET,
        "redirect_uris": [redirect_uri],
    }}).encode()


def test_importar_json_oauth_salva_perfil_local_sem_devolver_credenciais(tmp_path: Path, monkeypatch):
    app, client = make_client(tmp_path, monkeypatch)
    perfil_path = tmp_path / "perfil-local" / "google-drive-oauth.json"
    conteudo = _oauth_web_json()

    resposta = client.post(
        "/api/drive/oauth/configure",
        files={"arquivo": ("client_secret_local.json", conteudo, "application/json")},
    )

    assert resposta.status_code == 200
    assert resposta.json() == {"ok": True, "oauth_configurado": True, "salvo_localmente": True}
    assert TEST_CLIENT_SECRET not in resposta.text
    assert TEST_CLIENT_ID not in resposta.text
    assert app.state.google_drive_oauth.client_secret == TEST_CLIENT_SECRET
    assert google_drive_accounts.carregar_cliente_oauth_local(perfil_path) == (
        TEST_CLIENT_ID,
        TEST_CLIENT_SECRET,
    )
    assert not (tmp_path / ".env").exists()
    assert app.state.google_drive_vault.estado()["contas"] == []

    monkeypatch.delenv("JARVIS_GOOGLE_OAUTH_CLIENT_ID")
    monkeypatch.delenv("JARVIS_GOOGLE_OAUTH_CLIENT_SECRET")
    monkeypatch.delenv("JARVIS_GOOGLE_OAUTH_REDIRECT_URI")
    reiniciado = create_app(registry=build_registry(tmp_path / "files-after-restart"))
    assert reiniciado.state.google_drive_oauth.client_id == TEST_CLIENT_ID
    assert reiniciado.state.google_drive_oauth.client_secret == TEST_CLIENT_SECRET


def test_importar_json_oauth_recusa_callback_diferente_sem_gravar(tmp_path: Path, monkeypatch):
    app, client = make_client(tmp_path, monkeypatch)
    conteudo = _oauth_web_json(redirect_uri="https://attacker.example/callback")

    resposta = client.post(
        "/api/drive/oauth/configure",
        files={"arquivo": ("client_secret_local.json", conteudo, "application/json")},
    )

    assert resposta.status_code == 400
    assert "callback local" in resposta.json()["error"]["message"]
    assert TEST_CLIENT_SECRET not in resposta.text
    assert not (tmp_path / "perfil-local" / "google-drive-oauth.json").exists()
    assert app.state.google_drive_oauth.client_id == "test-client-id"


def test_importar_json_oauth_recusa_cliente_remoto(tmp_path: Path, monkeypatch):
    app, _ = make_client(tmp_path, monkeypatch)
    cliente = TestClient(app, client=("192.0.2.1", 1234))

    resposta = cliente.post(
        "/api/drive/oauth/configure",
        files={"arquivo": ("client_secret_local.json", _oauth_web_json(), "application/json")},
    )

    assert resposta.status_code == 403
    assert not (tmp_path / "perfil-local" / "google-drive-oauth.json").exists()


def test_drive_oauth_state_e_vault_sao_local_e_nao_expoem_segredos(tmp_path: Path, monkeypatch):
    app, client = make_client(tmp_path, monkeypatch)

    estado = client.get("/api/drive/state")
    assert estado.status_code == 200
    assert estado.json()["oauth_configurado"] is True
    assert estado.json()["cofre"]["contas"] == []

    criado = client.post("/api/drive/vault/create", json={"senha": "senha local de teste bem grande"})
    assert criado.status_code == 200
    assert criado.json()["cofre"]["desbloqueado"] is True

    inicio = client.post("/api/drive/oauth/start", json={"rotulo": "pessoal"})
    assert inicio.status_code == 200
    assert "test-client-secret" not in inicio.text
    assert "drive.metadata.readonly" in inicio.json()["url"]
    conta_adicional = client.post("/api/drive/oauth/start", json={"rotulo": "conta_20"})
    assert conta_adicional.status_code == 200
    invalida = client.post("/api/drive/oauth/start", json={"rotulo": "conta_21"})
    assert invalida.status_code == 409

    origem_estranha = client.post(
        "/api/drive/oauth/start",
        json={"rotulo": "jarvis_memoria"},
        headers={"Origin": "https://evil.example"},
    )
    assert origem_estranha.status_code == 403
    assert app.state.google_drive_vault.estado()["contas"] == []


def test_callback_oauth_so_local_e_codigo_nao_volta_na_url(tmp_path: Path, monkeypatch):
    app, client = make_client(tmp_path, monkeypatch)
    app.state.google_drive_oauth = FakeOAuth()

    externo = TestClient(app, client=("8.8.8.8", 1234)).post(
        "/api/drive/oauth/callback", data={"state": "valid-state", "code": "one-time-code"}
    )
    assert externo.status_code == 403

    resposta = client.post(
        "/api/drive/oauth/callback", data={"state": "valid-state", "code": "one-time-code"}
    )
    assert resposta.status_code == 303
    assert resposta.headers["location"].startswith("/configuracoes?drive-oauth=conectado")
    assert "one-time-code" not in resposta.headers["location"]
    assert "test-client-secret" not in resposta.text

    cancelado = client.post(
        "/api/drive/oauth/callback", data={"state": "cancel-state", "error": "access_denied"}
    )
    assert cancelado.status_code == 303
    assert app.state.google_drive_oauth.canceled == ["cancel-state"]


def test_inventario_api_e_somente_leitura_e_nao_devolve_token(tmp_path: Path, monkeypatch):
    app, client = make_client(tmp_path, monkeypatch)
    app.state.google_drive_oauth = FakeOAuth()
    itens = [
        {"id": "1", "name": "foto.jpg", "mimeType": "image/jpeg", "createdTime": "2026-01-02T00:00:00Z", "size": "8", "md5Checksum": "a" * 32},
        {"id": "2", "name": "foto-copia.jpg", "mimeType": "image/jpeg", "createdTime": "2026-01-03T00:00:00Z", "size": "8", "md5Checksum": "a" * 32},
    ]
    monkeypatch.setattr(google_drive_accounts, "inventariar_metadados", lambda token, **_: {"arquivos": itens, "quantidade": 2, "truncado": False, "busca_incompleta": False, "somente_metadados": True})

    resposta = client.get("/api/drive/accounts/11111111-1111-4111-8111-111111111111/inventory")

    assert resposta.status_code == 200
    resultado = resposta.json()
    assert resultado["inventario"]["quantidade"] == 2
    assert resultado["organizacao"]["destinos"] == {"Imagens/2026/01": 2}
    assert resultado["duplicados"]["quantidade_grupos"] == 1
    assert resultado["executado"] is False
    assert "access-token-never-returned" not in resposta.text
    assert "nenhum arquivo" not in resposta.text.lower()


def test_drive_inventory_recusa_origem_remota(tmp_path: Path, monkeypatch):
    app, _ = make_client(tmp_path, monkeypatch)
    app.state.google_drive_oauth = FakeOAuth()
    cliente = TestClient(app, client=("192.0.2.1", 1234))

    resposta = cliente.get("/api/drive/accounts/11111111-1111-4111-8111-111111111111/inventory")

    assert resposta.status_code == 403
