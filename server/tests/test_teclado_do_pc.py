"""0.104.0 — o teclado do PC (`teclado_do_pc`).

O que este arquivo prova, e o que ele **não** prova.

**Prova:** que os nomes das teclas são canônicos (o que a tela manda, o que o
Windows entrega e o que fica salvo no mapa são a mesma coisa); que as teclas dos
atalhos do sistema ficam de fora; que o gancho engole **só** as teclas do jogo e
só quando não há `Ctrl`/`Alt` apertado; que uma falha do Windows vira uma
mensagem clara em vez de um teclado morto; e que a função do gancho não faz
nada além de olhar um conjunto e pôr um item na fila — porque o Windows a
remove se ela demorar.

**Não prova:** que o gancho funciona no Windows do dono. O `Win32` dos testes é
de mentira: os tipos e a ordem das chamadas foram conferidos na documentação,
não num PC. É por isso que a tela tem o botão "Testar o teclado" — o dono aperta
uma tecla e o JARVIS diz qual ouviu.
"""

from __future__ import annotations

import ctypes
import queue
import threading

import pytest

from server import teclado_do_pc as teclado


class _Win32Falso:
    """Um Windows de mentira: as mesmas funções, em Python."""

    def __init__(self, *, falhar_gancho: bool = False, ctrl: bool = False, alt: bool = False):
        self.falhar_gancho = falhar_gancho
        self.ctrl = ctrl
        self.alt = alt
        self.instalado = 0
        self.desinstalado = 0
        self.proximos = 0
        self.sair = threading.Event()
        self.proc = None

    def SetWindowsHookExW(self, tipo, proc, modulo, tid):
        if self.falhar_gancho:
            return 0
        self.instalado += 1
        self.proc = proc
        return 1234

    def GetModuleHandleW(self, nome):
        return 5678

    def GetCurrentThreadId(self):
        return 4242

    def GetMessageW(self, mensagem, janela, minimo, maximo):
        # Bloqueia como o `GetMessageW` de verdade, até o WM_QUIT.
        self.sair.wait(5.0)
        return 0

    def TranslateMessage(self, mensagem):
        return True

    def DispatchMessageW(self, mensagem):
        return 0

    def PostThreadMessageW(self, tid, mensagem, wparam, lparam):
        assert mensagem == teclado.WM_QUIT
        self.sair.set()
        return True

    def UnhookWindowsHookEx(self, gancho):
        self.desinstalado += 1
        return True

    def CallNextHookEx(self, gancho, codigo, wparam, lparam):
        self.proximos += 1
        return 0

    def GetAsyncKeyState(self, vk):
        if (vk == teclado.VK_CONTROL and self.ctrl) or (vk == teclado.VK_MENU and self.alt):
            return 0x8000
        return 0


class _Relogio:
    def __init__(self, passo: float = 0.1):
        self.t = 0.0
        self.passo = passo

    def __call__(self) -> float:
        self.t += self.passo
        return self.t


_EVENTOS: list[ctypes.Structure] = []


def _evento(vk: int) -> int:
    """O endereço de um `KBDLLHOOKSTRUCT` com a tecla pedida.

    A estrutura fica guardada: o Windows entrega um ponteiro, e um objeto
    temporário já coletado teria o endereço reused por outra coisa.
    """
    evento = teclado._EventoDeTecla(vkCode=vk, scanCode=0, flags=0, time=0, dwExtraInfo=0)
    _EVENTOS.append(evento)
    return ctypes.addressof(evento)


def _ouvinte(win32: _Win32Falso | None = None, **k) -> teclado.OuvinteDeTeclas:
    return teclado.OuvinteDeTeclas(
        queue.Queue(), plataforma="nt", win32=win32 or _Win32Falso(), **k,
    )


# ── 1. os nomes das teclas ───────────────────────────────────────────────────

