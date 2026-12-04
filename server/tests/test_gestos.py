"""Gestos de mão: a decisão que vira tecla — testada sem câmera e sem Windows.

Pedido do dono (0.99.21): *"quero que o JARVIS tenha acesso à câmera para ver o
movimento que eu fizer com a mão, aí ele arrasta a tela para cima ou para baixo,
curte um vídeo, abre ou fecha com algum movimento."*

O dono escolheu, quando perguntado, a opção **com trava de segurança** — e o
motivo está no histórico dele: o celular tem **toque fantasma**. Um gesto que
dispara sozinho é a mesma família de defeito que ele já conhece.
"""
from __future__ import annotations

from pathlib import Path

import pytest

from server import gestos


@pytest.fixture(autouse=True)
def _estado_limpo():
    """Cada teste começa desligado — a trava é o ponto, não pode vazar entre testes."""
    gestos._estado.update({
        "ligado": False, "ligado_em": 0.0, "ultimo_gesto_em": 0.0,
        "mapeamento": dict(gestos.MAPEAMENTO_PADRAO),
        "desligadas": {c for c, a in gestos.ACOES.items() if a.get("desligada_por_padrao")},
        "ultimos": {}, "execucoes": 0, "ignorados": 0, "motivo_ultima_ignorada": "",
    })
    yield


def test_nao_liga_sozinho():
    """Sem `ligar`, nenhum gesto executa — a câmera nem é lida."""
    resultado = gestos.interpretar("palma", 0.99)

    assert resultado["executou"] is False
    assert "desligada" in resultado["motivo"]
    assert gestos.estado()["ligado"] is False


def test_confianca_baixa_e_ignorada_e_nao_executa():
    """Gesto duvidoso não vira tecla: é aqui que se evita o "arrastou sozinho"."""
    gestos.ligar(ligado=True)

    resultado = gestos.interpretar("mao-cima", 0.5)

    assert resultado["executou"] is False
    assert "abaixo do mínimo" in resultado["motivo"]


def test_gesto_repetido_respeita_o_intervalo():
    """Sem intervalo, mão parada no ar dispararia dezenas de teclas por segundo."""
    gestos.ligar(ligado=True)

    assert gestos.interpretar("mao-baixo", 0.9, quando=10.0)["executou"] is True
    assert gestos.interpretar("mao-baixo", 0.9, quando=10.1)["executou"] is False
    assert gestos.interpretar("mao-baixo", 0.9, quando=10.0 + gestos.INTERVALO_SEGUNDOS + 0.1)[
        "executou"
    ] is True


def test_gesto_valido_executa_a_acao_certa():
    gestos.ligar(ligado=True)
    executadas: list[str] = []

    resultado = gestos.interpretar("palma", 0.95, quando=5.0, executar=executadas.append)

    assert resultado["executou"] is True
    assert executadas == ["play-pause"]
    assert resultado["tecla"] == "playpause"


def test_curtir_esta_desligada_de_proposito():
    """"Curtir" erra para outra pessoa (publica). Fora do padrão, e com motivo."""
    gestos.ligar(ligado=True)

    resultado = gestos.interpretar("joinha", 0.99, quando=3.0)

    assert resultado["executou"] is False
    assert "não está mapeado" in resultado["motivo"]
    assert "curtir" in gestos.estado()["desligadas"]


def test_dono_pode_ligar_curtir_explicitamente():
    gestos.ligar(ligado=True)
    gestos.configurar(gesto="joinha", acao="curtir")

    resultado = gestos.interpretar("joinha", 0.99, quando=3.0)

    assert resultado["executou"] is True
    assert resultado["acao"] == "curtir"


def test_acao_invalida_nao_vira_tecla():
    """Ação vem do navegador: lista fechada, senão é execução remota de tecla."""
    with pytest.raises(gestos.GestosError):
        gestos.configurar(gesto="palma", acao="formatar-disco")


def test_sessao_expira_por_inatividade():
    """Câmera esquecida ligada é privacidade e bateria — cai sozinha."""
    gestos.ligar(ligado=True)
    gestos._estado["ultimo_gesto_em"] = gestos._agora() - gestos.SEGUNDOS_SEM_GESTO - 1

    retrato = gestos.estado()

    assert retrato["ligado"] is False
    assert retrato["expirado_por_inatividade"] is True


