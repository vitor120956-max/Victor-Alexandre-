"""0.104.0 — ouvir as teclas do PC para o jogo no celular (só no Windows).

O dono escolheu: **a tecla do PC vira toque no botão do jogo**. Para isso o
JARVIS precisa saber quando a tecla foi apertada e solta — mesmo com a janela
do espelho (o scrcpy) na frente, que é onde o dono olha enquanto joga. O
navegador não serve para isso: ele só ouve o teclado quando a página está em
foco.

## Como o JARVIS ouve

Com o gancho de teclado de baixo nível do Windows (`WH_KEYBOARD_LL`), o mesmo
que os gravadores de tela usam. Ele vê **todas** as teclas, de qualquer janela,
e pode **engolir** uma tecla (não deixar que ela chegue ao programa em foco).
Um gancho desses não precisa de DLL nem de privilégio: basta um laço de
mensagens na thread que o instalou.

Duas regras que vêm do próprio Windows:

1. **O gancho tem de responder rápido.** Se a função do gancho demorar (o
   padrão é 300 ms), o Windows o remove em silêncio e o teclado volta a
   funcionar sozinho — sem erro nenhum para o dono ver. Por isso a função do
   gancho **não faz nada além de olhar um conjunto e pôr um item na fila**: quem
   aperta o toque é outra thread.
2. **Só as teclas do jogo são engolidas**, e só enquanto o jogo está na tela do
   celular e a página do JARVIS não está em foco (quando a página está em foco,
   é ela que cuida das teclas — e o dono continua podendo digitar no chat).
   Com `Ctrl` ou `Alt` apertados, nada é engolido: atalho do sistema continua
   funcionando.

## O que este módulo **não** faz

Não injeta toque nenhum: ele só avisa. E não roda fora do Windows — aí a
mensagem é clara e a tela do JARVIS usa o caminho da página. Não há Windows no
sandbox: a parte de Win32 foi escrita com `ctypes` e testada com um Windows de
mentira; o que falta é o teste no PC do dono, que a tela faz com um botão
("Testar o teclado").
"""

from __future__ import annotations

import ctypes
import os
import queue
import re
import threading
import time
from ctypes import wintypes
from typing import Any, Callable

# ── as teclas ────────────────────────────────────────────────────────────────
WH_KEYBOARD_LL = 13
WM_KEYDOWN = 0x0100
WM_KEYUP = 0x0101
WM_SYSKEYDOWN = 0x0104
WM_SYSKEYUP = 0x0105
WM_QUIT = 0x0012

VK_CONTROL = 0x11
VK_MENU = 0x12

_ESPECIAIS: dict[str, int] = {
    "SPACE": 0x20,
    "ENTER": 0x0D,
    "TAB": 0x09,
    "LEFT": 0x25,
    "UP": 0x26,
    "RIGHT": 0x27,
    "DOWN": 0x28,
    "SHIFT": 0x10,
}
for _numero in range(10):
    _ESPECIAIS[f"NUMPAD_{_numero}"] = 0x60 + _numero
for _numero in range(1, 13):
    _ESPECIAIS[f"F{_numero}"] = 0x6F + _numero

_NOME_PARA_VK: dict[str, int] = dict(_ESPECIAIS)
for _letra in "ABCDEFGHIJKLMNOPQRSTUVWXYZ":
    _NOME_PARA_VK[_letra] = 0x41 + (ord(_letra) - ord("A"))
for _digito in "0123456789":
    _NOME_PARA_VK[_digito] = 0x30 + int(_digito)
_VK_PARA_NOME: dict[int, str] = {vk: nome for nome, vk in _NOME_PARA_VK.items()}

_APELIDOS: dict[str, str] = {
    "ESPACO": "SPACE", "ESPAÇO": "SPACE", "BARRA DE ESPACO": "SPACE",
    "RETURN": "ENTER", "RETORNO": "ENTER",
    "ARROWLEFT": "LEFT", "ARROWRIGHT": "RIGHT", "ARROWUP": "UP", "ARROWDOWN": "DOWN",
    "SETA ESQUERDA": "LEFT", "SETA DIREITA": "RIGHT", "SETA PARA CIMA": "UP",
    "SETA PARA BAIXO": "DOWN", "ESQUERDA": "LEFT", "DIREITA": "RIGHT",
    "CIMA": "UP", "BAIXO": "DOWN",
    "SHIFTLEFT": "SHIFT", "SHIFTRIGHT": "SHIFT",
    "CONTROL": "CTRL", "CONTROLLEFT": "CTRL", "CONTROLRIGHT": "CTRL",
    "NUMPADENTER": "ENTER",
}
_RE_CODIGO_LETRA = re.compile(r"^KEY([A-Z])$")
_RE_CODIGO_DIGITO = re.compile(r"^DIGIT(\d)$")
_RE_CODIGO_NUMERICO = re.compile(r"^NUMPAD_?(\d)$")

