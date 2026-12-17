from __future__ import annotations

import json
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from fastapi.testclient import TestClient

from server import app as app_module
from server import drive_organizer, google_drive_accounts
from server.app import create_app
from server.skill_registry import build_registry

# Montagem fragmentada para que secret scanners não confundam fixtures com credenciais reais.
TEST_CLIENT_ID = "123456789012-" + "abcdefghijklmnopqrstuv" + ".apps.googleusercontent.com"
TEST_CLIENT_SECRET = "GOCSPX-" + "test_secret-value-0123456789"


class FakeOAuth:
    def __init__(self) -> None:
        self.canceled: list[str] = []

    def iniciar(self, rotulo: str) -> dict[str, str]:
        return {"url": "https://accounts.google.com/test?code=not-a-real-code", "rotulo": rotulo, "state": "hidden-state"}

    def concluir(self, *, state: str, code: str) -> dict:
        assert state == "valid-state"
        assert code == "one-time-code"
        return {"conta": {"id": "x", "rotulo": "pessoal"}, "cofre": {}}

    def cancelar(self, state: str) -> None:
        self.canceled.append(state)

    def trocar_token(self, conta_id: str) -> str:
        assert conta_id == "11111111-1111-4111-8111-111111111111"
        return "access-token-never-returned"


def make_client(tmp_path: Path, monkeypatch):
    monkeypatch.setattr(app_module, "PROJECT_ROOT", tmp_path)
    monkeypatch.setattr(google_drive_accounts, "caminho_cofre", lambda *_: tmp_path / "drive-vault.enc")
    monkeypatch.setattr(google_drive_accounts, "caminho_config_oauth_local", lambda *_: tmp_path / "perfil-local" / "google-drive-oauth.json")
    monkeypatch.setenv("JARVIS_GOOGLE_OAUTH_CLIENT_ID", "test-client-id")
    monkeypatch.setenv("JARVIS_GOOGLE_OAUTH_CLIENT_SECRET", "test-client-secret")
    monkeypatch.setenv("JARVIS_GOOGLE_OAUTH_REDIRECT_URI", google_drive_accounts.REDIRECT_URI_PADRAO)
    monkeypatch.setenv("JARVIS_HOST_TOKEN_SILENCIOSO", "1")
    app = create_app(registry=build_registry(tmp_path / "files"))
    return app, TestClient(app, follow_redirects=False)


def _oauth_web_json(*, redirect_uri: str = google_drive_accounts.REDIRECT_URI_PADRAO) -> bytes:
    return json.dumps({"web": {
        "client_id": TEST_CLIENT_ID,
        "client_secret": TEST_CLIENT_SECRET,
        "redirect_uris": [redirect_uri],
    }}).encode()


def test_importar_json_oauth_salva_perfil_local_sem_devolver_credenciais(tmp_path: Path, monkeypatch):
    app, client = make_client(tmp_path, monkeypatch)
    perfil_path = tmp_path / "perfil-local" / "google-drive-oauth.json"
    conteudo = _oauth_web_json()

    resposta = client.post(
        "/api/drive/oauth/configure",
        files={"arquivo": ("client_secret_local.json", conteudo, "application/json")},
    )

    assert resposta.status_code == 200
    assert resposta.json() == {"ok": True, "oauth_configurado": True, "salvo_localmente": True}
    assert TEST_CLIENT_SECRET not in resposta.text
    assert TEST_CLIENT_ID not in resposta.text
    assert app.state.google_drive_oauth.client_secret == TEST_CLIENT_SECRET
    assert google_drive_accounts.carregar_cliente_oauth_local(perfil_path) == (
        TEST_CLIENT_ID,
        TEST_CLIENT_SECRET,
    )
    assert not (tmp_path / ".env").exists()
    assert app.state.google_drive_vault.estado()["contas"] == []

    monkeypatch.delenv("JARVIS_GOOGLE_OAUTH_CLIENT_ID")
    monkeypatch.delenv("JARVIS_GOOGLE_OAUTH_CLIENT_SECRET")
    monkeypatch.delenv("JARVIS_GOOGLE_OAUTH_REDIRECT_URI")
    reiniciado = create_app(registry=build_registry(tmp_path / "files-after-restart"))
    assert reiniciado.state.google_drive_oauth.client_id == TEST_CLIENT_ID
    assert reiniciado.state.google_drive_oauth.client_secret == TEST_CLIENT_SECRET


