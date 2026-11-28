"""Depuração sem fio: as duas formas do `adb`, e onde cada uma para.

Contrato: **não adivinhar o aparelho**. O IP, a porta de pareamento e o código
com seis dígitos vêm da tela do celular — inventar qualquer um dos três significa
conectar no aparelho errado da casa.
"""
from __future__ import annotations

import pytest

from server import sem_fio


def _rodar_falso(respostas: dict[str, tuple[int, str, str]]):
    chamadas: list[list[str]] = []

    def rodar(argumentos: list[str]):
        chamadas.append(argumentos)
        for chave, resposta in respostas.items():
            if chave in " ".join(argumentos):
                return resposta
        return (0, "", "")

    rodar.chamadas = chamadas  # type: ignore[attr-defined]
    return rodar


# --------------------------------------------------------------- pareamento


def test_pareamento_exige_ip_com_porta():
    """A porta de pareamento NÃO é a 5555, e muda a cada sessão."""
    resposta = sem_fio.parear(endereco="192.168.0.15", codigo="123456")
    assert resposta["ok"] is False
    assert "IP:PORTA" in resposta["motivo"]
    assert "5555" in resposta["motivo"]


def test_pareamento_exige_seis_digitos():
    resposta = sem_fio.parear(endereco="192.168.0.15:37123", codigo="12")
    assert resposta["ok"] is False
    assert "seis" in resposta["motivo"].lower()


def test_pareamento_aceita_codigo_com_espaco(monkeypatch):
    """O dono lê da tela e digita “123 456” — isso não pode ser erro."""
    from server import anatomia

    monkeypatch.setattr(anatomia, "_adb", lambda: "adb")
    rodar = _rodar_falso({"pair": (0, "Successfully paired to 192.168.0.15:37123", "")})
    resposta = sem_fio.parear(endereco="192.168.0.15:37123", codigo="123 456", rodar=rodar)
    assert resposta["ok"] is True
    assert ["adb", "pair", "192.168.0.15:37123", "123456"] in rodar.chamadas


def test_pareamento_recusado_ensina_o_que_conferir(monkeypatch):
    from server import anatomia

    monkeypatch.setattr(anatomia, "_adb", lambda: "adb")
    rodar = _rodar_falso({"pair": (1, "", "Failed: Wrong password")})
    resposta = sem_fio.parear(endereco="192.168.0.15:37123", codigo="000000", rodar=rodar)
    assert resposta["ok"] is False
    texto = resposta["proximo"].lower()
    assert "tela" in texto and "mesma rede" in texto


# ------------------------------------------------------------------- conectar


def test_conectar_sem_porta_usa_5555(monkeypatch):
    from server import anatomia

    monkeypatch.setattr(anatomia, "_adb", lambda: "adb")
    monkeypatch.setattr(sem_fio, "aparelhos_conectados", lambda rodar=None: [])
    rodar = _rodar_falso({"connect": (0, "connected to 192.168.0.15:5555", "")})
    resposta = sem_fio.conectar(endereco="192.168.0.15", rodar=rodar)
    assert resposta["ok"] is True
    assert ["adb", "connect", "192.168.0.15:5555"] in rodar.chamadas


def test_conectar_recusado_explica_que_o_android_nao_abre_a_porta(monkeypatch):
    from server import anatomia

    monkeypatch.setattr(anatomia, "_adb", lambda: "adb")
    rodar = _rodar_falso({"connect": (1, "", "failed to connect: Connection refused")})
    resposta = sem_fio.conectar(endereco="192.168.0.15:5555", rodar=rodar)
    assert resposta["ok"] is False
    assert "não abre essa porta" in resposta["dica"]


def test_endereco_invalido_nao_chama_o_adb():
    resposta = sem_fio.conectar(endereco="meu-celular")
    assert resposta["ok"] is False
    assert "IP:PORTA" in resposta["motivo"]


# ---------------------------------------------------------------- modo tcpip


def test_tcpip_recusa_sem_cabo_e_manda_para_a_outra_forma(monkeypatch):
    """`tcpip` sem cabo é impossível — e a resposta aponta a saída certa."""
    from server import anatomia, celular

    monkeypatch.setattr(celular, "ligado", lambda: True)
    monkeypatch.setattr(anatomia, "aparelhos", lambda rodar=None: [])
    plano = sem_fio.plano_ligar()
    assert plano["pode"] is False
    assert "cabo" in plano["motivo"]
    assert plano["alternativa"] == "depuracao-sem-fio"


