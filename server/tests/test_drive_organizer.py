from __future__ import annotations

import pytest

from server.drive_organizer import duplicados_exatos, plano_organizacao


def test_plano_classifica_por_tipo_e_data_sem_modificar():
    arquivos = [
        {"id": "img", "name": "foto.jpg", "mimeType": "image/jpeg", "createdTime": "2026-03-15T12:30:00Z", "parents": ["origem"]},
        {"id": "doc", "name": "recibo.pdf", "mimeType": "application/pdf", "createdTime": "2025-12-01T00:00:00Z"},
        {"id": "zip", "name": "backup.zip", "mimeType": "application/zip", "modifiedTime": "2026-01-02T00:00:00Z"},
    ]

    plano = plano_organizacao(arquivos)

    assert plano["executado"] is False
    assert plano["quantidade"] == 3
    assert {item["id"]: item["destino_sugerido"] for item in plano["itens"]} == {
        "img": "Imagens/2026/03",
        "doc": "Documentos/2025/12",
        "zip": "Arquivos/Sem-data",
    }
    imagem = next(item for item in plano["itens"] if item["id"] == "img")
    assert imagem["pais_atuais"] == ["origem"]
    assert "nenhum arquivo foi movido" in plano["aviso"]
    assert arquivos[0]["parents"] == ["origem"]


def test_plano_ignora_pastas_atalhos_lixeira_e_conta_sem_data():
    resultado = plano_organizacao([
        {"id": "folder", "mimeType": "application/vnd.google-apps.folder"},
        {"id": "shortcut", "mimeType": "application/vnd.google-apps.shortcut"},
        {"id": "trash", "mimeType": "image/png", "trashed": True},
        {"id": "unknown", "mimeType": "image/png", "createdTime": "data ruim"},
    ])

    assert [item["id"] for item in resultado["itens"]] == ["unknown"]
    assert resultado["itens"][0]["destino_sugerido"] == "Imagens/Sem-data"
    assert resultado["ignorados"] == {"pastas": 1, "atalhos": 1, "lixeira": 1, "sem_data": 1}


def test_plano_suporta_escolher_data_de_modificacao():
    resultado = plano_organizacao([
        {"id": "a", "mimeType": "text/plain", "createdTime": "2020-01-01T00:00:00Z", "modifiedTime": "2026-08-01T00:00:00Z"},
    ], por_data="modifiedTime")

    assert resultado["itens"][0]["periodo"] == "2026/08"


def test_plano_recusa_campo_de_data_arbitrario():
    with pytest.raises(ValueError, match="createdTime ou modifiedTime"):
        plano_organizacao([], por_data="name")


def test_duplicados_exatos_requerem_checksum_tamanho_e_mime():
    arquivos = [
        {"id": "1", "name": "foto.jpg", "mimeType": "image/jpeg", "md5Checksum": "a" * 32, "size": "10", "createdTime": "2024-01-01T00:00:00Z"},
        {"id": "2", "name": "copia-renomeada.jpg", "mimeType": "image/jpeg", "md5Checksum": "a" * 32, "size": 10, "createdTime": "2025-01-01T00:00:00Z"},
        # Mesmo nome e tamanho, mas checksum diferente: não é duplicado.
        {"id": "3", "name": "foto.jpg", "mimeType": "image/jpeg", "md5Checksum": "b" * 32, "size": 10},
        # Google Docs não expõe md5Checksum; não inferimos pelo nome.
        {"id": "4", "name": "Relatório", "mimeType": "application/vnd.google-apps.document", "size": 100},
        {"id": "5", "name": "Relatório", "mimeType": "application/vnd.google-apps.document", "size": 100},
    ]

    resultado = duplicados_exatos(arquivos)

    assert resultado["executado"] is False
    assert resultado["quantidade_grupos"] == 1
    assert resultado["quantidade_itens_duplicados"] == 2
    assert [item["id"] for item in resultado["grupos"][0]["arquivos"]] == ["1", "2"]
    assert resultado["grupos"][0]["arquivos"][0]["nome"] == "foto.jpg"
    assert resultado["ignorados"]["sem_hash"] == 2
    assert "Nenhum item foi movido" in resultado["aviso"]


def test_duplicados_nao_compara_hash_entre_tipos_diferentes():
    resultado = duplicados_exatos([
        {"id": "1", "mimeType": "image/jpeg", "md5Checksum": "c" * 32, "size": 8},
        {"id": "2", "mimeType": "application/pdf", "md5Checksum": "c" * 32, "size": 8},
    ])

    assert resultado["grupos"] == []


def test_duplicados_ignora_itens_na_lixeira_e_metadata_invalida():
    resultado = duplicados_exatos([
        {"id": "trashed", "mimeType": "image/jpeg", "md5Checksum": "d" * 32, "size": 1, "trashed": True},
        {"id": "bad-hash", "mimeType": "image/jpeg", "md5Checksum": "not-md5", "size": 1},
        {"id": "bad-size", "mimeType": "image/jpeg", "md5Checksum": "e" * 32, "size": -1},
    ])

    assert resultado["grupos"] == []
    assert resultado["ignorados"] == {
        "pasta_ou_atalho": 0,
        "lixeira": 1,
        "sem_hash": 0,
        "metadado_invalido": 2,
    }
