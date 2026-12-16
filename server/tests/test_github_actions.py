"""Testes da GitHub App e do cofre — sem rede nem credenciais reais."""
from __future__ import annotations

import base64
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import pytest
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding, rsa
from nacl.public import PrivateKey, SealedBox

from server import github_actions, github_vault


@pytest.fixture()
def pem() -> str:
    chave = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    return chave.private_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PrivateFormat.PKCS8,
        encryption_algorithm=serialization.NoEncryption(),
    ).decode("ascii")


class Response:
    def __init__(self, status_code: int, data: Any = None):
        self.status_code = status_code
        self._data = data
        self.content = b"" if status_code == 204 else json.dumps(data or {}).encode("utf-8")
        self.headers: dict[str, str] = {}

    def json(self):
        return self._data


def test_regras_de_nomes_e_repositorios():
    assert github_actions.validar_repositorio("vitor120956-max/Victor-Alexandre-") == "vitor120956-max/Victor-Alexandre-"
    assert github_actions.validar_nome_secret("android_keystore_password") == "ANDROID_KEYSTORE_PASSWORD"
    for repo in ("sem-barra", "a/b/c", "https://github.com/a/b", "a/../b", "a/..", ""):
        with pytest.raises(github_actions.GitHubActionsError):
            github_actions.validar_repositorio(repo)
    for name in ("GITHUB_TOKEN", "ACTIONS_ID", "1INVALID", "BAD-NAME", ""):
        with pytest.raises(github_actions.GitHubActionsError):
            github_actions.validar_nome_secret(name)


def test_validacao_de_branches_e_caminhos_de_codigo_recusa_travessia_e_credenciais():
    assert github_actions.validar_branch("feature/ajuste-api") == "feature/ajuste-api"
    assert github_actions.validar_caminho_arquivo("src/app.py") == "src/app.py"
    assert github_actions.validar_caminho_arquivo(".github/workflows/ci.yml") == ".github/workflows/ci.yml"
    assert github_actions.validar_caminho_arquivo(".env.example") == ".env.example"
    for branch in ("../main", "feature/..", "feature//x", ".hidden", "bad branch"):
        with pytest.raises(github_actions.GitHubActionsError):
            github_actions.validar_branch(branch)
    for path in (
        "/etc/passwd", "../secret.txt", "src/../.env", ".git/config", ".env", ".env.production",
        "id_rsa", "keys/private.pem", "secret.yaml", "key.properties", ".git-credentials", "file\\path.py",
    ):
        with pytest.raises(github_actions.GitHubActionsError):
            github_actions.validar_caminho_arquivo(path)


def test_arquivo_do_cofre_e_temporarios_ficam_fora_do_git():
    raiz = Path(__file__).resolve().parents[2]
    ignorados = (raiz / ".gitignore").read_text(encoding="utf-8")
    assert "github-app-vault.enc" in ignorados
    assert ".github-vault-*.tmp" in ignorados


def test_jwt_tem_issuer_e_assinatura_rsa(pem: str):
    clock = lambda: 1_800_000_000
    cliente = github_actions.GitHubAppClient("12345", pem, clock=clock)
    cabecalho, carga, assinatura = cliente._jwt().split(".")
    descodificar = lambda valor: base64.urlsafe_b64decode(valor + "=" * (-len(valor) % 4))
    assert json.loads(descodificar(cabecalho)) == {"alg": "RS256", "typ": "JWT"}
    claims = json.loads(descodificar(carga))
    assert claims == {"iat": 1_799_999_940, "exp": 1_800_000_540, "iss": "12345"}
    chave_publica = serialization.load_pem_private_key(pem.encode(), password=None).public_key()
    chave_publica.verify(
        descodificar(assinatura),
        f"{cabecalho}.{carga}".encode("ascii"),
        padding.PKCS1v15(),
        hashes.SHA256(),
    )


