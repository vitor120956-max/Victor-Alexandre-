"""0.103.0 — o vigia do espelho: saber quando a conexão cai e trazer de volta.

O dono: *"tava rodando tudo muito bem mas do nada a taxa de quadros caiu e ficou
todo embaralhado"*. O print mostrava o celular "pareado, ainda não conectado"
com a janela do espelho ainda aberta — a conexão tinha caído e o JARVIS não
sabia, porque lia o console do scrcpy por 3 s e ia embora.

O que este arquivo prova: que o vigia distingue a queda da rede do fechamento
pelo dono, que só reabre no primeiro caso, que reabre mais leve quando a imagem
falhou, que desiste em vez de girar para sempre, e que o `celular.status`
contar tudo isso.

O que ele **não** prova: que o aparelho do dono volta a dar imagem. Não há
aparelho aqui — o vigia é testado com processo e adb de mentira.
"""

from __future__ import annotations

import asyncio
from pathlib import Path

import pytest

from server import celular


SERIAL = "192.168.15.22:43745"
OPCOES = {"gravar": False, "desligar_painel": False, "codec": "h265", "som": "celular",
          "modo": "auto", "teclado": "padrao"}


class ProcessoDoEspelho:
    """O scrcpy de mentira: tem console, `poll()` e `kill()`.

    `codigo` é o código de saída quando ele morre: `0` é a janela que o dono
    fechou (`SCRCPY_EXIT_SUCCESS`), `1` é erro do scrcpy, `2` é desconexão.
    """

    def __init__(self, linhas=(), *, vivo=False, codigo=0, pid=4321):
        self.linhas = list(linhas)
        self.vivo = vivo
        self.codigo = codigo
        self.morto = False
        self.pid = pid

    def poll(self):
        return None if self.vivo else self.codigo

    def kill(self):
        self.vivo = False
        self.morto = True
        self.codigo = 1  # `TerminateProcess` no Windows; `-9` no Linux


class Relogio:
    """Anda 0,1 s por chamada: nenhum teste espera nada de verdade."""

    def __init__(self):
        self.t = 0.0

    def __call__(self):
        self.t += 0.1
        return self.t


def _registrar(processo, **k):
    return celular._registrar_espelho(
        processo, linhas=processo.linhas, serial=SERIAL,
        perfil=k.pop("perfil", "leve"), opcoes=k.pop("opcoes", OPCOES), **k,
    )


def _vigiar(geracao, *, medir, reabrir, limite=10.0, intervalo=0.5, relogio=None, dormir=None,
            eventos=None, janela=None):
    """O vigia sem Windows: a janela "não há como olhar" (`None`), a menos que o
    teste diga o que o Windows responderia."""
    return celular._vigiar_espelho(
        geracao, dormir=dormir or (lambda _s: None), relogio=relogio or Relogio(),
        medir=medir, reabrir=reabrir, limite=limite, intervalo=intervalo,
        eventos=eventos or (lambda: []),
        janela=janela or (lambda _pid: None),
    )


def _com_aparelho():
    return {"aparelhos": [{"serial": SERIAL, "estado": "device"}]}


def _sem_aparelho():
    return {"aparelhos": []}


def _reabertura_que_deu_certo(chamadas):
    """Um `reabrir` que faz o que o `espelhar` faz: registra a geração nova."""

    def reabrir(**opcoes):
        chamadas.append(dict(opcoes))
        _registrar(ProcessoDoEspelho(["INFO: 30 fps\n"], vivo=True), automatico=True)
        return {"aberto": True}

    return reabrir


# ── 1. o que o console do scrcpy denuncia ────────────────────────────────────

def test_o_console_que_acusa_queda_e_lido_como_caido():
    geracao = _registrar(ProcessoDoEspelho(vivo=True))
    celular._absorver_linha(geracao, "WARN: Device disconnected")
    assert celular.estado_do_espelho()["saude"] == "caido"
    assert "Device disconnected" in celular.estado_do_espelho()["motivo"]


@pytest.mark.parametrize("linha", [
    "[h265] concealing 42 DC, 7 AC, 3 MV errors in P frame",
    "error while decoding MB 12 34, bytestream -7",
    "Invalid NAL unit size (-1 > 2148).",
    "Frame update failed",
])
def test_erro_de_imagem_e_lido_como_degradado(linha):
    geracao = _registrar(ProcessoDoEspelho(vivo=True))
    for _ in range(celular._VIGIA_RUINS_PARA_DEGRADAR):
        celular._absorver_linha(geracao, linha)
    estado = celular.estado_do_espelho()
    assert estado["saude"] == "degradado"
    assert estado["motivo"] == linha


