"""Acesso mínimo ao GitHub Actions por uma GitHub App do dono.

A App é criada e instalada pelo dono do repositório. Este módulo só pede
permissão ``Secrets: write`` (mais Metadata, que o GitHub exige para identificar
repositórios); não lê conteúdo, código nem o valor de secrets. O valor de um
secret é criptografado com a chave pública do repositório antes de sair deste
processo. O GitHub nunca devolve o valor em texto claro.

Nenhuma credencial é escrita em log ou retornada. Tokens de instalação duram
pouco e ficam apenas em memória; a chave privada da App deve vir de um cofre
local desbloqueado por outra camada.
"""
from __future__ import annotations

import base64
import json
import re
import time
from typing import Any, Callable
from urllib.parse import urlencode

try:
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import padding, rsa
except ImportError:  # Android embutido mantém o backend funcional sem este recurso opcional.
    hashes = serialization = padding = rsa = None  # type: ignore[assignment]

try:
    from nacl.public import PublicKey, SealedBox
except ImportError:  # PyNaCl/lib­sodium não está disponível em todos os runtimes Android.
    PublicKey = SealedBox = None  # type: ignore[assignment]

API_BASE = "https://api.github.com"
API_VERSION = "2026-03-10"
USER_AGENT = "JARVIS-GitHub-Secrets/1.0"
MAX_SECRET_BYTES = 48 * 1024
_RE_APP_ID = re.compile(r"^[0-9]{1,20}$")
_RE_REPOSITORY = re.compile(r"^[A-Za-z0-9_.-]{1,100}/[A-Za-z0-9_.-]{1,100}$")
_RE_SECRET_NAME = re.compile(r"^[A-Z_][A-Z0-9_]{0,99}$")


class GitHubActionsError(ValueError):
    """Falha segura ao autenticar ou administrar secrets do Actions."""


Requester = Callable[..., Any]


