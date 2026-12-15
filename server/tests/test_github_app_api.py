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


SHA_BASE = "a" * 40
SHA_TREE = "b" * 40
SHA_README = "c" * 40
SHA_NEW_BLOB = "d" * 40
SHA_NEW_TREE = "e" * 40
SHA_NEW_COMMIT = "f" * 40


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
                "permissions": {"metadata": "read", "secrets": "write", "contents": "write", "pull_requests": "write", "workflows": "write"},
            })
        if "/app/installations?" in url:
            return FakeResponse(200, [{
                "id": 77,
                "account": {"login": "vitor120956-max", "type": "User"},
                "repository_selection": "all",
                "permissions": {"metadata": "read", "secrets": "write", "contents": "write", "pull_requests": "write", "workflows": "write"},
            }])
        if url.endswith("/app/installations/77/access_tokens"):
            assert json_body in (
                {"permissions": github_actions.TOKEN_CONTENTS_READ},
                {"permissions": github_actions.TOKEN_SECRETS_READ},
                {"permissions": github_actions.TOKEN_SECRETS_WRITE},
                {"permissions": github_actions.TOKEN_PR_WRITE},
                {"permissions": {**github_actions.TOKEN_PR_WRITE, "workflows": "write"}},
            )
            return FakeResponse(201, {"token": "temporary-token-test", "expires_at": expira})
        if "/installation/repositories?" in url:
            assert headers["Authorization"] == "Bearer temporary-token-test"
            return FakeResponse(200, {"repositories": [{
                "full_name": "vitor120956-max/Victor-Alexandre-",
                "private": False,
                "default_branch": "main",
            }]})
        if "/branches?" in url:
            return FakeResponse(200, [{"name": "main", "commit": {"sha": SHA_BASE}}])
        if url.endswith(f"/git/commits/{SHA_BASE}"):
            return FakeResponse(200, {"tree": {"sha": SHA_TREE}})
        if url.endswith(f"/git/trees/{SHA_TREE}?recursive=1"):
            return FakeResponse(200, {"truncated": False, "tree": [
                {"path": "README.md", "type": "blob", "mode": "100644", "size": 9, "sha": SHA_README},
                {"path": ".github/workflows/ci.yml", "type": "blob", "mode": "100644", "size": 9, "sha": "1" * 40},
                {"path": ".env.production", "type": "blob", "mode": "100644", "size": 24, "sha": "2" * 40},
            ]})
        if url.endswith("/contents/README.md?ref=main"):
            conteudo = b"# JARVIS\n"
            return FakeResponse(200, {
                "type": "file", "size": len(conteudo), "encoding": "base64",
                "content": base64.b64encode(conteudo).decode("ascii"), "sha": SHA_README,
            })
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
        if url.endswith("/git/blobs") and metodo == "POST":
            return FakeResponse(201, {"sha": SHA_NEW_BLOB})
        if url.endswith("/git/trees") and metodo == "POST":
            assert json_body["base_tree"] == SHA_TREE
            return FakeResponse(201, {"sha": SHA_NEW_TREE})
        if url.endswith("/git/commits") and metodo == "POST":
            assert json_body["parents"] == [SHA_BASE]
            return FakeResponse(201, {"sha": SHA_NEW_COMMIT})
        if url.endswith("/git/ref/heads/main") and metodo == "GET":
            return FakeResponse(200, {"object": {"sha": SHA_BASE}})
        if url.endswith("/git/refs") and metodo == "POST":
            return FakeResponse(201, {"ref": json_body["ref"]})
        if url.endswith("/pulls") and metodo == "POST":
            assert json_body["draft"] is True
            return FakeResponse(201, {
                "number": 91,
                "html_url": "https://github.com/vitor120956-max/Victor-Alexandre-/pull/91",
                "draft": True,
            })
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
    assert any(
        url.endswith("/access_tokens") and meta["json_body"] == {"permissions": {"secrets": "read"}}
        for _, url, meta in chamadas
    )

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