def test_um_aviso_de_imagem_sozinho_nao_mata_um_espelho_que_funciona():
    """Tropeço de Wi-Fi é um aviso; "todo embaralhado" é uma fila deles."""
    geracao = _registrar(ProcessoDoEspelho(vivo=True))
    celular._absorver_linha(geracao, "[h265] concealing 1 DC, 0 AC, 0 MV errors in P frame")
    estado = celular.estado_do_espelho()
    assert estado["saude"] == "ok"
    assert "1 aviso(s) de imagem ruim" in estado["motivo"]


def test_um_aviso_sozinho_nao_reabre_nem_mata_a_janela():
    processo = ProcessoDoEspelho(
        ["INFO: 30 fps", "[h265] concealing 1 DC, 0 AC, 0 MV errors in P frame"], vivo=True,
    )
    geracao = _registrar(processo)
    chamadas: list[dict] = []

    def dormir(_s):
        processo.vivo = False  # o dono fecha a janela um instante depois

    _vigiar(geracao, medir=_com_aparelho, reabrir=_reabertura_que_deu_certo(chamadas), dormir=dormir)

    assert chamadas == [], "um aviso só não pode derrubar a janela nem reabrir"
    assert not processo.morto, "a janela não foi morta pelo vigia"
    assert celular.estado_do_espelho()["saude"] == "fechado"


# ── 2. a queda da rede e o fechamento pelo dono ──────────────────────────────

def test_a_queda_de_rede_reabre_com_as_mesmas_opcoes():
    """O console acusou a queda: o espelho volta com o que o dono tinha pedido."""
    processo = ProcessoDoEspelho(["INFO: 30 fps", "WARN: Device disconnected"], vivo=False)
    geracao = _registrar(processo)
    chamadas: list[dict] = []

    _vigiar(geracao, medir=_sem_aparelho, reabrir=_reabertura_que_deu_certo(chamadas))

    assert len(chamadas) == 1
    assert chamadas[0]["perfil"] == "leve"
    assert chamadas[0]["codec"] == "h265"
    assert chamadas[0]["teclado"] == "padrao"
    assert chamadas[0]["modo"] == "auto"


def test_a_janela_fechada_pelo_dono_nao_e_reaberta():
    """Sem accuse de queda e com o celular ainda no adb: foi o dono que fechou."""
    processo = ProcessoDoEspelho(["INFO: 30 fps"], vivo=False)
    geracao = _registrar(processo)
    chamadas: list[dict] = []

    _vigiar(geracao, medir=_com_aparelho, reabrir=_reabertura_que_deu_certo(chamadas))

    assert chamadas == [], "reabrir o que o dono fechou é passar por cima dele"
    estado = celular.estado_do_espelho()
    assert estado["saude"] == "fechado"
    assert "fechada" in estado["motivo"]


def test_processo_morto_sem_aparelho_e_tratado_como_queda():
    """Morreu calado, e o celular sumiu do adb: é queda, mesmo sem accuse."""
    processo = ProcessoDoEspelho(["INFO: 30 fps"], vivo=False)
    geracao = _registrar(processo)
    chamadas: list[dict] = []

    _vigiar(geracao, medir=_sem_aparelho, reabrir=_reabertura_que_deu_certo(chamadas))

    assert len(chamadas) == 1


def test_a_reabertura_conta_nas_reaberturas():
    geracao = _registrar(ProcessoDoEspelho(["WARN: Device disconnected"]))
    chamadas: list[dict] = []

    _vigiar(geracao, medir=_sem_aparelho, reabrir=_reabertura_que_deu_certo(chamadas))

    estado = celular.estado_do_espelho()
    assert estado["reaberturas"] == 1
    assert estado["saude"] == "ok", "o espelho novo é o que vale"


