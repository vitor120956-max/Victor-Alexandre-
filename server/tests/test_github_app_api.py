"""Rotas locais da GitHub App: cofre, leitura e confirmação obrigatória."""
from __future__ import annotations

import base64
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi.testclient import TestClient
from nacl.public import PrivateKey, SealedBox

from server import github_actions
from server.app import create_app
from server.skill_registry import build_registry


class FakeResponse:
    def __init__(self, status_code: int, data: Any = None):
        self.status_code = status_code
        self.data = data
        self.content = b"" if status_code == 204 else json.dumps(data or {}).encode("utf-8")
        self.headers: dict[str, str] = {}

    def json(self):
        return self.data


@pytest.fixture()
def chave_pem() -> str:
    chave = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    return chave.private_bytes(
        serialization.Encoding.PEM,
        serialization.PrivateFormat.PKCS8,
        serialization.NoEncryption(),
    ).decode("ascii")


@pytest.fixture()
def client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("JARVIS_DADOS", str(tmp_path / "dados"))
    monkeypatch.setenv("JARVIS_HOST_TOKEN_SILENCIOSO", "1")
    app = create_app(registry=build_registry(tmp_path / "files"))
    with TestClient(app) as test_client:
        yield test_client


def abrir_cofre(client: TestClient, chave_pem: str) -> None:
    resposta = client.post("/api/github/vault/create", json={
        "senha": "uma senha local forte 2026",
        "app_id": "12345",
        "private_key_pem": chave_pem,
    })
    assert resposta.status_code == 200, resposta.text
    assert "private_key_pem" not in resposta.text
    assert chave_pem not in resposta.text
    assert "uma senha local forte" not in resposta.text


def fake_github(private_key: PrivateKey):
    chamadas: list[tuple[str, str, dict[str, Any]]] = []
    expira = (datetime.now(timezone.utc) + timedelta(hours=1)).isoformat()
    segredo = "android-keystore-password-only-test"

    def requester(metodo: str, url: str, *, headers: dict[str, str], json_body: dict[str, Any] | None = None):
        chamadas.append((metodo, url, {"headers": headers, "json_body": json_body}))
        assert segredo not in json.dumps({"headers": headers, "json_body": json_body})
        if url.endswith("/app"):
            return FakeResponse(200, {
                "name": "JARVIS Secrets",
                "slug": "jarvis-secrets",
                "owner": {"login": "vitor120956-max"},
                "permissions": {"metadata": "read", "secrets": "write"},
            })
        if "/app/installations?" in url:
            return FakeResponse(200, [{
                "id": 77,
                "account": {"login": "vitor120956-max", "type": "User"},
                "repository_selection": "all",
                "permissions": {"metadata": "read", "secrets": "write"},
            }])
        if url.endswith("/app/installations/77/access_tokens"):
            assert json_body == {"permissions": {"secrets": "write"}}
            return FakeResponse(201, {"token": "temporary-token-test", "expires_at": expira})
        if "/installation/repositories?" in url:
            assert headers["Authorization"] == "Bearer temporary-token-test"
            return FakeResponse(200, {"repositories": [{
                "full_name": "vitor120956-max/Victor-Alexandre-",
                "private": False,
                "default_branch": "main",
            }]})
        if url.endswith("/actions/secrets?per_page=100&page=1"):
            return FakeResponse(200, {"secrets": [{"name": "ANDROID_KEYSTORE_PASSWORD", "updated_at": "2026-12-11T00:00:00Z"}]})
        if url.endswith("/actions/secrets/public-key"):
            return FakeResponse(200, {
                "key_id": "key-id-test",
                "key": base64.b64encode(bytes(private_key.public_key)).decode("ascii"),
            })
        if url.endswith("/actions/secrets/ANDROID_KEYSTORE_PASSWORD") and metodo == "PUT":
            return FakeResponse(201, {})
        if url.endswith("/actions/secrets/ANDROID_KEYSTORE_PASSWORD") and metodo == "DELETE":
            return FakeResponse(204, {})
        raise AssertionError(f"Unexpected GitHub API request {metodo} {url}")

    return requester, chamadas, segredo