_ROTULOS: dict[str, str] = {
    "SPACE": "ESPAÇO", "LEFT": "←", "UP": "↑", "RIGHT": "→", "DOWN": "↓",
}

# O `KeyboardEvent.code` que o navegador manda para cada tecla. A página do
# JARVIS só sabe o `code` (`KeyJ`, `Digit1`, `ArrowLeft`…); o gancho do Windows
# só sabe o nome (`J`, `1`, `LEFT`). Esta é a ponte entre os dois.
_CODIGOS_ESPECIAIS: dict[str, tuple[str, ...]] = {
    "SPACE": ("Space",),
    "ENTER": ("Enter", "NumpadEnter"),
    "TAB": ("Tab",),
    "LEFT": ("ArrowLeft",),
    "UP": ("ArrowUp",),
    "RIGHT": ("ArrowRight",),
    "DOWN": ("ArrowDown",),
    "SHIFT": ("ShiftLeft", "ShiftRight"),
}


class TecladoError(RuntimeError):
    """O teclado do PC não pôde ser ouvido."""


def teclas_validas() -> list[str]:
    """Os nomes que o JARVIS aceita como tecla de jogo."""
    return sorted(_NOME_PARA_VK)


def codigos_do_navegador(nome: str) -> list[str]:
    """Os `code` que o navegador manda quando a tecla `nome` é apertada.

    `J` → `["KeyJ"]`; `1` → `["Digit1"]`; `LEFT` → `["ArrowLeft"]`. Vazio para
    o que não é tecla de jogo.
    """
    canonica = canonicalizar(nome)
    if not canonica:
        return []
    if canonica in _CODIGOS_ESPECIAIS:
        return list(_CODIGOS_ESPECIAIS[canonica])
    if len(canonica) == 1 and canonica.isalpha():
        return [f"Key{canonica}"]
    if len(canonica) == 1 and canonica.isdigit():
        return [f"Digit{canonica}"]
    if canonica.startswith("NUMPAD_") and canonica[-1].isdigit():
        return [f"Numpad{canonica[-1]}"]
    if canonica.startswith("F") and canonica[1:].isdigit():
        return [canonica]
    return []


def canonicalizar(texto: str) -> str:
    """O nome canônico de uma tecla — ou `""` quando não é uma tecla de jogo.

    Aceita o `code` do navegador (`KeyJ`, `Digit1`, `Numpad1`, `ArrowLeft`,
    `Space`), o nome em português (`espaço`, `seta para cima`) e o nome
    canônico (`J`, `1`, `NUMPAD_1`, `LEFT`, `SPACE`).

    O que fica de fora de propósito: `Esc`, `Alt`, `Ctrl`, `Delete`, `Backspace`
    e afins — são as teclas dos atalhos do Windows e dos campos de texto.
    Engolir uma delas seria o JARVIS quebrando o PC do dono.
    """
    if texto == " ":
        return "SPACE"
    limpo = (texto or "").strip().upper()
    if not limpo:
        return ""
    limpo = _APELIDOS.get(limpo, limpo)
    if limpo in _NOME_PARA_VK:
        return limpo
    achado = _RE_CODIGO_LETRA.match(limpo)
    if achado:
        return achado.group(1)
    achado = _RE_CODIGO_DIGITO.match(limpo)
    if achado:
        return achado.group(1)
    achado = _RE_CODIGO_NUMERICO.match(limpo)
    if achado:
        return f"NUMPAD_{achado.group(1)}"
    return ""


def vk_de(nome: str) -> int | None:
    """O código virtual do Windows de uma tecla canônica."""
    return _NOME_PARA_VK.get((nome or "").strip().upper())


# O teclado numérico com o **NumLock desligado**: o Windows entrega o código
# virtual da tecla de navegação (Insert, End, seta para baixo, Page Down…), mas
# o código de varredura continua sendo o do numérico — e a tecla não vem marcada
# como estendida, ao contrário das setas de verdade. É por aí que o JARVIS sabe
# que `NUMPAD_2` é `NUMPAD_2` com o NumLock ligado ou desligado (0.105.0: o dono
# gravou as teclas do numérico e elas "não funcionaram").
_SCAN_DO_NUMERICO = {
    0x52: "NUMPAD_0", 0x4F: "NUMPAD_1", 0x50: "NUMPAD_2", 0x51: "NUMPAD_3",
    0x4B: "NUMPAD_4", 0x4C: "NUMPAD_5", 0x4D: "NUMPAD_6",
    0x47: "NUMPAD_7", 0x48: "NUMPAD_8", 0x49: "NUMPAD_9",
}
_LLKHF_EXTENDED = 0x01