def test_enquanto_tenta_o_estado_diz_recuperando():
    geracao = _registrar(ProcessoDoEspelho(["WARN: Device disconnected"]))
    vistos: list[str] = []

    def reabrir(**_opcoes):
        vistos.append(celular.estado_do_espelho()["saude"])
        raise celular.CelularError("O celular ainda não voltou.")

    _vigiar(geracao, medir=_sem_aparelho, reabrir=reabrir, limite=1.0, intervalo=0.5)

    assert vistos, "o vigia tem de tentar"
    assert all(saude == "recuperando" for saude in vistos), vistos


def test_linha_de_geracao_velha_nao_mexe_no_espelho_novo():
    antiga = _registrar(ProcessoDoEspelho(vivo=True))
    _registrar(ProcessoDoEspelho(vivo=True))
    celular._absorver_linha(antiga, "WARN: Device disconnected")
    celular._absorver_linha(antiga, "[h265] concealing 42 DC, 7 AC, 3 MV errors in P frame")
    estado = celular.estado_do_espelho()
    assert estado["saude"] == "ok"
    assert estado["motivo"] == ""


def test_o_estado_conta_os_quadros_pulados():
    geracao = _registrar(ProcessoDoEspelho(vivo=True))
    celular._absorver_linha(geracao, "INFO: 27 fps (+3 frames skipped)")
    estado = celular.estado_do_espelho()
    assert estado["qps"] == [27]
    assert estado["pulados"] == [3]


def test_a_imagem_falhou_e_o_vigia_reabre_mais_leve():
    processo = ProcessoDoEspelho(
        ["INFO: 30 fps"] + ["[h265] concealing 1200 DC, 300 AC, 80 MV errors in P frame"] * 3,
        vivo=True,
    )
    geracao = _registrar(processo)
    chamadas: list[dict] = []

    _vigiar(geracao, medir=_com_aparelho, reabrir=_reabertura_que_deu_certo(chamadas))

    assert processo.morto, "a janela com a imagem quebrada ficou na frente do dono"
    assert len(chamadas) == 1
    assert chamadas[0]["perfil"] == "jogo"


def test_a_imagem_que_falha_de_novo_desiste_e_pede_print():
    """Duas vezes seguidas é o celular sem fôlego, não um tropeço: parar e avisar."""
    with celular._ESPELHO_TRAVA:
        celular._ESPELHO["degradados"] = celular._VIGIA_MAX_DEGRADADOS
    processo = ProcessoDoEspelho(["error while decoding MB 1 2"] * 3, vivo=True)
    geracao = _registrar(processo, automatico=True)
    chamadas: list[dict] = []

    _vigiar(geracao, medir=_com_aparelho, reabrir=_reabertura_que_deu_certo(chamadas))

    assert chamadas == [], "insistiu numa terceira vez"
    estado = celular.estado_do_espelho()
    assert estado["saude"] == "desistiu"
    assert "print" in estado["motivo"].lower()


def test_sem_o_celular_de_volta_o_vigia_desiste_no_prazo():
    geracao = _registrar(ProcessoDoEspelho(["WARN: Device disconnected"]))
    tentativas = {"n": 0}

    def reabrir(**_opcoes):
        tentativas["n"] += 1
        raise celular.CelularError("O celular não está conectado agora e eu tentei reconectar sozinho.")

    _vigiar(geracao, medir=_sem_aparelho, reabrir=reabrir, limite=2.0, intervalo=0.5)

    estado = celular.estado_do_espelho()
    assert estado["saude"] == "desistiu"
    assert "2 s" in estado["motivo"]
    assert 1 < tentativas["n"] < 40, tentativas


def test_quando_o_dono_abre_outro_espelho_o_vigia_antigo_nao_manda_mais():
    geracao = _registrar(ProcessoDoEspelho(["WARN: Device disconnected"]))
    chamadas: list[dict] = []

    def dormir(_s):
        # No meio da espera, o dono clica em Espelhar: geração nova.
        _registrar(ProcessoDoEspelho(["INFO: 30 fps\n"], vivo=True))

    _vigiar(geracao, medir=_sem_aparelho, reabrir=_reabertura_que_deu_certo(chamadas), dormir=dormir)

    assert chamadas == []
    assert celular.estado_do_espelho()["saude"] == "ok", "o espelho do dono ficou no lugar"