def test_verificar_exige_allowlist_de_automacao_e_secrets(pem: str):
    def requester(method, url, **kwargs):
        assert method == "GET" and url.endswith("/app")
        return Response(200, {"name": "JARVIS", "slug": "jarvis", "owner": {"login": "dono"}, "permissions": dict(github_actions.APP_PERMISSIONS)})

    assert github_actions.GitHubAppClient("123", pem, requester=requester).verificar() == {
        "app_id": "123",
        "nome": "JARVIS",
        "slug": "jarvis",
        "dono": "dono",
        "permissao_secrets": "write",
        "permissao_conteudo": "write",
        "permissao_pull_requests": "write",
        "permissao_workflows": "write",
    }

    def requester_com_excesso(method, url, **kwargs):
        return Response(200, {"permissions": {**github_actions.APP_PERMISSIONS, "administration": "write"}})

    with pytest.raises(github_actions.GitHubActionsError, match="remova permissões"):
        github_actions.GitHubAppClient("123", pem, requester=requester_com_excesso).verificar()

    for permissoes in (
        {"metadata": "none", "secrets": "write"},
        {"metadata": "read", "secrets": "read"},
        {"metadata": "write", "secrets": "write"},
    ):
        requester_permissoes = lambda method, url, **kwargs: Response(200, {"permissions": permissoes})
        with pytest.raises(github_actions.GitHubActionsError, match="precisa de Metadata"):
            github_actions.GitHubAppClient("123", pem, requester=requester_permissoes).verificar()


def test_tokens_de_instalacao_tem_escopo_minimo_e_cache_separado_por_permissao(pem: str):
    chamadas = []
    vencimento = (datetime.now(timezone.utc) + timedelta(hours=1)).isoformat()

    def requester(method, url, **kwargs):
        chamadas.append((method, url, kwargs))
        return Response(201, {"token": f"token-{len(chamadas)}-teste", "expires_at": vencimento})

    cliente = github_actions.GitHubAppClient("123", pem, requester=requester)
    leitura = cliente._token_instalacao(77, permissoes=github_actions.TOKEN_CONTENTS_READ)
    assert cliente._token_instalacao(77, permissoes=github_actions.TOKEN_CONTENTS_READ) == leitura
    token_secrets = cliente._token_instalacao(77, permissoes=github_actions.TOKEN_SECRETS_READ)
    assert leitura != token_secrets
    assert len(chamadas) == 2
    assert all(method == "POST" and url.endswith("/app/installations/77/access_tokens") for method, url, _ in chamadas)
    assert chamadas[0][2]["json_body"] == {"permissions": {"contents": "read"}}
    assert chamadas[1][2]["json_body"] == {"permissions": {"secrets": "read"}}
    assert all("token-temporario" not in json.dumps(kwargs) for _, _, kwargs in chamadas)


def test_definir_secret_cifra_com_chave_publica_do_github(pem: str):
    chave_na_mao_do_github = PrivateKey.generate()
    valor = "segredo-de-teste-com-acentuação"
    chamadas = []
    vencimento = (datetime.now(timezone.utc) + timedelta(hours=1)).isoformat()

    def requester(method, url, **kwargs):
        chamadas.append((method, url, kwargs))
        if url.endswith("/app/installations/9/access_tokens"):
            assert kwargs["json_body"] == {"permissions": github_actions.TOKEN_SECRETS_WRITE}
            return Response(201, {"token": "token-temporario", "expires_at": vencimento})
        if url.endswith("/actions/secrets/public-key"):
            return Response(200, {
                "key_id": "public-key-id",
                "key": base64.b64encode(bytes(chave_na_mao_do_github.public_key)).decode("ascii"),
            })
        if url.endswith("/actions/secrets/ANDROID_KEYSTORE_PASSWORD"):
            assert method == "PUT"
            return Response(201, {})
        raise AssertionError(url)

    cliente = github_actions.GitHubAppClient("123", pem, requester=requester)
    result = cliente.definir_secret(9, "vitor120956-max/Victor-Alexandre-", "android_keystore_password", valor)
    assert result == {"repositorio": "vitor120956-max/Victor-Alexandre-", "nome": "ANDROID_KEYSTORE_PASSWORD", "acao": "criado"}
    chamada_put = next(item for item in chamadas if item[1].endswith("/ANDROID_KEYSTORE_PASSWORD"))
    body = chamada_put[2]["json_body"]
    assert body["key_id"] == "public-key-id"
    claro = SealedBox(chave_na_mao_do_github).decrypt(base64.b64decode(body["encrypted_value"]))
    assert claro.decode("utf-8") == valor
    assert valor not in json.dumps(result)