def test_importar_json_oauth_recusa_callback_diferente_sem_gravar(tmp_path: Path, monkeypatch):
    app, client = make_client(tmp_path, monkeypatch)
    conteudo = _oauth_web_json(redirect_uri="https://attacker.example/callback")

    resposta = client.post(
        "/api/drive/oauth/configure",
        files={"arquivo": ("client_secret_local.json", conteudo, "application/json")},
    )

    assert resposta.status_code == 400
    assert "callback local" in resposta.json()["error"]["message"]
    assert TEST_CLIENT_SECRET not in resposta.text
    assert not (tmp_path / "perfil-local" / "google-drive-oauth.json").exists()
    assert app.state.google_drive_oauth.client_id == "test-client-id"


def test_importar_json_oauth_recusa_cliente_remoto(tmp_path: Path, monkeypatch):
    app, _ = make_client(tmp_path, monkeypatch)
    cliente = TestClient(app, client=("192.0.2.1", 1234))

    resposta = cliente.post(
        "/api/drive/oauth/configure",
        files={"arquivo": ("client_secret_local.json", _oauth_web_json(), "application/json")},
    )

    assert resposta.status_code == 403
    assert not (tmp_path / "perfil-local" / "google-drive-oauth.json").exists()


def test_drive_oauth_state_e_vault_sao_local_e_nao_expoem_segredos(tmp_path: Path, monkeypatch):
    app, client = make_client(tmp_path, monkeypatch)

    estado = client.get("/api/drive/state")
    assert estado.status_code == 200
    assert estado.json()["oauth_configurado"] is True
    assert estado.json()["cofre"]["contas"] == []

    criado = client.post("/api/drive/vault/create", json={"senha": "senha local de teste bem grande"})
    assert criado.status_code == 200
    assert criado.json()["cofre"]["desbloqueado"] is True

    inicio = client.post("/api/drive/oauth/start", json={"rotulo": "pessoal"})
    assert inicio.status_code == 200
    assert "test-client-secret" not in inicio.text
    assert google_drive_accounts.ESCOPO_DRIVE in parse_qs(urlparse(inicio.json()["url"]).query)["scope"][0]
    conta_adicional = client.post("/api/drive/oauth/start", json={"rotulo": "conta_20"})
    assert conta_adicional.status_code == 200
    invalida = client.post("/api/drive/oauth/start", json={"rotulo": "conta_21"})
    assert invalida.status_code == 409

    origem_estranha = client.post(
        "/api/drive/oauth/start",
        json={"rotulo": "jarvis_memoria"},
        headers={"Origin": "https://evil.example"},
    )
    assert origem_estranha.status_code == 403
    assert app.state.google_drive_vault.estado()["contas"] == []


def test_callback_oauth_so_local_e_codigo_nao_volta_na_url(tmp_path: Path, monkeypatch):
    app, client = make_client(tmp_path, monkeypatch)
    app.state.google_drive_oauth = FakeOAuth()

    externo = TestClient(app, client=("8.8.8.8", 1234)).post(
        "/api/drive/oauth/callback", data={"state": "valid-state", "code": "one-time-code"}
    )
    assert externo.status_code == 403

    resposta = client.post(
        "/api/drive/oauth/callback", data={"state": "valid-state", "code": "one-time-code"}
    )
    assert resposta.status_code == 303
    assert resposta.headers["location"].startswith("/configuracoes?drive-oauth=conectado")
    assert "one-time-code" not in resposta.headers["location"]
    assert "test-client-secret" not in resposta.text

    cancelado = client.post(
        "/api/drive/oauth/callback", data={"state": "cancel-state", "error": "access_denied"}
    )
    assert cancelado.status_code == 303
    assert app.state.google_drive_oauth.canceled == ["cancel-state"]