def test_o_estado_do_espelho_conta_o_que_esta_no_ar():
    geracao = _registrar(ProcessoDoEspelho(["INFO: 28 fps"], vivo=True))
    for linha in ("INFO: Renderer: direct3d", "INFO: 28 fps"):
        celular._absorver_linha(geracao, linha)
    estado = celular.estado_do_espelho()
    assert estado["aberto"] is True
    assert estado["saude"] == "ok"
    assert estado["serial"] == SERIAL
    assert estado["perfil"] == "leve"
    assert estado["qps"] == [28]
    assert estado["saida"] == ["INFO: 28 fps"], "o console é o do processo, não o que o teste leu"


def test_o_estado_do_espelho_de_processo_morto_nao_diz_aberto():
    _registrar(ProcessoDoEspelho(["INFO: 28 fps"], vivo=False))
    assert celular.estado_do_espelho()["aberto"] is False
    assert celular.estado_do_espelho()["saude"] == "fechado"


# ── 3. o scrcpy que trava ou morre sozinho (0.103.3) ─────────────────────────
#
# O dono: *"o celular tava na horizontal ai quando fui entrar no jogo a tela se
# fechou"*, com o print do diálogo do Windows "scrcpy.exe parou de funcionar" e
# a janela com "(Não está respondendo)" no título. O vigia da 0.103.0 só olhava
# `poll()`: processo vivo era "ok" — e o dono ficava com a janela morta na
# frente, sem o JARVIS saber.

def _reabertura_que_registra_o_motivo(chamadas, motivos):
    def reabrir(**opcoes):
        chamadas.append(dict(opcoes))
        motivos.append(celular.estado_do_espelho()["motivo"])
        _registrar(ProcessoDoEspelho(["INFO: 30 fps\n"], vivo=True), automatico=True)
        return {"aberto": True}

    return reabrir


def test_a_janela_que_nao_responde_e_fechada_e_reaberta():
    """O que o dono viu: a janela com "(Não está respondendo)" no título, o
    processo vivo e o console sem dizer nada. Quem sabe é o Windows."""
    processo = ProcessoDoEspelho(["INFO: Renderer: software", "INFO: 30 fps"], vivo=True)
    geracao = _registrar(processo)
    chamadas: list[dict] = []
    motivos: list[str] = []
    pids: list[int | None] = []

    def janela(pid):
        pids.append(pid)
        return False  # `IsHungAppWindow` = TRUE

    def dormir(_s):
        processo.linhas.append("INFO: 0 fps")  # o console até continua, em silêncio

    _vigiar(geracao, medir=_com_aparelho, reabrir=_reabertura_que_registra_o_motivo(chamadas, motivos),
            janela=janela, dormir=dormir)

    assert pids and pids[0] == 4321, pids
    assert processo.morto, "a janela travada ficou na frente do dono"
    assert len(chamadas) == 1
    assert chamadas[0]["perfil"] == "leve", "na primeira vez, com o que o dono tinha"
    assert any("Não está respondendo" in motivo for motivo in motivos), motivos
    assert any("INFO: 0 fps" in motivo for motivo in motivos), motivos
    estado = celular.estado_do_espelho()
    assert estado["travamentos"] == 1
    assert estado["saude"] == "ok", "o espelho novo é o que vale"


def test_a_janela_que_responde_com_console_calado_nao_e_travamento():
    """Com a janela respondendo, o console calado não é prova de nada: o
    `--print-fps` pode estar pausado (o atalho de pausa do scrcpy) e a tela do
    celular pode estar apagada. O vigia não mata o que está vivo."""
    processo = ProcessoDoEspelho(["INFO: 30 fps"], vivo=True)
    geracao = _registrar(processo)
    chamadas: list[dict] = []
    voltas = {"n": 0}

    def dormir(_s):
        voltas["n"] += 1
        if voltas["n"] >= 400:  # 40 s de relógio de mentira, sem nenhuma linha
            processo.vivo = False  # o dono fecha a janela depois de um tempo

    _vigiar(geracao, medir=_com_aparelho, reabrir=_reabertura_que_deu_certo(chamadas),
            janela=lambda _pid: True, dormir=dormir)

    assert not processo.morto
    assert chamadas == []
    assert celular.estado_do_espelho()["travamentos"] == 0
    assert celular.estado_do_espelho()["saude"] == "fechado"