def test_le_arquivo_utf8_e_recusa_credenciais_e_arquivos_grandes(pem: str):
    vencimento = (datetime.now(timezone.utc) + timedelta(hours=1)).isoformat()
    conteudo = "print('ação local')\n"

    def requester(method, url, **kwargs):
        if url.endswith("/app/installations/9/access_tokens"):
            return Response(201, {"token": "token-temporario", "expires_at": vencimento})
        if "/contents/src/app.py?ref=main" in url:
            return Response(200, {
                "type": "file",
                "size": len(conteudo.encode()),
                "encoding": "base64",
                "content": base64.b64encode(conteudo.encode()).decode(),
                "sha": "c" * 40,
            })
        if "/contents/large.py?ref=main" in url:
            bruto = b"a" * (github_actions.MAX_SOURCE_FILE_BYTES + 1)
            return Response(200, {"type": "file", "size": len(bruto), "encoding": "base64", "content": base64.b64encode(bruto).decode()})
        raise AssertionError(url)

    cliente = github_actions.GitHubAppClient("123", pem, requester=requester)
    lido = cliente.ler_arquivo(9, "dono/repo", "main", "src/app.py")
    assert lido["conteudo"] == conteudo
    assert lido["sha"] == "c" * 40
    with pytest.raises(github_actions.GitHubActionsError, match="credenciais"):
        cliente.ler_arquivo(9, "dono/repo", "main", ".env")
    with pytest.raises(github_actions.GitHubActionsError, match="256 KB"):
        cliente.ler_arquivo(9, "dono/repo", "main", "large.py")


