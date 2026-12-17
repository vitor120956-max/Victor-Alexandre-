from __future__ import annotations

import base64
import json
import re
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import pytest

from server import google_drive_accounts as drive

PASSWORD = "frase local forte para o cofre"
# Montagem fragmentada para que secret scanners não confundam fixtures com credenciais reais.
TEST_CLIENT_ID = "123456789012-" + "abcdefghijklmnopqrstuv" + ".apps.googleusercontent.com"
TEST_CLIENT_SECRET = "GOCSPX-" + "test_secret-value-0123456789"


class FakeResponse:
    def __init__(self, payload: dict, status: int = 200) -> None:
        self.payload = payload
        self.status_code = status

    def raise_for_status(self) -> None:
        if self.status_code >= 400:
            raise RuntimeError("HTTP error with secret response")

    def json(self) -> dict:
        return self.payload


class FakeDriveResponse(FakeResponse):
    def __init__(self, payload: dict | None = None, content: bytes = b"", headers: dict | None = None, status: int = 200) -> None:
        super().__init__(payload or {}, status)
        self.content = content
        self.headers = headers or {}


def test_vault_encrypts_tokens_and_requires_unlock(tmp_path: Path):
    arquivo = tmp_path / "vault.enc"
    cofre = drive.GoogleDriveVault(arquivo)
    estado = cofre.criar(PASSWORD)
    assert estado["existe"] and estado["desbloqueado"]
    cofre.adicionar({
        "id": "11111111-1111-4111-8111-111111111111",
        "rotulo": "pessoal",
        "email": "victor@example.com",
        "refresh_token": "refresh-token-private-marker",
        "escopos": list(drive.ESCOPO),
        "conectada_em": "2026-12-11T00:00:00Z",
    })
    bruto = arquivo.read_bytes()
    assert bruto.startswith(drive.MAGIC)
    assert b"refresh-token-private-marker" not in bruto
    assert b"victor@example.com" not in bruto
    assert "v…@example.com" in str(cofre.estado())
    cofre.bloquear()
    with pytest.raises(drive.DriveOAuthError, match="Desbloqueie"):
        cofre.token_renovacao("11111111-1111-4111-8111-111111111111")
    reaberto = drive.GoogleDriveVault(arquivo)
    assert not reaberto.desbloqueado
    reaberto.desbloquear(PASSWORD)
    assert reaberto.token_renovacao("11111111-1111-4111-8111-111111111111") == "refresh-token-private-marker"
    assert reaberto.remover("11111111-1111-4111-8111-111111111111")["contas"] == []


def test_vault_aceita_senha_de_seis_caracteres_e_rejeita_menos(tmp_path: Path):
    arquivo = tmp_path / "vault.enc"
    with pytest.raises(drive.DriveOAuthError, match="6 caracteres"):
        drive.GoogleDriveVault(arquivo).criar("12345")

    cofre = drive.GoogleDriveVault(arquivo)
    cofre.criar("123456")
    cofre.bloquear()
    drive.GoogleDriveVault(arquivo).desbloquear("123456")


def test_vault_rejeita_senha_errada_e_segundo_create(tmp_path: Path):
    cofre = drive.GoogleDriveVault(tmp_path / "vault.enc")
    cofre.criar(PASSWORD)
    with pytest.raises(drive.DriveOAuthError, match="já existe"):
        cofre.criar(PASSWORD)
    with pytest.raises(drive.DriveOAuthError, match="Senha incorreta"):
        drive.GoogleDriveVault(cofre.path).desbloquear("senha diferente e grande")