def test_acoes_drive_exigem_proposta_e_ticket_de_confirmacao_de_uso_unico(tmp_path: Path, monkeypatch):
    app, client = make_client(tmp_path, monkeypatch)
    conta_id = "11111111-1111-4111-8111-111111111111"

    class OAuth:
        def trocar_token(self, recebido: str) -> str:
            assert recebido == conta_id
            return "private-access-token"

    app.state.google_drive_oauth = OAuth()
    monkeypatch.setattr(google_drive_accounts, "obter_metadados_arquivo", lambda token, file_id: {
        "id": file_id,
        "name": "relatorio.pdf" if file_id == "file-1" else "Documentos",
        "mimeType": "application/pdf" if file_id == "file-1" else drive_organizer.GOOGLE_FOLDER,
        "parents": ["old-folder"] if file_id == "file-1" else [],
        "trashed": False,
    })
    chamadas: list[dict] = []
    monkeypatch.setattr(google_drive_accounts, "mover_arquivo_drive", lambda *args: chamadas.append({"acao": "mover", "args": args}) or {"id": "file-1", "nome": "relatorio.pdf"})

    preparada = client.post(
        f"/api/drive/accounts/{conta_id}/actions/prepare",
        json={"acao": "mover", "arquivo_id": "file-1", "pasta_destino_id": "folder-1"},
    )
    assert preparada.status_code == 200
    proposta = preparada.json()["proposta"]
    assert proposta["nome"] == "relatorio.pdf"
    assert proposta["pasta_destino_nome"] == "Documentos"
    assert preparada.json()["executado"] is False
    assert chamadas == []

    confirmada = client.post("/api/drive/accounts/actions/confirm", json={"ticket": proposta["ticket"], "confirmacao": "MOVER"})
    assert confirmada.status_code == 200
    assert chamadas[0]["acao"] == "mover"
    repetida = client.post("/api/drive/accounts/actions/confirm", json={"ticket": proposta["ticket"], "confirmacao": "MOVER"})
    assert repetida.status_code == 400
    assert len(chamadas) == 1


def test_copia_entre_contas_exige_acesso_destino_e_confirmacao_e_mantem_origem(tmp_path: Path, monkeypatch):
    app, client = make_client(tmp_path, monkeypatch)
    origem_id = "11111111-1111-4111-8111-111111111111"
    destino_id = "22222222-2222-4222-8222-222222222222"

    class OAuth:
        def trocar_token(self, conta_id: str) -> str:
            return f"token-{conta_id}"

    app.state.google_drive_oauth = OAuth()
    metadata_calls = []

    def metadata(token: str, file_id: str):
        metadata_calls.append((token, file_id))
        if file_id == "dest-folder":
            return {"id": file_id, "name": "Arquivos", "mimeType": drive_organizer.GOOGLE_FOLDER, "trashed": False}
        return {
            "id": file_id, "name": "relatorio.pdf", "mimeType": "application/pdf",
            "size": "12", "md5Checksum": "a" * 32, "trashed": False,
        }

    monkeypatch.setattr(google_drive_accounts, "obter_metadados_arquivo", metadata)
    copias = []
    monkeypatch.setattr(google_drive_accounts, "copiar_arquivo_entre_contas_drive", lambda token, file_id, folder_id: copias.append((token, file_id, folder_id)) or {"id": "copy-1", "nome": "relatorio.pdf", "verificacao": "md5_tamanho_mime"})
    lixeiras = []
    monkeypatch.setattr(google_drive_accounts, "enviar_para_lixeira_drive", lambda *args: lixeiras.append(args))

    preparada = client.post(f"/api/drive/accounts/{origem_id}/copy/prepare", json={
        "conta_destino_id": destino_id,
        "arquivo_id": "source-file",
        "pasta_destino_id": "dest-folder",
    })
    assert preparada.status_code == 200
    proposta = preparada.json()["proposta"]
    assert preparada.json()["server_side_copy"] is True
    assert preparada.json()["executado"] is False
    assert len(metadata_calls) == 3
    assert copias == []

    confirmada = client.post("/api/drive/accounts/actions/confirm", json={
        "ticket": proposta["ticket"], "confirmacao": "COPIAR_PARA_OUTRA_CONTA",
    })
    assert confirmada.status_code == 200
    assert copias == [(f"token-{destino_id}", "source-file", "dest-folder")]
    assert confirmada.json()["resultado"]["id"] == "copy-1"
    assert lixeiras == []
    repetida = client.post("/api/drive/accounts/actions/confirm", json={
        "ticket": proposta["ticket"], "confirmacao": "COPIAR_PARA_OUTRA_CONTA",
    })
    assert repetida.status_code == 400


