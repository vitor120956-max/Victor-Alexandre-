"""0.104.0 — as rotas do jogo no celular (`/api/celular/jogo…`).

O que estes testes seguram:

1. a página lê o app da frente da tela do celular e os controles aprendidos, e
   recebe `ok: False` com o motivo (em vez de um 500) quando não há aparelho;
2. a foto da tela do celular é um PNG só para o próprio PC (outro aparelho da
   rede e página de outro site recebem 403, sem captura), e a falha vira 503
   com o que fazer;
3. “aprender” é uma requisição longa que não estoura o tempo da API;
4. o fluxo de teclas da página em foco é **uma** requisição só (o limite de 40
   POST por minuto não pode virar 429 no meio de uma luta), processa as linhas
   na ordem e não morre com linha quebrada nem com erro de jogo;
5. página de fora não dispara nada (CSRF), e campo a mais é recusado.
"""
from __future__ import annotations

import asyncio
import socket
import threading
from pathlib import Path
from typing import Any

import httpx
import pytest
from fastapi.testclient import TestClient

from server import app as app_mod
from server import celular
from server import jogo_no_celular as jogo
from server import mapeamento
from server.skill_registry import build_registry
from server.tests.test_layout_do_jogo import tela_de_mentira
from server.tests.test_jogo_no_celular import (
    DEITADA,
    EM_PE,
    FOCO_JOGO,
    PACOTE,
    SERIAL,
    _AdbFalso,
    _ProcessoFalso,
    _Relogio,
    _despejo,
)


@pytest.fixture()
def cliente(tmp_path):
    registry = build_registry(tmp_path / "files")
    aplicacao = app_mod.create_app(registry=registry, agente_root=tmp_path)
    with TestClient(aplicacao) as test_client:
        yield test_client


@pytest.fixture()
def sem_aparelho(monkeypatch, tmp_path: Path):
    """O `celular` sem aparelho: `adb` e `scrcpy` instalados, nada conectado."""
    pasta = tmp_path / "scrcpy-win64-v5.0.1"
    pasta.mkdir()
    scrcpy = pasta / "scrcpy.exe"
    scrcpy.write_bytes(b"x")
    (pasta / "scrcpy-server").write_bytes(b"x" * 123456)
    monkeypatch.setattr(celular, "_exigir_ligado", lambda: None)
    monkeypatch.setattr(celular, "ferramentas", lambda: {"adb": "adb", "scrcpy": str(scrcpy)})
    monkeypatch.setattr(celular, "estado_do_espelho", lambda: {"serial": ""})
    return scrcpy


@pytest.fixture(autouse=True)
def _sem_sessao_global():
    jogo._PONTO_PENDENTE.clear()
    yield
    jogo.desligar()
    jogo._SESSAO = None
    jogo._PONTO_PENDENTE.clear()


# ── o estado ─────────────────────────────────────────────────────────────────
def test_a_pagina_le_o_app_da_tela_e_os_controles(cliente: TestClient, sem_aparelho, monkeypatch, tmp_path):
    monkeypatch.setattr(jogo.dados, "raiz", lambda: tmp_path)
    monkeypatch.setattr(celular, "_rodar", _AdbFalso(janelas=[FOCO_JOGO + EM_PE]))
    jogo.salvar_tecla(PACOTE, "J", 0.9, 0.5, nome="Luta 3D", raiz=tmp_path)
    corpo = cliente.get("/api/celular/jogo").json()
    assert corpo["ok"] is True
    assert corpo["pacote"] == PACOTE
    assert corpo["reconhecido"] is True
    assert corpo["nome"] == "Luta 3D"
    assert corpo["teclas"] == [
        {"tecla": "J", "rotulo": "J", "codigos": ["KeyJ"], "tipo": "botao", "fx": 0.9, "fy": 0.5}
    ]
    assert [j["pacote"] for j in corpo["jogos"]] == [PACOTE]
    assert corpo["sessao"]["ligado"] is False
    assert corpo["tela"] == {"largura": 1080, "altura": 2340, "giro": 0, "fonte": "dumpsys window"}