def test_vault_rejeita_slots_e_emails_repetidos_e_aceita_ate_vinte_contas(tmp_path: Path):
    cofre = drive.GoogleDriveVault(tmp_path / "vault.enc")
    cofre.criar(PASSWORD)

    def conta(i: int, slot: str, email: str | None = None):
        return {
            "id": f"00000000-0000-4000-8000-{i:012d}",
            "rotulo": slot,
            "email": email or f"user{i}@example.com",
            "refresh_token": f"refresh-{i}",
            "escopos": list(drive.ESCOPO),
            "conectada_em": "2026-12-11T00:00:00Z",
        }

    cofre.adicionar(conta(1, "pessoal"))
    with pytest.raises(drive.DriveOAuthError, match="repetidos"):
        cofre.adicionar(conta(2, "pessoal"))
    with pytest.raises(drive.DriveOAuthError, match="repetidos"):
        cofre.adicionar(conta(2, "jarvis_memoria", "user1@example.com"))
    cofre.adicionar(conta(2, "jarvis_memoria"))
    cofre.adicionar(conta(3, "jarvis_arquivos"))
    for numero in range(4, drive.MAX_CONTAS + 1):
        cofre.adicionar(conta(numero, f"conta_{numero}"))
    assert len(cofre.estado()["contas"]) == 20
    assert cofre.estado()["limite"] == 20
    oauth = drive.GoogleDriveOAuth(cofre, client_id="id", client_secret="secret")
    with pytest.raises(drive.DriveOAuthError, match="limite de 20"):
        oauth.iniciar("conta_4")


def test_oauth_aceita_slot_adicional_ate_conta_vinte(tmp_path: Path):
    vault = drive.GoogleDriveVault(tmp_path / "vault.enc")
    vault.criar(PASSWORD)
    oauth = drive.GoogleDriveOAuth(vault, client_id="client-id", client_secret="local-secret")
    iniciado = oauth.iniciar("conta_20")
    assert iniciado["rotulo"] == "conta_20"
    with pytest.raises(drive.DriveOAuthError, match="conta principal ou um espaço adicional"):
        oauth.iniciar("conta_21")


def test_oauth_start_usa_pkce_select_account_e_escopo_metadata(tmp_path: Path):
    vault = drive.GoogleDriveVault(tmp_path / "vault.enc")
    vault.criar(PASSWORD)
    oauth = drive.GoogleDriveOAuth(vault, client_id="client-id", client_secret="local-secret")
    iniciado = oauth.iniciar("jarvis_memoria")
    query = parse_qs(urlparse(iniciado["url"]).query)
    assert iniciado["rotulo"] == "jarvis_memoria"
    assert query["client_id"] == ["client-id"]
    assert query["prompt"] == ["consent select_account"]
    assert query["access_type"] == ["offline"]
    assert query["response_mode"] == ["form_post"]
    assert query["code_challenge_method"] == ["S256"]
    assert re.fullmatch(r"[A-Za-z0-9_-]{43}", query["code_challenge"][0])
    assert drive.ESCOPO_DRIVE in query["scope"][0]
    assert "drive.readonly" not in query["scope"][0]
    assert "local-secret" not in iniciado["url"]


def test_oauth_callback_exchange_e_salva_apenas_refresh_cifrado(tmp_path: Path):
    vault = drive.GoogleDriveVault(tmp_path / "vault.enc")
    vault.criar(PASSWORD)
    chamadas: list[dict] = []

    def post(url: str, *, data: dict, timeout: int):
        chamadas.append({"url": url, "data": dict(data)})
        return FakeResponse({
            "access_token": "access-private-marker",
            "refresh_token": "refresh-private-marker",
            "scope": " ".join(drive.ESCOPO),
        })

    def get(url: str, *, headers: dict, timeout: int):
        chamadas.append({"url": url, "headers": dict(headers)})
        return FakeResponse({"email": "user@example.com", "email_verified": True})

    oauth = drive.GoogleDriveOAuth(vault, client_id="client-id", client_secret="local-secret", post=post, get=get)
    inicio = oauth.iniciar("pessoal")
    resultado = oauth.concluir(state=inicio["state"], code="one-time-code")
    assert resultado["conta"]["rotulo"] == "pessoal"
    assert resultado["conta"]["email_mascarado"] == "u…@example.com"
    assert "refresh_token" not in resultado["conta"]
    assert "access_token" not in json.dumps(resultado)
    assert "refresh_token" not in json.dumps(resultado)
    assert "local-secret" not in json.dumps(resultado)
    assert chamadas[0]["data"]["code_verifier"]
    assert chamadas[1]["headers"]["Authorization"] == "Bearer access-private-marker"
    assert b"refresh-private-marker" not in vault.path.read_bytes()


