"""GitHub App local do JARVIS: secrets e propostas de código por pull request.

A App pede somente Metadata: read, Secrets: write, Contents: write,
Pull requests: write e Workflows: write. O módulo não lê valores de secrets e
não faz merge, exclusão de repositórios ou administração de organizações/contas.
Arquivos são alterados em uma branch nova, com um pull request em rascunho; o
JARVIS só executa esse plano após confirmação explícita do dono.

Nenhuma credencial é escrita em log ou retornada. Tokens de instalação duram
pouco e ficam apenas em memória; a chave privada da App vem de um cofre local
bloqueado por senha.
"""
from __future__ import annotations

import base64
import json
import re
import time
from typing import Any, Callable
from urllib.parse import quote, urlencode

from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding, rsa
from nacl.public import PublicKey, SealedBox

API_BASE = "https://api.github.com"
API_VERSION = "2026-03-10"
USER_AGENT = "JARVIS-GitHub-App/1.0"
MAX_SECRET_BYTES = 48 * 1024
MAX_SOURCE_FILE_BYTES = 256 * 1024
MAX_PR_FILES = 10
MAX_PR_TOTAL_BYTES = 1024 * 1024
MAX_TREE_ENTRIES = 10_000
INSTALLATION_PERMISSIONS = {
    "contents": "write",
    "pull_requests": "write",
    "secrets": "write",
    "workflows": "write",
}
TOKEN_CONTENTS_READ = {"contents": "read"}
TOKEN_SECRETS_READ = {"secrets": "read"}
TOKEN_SECRETS_WRITE = {"secrets": "write"}
TOKEN_PR_WRITE = {"contents": "write", "pull_requests": "write"}
APP_PERMISSIONS = {"metadata": "read", **INSTALLATION_PERMISSIONS}
_RE_APP_ID = re.compile(r"^[0-9]{1,20}$")
_RE_REPOSITORY = re.compile(r"^[A-Za-z0-9_.-]{1,100}/[A-Za-z0-9_.-]{1,100}$")
_RE_SECRET_NAME = re.compile(r"^[A-Z_][A-Z0-9_]{0,99}$")
_RE_BRANCH = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._/-]{0,119}$")
_RE_GIT_SHA = re.compile(r"^[a-fA-F0-9]{40,64}$")
_BLOCKED_SOURCE_SUFFIXES = {".pem", ".key", ".p8", ".p12", ".pfx", ".jks", ".keystore", ".ppk"}
_BLOCKED_SOURCE_NAMES = {
    ".env", ".envrc", ".env.local", ".env.production", ".env.development",
    "credentials", "credentials.json", "credentials.yml", "credentials.yaml", "credentials.toml", "credentials.ini",
    "secrets", "secrets.json", "secrets.yml", "secrets.yaml", "service-account.json",
    "secret", "auth.json", "token.json", "tokens.json", "oauth.json",
    "id_rsa", "id_dsa", "id_ecdsa", "id_ed25519", "authorized_keys",
    ".git-credentials", ".gitconfig", ".netrc", "netrc", ".npmrc", ".pypirc", "pip.conf",
    "key.properties", "keystore.properties", "signing.properties", "keystore",
}


class GitHubActionsError(ValueError):
    """Falha segura na integração local com secrets ou automação de PRs."""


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


def validar_branch(branch: str) -> str:
    limpo = (branch or "").strip()
    partes = limpo.split("/")
    if (
        not _RE_BRANCH.fullmatch(limpo)
        or limpo.startswith("/")
        or limpo.endswith(("/", "."))
        or "//" in limpo
        or ".." in limpo
        or "@{" in limpo
        or any(parte in {".", ".."} or parte.startswith(".") or parte.endswith((".", ".lock")) for parte in partes)
    ):
        raise GitHubActionsError("Nome de branch inválido.")
    return limpo