def test_sem_aparelho_a_rota_responde_ok_false(cliente: TestClient, sem_aparelho, monkeypatch, tmp_path):
    monkeypatch.setattr(jogo.dados, "raiz", lambda: tmp_path)
    monkeypatch.setattr(celular, "_rodar", _AdbFalso(dispositivos=""))
    jogo.salvar_tecla(PACOTE, "J", 0.9, 0.5, raiz=tmp_path)
    resposta = cliente.get("/api/celular/jogo")
    assert resposta.status_code == 200, resposta.text
    corpo = resposta.json()
    assert corpo["ok"] is False
    assert "Nenhum celular conectado" in corpo["erro"]
    # A lista de jogos não depende do aparelho: a tela continua mostrando.
    assert [j["pacote"] for j in corpo["jogos"]] == [PACOTE]


def test_a_foto_da_tela_e_um_png(cliente: TestClient, monkeypatch):
    monkeypatch.setattr(jogo, "capturar_tela", lambda **k: (b"\x89PNG\r\n\x1a\n" + b"x" * 40, {"largura": 1080, "altura": 2340}))
    resposta = cliente.get("/api/celular/jogo/tela")
    assert resposta.status_code == 200
    assert resposta.headers["content-type"] == "image/png"
    assert resposta.content.startswith(b"\x89PNG")
    assert resposta.headers["cache-control"] == "no-store"


def test_a_foto_da_tela_nao_sai_para_outro_aparelho(tmp_path):
    """A tela do celular pode ter conversa e banco: a foto é só do próprio PC.

    O `TestClient` não tem IP próprio (ele é sempre a própria máquina), então
    aqui o pedido vem de um endereço da rede, como o de um celular.
    """
    aplicacao = app_mod.create_app(registry=build_registry(tmp_path / "files"), agente_root=tmp_path)

    async def principal() -> httpx.Response:
        transporte = httpx.ASGITransport(app=aplicacao, client=("192.168.15.99", 40000))
        async with httpx.AsyncClient(transport=transporte, base_url="http://192.168.15.10:8000") as de_fora:
            return await de_fora.get("/api/celular/jogo/tela")

    resposta = asyncio.run(principal())
    assert resposta.status_code == 403
    assert "próprio PC" in resposta.json()["detail"]


def test_a_foto_da_tela_nao_e_capturada_para_quem_nao_pode_ver(tmp_path, monkeypatch):
    """Recusado antes de olhar o aparelho: quem não pode ver não paga a captura."""
    monkeypatch.setattr(
        jogo, "capturar_tela",
        lambda: pytest.fail("a tela do celular foi capturada para um pedido recusado"),
    )
    aplicacao = app_mod.create_app(registry=build_registry(tmp_path / "files"), agente_root=tmp_path)

    async def principal() -> httpx.Response:
        transporte = httpx.ASGITransport(app=aplicacao, client=("192.168.15.99", 40000))
        async with httpx.AsyncClient(transport=transporte, base_url="http://192.168.15.10:8000") as de_fora:
            return await de_fora.get("/api/celular/jogo/tela")

    assert asyncio.run(principal()).status_code == 403


def test_pagina_de_outro_site_nao_pega_a_foto(cliente: TestClient):
    """Mesma máquina, página de fora: o navegador manda `Origin` e a foto é recusada."""
    resposta = cliente.get("/api/celular/jogo/tela", headers={"origin": "https://site-de-fora.example"})
    assert resposta.status_code == 403


def test_a_foto_que_falha_vira_503_com_o_que_fazer(cliente: TestClient, monkeypatch):
    def falhar(**_k):
        raise jogo.JogoError("O aparelho não devolveu uma imagem da tela. A tela está acesa?")

    monkeypatch.setattr(jogo, "capturar_tela", falhar)
    resposta = cliente.get("/api/celular/jogo/tela")
    assert resposta.status_code == 503
    assert "tela está acesa" in resposta.json()["detail"]


# ── aprender ─────────────────────────────────────────────────────────────────
def test_aprender_devolve_o_ponto(cliente: TestClient, monkeypatch):
    monkeypatch.setattr(
        jogo, "aprender",
        lambda **k: {"ok": True, "pacote": PACOTE, "ponto": {"x": 1139, "y": 500, "fx": 0.4876, "fy": 0.463}, "resposta": "Achei."},
    )
    corpo = cliente.post("/api/celular/jogo/aprender", json={"espera": 10}).json()
    assert corpo["ok"] is True
    assert corpo["ponto"]["x"] == 1139


