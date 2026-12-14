"""Testes da energia do PC (0.99.0).

O dono: *"tem como ligar e desligar o PC pela BIOS? se eu pedisse para o
JARVIS?"* e depois *"a ideia é poder desligar e ligar a qualquer momento, e sim
ele está no cabo"*.

O que estes testes protegem é a **honestidade da promessa**: desligar é software;
acordar de fora depende de cabo, de firmware e de a BIOS aceitar. Um módulo que
diz "consigo" sem medir deixa o dono com o PC desligado e sem ninguém para
contestar.
"""

from __future__ import annotations

import pytest

from server import energia


@pytest.fixture(autouse=True)
def _ligado(monkeypatch):
    monkeypatch.setenv("JARVIS_HOST_PC", "1")


def _placa(adaptador: str, mac: str = "AA-BB-CC-DD-EE-FF", wol: str = "True"):
    saida = f"Ethernet|{adaptador}|{mac}\nWOL={wol}\n"

    def rodar(argumentos: list[str]) -> tuple[int, str, str]:
        if argumentos and argumentos[0] == "reg":
            return 0, "    HiberbootEnabled    REG_DWORD    0x0", ""
        return 0, saida, ""

    return rodar


# ------------------------------------------------------------- o MAC e o pacote


def test_magic_packet_e_ff_seis_vezes_mais_o_mac_dezesseis_vezes():
    """O pacote é só isso — o que decide acordar é a placa, não o formato."""
    pacote = energia.magic_packet("AA:BB:CC:DD:EE:FF")
    assert len(pacote) == 6 + 16 * 6 == 102
    assert pacote[:6] == b"\xff" * 6
    assert pacote[6:12] == bytes.fromhex("AABBCCDDEEFF")
    assert pacote[6:] == bytes.fromhex("AABBCCDDEEFF") * 16


def test_mac_com_hifen_ou_dois_pontos_da_no_mesmo_pacote():
    assert energia.magic_packet("AA-BB-CC-DD-EE-FF") == energia.magic_packet("aa:bb:cc:dd:ee:ff")


def test_mac_invalido_e_recusado_em_vez_de_mandar_pacote_vazio():
    with pytest.raises(energia.EnergiaError):
        energia.magic_packet("AA:BB:CC")
    with pytest.raises(energia.EnergiaError):
        energia.magic_packet("")
    with pytest.raises(energia.EnergiaError):
        energia.magic_packet("ZZ:BB:CC:DD:EE:FF")


# ------------------------------------------------------------------- a medição


def test_placa_no_cabo_que_sabe_acordar_pode_ligar_de_fora():
    veredito = energia.capacidade_de_acordar(rodar=_placa("Realtek PCIe GbE Family Controller"))
    assert veredito["placa"]["cabo"] is True
    assert veredito["placa"]["mac"] == "AA:BB:CC:DD:EE:FF"
    assert veredito["wol"] is True
    assert veredito["timer"] is True


def test_placa_wifi_nao_promete_wake_on_lan():
    """O caso que mais engana: Wi-Fi "funciona" e o dono acha que vai acordar."""
    veredito = energia.capacidade_de_acordar(
        rodar=_placa("Intel(R) Wi-Fi 6 AX201 160MHz", mac="11-22-33-44-55-66")
    )
    assert veredito["placa"]["cabo"] is False
    assert veredito["wol"] is False
    assert "Wi-Fi" in veredito["wol_motivo"]
    # o timer continua valendo: é do Windows, não da placa
    assert veredito["timer"] is True


def test_placa_com_a_opcao_de_acordar_desligada_e_recusada():
    veredito = energia.capacidade_de_acordar(
        rodar=_placa("Realtek PCIe GbE Family Controller", wol="False")
    )
    assert veredito["wol"] is False
    assert "pacote mágico" in veredito["wol_motivo"]


def test_sem_medicao_o_wol_fica_indefinido_e_nao_verdadeiro(monkeypatch):
    """"Não sei" não pode virar "sim": é isso que deixa o dono sem PC."""

    def falha(argumentos):
        return 1, "", "PowerShell bloqueado"

    veredito = energia.capacidade_de_acordar(rodar=falha)
    assert veredito["wol"] is None
    assert veredito["placa"]["medido"] is False
    assert "Não deu para medir" in veredito["wol_motivo"]


def test_fast_startup_ligado_barra_o_wake_on_lan():
    """Com ele ligado, "desligar" hiberna o kernel e a placa não é armada."""

    def rodar(argumentos):
        return 0, "    HiberbootEnabled    REG_DWORD    0x1", ""

    resultado = energia.fast_startup(rodar=rodar)
    assert resultado["ligado"] is True
    assert "não é armada" in resultado["motivo"]