def test_cria_commit_em_branch_nova_e_pr_rascunho_sem_mexer_na_base(pem: str):
    chamadas = []
    vencimento = (datetime.now(timezone.utc) + timedelta(hours=1)).isoformat()

    def requester(method, url, *, headers, json_body=None):
        chamadas.append((method, url, json_body))
        if url.endswith("/app/installations/9/access_tokens"):
            assert json_body in (
                {"permissions": github_actions.TOKEN_CONTENTS_READ},
                {"permissions": github_actions.TOKEN_PR_WRITE},
            )
            return Response(201, {"token": "token-temporario", "expires_at": vencimento})
        if "/branches?" in url:
            return Response(200, [{"name": "main", "commit": {"sha": "a" * 40}}])
        if url.endswith("/git/commits/" + "a" * 40):
            return Response(200, {"tree": {"sha": "b" * 40}})
        if url.endswith("/git/trees/" + "b" * 40 + "?recursive=1"):
            return Response(200, {"truncated": False, "tree": [{"path": "README.md", "type": "blob", "mode": "100644", "size": 5, "sha": "c" * 40}]})
        if url.endswith("/git/blobs"):
            return Response(201, {"sha": "d" * 40})
        if url.endswith("/git/trees"):
            assert json_body["base_tree"] == "b" * 40
            assert json_body["tree"][0]["path"] == "README.md"
            return Response(201, {"sha": "e" * 40})
        if url.endswith("/git/commits"):
            assert json_body["parents"] == ["a" * 40]
            return Response(201, {"sha": "f" * 40})
        if url.endswith("/git/ref/heads/main"):
            return Response(200, {"object": {"sha": "a" * 40}})
        if url.endswith("/git/refs"):
            assert json_body == {"ref": "refs/heads/jarvis/pr-abc123", "sha": "f" * 40}
            return Response(201, {"ref": json_body["ref"]})
        if url.endswith("/pulls"):
            assert json_body["head"] == "jarvis/pr-abc123"
            assert json_body["base"] == "main"
            assert json_body["draft"] is True
            return Response(201, {"number": 31, "html_url": "https://github.com/dono/repo/pull/31", "draft": True})
        raise AssertionError(f"Unexpected request {method} {url}")

    cliente = github_actions.GitHubAppClient("123", pem, requester=requester)
    arquivos = [{"caminho": "README.md", "conteudo": "nova documentação\n", "sha_esperado": "c" * 40}]
    proposta = cliente.validar_proposta_pr(9, "dono/repo", "main", arquivos)
    assert proposta["sha_base"] == "a" * 40
    resultado = cliente.criar_pull_request(9, "dono/repo", "main", proposta["sha_base"], "jarvis/pr-abc123", "Atualiza README", "Revisão pelo dono", arquivos)
    assert resultado["numero"] == 31 and resultado["rascunho"] is True
    assert resultado["branch"] == "jarvis/pr-abc123"
    assert not any(method == "PUT" and "/git/refs/heads/main" in url for method, url, _ in chamadas)
    assert any(method == "POST" and url.endswith("/git/refs") for method, url, _ in chamadas)
    assert any(method == "POST" and url.endswith("/pulls") for method, url, _ in chamadas)
    escopos = [body["permissions"] for method, url, body in chamadas if url.endswith("/access_tokens")]
    assert {"contents": "read"} in escopos
    assert {"contents": "write", "pull_requests": "write"} in escopos


def test_aborta_criacao_se_branch_base_mudar_antes_de_criar_a_branch_nova(pem: str):
    chamadas = []
    vencimento = (datetime.now(timezone.utc) + timedelta(hours=1)).isoformat()

    def requester(method, url, *, headers, json_body=None):
        chamadas.append((method, url, json_body))
        if url.endswith("/app/installations/9/access_tokens"):
            return Response(201, {"token": "token-teste", "expires_at": vencimento})
        if "/branches?" in url:
            return Response(200, [{"name": "main", "commit": {"sha": "a" * 40}}])
        if url.endswith("/git/commits/" + "a" * 40):
            return Response(200, {"tree": {"sha": "b" * 40}})
        if url.endswith("/git/trees/" + "b" * 40 + "?recursive=1"):
            return Response(200, {"truncated": False, "tree": []})
        if url.endswith("/git/blobs"):
            return Response(201, {"sha": "c" * 40})
        if url.endswith("/git/trees"):
            return Response(201, {"sha": "d" * 40})
        if url.endswith("/git/commits"):
            return Response(201, {"sha": "e" * 40})
        if url.endswith("/git/ref/heads/main"):
            return Response(200, {"object": {"sha": "f" * 40}})
        raise AssertionError(f"Unexpected request {method} {url}")

    cliente = github_actions.GitHubAppClient("123", pem, requester=requester)
    arquivos = [{"caminho": "src/novo.py", "conteudo": "print('proposta')\n"}]
    proposta = cliente.validar_proposta_pr(9, "dono/repo", "main", arquivos)
    with pytest.raises(github_actions.GitHubActionsError, match="mudou durante a preparação"):
        cliente.criar_pull_request(
            9, "dono/repo", "main", proposta["sha_base"], "jarvis/pr-abc123",
            "Novo arquivo", "", arquivos,
        )
    assert not any(method == "POST" and url.endswith("/git/refs") for method, url, _ in chamadas)
    assert not any(method == "POST" and url.endswith("/pulls") for method, url, _ in chamadas)


