"""Cofre cifrado e autorização OAuth multi-conta para o Google Drive.

O consentimento permite leitura e gestão de arquivos, conforme pedido do dono.
A interface deve exigir uma prévia e confirmação para qualquer escrita; exclusões
são sempre enviadas à lixeira. Refresh tokens ficam cifrados e nunca são devolvidos
pelas rotas públicas.
"""
from __future__ import annotations

import base64
import hashlib
import json
import os
import re
import secrets
import sys
import tempfile
import threading
import time
import uuid
from pathlib import Path
from typing import Any, Callable
from urllib.parse import urlencode, urlparse

import httpx
from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.scrypt import Scrypt

from . import dados

AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
TOKEN_URL = "https://oauth2.googleapis.com/token"
USERINFO_URL = "https://openidconnect.googleapis.com/v1/userinfo"
ESCOPO_METADATA = "https://www.googleapis.com/auth/drive.metadata.readonly"
ESCOPO_DRIVE = "https://www.googleapis.com/auth/drive"
ESCOPO_OPENID = "openid"
ESCOPO_EMAIL = "https://www.googleapis.com/auth/userinfo.email"
# Consentimento amplo pedido pelo dono: leitura de conteúdo e gestão de arquivos.
# A UI ainda exige prévia e confirmação separada para cada ação de escrita.
ESCOPO = (ESCOPO_OPENID, ESCOPO_EMAIL, ESCOPO_DRIVE)
REDIRECT_URI_PADRAO = "http://127.0.0.1:8000/api/drive/oauth/callback"
ROTULOS_PRINCIPAIS = {"pessoal", "jarvis_memoria", "jarvis_arquivos"}
MAX_CONTAS = 20
ROTULOS = ROTULOS_PRINCIPAIS | {f"conta_{numero}" for numero in range(4, MAX_CONTAS + 1)}
MAGIC = b"JARVIS-GOOGLE-DRIVE-VAULT\n"
SCHEMA = 1
KDF_N = 1 << 15
KDF_R = 8
KDF_P = 1
KEY_BYTES = 32
MIN_SENHA_CARACTERES = 6
SALT_BYTES = 16
NONCE_BYTES = 12
MAX_VAULT_BYTES = 256 * 1024
MAX_DRIVE_CONTEUDO_BYTES = 16 * 1024 * 1024
MAX_SYNC_BYTES = 8 * 1024 * 1024
ARQUIVO_COFRE_COMPARTILHADO = "jarvis-shared-vault.enc"
ARQUIVO_DADOS_COMPARTILHADOS = "jarvis-shared-data.enc"
GOOGLE_FOLDER_MIME = "application/vnd.google-apps.folder"
SYNC_FOLDER_NAME = "JARVIS-SYNC-TEST"
AAD = b"JARVIS-GOOGLE-DRIVE-VAULT\x00schema=1"
GOOGLE_EXPORT_MIME = {
    "application/vnd.google-apps.document": "text/plain",
    "application/vnd.google-apps.spreadsheet": "text/csv",
    "application/vnd.google-apps.presentation": "application/pdf",
    "application/vnd.google-apps.drawing": "application/pdf",
}


class DriveOAuthError(ValueError):
    """Erro seguro sem expor access/refresh token ou corpo OAuth bruto."""