def test_aprender_sem_toque_vira_409_com_a_instrucao(cliente: TestClient, monkeypatch):
    def sem_toque(**_k):
        raise jogo.JogoError("Não vi nenhum toque novo em 25 s. Toque no botão do jogo e **segure por um segundo**.")

    monkeypatch.setattr(jogo, "aprender", sem_toque)
    resposta = cliente.post("/api/celular/jogo/aprender", json={})
    assert resposta.status_code == 409
    assert "segure por um segundo" in resposta.json()["detail"]


def test_aprender_recebe_a_espera_do_pedido(cliente: TestClient, monkeypatch):
    vistas: dict[str, Any] = {}

    def aprender(**k):
        vistas.update(k)
        return {"ok": True}

    monkeypatch.setattr(jogo, "aprender", aprender)
    cliente.post("/api/celular/jogo/aprender", json={"espera": 40})
    assert vistas["espera"] == 40.0
    # Fora do limite do modelo: 422, sem chamar nada.
    assert cliente.post("/api/celular/jogo/aprender", json={"espera": 600}).status_code == 422
    assert cliente.post("/api/celular/jogo/aprender", json={"espera": 10, "extra": 1}).status_code == 422


# ── salvar e esquecer ────────────────────────────────────────────────────────
def test_salvar_grava_a_tecla_no_ponto(cliente: TestClient, monkeypatch, tmp_path):
    monkeypatch.setattr(jogo.dados, "raiz", lambda: tmp_path)
    corpo = cliente.post(
        "/api/celular/jogo/salvar",
        json={"pacote": PACOTE, "tecla": "KeyJ", "fx": 0.9, "fy": 0.5, "nome": "Luta 3D"},
    ).json()
    assert corpo["teclas"] == [
        {"tecla": "J", "rotulo": "J", "codigos": ["KeyJ"], "tipo": "botao", "fx": 0.9, "fy": 0.5}
    ]
    assert jogo.listar(tmp_path)[0]["nome"] == "Luta 3D"


def test_salvar_analogico_pede_a_direcao(cliente: TestClient, monkeypatch, tmp_path):
    """0.105.0 — o analógico: centro e direção. Sem direção, a rota diz o que
    falta (400) e não grava."""
    monkeypatch.setattr(jogo.dados, "raiz", lambda: tmp_path)
    sem = cliente.post(
        "/api/celular/jogo/salvar",
        json={"pacote": PACOTE, "tecla": "W", "fx": 0.2, "fy": 0.7, "tipo": "analogico"},
    )
    assert sem.status_code == 400
    assert "precisa da direção" in sem.json()["detail"]

    corpo = cliente.post(
        "/api/celular/jogo/salvar",
        json={
            "pacote": PACOTE, "tecla": "W", "fx": 0.2, "fy": 0.7, "tipo": "analogico",
            "destino": {"fx": 0.2, "fy": 0.55},
        },
    ).json()
    assert corpo["tipo"] == "analogico"
    assert corpo["destino"] == {"fx": 0.2, "fy": 0.55}
    assert jogo.listar(tmp_path)[0]["teclas"][0]["destino"] == {"fx": 0.2, "fy": 0.55}

    # Campo a mais (ou tipo inventado) é recusado antes de chegar ao servidor.
    assert cliente.post(
        "/api/celular/jogo/salvar",
        json={"pacote": PACOTE, "tecla": "W", "fx": 0.2, "fy": 0.7, "tipo": "manivela"},
    ).status_code == 422
    assert cliente.post(
        "/api/celular/jogo/salvar",
        json={
            "pacote": PACOTE, "tecla": "W", "fx": 0.2, "fy": 0.7, "tipo": "analogico",
            "destino": {"fx": 0.2, "fy": 0.55, "extra": 1},
        },
    ).status_code == 422