def test_lote_lixeira_exige_preparacao_e_confirmacao_unica_e_limita_ate_mil(tmp_path: Path, monkeypatch):
    app, client = make_client(tmp_path, monkeypatch)
    conta_id = "11111111-1111-4111-8111-111111111111"
    app.state.google_drive_oauth = FakeOAuth()
    ids = [f"file-{numero}" for numero in range(3)]
    monkeypatch.setattr(google_drive_accounts, "obter_metadados_arquivo", lambda token, file_id: {
        "id": file_id,
        "name": f"foto-{file_id}.jpg",
        "mimeType": "image/jpeg",
        "trashed": False,
    })
    enviados = []
    monkeypatch.setattr(google_drive_accounts, "enviar_para_lixeira_drive", lambda token, file_id: enviados.append(file_id) or {"id": file_id, "nome": f"foto-{file_id}.jpg", "na_lixeira": True})

    preparada = client.post(
        f"/api/drive/accounts/{conta_id}/actions/trash-batch/prepare",
        json={"arquivo_ids": ids},
    )
    assert preparada.status_code == 200
    proposta = preparada.json()["proposta"]
    assert len(proposta["arquivos"]) == 3
    assert preparada.json()["executado"] is False
    assert enviados == []

    confirmada = client.post("/api/drive/accounts/actions/trash-batch/confirm", json={
        "ticket": proposta["ticket"], "confirmacao": "ENVIAR_A_LIXEIRA",
    })
    assert confirmada.status_code == 200
    assert confirmada.json()["ok"] is True
    assert {item["id"] for item in confirmada.json()["confirmados"]} == set(ids)
    assert set(enviados) == set(ids)
    repetida = client.post("/api/drive/accounts/actions/trash-batch/confirm", json={
        "ticket": proposta["ticket"], "confirmacao": "ENVIAR_A_LIXEIRA",
    })
    assert repetida.status_code == 400

    acima_do_limite = client.post(
        f"/api/drive/accounts/{conta_id}/actions/trash-batch/prepare",
        json={"arquivo_ids": [f"f-{numero}" for numero in range(1001)]},
    )
    assert acima_do_limite.status_code == 422


def test_inventario_api_e_somente_leitura_e_nao_devolve_token(tmp_path: Path, monkeypatch):
    app, client = make_client(tmp_path, monkeypatch)
    app.state.google_drive_oauth = FakeOAuth()
    itens = [
        {"id": "1", "name": "foto.jpg", "mimeType": "image/jpeg", "createdTime": "2026-01-02T00:00:00Z", "size": "8", "md5Checksum": "a" * 32},
        {"id": "2", "name": "foto-copia.jpg", "mimeType": "image/jpeg", "createdTime": "2026-01-03T00:00:00Z", "size": "8", "md5Checksum": "a" * 32},
    ]
    monkeypatch.setattr(google_drive_accounts, "inventariar_metadados", lambda token, **_: {"arquivos": itens, "quantidade": 2, "truncado": False, "busca_incompleta": False, "somente_metadados": True})

    resposta = client.get("/api/drive/accounts/11111111-1111-4111-8111-111111111111/inventory")

    assert resposta.status_code == 200
    resultado = resposta.json()
    assert resultado["inventario"]["quantidade"] == 2
    assert resultado["organizacao"]["destinos"] == {"Imagens/2026/01": 2}
    assert resultado["duplicados"]["quantidade_grupos"] == 1
    assert resultado["executado"] is False
    assert "access-token-never-returned" not in resposta.text
    assert "nenhum arquivo" not in resposta.text.lower()


def test_inventario_global_compara_contas_sem_escrever_no_drive(tmp_path: Path, monkeypatch):
    app, client = make_client(tmp_path, monkeypatch)
    cofre = app.state.google_drive_vault
    cofre.criar("senha local de teste forte")
    conta_ids = [
        "11111111-1111-4111-8111-111111111111",
        "22222222-2222-4222-8222-222222222222",
    ]
    for conta_id, rotulo, email in zip(conta_ids, ("pessoal", "jarvis_memoria"), ("pessoal@example.com", "memoria@example.com")):
        cofre.adicionar({
            "id": conta_id,
            "rotulo": rotulo,
            "email": email,
            "refresh_token": f"refresh-{rotulo}",
            "escopos": list(google_drive_accounts.ESCOPO),
            "conectada_em": "2026-01-01T00:00:00Z",
        })
    app.state.google_drive_oauth.trocar_token = lambda conta_id: f"token-{conta_id}"
    chamadas = []

    def inventario(token, **_):
        chamadas.append(token)
        seq = "a" if token.endswith(conta_ids[0]) else "b"
        return {
            "arquivos": [{
                "id": f"file-{seq}", "name": f"arquivo-{seq}.pdf", "mimeType": "application/pdf",
                "createdTime": "2026-02-03T00:00:00Z", "size": "25", "md5Checksum": "a" * 32,
            }],
            "quantidade": 1, "truncado": False, "busca_incompleta": False, "somente_metadados": True,
        }

    monkeypatch.setattr(google_drive_accounts, "inventariar_metadados", inventario)
    resposta = client.post("/api/drive/accounts/inventory-all", json={"conta_ids": conta_ids})

    assert resposta.status_code == 200
    resultado = resposta.json()
    assert resultado["inventario"]["quantidade"] == 2
    assert resultado["organizacao"]["destinos"] == {"Documentos/2026/02": 2}
    assert resultado["duplicados"]["quantidade_grupos"] == 1
    membros = resultado["duplicados"]["grupos"][0]["arquivos"]
    assert {item["conta_rotulo"] for item in membros} == {"pessoal", "jarvis_memoria"}
    assert {item["email_mascarado"] for item in membros} == {"p…@example.com", "m…@example.com"}
    assert len(chamadas) == 2
    assert resultado["executado"] is False
    assert "nenhum arquivo foi copiado" in resultado["aviso"]
    assert "refresh-" not in resposta.text and "token-" not in resposta.text