def test_estado_da_api_e_restrito_ao_dono_e_nao_expõe_segredos(client: TestClient, chave_pem: str):
    estado = client.get("/api/github/state")
    assert estado.status_code == 200
    assert estado.json()["cofre"] == {
        "existe": False,
        "desbloqueado": False,
        "app_id": "",
        "criptografado": True,
    }
    criado = client.post("/api/github/vault/create", json={
        "senha": "uma senha local forte 2026", "app_id": "12345", "private_key_pem": chave_pem,
    })
    assert criado.status_code == 200
    assert criado.json()["cofre"]["desbloqueado"] is True
    assert criado.json()["cofre"]["app_id"] == "12345"
    assert chave_pem not in criado.text
    bloqueado = client.post("/api/github/vault/lock")
    assert bloqueado.status_code == 200 and blocked_state(bloqueado.json())


def blocked_state(payload: dict[str, Any]) -> bool:
    return payload["cofre"]["desbloqueado"] is False


def test_github_app_confirma_instalacao_e_altera_secret_somente_apos_confirmacao(
    client: TestClient,
    chave_pem: str,
    monkeypatch: pytest.MonkeyPatch,
):
    sealed_key = PrivateKey.generate()
    requester, chamadas, valor = fake_github(sealed_key)
    monkeypatch.setattr(github_actions, "_request_httpx", requester)
    abrir_cofre(client, chave_pem)

    testado = client.post("/api/github/app/test")
    assert testado.status_code == 200, testado.text
    assert testado.json()["app"]["permissao_secrets"] == "write"
    assert testado.json()["instalacoes"][0]["repositorios"] == "all"
    assert "temporary-token-test" not in testado.text

    selecionados = client.get("/api/github/repositories?installation_id=77")
    assert selecionados.status_code == 200
    assert selecionados.json()["repositorios"][0]["repositorio"] == "vitor120956-max/Victor-Alexandre-"

    lista = client.get("/api/github/secrets", params={
        "installation_id": 77,
        "repo": "vitor120956-max/Victor-Alexandre-",
    })
    assert lista.status_code == 200
    assert lista.json()["secrets"] == [{"nome": "ANDROID_KEYSTORE_PASSWORD", "atualizado_em": "2026-12-11T00:00:00Z"}]

    preparado = client.post("/api/github/secrets/prepare", json={
        "installation_id": 77,
        "repo": "vitor120956-max/Victor-Alexandre-",
        "nome": "ANDROID_KEYSTORE_PASSWORD",
        "valor": valor,
    })
    assert preparado.status_code == 200, preparado.text
    operacao = preparado.json()["operacao_id"]
    assert valor not in preparado.text
    assert not any(metodo == "PUT" for metodo, _, _ in chamadas)

    confirmado = client.post("/api/github/secrets/confirm", json={
        "operacao_id": operacao,
        "confirmacao": "CONFIRMAR",
    })
    assert confirmado.status_code == 200, confirmado.text
    assert confirmado.json()["confirmada"] is True
    assert valor not in confirmado.text
    assert len([1 for metodo, _, _ in chamadas if metodo == "PUT"]) == 1
    body_put = next(meta["json_body"] for metodo, url, meta in chamadas if metodo == "PUT" and url.endswith("/ANDROID_KEYSTORE_PASSWORD"))
    claro = SealedBox(sealed_key).decrypt(base64.b64decode(body_put["encrypted_value"]))
    assert claro.decode("utf-8") == valor

    repetido = client.post("/api/github/secrets/confirm", json={
        "operacao_id": operacao,
        "confirmacao": "CONFIRMAR",
    })
    assert repetido.status_code == 409
    assert len([1 for metodo, _, _ in chamadas if metodo == "PUT"]) == 1