def test_fast_startup_desligado_e_o_estado_certo():
    def rodar(argumentos):
        return 0, "    HiberbootEnabled    REG_DWORD    0x0", ""

    resultado = energia.fast_startup(rodar=rodar)
    assert resultado["ligado"] is False


def test_diagnostico_junta_placa_fast_startup_e_diz_o_que_nao_da():
    resultado = energia.diagnostico(rodar=_placa("Realtek PCIe GbE Family Controller"))
    assert resultado["pode_ligar_de_fora"] is True
    assert resultado["faltando"] == []
    assert "BIOS" in resultado["o_que_nao_da"]
    assert "timer" in resultado["timer"].lower()


def test_diagnostico_lista_o_que_falta_quando_o_fast_startup_esta_ligado():
    def rodar(argumentos):
        if argumentos and argumentos[0] == "reg":
            return 0, "    HiberbootEnabled    REG_DWORD    0x1", ""
        return 0, "Ethernet|Realtek PCIe GbE Family Controller|AA-BB-CC-DD-EE-FF\nWOL=True", ""

    resultado = energia.diagnostico(rodar=rodar)
    assert resultado["pode_ligar_de_fora"] is False
    assert any("Fast Startup" in falta for falta in resultado["faltando"])


# ---------------------------------------------------------------- o desligar


def test_desligar_sem_confirmar_so_devolve_o_plano(monkeypatch):
    """Desligar não se desfaz por chat: o chat vai junto."""
    chamadas: list[list[str]] = []
    monkeypatch.setattr(energia.sys, "platform", "win32")
    plano = energia.desligar(modo="hibernar", confirmado=False, rodar=lambda a: (chamadas.append(a) or (0, "", "")))
    assert plano["pode"] is True
    assert plano["confirmacao"]
    assert chamadas == [], "sem confirmação nada pode ser executado"


def test_hibernar_usa_a_chave_certa_e_da_tempo_de_cancelar(monkeypatch):
    chamadas: list[list[str]] = []
    monkeypatch.setattr(energia.sys, "platform", "win32")
    resultado = energia.desligar(
        modo="hibernar", segundos=90, confirmado=True,
        rodar=lambda a: (chamadas.append(a) or (0, "", "")),
    )
    assert resultado["ok"] is True
    assert chamadas == [["shutdown", "/h", "/t", "90"]]
    assert "90" in resultado["resumo"]


def test_desligar_de_verdade_usa_s_e_nao_h(monkeypatch):
    chamadas: list[list[str]] = []
    monkeypatch.setattr(energia.sys, "platform", "win32")
    energia.desligar(modo="desligar", segundos=0, confirmado=True,
                     rodar=lambda a: (chamadas.append(a) or (0, "", "")))
    assert chamadas == [["shutdown", "/s", "/t", "0"]]


def test_modo_fora_da_lista_e_recusado():
    with pytest.raises(energia.EnergiaError):
        energia.desligar(modo="explodir", confirmado=True)


def test_hibernacao_recusada_explica_o_powercfg(monkeypatch):
    """Sem `powercfg /h on` o `/h` é recusado — e o dono precisa saber por quê."""
    monkeypatch.setattr(energia.sys, "platform", "win32")
    resultado = energia.desligar(
        modo="hibernar", confirmado=True,
        rodar=lambda a: (1, "", "A operação solicitada não é suportada."),
    )
    assert resultado["ok"] is False
    assert "powercfg /h on" in resultado["dica"]


def test_a_camada_desligada_nao_deixa_desligar_o_pc(monkeypatch):
    monkeypatch.delenv("JARVIS_HOST_PC", raising=False)
    with pytest.raises(energia.EnergiaError):
        energia.desligar(modo="hibernar", confirmado=True)


def test_cancelar_desfaz_o_agendado(monkeypatch):
    monkeypatch.setattr(energia.sys, "platform", "win32")
    chamadas: list[list[str]] = []
    comandos = energia.cancelar(rodar=lambda a: (chamadas.append(a) or (0, "", "")))
    assert comandos["ok"] is True
    assert chamadas == [["shutdown", "/a"]]


# ------------------------------------------------------------------ o acordar


def test_acordar_sem_mac_medido_nao_manda_pacote_vazio(monkeypatch):
    def falha(argumentos):
        return 1, "", "sem powershell"

    resultado = energia.acordar(rodar=falha)
    assert resultado["ok"] is False
    assert "MAC" in resultado["motivo"]


def test_acordar_diz_que_o_teste_de_verdade_e_de_outro_aparelho():
    """Quem manda o pacote é este PC: com ele ligado, o envio não prova nada."""
    resultado = energia.acordar(mac="AA:BB:CC:DD:EE:FF")
    assert resultado["ok"] is True
    assert resultado["mac"] == "AA:BB:CC:DD:EE:FF"
    assert "celular" in resultado["aviso"]