def test_salvar_com_um_lado_so_e_recusado(cliente: TestClient):
    resposta = cliente.post("/api/celular/jogo/salvar", json={"pacote": PACOTE, "tecla": "J", "fx": 0.9})
    assert resposta.status_code == 400
    assert "dois lados" in resposta.json()["detail"]


def test_salvar_tecla_do_sistema_e_recusado(cliente: TestClient):
    resposta = cliente.post("/api/celular/jogo/salvar", json={"pacote": PACOTE, "tecla": "Escape", "fx": 0.5, "fy": 0.5})
    assert resposta.status_code == 400
    assert "atalhos do Windows" in resposta.json()["detail"]


def test_salvar_ponto_fora_da_tela_e_recusado(cliente: TestClient):
    resposta = cliente.post("/api/celular/jogo/salvar", json={"pacote": PACOTE, "tecla": "J", "fx": 1.5, "fy": 0.5})
    assert resposta.status_code == 422


def test_esquecer_uma_tecla_e_o_jogo_inteiro(cliente: TestClient, monkeypatch, tmp_path):
    monkeypatch.setattr(jogo.dados, "raiz", lambda: tmp_path)
    jogo.salvar_tecla(PACOTE, "J", 0.9, 0.5, raiz=tmp_path)
    jogo.salvar_tecla(PACOTE, "K", 0.8, 0.6, raiz=tmp_path)
    assert cliente.post("/api/celular/jogo/esquecer", json={"pacote": PACOTE, "tecla": "J"}).json() == {"ok": True, "removida": True}
    assert cliente.post("/api/celular/jogo/esquecer", json={"pacote": PACOTE, "tecla": "J"}).json() == {"ok": True, "removida": False}
    assert cliente.post("/api/celular/jogo/esquecer", json={"pacote": PACOTE}).json() == {"ok": True, "removido": True}
    assert jogo.listar(tmp_path) == []


# ── ligar, desligar, tocar ───────────────────────────────────────────────────
def test_ligar_e_desligar(cliente: TestClient, monkeypatch):
    monkeypatch.setattr(jogo, "ligar", lambda **k: {"ligado": True, "teclado": "gancho"})
    monkeypatch.setattr(jogo, "desligar", lambda: {"ligado": False})
    assert cliente.post("/api/celular/jogo/ligar").json()["ligado"] is True
    assert cliente.post("/api/celular/jogo/desligar").json()["ligado"] is False


def test_ligar_sem_aparelho_vira_409(cliente: TestClient, monkeypatch):
    def sem_aparelho(**_k):
        raise jogo.JogoError("Nenhum celular conectado.")

    monkeypatch.setattr(jogo, "ligar", sem_aparelho)
    resposta = cliente.post("/api/celular/jogo/ligar")
    assert resposta.status_code == 409
    assert "Nenhum celular conectado" in resposta.json()["detail"]


def test_ligar_e_desligar_de_verdade(sem_aparelho, monkeypatch, tmp_path):
    """O caminho inteiro: a rota abre a conexão de toque, toca e fecha.

    Só o `adb`, o processo do servidor de toque e o socket são de mentira.
    """
    a, b = socket.socketpair()
    b.settimeout(3)
    monkeypatch.setattr(jogo.dados, "raiz", lambda: tmp_path)
    adb = _AdbFalso(janelas=[FOCO_JOGO + EM_PE])
    monkeypatch.setattr(celular, "_rodar", adb)
    monkeypatch.setattr(jogo.subprocess, "Popen", lambda argumentos, **k: _ProcessoFalso(argumentos))
    monkeypatch.setattr(socket, "create_connection", lambda endereco, timeout: a)
    jogo.salvar_tecla(PACOTE, "J", 0.5, 0.5, raiz=tmp_path)
    registry = build_registry(tmp_path / "files")
    aplicacao = app_mod.create_app(registry=registry, agente_root=tmp_path)
    try:
        with TestClient(aplicacao) as test_client:
            resposta = test_client.post("/api/celular/jogo/ligar")
            assert resposta.status_code == 200, resposta.text
            corpo = resposta.json()
            assert corpo["ligado"] is True
            assert corpo["serial"] == SERIAL
            assert adb.bolinha == "1"
            # A página pergunta o tempo todo: quem responde é o vigia.
            estado = test_client.get("/api/celular/jogo").json()
            assert estado["pacote"] == PACOTE
            assert estado["reconhecido"] is True
            # E o botão “Testar” da tecla dá um toque de verdade no socket.
            assert test_client.post(
                "/api/celular/jogo/tecla", json={"pacote": PACOTE, "tecla": "J"}
            ).json()["ok"] is True
            desceu = b.recv(32)
            assert desceu[0] == mapeamento.TIPO_TOQUE and desceu[1] == mapeamento.ACAO_DOWN
            assert test_client.post("/api/celular/jogo/desligar").json()["ligado"] is False
            assert adb.bolinha == "0"
            assert adb.tunel_removido is True and adb.jar_removido is True
    finally:
        for s in (a, b):
            try:
                s.close()
            except OSError:
                pass