def test_desbloqueio_do_cofre_respeita_rate_limit(client: TestClient):
    class RateLimitadorDeTeste:
        def allow(self, key: str, limite: int, janela: int = 60) -> bool:
            return ":github:" not in key

    client.app.state.rate_limiter = RateLimitadorDeTeste()
    resposta = client.post("/api/github/vault/unlock", json={"senha": "senha local suficientemente longa"})
    assert resposta.status_code == 429
    assert resposta.json()["error"]["code"] == "GITHUB_RATE_LIMIT"


def test_erro_de_validacao_nao_devolve_senha_ou_payload_recebido(client: TestClient):
    marcador = "nao-ecoar-este-valor-sensivel"
    resposta = client.post("/api/github/vault/unlock", json={"senha": {"campo": marcador}})
    assert resposta.status_code == 422
    assert marcador not in resposta.text
    assert resposta.json()["error"]["code"] == "GITHUB_INVALID_REQUEST"


def test_github_app_recusa_uma_dona_de_conta_diferente(client: TestClient, chave_pem: str, monkeypatch: pytest.MonkeyPatch):
    sealed_key = PrivateKey.generate()
    requester, chamadas, _ = fake_github(sealed_key)

    def app_de_outra_conta(metodo, url, **kwargs):
        if url.endswith("/app"):
            return FakeResponse(200, {
                "name": "JARVIS Secrets",
                "owner": {"login": "outra-conta"},
                "permissions": {"metadata": "read", "secrets": "write"},
            })
        return requester(metodo, url, **kwargs)

    monkeypatch.setattr(github_actions, "_request_httpx", app_de_outra_conta)
    abrir_cofre(client, chave_pem)
    resposta = client.post("/api/github/app/test")
    assert resposta.status_code == 403
    assert "vitor120956-max" in resposta.text
    assert not any("/app/installations?" in url for _, url, _ in chamadas)


def test_instalacoes_de_outras_contas_nao_podem_ser_selecionadas(client: TestClient, chave_pem: str, monkeypatch: pytest.MonkeyPatch):
    sealed_key = PrivateKey.generate()
    requester, chamadas, _ = fake_github(sealed_key)

    def instalacao_de_outra_conta(metodo, url, **kwargs):
        if "/app/installations?" in url:
            return FakeResponse(200, [{
                "id": 88,
                "account": {"login": "outra-conta", "type": "User"},
                "repository_selection": "all",
                "permissions": {"metadata": "read", "secrets": "write"},
            }])
        return requester(metodo, url, **kwargs)

    monkeypatch.setattr(github_actions, "_request_httpx", instalacao_de_outra_conta)
    abrir_cofre(client, chave_pem)
    app_test = client.post("/api/github/app/test")
    assert app_test.status_code == 200
    assert app_test.json()["instalacoes"] == []

    repositorios = client.get("/api/github/repositories?installation_id=88")
    assert repositorios.status_code == 403
    assert not any(url.endswith("/app/installations/88/access_tokens") for _, url, _ in chamadas)


def test_secrets_de_assinatura_android_sao_bloqueados_em_outros_repos(client: TestClient, chave_pem: str):
    abrir_cofre(client, chave_pem)
    resposta = client.post("/api/github/secrets/prepare", json={
        "installation_id": 77,
        "repo": "outra-conta/outro-repo",
        "nome": "ANDROID_KEYSTORE_BASE64",
        "valor": "nao-e-uma-keystore-real",
    })
    assert resposta.status_code == 403
    assert "vitor120956-max/Victor-Alexandre-" in resposta.text


def test_bloquear_cofre_descarta_operacao_secreta_pendente(client: TestClient, chave_pem: str):
    abrir_cofre(client, chave_pem)
    preparado = client.post("/api/github/secrets/prepare", json={
        "installation_id": 77,
        "repo": "vitor120956-max/Victor-Alexandre-",
        "nome": "ANDROID_KEYSTORE_PASSWORD",
        "valor": "valor-de-teste-que-nao-deve-ser-aplicado",
    })
    assert preparado.status_code == 200
    operacao = preparado.json()["operacao_id"]
    assert client.post("/api/github/vault/lock").status_code == 200
    confirmou = client.post("/api/github/secrets/confirm", json={
        "operacao_id": operacao,
        "confirmacao": "CONFIRMAR",
    })
    assert confirmou.status_code == 409