def test_tecla_recusa_fora_do_windows_com_motivo():
    """Numa máquina Linux o gesto é reconhecido, mas a tecla não tem para onde ir.

    Recusar calado faria o dono achar que o gesto não foi detectado — o mesmo
    erro de diagnóstico que já custou tempo neste projeto.
    """
    if gestos.sys.platform == "win32":
        pytest.skip("este é o ambiente com Windows")
    with pytest.raises(gestos.GestosError) as erro:
        gestos.tecla_no_windows("play-pause")
    assert "Windows" in str(erro.value)


# ---------------------------------------------------------------- rota da API


def _cliente():
    from fastapi.testclient import TestClient

    from server.app import app

    return TestClient(app)


def test_rota_recusa_quando_desligado():
    """A rota não executa nada sem `ligar` — a trava é do servidor, não só da tela."""
    resposta = _cliente().post("/api/gestos", json={"gesto": "palma", "confianca": 0.99})

    assert resposta.status_code == 200
    corpo = resposta.json()["result"]
    assert corpo["executou"] is False
    assert "desligada" in corpo["motivo"]


def test_rota_recusa_confianca_baixa_sem_erro_http():
    """"Não executei" não é erro de servidor: é decisão, e a tela precisa saber."""
    gestos.ligar(ligado=True)

    resposta = _cliente().post("/api/gestos", json={"gesto": "palma", "confianca": 0.3})

    assert resposta.status_code == 200
    assert resposta.json()["result"]["executou"] is False


def test_rota_fora_do_windows_diz_o_motivo():
    """No sandbox (Linux) a tecla não tem para onde ir — e o motivo é explícito.

    Recusar calado faria o dono achar que o gesto não foi reconhecido.
    """
    if gestos.sys.platform == "win32":
        pytest.skip("este é o ambiente com Windows")
    gestos.ligar(ligado=True)

    resposta = _cliente().post("/api/gestos", json={"gesto": "palma", "confianca": 0.99})

    assert resposta.status_code == 400
    assert "Windows" in resposta.json()["error"]["message"]


# ------------------------------------------------------------ modelo da mão


def test_modelo_ausente_nao_baixa_sem_pedido(tmp_path, monkeypatch):
    """Baixar binário da internet é efeito colateral: sem `baixar=True`, nada sai."""
    monkeypatch.setenv("JARVIS_DADOS", str(tmp_path))
    chamados: list[list[str]] = []

    resultado = gestos.preparar_modelo(
        baixar=False, rodar=lambda argumentos: chamados.append(argumentos) or (0, "", "")
    )

    assert resultado["presente"] is False
    assert chamados == [], "o download rodou sem pedido explícito"
    assert "7 MB" in resultado["resumo"]


def test_modelo_baixado_pequeno_e_apagado(tmp_path, monkeypatch):
    """Rede que devolve página de erro não pode virar "modelo pronto"."""
    monkeypatch.setenv("JARVIS_DADOS", str(tmp_path))

    def baixar_de_mentira(argumentos):
        # Simula o curl gravando um arquivo minúsculo.
        Path(argumentos[argumentos.index("-o") + 1]).write_bytes(b"<html>404</html>")
        return 0, "", ""

    with pytest.raises(gestos.GestosError) as erro:
        gestos.preparar_modelo(baixar=True, rodar=baixar_de_mentira)

    assert "não parece o modelo" in str(erro.value)
    assert not (tmp_path / "interface" / "modelos" / "hand_landmarker.task").exists()


def test_modelo_baixado_de_verdade_fica_disponivel(tmp_path, monkeypatch):
    monkeypatch.setenv("JARVIS_DADOS", str(tmp_path))

    def baixar(argumentos):
        Path(argumentos[argumentos.index("-o") + 1]).write_bytes(b"\x00" * 2_000_000)
        return 0, "", ""

    resultado = gestos.preparar_modelo(baixar=True, rodar=baixar)

    assert resultado["presente"] is True
    # E o modelo continua lá na chamada seguinte.
    assert gestos.modelo_presente()["presente"] is True