def test_a_partida_lenta_nao_e_travamento():
    """Sem janela para olhar e sem nenhuma linha ainda: a partida do scrcpy
    pode demorar (o antivírus escaneia o servidor na primeira vez)."""
    processo = ProcessoDoEspelho([], vivo=True)
    geracao = _registrar(processo)
    chamadas: list[dict] = []
    voltas = {"n": 0}

    def dormir(_s):
        voltas["n"] += 1
        if voltas["n"] == 300:  # 30 s: a primeira linha chega
            processo.linhas.append("INFO: Device: [samsung] SM-A346M (Android 16)")
        if voltas["n"] >= 360:
            processo.vivo = False

    _vigiar(geracao, medir=_com_aparelho, reabrir=_reabertura_que_deu_certo(chamadas), dormir=dormir)

    assert not processo.morto
    assert chamadas == []
    assert celular.estado_do_espelho()["travamentos"] == 0


def test_o_scrcpy_travado_e_fechado_e_reaberto():
    """Sem janela para olhar (o vigia não achou a janela): vivo e sem nenhuma
    linha no console por 15 s é um scrcpy travado."""
    processo = ProcessoDoEspelho(["INFO: Renderer: software", "INFO: 30 fps"], vivo=True)
    geracao = _registrar(processo)
    chamadas: list[dict] = []
    motivos: list[str] = []

    _vigiar(geracao, medir=_com_aparelho, reabrir=_reabertura_que_registra_o_motivo(chamadas, motivos))

    assert processo.morto, "a janela travada ficou na frente do dono"
    assert len(chamadas) == 1
    assert chamadas[0]["perfil"] == "leve", "na primeira vez, com o que o dono tinha"
    assert any("parou de responder" in motivo and "15 s" in motivo for motivo in motivos), motivos
    estado = celular.estado_do_espelho()
    assert estado["travamentos"] == 1
    assert estado["saude"] == "ok", "o espelho novo é o que vale"


def test_o_console_que_continua_falando_nao_e_travamento():
    """Com `--print-fps` o scrcpy escreve uma linha por segundo: enquanto ela
    vem, o espelho está vivo — mesmo com a taxa de quadros no chão."""
    processo = ProcessoDoEspelho(["INFO: 30 fps"], vivo=True)
    geracao = _registrar(processo)
    chamadas: list[dict] = []
    voltas = {"n": 0}

    def dormir(_s):
        voltas["n"] += 1
        processo.linhas.append(f"INFO: {30 - voltas['n'] % 5} fps")
        if voltas["n"] >= 400:  # 40 s de relógio de mentira
            processo.vivo = False  # o dono fecha a janela depois de um tempo

    _vigiar(geracao, medir=_com_aparelho, reabrir=_reabertura_que_deu_certo(chamadas), dormir=dormir)

    assert not processo.morto
    assert chamadas == []
    assert celular.estado_do_espelho()["saude"] == "fechado"
    assert celular.estado_do_espelho()["travamentos"] == 0


def test_o_scrcpy_que_morre_sozinho_nao_e_tratado_como_janela_fechada():
    """Código de saída diferente de zero, com o celular ainda no adb."""
    processo = ProcessoDoEspelho(["INFO: 30 fps", "ERROR: Decoder error"], vivo=False, codigo=1)
    geracao = _registrar(processo)
    chamadas: list[dict] = []
    motivos: list[str] = []

    _vigiar(geracao, medir=_com_aparelho, reabrir=_reabertura_que_registra_o_motivo(chamadas, motivos))

    assert len(chamadas) == 1
    assert any("morreu sozinho" in motivo and "código de saída 1" in motivo for motivo in motivos), motivos
    assert celular.estado_do_espelho()["travamentos"] == 1


def test_a_segunda_vez_reabre_mais_leve():
    with celular._ESPELHO_TRAVA:
        celular._ESPELHO["travamentos"] = 1
    processo = ProcessoDoEspelho(["INFO: 30 fps"], vivo=False, codigo=3221225477)
    geracao = _registrar(processo, automatico=True)
    chamadas: list[dict] = []

    _vigiar(geracao, medir=_com_aparelho, reabrir=_reabertura_que_deu_certo(chamadas))

    assert len(chamadas) == 1
    assert chamadas[0]["perfil"] == "jogo"
    assert celular.estado_do_espelho()["travamentos"] == 2