def test_tocar_uma_tecla(cliente: TestClient, monkeypatch):
    vistos: list[tuple[str, str, str]] = []
    monkeypatch.setattr(jogo, "tocar", lambda pacote, tecla: vistos.append(("tocar", pacote, tecla)) or {"ok": True})
    monkeypatch.setattr(jogo, "apertar", lambda pacote, tecla: vistos.append(("apertar", pacote, tecla)) or {"ok": True})
    monkeypatch.setattr(jogo, "soltar", lambda pacote, tecla: vistos.append(("soltar", pacote, tecla)) or {"ok": True})
    assert cliente.post("/api/celular/jogo/tecla", json={"pacote": PACOTE, "tecla": "J"}).json() == {"ok": True}
    assert cliente.post("/api/celular/jogo/tecla", json={"pacote": PACOTE, "tecla": "J", "acao": "apertar"}).status_code == 200
    assert vistos == [("tocar", PACOTE, "J"), ("apertar", PACOTE, "J")]
    assert cliente.post("/api/celular/jogo/tecla", json={"pacote": PACOTE, "tecla": "J", "acao": "voar"}).status_code == 422


def test_tocar_sem_sessao_vira_409(cliente: TestClient):
    resposta = cliente.post("/api/celular/jogo/tecla", json={"pacote": PACOTE, "tecla": "J"})
    assert resposta.status_code == 409
    assert "controles estão desligados" in resposta.json()["detail"]


def test_testar_o_teclado(cliente: TestClient, monkeypatch):
    monkeypatch.setattr(jogo, "testar_teclado", lambda **k: {"ok": True, "tecla": "K", "vk": 0x4B, "abaixada": True})
    assert cliente.post("/api/celular/jogo/teclado").json()["tecla"] == "K"


# ── o fluxo de teclas da página em foco ──────────────────────────────────────
def _dubles_do_fluxo(monkeypatch, falhar: str = ""):
    chamadas: list[tuple[str, str, str]] = []
    foco: list[bool] = []
    processou = threading.Event()

    def registrar(nome: str):
        def funcao(pacote: str, tecla: str) -> dict[str, Any]:
            chamadas.append((nome, pacote, tecla))
            processou.set()
            if nome == falhar:
                raise jogo.JogoError("A conexão de toque caiu.")
            return {"ok": True}

        return funcao

    monkeypatch.setattr(jogo, "apertar", registrar("apertar"))
    monkeypatch.setattr(jogo, "soltar", registrar("soltar"))
    monkeypatch.setattr(jogo, "tocar", registrar("tocar"))
    monkeypatch.setattr(jogo, "relatar_foco_da_pagina", foco.append)
    return chamadas, foco, processou


def test_o_fluxo_de_teclas_e_uma_requisicao_so(cliente: TestClient, monkeypatch):
    chamadas, foco, _processou = _dubles_do_fluxo(monkeypatch)
    linhas = [
        b'{"acao":"foco"}\n',
        b'{"acao":"apertar","pacote":"com.jogo.luta","tecla":"J"}\n',
        b'{"acao":"soltar","tecla":"J"}\n',
        b'{"acao":"tocar","tecla":"K"}\n',
        b'{"acao":"apertar","tecla":"J"}\n',
    ]
    resposta = cliente.post("/api/celular/jogo/teclas", content=iter(linhas))
    assert resposta.status_code == 200, resposta.text
    assert resposta.json() == {"ok": True, "linhas": 5}
    assert chamadas == [
        ("apertar", "com.jogo.luta", "J"),
        ("soltar", "", "J"),
        ("tocar", "", "K"),
        ("apertar", "", "J"),
    ]
    # A página é dona do teclado enquanto o fluxo está aberto; ao fechar, não é mais.
    assert foco == [True, True, False]