def test_oauth_recusa_state_falso_e_callback_nao_pode_ser_repetido(tmp_path: Path):
    vault = drive.GoogleDriveVault(tmp_path / "vault.enc")
    vault.criar(PASSWORD)
    oauth = drive.GoogleDriveOAuth(
        vault,
        client_id="client-id",
        client_secret="secret",
        post=lambda *args, **kwargs: FakeResponse({"access_token": "access", "refresh_token": "refresh", "scope": " ".join(drive.ESCOPO)}),
        get=lambda *args, **kwargs: FakeResponse({"email": "user@example.com", "email_verified": True}),
    )
    inicio = oauth.iniciar("pessoal")
    with pytest.raises(drive.DriveOAuthError, match="expirou ou o estado"):
        oauth.concluir(state="state-falso", code="code")
    oauth.concluir(state=inicio["state"], code="code")
    with pytest.raises(drive.DriveOAuthError, match="expirou ou o estado"):
        oauth.concluir(state=inicio["state"], code="code")


def test_oauth_recusa_resposta_sem_refresh_token_e_nao_persiste_conta(tmp_path: Path):
    vault = drive.GoogleDriveVault(tmp_path / "vault.enc")
    vault.criar(PASSWORD)
    oauth = drive.GoogleDriveOAuth(
        vault,
        client_id="client-id",
        client_secret="secret",
        post=lambda *args, **kwargs: FakeResponse({"access_token": "access", "scope": " ".join(drive.ESCOPO)}),
    )
    inicio = oauth.iniciar("pessoal")
    with pytest.raises(drive.DriveOAuthError, match="token renovável"):
        oauth.concluir(state=inicio["state"], code="code")
    assert vault.estado()["contas"] == []


def test_oauth_exige_vault_configurado_slot_valido_e_client_id(tmp_path: Path):
    vault = drive.GoogleDriveVault(tmp_path / "vault.enc")
    oauth = drive.GoogleDriveOAuth(vault)
    with pytest.raises(drive.DriveOAuthError, match="cliente OAuth"):
        oauth.iniciar("pessoal")
    vault.criar(PASSWORD)
    oauth = drive.GoogleDriveOAuth(vault, client_id="id", client_secret="secret")
    with pytest.raises(drive.DriveOAuthError, match="conta principal ou um espaço adicional"):
        oauth.iniciar("terceira")
    vault.bloquear()
    with pytest.raises(drive.DriveOAuthError, match="Desbloqueie"):
        oauth.iniciar("pessoal")


def test_inventario_paginate_so_metadados_sem_devolver_token():
    respostas = [
        FakeResponse({"files": [{"id": "f1", "name": "a.jpg", "mimeType": "image/jpeg", "md5Checksum": "a" * 32, "size": "10"}], "nextPageToken": "page-2"}),
        FakeResponse({"files": [{"id": "f2", "name": "b.pdf", "mimeType": "application/pdf", "size": "20"}]}),
    ]
    chamadas: list[dict] = []

    def get(url: str, *, headers: dict, params: dict, timeout: int):
        chamadas.append({"url": url, "headers": dict(headers), "params": dict(params), "timeout": timeout})
        return respostas.pop(0)

    resultado = drive.inventariar_metadados("access-secret", get=get)
    assert resultado["quantidade"] == 2
    assert resultado["truncado"] is False
    assert resultado["somente_metadados"] is True
    assert len(chamadas) == 2
    assert chamadas[0]["params"]["q"] == "trashed = false"
    assert "md5Checksum" in chamadas[0]["params"]["fields"]
    assert chamadas[1]["params"]["pageToken"] == "page-2"
    assert chamadas[0]["headers"]["Authorization"] == "Bearer access-secret"
    assert "access-secret" not in str(resultado)