def validar_caminho_arquivo(caminho: str) -> str:
    limpo = (caminho or "").strip()
    partes = limpo.split("/")
    nome = partes[-1].casefold() if partes else ""
    sufixo = "." + nome.rsplit(".", 1)[-1] if "." in nome else ""
    if (
        not limpo
        or len(limpo) > 400
        or limpo.startswith("/")
        or "\\" in limpo
        or any(not parte or parte in {".", ".."} or parte.casefold() == ".git" for parte in partes)
        or any(ord(caractere) < 32 or ord(caractere) == 127 for caractere in limpo)
        or nome in _BLOCKED_SOURCE_NAMES
        or (nome.startswith(".env.") and nome != ".env.example")
        or nome.startswith(("credentials.", "credential.", "secrets.", "secret.", "tokens.", "token.", "auth."))
        or nome.startswith(("id_rsa.", "id_dsa.", "id_ecdsa.", "id_ed25519."))
        or sufixo in _BLOCKED_SOURCE_SUFFIXES
    ):
        raise GitHubActionsError("Caminho recusado; não leia nem altere arquivos de credenciais ou caminhos especiais.")
    return limpo


def _tamanho_arquivo(valor: Any) -> int:
    if isinstance(valor, bool) or not isinstance(valor, (int, str)):
        raise GitHubActionsError("O GitHub devolveu um tamanho de arquivo inválido.")
    if isinstance(valor, str) and not valor.isdecimal():
        raise GitHubActionsError("O GitHub devolveu um tamanho de arquivo inválido.")
    tamanho = int(valor)
    if tamanho < 0:
        raise GitHubActionsError("O GitHub devolveu um tamanho de arquivo inválido.")
    return tamanho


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
        self._tokens: dict[tuple[int, tuple[tuple[str, str], ...]], tuple[str, float]] = {}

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
        caminho_api = caminho.split("?", 1)[0]
        if (
            not caminho.startswith("/")
            or any(parte in {".", ".."} for parte in caminho_api.split("/"))
            or "#" in caminho
        ):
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
                403: "O GitHub não autorizou a operação; confira a instalação e as permissões de repositório configuradas.",
                404: "O GitHub não encontrou o repositório/instalação, ou a App não tem acesso a ele.",
                422: "O GitHub recusou os dados enviados; confira branch, caminho, título e limites da operação.",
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
            if nome not in APP_PERMISSIONS and str(nivel).lower() not in {"none", ""}
        ]
        faltando = [
            nome
            for nome, nivel_esperado in APP_PERMISSIONS.items()
            if permissoes.get(nome, "read" if nome == "metadata" else "none") != nivel_esperado
        ]
        if faltando or extras:
            raise GitHubActionsError(
                "A GitHub App precisa de Metadata: read, Secrets: write, Contents: write, "
                "Pull requests: write e Workflows: write; remova permissões não listadas."
            )
        dono = dados.get("owner") if isinstance(dados.get("owner"), dict) else {}
        return {
            "app_id": self.app_id,
            "nome": str(dados.get("name") or "")[:120],
            "slug": str(dados.get("slug") or "")[:120],
            "dono": str(dono.get("login") or "")[:100],
            "permissao_secrets": "write",
            "permissao_conteudo": "write",
            "permissao_pull_requests": "write",
            "permissao_workflows": "write",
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
                        "contents": str((permissoes or {}).get("contents") or "nenhuma"),
                        "pull_requests": str((permissoes or {}).get("pull_requests") or "nenhuma"),
                        "workflows": str((permissoes or {}).get("workflows") or "nenhuma"),
                    }
                )
            if len(itens) < 100:
                break
        return [item for item in saida if item["id"] > 0]

    def _token_instalacao(
        self, installation_id: int, *, permissoes: dict[str, str]
    ) -> str:
        try:
            identificador = int(installation_id)
        except (TypeError, ValueError) as exc:
            raise GitHubActionsError("ID de instalação inválido.") from exc
        if identificador <= 0:
            raise GitHubActionsError("ID de instalação inválido.")
        if not isinstance(permissoes, dict) or not permissoes or any(
            nome not in INSTALLATION_PERMISSIONS or nivel not in {"read", "write"}
            for nome, nivel in permissoes.items()
        ):
            raise GitHubActionsError("Escopo de token de instalação inválido.")
        escopo = tuple(sorted(permissoes.items()))
        chave_cache = (identificador, escopo)
        atual = self._tokens.get(chave_cache)
        agora = self._clock()
        if atual and atual[1] > agora + 90:
            return atual[0]
        dados, _, _ = self._api(
            "POST",
            f"/app/installations/{identificador}/access_tokens",
            token=self._jwt(),
            # O token é reduzido ao necessário para esta chamada; não herda
            # outras permissões da App ou da instalação.
            corpo={"permissions": dict(permissoes)},
        )
        if not isinstance(dados, dict):
            raise GitHubActionsError("O GitHub não devolveu um token temporário válido.")
        token = str(dados.get("token") or "")
        expires_at = str(dados.get("expires_at") or "")
        try:
            from datetime import datetime

            expiracao = datetime.fromisoformat(expires_at.replace("Z", "+00:00")).timestamp()
        except (TypeError, ValueError) as exc:
            raise GitHubActionsError("O GitHub não devolveu um token temporário válido.") from exc
        if not token:
            raise GitHubActionsError("O GitHub não devolveu um token temporário válido.")
        self._tokens[chave_cache] = (token, expiracao)
        return token

    def repositorios(self, installation_id: int) -> list[dict[str, Any]]:
        token = self._token_instalacao(installation_id, permissoes=TOKEN_CONTENTS_READ)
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

    def listar_branches(self, installation_id: int, repo: str) -> list[dict[str, str]]:
        repo = validar_repositorio(repo)
        token = self._token_instalacao(installation_id, permissoes=TOKEN_CONTENTS_READ)
        dono, nome = repo.split("/", 1)
        saida: list[dict[str, str]] = []
        for pagina in range(1, 21):
            query = urlencode({"per_page": 100, "page": pagina})
            dados, _, _ = self._api(
                "GET", f"/repos/{dono}/{nome}/branches?{query}", token=token
            )
            if not isinstance(dados, list):
                raise GitHubActionsError("O GitHub devolveu uma lista de branches inválida.")
            for item in dados:
                commit = item.get("commit") if isinstance(item, dict) else {}
                commit = commit if isinstance(commit, dict) else {}
                branch = str(item.get("name") or "") if isinstance(item, dict) else ""
                sha = str(commit.get("sha") or "")
                if branch and _RE_GIT_SHA.fullmatch(sha):
                    try:
                        saida.append({"nome": validar_branch(branch), "sha": sha})
                    except GitHubActionsError:
                        continue
            if len(dados) < 100:
                break
        return sorted(saida, key=lambda item: item["nome"].casefold())

    def _snapshot_branch(
        self, installation_id: int, repo: str, branch: str
    ) -> tuple[str, str, dict[str, dict[str, Any]]]:
        repo = validar_repositorio(repo)
        branch = validar_branch(branch)
        token = self._token_instalacao(installation_id, permissoes=TOKEN_CONTENTS_READ)
        dono, nome = repo.split("/", 1)
        branches = self.listar_branches(installation_id, repo)
        detalhe = next((item for item in branches if item["nome"] == branch), None)
        if detalhe is None:
            raise GitHubActionsError("A branch base não existe ou não está acessível.")
        commit, _, _ = self._api(
            "GET", f"/repos/{dono}/{nome}/git/commits/{detalhe['sha']}", token=token
        )
        tree_info = commit.get("tree") if isinstance(commit, dict) else None
        tree_info = tree_info if isinstance(tree_info, dict) else {}
        tree_sha = str(tree_info.get("sha") or "")
        if not _RE_GIT_SHA.fullmatch(tree_sha):
            raise GitHubActionsError("O GitHub não devolveu a árvore da branch base.")
        query = urlencode({"recursive": "1"})
        dados, _, _ = self._api(
            "GET", f"/repos/{dono}/{nome}/git/trees/{tree_sha}?{query}", token=token
        )
        entries = dados.get("tree") if isinstance(dados, dict) else None
        if not isinstance(entries, list) or dados.get("truncated") or len(entries) > MAX_TREE_ENTRIES:
            raise GitHubActionsError("A árvore do repositório é inválida ou grande demais para uma proposta segura.")
        indexed = {
            str(item.get("path")): item
            for item in entries
            if isinstance(item, dict) and isinstance(item.get("path"), str)
        }
        return detalhe["sha"], tree_sha, indexed

    def listar_arquivos(
        self, installation_id: int, repo: str, branch: str
    ) -> list[dict[str, Any]]:
        _, _, arvore = self._snapshot_branch(installation_id, repo, branch)
        saida = []
        for caminho, item in arvore.items():
            if item.get("type") != "blob":
                continue
            try:
                caminho = validar_caminho_arquivo(caminho)
            except GitHubActionsError:
                continue
            tamanho = _tamanho_arquivo(item.get("size", 0))
            saida.append({
                "caminho": caminho,
                "tamanho": tamanho,
                "editavel": tamanho <= MAX_SOURCE_FILE_BYTES,
            })
        return sorted(saida, key=lambda item: item["caminho"].casefold())

    def ler_arquivo(
        self, installation_id: int, repo: str, branch: str, caminho: str
    ) -> dict[str, Any]:
        repo = validar_repositorio(repo)
        branch = validar_branch(branch)
        caminho = validar_caminho_arquivo(caminho)
        token = self._token_instalacao(installation_id, permissoes=TOKEN_CONTENTS_READ)
        dono, nome = repo.split("/", 1)
        query = urlencode({"ref": branch})
        dados, _, _ = self._api(
            "GET",
            f"/repos/{dono}/{nome}/contents/{quote(caminho, safe='/')}?{query}",
            token=token,
        )
        if not isinstance(dados, dict) or dados.get("type") != "file":
            raise GitHubActionsError("O caminho não aponta para um arquivo.")
        tamanho = _tamanho_arquivo(dados.get("size", 0))
        if tamanho > MAX_SOURCE_FILE_BYTES:
            raise GitHubActionsError("O arquivo ultrapassa o limite de 256 KB para leitura/edição local.")
        if dados.get("encoding") != "base64":
            raise GitHubActionsError("O GitHub não devolveu o arquivo em texto Base64.")
        try:
            bruto = base64.b64decode("".join(str(dados.get("content") or "").split()), validate=True)
            texto = bruto.decode("utf-8")
        except (ValueError, UnicodeDecodeError) as exc:
            raise GitHubActionsError("O arquivo é binário ou não está codificado como UTF-8; não foi aberto.") from exc
        if len(bruto) > MAX_SOURCE_FILE_BYTES:
            raise GitHubActionsError("O arquivo ultrapassa o limite de 256 KB para leitura/edição local.")
        if tamanho != len(bruto):
            raise GitHubActionsError("O tamanho do arquivo devolvido pelo GitHub não confere; ele não foi aberto.")
        if b"\x00" in bruto:
            raise GitHubActionsError("O arquivo parece binário; não foi aberto.")
        sha = str(dados.get("sha") or "")
        if not _RE_GIT_SHA.fullmatch(sha):
            raise GitHubActionsError("O GitHub não devolveu uma versão verificável do arquivo.")
        return {"caminho": caminho, "conteudo": texto, "tamanho": len(bruto), "sha": sha}

    def validar_proposta_pr(
        self,
        installation_id: int,
        repo: str,
        branch_base: str,
        arquivos: list[dict[str, str]],
    ) -> dict[str, Any]:
        if not arquivos or len(arquivos) > MAX_PR_FILES:
            raise GitHubActionsError(f"A proposta precisa ter entre 1 e {MAX_PR_FILES} arquivos.")
        sha_base, tree_sha, arvore = self._snapshot_branch(installation_id, repo, branch_base)
        vistos: set[str] = set()
        total = 0
        resumo: list[dict[str, Any]] = []
        for item in arquivos:
            if not isinstance(item, dict):
                raise GitHubActionsError("Cada arquivo da proposta precisa de caminho e conteúdo.")
            caminho = validar_caminho_arquivo(item.get("caminho", ""))
            texto = item.get("conteudo", "")
            if not isinstance(texto, str):
                raise GitHubActionsError("O conteúdo do arquivo precisa ser texto UTF-8.")
            chave = caminho.casefold()
            if chave in vistos:
                raise GitHubActionsError("A proposta contém o mesmo caminho mais de uma vez.")
            vistos.add(chave)
            try:
                bruto = texto.encode("utf-8")
            except UnicodeEncodeError as exc:
                raise GitHubActionsError("O conteúdo do arquivo precisa ser texto UTF-8 válido.") from exc
            if b"\x00" in bruto:
                raise GitHubActionsError("O conteúdo contém byte NUL e foi recusado como possível arquivo binário.")
            total += len(bruto)
            if len(bruto) > MAX_SOURCE_FILE_BYTES or total > MAX_PR_TOTAL_BYTES:
                raise GitHubActionsError("A proposta ultrapassa 256 KB por arquivo ou 1 MB no total.")
            caminhos_existentes = [
                atual for atual in arvore if atual.casefold() == chave
            ]
            if len(caminhos_existentes) > 1:
                raise GitHubActionsError("A branch tem caminhos que diferem apenas por maiúsculas/minúsculas; a edição foi recusada.")
            caminho_existente = caminhos_existentes[0] if caminhos_existentes else ""
            existente = arvore.get(caminho_existente) if caminho_existente else None
            if existente and caminho_existente != caminho:
                raise GitHubActionsError("O caminho conflita com um arquivo que difere apenas por maiúsculas/minúsculas.")
            if existente and existente.get("type") != "blob":
                raise GitHubActionsError("Só é permitido criar ou atualizar arquivos regulares, não diretórios ou links.")
            sha_esperado = item.get("sha_esperado")
            if sha_esperado is not None and (
                not isinstance(sha_esperado, str) or not _RE_GIT_SHA.fullmatch(sha_esperado)
            ):
                raise GitHubActionsError("A versão-base do arquivo é inválida; leia o arquivo novamente.")
            if existente:
                sha_atual = str(existente.get("sha") or "")
                if not _RE_GIT_SHA.fullmatch(sha_atual):
                    raise GitHubActionsError("O GitHub não devolveu uma versão verificável do arquivo.")
                if not sha_esperado:
                    raise GitHubActionsError("Leia o arquivo existente antes de prepará-lo para atualização.")
                if sha_esperado.casefold() != sha_atual.casefold():
                    raise GitHubActionsError("O arquivo mudou desde a leitura. Leia a versão atual e revise a edição novamente.")
            elif sha_esperado:
                raise GitHubActionsError("O arquivo lido não existe mais na branch base; prepare a proposta novamente.")
            modo = str((existente or {}).get("mode") or "100644")
            if modo not in {"100644", "100755"}:
                raise GitHubActionsError("O modo deste arquivo não é seguro para edição automatizada.")
            resumo.append({"caminho": caminho, "acao": "atualizar" if existente else "criar", "tamanho": len(bruto), "modo": modo})
        return {"sha_base": sha_base, "tree_sha": tree_sha, "arquivos": resumo}

    def criar_pull_request(
        self,
        installation_id: int,
        repo: str,
        branch_base: str,
        sha_base_esperado: str,
        branch_nova: str,
        titulo: str,
        corpo: str,
        arquivos: list[dict[str, str]],
    ) -> dict[str, Any]:
        repo = validar_repositorio(repo)
        branch_base = validar_branch(branch_base)
        branch_nova = validar_branch(branch_nova)
        if branch_nova == branch_base:
            raise GitHubActionsError("A branch nova precisa ser diferente da branch base.")
        if not _RE_GIT_SHA.fullmatch(sha_base_esperado or ""):
            raise GitHubActionsError("A versão-base da branch é inválida; prepare a proposta novamente.")
        titulo = (titulo or "").strip()
        if (
            not 5 <= len(titulo) <= 120
            or any(ord(caractere) < 32 or ord(caractere) == 127 for caractere in titulo)
        ):
            raise GitHubActionsError("O título do pull request precisa ter de 5 a 120 caracteres em uma linha.")
        try:
            titulo.encode("utf-8")
        except UnicodeEncodeError as exc:
            raise GitHubActionsError("O título do pull request precisa ser texto UTF-8 válido.") from exc
        if not isinstance(corpo, str):
            raise GitHubActionsError("A descrição do pull request precisa ser texto UTF-8.")
        try:
            corpo_bytes = corpo.encode("utf-8")
        except UnicodeEncodeError as exc:
            raise GitHubActionsError("A descrição do pull request precisa ser texto UTF-8 válido.") from exc
        if len(corpo_bytes) > 4_000:
            raise GitHubActionsError("A descrição do pull request ultrapassa 4.000 bytes.")
        if b"\x00" in corpo_bytes:
            raise GitHubActionsError("A descrição do pull request contém um caractere inválido.")
        proposta = self.validar_proposta_pr(installation_id, repo, branch_base, arquivos)
        if proposta["sha_base"] != sha_base_esperado:
            raise GitHubActionsError("A branch base mudou desde a preparação. Recarregue e prepare a proposta novamente.")
        permissoes_pr = dict(TOKEN_PR_WRITE)
        if any(
            resumo["caminho"].startswith(".github/workflows/")
            for resumo in proposta["arquivos"]
        ):
            permissoes_pr["workflows"] = "write"
        token = self._token_instalacao(installation_id, permissoes=permissoes_pr)
        dono, nome = repo.split("/", 1)
        arvore_base = proposta["tree_sha"]
        entradas = []
        for arquivo, resumo in zip(arquivos, proposta["arquivos"], strict=True):
            bruto = arquivo["conteudo"].encode("utf-8")
            blob, _, _ = self._api(
                "POST",
                f"/repos/{dono}/{nome}/git/blobs",
                token=token,
                corpo={"content": base64.b64encode(bruto).decode("ascii"), "encoding": "base64"},
            )
            blob_sha = str(blob.get("sha") or "") if isinstance(blob, dict) else ""
            if not _RE_GIT_SHA.fullmatch(blob_sha):
                raise GitHubActionsError("O GitHub não devolveu o blob do arquivo preparado.")
            entradas.append({"path": resumo["caminho"], "mode": resumo["modo"], "type": "blob", "sha": blob_sha})
        nova_arvore, _, _ = self._api(
            "POST",
            f"/repos/{dono}/{nome}/git/trees",
            token=token,
            corpo={"base_tree": arvore_base, "tree": entradas},
        )
        sha_arvore = str(nova_arvore.get("sha") or "") if isinstance(nova_arvore, dict) else ""
        if not _RE_GIT_SHA.fullmatch(sha_arvore):
            raise GitHubActionsError("O GitHub não devolveu a árvore do commit.")
        commit, _, _ = self._api(
            "POST",
            f"/repos/{dono}/{nome}/git/commits",
            token=token,
            corpo={"message": titulo, "tree": sha_arvore, "parents": [sha_base_esperado]},
        )
        sha_commit = str(commit.get("sha") or "") if isinstance(commit, dict) else ""
        if not _RE_GIT_SHA.fullmatch(sha_commit):
            raise GitHubActionsError("O GitHub não devolveu o commit proposto.")
        ref_path = f"/repos/{dono}/{nome}/git/ref/heads/{quote(branch_base, safe='')}"
        ref, _, _ = self._api("GET", ref_path, token=token)
        objeto = ref.get("object") if isinstance(ref, dict) else None
        sha_branch_atual = str((objeto or {}).get("sha") or "") if isinstance(objeto, dict) else ""
        if sha_branch_atual != sha_base_esperado:
            raise GitHubActionsError("A branch base mudou durante a preparação. Nenhuma branch foi criada; prepare a proposta novamente.")
        self._api(
            "POST",
            f"/repos/{dono}/{nome}/git/refs",
            token=token,
            corpo={"ref": f"refs/heads/{branch_nova}", "sha": sha_commit},
        )
        try:
            pr, _, _ = self._api(
                "POST",
                f"/repos/{dono}/{nome}/pulls",
                token=token,
                corpo={"title": titulo, "body": corpo, "head": branch_nova, "base": branch_base, "draft": True},
            )
        except GitHubActionsError as exc:
            raise GitHubActionsError(
                f"A branch {branch_nova} e o commit foram criados, mas o GitHub não abriu o pull request. Confira a branch antes de repetir."
            ) from exc
        if not isinstance(pr, dict):
            raise GitHubActionsError("O GitHub devolveu dados inválidos do pull request; confira a branch antes de repetir.")
        numero = _tamanho_arquivo(pr.get("number", 0))
        if numero <= 0:
            raise GitHubActionsError("O GitHub não devolveu o número do pull request; confira a branch antes de repetir.")
        if pr.get("draft") is not True:
            raise GitHubActionsError("O GitHub não confirmou que o pull request está em rascunho; confira-o antes de prosseguir.")
        return {
            "numero": numero,
            "url": f"https://github.com/{dono}/{nome}/pull/{numero}",
            "branch": branch_nova,
            "rascunho": True,
            "arquivos": proposta["arquivos"],
        }

    def listar_secrets(self, installation_id: int, repo: str) -> list[dict[str, Any]]:
        repo = validar_repositorio(repo)
        token = self._token_instalacao(installation_id, permissoes=TOKEN_SECRETS_READ)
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
        token = self._token_instalacao(installation_id, permissoes=TOKEN_SECRETS_WRITE)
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
        token = self._token_instalacao(installation_id, permissoes=TOKEN_SECRETS_WRITE)
        dono, nome_repo = repo.split("/", 1)
        self._api(
            "DELETE",
            f"/repos/{dono}/{nome_repo}/actions/secrets/{nome}",
            token=token,
        )
        return {"repositorio": repo, "nome": nome, "apagado": True}