def test_a_terceira_vez_desiste_e_conta_o_que_o_windows_registrou():
    with celular._ESPELHO_TRAVA:
        celular._ESPELHO["travamentos"] = celular._VIGIA_MAX_TRAVAMENTOS
    processo = ProcessoDoEspelho(["INFO: 30 fps"], vivo=False, codigo=1)
    geracao = _registrar(processo, automatico=True)
    chamadas: list[dict] = []
    registrados = ["Application Error (evento 1000): Nome do módulo com falha: SDL2.dll"]

    _vigiar(geracao, medir=_com_aparelho, reabrir=_reabertura_que_deu_certo(chamadas),
            eventos=lambda: registrados)

    assert chamadas == [], "insistiu numa terceira vez"
    estado = celular.estado_do_espelho()
    assert estado["saude"] == "desistiu"
    assert estado["travamentos"] == 3
    assert "SDL2.dll" in estado["motivo"]
    assert estado["eventos"] == registrados


def test_o_codigo_de_desconexao_sem_accuse_e_queda_e_nao_travamento():
    """`SCRCPY_EXIT_DISCONNECTED` (2) é o aparelho caindo — não o scrcpy travando."""
    processo = ProcessoDoEspelho(["INFO: 30 fps"], vivo=False, codigo=2)
    geracao = _registrar(processo)
    chamadas: list[dict] = []

    _vigiar(geracao, medir=_com_aparelho, reabrir=_reabertura_que_deu_certo(chamadas))

    assert len(chamadas) == 1
    assert chamadas[0]["perfil"] == "leve"
    assert celular.estado_do_espelho()["travamentos"] == 0


def test_o_dono_abrindo_de_novo_zera_os_travamentos():
    with celular._ESPELHO_TRAVA:
        celular._ESPELHO["travamentos"] = 2
        celular._ESPELHO["eventos"] = ["Application Hang (evento 1002)"]
    _registrar(ProcessoDoEspelho(["INFO: 30 fps"], vivo=True))
    estado = celular.estado_do_espelho()
    assert estado["travamentos"] == 0
    assert estado["eventos"] == []


TEXTO_DO_WINDOWS = """Event[0]:
  Log Name: Application
  Source: Application Error
  Date: 2026-12-08T07:53:12.1234567Z
  Event ID: 1000
  Task: Application Crashing Events
  Level: 2
  Keywords: 0x8000000000000000
  User: N/A
  Computer: PC
  Description:
  Nome do aplicativo com falha: scrcpy.exe, versão: 0.0.0.0, carimbo de data/hora: 0x0
  Nome do módulo com falha: SDL2.dll, versão: 2.30.10, carimbo de data/hora: 0x65f1a2b3
  Código de exceção: 0xc0000005
  Deslocamento com falha: 0x0000000000012345
Event[1]:
  Log Name: Application
  Source: Application Error
  Date: 2026-12-08T07:40:00.0000000Z
  Event ID: 1000
  Level: 2
  Description:
  Nome do aplicativo com falha: chrome.exe, versão: 131.0.0.0
  Nome do módulo com falha: chrome.dll
  Código de exceção: 0xc0000005
Event[2]:
  Log Name: Application
  Source: Application Hang
  Date: 2026-12-08T07:53:40.0000000Z
  Event ID: 1002
  Level: 2
  Description:
  O programa scrcpy.exe versão 0.0.0.0 parou de interagir com o Windows.
"""


def test_o_resumo_dos_eventos_do_windows_pega_so_o_scrcpy():
    resumo = celular._resumir_eventos_do_windows(TEXTO_DO_WINDOWS)

    assert len(resumo) == 2, resumo
    assert resumo[0].startswith("Application Error (evento 1000):")
    assert "SDL2.dll" in resumo[0] and "0xc0000005" in resumo[0]
    assert resumo[1].startswith("Application Hang (evento 1002):")
    assert "parou de interagir" in resumo[1]
    assert all("chrome" not in item.lower() for item in resumo)
    assert celular._resumir_eventos_do_windows("") == []
    assert len(celular._resumir_eventos_do_windows(TEXTO_DO_WINDOWS, limite=1)) == 1