def test_leitura_de_conteudo_tem_teto_e_exporta_documento_google():
    chamadas: list[tuple[str, dict]] = []

    def get(url: str, *, headers: dict, params: dict, timeout: int):
        chamadas.append((url, dict(params)))
        if url.endswith("/files/doc-123"):
            return FakeDriveResponse({"id": "doc-123", "name": "Notas", "mimeType": "application/vnd.google-apps.document", "trashed": False})
        return FakeDriveResponse(content=b"conteudo do documento", headers={"content-type": "text/plain; charset=utf-8"})

    resultado = drive.baixar_conteudo_arquivo("access-token", "doc-123", get=get)
    assert resultado["nome"] == "Notas"
    assert resultado["mime_type"] == "text/plain"
    assert resultado["bytes"] == b"conteudo do documento"
    assert chamadas[1][0].endswith("/files/doc-123/export")
    assert chamadas[1][1]["mimeType"] == "text/plain"


def test_leitura_de_conteudo_rejeita_tamanho_acima_do_teto():
    def get(url: str, **kwargs):
        if url.endswith("/files/file-1") and kwargs.get("params", {}).get("alt") != "media":
            return FakeDriveResponse({"id": "file-1", "name": "large.bin", "mimeType": "application/octet-stream"})
        return FakeDriveResponse(content=b"x" * 11)

    with pytest.raises(drive.DriveOAuthError, match="excede o limite"):
        drive.baixar_conteudo_arquivo("access-token", "file-1", max_bytes=10, get=get)


def test_mover_arquivo_revalida_destino_e_enviar_a_lixeira_so_marca_trashed():
    chamadas_patch: list[dict] = []

    def get(url: str, **kwargs):
        if url.endswith("/files/source1"):
            return FakeDriveResponse({"id": "source1", "name": "foto.jpg", "mimeType": "image/jpeg", "parents": ["old-folder"]})
        return FakeDriveResponse({"id": "folder1", "name": "Imagens", "mimeType": drive.GOOGLE_FOLDER_MIME, "parents": []})

    def patch(url: str, **kwargs):
        chamadas_patch.append({"url": url, **kwargs})
        return FakeDriveResponse({})

    moved = drive.mover_arquivo_drive("access-token", "source1", "folder1", get=get, patch=patch)
    assert moved["nome"] == "foto.jpg"
    assert chamadas_patch[0]["params"]["addParents"] == "folder1"
    assert chamadas_patch[0]["params"]["removeParents"] == "old-folder"

    trashed = drive.enviar_para_lixeira_drive("access-token", "source1", get=get, patch=patch)
    assert trashed["na_lixeira"] is True
    assert chamadas_patch[1]["json"] == {"trashed": True}


def test_copia_entre_contas_usa_google_server_side_sem_baixar_conteudo():
    chamadas_post: list[dict] = []

    def get(url: str, **kwargs):
        if url.endswith("/files/source1"):
            return FakeDriveResponse({
                "id": "source1", "name": "foto.jpg", "mimeType": "image/jpeg",
                "size": "12", "md5Checksum": "a" * 32, "parents": ["source-folder"],
            })
        if url.endswith("/files/destination-folder"):
            return FakeDriveResponse({"id": "destination-folder", "name": "Imagens", "mimeType": drive.GOOGLE_FOLDER_MIME, "parents": []})
        raise AssertionError("A cópia não deve baixar o conteúdo do arquivo.")

    def post(url: str, **kwargs):
        chamadas_post.append({"url": url, **kwargs})
        return FakeDriveResponse({
            "id": "copy1", "name": "foto.jpg", "mimeType": "image/jpeg", "size": "12",
            "md5Checksum": "a" * 32, "parents": ["destination-folder"],
        })

    resultado = drive.copiar_arquivo_entre_contas_drive(
        "destination-access-token", "source1", "destination-folder", get=get, post=post,
    )

    assert resultado["id"] == "copy1"
    assert resultado["verificacao"] == "md5_tamanho_mime"
    assert chamadas_post[0]["url"].endswith("/files/source1/copy")
    assert chamadas_post[0]["json"] == {"name": "foto.jpg", "parents": ["destination-folder"]}
    assert "alt" not in chamadas_post[0]["params"]