@pytest.mark.parametrize("entrada,esperado", [
    ("J", "J"), ("j", "J"), ("KeyJ", "J"), ("Digit1", "1"), ("1", "1"),
    ("Numpad1", "NUMPAD_1"), ("NUMPAD_1", "NUMPAD_1"),
    ("Space", "SPACE"), (" ", "SPACE"), ("espaço", "SPACE"), ("ESPACO", "SPACE"),
    ("ArrowLeft", "LEFT"), ("seta para cima", "UP"), ("ArrowDown", "DOWN"),
    ("Enter", "ENTER"), ("Return", "ENTER"), ("Tab", "TAB"), ("ShiftLeft", "SHIFT"),
    ("F5", "F5"),
])
def test_os_nomes_sao_canonicos(entrada, esperado):
    assert teclado.canonicalizar(entrada) == esperado


@pytest.mark.parametrize("entrada", [
    "Escape", "Esc", "Alt", "AltLeft", "Control", "Ctrl", "Delete", "Backspace",
    "MetaLeft", "OS", "CapsLock", "ContextMenu", "", "   ", "não é tecla",
])
def test_as_teclas_dos_atalhos_do_sistema_nao_sao_aceitas(entrada):
    """Engolir `Esc`, `Alt` ou `Ctrl` seria o JARVIS quebrando o PC do dono."""
    assert teclado.canonicalizar(entrada) == ""


def test_toda_tecla_valida_tem_codigo_e_volta():
    for nome in teclado.teclas_validas():
        vk = teclado.vk_de(nome)
        assert vk is not None
        assert teclado.nome_de(vk) == nome
        assert teclado.canonicalizar(nome) == nome
    assert teclado.vk_de("ESC") is None
    assert teclado.nome_de(0x1B) == ""


def test_rotulo_para_a_tela():
    assert teclado.rotulo("SPACE") == "ESPAÇO"
    assert teclado.rotulo("LEFT") == "←"
    assert teclado.rotulo("UP") == "↑"
    assert teclado.rotulo("NUMPAD_3") == "NUM 3"
    assert teclado.rotulo("J") == "J"
    assert teclado.rotulo("") == ""


# ── 2. o ciclo de vida do gancho ─────────────────────────────────────────────

def test_fora_do_windows_a_escuta_recusa_com_mensagem_clara():
    ouvinte = teclado.OuvinteDeTeclas(queue.Queue(), plataforma="posix")
    with pytest.raises(teclado.TecladoError) as erro:
        ouvinte.iniciar()
    assert "Windows" in str(erro.value)
    assert "página do JARVIS" in str(erro.value)
    assert ouvinte.ativo is False


def test_instalar_e_parar_o_gancho():
    win32 = _Win32Falso()
    ouvinte = _ouvinte(win32)
    ouvinte.iniciar()
    try:
        assert ouvinte.ativo is True
        assert win32.instalado == 1
        assert win32.desinstalado == 0
        # Instalar de novo não cria um segundo gancho.
        ouvinte.iniciar()
        assert win32.instalado == 1
    finally:
        ouvinte.parar()
    assert ouvinte.ativo is False
    assert win32.desinstalado == 1


def test_windows_recusando_o_gancho_vira_erro_claro():
    ouvinte = _ouvinte(_Win32Falso(falhar_gancho=True))
    with pytest.raises(teclado.TecladoError) as erro:
        ouvinte.iniciar()
    assert "não deixou o JARVIS ouvir o teclado" in str(erro.value)
    assert ouvinte.ativo is False


def test_parar_sem_ter_iniciado_nao_quebra():
    ouvinte = _ouvinte()
    ouvinte.parar()
    assert ouvinte.ativo is False


# ── 3. o que o gancho engole ─────────────────────────────────────────────────