def test_o_fluxo_nao_morre_com_linha_quebrada_nem_com_erro_de_jogo(cliente: TestClient, monkeypatch):
    chamadas, _foco, _processou = _dubles_do_fluxo(monkeypatch, falhar="apertar")
    linhas = [
        b'nao e json\n',
        b'\n',
        b'["lista","solta"]\n',
        b'{"acao":"voar","tecla":"J"}\n',
        b'{"acao":"apertar","tecla":"J"}\n',
        b'{"acao":"tocar","tecla":"K"}\n',
    ]
    resposta = cliente.post("/api/celular/jogo/teclas", content=iter(linhas))
    assert resposta.status_code == 200
    assert resposta.json()["linhas"] == 6
    assert chamadas == [("apertar", "", "J"), ("tocar", "", "K")], "o erro de jogo não derruba o fluxo"


def test_o_fluxo_processa_cada_linha_assim_que_chega(tmp_path, monkeypatch):
    """O ponto de mandar as teclas por uma requisição longa é este: a tecla
    aperta e o toque acontece na hora, não quando a página fechar a conexão.

    O `TestClient` roda o corpo do pedido dentro do laço do servidor, então
    aqui o pedido é feito de verdade por um cliente assíncrono: o gerador só
    escreve a segunda linha depois que o servidor processou a primeira.
    """
    registry = build_registry(tmp_path / "files")
    aplicacao = app_mod.create_app(registry=registry, agente_root=tmp_path)
    chamadas: list[tuple[str, str]] = []
    foco: list[bool] = []

    async def principal() -> httpx.Response:
        laco = asyncio.get_running_loop()
        processou = asyncio.Event()

        def registrar(nome: str):
            def funcao(pacote: str, tecla: str) -> dict[str, Any]:
                chamadas.append((nome, tecla))
                laco.call_soon_threadsafe(processou.set)
                return {"ok": True}

            return funcao

        monkeypatch.setattr(jogo, "apertar", registrar("apertar"))
        monkeypatch.setattr(jogo, "soltar", registrar("soltar"))
        monkeypatch.setattr(jogo, "relatar_foco_da_pagina", foco.append)

        async def corpo():
            yield b'{"acao":"apertar","tecla":"J"}\n'
            await asyncio.wait_for(processou.wait(), 3)
            processou.clear()
            yield b'{"acao":"soltar","tecla":"J"}\n'
            await asyncio.wait_for(processou.wait(), 3)

        transporte = httpx.ASGITransport(app=aplicacao)
        async with httpx.AsyncClient(transport=transporte, base_url="http://testserver") as cliente:
            return await cliente.post("/api/celular/jogo/teclas", content=corpo())

    resposta = asyncio.run(principal())
    assert resposta.status_code == 200, resposta.text
    assert resposta.json() == {"ok": True, "linhas": 2}
    assert chamadas == [("apertar", "J"), ("soltar", "J")]
    assert foco == [True, False]


def test_a_ultima_linha_sem_quebra_e_processada(cliente: TestClient, monkeypatch):
    chamadas, _foco, _processou = _dubles_do_fluxo(monkeypatch)
    resposta = cliente.post("/api/celular/jogo/teclas", content=iter([b'{"acao":"tocar","tecla":"J"}']))
    assert resposta.json() == {"ok": True, "linhas": 1}
    assert chamadas == [("tocar", "", "J")]


def test_linha_gigante_e_recusada(cliente: TestClient, monkeypatch):
    _chamadas, foco, _processou = _dubles_do_fluxo(monkeypatch)
    resposta = cliente.post("/api/celular/jogo/teclas", content=iter([b"x" * 5000]))
    assert resposta.status_code == 400
    assert foco == [True, False], "o teclado volta a ser do dono mesmo com o fluxo recusado"