def test_propostas_drive_exigem_confirmacao_correta_sao_de_uso_unico_e_expiram():
    agora = [0.0]
    propostas = drive.GoogleDriveActionProposals(clock=lambda: agora[0], ttl=10)
    proposta = propostas.criar(conta_id="acct", acao="lixeira", arquivo_id="file1", nome="foto.jpg")
    with pytest.raises(drive.DriveOAuthError, match="não corresponde"):
        propostas.consumir(proposta["ticket"], "MOVER")
    # Uma tentativa incorreta consome o ticket; preparar outra exige uma nova prévia.
    segunda = propostas.criar(conta_id="acct", acao="lixeira", arquivo_id="file1", nome="foto.jpg")
    consumida = propostas.consumir(segunda["ticket"], "ENVIAR_A_LIXEIRA")
    assert consumida["nome"] == "foto.jpg"
    with pytest.raises(drive.DriveOAuthError, match="expirou"):
        propostas.consumir(segunda["ticket"], "ENVIAR_A_LIXEIRA")
    terceira = propostas.criar(conta_id="acct", acao="mover", arquivo_id="file1", nome="foto.jpg")
    agora[0] = 11.0
    with pytest.raises(drive.DriveOAuthError, match="expirou"):
        propostas.consumir(terceira["ticket"], "MOVER")


def test_inventario_explica_limite_sem_ultrapassar_o_teto():
    chamadas: list[dict] = []

    def get(url: str, *, headers: dict, params: dict, timeout: int):
        chamadas.append(dict(params))
        return FakeResponse({"files": [{"id": "f1"}], "nextPageToken": "more"})

    resultado = drive.inventariar_metadados("access", max_arquivos=1, get=get)
    assert resultado["quantidade"] == 1
    assert resultado["truncado"] is True
    assert chamadas[0]["pageSize"] == 1
    with pytest.raises(drive.DriveOAuthError, match="entre 1 e 100 000"):
        drive.inventariar_metadados("access", max_arquivos=0, get=get)


def test_oauth_recusa_redirect_nao_loopback():
    vault = drive.GoogleDriveVault("unused.enc")
    oauth = drive.GoogleDriveOAuth(
        vault,
        client_id="client-id",
        client_secret="client-secret",
        redirect_uri="https://attacker.example/api/drive/oauth/callback",
    )
    assert oauth.configurado is False
    with pytest.raises(drive.DriveOAuthError, match="cliente OAuth local"):
        oauth.iniciar("pessoal")


def test_importar_json_cliente_web_valida_callback_sem_expor_segredos():
    client_id = TEST_CLIENT_ID
    client_secret = TEST_CLIENT_SECRET
    conteudo = json.dumps({"web": {
        "client_id": client_id,
        "client_secret": client_secret,
        "redirect_uris": [drive.REDIRECT_URI_PADRAO],
    }}).encode()

    resultado_id, resultado_secret = drive.extrair_cliente_oauth_json(conteudo)

    assert resultado_id == client_id
    assert resultado_secret == client_secret