def test_o_gancho_engole_so_as_teclas_do_jogo():
    win32 = _Win32Falso()
    ouvinte = _ouvinte(win32)
    ouvinte.iniciar()
    try:
        ouvinte.definir_teclas({"J", "SPACE"})
        assert ouvinte.teclas_ativas() == ["J", "SPACE"]

        assert ouvinte._gancho(0, teclado.WM_KEYDOWN, _evento(0x4A)) == 1
        assert ouvinte._gancho(0, teclado.WM_KEYUP, _evento(0x4A)) == 1
        assert ouvinte._fila.get_nowait() == ("tecla", "J", True)
        assert ouvinte._fila.get_nowait() == ("tecla", "J", False)
        assert ouvinte._fila.empty()

        # `K` não é do jogo: passa para o programa em foco.
        assert ouvinte._gancho(0, teclado.WM_KEYDOWN, _evento(0x4B)) == 0
        assert ouvinte._fila.empty()
        assert win32.proximos == 1
    finally:
        ouvinte.parar()


def test_o_numerico_com_numlock_desligado_continua_sendo_o_numerico():
    """`NUMPAD_2` com o NumLock desligado: o Windows entrega `VK_DOWN` (0x28).

    0.105.0 — o dono gravou as teclas do numérico e elas "não funcionaram". O
    código de varredura é o do numérico (0x50) e a tecla não é estendida; a seta
    para baixo de verdade vem com a flag estendida e passa direto.
    """
    win32 = _Win32Falso()
    ouvinte = _ouvinte(win32)
    ouvinte.iniciar()
    try:
        ouvinte.definir_teclas({"NUMPAD_2"})
        assert ouvinte.teclas_ativas() == ["NUMPAD_2"]

        numerico = teclado._EventoDeTecla(vkCode=0x28, scanCode=0x50, flags=0, time=0, dwExtraInfo=0)
        _EVENTOS.append(numerico)
        assert ouvinte._gancho(0, teclado.WM_KEYDOWN, ctypes.addressof(numerico)) == 1
        assert ouvinte._fila.get_nowait() == ("tecla", "NUMPAD_2", True)

        seta = teclado._EventoDeTecla(vkCode=0x28, scanCode=0x50, flags=1, time=0, dwExtraInfo=0)
        _EVENTOS.append(seta)
        assert ouvinte._gancho(0, teclado.WM_KEYDOWN, ctypes.addressof(seta)) == 0
        assert ouvinte._fila.empty()

        # Com o NumLock ligado o código virtual é o do numérico: dá no mesmo.
        ligado = teclado._EventoDeTecla(vkCode=0x62, scanCode=0x50, flags=0, time=0, dwExtraInfo=0)
        _EVENTOS.append(ligado)
        assert ouvinte._gancho(0, teclado.WM_KEYDOWN, ctypes.addressof(ligado)) == 1
        assert ouvinte._fila.get_nowait() == ("tecla", "NUMPAD_2", True)
    finally:
        ouvinte.parar()


def test_nome_de_com_codigo_de_varredura():
    assert teclado.nome_de(0x28) == "DOWN"
    assert teclado.nome_de(0x28, scan=0x50) == "NUMPAD_2"
    assert teclado.nome_de(0x28, scan=0x50, estendida=True) == "DOWN"
    assert teclado.nome_de(0x62) == "NUMPAD_2"
    assert teclado.nome_de(0x62, scan=0x50) == "NUMPAD_2"
    assert teclado.nome_de(0x4A, scan=0x24) == "J"
    assert teclado.nome_de(0x4A, scan=0) == "J"


def test_sem_teclas_definidas_o_gancho_nao_engole_nada():
    win32 = _Win32Falso()
    ouvinte = _ouvinte(win32)
    ouvinte.iniciar()
    try:
        assert ouvinte._gancho(0, teclado.WM_KEYDOWN, _evento(0x4A)) == 0
        assert ouvinte._fila.empty()
        assert win32.proximos == 1
        # E depois de desligar os controles, o `J` volta a passar.
        ouvinte.definir_teclas({"J"})
        assert ouvinte._gancho(0, teclado.WM_KEYDOWN, _evento(0x4A)) == 1
        ouvinte.definir_teclas(None)
        assert ouvinte._gancho(0, teclado.WM_KEYDOWN, _evento(0x4A)) == 0
        assert ouvinte.teclas_ativas() == []
    finally:
        ouvinte.parar()