def test_pagina_de_fora_nao_dispara_o_fluxo(cliente: TestClient):
    resposta = cliente.post(
        "/api/celular/jogo/teclas", content=iter([b'{"acao":"tocar","tecla":"J"}\n']),
        headers={"Origin": "http://outro-site.example"},
    )
    assert resposta.status_code == 403
    assert resposta.json()["error"]["code"] == "ORIGEM_RECUSADA"


# ── o layout que o JARVIS monta (0.105.0) ────────────────────────────────────
def test_layout_devolve_a_proposta_sem_gravar(cliente: TestClient, sem_aparelho, monkeypatch, tmp_path):
    monkeypatch.setattr(jogo.dados, "raiz", lambda: tmp_path)
    monkeypatch.setattr(celular, "_rodar", _AdbFalso(janelas=[FOCO_JOGO + DEITADA]))
    monkeypatch.setattr(
        jogo, "capturar_tela",
        lambda **k: (tela_de_mentira(largura=2340, altura=1080), {"largura": 2340, "altura": 1080}),
    )
    corpo = cliente.post("/api/celular/jogo/layout").json()
    assert corpo["ok"] is True
    assert corpo["pacote"] == PACOTE
    assert corpo["analogico"]["fx"] == pytest.approx(0.2, abs=0.01)
    assert [item["tecla"] for item in corpo["teclas"] if item["tipo"] == "analogico"] == [
        "W", "A", "S", "D",
    ]
    assert jogo.listar(tmp_path) == [], "ver o layout não grava nada"


def test_layout_sem_jogo_na_tela_responde_409(cliente: TestClient, sem_aparelho, monkeypatch):
    monkeypatch.setattr(celular, "_rodar", _AdbFalso(janelas=["  mCurrentFocus=null\n"]))
    resposta = cliente.post("/api/celular/jogo/layout")
    assert resposta.status_code == 409
    assert "nenhum app aberto" in resposta.json()["detail"]


def test_montar_grava_o_layout_revisado(cliente: TestClient, monkeypatch, tmp_path):
    monkeypatch.setattr(jogo.dados, "raiz", lambda: tmp_path)
    jogo.salvar_tecla(PACOTE, "J", 0.9, 0.5, raiz=tmp_path)
    resposta = cliente.post(
        "/api/celular/jogo/montar",
        json={
            "pacote": PACOTE,
            "nome": "Luta 3D",
            "teclas": [
                {"tecla": "W", "tipo": "analogico", "fx": 0.2, "fy": 0.7, "destino": {"fx": 0.2, "fy": 0.55}},
                {"tecla": "NUMPAD_1", "fx": 0.87, "fy": 0.54},
            ],
        },
    )
    assert resposta.status_code == 200, resposta.text
    corpo = resposta.json()
    assert corpo["ok"] is True and corpo["salvas"] == 2
    teclas = {item["tecla"]: item for item in jogo.listar(tmp_path)[0]["teclas"]}
    assert set(teclas) == {"J", "W", "NUMPAD_1"}, "o que não estava na lista ficou"
    assert teclas["W"]["destino"] == {"fx": 0.2, "fy": 0.55}


def test_montar_recusa_o_que_nao_presta(cliente: TestClient, monkeypatch, tmp_path):
    monkeypatch.setattr(jogo.dados, "raiz", lambda: tmp_path)
    sem_teclas = cliente.post("/api/celular/jogo/montar", json={"pacote": PACOTE, "teclas": []})
    assert sem_teclas.status_code == 422
    analogico_sem_direcao = cliente.post(
        "/api/celular/jogo/montar",
        json={"pacote": PACOTE, "teclas": [{"tecla": "W", "tipo": "analogico", "fx": 0.2, "fy": 0.7}]},
    )
    assert analogico_sem_direcao.status_code == 400
    assert "precisa da direção" in analogico_sem_direcao.json()["detail"]
    tecla_do_sistema = cliente.post(
        "/api/celular/jogo/montar",
        json={"pacote": PACOTE, "teclas": [{"tecla": "Escape", "fx": 0.5, "fy": 0.5}]},
    )
    assert tecla_do_sistema.status_code == 400
    assert jogo.listar(tmp_path) == []