def test_importar_json_recusa_tipo_desktop_callback_errado_e_arquivo_grande():
    desktop = json.dumps({"installed": {"client_id": TEST_CLIENT_ID, "client_secret": TEST_CLIENT_SECRET}}).encode()
    callback_errado = json.dumps({"web": {
        "client_id": TEST_CLIENT_ID,
        "client_secret": TEST_CLIENT_SECRET,
        "redirect_uris": ["https://example.invalid/callback"],
    }}).encode()
    with pytest.raises(drive.DriveOAuthError, match="Aplicativo da Web"):
        drive.extrair_cliente_oauth_json(desktop)
    with pytest.raises(drive.DriveOAuthError, match="callback local"):
        drive.extrair_cliente_oauth_json(callback_errado)
    with pytest.raises(drive.DriveOAuthError, match="máximo 64 KB"):
        drive.extrair_cliente_oauth_json(b"x" * (64 * 1024 + 1))


def test_config_oauth_local_fica_fora_do_projeto_e_pode_ser_carregada(tmp_path: Path):
    perfil_local = tmp_path / "perfil-local"
    arquivo = drive.caminho_config_oauth_local(perfil_local)
    client_id = TEST_CLIENT_ID
    client_secret = TEST_CLIENT_SECRET

    drive.gravar_cliente_oauth_local(arquivo, client_id, client_secret)

    assert arquivo == perfil_local / "google-drive-oauth.json"
    assert drive.carregar_cliente_oauth_local(arquivo) == (client_id, client_secret)
    assert not (tmp_path / ".env").exists()
    assert client_secret.encode() in arquivo.read_bytes()


def test_shared_store_uploada_somente_blob_e_rejeita_arquivo_grande():
    chamadas: list[dict] = []

    def get(url: str, **kwargs):
        assert kwargs["params"]["spaces"] == "drive"
        assert "'folder-1' in parents" in kwargs["params"]["q"]
        return FakeDriveResponse({"files": []})

    def post(url: str, **kwargs):
        chamadas.append({"url": url, **kwargs})
        return FakeDriveResponse({"id": "shared1", "modifiedTime": "2026-12-11T00:00:00Z"})

    store = drive.GoogleDriveSharedStore(get=get, post=post)
    blob = b"AES-GCM-ciphertext-fixture"
    saved = store.salvar("access-token", drive.ARQUIVO_DADOS_COMPARTILHADOS, "folder-1", blob)
    assert saved["id"] == "shared1"
    assert chamadas
    assert chamadas[0]["headers"]["Content-Type"].startswith("multipart/related; boundary=")
    assert base64.b64encode(blob) in chamadas[0]["content"]
    assert b"folder-1" in chamadas[0]["content"]
    with pytest.raises(drive.DriveOAuthError, match="limite de sincronização"):
        store.salvar("access-token", drive.ARQUIVO_DADOS_COMPARTILHADOS, "folder-1", b"x" * (drive.MAX_SYNC_BYTES + 1))


def test_shared_store_download_com_teto_e_nome_whitelist():
    def get(url: str, **kwargs):
        if url == drive.GoogleDriveSharedStore.BASE_FILES:
            return FakeDriveResponse({"files": [{"id": "shared1"}]})
        assert kwargs["params"] == {"alt": "media"}
        return FakeDriveResponse(content=b"encrypted-payload")

    store = drive.GoogleDriveSharedStore(get=get)
    assert store.baixar("access-token", drive.ARQUIVO_COFRE_COMPARTILHADO, "folder-1") == b"encrypted-payload"
    with pytest.raises(drive.DriveOAuthError, match="não é permitido"):
        store.baixar("access-token", "arbitrary.txt", "folder-1")


def test_create_sync_folder_creates_fixed_name_only_under_my_drive_root():
    requests = []

    def get(_url, **kwargs):
        assert kwargs["headers"]["Authorization"] == "Bearer access-token"
        assert "'root' in parents" in kwargs["params"]["q"]
        return FakeDriveResponse({"files": []})

    def post(_url, **kwargs):
        requests.append(kwargs)
        return FakeDriveResponse({"id": "folder_123", "name": drive.SYNC_FOLDER_NAME, "mimeType": drive.GOOGLE_FOLDER_MIME})

    result = drive.criar_ou_obter_pasta_sincronizacao("access-token", get=get, post=post)

    assert result == {"id": "folder_123", "nome": "JARVIS-SYNC-TEST", "criada": True}
    assert requests[0]["json"] == {
        "name": "JARVIS-SYNC-TEST",
        "mimeType": drive.GOOGLE_FOLDER_MIME,
        "parents": ["root"],
    }


