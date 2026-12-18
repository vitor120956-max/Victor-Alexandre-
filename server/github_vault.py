"""Cofre local criptografado para a identidade da GitHub App do usuário.

O arquivo só guarda ciphertext AES-256-GCM. A senha nunca é persistida; Scrypt
(32 MiB) deriva a chave quando o dono desbloqueia o cofre. O conteúdo claro e a
chave derivada permanecem apenas na memória do processo enquanto desbloqueado.

Este cofre protege dados em repouso contra leitura casual do disco/backup, não
contra administrador/root do computador nem contra um processo JARVIS já
comprometido. As rotas que o usam devem continuar restritas à própria máquina.
"""
from __future__ import annotations

import base64
import json
import os
import secrets
import tempfile
import threading
from pathlib import Path
from typing import Any

try:
    from cryptography.exceptions import InvalidTag
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    from cryptography.hazmat.primitives.kdf.scrypt import Scrypt
except ImportError:  # O backend pode rodar sem o cofre opcional em runtimes Android reduzidos.
    class InvalidTag(Exception):
        pass

    AESGCM = Scrypt = None  # type: ignore[assignment]

from .github_actions import GitHubActionsError, GitHubAppClient

MAGIC = b"JARVIS-GITHUB-VAULT\n"
SCHEMA = 1
KDF_N = 1 << 15
KDF_R = 8
KDF_P = 1
KEY_BYTES = 32
SALT_BYTES = 16
NONCE_BYTES = 12
MAX_VAULT_BYTES = 128 * 1024
AAD = b"JARVIS-GITHUB-VAULT\x00schema=1"
VAULT_FILENAME = "github-app-vault.enc"


class GitHubVaultError(ValueError):
    """Falha segura do cofre — sem incluir senha ou conteúdo confidencial."""


def caminho_padrao(raiz_dados: Path) -> Path:
    configurado = (os.environ.get("JARVIS_GITHUB_VAULT_PATH") or "").strip()
    if configurado:
        return Path(configurado).expanduser()
    return Path(raiz_dados) / "github-app" / VAULT_FILENAME


def _derive(password: str, salt: bytes) -> bytes:
    if Scrypt is None or AESGCM is None:
        raise GitHubVaultError("O cofre GitHub exige cryptography, indisponível neste runtime Android.")
    return Scrypt(salt=salt, length=KEY_BYTES, n=KDF_N, r=KDF_R, p=KDF_P).derive(password.encode("utf-8"))


def _json_canonico(valor: Any) -> bytes:
    return json.dumps(valor, ensure_ascii=False, separators=(",", ":"), sort_keys=True).encode("utf-8")


def _b64(data: bytes) -> str:
    return base64.b64encode(data).decode("ascii")


def _unb64(valor: Any, campo: str) -> bytes:
    if not isinstance(valor, str) or len(valor) > MAX_VAULT_BYTES * 2:
        raise GitHubVaultError("O arquivo do cofre criptografado está inválido.")
    try:
        return base64.b64decode(valor, validate=True)
    except (ValueError, TypeError) as exc:
        raise GitHubVaultError("O arquivo do cofre criptografado está inválido.") from exc


def _validar_dados(dados: Any) -> dict[str, Any]:
    if not isinstance(dados, dict) or dados.get("schema") != SCHEMA:
        raise GitHubVaultError("O arquivo não é um cofre JARVIS compatível.")
    app_id = dados.get("app_id")
    private_key = dados.get("private_key_pem")
    if not isinstance(app_id, str) or not isinstance(private_key, str):
        raise GitHubVaultError("O cofre não contém a identidade esperada da GitHub App.")
    try:
        GitHubAppClient(app_id, private_key)
    except GitHubActionsError as exc:
        raise GitHubVaultError("A identidade da GitHub App dentro do cofre é inválida.") from exc
    return {"schema": SCHEMA, "app_id": app_id, "private_key_pem": private_key}