def test_tcpip_nao_executa_sem_confirmacao(monkeypatch):
    from server import anatomia, celular

    monkeypatch.setattr(celular, "ligado", lambda: True)
    monkeypatch.setattr(
        anatomia, "aparelhos",
        lambda rodar=None: [{"serial": "RXCW400ZV3F", "estado": "device"}],
    )
    plano = sem_fio.ligar()
    assert plano.get("confirmação") == "chame de novo com `confirmado: true`"
    assert "comando" in plano


def test_tcpip_confirmado_liga_e_pede_o_ip(monkeypatch):
    """Depois do `tcpip`, sem o IP não há o que conectar — e ele não adivinha."""
    from server import anatomia, celular

    monkeypatch.setattr(celular, "ligado", lambda: True)
    monkeypatch.setattr(
        anatomia, "aparelhos",
        lambda rodar=None: [{"serial": "RXCW400ZV3F", "estado": "device"}],
    )
    monkeypatch.setattr(anatomia, "_adb", lambda: "adb")
    rodar = _rodar_falso({"tcpip": (0, "restarting in TCP mode port: 5555", "")})
    resposta = sem_fio.ligar(confirmado=True, rodar=rodar)
    assert resposta["ok"] is True
    assert resposta["modo_rede_ligado"] is True
    assert resposta["falta"] == "o IP do aparelho"
    # e nenhum `connect` foi tentado às cegas
    assert not any("connect" in c for c in rodar.chamadas)


def test_tcpip_com_ip_conecta(monkeypatch):
    from server import anatomia, celular

    monkeypatch.setattr(celular, "ligado", lambda: True)
    monkeypatch.setattr(
        anatomia, "aparelhos",
        lambda rodar=None: [{"serial": "RXCW400ZV3F", "estado": "device"}],
    )
    monkeypatch.setattr(anatomia, "_adb", lambda: "adb")
    rodar = _rodar_falso({
        "tcpip": (0, "restarting in TCP mode port: 5555", ""),
        "connect": (0, "connected to 192.168.0.15:5555", ""),
    })
    resposta = sem_fio.ligar(confirmado=True, ip="192.168.0.15", rodar=rodar)
    assert resposta["ok"] is True
    assert resposta["etapa"] == "conectado"
    assert resposta["serial"] == "192.168.0.15:5555"


# -------------------------------------------------------------------- estado


def test_estado_separa_cabo_de_rede(monkeypatch):
    from server import anatomia

    monkeypatch.setattr(
        anatomia, "aparelhos",
        lambda rodar=None: [
            {"serial": "192.168.0.15:5555", "estado": "device"},
            {"serial": "RXCW400ZV3F", "estado": "device"},
        ],
    )
    retrato = sem_fio.estado()
    assert len(retrato["em_rede"]) == 1
    assert len(retrato["por_cabo"]) == 1
    assert retrato["caminho"] == "rede"


def test_estado_sem_aparelho_explica_as_duas_formas(monkeypatch):
    from server import anatomia

    monkeypatch.setattr(anatomia, "aparelhos", lambda rodar=None: [])
    retrato = sem_fio.estado()
    assert retrato["caminho"] == "nenhum"
    texto = retrato["resumo"].lower()
    assert "depuração sem fio" in texto
    assert "tcpip" in texto


def test_estado_com_aparelho_so_no_cabo_oferece_a_mudanca(monkeypatch):
    from server import anatomia

    monkeypatch.setattr(
        anatomia, "aparelhos", lambda rodar=None: [{"serial": "RXCW400ZV3F", "estado": "device"}],
    )
    retrato = sem_fio.estado()
    assert retrato["caminho"] == "cabo"
    assert "celular.sem-fio" in retrato["resumo"]


def test_a_explicacao_tem_as_duas_formas_e_o_limite():
    texto = sem_fio.explicar()
    assert "tcpip" in texto
    assert "Android 11" in texto
    assert "reinicia" in texto.lower()
    assert "não abre essa porta" in texto or "não** faz" in texto or "não faz" in texto


# ------------------------------------------------------------------ desconectar


def test_desconectar_sem_endereco_derruba_todos_da_rede(monkeypatch):
    from server import anatomia

    monkeypatch.setattr(anatomia, "_adb", lambda: "adb")
    monkeypatch.setattr(
        sem_fio, "em_rede",
        lambda rodar=None: [{"serial": "192.168.0.15:5555", "estado": "device"}],
    )
    rodar = _rodar_falso({"disconnect": (0, "disconnected 192.168.0.15:5555", "")})
    resposta = sem_fio.desconectar(rodar=rodar)
    assert resposta["ok"] is True
    assert resposta["desconectados"] == ["192.168.0.15:5555"]