def test_valor_pendente_e_descartado_automaticamente_apos_dois_minutos(
    client: TestClient,
    chave_pem: str,
    monkeypatch: pytest.MonkeyPatch,
):
    import server.app as app_module

    timers = []

    class FakeTimer:
        def __init__(self, intervalo, funcao, args=()):
            self.intervalo = intervalo
            self.funcao = funcao
            self.args = args
            self.iniciado = False
            self.cancelado = False
            timers.append(self)

        def start(self):
            self.iniciado = True

        def cancel(self):
            self.cancelado = True

        def disparar(self):
            self.funcao(*self.args)

    monkeypatch.setattr(app_module.threading, "Timer", FakeTimer)
    abrir_cofre(client, chave_pem)
    marcador = "valor-pendente-expirado-automaticamente"
    preparada = client.post("/api/github/secrets/prepare", json={
        "installation_id": 77,
        "repo": "vitor120956-max/Victor-Alexandre-",
        "nome": "ANDROID_KEYSTORE_PASSWORD",
        "valor": marcador,
    })
    assert preparada.status_code == 200
    operacao = preparada.json()["operacao_id"]
    assert len(timers) == 1 and timers[0].intervalo == 120 and timers[0].iniciado
    assert client.app.state.github_pending[operacao]["valor"] == marcador

    timers[0].disparar()
    assert operacao not in client.app.state.github_pending
    assert not client.app.state.github_pending_timers
    assert timers[0].cancelado
    assert marcador not in repr(client.app.state.github_pending)
    expirou = client.post("/api/github/secrets/confirm", json={
        "operacao_id": operacao,
        "confirmacao": "CONFIRMAR",
    })
    assert expirou.status_code == 409


def test_remocao_de_secret_tambem_exige_confirmacao(client: TestClient, chave_pem: str, monkeypatch: pytest.MonkeyPatch):
    sealed_key = PrivateKey.generate()
    requester, chamadas, _ = fake_github(sealed_key)
    monkeypatch.setattr(github_actions, "_request_httpx", requester)
    abrir_cofre(client, chave_pem)
    preparada = client.post("/api/github/secrets/delete/prepare", json={
        "installation_id": 77,
        "repo": "vitor120956-max/Victor-Alexandre-",
        "nome": "ANDROID_KEYSTORE_PASSWORD",
    })
    assert preparada.status_code == 200
    operacao = preparada.json()["operacao_id"]
    assert not any(metodo == "DELETE" for metodo, _, _ in chamadas)
    apagada = client.post("/api/github/secrets/confirm", json={
        "operacao_id": operacao,
        "confirmacao": "CONFIRMAR",
    })
    assert apagada.status_code == 200, apagada.text
    assert apagada.json()["resultado"]["apagado"] is True
    assert len([1 for metodo, _, _ in chamadas if metodo == "DELETE"]) == 1


def test_backup_local_e_restauracao_exigem_cifra_e_confirmacao(client: TestClient, chave_pem: str):
    abrir_cofre(client, chave_pem)
    backup = client.get("/api/github/backup")
    assert backup.status_code == 200
    assert backup.headers["content-disposition"].endswith('filename="jarvis-github-vault.enc"')
    assert chave_pem.encode() not in backup.content
    assert b"12345" not in backup.content

    confirmado = client.post("/api/github/backup/restore", data={
        "senha": "uma senha local forte 2026",
        "confirmacao": "RESTAURAR",
    }, files={"arquivo": ("backup.enc", backup.content, "application/octet-stream")})
    assert confirmado.status_code == 200, confirmado.text
    assert confirmado.json()["restaurado"] is True

    recusado = client.post("/api/github/backup/restore", data={
        "senha": "uma senha local forte 2026",
        "confirmacao": "nao",
    }, files={"arquivo": ("backup.enc", backup.content, "application/octet-stream")})
    assert recusado.status_code == 400