TEXTO_EM_PORTUGUES = """Event[0]:
  Nome do Log: Aplicativo
  Fonte: Erro do Aplicativo
  Data: 2026-12-08T10:53:12.1234567Z
  ID do Evento: 1000
  Tarefa: Eventos de Falha do Aplicativo
  Nível: 2
  Palavras-chave: 0x8000000000000000
  Usuário: N/A
  Computador: PC
  Descrição:
  Nome do aplicativo com falha: scrcpy.exe, versão: 0.0.0.0, carimbo de data/hora: 0x0
  Nome do módulo com falha: libavcodec-61.dll, versão: 0.0.0.0
  Código de exceção: 0xc0000005
  Deslocamento com falha: 0x0000000000023456
  Dados Binários do Evento:
  Palavras:
  0000: 4d 5a 90 00 03 00 00 00
"""


def test_o_resumo_entende_o_windows_em_portugues():
    """O `wevtutil` escreve os campos no idioma do Windows — o do dono é
    português. O que identifica a descrição é a forma, não o nome do campo."""
    resumo = celular._resumir_eventos_do_windows(TEXTO_EM_PORTUGUES)

    assert len(resumo) == 1, resumo
    assert resumo[0].startswith("Erro do Aplicativo (evento 1000):")
    assert "libavcodec-61.dll" in resumo[0] and "0xc0000005" in resumo[0]
    assert "4d 5a 90" not in resumo[0], "o despejo binário não é descrição"


def test_fora_do_windows_nao_ha_como_saber(monkeypatch):
    monkeypatch.setattr(celular.os, "name", "posix")
    assert celular.eventos_do_windows_do_scrcpy(rodar=lambda *_a, **_k: (0, TEXTO_DO_WINDOWS, "")) == []
    assert celular.janela_do_scrcpy_respondendo(4321) is None
    assert celular.janela_do_scrcpy_respondendo(None) is None


def test_sem_win32_a_pergunta_sobre_a_janela_nao_quebra(monkeypatch):
    """Em um Linux que se diz Windows não existe `WinDLL`: a resposta é "não
    há como saber", nunca uma exceção."""
    monkeypatch.setattr(celular.os, "name", "nt")
    assert celular.janela_do_scrcpy_respondendo(4321) is None


def test_no_windows_o_wevtutil_e_consultado_com_janela_de_tempo(monkeypatch):
    monkeypatch.setattr(celular.os, "name", "nt")
    vistos: list[tuple[list[str], object]] = []

    def rodar(argumentos, timeout=None):
        vistos.append((list(argumentos), timeout))
        return (0, TEXTO_DO_WINDOWS, "")

    eventos = celular.eventos_do_windows_do_scrcpy(rodar=rodar, minutos=5)

    assert len(eventos) == 2
    argumentos, timeout = vistos[0]
    assert argumentos[:3] == ["wevtutil", "qe", "Application"]
    assert any(a.startswith("/q:") and "timediff" in a and "300000" in a for a in argumentos), argumentos
    assert "/rd:true" in argumentos and "/f:text" in argumentos
    assert timeout == 10


def test_wevtutil_que_falha_nao_inventa_evento(monkeypatch):
    monkeypatch.setattr(celular.os, "name", "nt")
    assert celular.eventos_do_windows_do_scrcpy(rodar=lambda *_a, **_k: (1, "", "acesso negado")) == []

    def explode(*_a, **_k):
        raise celular.CelularError("O executável “wevtutil” não está instalado.")

    assert celular.eventos_do_windows_do_scrcpy(rodar=explode) == []


# ── 4. o espelhar que o vigia reabre ─────────────────────────────────────────

@pytest.fixture
def celular_com_aparelho(monkeypatch, tmp_path):
    monkeypatch.setenv("JARVIS_HOST_CELULAR", "1")
    monkeypatch.setattr(celular, "ferramentas", lambda: {
        "scrcpy": str(tmp_path / "scrcpy" / "scrcpy.exe"),
        "adb": "adb", "completo": True, "faltando": [], "ligado": True, "pasta": str(tmp_path),
    })
    monkeypatch.setattr(celular, "_manter_acordado_no_wifi", lambda *a, **k: {"ok": True})
    monkeypatch.setattr(celular, "versao_do_scrcpy", lambda *a, **k: (5, 0, 1))
    monkeypatch.setattr(celular, "_ler_propriedades_do_aparelho", lambda *a, **k: {
        "ro.build.version.release": "16",
    })
    monkeypatch.setattr(celular, "_rodar", lambda a, timeout=45: (0, "", ""))

    def abrir(argumentos, **k):
        return ProcessoDoEspelho(["INFO: Renderer: direct3d\n", "INFO: 30 fps\n"], vivo=True)

    monkeypatch.setattr(celular.subprocess, "Popen", abrir)
    return celular


