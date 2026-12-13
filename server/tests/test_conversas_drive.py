from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from server import conversas_drive
from server.app import create_app
from server.skill_registry import build_registry


def test_grava_so_na_pasta_conversas_mascara_segredos_e_anota_revisao(tmp_path: Path) -> None:
    raiz = tmp_path / "Meu Drive"
    raiz.mkdir()
    instante = datetime(2026, 1, 3, 10, 30, tzinfo=timezone.utc)

    resultado = conversas_drive.salvar_transcricao(
        texto=(
            "Oi, meu telefone é (48) 99999-1234.\n"
            "Minha senha: segredo-123.\n"
            "Agência 1234 e conta 56789.\n"
            "Cartão 4111 1111 1111 1111."
        ),
        aplicativo="WhatsApp",
        titulo_conversa="Mãe\nTítulo extra",
        request_id="8a2c6648-77fc-4a50-9a6d-08b206c49683",
        truncada=True,
        raiz_drive=raiz,
        agora=instante,
    )

    assert resultado["criado"] is True
    assert resultado["pasta"] == "Conversas"
    assert resultado["arquivo"].startswith("conversa_Mae_Titulo_extra_")
    assert resultado["revisar_em"] == "2026-02-02"
    assert resultado["conteudos_ocultados"] == 2
    arquivos = list((raiz / "Conversas").glob("*.txt"))
    assert len(arquivos) == 1
    assert arquivos[0].parent == raiz / "Conversas"
    assert "Mãe Título extra" in arquivos[0].read_text(encoding="utf-8")
    assert "Limite de leitura atingido: sim" in arquivos[0].read_text(encoding="utf-8")
    conteudo = arquivos[0].read_text(encoding="utf-8")
    assert "telefone é (48) 99999-1234" in conteudo
    assert "senha: segredo-123" not in conteudo
    assert "senha, PIN ou código" in conteudo
    assert "4111 1111 1111 1111" not in conteudo
    assert "Agência 1234 e conta 56789" in conteudo
    assert "Não foi enviado a uma IA" in conteudo


def test_retry_com_o_mesmo_request_id_nao_sobrescreve_nem_duplica(tmp_path: Path) -> None:
    raiz = tmp_path / "My Drive"
    raiz.mkdir()
    argumentos = {
        "texto": "Primeira transcrição",
        "aplicativo": "App",
        "titulo_conversa": "Conversa escolhida",
        "request_id": "8a2c6648-77fc-4a50-9a6d-08b206c49683",
        "raiz_drive": raiz,
        "agora": datetime(2026, 1, 3, 10, 30, tzinfo=timezone.utc),
    }
    primeira = conversas_drive.salvar_transcricao(**argumentos)
    caminho = raiz / "Conversas" / primeira["arquivo"]
    original = caminho.read_text(encoding="utf-8")

    repetida = conversas_drive.salvar_transcricao(
        **{**argumentos, "texto": "Outra tentativa com o mesmo ID", "agora": datetime(2026, 1, 4, tzinfo=timezone.utc)}
    )

    assert repetida["criado"] is False
    assert repetida["arquivo"] == primeira["arquivo"]
    assert caminho.read_text(encoding="utf-8") == original
    assert len(list((raiz / "Conversas").glob("*.txt"))) == 1


def test_recusa_transcricao_vazia_grande_ou_id_invalido(tmp_path: Path) -> None:
    raiz = tmp_path / "My Drive"
    raiz.mkdir()
    base = {
        "aplicativo": "App",
        "titulo_conversa": "Chat",
        "request_id": "8a2c6648-77fc-4a50-9a6d-08b206c49683",
        "raiz_drive": raiz,
    }
    for texto, id_ in (("", base["request_id"]), ("x" * (conversas_drive.LIMITE_TEXTO + 1), base["request_id"]), ("texto", "inválido")):
        with pytest.raises(conversas_drive.ConversaDriveError):
            conversas_drive.salvar_transcricao(**{**base, "texto": texto, "request_id": id_})
    assert not (raiz / "Conversas").exists()


def test_nao_escolhe_pasta_local_quando_drive_nao_esta_conectado(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(conversas_drive.dados, "detectar_drive", lambda: None)
    with pytest.raises(conversas_drive.ConversaDriveError, match="Google Drive sincronizada"):
        conversas_drive.salvar_transcricao(
            texto="texto", aplicativo="App", titulo_conversa="Chat",
            request_id="8a2c6648-77fc-4a50-9a6d-08b206c49683",
        )


def _payload(**sobreposicoes: object) -> dict[str, object]:
    payload: dict[str, object] = {
        "requestId": "8a2c6648-77fc-4a50-9a6d-08b206c49683",
        "appName": "WhatsApp",
        "chatTitle": "Mãe",
        "text": "Texto acessível selecionado",
        "truncated": False,
        "confirmed": True,
    }
    payload.update(sobreposicoes)
    return payload


def test_rota_movel_exige_confirmacao_e_nao_devolve_o_texto(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    raiz = tmp_path / "Meu Drive"
    raiz.mkdir()
    monkeypatch.setattr(conversas_drive.dados, "detectar_drive", lambda: raiz)
    cliente = TestClient(create_app(registry=build_registry(tmp_path / "files")))

    recusado = cliente.post("/api/celular/memoria/conversa", json=_payload(confirmed=False))
    assert recusado.status_code == 400
    assert not (raiz / "Conversas").exists()

    salvo = cliente.post("/api/celular/memoria/conversa", json=_payload())
    assert salvo.status_code == 200
    assert salvo.json()["result"]["criado"] is True
    assert "Texto acessível selecionado" not in salvo.text
    assert len(list((raiz / "Conversas").glob("*.txt"))) == 1


def test_rota_de_memoria_recusa_ip_publico(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    raiz = tmp_path / "Meu Drive"
    raiz.mkdir()
    monkeypatch.setattr(conversas_drive.dados, "detectar_drive", lambda: raiz)
    app = create_app(registry=build_registry(tmp_path / "files"))
    cliente = TestClient(app, client=("8.8.8.8", 12345))

    resposta = cliente.post("/api/celular/memoria/conversa", json=_payload())

    assert resposta.status_code == 403
    assert resposta.json()["error"]["code"] == "REDE_RECUSADA"
    assert not (raiz / "Conversas").exists()