def test_erro_http_nao_revela_corpo_ou_token(pem: str):
    def requester(method, url, **kwargs):
        response = Response(403, {"message": "token-super-secreto"})
        return response

    cliente = github_actions.GitHubAppClient("123", pem, requester=requester)
    with pytest.raises(github_actions.GitHubActionsError) as erro:
        cliente.verificar()
    assert "token-super-secreto" not in str(erro.value)


def test_cofre_cifra_e_senha_nao_fica_no_arquivo(tmp_path: Path, pem: str):
    arquivo = tmp_path / "cofre" / "github.enc"
    cofre = github_vault.GitHubVault(arquivo)
    senha = "frase longa de teste 2026"
    estado = cofre.criar(senha, "12345", pem)
    blob = arquivo.read_bytes()
    assert estado["desbloqueado"] is True
    assert arquivo.stat().st_mode & 0o077 == 0
    assert b"12345" not in blob
    assert pem.encode() not in blob
    assert senha.encode() not in blob
    assert github_vault.MAGIC in blob[:len(github_vault.MAGIC)]


def test_cofre_desbloqueia_sem_persistir_a_senha(tmp_path: Path, pem: str):
    path = tmp_path / "github.enc"
    criador = github_vault.GitHubVault(path)
    criador.criar("senha para teste forte", "12345", pem)
    cofre = github_vault.GitHubVault(path)
    assert cofre.estado()["desbloqueado"] is False
    with pytest.raises(github_vault.GitHubVaultError, match="Senha incorreta"):
        cofre.desbloquear("senha errada e curta")
    cofre.desbloquear("senha para teste forte")
    assert cofre.dados_internos()["app_id"] == "12345"
    assert "private_key_pem" in cofre.dados_internos()
    cofre.bloquear()
    with pytest.raises(github_vault.GitHubVaultError, match="Desbloqueie"):
        cofre.dados_internos()


def test_backup_cifrado_restaura_somente_com_senha(tmp_path: Path, pem: str):
    origem = github_vault.GitHubVault(tmp_path / "origem.enc")
    origem.criar("senha única do backup", "12345", pem)
    backup = origem.backup_criptografado()
    destino = github_vault.GitHubVault(tmp_path / "destino.enc")
    with pytest.raises(github_vault.GitHubVaultError):
        destino.restaurar_backup(backup, "senha que não serve")
    assert destino.existe is False
    destino.restaurar_backup(backup, "senha única do backup")
    assert destino.desbloqueado is True
    assert destino.dados_internos()["app_id"] == "12345"
    assert destino.backup_criptografado() == backup


def test_criar_recusa_cofre_existente_e_senha_com_menos_de_seis(tmp_path: Path, pem: str):
    cofre = github_vault.GitHubVault(tmp_path / "github.enc")
    with pytest.raises(github_vault.GitHubVaultError, match="6 caracteres"):
        cofre.criar("12345", "12345", pem)
    cofre.criar("123456", "12345", pem)
    with pytest.raises(github_vault.GitHubVaultError, match="Já existe"):
        cofre.criar("outra senha bem longa", "12345", pem)


def test_cofre_github_reabre_com_senha_de_seis_caracteres(tmp_path: Path, pem: str):
    arquivo = tmp_path / "github.enc"
    github_vault.GitHubVault(arquivo).criar("123456", "12345", pem)
    reaberto = github_vault.GitHubVault(arquivo)
    reaberto.desbloquear("123456")
    assert reaberto.dados_internos()["app_id"] == "12345"


def test_cofre_recusa_backup_truncado(tmp_path: Path):
    cofre = github_vault.GitHubVault(tmp_path / "github.enc")
    with pytest.raises(github_vault.GitHubVaultError):
        cofre.restaurar_backup(github_vault.MAGIC + b"{}", "senha com tamanho suficiente")