def _base64url(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def validar_repositorio(repo: str) -> str:
    limpo = (repo or "").strip()
    partes = limpo.split("/", 1)
    if (
        not _RE_REPOSITORY.fullmatch(limpo)
        or len(partes) != 2
        or any(parte in {".", ".."} for parte in partes)
    ):
        raise GitHubActionsError("Repositório inválido; use dono/repositorio.")
    return limpo


def validar_nome_secret(nome: str) -> str:
    limpo = (nome or "").strip().upper()
    if not _RE_SECRET_NAME.fullmatch(limpo) or limpo.startswith(("GITHUB_", "ACTIONS_")):
        raise GitHubActionsError("Nome de secret inválido ou reservado pelo GitHub.")
    return limpo


def _request_httpx(metodo: str, url: str, *, headers: dict[str, str], json_body: dict[str, Any] | None = None) -> Any:
    import httpx  # noqa: PLC0415 — só importa ao conectar ao GitHub

    return httpx.request(
        metodo,
        url,
        headers=headers,
        json=json_body,
        timeout=20.0,
        follow_redirects=False,
    )


class GitHubAppClient:
    """Cliente de App: JWT para endpoints da App e token curto por instalação."""

    def __init__(
        self,
        app_id: str,
        private_key_pem: str | bytes,
        *,
        requester: Requester | None = None,
        clock: Callable[[], float] = time.time,
    ) -> None:
        if hashes is None or serialization is None or padding is None or rsa is None:
            raise GitHubActionsError("A função GitHub Actions exige o pacote cryptography, indisponível neste runtime Android.")
        self.app_id = str(app_id or "").strip()
        if not _RE_APP_ID.fullmatch(self.app_id):
            raise GitHubActionsError("O App ID deve conter apenas números.")
        pem = private_key_pem.encode("utf-8") if isinstance(private_key_pem, str) else bytes(private_key_pem)
        if len(pem) > 32_000 or b"-----BEGIN" not in pem:
            raise GitHubActionsError("O arquivo da chave privada da GitHub App não parece um PEM válido.")
        try:
            key = serialization.load_pem_private_key(pem, password=None)
        except (ValueError, TypeError) as exc:
            raise GitHubActionsError("Não consegui abrir a chave privada PEM da GitHub App.") from exc
        if not isinstance(key, rsa.RSAPrivateKey) or key.key_size < 2048:
            raise GitHubActionsError("A chave da GitHub App precisa ser RSA com pelo menos 2048 bits.")
        self._private_key = key
        self._requester = requester or _request_httpx
        self._clock = clock
        self._tokens: dict[int, tuple[str, float]] = {}

    def _jwt(self) -> str:
        agora = int(self._clock())
        cabecalho = _base64url(json.dumps({"alg": "RS256", "typ": "JWT"}, separators=(",", ":")).encode())
        carga = _base64url(
            json.dumps(
                {"iat": agora - 60, "exp": agora + 540, "iss": self.app_id},
                separators=(",", ":"),
            ).encode()
        )
        assinatura = self._private_key.sign(
            f"{cabecalho}.{carga}".encode("ascii"),
            padding.PKCS1v15(),
            hashes.SHA256(),
        )
        return f"{cabecalho}.{carga}.{_base64url(assinatura)}"

    def _api(
        self,
        metodo: str,
        caminho: str,
        *,
        token: str,
        corpo: dict[str, Any] | None = None,
    ) -> tuple[Any, int, Any]:
        if not caminho.startswith("/") or ".." in caminho or "#" in caminho:
            raise GitHubActionsError("Caminho de API inválido.")
        cabecalhos = {
            "Accept": "application/vnd.github+json",
            "Authorization": f"Bearer {token}",
            "User-Agent": USER_AGENT,
            "X-GitHub-Api-Version": API_VERSION,
        }
        try:
            resposta = self._requester(metodo, API_BASE + caminho, headers=cabecalhos, json_body=corpo)
        except Exception as exc:  # noqa: BLE001 — não ecoar request nem credenciais
            raise GitHubActionsError("Não consegui conectar à API do GitHub.") from exc
        status = int(getattr(resposta, "status_code", 0) or 0)
        if not 200 <= status < 300:
            frase = {
                401: "A GitHub App recusou a autenticação; confira o App ID e a chave privada.",
                403: "O GitHub não autorizou a operação; confira a instalação e a permissão Secrets: write.",
                404: "O GitHub não encontrou o repositório/instalação, ou a App não tem acesso a ele.",
                422: "O GitHub recusou os dados enviados; confira o nome e o tamanho do secret.",
            }.get(status, f"O GitHub respondeu HTTP {status}.")
            raise GitHubActionsError(frase)
        if status == 204 or not getattr(resposta, "content", b""):
            dados: Any = {}
        else:
            try:
                dados = resposta.json()
            except Exception as exc:  # noqa: BLE001
                raise GitHubActionsError("O GitHub devolveu uma resposta inesperada.") from exc
        return dados, status, getattr(resposta, "headers", {})

    def verificar(self) -> dict[str, Any]:
        dados, _, _ = self._api("GET", "/app", token=self._jwt())
        if not isinstance(dados, dict):
            raise GitHubActionsError("O GitHub devolveu dados inválidos da App.")
        permissoes = dados.get("permissions") if isinstance(dados.get("permissions"), dict) else {}
        extras = [
            nome
            for nome, nivel in permissoes.items()
            if nome not in {"secrets", "metadata"} and str(nivel).lower() not in {"none", ""}
        ]
        if (
            permissoes.get("secrets") != "write"
            or permissoes.get("metadata", "read") != "read"
            or extras
        ):
            raise GitHubActionsError(
                "A GitHub App precisa apenas de Metadata: read e Secrets: write; remova Contents e qualquer outra permissão."
            )
        dono = dados.get("owner") if isinstance(dados.get("owner"), dict) else {}
        return {
            "app_id": self.app_id,
            "nome": str(dados.get("name") or "")[:120],
            "slug": str(dados.get("slug") or "")[:120],
            "dono": str(dono.get("login") or "")[:100],
            "permissao_secrets": "write",
        }

    def instalacoes(self) -> list[dict[str, Any]]:
        saida: list[dict[str, Any]] = []
        for pagina in range(1, 21):
            query = urlencode({"per_page": 100, "page": pagina})
            dados, _, _ = self._api("GET", f"/app/installations?{query}", token=self._jwt())
            itens = dados if isinstance(dados, list) else []
            for item in itens:
                conta = item.get("account") if isinstance(item, dict) else {}
                permissoes = item.get("permissions") if isinstance(item, dict) else {}
                saida.append(
                    {
                        "id": int(item.get("id") or 0),
                        "conta": str((conta or {}).get("login") or "")[:100],
                        "tipo_conta": str((conta or {}).get("type") or "")[:30],
                        "repositorios": str(item.get("repository_selection") or "selected"),
                        "secrets": str((permissoes or {}).get("secrets") or "nenhuma"),
                    }
                )
            if len(itens) < 100:
                break
        return [item for item in saida if item["id"] > 0]

    def _token_instalacao(self, installation_id: int) -> str:
        try:
            identificador = int(installation_id)
        except (TypeError, ValueError) as exc:
            raise GitHubActionsError("ID de instalação inválido.") from exc
        if identificador <= 0:
            raise GitHubActionsError("ID de instalação inválido.")
        atual = self._tokens.get(identificador)
        agora = self._clock()
        if atual and atual[1] > agora + 90:
            return atual[0]
        dados, _, _ = self._api(
            "POST",
            f"/app/installations/{identificador}/access_tokens",
            token=self._jwt(),
            # Token explícito e reduzido: somente escrever secrets; não herda
            # uma permissão mais ampla caso ela seja adicionada por engano à App.
            corpo={"permissions": {"secrets": "write"}},
        )
        token = str(dados.get("token") or "")
        expires_at = str(dados.get("expires_at") or "")
        try:
            from datetime import datetime

            expiracao = datetime.fromisoformat(expires_at.replace("Z", "+00:00")).timestamp()
        except (TypeError, ValueError) as exc:
            raise GitHubActionsError("O GitHub não devolveu um token temporário válido.") from exc
        if not token:
            raise GitHubActionsError("O GitHub não devolveu um token temporário válido.")
        self._tokens[identificador] = (token, expiracao)
        return token

    def repositorios(self, installation_id: int) -> list[dict[str, Any]]:
        token = self._token_instalacao(installation_id)
        saida: list[dict[str, Any]] = []
        for pagina in range(1, 51):
            query = urlencode({"per_page": 100, "page": pagina})
            dados, _, _ = self._api("GET", f"/installation/repositories?{query}", token=token)
            itens = dados.get("repositories") if isinstance(dados, dict) else None
            if not isinstance(itens, list):
                raise GitHubActionsError("O GitHub devolveu uma lista de repositórios inválida.")
            for item in itens:
                if not isinstance(item, dict) or not item.get("full_name"):
                    continue
                saida.append(
                    {
                        "repositorio": str(item["full_name"])[:210],
                        "privado": bool(item.get("private")),
                        "branch_padrao": str(item.get("default_branch") or "")[:100],
                    }
                )
            if len(itens) < 100:
                break
        return saida

    def listar_secrets(self, installation_id: int, repo: str) -> list[dict[str, Any]]:
        repo = validar_repositorio(repo)
        token = self._token_instalacao(installation_id)
        dono, nome = repo.split("/", 1)
        saida: list[dict[str, Any]] = []
        for pagina in range(1, 21):
            query = urlencode({"per_page": 100, "page": pagina})
            dados, _, _ = self._api(
                "GET",
                f"/repos/{dono}/{nome}/actions/secrets?{query}",
                token=token,
            )
            itens = dados.get("secrets") if isinstance(dados, dict) else None
            if not isinstance(itens, list):
                raise GitHubActionsError("O GitHub devolveu uma lista de secrets inválida.")
            for item in itens:
                if not isinstance(item, dict):
                    continue
                # A API retorna somente nomes e datas; nunca retorna valores.
                saida.append(
                    {
                        "nome": str(item.get("name") or "")[:100],
                        "atualizado_em": str(item.get("updated_at") or "")[:40],
                    }
                )
            if len(itens) < 100:
                break
        return sorted(saida, key=lambda item: item["nome"].casefold())

    def definir_secret(self, installation_id: int, repo: str, nome: str, valor: str) -> dict[str, Any]:
        repo = validar_repositorio(repo)
        nome = validar_nome_secret(nome)
        texto = valor if isinstance(valor, str) else ""
        if not texto:
            raise GitHubActionsError("O valor está vazio; use apagar para remover o secret.")
        bruto = texto.encode("utf-8")
        if len(bruto) > MAX_SECRET_BYTES:
            raise GitHubActionsError("O valor passa do limite de 48 KB do GitHub Actions.")
        if PublicKey is None or SealedBox is None:
            raise GitHubActionsError("Esta operação exige PyNaCl/libsodium, indisponível neste runtime Android.")
        token = self._token_instalacao(installation_id)
        dono, nome_repo = repo.split("/", 1)
        caminho = f"/repos/{dono}/{nome_repo}/actions/secrets"
        chave, _, _ = self._api("GET", caminho + "/public-key", token=token)
        try:
            chave_publica = base64.b64decode(str(chave.get("key") or ""), validate=True)
            cifrado = SealedBox(PublicKey(chave_publica)).encrypt(bruto)
        except Exception as exc:  # noqa: BLE001 — nunca incluir o valor no erro
            raise GitHubActionsError("Não consegui criptografar o secret para o GitHub.") from exc
        payload = {
            "encrypted_value": base64.b64encode(cifrado).decode("ascii"),
            "key_id": str(chave.get("key_id") or ""),
        }
        if not payload["key_id"]:
            raise GitHubActionsError("O GitHub não devolveu a chave pública do repositório.")
        _, status, _ = self._api(
            "PUT",
            caminho + "/" + nome,
            token=token,
            corpo=payload,
        )
        return {"repositorio": repo, "nome": nome, "acao": "criado" if status == 201 else "atualizado"}

    def apagar_secret(self, installation_id: int, repo: str, nome: str) -> dict[str, Any]:
        repo = validar_repositorio(repo)
        nome = validar_nome_secret(nome)
        token = self._token_instalacao(installation_id)
        dono, nome_repo = repo.split("/", 1)
        self._api(
            "DELETE",
            f"/repos/{dono}/{nome_repo}/actions/secrets/{nome}",
            token=token,
        )
        return {"repositorio": repo, "nome": nome, "apagado": True}