def nome_de(vk: int, *, scan: int = 0, estendida: bool = False) -> str:
    """O nome canônico de um código virtual — `""` se o JARVIS não mapeia.

    `scan` (o código de varredura do Windows) e `estendida` (a flag de tecla
    estendida) só mudam a resposta do teclado numérico: com o NumLock desligado
    o código virtual muda, o de varredura não. Sem `scan` (zero), vale o código
    virtual, como antes.
    """
    vk = int(vk)
    if not estendida and int(scan) in _SCAN_DO_NUMERICO:
        return _SCAN_DO_NUMERICO[int(scan)]
    return _VK_PARA_NOME.get(vk, "")


def rotulo(nome: str) -> str:
    """Como a tecla aparece na tela."""
    canonico = canonicalizar(nome)
    if not canonico:
        return (nome or "").strip()
    if canonico.startswith("NUMPAD_"):
        return f"NUM {canonico.rsplit('_', 1)[1]}"
    return _ROTULOS.get(canonico, canonico)


# ── o Win32 ──────────────────────────────────────────────────────────────────
class _EventoDeTecla(ctypes.Structure):
    """`KBDLLHOOKSTRUCT`: o que o Windows entrega junto de cada tecla."""

    _fields_ = [
        ("vkCode", wintypes.DWORD),
        ("scanCode", wintypes.DWORD),
        ("flags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("dwExtraInfo", ctypes.c_size_t),
    ]


class _Mensagem(ctypes.Structure):
    """`MSG`, para o laço que mantém o gancho vivo."""

    _fields_ = [
        ("hwnd", wintypes.HWND),
        ("message", wintypes.UINT),
        ("wParam", wintypes.WPARAM),
        ("lParam", wintypes.LPARAM),
        ("time", wintypes.DWORD),
        ("pt_x", ctypes.c_long),
        ("pt_y", ctypes.c_long),
    ]


# `WINFUNCTYPE` é a convenção de chamada do Windows e só existe lá. Fora dele
# (nos testes, com um Windows de mentira) a `CFUNCTYPE` serve: o que muda é
# quem limpa a pilha, e quem chama a função do gancho nos testes sou eu.
_FABRICAR = getattr(ctypes, "WINFUNCTYPE", ctypes.CFUNCTYPE)
_TIPO_DO_GANCHO = _FABRICAR(
    ctypes.c_ssize_t, ctypes.c_int, ctypes.c_size_t, ctypes.c_ssize_t
)


def _carregar_win32() -> Any:
    """As funções do Windows que o gancho usa, com os tipos declarados.

    Sem os `argtypes`, o `ctypes` passaria o handle do gancho como `int` de 32
    bits e o truncaria em 64 bits — o gancho pareceria instalado e não
    responderia nunca.
    """
    usuario = ctypes.WinDLL("user32", use_last_error=True)  # type: ignore[attr-defined]
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)  # type: ignore[attr-defined]

    usuario.SetWindowsHookExW.argtypes = [
        ctypes.c_int, _TIPO_DO_GANCHO, wintypes.HINSTANCE, wintypes.DWORD,
    ]
    usuario.SetWindowsHookExW.restype = wintypes.HHOOK
    usuario.CallNextHookEx.argtypes = [
        wintypes.HHOOK, ctypes.c_int, wintypes.WPARAM, wintypes.LPARAM,
    ]
    usuario.CallNextHookEx.restype = wintypes.LPARAM
    usuario.UnhookWindowsHookEx.argtypes = [wintypes.HHOOK]
    usuario.UnhookWindowsHookEx.restype = wintypes.BOOL
    usuario.GetMessageW.argtypes = [
        ctypes.POINTER(_Mensagem), wintypes.HWND, wintypes.UINT, wintypes.UINT,
    ]
    usuario.GetMessageW.restype = wintypes.BOOL
    usuario.TranslateMessage.argtypes = [ctypes.POINTER(_Mensagem)]
    usuario.TranslateMessage.restype = wintypes.BOOL
    usuario.DispatchMessageW.argtypes = [ctypes.POINTER(_Mensagem)]
    usuario.DispatchMessageW.restype = wintypes.LPARAM
    usuario.PostThreadMessageW.argtypes = [
        wintypes.DWORD, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM,
    ]
    usuario.PostThreadMessageW.restype = wintypes.BOOL
    usuario.GetAsyncKeyState.argtypes = [ctypes.c_int]
    usuario.GetAsyncKeyState.restype = ctypes.c_short
    kernel.GetModuleHandleW.argtypes = [wintypes.LPCWSTR]
    kernel.GetModuleHandleW.restype = wintypes.HMODULE
    kernel.GetCurrentThreadId.argtypes = []
    kernel.GetCurrentThreadId.restype = wintypes.DWORD

    class _Api:
        def __getattr__(self, nome: str) -> Any:
            return getattr(usuario, nome) if hasattr(usuario, nome) else getattr(kernel, nome)

    return _Api()