def test_o_espelhar_pede_os_quadros_por_segundo(celular_com_aparelho, monkeypatch):
    monkeypatch.setattr(celular, "estado", lambda **k: _com_aparelho())
    abertos: list[list[str]] = []
    monkeypatch.setattr(celular.subprocess, "Popen", lambda a, **k: abertos.append(list(a)) or ProcessoDoEspelho(vivo=True))
    resultado = celular.espelhar(rodar=celular._rodar, abrir=None)
    assert "--print-fps" in abertos[0]
    assert resultado["aberto"] is True


def test_o_perfil_jogo_e_mais_leve_que_o_leve(celular_com_aparelho, monkeypatch):
    monkeypatch.setattr(celular, "estado", lambda **k: _com_aparelho())
    abertos: list[list[str]] = []
    monkeypatch.setattr(celular.subprocess, "Popen", lambda a, **k: abertos.append(list(a)) or ProcessoDoEspelho(vivo=True))
    resultado = celular.espelhar(rodar=celular._rodar, abrir=None, perfil="jogo")
    comando = " ".join(abertos[0])
    assert "--max-size=720" in comando
    assert "--max-fps=20" in comando
    assert "--video-bit-rate=3M" in comando
    assert resultado["perfil"] == "jogo"


def test_perfil_desconhecido_e_recusado(celular_com_aparelho, monkeypatch):
    monkeypatch.setattr(celular, "estado", lambda **k: _com_aparelho())
    with pytest.raises(celular.CelularError) as erro:
        celular.espelhar(rodar=celular._rodar, abrir=None, perfil="ultra")
    assert "Perfil de imagem inválido" in str(erro.value)


def test_o_aparelho_offline_tambem_tenta_reconectar(celular_com_aparelho, monkeypatch):
    """Antes, só a lista vazia tentava: o `offline` ia para um scrcpy sem `-s`,
    que abre e morre sem dizer nada ao dono."""
    from server import sem_fio

    estados = [
        {"aparelhos": [{"serial": SERIAL, "estado": "offline"}]},
        {"aparelhos": [{"serial": SERIAL, "estado": "device"}]},
    ]
    monkeypatch.setattr(celular, "estado", lambda **k: estados.pop(0))
    chamadas = {"n": 0}

    def descobrir(**k):
        chamadas["n"] += 1
        return {"ok": True, "serial": SERIAL, "sem_cabo": True}

    monkeypatch.setattr(sem_fio, "descobrir", descobrir)
    resultado = celular.espelhar(rodar=celular._rodar, abrir=None)
    assert chamadas["n"] == 1
    assert resultado["reconectou"] is True
    assert resultado["aberto"] is True


def test_o_aparelho_que_nao_volta_diz_o_estado_em_que_ficou(celular_com_aparelho, monkeypatch):
    from server import sem_fio

    monkeypatch.setattr(celular, "estado", lambda **k: {
        "aparelhos": [{"serial": SERIAL, "estado": "offline"}],
    })
    monkeypatch.setattr(sem_fio, "descobrir", lambda **k: {"ok": False, "motivo": "connection refused"})
    with pytest.raises(celular.CelularError) as erro:
        celular.espelhar(rodar=celular._rodar, abrir=None)
    assert "offline" in str(erro.value)
    assert "connection refused" in str(erro.value)


# ── 4. o que a tela vê ───────────────────────────────────────────────────────

def test_o_status_traz_o_espelho(celular_com_aparelho, monkeypatch):
    monkeypatch.setattr(celular, "resumo", lambda medido: {"ok": True})
    monkeypatch.setattr(celular, "medir_versao_do_scrcpy", lambda: (5, 0, 1))
    monkeypatch.setattr(celular, "estado", lambda **k: _com_aparelho())
    geracao = _registrar(ProcessoDoEspelho(["INFO: 27 fps"], vivo=True))
    celular._absorver_linha(geracao, "INFO: 27 fps")

    from server import skill_registry

    registro = skill_registry.build_registry(Path(__file__).resolve().parents[2])
    dados = asyncio.run(registro.execute("celular.status", {}, dry_run=False))
    assert dados["espelho"]["aberto"] is True
    assert dados["espelho"]["saude"] == "ok"
    assert dados["espelho"]["qps"] == [27]
