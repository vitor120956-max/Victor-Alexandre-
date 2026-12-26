from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from server.app import create_app
from server.autenticacao_instalacao import token_instalacao
from server.skill_registry import build_registry

ROOT = Path(__file__).resolve().parents[2]


def _client(tmp_path: Path, monkeypatch) -> tuple[TestClient, str]:  # type: ignore[no-untyped-def]
    arquivo = tmp_path / "installation-token.txt"
    monkeypatch.setenv("JARVIS_REQUIRE_INSTALL_TOKEN", "1")
    monkeypatch.setenv("JARVIS_INSTALL_TOKEN_FILE", str(arquivo))
    monkeypatch.setenv("JARVIS_ANDROID_APP", "1")  # não imprimir o segredo durante o teste
    monkeypatch.setenv("JARVIS_HOST_TOKEN_SILENCIOSO", "1")
    segredo = token_instalacao()
    app = create_app(registry=build_registry(tmp_path / "files"), agente_root=tmp_path)
    return TestClient(app), segredo


def test_backends_protegem_dados_acao_e_openapi_sem_confiar_no_loopback(tmp_path, monkeypatch):
    client, _segredo = _client(tmp_path, monkeypatch)
    with client:
        for caminho in ("/api/health", "/api/skills", "/api/agente/painel", "/openapi.json", "/docs"):
            resposta = client.get(caminho)
            assert resposta.status_code == 401, caminho
            assert resposta.json()["error"]["code"] == "INSTALL_AUTH_REQUIRED"
        assert client.post("/api/skills/files.write/execute", json={"parameters": {}}).status_code == 401
        assert client.delete("/api/agente/apelidos").status_code == 401
        # A tela estática pode carregar; status e login são os únicos caminhos
        # da API isentos para o gate conseguir autenticar a instalação.
        estado = client.get("/api/auth/status")
        assert estado.status_code == 200
        assert estado.json() == {"ok": True, "required": True, "authenticated": False}
        autenticado_nativo = client.get(
            "/api/auth/status",
            headers={"X-Jarvis-Installation-Token": _segredo},
        )
        assert autenticado_nativo.status_code == 200
        assert autenticado_nativo.json() == {"ok": True, "required": True, "authenticated": True}


def test_segredo_valido_autentica_bearer_e_cookie_httponly(tmp_path, monkeypatch):
    client, segredo = _client(tmp_path, monkeypatch)
    with client:
        resposta = client.get("/api/health", headers={"Authorization": f"Bearer {segredo}"})
        assert resposta.status_code == 200
        assert client.get("/api/health", headers={"X-Jarvis-Installation-Token": segredo}).status_code == 200

        login = client.post("/api/auth/login", json={"token": segredo}, headers={"Origin": "http://testserver"})
        assert login.status_code == 200
        assert login.json()["authenticated"] is True
        cookie = login.headers["set-cookie"].lower()
        assert "httponly" in cookie and "samesite=strict" in cookie and "max-age=43200" in cookie
        assert client.get("/api/health").status_code == 200


def test_segredo_incorreto_nao_emite_cookie_e_tem_limite_de_tentativas(tmp_path, monkeypatch):
    client, _segredo = _client(tmp_path, monkeypatch)
    with client:
        for _ in range(5):
            resposta = client.post(
                "/api/auth/login", json={"token": "nao-e-o-segredo"},
                headers={"Origin": "http://testserver"},
            )
            assert resposta.status_code == 401
            assert "set-cookie" not in resposta.headers
        limitado = client.post(
            "/api/auth/login", json={"token": "outra-tentativa"},
            headers={"Origin": "http://testserver"},
        )
        assert limitado.status_code == 429


def test_launchers_moveis_exigem_segredo_e_nao_autocompletam_token_de_host():
    termux = (ROOT / "scripts/termux-start.sh").read_text(encoding="utf-8")
    android = (ROOT / "android/app/src/main/python/jarvis_android.py").read_text(encoding="utf-8")
    for launcher in (termux, android):
        assert 'JARVIS_REQUIRE_INSTALL_TOKEN"] = "1"' in launcher or "JARVIS_REQUIRE_INSTALL_TOKEN=1" in launcher
        assert 'JARVIS_HOST_EXIGIR_TOKEN_LOCAL"] = "1"' in launcher or "JARVIS_HOST_EXIGIR_TOKEN_LOCAL=1" in launcher
    assert "JARVIS_TERMUX=1" in termux
    assert "JARVIS_TERMUX_OPEN_URL" in termux


def test_segundo_lancamento_reusa_segredo_e_dev_nao_exige_token(tmp_path, monkeypatch):
    arquivo = tmp_path / "installation-token.txt"
    monkeypatch.setenv("JARVIS_INSTALL_TOKEN_FILE", str(arquivo))
    monkeypatch.setenv("JARVIS_REQUIRE_INSTALL_TOKEN", "1")
    primeiro = token_instalacao()
    assert token_instalacao() == primeiro

    monkeypatch.setenv("JARVIS_REQUIRE_INSTALL_TOKEN", "0")
    app = create_app(registry=build_registry(tmp_path / "dev-files"), agente_root=tmp_path)
    with TestClient(app) as client:
        assert client.get("/api/health").status_code == 200
        assert client.get("/api/auth/status").json()["required"] is False
