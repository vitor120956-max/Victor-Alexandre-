"""Persistência direta (texto simples) do livro financeiro no Google Drive.

A escrita só é chamada pela rota local após a confirmação explícita da UI.
O arquivo herda as permissões da pasta do Drive escolhida e não altera
compartilhamentos.
"""
from __future__ import annotations

import base64
import json
import re
import secrets
from datetime import date, datetime
from typing import Any, Callable

import httpx

from .google_drive_accounts import DriveOAuthError, GOOGLE_FOLDER_MIME, _validar_token_e_id

NOME_PASTA = "JARVIS-FINANCEIRO"
NOME_ARQUIVO = "JARVIS-FINANCEIRO.json"
MAX_LIVRO_BYTES = 2 * 1024 * 1024
MAX_LANCAMENTOS = 20_000


def validar_livro(livro: Any) -> dict[str, Any]:
    if not isinstance(livro, dict) or livro.get("schema") != 1:
        raise DriveOAuthError("O livro financeiro tem formato desconhecido.")
    saldo = livro.get("saldo_inicial_centavos")
    data_base = livro.get("data_saldo_inicial")
    saldo_em = livro.get("saldo_inicial_em")
    lancamentos = livro.get("lancamentos")
    if not isinstance(saldo, int) or isinstance(saldo, bool) or abs(saldo) > 10**12:
        raise DriveOAuthError("O saldo inicial do livro não é válido.")
    if not isinstance(data_base, str):
        raise DriveOAuthError("A data do saldo inicial não é válida.")
    try:
        date.fromisoformat(data_base)
    except ValueError:
        raise DriveOAuthError("A data do saldo inicial precisa estar no formato AAAA-MM-DD.") from None
    if not isinstance(saldo_em, str):
        raise DriveOAuthError("O instante do saldo inicial não é válido.")
    try:
        datetime.fromisoformat(saldo_em.replace("Z", "+00:00"))
    except ValueError:
        raise DriveOAuthError("O instante do saldo inicial não é válido.") from None
    if not isinstance(lancamentos, list) or len(lancamentos) > MAX_LANCAMENTOS:
        raise DriveOAuthError("O livro excede o limite de lançamentos.")
    ids: set[str] = set()
    for item in lancamentos:
        if not isinstance(item, dict):
            raise DriveOAuthError("Um lançamento do livro está inválido.")
        item_id = item.get("id")
        tipo = item.get("tipo")
        valor = item.get("valor_centavos")
        data = item.get("data")
        criado_em = item.get("criado_em")
        descricao = item.get("descricao")
        categoria = item.get("categoria", "")
        conta = item.get("conta", "Principal")
        if not isinstance(item_id, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,80}", item_id) or item_id in ids:
            raise DriveOAuthError("Há um identificador de lançamento repetido ou inválido.")
        ids.add(item_id)
        if tipo not in {"receita", "despesa"}:
            raise DriveOAuthError("O tipo do lançamento precisa ser receita ou despesa.")
        if not isinstance(valor, int) or isinstance(valor, bool) or not 1 <= valor <= 10**12:
            raise DriveOAuthError("O valor do lançamento precisa ser positivo e válido.")
        if not isinstance(data, str):
            raise DriveOAuthError("A data do lançamento não é válida.")
        try:
            date.fromisoformat(data)
        except ValueError:
            raise DriveOAuthError("A data do lançamento precisa estar no formato AAAA-MM-DD.") from None
        if not isinstance(criado_em, str):
            raise DriveOAuthError("O instante do lançamento não é válido.")
        try:
            datetime.fromisoformat(criado_em.replace("Z", "+00:00"))
        except ValueError:
            raise DriveOAuthError("O instante do lançamento não é válido.") from None
        if not isinstance(descricao, str) or not descricao.strip() or len(descricao) > 180:
            raise DriveOAuthError("Informe uma descrição de até 180 caracteres.")
        if not isinstance(categoria, str) or len(categoria) > 80 or not isinstance(conta, str) or not 1 <= len(conta) <= 80:
            raise DriveOAuthError("A categoria ou a conta do lançamento é inválida.")
    return livro


