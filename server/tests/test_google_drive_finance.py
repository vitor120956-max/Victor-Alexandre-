from __future__ import annotations

import pytest

from server.google_drive_accounts import DriveOAuthError, GOOGLE_FOLDER_MIME
from server.google_drive_finance import GoogleDriveFinanceStore, NOME_PASTA, validar_livro


def livro_base() -> dict:
    return {
        "schema": 1,
        "saldo_inicial_centavos": 0,
        "data_saldo_inicial": "2026-12-11",
        "saldo_inicial_em": "2026-12-11T12:00:00+00:00",
        "lancamentos": [],
    }


def test_validar_livro_aceita_livro_vazio_e_rejeita_valor_booleano() -> None:
    assert validar_livro(livro_base())["saldo_inicial_centavos"] == 0
    invalido = livro_base()
    invalido["saldo_inicial_centavos"] = True
    with pytest.raises(DriveOAuthError, match="saldo inicial"):
        validar_livro(invalido)


def test_validar_livro_rejeita_lancamentos_duplicados() -> None:
    item = {
        "id": "fin_1", "tipo": "despesa", "valor_centavos": 100,
        "descricao": "café", "categoria": "Geral", "conta": "Principal",
        "data": "2026-12-11", "criado_em": "2026-12-11T12:00:00+00:00",
    }
    livro = livro_base()
    livro["lancamentos"] = [item, item.copy()]
    with pytest.raises(DriveOAuthError, match="repetido"):
        validar_livro(livro)


class Response:
    def __init__(self, payload: dict) -> None:
        self.payload = payload

    def raise_for_status(self) -> None:
        return None

    def json(self) -> dict:
        return self.payload


def test_store_restringe_pasta_financeira_a_raiz_do_meu_drive() -> None:
    def get(url: str, **kwargs: object) -> Response:
        if url.endswith("/folder-id"):
            return Response({"id": "folder-id", "name": NOME_PASTA, "mimeType": GOOGLE_FOLDER_MIME, "trashed": False, "parents": ["root-id"]})
        if url.endswith("/root"):
            return Response({"id": "root-id", "name": "My Drive", "mimeType": GOOGLE_FOLDER_MIME, "trashed": False})
        raise AssertionError(f"URL inesperada: {url}")

    store = GoogleDriveFinanceStore(get=get)
    store._validar_pasta("token", "folder-id")

    def get_subpasta(url: str, **kwargs: object) -> Response:
        if url.endswith("/folder-id"):
            return Response({"id": "folder-id", "name": NOME_PASTA, "mimeType": GOOGLE_FOLDER_MIME, "trashed": False, "parents": ["parent-other"]})
        return Response({"id": "root-id", "name": "My Drive", "mimeType": GOOGLE_FOLDER_MIME, "trashed": False})

    with pytest.raises(DriveOAuthError, match="diretamente na raiz"):
        GoogleDriveFinanceStore(get=get_subpasta)._validar_pasta("token", "folder-id")