def test_leitura_de_branches_arquivos_e_codigo_e_restrita_a_instalacao(
    client: TestClient,
    chave_pem: str,
    monkeypatch: pytest.MonkeyPatch,
):
    requester, chamadas, _ = fake_github(PrivateKey.generate())
    monkeypatch.setattr(github_actions, "_request_httpx", requester)
    abrir_cofre(client, chave_pem)

    branches = client.get("/api/github/branches", params={
        "installation_id": 77,
        "repo": "vitor120956-max/Victor-Alexandre-",
    })
    assert branches.status_code == 200, branches.text
    assert branches.json()["branches"] == [{"nome": "main", "sha": SHA_BASE}]

    arquivos = client.get("/api/github/files", params={
        "installation_id": 77,
        "repo": "vitor120956-max/Victor-Alexandre-",
        "branch": "main",
    })
    assert arquivos.status_code == 200, arquivos.text
    caminhos = [item["caminho"] for item in arquivos.json()["arquivos"]]
    assert "README.md" in caminhos
    assert ".github/workflows/ci.yml" in caminhos
    assert ".env.production" not in caminhos

    leitura = client.get("/api/github/file", params={
        "installation_id": 77,
        "repo": "vitor120956-max/Victor-Alexandre-",
        "branch": "main",
        "caminho": "README.md",
    })
    assert leitura.status_code == 200, leitura.text
    assert leitura.json()["arquivo"]["conteudo"] == "# JARVIS\n"
    assert leitura.json()["arquivo"]["sha"] == SHA_README

    caminho_credencial = client.get("/api/github/file", params={
        "installation_id": 77,
        "repo": "vitor120956-max/Victor-Alexandre-",
        "branch": "main",
        "caminho": ".env.production",
    })
    assert caminho_credencial.status_code == 400
    fora_da_instalacao = client.get("/api/github/files", params={
        "installation_id": 77,
        "repo": "outra-conta/repo",
        "branch": "main",
    })
    assert fora_da_instalacao.status_code == 403
    assert not any("/contents/.env.production" in url for _, url, _ in chamadas)


def test_proposta_de_pr_nao_escreve_ate_confirmacao_individual(
    client: TestClient,
    chave_pem: str,
    monkeypatch: pytest.MonkeyPatch,
):
    requester, chamadas, _ = fake_github(PrivateKey.generate())
    monkeypatch.setattr(github_actions, "_request_httpx", requester)
    abrir_cofre(client, chave_pem)
    payload = {
        "installation_id": 77,
        "repo": "vitor120956-max/Victor-Alexandre-",
        "branch_base": "main",
        "titulo": "Atualiza código e workflow",
        "corpo": "Mudança revisada localmente.",
        "arquivos": [
            {"caminho": "README.md", "conteudo": "# JARVIS atualizado\n", "sha_esperado": SHA_README},
            {"caminho": "src/novo.py", "conteudo": "print('novo')\n"},
            {"caminho": ".github/workflows/ci.yml", "conteudo": "name: CI revisado\n", "sha_esperado": "1" * 40},
        ],
    }
    preparado = client.post("/api/github/pulls/prepare", json=payload)
    assert preparado.status_code == 200, preparado.text
    json_preparado = preparado.json()
    assert json_preparado["confirmacao_necessaria"] is True
    assert json_preparado["rascunho"] is True
    assert json_preparado["branch_nova"].startswith("jarvis/pr-")
    assert [(item["caminho"], item["acao"]) for item in json_preparado["arquivos"]] == [
        ("README.md", "atualizar"), ("src/novo.py", "criar"), (".github/workflows/ci.yml", "atualizar"),
    ]
    assert payload["arquivos"][0]["conteudo"] not in preparado.text
    assert not any(metodo == "POST" and ("/git/blobs" in url or url.endswith("/pulls")) for metodo, url, _ in chamadas)

    pendente = json_preparado["operacao_id"]
    cancelamento_cruzado = client.post("/api/github/secrets/cancel", json={"operacao_id": pendente})
    assert cancelamento_cruzado.status_code == 200
    assert cancelamento_cruzado.json()["cancelada"] is False
    assert pendente in client.app.state.github_pending
    confirmacao_cruzada = client.post("/api/github/secrets/confirm", json={
        "operacao_id": pendente,
        "confirmacao": "CONFIRMAR",
    })
    assert confirmacao_cruzada.status_code == 409
    assert pendente in client.app.state.github_pending

    cancelado = client.post("/api/github/pulls/cancel", json={"operacao_id": pendente})
    assert cancelado.status_code == 200 and cancelado.json()["cancelada"] is True
    assert pendente not in client.app.state.github_pending
    assert not any(metodo == "POST" and ("/git/blobs" in url or url.endswith("/pulls")) for metodo, url, _ in chamadas)