def extrair_cliente_oauth_json(conteudo: bytes) -> tuple[str, str]:
    """Valida o JSON Web OAuth baixado do Google sem refletir seus segredos."""
    if not isinstance(conteudo, bytes) or not conteudo or len(conteudo) > 64 * 1024:
        raise DriveOAuthError("Selecione o arquivo JSON OAuth do Google (máximo 64 KB).")
    try:
        documento = json.loads(conteudo.decode("utf-8-sig"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        raise DriveOAuthError("O arquivo escolhido não é um JSON OAuth válido do Google.") from None
    if not isinstance(documento, dict) or not isinstance(documento.get("web"), dict):
        raise DriveOAuthError("Escolha o JSON do cliente OAuth do tipo Aplicativo da Web.")
    web = documento["web"]
    client_id = web.get("client_id")
    client_secret = web.get("client_secret")
    redirects = web.get("redirect_uris")
    if (
        not isinstance(client_id, str)
        or not client_id.endswith(".apps.googleusercontent.com")
        or not re.fullmatch(r"[A-Za-z0-9._-]{20,512}", client_id)
        or not isinstance(client_secret, str)
        or not re.fullmatch(r"[A-Za-z0-9._-]{8,512}", client_secret)
    ):
        raise DriveOAuthError("O JSON não contém um Client ID e Client Secret válidos.")
    if not isinstance(redirects, list) or REDIRECT_URI_PADRAO not in redirects:
        raise DriveOAuthError("O JSON não inclui o callback local autorizado do JARVIS. Confira a URI de redirecionamento no Google Cloud.")
    return client_id, client_secret


def caminho_config_oauth_local(base: Path | str | None = None) -> Path:
    """Localiza a configuração no perfil local, fora da pasta sincronizada do JARVIS."""
    if base is not None:
        raiz = Path(base).expanduser()
    elif os.name == "nt":
        raiz = Path(os.getenv("LOCALAPPDATA") or (Path.home() / "AppData" / "Local"))
        raiz = raiz / "JARVIS"
    elif sys.platform == "darwin":
        raiz = Path.home() / "Library" / "Application Support" / "JARVIS"
    else:
        raiz = Path(os.getenv("XDG_CONFIG_HOME") or (Path.home() / ".config")) / "JARVIS"
    return raiz / "google-drive-oauth.json"


def gravar_cliente_oauth_local(caminho: Path | str, client_id: str, client_secret: str) -> None:
    """Guarda o cliente OAuth no perfil local do usuário, não no projeto sincronizável."""
    if (
        not isinstance(client_id, str)
        or not re.fullmatch(r"[A-Za-z0-9._-]{20,512}", client_id)
        or not isinstance(client_secret, str)
        or not re.fullmatch(r"[A-Za-z0-9._-]{8,512}", client_secret)
    ):
        raise DriveOAuthError("As credenciais OAuth não passaram na validação local.")
    destino = Path(caminho)
    documento = json.dumps({"web": {
        "client_id": client_id,
        "client_secret": client_secret,
        "redirect_uris": [REDIRECT_URI_PADRAO],
    }}, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    try:
        destino.parent.mkdir(parents=True, exist_ok=True)
        try:
            os.chmod(destino.parent, 0o700)
        except OSError:
            pass
        fd, temporario_nome = tempfile.mkstemp(prefix=".jarvis-drive-oauth-", suffix=".tmp", dir=destino.parent)
        temporario = Path(temporario_nome)
        try:
            try:
                os.fchmod(fd, 0o600)
            except (AttributeError, OSError):
                pass
            with os.fdopen(fd, "wb") as arquivo:
                arquivo.write(documento)
            try:
                os.chmod(temporario, 0o600)
            except OSError:
                pass
            os.replace(temporario, destino)
            try:
                os.chmod(destino, 0o600)
            except OSError:
                pass
        finally:
            try:
                temporario.unlink(missing_ok=True)
            except OSError:
                pass
    except OSError:
        raise DriveOAuthError("Não consegui salvar as credenciais no perfil local deste usuário. Nenhum valor foi exibido.") from None


def carregar_cliente_oauth_local(caminho: Path | str) -> tuple[str, str] | None:
    """Lê credenciais importadas do perfil local; arquivo inválido não impede subir a API."""
    origem = Path(caminho)
    try:
        conteudo = origem.read_bytes()
    except OSError:
        return None
    try:
        return extrair_cliente_oauth_json(conteudo)
    except DriveOAuthError:
        return None


def caminho_cofre(raiz: Path | None = None) -> Path:
    definido = (os.getenv("JARVIS_GOOGLE_DRIVE_VAULT_PATH") or "").strip()
    if definido:
        return Path(definido).expanduser()
    return (raiz or dados.raiz()) / "google-drive" / "drive-vault.enc"


def _b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).decode("ascii").rstrip("=")


def _unb64(texto: Any) -> bytes:
    if not isinstance(texto, str) or len(texto) > MAX_VAULT_BYTES * 2:
        raise DriveOAuthError("O cofre cifrado está inválido.")
    try:
        return base64.urlsafe_b64decode(texto + "=" * (-len(texto) % 4))
    except (ValueError, TypeError) as exc:
        raise DriveOAuthError("O cofre cifrado está inválido.") from exc


def _derivar(senha: str, salt: bytes) -> bytes:
    return Scrypt(salt=salt, length=KEY_BYTES, n=KDF_N, r=KDF_R, p=KDF_P).derive(senha.encode("utf-8"))


def _json(dados_: Any) -> bytes:
    return json.dumps(dados_, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")


def mascarar_email(email: str) -> str:
    local, separador, dominio = email.partition("@")
    if not separador:
        return "conta Google"
    return f"{local[:1]}…@{dominio}"


def _validar_dados(valor: Any) -> dict[str, Any]:
    if not isinstance(valor, dict) or valor.get("schema") != SCHEMA or not isinstance(valor.get("contas"), list):
        raise DriveOAuthError("O conteúdo do cofre Google Drive não é compatível.")
    contas: list[dict[str, Any]] = []
    rotulos: set[str] = set()
    emails: set[str] = set()
    for item in valor["contas"]:
        if not isinstance(item, dict):
            raise DriveOAuthError("O conteúdo do cofre Google Drive está inválido.")
        rotulo = item.get("rotulo")
        email = item.get("email")
        refresh = item.get("refresh_token")
        conta_id = item.get("id")
        escopos = item.get("escopos")
        criada = item.get("conectada_em")
        if (
            rotulo not in ROTULOS
            or not isinstance(email, str)
            or not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", email)
            or not isinstance(refresh, str)
            or not refresh
            or len(refresh) > 8192
            or not isinstance(conta_id, str)
            or not re.fullmatch(r"[a-f0-9-]{36}", conta_id)
            or not isinstance(escopos, list)
            or any(not isinstance(scope, str) for scope in escopos)
            or not isinstance(criada, str)
        ):
            raise DriveOAuthError("O conteúdo do cofre Google Drive está inválido.")
        if rotulo in rotulos or email.casefold() in emails:
            raise DriveOAuthError("O cofre contém contas ou rótulos repetidos.")
        rotulos.add(rotulo)
        emails.add(email.casefold())
        contas.append({
            "id": conta_id,
            "rotulo": rotulo,
            "email": email,
            "refresh_token": refresh,
            "escopos": escopos,
            "conectada_em": criada,
        })
    if len(contas) > MAX_CONTAS:
        raise DriveOAuthError("O cofre contém mais contas do que o limite permitido.")
    return {"schema": SCHEMA, "contas": contas}


class GoogleDriveVault:
    """Cofre de refresh tokens, cifrado em repouso e bloqueado no início."""

    def __init__(self, path: Path | str) -> None:
        self.path = Path(path).expanduser()
        self._lock = threading.RLock()
        self._key: bytes | None = None
        self._salt: bytes | None = None
        self._data: dict[str, Any] | None = None

    @property
    def existe(self) -> bool:
        return self.path.is_file()

    @property
    def desbloqueado(self) -> bool:
        with self._lock:
            return self._key is not None and self._data is not None

    @staticmethod
    def _senha(senha: str) -> str:
        if not isinstance(senha, str) or len(senha) < MIN_SENHA_CARACTERES or len(senha) > 1024:
            raise DriveOAuthError("Use uma frase-senha de pelo menos 6 caracteres.")
        return senha

    def _gravar(self) -> None:
        if self._key is None or self._salt is None or self._data is None:
            raise DriveOAuthError("Desbloqueie o cofre antes de alterar contas.")
        nonce = secrets.token_bytes(NONCE_BYTES)
        cifra = AESGCM(self._key).encrypt(nonce, _json(self._data), AAD)
        envelope = {
            "schema": SCHEMA, "kdf": "scrypt", "n": KDF_N, "r": KDF_R, "p": KDF_P,
            "cipher": "AES-256-GCM", "salt": _b64(self._salt), "nonce": _b64(nonce),
            "ciphertext": _b64(cifra),
        }
        blob = MAGIC + _json(envelope)
        if len(blob) > MAX_VAULT_BYTES:
            raise DriveOAuthError("O cofre Google Drive excedeu o tamanho permitido.")
        pasta = self.path.parent
        try:
            pasta.mkdir(parents=True, exist_ok=True)
            try:
                os.chmod(pasta, 0o700)
            except OSError:
                pass
            fd, tmp = tempfile.mkstemp(prefix=".drive-vault-", suffix=".tmp", dir=pasta)
            try:
                try:
                    os.fchmod(fd, 0o600)
                except (AttributeError, OSError):
                    pass
                with os.fdopen(fd, "wb") as out:
                    out.write(blob)
                    out.flush()
                    os.fsync(out.fileno())
                os.replace(tmp, self.path)
                try:
                    os.chmod(self.path, 0o600)
                except OSError:
                    pass
            except Exception:
                try:
                    os.close(fd)
                except OSError:
                    pass
                try:
                    os.unlink(tmp)
                except OSError:
                    pass
                raise
        except OSError as exc:
            raise DriveOAuthError("Não consegui gravar o cofre cifrado no disco local.") from exc

    def criar(self, senha: str) -> dict[str, Any]:
        senha = self._senha(senha)
        with self._lock:
            if self.existe:
                raise DriveOAuthError("O cofre já existe; desbloqueie-o para continuar.")
            self._salt = secrets.token_bytes(SALT_BYTES)
            self._key = _derivar(senha, self._salt)
            self._data = {"schema": SCHEMA, "contas": []}
            self._gravar()
        return self.estado()

    def desbloquear(self, senha: str) -> dict[str, Any]:
        senha = self._senha(senha)
        with self._lock:
            try:
                blob = self.path.read_bytes()
                if len(blob) > MAX_VAULT_BYTES or not blob.startswith(MAGIC):
                    raise DriveOAuthError("O arquivo não é um cofre Google Drive JARVIS válido.")
                envelope = json.loads(blob[len(MAGIC):].decode("utf-8"))
                if (
                    envelope.get("schema") != SCHEMA or envelope.get("kdf") != "scrypt"
                    or envelope.get("cipher") != "AES-256-GCM" or envelope.get("n") != KDF_N
                    or envelope.get("r") != KDF_R or envelope.get("p") != KDF_P
                ):
                    raise DriveOAuthError("O formato do cofre Google Drive não é compatível.")
                salt, nonce, ciphertext = _unb64(envelope.get("salt")), _unb64(envelope.get("nonce")), _unb64(envelope.get("ciphertext"))
                if len(salt) != SALT_BYTES or len(nonce) != NONCE_BYTES or not ciphertext:
                    raise DriveOAuthError("O cofre Google Drive está incompleto.")
                chave = _derivar(senha, salt)
                claro = AESGCM(chave).decrypt(nonce, ciphertext, AAD)
                data = _validar_dados(json.loads(claro.decode("utf-8")))
            except DriveOAuthError:
                raise
            except (InvalidTag, ValueError, TypeError, UnicodeDecodeError, json.JSONDecodeError, OSError) as exc:
                raise DriveOAuthError("Senha incorreta ou cofre Google Drive inválido.") from exc
            self._key, self._salt, self._data = chave, salt, data
        return self.estado()

    def bloquear(self) -> dict[str, Any]:
        with self._lock:
            self._key = None
            self._salt = None
            self._data = None
        return self.estado()

    def backup_criptografado(self) -> bytes:
        with self._lock:
            try:
                blob = self.path.read_bytes()
            except OSError as exc:
                raise DriveOAuthError("Não encontrei um cofre para sincronizar.") from exc
        if len(blob) > MAX_VAULT_BYTES or not blob.startswith(MAGIC):
            raise DriveOAuthError("O cofre local não é um backup criptografado válido.")
        return blob

    def restaurar_backup(self, blob: bytes, senha: str) -> dict[str, Any]:
        senha = self._senha(senha)
        if not isinstance(blob, bytes) or not blob or len(blob) > MAX_VAULT_BYTES or not blob.startswith(MAGIC):
            raise DriveOAuthError("O backup do cofre está inválido ou excede o limite.")
        temporary = self.path.with_name(f".{self.path.name}.{secrets.token_hex(8)}.restore")
        try:
            temporary.parent.mkdir(parents=True, exist_ok=True)
            temporary.write_bytes(blob)
            try:
                os.chmod(temporary, 0o600)
            except OSError:
                pass
            candidato = GoogleDriveVault(temporary)
            candidato.desbloquear(senha)
            with self._lock:
                os.replace(temporary, self.path)
                try:
                    os.chmod(self.path, 0o600)
                except OSError:
                    pass
                self._key, self._salt, self._data = candidato._key, candidato._salt, candidato._data
        except DriveOAuthError:
            raise
        except OSError as exc:
            raise DriveOAuthError("Não consegui restaurar o cofre cifrado neste dispositivo.") from exc
        finally:
            try:
                temporary.unlink(missing_ok=True)
            except OSError:
                pass
        return self.estado()

    def _contas(self) -> list[dict[str, Any]]:
        if self._data is None or self._key is None:
            raise DriveOAuthError("Desbloqueie o cofre para usar as contas Google.")
        return self._data["contas"]

    def adicionar(self, conta: dict[str, Any]) -> dict[str, Any]:
        with self._lock:
            contas = self._contas()
            limpas = _validar_dados({"schema": SCHEMA, "contas": [*contas, conta]})["contas"]
            self._data = {"schema": SCHEMA, "contas": limpas}
            self._gravar()
        return self.estado()

    def remover(self, conta_id: str) -> dict[str, Any]:
        with self._lock:
            contas = self._contas()
            encontrados = [item for item in contas if item["id"] == conta_id]
            if not encontrados:
                raise DriveOAuthError("A conta selecionada não está conectada neste JARVIS.")
            self._data = {"schema": SCHEMA, "contas": [item for item in contas if item["id"] != conta_id]}
            self._gravar()
        return self.estado()

    def token_renovacao(self, conta_id: str) -> str:
        with self._lock:
            conta = next((item for item in self._contas() if item["id"] == conta_id), None)
            if conta is None:
                raise DriveOAuthError("A conta selecionada não está conectada neste JARVIS.")
            return str(conta["refresh_token"])

    def escopos_conta(self, conta_id: str) -> list[str]:
        with self._lock:
            conta = next((item for item in self._contas() if item["id"] == conta_id), None)
            if conta is None:
                raise DriveOAuthError("A conta selecionada não está conectada neste JARVIS.")
            return list(conta["escopos"])

    def estado(self) -> dict[str, Any]:
        with self._lock:
            contas = self._data["contas"] if self._data is not None else []
            return {
                "existe": self.existe,
                "desbloqueado": self._key is not None,
                "contas": [
                    {"id": item["id"], "rotulo": item["rotulo"], "email_mascarado": mascarar_email(item["email"]), "escopos": list(item["escopos"])}
                    for item in contas
                ],
                "limite": MAX_CONTAS,
            }


def inventariar_metadados(
    access_token: str,
    *,
    max_arquivos: int = 20_000,
    get: Callable[..., Any] | None = None,
) -> dict[str, Any]:
    """Lista metadados Drive sem baixar conteúdo, limitada para não travar o PC."""
    if not isinstance(access_token, str) or not access_token or len(access_token) > 8192:
        raise DriveOAuthError("A sessão de leitura Google não está disponível.")
    if not isinstance(max_arquivos, int) or isinstance(max_arquivos, bool) or not 1 <= max_arquivos <= 100_000:
        raise DriveOAuthError("O limite do inventário precisa ficar entre 1 e 100 000 arquivos.")
    enviar = get or httpx.get
    campos = "nextPageToken,incompleteSearch,files(id,name,mimeType,size,md5Checksum,parents,createdTime,modifiedTime,trashed)"
    arquivos: list[dict[str, Any]] = []
    pagina = ""
    incompleta = False
    try:
        while len(arquivos) < max_arquivos:
            tamanho_pagina = min(1000, max_arquivos - len(arquivos))
            params: dict[str, Any] = {
                "q": "trashed = false",
                "corpora": "user",
                "spaces": "drive",
                "pageSize": tamanho_pagina,
                "orderBy": "folder,name",
                "includeItemsFromAllDrives": "true",
                "supportsAllDrives": "true",
                "fields": campos,
            }
            if pagina:
                params["pageToken"] = pagina
            resposta = enviar(
                "https://www.googleapis.com/drive/v3/files",
                headers={"Authorization": f"Bearer {access_token}"},
                params=params,
                timeout=30,
            )
            resposta.raise_for_status()
            dados_resposta = resposta.json()
            if not isinstance(dados_resposta, dict) or not isinstance(dados_resposta.get("files", []), list):
                raise DriveOAuthError("O Google devolveu uma listagem de metadados inválida.")
            arquivos.extend(item for item in dados_resposta.get("files", []) if isinstance(item, dict))
            proxima = dados_resposta.get("nextPageToken")
            incompleta = incompleta or bool(dados_resposta.get("incompleteSearch"))
            if not isinstance(proxima, str) or not proxima:
                pagina = ""
                break
            pagina = proxima
    except DriveOAuthError:
        raise
    except (httpx.HTTPError, ValueError, TypeError) as exc:
        raise DriveOAuthError("O Google não permitiu concluir o inventário. Confira o consentimento e tente novamente.") from exc
    return {
        "arquivos": arquivos,
        "quantidade": len(arquivos),
        "truncado": bool(pagina),
        "busca_incompleta": incompleta,
        "somente_metadados": True,
    }


def _validar_token_e_id(access_token: str, file_id: str) -> str:
    if not isinstance(access_token, str) or not access_token or len(access_token) > 8192:
        raise DriveOAuthError("A sessão Google não está disponível.")
    if not isinstance(file_id, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,256}", file_id):
        raise DriveOAuthError("O arquivo selecionado não é válido.")
    return file_id


def criar_ou_obter_pasta_sincronizacao(
    access_token: str,
    *,
    get: Callable[..., Any] | None = None,
    post: Callable[..., Any] | None = None,
) -> dict[str, Any]:
    """Cria uma única pasta de sync na raiz do Meu Drive, ou reutiliza a existente."""
    if not isinstance(access_token, str) or not access_token or len(access_token) > 8192:
        raise DriveOAuthError("A sessão Google não está disponível para criar a pasta.")
    token = access_token
    buscar = get or httpx.get
    criar = post or httpx.post
    try:
        resposta = buscar(
            "https://www.googleapis.com/drive/v3/files",
            headers={"Authorization": f"Bearer {token}"},
            params={
                "q": "'root' in parents and name = 'JARVIS-SYNC-TEST' and "
                f"mimeType = '{GOOGLE_FOLDER_MIME}' and trashed = false",
                "fields": "files(id,name,mimeType,parents,trashed)",
                "pageSize": 10,
                "supportsAllDrives": "true",
                "includeItemsFromAllDrives": "true",
            },
            timeout=20,
        )
        resposta.raise_for_status()
        payload = resposta.json()
        pastas = payload.get("files") if isinstance(payload, dict) else None
        if not isinstance(pastas, list):
            raise DriveOAuthError("O Google devolveu uma lista de pastas inválida.")
        if len(pastas) > 1:
            raise DriveOAuthError("Há várias pastas JARVIS-SYNC-TEST na raiz. Escolha uma delas no inventário; não criei outra.")
        if pastas:
            pasta = pastas[0]
            folder_id = str(pasta.get("id") or "") if isinstance(pasta, dict) else ""
            if not re.fullmatch(r"[A-Za-z0-9_-]{1,256}", folder_id):
                raise DriveOAuthError("A pasta encontrada não tem um identificador válido.")
            return {"id": folder_id, "nome": SYNC_FOLDER_NAME, "criada": False}

        resposta = criar(
            "https://www.googleapis.com/drive/v3/files",
            headers={"Authorization": f"Bearer {token}"},
            json={"name": SYNC_FOLDER_NAME, "mimeType": GOOGLE_FOLDER_MIME, "parents": ["root"]},
            params={"fields": "id,name,mimeType", "supportsAllDrives": "true"},
            timeout=20,
        )
        resposta.raise_for_status()
        criada = resposta.json()
        folder_id = str(criada.get("id") or "") if isinstance(criada, dict) else ""
        if (not re.fullmatch(r"[A-Za-z0-9_-]{1,256}", folder_id)
                or criada.get("name") != SYNC_FOLDER_NAME
                or criada.get("mimeType") != GOOGLE_FOLDER_MIME):
            raise DriveOAuthError("O Google não confirmou a pasta de sincronização criada.")
        return {"id": folder_id, "nome": SYNC_FOLDER_NAME, "criada": True}
    except DriveOAuthError:
        raise
    except (httpx.HTTPError, ValueError, TypeError) as exc:
        raise DriveOAuthError("Não consegui criar ou localizar a pasta JARVIS-SYNC-TEST no Meu Drive.") from exc


def obter_metadados_arquivo(
    access_token: str,
    file_id: str,
    *,
    get: Callable[..., Any] | None = None,
) -> dict[str, Any]:
    """Busca metadados de um item para montar uma proposta antes de alterá-lo."""
    file_id = _validar_token_e_id(access_token, file_id)
    enviar = get or httpx.get
    try:
        resposta = enviar(
            f"https://www.googleapis.com/drive/v3/files/{file_id}",
            headers={"Authorization": f"Bearer {access_token}"},
            params={"supportsAllDrives": "true", "fields": "id,name,mimeType,size,md5Checksum,parents,trashed,modifiedTime"},
            timeout=20,
        )
        resposta.raise_for_status()
        dados_resposta = resposta.json()
        if not isinstance(dados_resposta, dict) or dados_resposta.get("id") != file_id:
            raise DriveOAuthError("O Google não confirmou o arquivo selecionado.")
        return dados_resposta
    except DriveOAuthError:
        raise
    except (httpx.HTTPError, ValueError, TypeError) as exc:
        raise DriveOAuthError("Não consegui consultar esse arquivo do Drive.") from exc


def baixar_conteudo_arquivo(
    access_token: str,
    file_id: str,
    *,
    max_bytes: int = MAX_DRIVE_CONTEUDO_BYTES,
    get: Callable[..., Any] | None = None,
) -> dict[str, Any]:
    """Lê o conteúdo sob teto explícito; Google Docs nativos são exportados."""
    file_id = _validar_token_e_id(access_token, file_id)
    if not isinstance(max_bytes, int) or isinstance(max_bytes, bool) or not 1 <= max_bytes <= MAX_DRIVE_CONTEUDO_BYTES:
        raise DriveOAuthError("O limite de leitura está fora do intervalo permitido.")
    meta = obter_metadados_arquivo(access_token, file_id, get=get)
    if meta.get("trashed") is True or meta.get("mimeType") == GOOGLE_FOLDER_MIME:
        raise DriveOAuthError("Pastas e itens na lixeira não têm conteúdo para ler.")
    mime_drive = str(meta.get("mimeType") or "application/octet-stream")
    export_mime = GOOGLE_EXPORT_MIME.get(mime_drive)
    if mime_drive.startswith("application/vnd.google-apps.") and not export_mime:
        raise DriveOAuthError("Este tipo de arquivo Google ainda não pode ser exportado pelo JARVIS.")
    enviar = get or httpx.get
    endpoint = (
        f"https://www.googleapis.com/drive/v3/files/{file_id}/export"
        if export_mime else f"https://www.googleapis.com/drive/v3/files/{file_id}"
    )
    params = {"mimeType": export_mime} if export_mime else {"alt": "media"}
    try:
        resposta = enviar(endpoint, headers={"Authorization": f"Bearer {access_token}"}, params=params, timeout=30)
        resposta.raise_for_status()
        conteudo = bytes(resposta.content)
        if len(conteudo) > max_bytes:
            raise DriveOAuthError(f"O arquivo excede o limite de leitura de {max_bytes} bytes.")
        mime = str(getattr(resposta, "headers", {}).get("content-type") or export_mime or mime_drive).split(";", 1)[0]
        return {"id": file_id, "nome": str(meta.get("name") or "Arquivo"), "mime_type": mime, "bytes": conteudo}
    except DriveOAuthError:
        raise
    except (httpx.HTTPError, ValueError, TypeError) as exc:
        raise DriveOAuthError("Não consegui ler o conteúdo desse arquivo do Drive.") from exc


def mover_arquivo_drive(
    access_token: str,
    file_id: str,
    pasta_destino_id: str,
    *,
    get: Callable[..., Any] | None = None,
    patch: Callable[..., Any] | None = None,
) -> dict[str, Any]:
    """Move um único item; o chamador só pode executar após consumir confirmação."""
    file_id = _validar_token_e_id(access_token, file_id)
    pasta_destino_id = _validar_token_e_id(access_token, pasta_destino_id)
    origem = obter_metadados_arquivo(access_token, file_id, get=get)
    destino = obter_metadados_arquivo(access_token, pasta_destino_id, get=get)
    if origem.get("trashed") is True:
        raise DriveOAuthError("Não movi o item: ele já está na lixeira.")
    if destino.get("mimeType") != GOOGLE_FOLDER_MIME or destino.get("trashed") is True:
        raise DriveOAuthError("A pasta de destino não é válida ou está na lixeira.")
    pais = [str(item) for item in origem.get("parents", []) if isinstance(item, str) and item]
    if pasta_destino_id in pais:
        raise DriveOAuthError("O arquivo já está nessa pasta.")
    enviar = patch or httpx.patch
    try:
        resposta = enviar(
            f"https://www.googleapis.com/drive/v3/files/{file_id}",
            headers={"Authorization": f"Bearer {access_token}"},
            params={
                "addParents": pasta_destino_id,
                "removeParents": ",".join(pais),
                "supportsAllDrives": "true",
                "fields": "id,name,parents,trashed",
            },
            json={},
            timeout=20,
        )
        resposta.raise_for_status()
        return {"id": file_id, "nome": str(origem.get("name") or "Arquivo"), "pasta_destino_id": pasta_destino_id}
    except DriveOAuthError:
        raise
    except (httpx.HTTPError, ValueError, TypeError) as exc:
        raise DriveOAuthError("Não consegui mover o arquivo. Nenhuma outra ação foi feita.") from exc


def copiar_arquivo_entre_contas_drive(
    access_token_destino: str,
    file_id: str,
    pasta_destino_id: str,
    *,
    get: Callable[..., Any] | None = None,
    post: Callable[..., Any] | None = None,
) -> dict[str, Any]:
    """Pede ao Google uma cópia interna para outra conta; nunca baixa o conteúdo."""
    file_id = _validar_token_e_id(access_token_destino, file_id)
    pasta_destino_id = _validar_token_e_id(access_token_destino, pasta_destino_id)
    origem = obter_metadados_arquivo(access_token_destino, file_id, get=get)
    if origem.get("trashed") is True or origem.get("mimeType") == GOOGLE_FOLDER_MIME:
        raise DriveOAuthError("Escolha um arquivo ativo, não uma pasta ou item na lixeira.")
    destino = obter_metadados_arquivo(access_token_destino, pasta_destino_id, get=get)
    if destino.get("trashed") is True or destino.get("mimeType") != GOOGLE_FOLDER_MIME:
        raise DriveOAuthError("A pasta selecionada na conta destino não é válida.")
    enviar = post or httpx.post
    try:
        resposta = enviar(
            f"https://www.googleapis.com/drive/v3/files/{file_id}/copy",
            headers={"Authorization": f"Bearer {access_token_destino}"},
            params={"supportsAllDrives": "true", "fields": "id,name,mimeType,size,md5Checksum,parents,trashed"},
            json={"name": str(origem.get("name") or "Arquivo"), "parents": [pasta_destino_id]},
            timeout=60,
        )
        resposta.raise_for_status()
        copiado = resposta.json()
        novo_id = copiado.get("id") if isinstance(copiado, dict) else None
        pais = copiado.get("parents") if isinstance(copiado, dict) else None
        if not isinstance(novo_id, str) or not novo_id or novo_id == file_id or not isinstance(pais, list) or pasta_destino_id not in pais:
            raise DriveOAuthError("O Google não confirmou a cópia na pasta destino; confira o inventário antes de tentar novamente.")
        tamanho_origem = int(origem["size"]) if str(origem.get("size") or "").isdigit() else None
        tamanho_copiado = int(copiado["size"]) if str(copiado.get("size") or "").isdigit() else None
        hash_origem = str(origem.get("md5Checksum") or "")
        hash_copiado = str(copiado.get("md5Checksum") or "")
        mime_origem = str(origem.get("mimeType") or "")
        mime_copiado = str(copiado.get("mimeType") or mime_origem)
        verificacao = "metadados_sem_hash"
        if hash_origem and hash_copiado:
            verificacao = "md5_tamanho_mime" if (
                hash_origem == hash_copiado and tamanho_origem == tamanho_copiado and mime_origem == mime_copiado
            ) else "divergente"
        return {
            "id": novo_id,
            "nome": str(copiado.get("name") or origem.get("name") or "Arquivo"),
            "mime_type": mime_copiado,
            "tamanho": tamanho_copiado,
            "md5_checksum": hash_copiado,
            "pasta_destino_id": pasta_destino_id,
            "na_lixeira": copiado.get("trashed") is True,
            "verificacao": verificacao,
        }
    except DriveOAuthError:
        raise
    except (httpx.HTTPError, ValueError, TypeError, KeyError) as exc:
        raise DriveOAuthError("Não consegui pedir ao Google para copiar o arquivo na conta destino.") from exc


def enviar_para_lixeira_drive(
    access_token: str,
    file_id: str,
    *,
    get: Callable[..., Any] | None = None,
    patch: Callable[..., Any] | None = None,
) -> dict[str, Any]:
    """Marca um item como na lixeira; nunca executa exclusão permanente."""
    file_id = _validar_token_e_id(access_token, file_id)
    meta = obter_metadados_arquivo(access_token, file_id, get=get)
    if meta.get("trashed") is True:
        raise DriveOAuthError("O item já está na lixeira.")
    enviar = patch or httpx.patch
    try:
        resposta = enviar(
            f"https://www.googleapis.com/drive/v3/files/{file_id}",
            headers={"Authorization": f"Bearer {access_token}"},
            params={"supportsAllDrives": "true", "fields": "id,name,trashed"},
            json={"trashed": True},
            timeout=20,
        )
        resposta.raise_for_status()
        return {"id": file_id, "nome": str(meta.get("name") or "Arquivo"), "na_lixeira": True}
    except DriveOAuthError:
        raise
    except (httpx.HTTPError, ValueError, TypeError) as exc:
        raise DriveOAuthError("Não consegui enviar o arquivo à lixeira.") from exc


class GoogleDriveSharedStore:
    """Arquivos cifrados limitados a dois nomes numa pasta escolhida pelo usuário."""

    BASE_FILES = "https://www.googleapis.com/drive/v3/files"
    BASE_UPLOAD = "https://www.googleapis.com/upload/drive/v3/files"

    def __init__(
        self,
        *,
        get: Callable[..., Any] | None = None,
        post: Callable[..., Any] | None = None,
        patch: Callable[..., Any] | None = None,
    ) -> None:
        self._get = get or httpx.get
        self._post = post or httpx.post
        self._patch = patch or httpx.patch

    @staticmethod
    def _token(access_token: str) -> str:
        if not isinstance(access_token, str) or not access_token or len(access_token) > 8192:
            raise DriveOAuthError("A sessão Google não está disponível para sincronizar.")
        return access_token

    def _arquivo(self, access_token: str, nome: str, pasta_id: str) -> dict[str, Any] | None:
        token = self._token(access_token)
        pasta_id = _validar_token_e_id(access_token, pasta_id)
        if nome not in {ARQUIVO_COFRE_COMPARTILHADO, ARQUIVO_DADOS_COMPARTILHADOS}:
            raise DriveOAuthError("O nome do arquivo compartilhado não é permitido.")
        try:
            resposta = self._get(
                self.BASE_FILES,
                headers={"Authorization": f"Bearer {token}"},
                params={
                    "spaces": "drive",
                    "q": f"'{pasta_id}' in parents and name = '{nome}' and trashed = false",
                    "fields": "files(id,name,modifiedTime,size,md5Checksum)",
                    "pageSize": 10,
                },
                timeout=20,
            )
            resposta.raise_for_status()
            payload = resposta.json()
            arquivos = payload.get("files") if isinstance(payload, dict) else None
            if not isinstance(arquivos, list):
                raise DriveOAuthError("O Google devolveu uma lista de sincronização inválida.")
            if len(arquivos) > 1:
                raise DriveOAuthError("Há mais de uma cópia compartilhada no Drive; não alterei nenhuma.")
            return arquivos[0] if arquivos else None
        except DriveOAuthError:
            raise
        except (httpx.HTTPError, ValueError, TypeError) as exc:
            raise DriveOAuthError("Não consegui consultar a área compartilhada do Drive.") from exc

    def baixar(self, access_token: str, nome: str, pasta_id: str, *, max_bytes: int = MAX_SYNC_BYTES) -> bytes | None:
        registro = self._arquivo(access_token, nome, pasta_id)
        if registro is None:
            return None
        file_id = str(registro.get("id") or "")
        if not re.fullmatch(r"[A-Za-z0-9_-]{1,256}", file_id):
            raise DriveOAuthError("O arquivo compartilhado não tem um identificador válido.")
        try:
            resposta = self._get(
                f"{self.BASE_FILES}/{file_id}",
                headers={"Authorization": f"Bearer {self._token(access_token)}"},
                params={"alt": "media"},
                timeout=30,
            )
            resposta.raise_for_status()
            conteudo = bytes(resposta.content)
            if len(conteudo) > max_bytes:
                raise DriveOAuthError("O arquivo compartilhado excede o limite permitido.")
            return conteudo
        except DriveOAuthError:
            raise
        except (httpx.HTTPError, ValueError, TypeError) as exc:
            raise DriveOAuthError("Não consegui baixar o arquivo cifrado do Drive.") from exc

    def salvar(self, access_token: str, nome: str, pasta_id: str, conteudo: bytes) -> dict[str, Any]:
        if not isinstance(conteudo, bytes) or not conteudo or len(conteudo) > MAX_SYNC_BYTES:
            raise DriveOAuthError("O arquivo cifrado excede o limite de sincronização.")
        pasta_id = _validar_token_e_id(access_token, pasta_id)
        registro = self._arquivo(access_token, nome, pasta_id)
        headers = {"Authorization": f"Bearer {self._token(access_token)}", "Content-Type": "application/octet-stream"}
        try:
            if registro is not None:
                file_id = str(registro.get("id") or "")
                if not re.fullmatch(r"[A-Za-z0-9_-]{1,256}", file_id):
                    raise DriveOAuthError("O arquivo compartilhado não tem um identificador válido.")
                resposta = self._patch(
                    f"{self.BASE_UPLOAD}/{file_id}",
                    headers=headers,
                    params={"uploadType": "media", "fields": "id,name,modifiedTime,md5Checksum"},
                    content=conteudo,
                    timeout=30,
                )
            else:
                metadados = json.dumps({"name": nome, "parents": [pasta_id]}, separators=(",", ":"))
                boundary = f"jarvis_{secrets.token_hex(16)}"
                corpo = (
                    f"--{boundary}\r\nContent-Type: application/json; charset=UTF-8\r\n\r\n{metadados}\r\n"
                    f"--{boundary}\r\nContent-Type: application/octet-stream\r\nContent-Transfer-Encoding: base64\r\n\r\n"
                ).encode("ascii") + base64.b64encode(conteudo) + f"\r\n--{boundary}--\r\n".encode("ascii")
                resposta = self._post(
                    self.BASE_UPLOAD,
                    headers={
                        "Authorization": f"Bearer {self._token(access_token)}",
                        "Content-Type": f"multipart/related; boundary={boundary}",
                    },
                    params={"uploadType": "multipart", "fields": "id,name,modifiedTime,md5Checksum"},
                    content=corpo,
                    timeout=30,
                )
            resposta.raise_for_status()
            payload = resposta.json()
            if not isinstance(payload, dict) or not payload.get("id"):
                raise DriveOAuthError("O Google não confirmou o arquivo cifrado.")
            return {"id": str(payload["id"]), "nome": nome, "modified_time": str(payload.get("modifiedTime") or "")}
        except DriveOAuthError:
            raise
        except (httpx.HTTPError, ValueError, TypeError) as exc:
            raise DriveOAuthError("Não consegui salvar o arquivo cifrado no Drive.") from exc


class GoogleDriveActionProposals:
    """Confirmações de uso único para ações de Drive, com prazo curto."""

    def __init__(self, *, clock: Callable[[], float] = time.monotonic, ttl: int = 300) -> None:
        self._clock = clock
        self._ttl = ttl
        self._lock = threading.RLock()
        self._pendentes: dict[str, dict[str, Any]] = {}

    def criar(
        self,
        *,
        conta_id: str,
        acao: str,
        arquivo_id: str,
        nome: str,
        pasta_destino_id: str = "",
        pasta_destino_nome: str = "",
    ) -> dict[str, Any]:
        if acao not in {"mover", "lixeira"}:
            raise DriveOAuthError("A ação solicitada não é permitida.")
        ticket = secrets.token_urlsafe(32)
        proposta = {
            "conta_id": conta_id,
            "acao": acao,
            "arquivo_id": arquivo_id,
            "nome": nome,
            "pasta_destino_id": pasta_destino_id,
            "pasta_destino_nome": pasta_destino_nome,
            "expira_em": self._clock() + self._ttl,
        }
        with self._lock:
            expiradas = [key for key, item in self._pendentes.items() if item["expira_em"] <= self._clock()]
            for key in expiradas:
                self._pendentes.pop(key, None)
            self._pendentes[ticket] = proposta
        return {key: value for key, value in proposta.items() if key != "expira_em"} | {"ticket": ticket, "expira_segundos": self._ttl}

    def criar_copia_entre_contas(
        self,
        *,
        conta_id: str,
        conta_destino_id: str,
        arquivo_id: str,
        nome: str,
        pasta_destino_id: str,
        pasta_destino_nome: str,
        md5_checksum: str = "",
        tamanho: int | None = None,
        mime_type: str = "",
    ) -> dict[str, Any]:
        if not all(isinstance(valor, str) and valor for valor in (conta_id, conta_destino_id, arquivo_id, pasta_destino_id)):
            raise DriveOAuthError("A conta, o arquivo e a pasta destino precisam ser selecionados.")
        if conta_id == conta_destino_id:
            raise DriveOAuthError("Escolha uma conta destino diferente da origem.")
        ticket = secrets.token_urlsafe(32)
        proposta = {
            "conta_id": conta_id,
            "conta_destino_id": conta_destino_id,
            "acao": "copiar_entre_contas",
            "arquivo_id": arquivo_id,
            "nome": nome,
            "pasta_destino_id": pasta_destino_id,
            "pasta_destino_nome": pasta_destino_nome,
            "md5_checksum": md5_checksum,
            "tamanho": tamanho,
            "mime_type": mime_type,
            "expira_em": self._clock() + self._ttl,
        }
        with self._lock:
            expiradas = [key for key, item in self._pendentes.items() if item["expira_em"] <= self._clock()]
            for key in expiradas:
                self._pendentes.pop(key, None)
            self._pendentes[ticket] = proposta
        return {key: value for key, value in proposta.items() if key != "expira_em"} | {"ticket": ticket, "expira_segundos": self._ttl}

    def criar_lote_lixeira(self, *, conta_id: str, arquivos: list[dict[str, Any]]) -> dict[str, Any]:
        if not isinstance(arquivos, list) or not 2 <= len(arquivos) <= 1000:
            raise DriveOAuthError("O lote precisa conter entre 2 e 1.000 arquivos.")
        ids = [str(item.get("id") or "") for item in arquivos if isinstance(item, dict)]
        if len(ids) != len(arquivos) or len(set(ids)) != len(ids) or any(not item for item in ids):
            raise DriveOAuthError("O lote contém identificadores repetidos ou inválidos.")
        ticket = secrets.token_urlsafe(32)
        proposta = {
            "conta_id": conta_id,
            "acao": "lixeira_lote",
            "arquivos": [{"id": str(item["id"]), "nome": str(item.get("nome") or "Arquivo")} for item in arquivos],
            "expira_em": self._clock() + self._ttl,
        }
        with self._lock:
            expiradas = [key for key, item in self._pendentes.items() if item["expira_em"] <= self._clock()]
            for key in expiradas:
                self._pendentes.pop(key, None)
            self._pendentes[ticket] = proposta
        return {key: value for key, value in proposta.items() if key != "expira_em"} | {"ticket": ticket, "expira_segundos": self._ttl}

    def consumir_lote_lixeira(self, ticket: str, confirmacao: str) -> dict[str, Any]:
        if not isinstance(ticket, str) or not 32 <= len(ticket) <= 256:
            raise DriveOAuthError("A proposta do lote expirou; prepare-a novamente.")
        with self._lock:
            proposta = self._pendentes.get(ticket)
            if not proposta or proposta.get("acao") != "lixeira_lote" or proposta["expira_em"] <= self._clock():
                self._pendentes.pop(ticket, None)
                raise DriveOAuthError("A proposta do lote expirou; prepare-a novamente.")
            self._pendentes.pop(ticket, None)
        if confirmacao != "ENVIAR_A_LIXEIRA":
            raise DriveOAuthError("A confirmação não corresponde ao lote; nada foi alterado.")
        return {key: value for key, value in proposta.items() if key != "expira_em"}

    def consumir(self, ticket: str, confirmacao: str) -> dict[str, Any]:
        if not isinstance(ticket, str) or not 32 <= len(ticket) <= 256:
            raise DriveOAuthError("A proposta de alteração expirou; prepare-a novamente.")
        with self._lock:
            proposta = self._pendentes.get(ticket)
            if not proposta or proposta.get("acao") not in {"mover", "lixeira", "copiar_entre_contas"} or proposta["expira_em"] <= self._clock():
                self._pendentes.pop(ticket, None)
                raise DriveOAuthError("A proposta de alteração expirou; prepare-a novamente.")
            self._pendentes.pop(ticket, None)
        esperado = {"mover": "MOVER", "lixeira": "ENVIAR_A_LIXEIRA", "copiar_entre_contas": "COPIAR_PARA_OUTRA_CONTA"}[proposta["acao"]]
        if confirmacao != esperado:
            raise DriveOAuthError("A confirmação não corresponde à ação proposta; nada foi alterado.")
        return {key: value for key, value in proposta.items() if key != "expira_em"}


class GoogleDriveOAuth:
    """OAuth Authorization Code + PKCE para app local, sem devolver tokens."""

    def __init__(
        self,
        vault: GoogleDriveVault,
        *,
        client_id: str = "",
        client_secret: str = "",
        redirect_uri: str = REDIRECT_URI_PADRAO,
        post: Callable[..., Any] | None = None,
        get: Callable[..., Any] | None = None,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self.vault = vault
        self.client_id = client_id.strip()
        self.client_secret = client_secret.strip()
        self.redirect_uri = redirect_uri.strip()
        self._post = post or httpx.post
        self._get = get or httpx.get
        self._clock = clock
        self._pending: dict[str, dict[str, Any]] = {}
        self._lock = threading.RLock()

    @property
    def configurado(self) -> bool:
        try:
            parsed = urlparse(self.redirect_uri)
            porta = parsed.port
        except ValueError:
            return False
        return bool(
            self.client_id
            and self.client_secret
            and parsed.scheme == "http"
            and parsed.hostname in {"127.0.0.1", "localhost"}
            and porta is not None
            and parsed.path == "/api/drive/oauth/callback"
            and not parsed.query
            and not parsed.fragment
            and not parsed.username
            and not parsed.password
        )

    def iniciar(self, rotulo: str) -> dict[str, str]:
        if not self.configurado:
            raise DriveOAuthError("Falta configurar o cliente OAuth local do Google no arquivo .env do JARVIS.")
        if rotulo not in ROTULOS:
            raise DriveOAuthError("Escolha uma conta principal ou um espaço adicional entre 4 e 20.")
        if not self.vault.desbloqueado:
            raise DriveOAuthError("Desbloqueie o cofre local antes de conectar uma conta Google.")
        estado = self.vault.estado()
        contas = estado["contas"]
        if len(contas) >= MAX_CONTAS:
            raise DriveOAuthError(f"O limite de {MAX_CONTAS} contas Google já foi atingido.")
        if any(item["rotulo"] == rotulo for item in contas):
            raise DriveOAuthError("Esse espaço já tem uma conta conectada; remova-a primeiro para trocar.")

        state = secrets.token_urlsafe(32)
        verifier = _b64(secrets.token_bytes(48))
        challenge = _b64(hashlib.sha256(verifier.encode("ascii")).digest())
        with self._lock:
            self._pending[state] = {"verifier": verifier, "rotulo": rotulo, "criado": self._clock()}
            expiradas = [key for key, item in self._pending.items() if self._clock() - item["criado"] > 600]
            for key in expiradas:
                self._pending.pop(key, None)
        query = urlencode({
            "client_id": self.client_id,
            "redirect_uri": self.redirect_uri,
            "response_type": "code",
            "response_mode": "form_post",
            "scope": " ".join(ESCOPO),
            "access_type": "offline",
            "prompt": "consent select_account",
            "include_granted_scopes": "true",
            "state": state,
            "code_challenge": challenge,
            "code_challenge_method": "S256",
        })
        return {"url": f"{AUTH_URL}?{query}", "state": state, "rotulo": rotulo}

    def cancelar(self, state: str) -> None:
        with self._lock:
            self._pending.pop(state, None)

    def concluir(self, *, state: str, code: str) -> dict[str, Any]:
        with self._lock:
            pendente = self._pending.pop(state, None)
        if not pendente or self._clock() - pendente["criado"] > 600:
            raise DriveOAuthError("A autorização expirou ou o estado não confere. Inicie o vínculo novamente.")
        if not code or len(code) > 4096:
            raise DriveOAuthError("O Google não devolveu um código de autorização válido.")
        if not self.configurado:
            raise DriveOAuthError("O cliente OAuth local do Google não está configurado.")
        try:
            resposta = self._post(TOKEN_URL, data={
                "code": code,
                "client_id": self.client_id,
                "client_secret": self.client_secret,
                "redirect_uri": self.redirect_uri,
                "grant_type": "authorization_code",
                "code_verifier": pendente["verifier"],
            }, timeout=20)
            resposta.raise_for_status()
            tokens = resposta.json()
            access_token = tokens.get("access_token")
            refresh_token = tokens.get("refresh_token")
            if not isinstance(access_token, str) or not access_token or not isinstance(refresh_token, str) or not refresh_token:
                raise DriveOAuthError("O Google não forneceu token renovável. Revogue o consentimento e conecte de novo.")
            escopos_concedidos = str(tokens.get("scope") or "").split()
            if ESCOPO_DRIVE not in escopos_concedidos:
                raise DriveOAuthError("A conta não concedeu o acesso amplo ao Drive solicitado; nenhum acesso foi salvo.")
            perfil_resposta = self._get(USERINFO_URL, headers={"Authorization": f"Bearer {access_token}"}, timeout=15)
            perfil_resposta.raise_for_status()
            perfil = perfil_resposta.json()
            email = str(perfil.get("email") or "").strip()
            if perfil.get("email_verified") is not True or not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", email):
                raise DriveOAuthError("O Google não confirmou um endereço de conta válido.")
            agora = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
            conta = {
                "id": str(uuid.uuid4()),
                "rotulo": pendente["rotulo"],
                "email": email,
                "refresh_token": refresh_token,
                "escopos": sorted(str(tokens.get("scope", "")).split()),
                "conectada_em": agora,
            }
            estado = self.vault.adicionar(conta)
            return {"conta": next(item for item in estado["contas"] if item["id"] == conta["id"]), "cofre": estado}
        except DriveOAuthError:
            raise
        except (httpx.HTTPError, ValueError, TypeError, KeyError) as exc:
            # Não propagar o corpo da resposta: alguns provedores refletem tokens.
            raise DriveOAuthError("Não consegui concluir a autorização Google. Verifique o projeto OAuth e tente novamente.") from exc

    def trocar_token(self, conta_id: str) -> str:
        if not self.configurado:
            raise DriveOAuthError("O cliente OAuth local do Google não está configurado.")
        escopos = self.vault.escopos_conta(conta_id)
        if ESCOPO_DRIVE not in escopos:
            raise DriveOAuthError("Esta conta foi autorizada apenas para metadados. Desconecte-a e autorize novamente para liberar leitura de conteúdo e gestão do Drive.")
        refresh = self.vault.token_renovacao(conta_id)
        try:
            resposta = self._post(TOKEN_URL, data={
                "client_id": self.client_id,
                "client_secret": self.client_secret,
                "refresh_token": refresh,
                "grant_type": "refresh_token",
            }, timeout=20)
            resposta.raise_for_status()
            token = resposta.json().get("access_token")
            if not isinstance(token, str) or not token:
                raise DriveOAuthError("O Google não renovou a sessão. Reconecte essa conta.")
            return token
        except DriveOAuthError:
            raise
        except (httpx.HTTPError, ValueError, TypeError) as exc:
            raise DriveOAuthError("Não consegui renovar a sessão Google. Reconecte essa conta.") from exc