@pytest.mark.parametrize("modificador", ["ctrl", "alt"])
def test_atalho_do_sistema_nao_e_engolido(modificador):
    win32 = _Win32Falso(**{modificador: True})
    ouvinte = _ouvinte(win32)
    ouvinte.iniciar()
    try:
        ouvinte.definir_teclas({"TAB", "J", "F4"})
        for vk in (0x09, 0x4A, 0x73):
            assert ouvinte._gancho(0, teclado.WM_KEYDOWN, _evento(vk)) == 0
        assert ouvinte._fila.empty()
    finally:
        ouvinte.parar()


def test_nomes_desconhecidos_sao_ignorados():
    ouvinte = _ouvinte()
    ouvinte.definir_teclas({"J", "ESC", "não é tecla", 42})
    assert ouvinte.teclas_ativas() == ["J"]


def test_fila_cheia_deixa_a_tecla_passar():
    class _FilaCheia:
        def put_nowait(self, item):
            raise queue.Full

    ouvinte = teclado.OuvinteDeTeclas(_FilaCheia(), plataforma="nt", win32=_Win32Falso())
    ouvinte.iniciar()
    try:
        ouvinte.definir_teclas({"J"})
        assert ouvinte._gancho(0, teclado.WM_KEYDOWN, _evento(0x4A)) == 0
    finally:
        ouvinte.parar()


def test_o_gancho_nunca_derruba_o_teclado():
    """Evento malformado (endereço nulo) passa adiante, sem exceção."""
    win32 = _Win32Falso()
    ouvinte = _ouvinte(win32)
    ouvinte.iniciar()
    try:
        ouvinte.definir_teclas({"J"})
        assert ouvinte._gancho(0, teclado.WM_KEYDOWN, 0) == 0
        assert win32.proximos == 1
        # `nCode` negativo (não é HC_ACTION): o Windows só quer o próximo.
        assert ouvinte._gancho(-1, teclado.WM_KEYDOWN, _evento(0x4A)) == 0
        assert ouvinte._fila.empty()
    finally:
        ouvinte.parar()


# ── 4. o teste que o dono faz na tela ────────────────────────────────────────

def test_o_teste_do_teclado_ouve_a_tecla():
    relogio = _Relogio()
    ouvinte = _ouvinte(relogio=relogio)
    ouvinte.iniciar()
    try:
        # O dono aperta `K` (que não é do jogo) enquanto o teste espera.
        def apertar(_s):
            if not ouvinte._fila.qsize():
                ouvinte._decidir(0x4B, True)

        resposta = ouvinte.testar(espera=5.0, dormir=apertar)
        assert resposta == {"ok": True, "tecla": "K", "vk": 0x4B, "abaixada": True}
        assert ouvinte.ultima_tecla()["tecla"] == "K"
    finally:
        ouvinte.parar()


def test_o_teste_do_teclado_desiste_com_mensagem_util():
    ouvinte = _ouvinte(relogio=_Relogio())
    ouvinte.iniciar()
    try:
        resposta = ouvinte.testar(espera=1.0, dormir=lambda _s: None)
        assert resposta["ok"] is False
        assert "administrador" in resposta["erro"]
    finally:
        ouvinte.parar()


def test_o_teste_sem_gancho_instalado():
    ouvinte = _ouvinte()
    resposta = ouvinte.testar(espera=0.1, dormir=lambda _s: None)
    assert resposta == {"ok": False, "erro": "O gancho de teclado não está instalado."}


def test_o_teste_ignora_tecla_apertada_antes_de_comecar():
    relogio = _Relogio()
    ouvinte = _ouvinte(relogio=relogio)
    ouvinte.iniciar()
    try:
        ouvinte._decidir(0x4B, True)  # antes do teste
        resposta = ouvinte.testar(espera=1.0, dormir=lambda _s: None)
        assert resposta["ok"] is False
    finally:
        ouvinte.parar()