class OuvinteDeTeclas:
    """O gancho de teclado, vivo enquanto o dono estiver com os controles ligados.

    `fila` é a fila de comandos da sessão de jogo: cada tecla engolida vira um
    item `("tecla", nome, abaixada)`, com o **nome** canônico da tecla (é ele
    que a sessão sabe apertar). Quem lê a fila e aperta o toque é a thread da
    sessão — nunca a thread do gancho.
    """

    def __init__(
        self,
        fila: "queue.Queue[tuple[Any, ...]] | None" = None,
        *,
        plataforma: str | None = None,
        win32: Any = None,
        relogio: Callable[[], float] = time.monotonic,
    ):
        self._fila = fila if fila is not None else queue.Queue()
        self._plataforma = os.name if plataforma is None else plataforma
        self._win32 = win32
        self._api: Any = win32
        self._relogio = relogio
        self._nomes_ativos: frozenset[str] = frozenset()
        self._ultima: dict[str, Any] | None = None
        self._id = 0
        self._tid = 0
        self._proc: Any = None
        self._thread: threading.Thread | None = None
        self._pronto = threading.Event()
        self._parar = threading.Event()
        self._erro = ""

    # ── o ciclo de vida ──────────────────────────────────────────────────────
    @property
    def ativo(self) -> bool:
        return bool(self._id) and self._thread is not None and self._thread.is_alive()

    def iniciar(self) -> None:
        """Instala o gancho. Levanta `TecladoError` quando não dá."""
        if self.ativo:
            return
        if self._plataforma != "nt":
            raise TecladoError(
                "A escuta das teclas do PC só existe no Windows. Neste sistema, "
                "as teclas aprendidas funcionam com a página do JARVIS em foco."
            )
        self._parar.clear()
        self._pronto.clear()
        self._erro = ""
        self._thread = threading.Thread(target=self._laco, name="teclado-do-pc", daemon=True)
        self._thread.start()
        if not self._pronto.wait(5.0):
            self.parar()
            raise TecladoError("O Windows não respondeu ao pedido de ouvir o teclado em 5 s.")
        if self._erro:
            raise TecladoError(self._erro)
        if not self._id:
            raise TecladoError("O gancho de teclado não ficou instalado.")

    def parar(self) -> None:
        """Tira o gancho e deixa o teclado como estava."""
        self._parar.set()
        api = self._api
        if api is not None and self._tid:
            try:
                api.PostThreadMessageW(self._tid, WM_QUIT, 0, 0)
            except Exception:  # noqa: BLE001 - o gancho já pode ter saído
                pass
        thread = self._thread
        if thread is not None and thread.is_alive() and thread is not threading.current_thread():
            thread.join(2.0)
        self._id = 0
        self._thread = None
        self._nomes_ativos = frozenset()

    def _laco(self) -> None:
        try:
            api = self._win32 or _carregar_win32()
            self._api = api
            # A referência à função do gancho tem de ficar viva: o Windows
            # guarda só o ponteiro, e o coletor de lixo a apagaria.
            self._proc = _TIPO_DO_GANCHO(self._gancho)
            self._id = int(api.SetWindowsHookExW(
                WH_KEYBOARD_LL, self._proc, api.GetModuleHandleW(None), 0
            ))
            if not self._id:
                # `get_last_error` só existe no Windows; fora dele (nos testes)
                # o número do erro não importa, e a mensagem continua a mesma.
                codigo = getattr(ctypes, "get_last_error", lambda: 0)()
                raise TecladoError(
                    "O Windows não deixou o JARVIS ouvir o teclado "
                    f"(erro {codigo})."
                )
            self._tid = int(api.GetCurrentThreadId())
            self._pronto.set()
            mensagem = _Mensagem()
            while not self._parar.is_set():
                resultado = int(api.GetMessageW(ctypes.byref(mensagem), None, 0, 0))
                if resultado in (0, -1):
                    break
                api.TranslateMessage(ctypes.byref(mensagem))
                api.DispatchMessageW(ctypes.byref(mensagem))
        except TecladoError as exc:
            self._erro = str(exc)
        except Exception as exc:  # noqa: BLE001 - sem Win32 não há o que fazer
            self._erro = f"Não consegui ouvir o teclado do PC: {exc}"
        finally:
            api = self._api
            if self._id and api is not None:
                try:
                    api.UnhookWindowsHookEx(self._id)
                except Exception:  # noqa: BLE001
                    pass
            self._id = 0
            self._pronto.set()

    # ── a decisão, que é o que os testes cobrem ──────────────────────────────
    def definir_teclas(self, nomes: Any) -> None:
        """Quais teclas o gancho engole. `None` ou vazio = nenhuma."""
        if not nomes:
            self._nomes_ativos = frozenset()
            return
        self._nomes_ativos = frozenset(
            canonica
            for canonica in (canonicalizar(str(nome)) for nome in nomes)
            if canonica
        )

    def teclas_ativas(self) -> list[str]:
        return sorted(self._nomes_ativos)

    def _modificador_preso(self) -> bool:
        """`Ctrl` ou `Alt` estão apertados agora? Atalho do sistema não se engole."""
        api = self._api
        if api is None:
            return False
        try:
            for vk in (VK_CONTROL, VK_MENU):
                if int(api.GetAsyncKeyState(vk)) & 0x8000:
                    return True
        except Exception:  # noqa: BLE001
            return False
        return False

    def _decidir(self, vk: int, abaixada: bool, scan: int = 0, estendida: bool = False) -> bool:
        """`True` = engolir a tecla. Só olhar o conjunto e pôr na fila."""
        nome = nome_de(vk, scan=scan, estendida=estendida)
        self._ultima = {
            "vk": int(vk),
            "tecla": nome,
            "abaixada": bool(abaixada),
            "quando": self._relogio(),
        }
        if nome not in self._nomes_ativos:
            return False
        if self._modificador_preso():
            return False
        try:
            self._fila.put_nowait(("tecla", nome, bool(abaixada)))
        except Exception:  # noqa: BLE001 - fila cheia: a tecla passa
            return False
        return True

    def _gancho(self, codigo: int, wparam: int, lparam: int) -> int:
        """O que o Windows chama a cada tecla. Tem de voltar rápido."""
        try:
            if int(codigo) >= 0:
                evento = ctypes.cast(
                    ctypes.c_void_p(int(lparam)), ctypes.POINTER(_EventoDeTecla)
                ).contents
                abaixada = int(wparam) in (WM_KEYDOWN, WM_SYSKEYDOWN)
                if self._decidir(
                    int(evento.vkCode),
                    abaixada,
                    int(evento.scanCode),
                    bool(int(evento.flags) & _LLKHF_EXTENDED),
                ):
                    return 1
        except Exception:  # noqa: BLE001 - o gancho nunca derruba o teclado
            pass
        api = self._api
        if api is None:
            return 0
        try:
            return int(api.CallNextHookEx(self._id, int(codigo), int(wparam), int(lparam)))
        except Exception:  # noqa: BLE001
            return 0

    # ── o teste que o dono faz na tela ───────────────────────────────────────
    def ultima_tecla(self) -> dict[str, Any] | None:
        return dict(self._ultima) if self._ultima else None

    def testar(
        self, *, espera: float = 10.0, dormir: Callable[[float], None] = time.sleep
    ) -> dict[str, Any]:
        """Espera o dono apertar **qualquer** tecla e diz qual o JARVIS ouviu.

        Não engole nada: serve só para o dono conferir que o gancho funciona no
        PC dele antes de culpar o celular.
        """
        if not self.ativo:
            return {"ok": False, "erro": "O gancho de teclado não está instalado."}
        inicio = self._relogio()
        fim = inicio + espera
        while self._relogio() < fim:
            ultima = self._ultima
            if ultima and float(ultima.get("quando") or 0.0) >= inicio:
                return {
                    "ok": True,
                    "tecla": str(ultima.get("tecla") or ""),
                    "vk": int(ultima.get("vk") or 0),
                    "abaixada": bool(ultima.get("abaixada")),
                }
            dormir(0.05)
        return {
            "ok": False,
            "erro": (
                f"Não ouvi nenhuma tecla em {espera:.0f} s. Se você apertou e nada "
                "apareceu, o Windows não está deixando o JARVIS ouvir o teclado — "
                "tente rodar o JARVIS como administrador."
            ),
        }