class GoogleDriveFinanceStore:
    """Um arquivo JSON em texto simples no Drive, com revisão otimista por MD5."""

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
            raise DriveOAuthError("A sessão Google não está disponível para o financeiro.")
        return access_token

    def _item(self, access_token: str, item_id: str) -> dict[str, Any]:
        token = self._token(access_token)
        item_id = _validar_token_e_id(token, item_id)
        try:
            response = self._get(
                f"{self.BASE_FILES}/{item_id}",
                headers={"Authorization": f"Bearer {token}"},
                params={"supportsAllDrives": "true", "fields": "id,name,mimeType,trashed,parents,md5Checksum,modifiedTime"},
                timeout=20,
            )
            response.raise_for_status()
            item = response.json()
            if not isinstance(item, dict) or (item.get("id") != item_id and item_id != "root"):
                raise DriveOAuthError("O Google não confirmou a pasta financeira.")
            return item
        except DriveOAuthError:
            raise
        except (httpx.HTTPError, ValueError, TypeError) as exc:
            raise DriveOAuthError("Não consegui consultar o item do Drive.") from exc

    def _listar_nome(self, access_token: str, pasta_id: str, nome: str) -> dict[str, Any] | None:
        token = self._token(access_token)
        pasta_id = _validar_token_e_id(token, pasta_id)
        try:
            response = self._get(
                self.BASE_FILES,
                headers={"Authorization": f"Bearer {token}"},
                params={
                    "spaces": "drive",
                    "q": f"'{pasta_id}' in parents and name = '{nome}' and trashed = false",
                    "fields": "files(id,name,mimeType,md5Checksum,modifiedTime,size,parents)",
                    "pageSize": 10,
                    "supportsAllDrives": "true",
                    "includeItemsFromAllDrives": "true",
                },
                timeout=20,
            )
            response.raise_for_status()
            payload = response.json()
            files = payload.get("files") if isinstance(payload, dict) else None
            if not isinstance(files, list):
                raise DriveOAuthError("O Google devolveu uma lista financeira inválida.")
            if len(files) > 1:
                raise DriveOAuthError(f"Há mais de um item chamado {nome} nessa pasta; não alterei nenhum.")
            if not files:
                return None
            return files[0] if isinstance(files[0], dict) else None
        except DriveOAuthError:
            raise
        except (httpx.HTTPError, ValueError, TypeError) as exc:
            raise DriveOAuthError("Não consegui procurar o arquivo financeiro no Drive.") from exc

    def _validar_pasta(self, access_token: str, pasta_id: str) -> None:
        pasta = self._item(access_token, pasta_id)
        if pasta.get("trashed") is True or pasta.get("mimeType") != GOOGLE_FOLDER_MIME or pasta.get("name") != NOME_PASTA:
            raise DriveOAuthError("A pasta financeira precisa ser JARVIS-FINANCEIRO e estar fora da lixeira.")
        raiz = self._item(access_token, "root")
        pais = pasta.get("parents")
        if not isinstance(pais, list) or raiz.get("id") not in pais:
            raise DriveOAuthError("A pasta financeira precisa estar diretamente na raiz do Meu Drive.")

    def criar_ou_obter_pasta_raiz(self, access_token: str) -> dict[str, Any]:
        """Cria ou localiza a pasta JARVIS-FINANCEIRO na raiz do Meu Drive."""
        token = self._token(access_token)
        # A raiz é uma localização fixa aprovada explicitamente pelo dono.
        raiz = "root"
        try:
            response = self._get(
                self.BASE_FILES,
                headers={"Authorization": f"Bearer {token}"},
                params={
                    "spaces": "drive",
                    "q": f"'{raiz}' in parents and name = '{NOME_PASTA}' and mimeType = '{GOOGLE_FOLDER_MIME}' and trashed = false",
                    "fields": "files(id,name,mimeType,parents)",
                    "pageSize": 10,
                },
                timeout=20,
            )
            response.raise_for_status()
            payload = response.json()
            files = payload.get("files") if isinstance(payload, dict) else None
            if not isinstance(files, list):
                raise DriveOAuthError("O Google devolveu uma lista de pastas inválida.")
            if len(files) > 1:
                raise DriveOAuthError("Há várias pastas JARVIS-FINANCEIRO na raiz; escolha uma manualmente nas Configurações do Drive.")
            if files:
                folder = files[0]
                if not isinstance(folder, dict) or not isinstance(folder.get("id"), str):
                    raise DriveOAuthError("O Google não confirmou a pasta financeira existente.")
                return {"id": folder["id"], "nome": NOME_PASTA, "criada": False}
            created = self._post(
                self.BASE_FILES,
                headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
                params={"supportsAllDrives": "true", "fields": "id,name,mimeType,parents"},
                json={"name": NOME_PASTA, "mimeType": GOOGLE_FOLDER_MIME, "parents": [raiz]},
                timeout=20,
            )
            created.raise_for_status()
            folder = created.json()
            if not isinstance(folder, dict) or not isinstance(folder.get("id"), str) or folder.get("mimeType") != GOOGLE_FOLDER_MIME:
                raise DriveOAuthError("O Google não confirmou a pasta financeira criada.")
            return {"id": folder["id"], "nome": NOME_PASTA, "criada": True}
        except DriveOAuthError:
            raise
        except (httpx.HTTPError, ValueError, TypeError) as exc:
            raise DriveOAuthError("Não consegui criar ou localizar JARVIS-FINANCEIRO na raiz do Drive.") from exc

    def baixar(self, access_token: str, pasta_id: str) -> dict[str, Any]:
        self._validar_pasta(access_token, pasta_id)
        item = self._listar_nome(access_token, pasta_id, NOME_ARQUIVO)
        if item is None:
            return {"livro": None, "md5": "", "modificado_em": ""}
        item_id = str(item.get("id") or "")
        if not re.fullmatch(r"[A-Za-z0-9_-]{1,256}", item_id):
            raise DriveOAuthError("O arquivo financeiro tem identificador inválido.")
        try:
            response = self._get(
                f"{self.BASE_FILES}/{item_id}",
                headers={"Authorization": f"Bearer {self._token(access_token)}"},
                params={"alt": "media", "supportsAllDrives": "true"},
                timeout=30,
            )
            response.raise_for_status()
            content = bytes(response.content)
            if not content or len(content) > MAX_LIVRO_BYTES:
                raise DriveOAuthError("O arquivo financeiro está vazio ou excede 2 MiB.")
            try:
                ledger = validar_livro(json.loads(content.decode("utf-8")))
            except (UnicodeDecodeError, json.JSONDecodeError):
                raise DriveOAuthError("O arquivo financeiro do Drive não contém JSON válido.") from None
            return {
                "livro": ledger,
                "md5": str(item.get("md5Checksum") or ""),
                "modificado_em": str(item.get("modifiedTime") or ""),
            }
        except DriveOAuthError:
            raise
        except (httpx.HTTPError, ValueError, TypeError) as exc:
            raise DriveOAuthError("Não consegui baixar o livro financeiro do Drive.") from exc

    def salvar(self, access_token: str, pasta_id: str, livro: Any, *, md5_esperado: str = "") -> dict[str, Any]:
        token = self._token(access_token)
        self._validar_pasta(token, pasta_id)
        livro = validar_livro(livro)
        content = json.dumps(livro, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        if len(content) > MAX_LIVRO_BYTES:
            raise DriveOAuthError("O livro financeiro excede o limite de 2 MiB.")
        atual = self._listar_nome(token, pasta_id, NOME_ARQUIVO)
        md5_atual = str((atual or {}).get("md5Checksum") or "")
        if (atual is None and md5_esperado) or (atual is not None and md5_atual != md5_esperado):
            raise DriveOAuthError("O arquivo financeiro mudou no Drive desde a última leitura. Atualize antes de salvar; não sobrescrevi a outra versão.")
        headers = {"Authorization": f"Bearer {token}", "Content-Type": "application/json; charset=UTF-8"}
        try:
            if atual is not None:
                item_id = str(atual.get("id") or "")
                if not re.fullmatch(r"[A-Za-z0-9_-]{1,256}", item_id):
                    raise DriveOAuthError("O arquivo financeiro tem identificador inválido.")
                response = self._patch(
                    f"{self.BASE_UPLOAD}/{item_id}",
                    headers=headers,
                    params={"uploadType": "media", "fields": "id,name,modifiedTime,md5Checksum"},
                    content=content,
                    timeout=30,
                )
            else:
                metadata = json.dumps({"name": NOME_ARQUIVO, "mimeType": "application/json", "parents": [pasta_id]}, separators=(",", ":"))
                boundary = "jarvis_finance_" + secrets.token_hex(12)
                body = (
                    f"--{boundary}\r\nContent-Type: application/json; charset=UTF-8\r\n\r\n{metadata}\r\n"
                    f"--{boundary}\r\nContent-Type: application/json; charset=UTF-8\r\n\r\n"
                ).encode("utf-8") + content + f"\r\n--{boundary}--\r\n".encode("ascii")
                response = self._post(
                    self.BASE_UPLOAD,
                    headers={"Authorization": f"Bearer {token}", "Content-Type": f"multipart/related; boundary={boundary}"},
                    params={"uploadType": "multipart", "supportsAllDrives": "true", "fields": "id,name,modifiedTime,md5Checksum"},
                    content=body,
                    timeout=30,
                )
            response.raise_for_status()
            payload = response.json()
            if not isinstance(payload, dict) or not payload.get("id"):
                raise DriveOAuthError("O Google não confirmou o arquivo financeiro salvo.")
            return {"id": str(payload["id"]), "md5": str(payload.get("md5Checksum") or ""), "modificado_em": str(payload.get("modifiedTime") or "")}
        except DriveOAuthError:
            raise
        except (httpx.HTTPError, ValueError, TypeError) as exc:
            raise DriveOAuthError("Não consegui salvar o arquivo financeiro no Drive.") from exc