def test_confirmacao_de_pr_cria_somente_branch_nova_commit_e_pr_draft(
    client: TestClient,
    chave_pem: str,
    monkeypatch: pytest.MonkeyPatch,
):
    requester, chamadas, _ = fake_github(PrivateKey.generate())
    monkeypatch.setattr(github_actions, "_request_httpx", requester)
    abrir_cofre(client, chave_pem)
    preparado = client.post("/api/github/pulls/prepare", json={
        "installation_id": 77,
        "repo": "vitor120956-max/Victor-Alexandre-",
        "branch_base": "main",
        "titulo": "Atualiza README",
        "corpo": "Revisar este rascunho.",
        "arquivos": [
            {
                "caminho": "README.md",
                "conteudo": "# JARVIS atualizado\n",
                "sha_esperado": SHA_README,
            },
            {
                "caminho": ".github/workflows/ci.yml",
                "conteudo": "name: CI atualizado\n",
                "sha_esperado": "1" * 40,
            },
        ],
    })
    assert preparado.status_code == 200, preparado.text
    operacao = preparado.json()["operacao_id"]
    antes = len(chamadas)
    confirmado = client.post("/api/github/pulls/confirm", json={
        "operacao_id": operacao,
        "confirmacao": "CONFIRMAR",
    })
    assert confirmado.status_code == 200, confirmado.text
    assert confirmado.json()["confirmada"] is True
    pr = confirmado.json()["pull_request"]
    assert pr["numero"] == 91 and pr["rascunho"] is True
    assert pr["url"].endswith("/pull/91")
    novas_chamadas = chamadas[antes:]
    assert any(metodo == "POST" and url.endswith("/git/blobs") for metodo, url, _ in novas_chamadas)
    assert any(metodo == "POST" and url.endswith("/git/trees") for metodo, url, _ in novas_chamadas)
    assert any(metodo == "POST" and url.endswith("/git/commits") for metodo, url, _ in novas_chamadas)
    assert any(metodo == "POST" and url.endswith("/git/refs") for metodo, url, _ in novas_chamadas)
    assert any(metodo == "POST" and url.endswith("/pulls") for metodo, url, _ in novas_chamadas)
    assert not any(metodo == "PUT" for metodo, _, _ in novas_chamadas)
    assert not any("git/refs/heads/main" in url for _, url, _ in novas_chamadas)
    escopos = [meta["json_body"]["permissions"] for metodo, url, meta in novas_chamadas if url.endswith("/access_tokens")]
    assert {"contents": "write", "pull_requests": "write", "workflows": "write"} in escopos
    repetida = client.post("/api/github/pulls/confirm", json={
        "operacao_id": operacao,
        "confirmacao": "CONFIRMAR",
    })
    assert repetida.status_code == 409


def test_proposta_recusa_versao_de_arquivo_desatualizada_sem_criar_operacao(
    client: TestClient,
    chave_pem: str,
    monkeypatch: pytest.MonkeyPatch,
):
    requester, chamadas, _ = fake_github(PrivateKey.generate())
    monkeypatch.setattr(github_actions, "_request_httpx", requester)
    abrir_cofre(client, chave_pem)
    resposta = client.post("/api/github/pulls/prepare", json={
        "installation_id": 77,
        "repo": "vitor120956-max/Victor-Alexandre-",
        "branch_base": "main",
        "titulo": "Atualiza README",
        "arquivos": [{"caminho": "README.md", "conteudo": "texto", "sha_esperado": "0" * 40}],
    })
    assert resposta.status_code == 400
    assert "mudou desde a leitura" in resposta.text
    assert not client.app.state.github_pending
    assert not any(metodo == "POST" and ("/git/blobs" in url or url.endswith("/pulls")) for metodo, url, _ in chamadas)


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
                "permissions": {"metadata": "read", "secrets": "write", "contents": "write", "pull_requests": "write", "workflows": "write"},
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
                "permissions": {"metadata": "read", "secrets": "write", "contents": "write", "pull_requests": "write", "workflows": "write"},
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