def test_inventario_global_recusa_conta_nao_conectada_e_ids_repetidos(tmp_path: Path, monkeypatch):
    app, client = make_client(tmp_path, monkeypatch)
    app.state.google_drive_vault.criar("senha local de teste forte")
    ids = ["11111111-1111-4111-8111-111111111111"] * 2
    repetida = client.post("/api/drive/accounts/inventory-all", json={"conta_ids": ids})
    assert repetida.status_code == 422

    desconhecida = client.post("/api/drive/accounts/inventory-all", json={
        "conta_ids": ["11111111-1111-4111-8111-111111111111", "22222222-2222-4222-8222-222222222222"],
    })
    assert desconhecida.status_code == 400
    assert "não está conectada" in desconhecida.json()["error"]["message"]


def test_drive_inventory_recusa_origem_remota(tmp_path: Path, monkeypatch):
    app, _ = make_client(tmp_path, monkeypatch)
    app.state.google_drive_oauth = FakeOAuth()
    cliente = TestClient(app, client=("192.0.2.1", 1234))

    resposta = cliente.get("/api/drive/accounts/11111111-1111-4111-8111-111111111111/inventory")

    assert resposta.status_code == 403


def test_drive_sync_folder_endpoint_creates_or_reuses_only_after_confirmation(tmp_path: Path, monkeypatch):
    app, client = make_client(tmp_path, monkeypatch)
    app.state.google_drive_oauth = FakeOAuth()
    calls = []

    def create(token: str):
        calls.append(token)
        return {"id": "folder-1", "nome": "JARVIS-SYNC-TEST", "criada": True}

    monkeypatch.setattr(google_drive_accounts, "criar_ou_obter_pasta_sincronizacao", create)
    response = client.post("/api/drive/accounts/11111111-1111-4111-8111-111111111111/sync-folder")

    assert response.status_code == 200
    assert response.json()["pasta"] == {"id": "folder-1", "nome": "JARVIS-SYNC-TEST", "criada": True}
    assert "access-token-never-returned" not in response.text
    assert calls == ["access-token-never-returned"]


def test_drive_sync_endpoint_repassa_ciphertext_opaco_sem_expor_token(tmp_path: Path, monkeypatch):
    app, client = make_client(tmp_path, monkeypatch)
    app.state.google_drive_oauth = FakeOAuth()
    received: list[tuple[str, bytes]] = []

    class SharedStore:
        def salvar(self, token: str, name: str, folder_id: str, content: bytes):
            assert token == "access-token-never-returned"
            assert folder_id == "folder-1"
            received.append((name, content))
            return {"id": "opaque-id", "modified_time": "2026-12-11T00:00:00Z"}

        def baixar(self, token: str, name: str, folder_id: str):
            assert token == "access-token-never-returned"
            assert name == google_drive_accounts.ARQUIVO_DADOS_COMPARTILHADOS
            assert folder_id == "folder-1"
            return b"opaque-ciphertext"

    app.state.google_drive_shared_store = SharedStore()
    monkeypatch.setattr(google_drive_accounts, "obter_metadados_arquivo", lambda *args: {
        "id": "folder-1", "name": "JARVIS-SYNC", "mimeType": drive_organizer.GOOGLE_FOLDER, "trashed": False,
    })
    path = "/api/drive/accounts/11111111-1111-4111-8111-111111111111/sync/dados?pasta_id=folder-1"
    uploaded = client.put(path, content=b"encrypted-browser-payload", headers={"Content-Type": "application/octet-stream"})
    assert uploaded.status_code == 200
    assert uploaded.json()["cifrado"] is True
    assert received == [(google_drive_accounts.ARQUIVO_DADOS_COMPARTILHADOS, b"encrypted-browser-payload")]
    downloaded = client.get(path)
    assert downloaded.status_code == 200
    assert downloaded.content == b"opaque-ciphertext"
    assert downloaded.headers["cache-control"] == "no-store"
    assert "access-token-never-returned" not in downloaded.text