def _abrir_bytes(blob: bytes, password: str) -> tuple[bytes, dict[str, Any]]:
    if not isinstance(blob, bytes) or len(blob) > MAX_VAULT_BYTES or not blob.startswith(MAGIC):
        raise GitHubVaultError("O arquivo não é um backup criptografado JARVIS válido.")
    try:
        envelope = json.loads(blob[len(MAGIC) :].decode("utf-8"))
        if (
            not isinstance(envelope, dict)
            or envelope.get("schema") != SCHEMA
            or envelope.get("kdf") != "scrypt"
            or envelope.get("cipher") != "AES-256-GCM"
            or envelope.get("n") != KDF_N
            or envelope.get("r") != KDF_R
            or envelope.get("p") != KDF_P
        ):
            raise GitHubVaultError("O formato do cofre criptografado não é compatível.")
        salt = _unb64(envelope.get("salt"), "salt")
        nonce = _unb64(envelope.get("nonce"), "nonce")
        ciphertext = _unb64(envelope.get("ciphertext"), "ciphertext")
        if len(salt) != SALT_BYTES or len(nonce) != NONCE_BYTES or not ciphertext:
            raise GitHubVaultError("O arquivo do cofre criptografado está incompleto.")
        key = _derive(password, salt)
        plaintext = AESGCM(key).decrypt(nonce, ciphertext, AAD)
        data = json.loads(plaintext.decode("utf-8"))
        return key, _validar_dados(data)
    except GitHubVaultError:
        raise
    except (InvalidTag, ValueError, TypeError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise GitHubVaultError("Senha incorreta ou backup criptografado inválido.") from exc
    except Exception as exc:  # noqa: BLE001 — não revelar detalhes do conteúdo
        raise GitHubVaultError("Não consegui abrir o backup criptografado.") from exc


def _selar(dados: dict[str, Any], password: str) -> tuple[bytes, bytes]:
    salt = secrets.token_bytes(SALT_BYTES)
    nonce = secrets.token_bytes(NONCE_BYTES)
    key = _derive(password, salt)
    ciphertext = AESGCM(key).encrypt(nonce, _json_canonico(dados), AAD)
    envelope = {
        "schema": SCHEMA,
        "kdf": "scrypt",
        "n": KDF_N,
        "r": KDF_R,
        "p": KDF_P,
        "cipher": "AES-256-GCM",
        "salt": _b64(salt),
        "nonce": _b64(nonce),
        "ciphertext": _b64(ciphertext),
    }
    return MAGIC + _json_canonico(envelope), key


class GitHubVault:
    """Um cofre por processo, desbloqueado explicitamente pelo dono."""

    def __init__(self, path: Path | str) -> None:
        self.path = Path(path).expanduser()
        self._lock = threading.RLock()
        self._key: bytes | None = None
        self._data: dict[str, Any] | None = None

    @property
    def existe(self) -> bool:
        try:
            return self.path.is_file()
        except OSError:
            return False

    @property
    def desbloqueado(self) -> bool:
        with self._lock:
            return self._key is not None and self._data is not None

    def _senha_valida(self, password: str) -> str:
        if not isinstance(password, str) or len(password) < 12 or len(password) > 1024:
            raise GitHubVaultError("Use uma senha/frase com pelo menos 12 caracteres; ela nunca será enviada por e-mail.")
        return password

    def _gravar_atomico(self, blob: bytes) -> None:
        if len(blob) > MAX_VAULT_BYTES:
            raise GitHubVaultError("O cofre criptografado excedeu o tamanho permitido.")
        pasta = self.path.parent
        try:
            pasta.mkdir(parents=True, exist_ok=True)
            try:
                os.chmod(pasta, 0o700)
            except OSError:
                pass
            fd, temporario = tempfile.mkstemp(prefix=".github-vault-", suffix=".tmp", dir=pasta)
            try:
                try:
                    os.fchmod(fd, 0o600)
                except (AttributeError, OSError):
                    pass
                with os.fdopen(fd, "wb") as arquivo:
                    arquivo.write(blob)
                    arquivo.flush()
                    os.fsync(arquivo.fileno())
                os.replace(temporario, self.path)
                try:
                    os.chmod(self.path, 0o600)
                except OSError:
                    pass
                try:
                    descritor_pasta = os.open(pasta, os.O_RDONLY)
                    try:
                        os.fsync(descritor_pasta)
                    finally:
                        os.close(descritor_pasta)
                except OSError:
                    pass
            except Exception:
                try:
                    os.close(fd)
                except OSError:
                    pass
                try:
                    os.unlink(temporario)
                except OSError:
                    pass
                raise
        except GitHubVaultError:
            raise
        except OSError as exc:
            raise GitHubVaultError("Não consegui gravar o cofre criptografado no armazenamento local.") from exc

    def criar(self, password: str, app_id: str, private_key_pem: str) -> dict[str, Any]:
        password = self._senha_valida(password)
        if not isinstance(private_key_pem, str) or len(private_key_pem.encode("utf-8")) > 32_000:
            raise GitHubVaultError("A chave privada PEM está vazia ou excede o limite permitido.")
        try:
            GitHubAppClient(app_id, private_key_pem)
        except GitHubActionsError as exc:
            raise GitHubVaultError(str(exc)) from exc
        with self._lock:
            if self.existe:
                raise GitHubVaultError("Já existe um cofre. Desbloqueie-o ou importe um backup criptografado.")
            dados = {"schema": SCHEMA, "app_id": str(app_id).strip(), "private_key_pem": private_key_pem}
            blob, key = _selar(dados, password)
            self._gravar_atomico(blob)
            self._key, self._data = key, dados
        return self.estado()

    def desbloquear(self, password: str) -> dict[str, Any]:
        password = self._senha_valida(password)
        with self._lock:
            try:
                blob = self.path.read_bytes()
            except OSError as exc:
                raise GitHubVaultError("Não encontrei o cofre criptografado neste JARVIS.") from exc
            key, dados = _abrir_bytes(blob, password)
            self._key, self._data = key, dados
        return self.estado()

    def bloquear(self) -> dict[str, Any]:
        with self._lock:
            self._key = None
            self._data = None
        return self.estado()

    def dados_internos(self) -> dict[str, Any]:
        with self._lock:
            if self._data is None or self._key is None:
                raise GitHubVaultError("Desbloqueie o cofre para continuar.")
            return dict(self._data)

    def backup_criptografado(self) -> bytes:
        with self._lock:
            try:
                blob = self.path.read_bytes()
            except OSError as exc:
                raise GitHubVaultError("Não encontrei um cofre para fazer backup.") from exc
        if len(blob) > MAX_VAULT_BYTES or not blob.startswith(MAGIC):
            raise GitHubVaultError("O cofre local não é um backup criptografado JARVIS válido.")
        return blob

    def restaurar_backup(self, blob: bytes, password: str) -> dict[str, Any]:
        password = self._senha_valida(password)
        key, dados = _abrir_bytes(blob, password)
        with self._lock:
            self._gravar_atomico(blob)
            self._key, self._data = key, dados
        return self.estado()

    def estado(self) -> dict[str, Any]:
        with self._lock:
            dados = self._data or {}
            return {
                "existe": self.existe,
                "desbloqueado": self._key is not None and self._data is not None,
                "app_id": dados.get("app_id", "") if self._key is not None else "",
                "criptografado": True,
            }