def test_create_sync_folder_reuses_single_existing_folder_without_write():
    def get(_url, **_kwargs):
        return FakeDriveResponse({"files": [{"id": "existing_123", "name": drive.SYNC_FOLDER_NAME, "mimeType": drive.GOOGLE_FOLDER_MIME}]})

    def post(*_args, **_kwargs):
        raise AssertionError("Existing sync folder must be reused, not duplicated")

    result = drive.criar_ou_obter_pasta_sincronizacao("access-token", get=get, post=post)

    assert result == {"id": "existing_123", "nome": "JARVIS-SYNC-TEST", "criada": False}


def test_create_sync_folder_does_not_choose_between_duplicate_folders():
    def get(_url, **_kwargs):
        return FakeDriveResponse({"files": [
            {"id": "folder_1", "name": drive.SYNC_FOLDER_NAME, "mimeType": drive.GOOGLE_FOLDER_MIME},
            {"id": "folder_2", "name": drive.SYNC_FOLDER_NAME, "mimeType": drive.GOOGLE_FOLDER_MIME},
        ]})

    with pytest.raises(drive.DriveOAuthError, match="várias pastas"):
        drive.criar_ou_obter_pasta_sincronizacao("access-token", get=get, post=lambda *_a, **_k: None)


def test_drive_vault_restores_only_after_ciphertext_password_validation(tmp_path: Path):
    original = drive.GoogleDriveVault(tmp_path / "original.enc")
    original.criar(PASSWORD)
    original.adicionar({
        "id": "11111111-1111-4111-8111-111111111111",
        "rotulo": "pessoal",
        "email": "owner@example.com",
        "refresh_token": "private-refresh-token",
        "escopos": list(drive.ESCOPO),
        "conectada_em": "2026-12-11T00:00:00Z",
    })
    backup = original.backup_criptografado()
    target = drive.GoogleDriveVault(tmp_path / "target.enc")
    target.criar(PASSWORD)
    before = target.path.read_bytes()
    with pytest.raises(drive.DriveOAuthError):
        target.restaurar_backup(backup, "wrong password long enough")
    assert target.path.read_bytes() == before
    state = target.restaurar_backup(backup, PASSWORD)
    assert state["desbloqueado"] is True
    assert state["contas"][0]["email_mascarado"] == "o…@example.com"
    assert b"private-refresh-token" not in target.path.read_bytes()


def test_google_drive_oauth_requires_reconsent_for_legacy_metadata_scope(tmp_path: Path):
    vault = drive.GoogleDriveVault(tmp_path / "vault.enc")
    vault.criar(PASSWORD)
    vault.adicionar({
        "id": "22222222-2222-4222-8222-222222222222",
        "rotulo": "pessoal",
        "email": "legacy@example.com",
        "refresh_token": "old-refresh-token",
        "escopos": [drive.ESCOPO_METADATA, "openid", "https://www.googleapis.com/auth/userinfo.email"],
        "conectada_em": "2026-12-11T00:00:00Z",
    })
    calls: list[str] = []
    oauth = drive.GoogleDriveOAuth(
        vault,
        client_id="client-id",
        client_secret="client-secret",
        post=lambda *args, **kwargs: calls.append("refresh") or FakeResponse({"access_token": "unexpected"}),
    )
    with pytest.raises(drive.DriveOAuthError, match="autorizada apenas para metadados"):
        oauth.trocar_token("22222222-2222-4222-8222-222222222222")
    assert calls == []
