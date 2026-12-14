"""0.102.0 — o primeiro tijolo do mapeamento de teclas: **tocar por software**.

O dono quer jogar Call of Duty Mobile, Forza, Need for Speed e jogos de luta
com o teclado do PC. Todos são jogos de **toque**: o teclado físico que o
`--keyboard=uhid` entrega não move o boneco. O que falta é traduzir tecla em
toque — e isso o scrcpy não faz (ele é um espelho, não um emulador).

Este módulo é só o **primeiro tijolo**, e é de propósito que ele é pequeno: a
conexão que injeta toques no aparelho, com um teste de um arrasto curto. O resto (ler
as teclas do PC, o mapa de cada jogo) só entra depois que este tijolo for
provado no aparelho do dono — porque é a única parte que não dá para testar
daqui.

## Como funciona

O scrcpy já sabe injetar toques: é assim que o clique do mouse vira toque. Ele
faz isso por uma conexão de controle com o `scrcpy-server` rodando no aparelho.
O que o JARVIS faz é abrir uma **segunda** conexão dessas, só de controle:

    adb shell CLASSPATH=... app_process / com.genymobile.scrcpy.Server 5.0.1 \\
        scid=<hex> tunnel_forward=true video=false audio=false control=true ...
    adb forward tcp:0 localabstract:scrcpy_<hex>
    # o nome do socket é `scrcpy_` + scid em 8 hex: `DesktopConnection.java`

O `video=false` é o que deixa a segunda conexão barata: sem vídeo e sem áudio,
o servidor usa as coordenadas **cruas** (não há transformação de imagem para
desfazer) e o aparelho não gasta nada decodificando.

O formato da mensagem de toque foi lido na fonte do scrcpy **5.0.1**, nas duas
pontas (`app/src/control_msg.c` e `server/.../ControlMessageReader.java`):

    1 byte   tipo (2 = INJECT_TOUCH_EVENT)
    1 byte   ação (0 = descer, 1 = soltar, 2 = mover, 3 = cancelar)
    8 bytes  id do ponteiro (int64)
    4 bytes  x (int32)          4 bytes  y (int32)
    2 bytes  largura da tela    2 bytes  altura da tela
    2 bytes  pressão (0xffff = 1,0)
    4 bytes  botão da ação      4 bytes  botões
    = 32 bytes, tudo em big-endian

O toque é **multi-toque de verdade**: cada ponteiro é um dedo, e o servidor
cuida de transformar o segundo dedo em `ACTION_POINTER_DOWN`. São até 10.
"""

from __future__ import annotations

import re
import secrets
import select
import socket
import struct
import threading
import time
from pathlib import Path
from typing import Any, Callable

from . import celular

# ── o protocolo (scrcpy 5.0.1) ───────────────────────────────────────────────
TIPO_TOQUE = 2
ACAO_DOWN = 0
ACAO_UP = 1
ACAO_MOVE = 2
ACAO_CANCEL = 3
FORMATO_DO_TOQUE = ">BBqiiHHHii"
TAMANHO_DO_TOQUE = struct.calcsize(FORMATO_DO_TOQUE)  # 32
PRESSAO_TOTAL = 0xFFFF

MAX_PONTEIROS = 10
PRIMEIRO_PONTEIRO = 100
"""Os ids 100..109 são os dedos do JARVIS. O scrcpy reserva -1 para o mouse e
-2/-3 para os dedos dele; ids próprios evitam qualquer confusão."""
# 0.103.3 — o prazo de cada pergunta da evidência, em segundos.
_PRAZO_DA_EVIDENCIA = 4

# O formato acima foi conferido **nesta** versão. Em outra, o scrcpy pode mudar
# um campo e o toque silenciosamente não acontece — por isso o módulo recusa
# em vez de tentar adivinhar.
VERSAO_VERIFICADA = (5, 0)
VERSAO_TESTADA = "5.0.1"

CAMINHO_NO_APARELHO = "/data/local/tmp/scrcpy-server-jarvis-mapa.jar"
"""Cópia própria: o `scrcpy-server.jar` que o scrcpy usa fica intocado."""

_RE_TAMANHO = re.compile(r"(?:Override|Physical) size:\s*(\d+)x(\d+)", re.IGNORECASE)
_RE_CUR = re.compile(r"\bcur=(\d+)x(\d+)")
_RE_WAKE = re.compile(r"mWakefulness=(\w+)", re.IGNORECASE)


class MapeamentoError(RuntimeError):
    """Falha na conexão de toque. `passos` diz onde parou."""

    def __init__(self, mensagem: str, *, passos: list[dict[str, Any]] | None = None,
                 log: str = ""):
        super().__init__(mensagem)
        self.passos = passos or []
        self.log = log


def mensagem_de_toque(
    acao: int,
    ponteiro: int,
    x: int,
    y: int,
    largura: int,
    altura: int,
    pressao: float = 1.0,
) -> bytes:
    """Os 32 bytes de um evento de toque, no formato do scrcpy 5.0.1."""
    if acao not in (ACAO_DOWN, ACAO_UP, ACAO_MOVE, ACAO_CANCEL):
        raise MapeamentoError(f"Ação de toque desconhecida: {acao!r}.")
    if not 0 <= x < largura or not 0 <= y < altura:
        raise MapeamentoError(
            f"O ponto ({x}, {y}) está fora da tela ({largura}×{altura}). "
            "Se o aparelho girou, a tela mudou de tamanho."
        )
    return struct.pack(
        FORMATO_DO_TOQUE,
        TIPO_TOQUE,
        acao,
        ponteiro,
        x,
        y,
        largura,
        altura,
        max(0, min(PRESSAO_TOTAL, round(pressao * PRESSAO_TOTAL))),
        0,  # botão da ação
        0,  # botões: o servidor zera para toque
    )


def _ultimo_token(texto: str) -> str:
    tokens = (texto or "").split()
    return tokens[-1] if tokens else ""


def tela_atual(
    serial: str, adb: str, executar: Callable[[list[str]], tuple[int, str, str]]
) -> dict[str, Any]:
    """O tamanho da tela **na rotação de agora**, em pixels do aparelho.

    Com `video=false` o servidor usa a coordenada crua: o que eu mando é onde o
    dedo encosta. Se o aparelho está deitado, a tela lógica é a girada — e é
    ela que vale. Errar aqui é tocar no lugar errado, e o dono não tem como
    saber que o erro foi meu.

    A fonte que diz a verdade é o gerenciador de janelas: o `cur=` do
    `dumpsys window displays` é o tamanho que ele está usando agora, já na
    rotação de agora. O `user_rotation` sozinho **não** serve: com a rotação
    automática ligada ele guarda o último valor travado, e o aparelho deitado
    na mesa com o automático ligado responderia "0".
    """
    _codigo, saida, _erro = executar([adb, "-s", serial, "shell", "wm", "size"])
    achados = _RE_TAMANHO.findall(saida or "")
    if not achados:
        raise MapeamentoError(
            "Não consegui medir a tela do celular (`wm size` não devolveu o tamanho). "
            f"O que o aparelho respondeu: {(saida or '').strip()[:200] or '(nada)'}"
        )
    # `wm size` pode trazer "Physical" e "Override"; o último é o que vale.
    largura, altura = (int(achados[-1][0]), int(achados[-1][1]))

    _codigo, janelas, _erro = executar(
        [adb, "-s", serial, "shell", "dumpsys", "window", "displays"]
    )
    cur = _RE_CUR.search(janelas or "")
    if cur:
        agora = (int(cur.group(1)), int(cur.group(2)))
        # Só aceito se for a mesma tela do `wm size` — em pé ou deitada. Se não
        # for, é outra linha do despejo, não a tela.
        if agora in {(largura, altura), (altura, largura)}:
            return {
                "largura": agora[0],
                "altura": agora[1],
                "girada": agora == (altura, largura) and largura != altura,
                "giro": "",
                "fonte": "dumpsys window",
            }

    _codigo, giro, _erro = executar(
        [adb, "-s", serial, "shell", "settings", "get", "system", "user_rotation"]
    )
    giro = _ultimo_token(giro)
    girada = giro in {"1", "3"}
    if girada:
        largura, altura = altura, largura
    return {"largura": largura, "altura": altura, "girada": girada, "giro": giro,
            "fonte": "user_rotation"}


def tela_ligada(
    serial: str, adb: str, executar: Callable[[list[str]], tuple[int, str, str]]
) -> bool | None:
    """A tela do celular está acesa? `None` = não deu para saber (e o teste segue)."""
    _codigo, saida, _erro = executar([adb, "-s", serial, "shell", "dumpsys", "power"])
    achado = _RE_WAKE.search(saida or "")
    if not achado:
        return None
    return achado.group(1).lower() == "awake"


class SessaoDeToque:
    """Uma conexão de controle só de toque com o `scrcpy-server` do aparelho.

    Tudo que toca o sistema operacional entra por parâmetro (`rodar`,
    `abrir_processo`, `conectar`, `dormir`, `relogio`): é o que permite testar
    a sessão inteira sem aparelho nenhum.
    """

    def __init__(
        self,
        serial: str,
        *,
        adb: str,
        versao: str,
        jar_local: Path,
        rodar: Callable[[list[str]], tuple[int, str, str]] | None = None,
        abrir_processo: Callable[..., Any] | None = None,
        conectar: Callable[..., Any] | None = None,
        dormir: Callable[[float], None] = time.sleep,
        relogio: Callable[[], float] = time.monotonic,
        espera: float = 8.0,
        mostrar_toque: bool = False,
    ):
        self.serial = serial
        self.adb = adb
        self.versao = versao
        self.jar_local = Path(jar_local)
        self.executar = rodar or celular._rodar  # noqa: SLF001
        self.abrir_processo = abrir_processo or celular.subprocess.Popen
        self.conectar = conectar or socket.create_connection
        self.dormir = dormir
        self.relogio = relogio
        self.espera = espera
        self.mostrar_toque = mostrar_toque
        self.bolinha_anterior: str | None = None
        self.bolinha_ligada = False

        self.scid = secrets.randbelow(0x7FFFFFFF) + 1
        self.porta = 0
        self.pid = 0
        self.soquete: Any = None
        self.processo: Any = None
        self.linhas: list[str] = []
        self.passos: list[dict[str, Any]] = []
        self.abaixados: set[int] = set()
        self.largura = 0
        self.altura = 0

    # ── os passos ────────────────────────────────────────────────────────────
    def _passo(self, nome: str, ok: bool, detalhe: str, inicio: float) -> None:
        self.passos.append({
            "nome": nome,
            "ok": ok,
            "detalhe": detalhe,
            "ms": round((self.relogio() - inicio) * 1000),
        })

    def _log(self) -> str:
        return "\n".join(self.linhas[-12:])

    def abrir(self, *, tela: dict[str, Any] | None = None) -> None:
        """Sobe o servidor de toque, abre o túnel e conecta."""
        plano: list[tuple[str, Callable[[], None]]] = [
            ("servidor de toque no celular", self._enviar_o_jar),
            ("servidor de toque", self._iniciar_o_servidor),
            ("túnel adb", self._abrir_o_tunel),
            ("conexão", self._conectar),
        ]
        if self.mostrar_toque:
            plano.append(("bolinha de toque", self._ligar_bolinha))
        plano.append(("tela", lambda: self._passo_tela(tela)))

        for nome, fazer in plano:
            inicio = self.relogio()
            try:
                fazer()
            except MapeamentoError as exc:
                self._passo(nome, False, str(exc), inicio)
                # O relatório do dono é a exceção: sem os passos, ele me mandaria
                # um "não deu" sem pista nenhuma.
                exc.passos = list(self.passos)
                exc.log = self._log()
                raise
            self._passo(nome, True, self._detalhe_do_passo(nome), inicio)

    def _detalhe_do_passo(self, nome: str) -> str:
        if nome == "tela":
            return f"{self.largura}×{self.altura}"
        if nome == "bolinha de toque":
            return "já estava ligada" if self.bolinha_anterior == "1" else "ligada"
        return {
            "servidor de toque no celular": self.jar_local.name,
            "servidor de toque": f"scid {self.scid:08x}",
            "túnel adb": f"porta {self.porta}",
            "conexão": "127.0.0.1",
        }[nome]

    def _passo_tela(self, tela: dict[str, Any] | None) -> None:
        self.largura, self.altura = self._medir_a_tela(tela)

    def _medir_a_tela(self, tela: dict[str, Any] | None) -> tuple[int, int]:
        if tela is None:
            tela = tela_atual(self.serial, self.adb, self.executar)
        return int(tela["largura"]), int(tela["altura"])

    def _enviar_o_jar(self) -> None:
        if not self.jar_local.is_file():
            raise MapeamentoError(
                f"O arquivo `{self.jar_local.name}` não está ao lado do scrcpy "
                f"({self.jar_local}). Sem ele não há como injetar toque."
            )
        _codigo, saida, _erro = self.executar(
            [self.adb, "-s", self.serial, "shell", "ls", "-l", CAMINHO_NO_APARELHO]
        )
        if _codigo == 0 and str(self.jar_local.stat().st_size) in (saida or ""):
            return  # já está lá, do mesmo tamanho
        codigo, saida, erro = self.executar(
            [self.adb, "-s", self.serial, "push", str(self.jar_local), CAMINHO_NO_APARELHO]
        )
        if codigo != 0:
            raise MapeamentoError(
                "Não consegui copiar o servidor de toque para o celular: "
                + (f"{(saida or '')}{(erro or '')}".strip()[:300] or f"código {codigo}")
            )

    def _ligar_bolinha(self) -> None:
        """Liga o "mostrar toques" do aparelho: a bolinha branca onde o dedo encosta.

        É o que o `--show-touches` do scrcpy faz — mas ele faz isso pelo
        `CleanUp`, que só roda com `cleanup=true`, e aí o servidor mexe em mais
        coisa. Aqui o JARVIS liga e restaura sozinho, e o servidor não mexe em
        nada. Sem a bolinha o teste "passaria" sem o dono ver nada.
        """
        base = [self.adb, "-s", self.serial, "shell", "settings"]
        _codigo, saida, _erro = self.executar(base + ["get", "system", "show_touches"])
        antes = _ultimo_token(saida).strip().lower()
        self.bolinha_anterior = "1" if antes == "1" else "0"
        if self.bolinha_anterior == "1":
            return  # já estava ligada: não é minha para desligar
        codigo, saida, erro = self.executar(base + ["put", "system", "show_touches", "1"])
        if codigo != 0:
            self.bolinha_anterior = None
            raise MapeamentoError(
                "Não consegui ligar a bolinha que mostra o toque na tela do celular "
                "(`show_touches`): "
                + (f"{(saida or '')}{(erro or '')}".strip()[:200] or f"código {codigo}")
                + ". Sem ela o teste passaria sem você ver nada, então parei aqui."
            )
        self.bolinha_ligada = True

    def _comando_do_servidor(self) -> str:
        # `echo $$` dá o PID do shell; o `exec` faz o app_process ocupar o mesmo
        # PID. É com ele que o JARVIS encerra o servidor se ele não sair sozinho.
        #
        # 0.105.0 — o `CLASSPATH=…` tem de vir **depois** do `exec`, como
        # argumento do `env`. Em `exec CLASSPATH=… app_process …` o shell procura
        # um comando chamado `CLASSPATH=…` e não acha: foi o que o aparelho do
        # dono respondeu no Testar o toque da 0.104.0
        # (`/system/bin/sh: CLASSPATH=/data/local/tmp/scrcpy-server-jarvis-mapa.jar:
        # inaccessible or not found`) — nenhum servidor de toque, nenhuma tecla
        # funcionando. O `env` do Android (toybox) põe a variável no ambiente e
        # executa o `app_process` no mesmo PID.
        return (
            "echo $$; exec "
            f"env CLASSPATH={CAMINHO_NO_APARELHO} app_process / com.genymobile.scrcpy.Server "
            f"{self.versao} scid={self.scid:08x} log_level=info tunnel_forward=true "
            "video=false audio=false control=true send_device_meta=false "
            "send_dummy_byte=false clipboard_autosync=false cleanup=false power_on=false"
        )

    def _iniciar_o_servidor(self) -> None:
        try:
            self.processo = self.abrir_processo(
                [self.adb, "-s", self.serial, "shell", self._comando_do_servidor()],
                stdout=celular.subprocess.PIPE,
                stderr=celular.subprocess.STDOUT,
                text=True,
                errors="replace",
                **celular.extra_do_windows(),
            )
        except OSError as exc:
            raise MapeamentoError(f"O Windows recusou abrir o adb: {exc}") from exc

        fluxo = getattr(self.processo, "stdout", None)

        def ler() -> None:
            try:
                for linha in fluxo:
                    texto = str(linha).rstrip()
                    self.linhas.append(texto)
                    if not self.pid and texto.strip().isdigit():
                        self.pid = int(texto.strip())
            except Exception:  # noqa: BLE001 - processo morto no meio não é erro
                pass

        if fluxo is not None:
            threading.Thread(target=ler, daemon=True).start()

    def _abrir_o_tunel(self) -> None:
        codigo, saida, erro = self.executar([
            self.adb, "-s", self.serial, "forward", "tcp:0",
            f"localabstract:scrcpy_{self.scid:08x}",
        ])
        if codigo != 0:
            raise MapeamentoError(
                "O adb não abriu o túnel de toque: "
                + (f"{(saida or '')}{(erro or '')}".strip()[:300] or f"código {codigo}")
            )
        try:
            self.porta = int(_ultimo_token(saida))
        except ValueError as exc:
            raise MapeamentoError(
                f"O adb não devolveu a porta do túnel: {(saida or '').strip()[:200]!r}"
            ) from exc

    @staticmethod
    def _soquete_vivo(soquete: Any) -> bool:
        """A conexão chegou ao servidor de toque do celular — ou só ao túnel do PC?

        O `adb forward` aceita a conexão do PC **antes** de abrir o socket no
        aparelho: se o servidor de toque não estiver lá, o adb fecha a conexão
        logo em seguida. Um `recv` que volta vazio é esse "fechou"; um tempo
        esgotado é "vivo e quieto" (o servidor não manda nada antes do primeiro
        toque). Sem esta prova, `abrir()` voltava com a conexão morta e a tela
        dizia "Controles ligados" sem nada funcionar — foi o que o dono viu na
        0.104.0.
        """
        try:
            soquete.settimeout(0.15)
            return soquete.recv(1, socket.MSG_PEEK) != b""
        except (socket.timeout, TimeoutError):
            return True
        except OSError:
            return False
        finally:
            try:
                soquete.settimeout(2.0)
            except Exception:  # noqa: BLE001 - soquete de teste pode não ter
                pass

    def _conectar(self) -> None:
        fim = self.relogio() + self.espera
        ultimo = ""
        while self.relogio() < fim:
            if self.processo is not None and self.processo.poll() is not None:
                raise MapeamentoError(
                    "O servidor de toque morreu antes de eu conectar. O que ele disse:\n"
                    + (self._log() or "(nada)")
                )
            try:
                self.soquete = self.conectar(("127.0.0.1", self.porta), 1.0)
            except OSError as exc:
                ultimo = str(exc)
                self.dormir(0.2)
                continue
            if self._soquete_vivo(self.soquete):
                break
            try:
                self.soquete.close()
            except Exception:  # noqa: BLE001
                pass
            self.soquete = None
            ultimo = (
                "o túnel do adb aceitou a conexão, mas o servidor de toque do "
                "celular não atendeu"
            )
            self.dormir(0.2)
        else:
            raise MapeamentoError(
                f"O servidor de toque não atendeu em {self.espera:.0f} s. "
                f"Último erro: {ultimo or '(nenhum)'}. O que ele disse:\n"
                + (self._log() or "(nada)")
            )
        try:
            self.soquete.settimeout(2.0)
        except Exception:  # noqa: BLE001 - soquete de teste pode não ter
            pass

    # ── os toques ────────────────────────────────────────────────────────────
    def _exigir_aberta(self) -> None:
        if self.soquete is None:
            raise MapeamentoError("A conexão de toque não está aberta.")

    def _exigir_ponteiro(self, ponteiro: int) -> None:
        if not PRIMEIRO_PONTEIRO <= ponteiro < PRIMEIRO_PONTEIRO + MAX_PONTEIROS:
            raise MapeamentoError(
                f"Ponteiro {ponteiro} fora da faixa do JARVIS "
                f"({PRIMEIRO_PONTEIRO}..{PRIMEIRO_PONTEIRO + MAX_PONTEIROS - 1})."
            )

    def evidencias(self) -> list[str]:
        """O que ficou de pé quando a conexão caiu — medido **na hora**.

        0.103.3 — o relatório da 0.102.0 no aparelho do dono parou em
        "[WinError 10053] Uma conexão estabelecida foi anulada pelo software no
        computador host", e o console do servidor não chegou ao relatório: sem
        isso, a causa ficava entre três coisas que só o aparelho separa — o
        servidor de toque morreu, o túnel do adb sumiu (o servidor adb do PC
        foi reiniciado por outro adb) ou o aparelho desconectou. Estas linhas
        são a diferença entre elas.
        """
        linhas: list[str] = []
        vivo = self.processo is not None and self.processo.poll() is None
        codigo = None if vivo or self.processo is None else self.processo.poll()
        linhas.append(
            "servidor de toque no celular: "
            + ("continua rodando" if vivo else f"morreu (código de saída {codigo})")
        )
        # Cada pergunta tem o seu próprio prazo: quando a causa é o servidor
        # adb do PC reiniciando, é ele que demora — e o relatório não pode
        # demorar mais do que o teste.
        try:
            _c, estado, _e = self.executar(
                [self.adb, "-s", self.serial, "get-state"], timeout=_PRAZO_DA_EVIDENCIA
            )
            linhas.append(f"adb: {(_ultimo_token(estado) or '(sem resposta)').strip()}")
        except Exception as exc:  # noqa: BLE001 - a evidência nunca derruba o relatório
            linhas.append(f"adb: não respondeu ({exc})")
        try:
            _c, lista, _e = self.executar(
                [self.adb, "-s", self.serial, "forward", "--list"], timeout=_PRAZO_DA_EVIDENCIA
            )
            tem = f"tcp:{self.porta}" in (lista or "")
            linhas.append(
                "túnel adb: "
                + ("continua aberto" if tem else "sumiu (o adb do PC foi reiniciado ou o aparelho desconectou)")
            )
        except Exception as exc:  # noqa: BLE001
            linhas.append(f"túnel adb: não consegui conferir ({exc})")
        try:
            _c, log, _e = self.executar(
                [self.adb, "-s", self.serial, "logcat", "-d", "-t", "200"], timeout=_PRAZO_DA_EVIDENCIA
            )
            achadas = [
                linha.strip()
                for linha in (log or "").splitlines()
                if re.search(r"scrcpy|AndroidRuntime|FATAL|app_process", linha, re.IGNORECASE)
            ]
            linhas.append(
                "logcat do aparelho: " + (" | ".join(achadas[-4:])[:400] if achadas else "(nada sobre o scrcpy)")
            )
        except Exception as exc:  # noqa: BLE001
            linhas.append(f"logcat: não consegui ler ({exc})")
        console = " | ".join(self.linhas[-6:])[:400]
        linhas.append("console do servidor: " + (console or "(nada)"))
        return linhas

    def _enviar(self, mensagem: bytes) -> None:
        self._exigir_aberta()
        try:
            self.soquete.sendall(mensagem)
        except OSError as exc:
            medido = self.evidencias()
            erro = MapeamentoError(
                "A conexão de toque caiu no meio do envio: "
                f"{exc}.\nO que eu medi logo depois:\n" + "\n".join(medido)
            )
            erro.log = "\n".join(medido)
            raise erro from exc

    def ponto(self, fracao_x: float, fracao_y: float) -> tuple[int, int]:
        """Um ponto da tela em fração (0..1), para o mapa valer em qualquer
        resolução — e em qualquer rotação, porque usa a tela de agora."""
        self._exigir_aberta()
        return (
            min(self.largura - 1, max(0, round(fracao_x * self.largura))),
            min(self.altura - 1, max(0, round(fracao_y * self.altura))),
        )

    def descer(self, ponteiro: int, x: int, y: int) -> None:
        self._exigir_ponteiro(ponteiro)
        self._enviar(mensagem_de_toque(ACAO_DOWN, ponteiro, x, y, self.largura, self.altura))
        self.abaixados.add(ponteiro)

    def mover(self, ponteiro: int, x: int, y: int) -> None:
        self._exigir_ponteiro(ponteiro)
        if ponteiro not in self.abaixados:
            raise MapeamentoError(f"O ponteiro {ponteiro} não está na tela: mover sem descer não existe.")
        self._enviar(mensagem_de_toque(ACAO_MOVE, ponteiro, x, y, self.largura, self.altura))

    def soltar(self, ponteiro: int, x: int, y: int) -> None:
        self._exigir_ponteiro(ponteiro)
        self._enviar(mensagem_de_toque(ACAO_UP, ponteiro, x, y, self.largura, self.altura))
        self.abaixados.discard(ponteiro)

    def tocar(self, x: int, y: int, *, duracao: float = 0.06, ponteiro: int = PRIMEIRO_PONTEIRO) -> None:
        """Um toque: desce, espera um instante, solta."""
        self.descer(ponteiro, x, y)
        self.dormir(duracao)
        self.soltar(ponteiro, x, y)

    def arrastar(
        self,
        ponteiro: int,
        x0: int,
        y0: int,
        x1: int,
        y1: int,
        *,
        passos: int = 10,
        duracao: float = 0.45,
    ) -> None:
        """Desce, desliza em `passos` movimentos e solta — um dedo só."""
        self.descer(ponteiro, x0, y0)
        for i in range(1, passos + 1):
            self.dormir(duracao / passos)
            fracao = i / passos
            self.mover(
                ponteiro,
                round(x0 + (x1 - x0) * fracao),
                round(y0 + (y1 - y0) * fracao),
            )
        self.soltar(ponteiro, x1, y1)

    def vivo(self) -> bool:
        """A conexão continua de pé? O servidor não responde nada: o que se
        observa é se ele **não** fechou. Se fechou, é porque recebeu algo que
        não soube ler — e isso é o sinal que este tijolo precisa dar."""
        if self.soquete is None:
            return False
        try:
            prontos, _e, _x = select.select([self.soquete], [], [], 0)
            if not prontos:
                return True
            return self.soquete.recv(1, socket.MSG_PEEK) != b""
        except OSError:
            return False

    def fechar(self) -> None:
        """Solta todos os dedos, fecha a conexão e limpa o que ficou no aparelho.

        Um dedo que fica abaixado quando a conexão cai fica **preso** na tela do
        celular: o jogo continua andando sozinho. Por isso o soltar vem antes de
        qualquer outra coisa, e é melhor errar mandando soltar do que não soltar.
        """
        if self.soquete is not None:
            for ponteiro in sorted(self.abaixados):
                try:
                    self.soltar(ponteiro, 0, 0)
                except Exception:  # noqa: BLE001 - já está caindo
                    pass
            try:
                self.soquete.close()
            except Exception:  # noqa: BLE001
                pass
            self.soquete = None
        # O servidor sai sozinho ao ler o fim da conexão; o `kill` é a rede de
        # segurança para quando ele não sai.
        if self.processo is not None:
            fim = self.relogio() + 1.5
            while self.relogio() < fim and self.processo.poll() is None:
                self.dormir(0.1)
            if self.processo.poll() is None:
                if self.pid:
                    self.executar([self.adb, "-s", self.serial, "shell", "kill", str(self.pid)])
                try:
                    self.processo.kill()
                except Exception:  # noqa: BLE001
                    pass
        if self.porta:
            self.executar(
                [self.adb, "-s", self.serial, "forward", "--remove", f"tcp:{self.porta}"]
            )
            self.porta = 0
        self.executar([self.adb, "-s", self.serial, "shell", "rm", "-f", CAMINHO_NO_APARELHO])
        if self.bolinha_ligada:
            # Do jeito que estava: se não era "1", era "0" (o padrão do aparelho).
            self.executar([
                self.adb, "-s", self.serial, "shell", "settings", "put", "system",
                "show_touches", self.bolinha_anterior or "0",
            ])
            self.bolinha_ligada = False


def _versao_do_scrcpy(info: dict[str, Any], rodar: Any) -> tuple[int, int, int]:
    versao = celular.versao_do_scrcpy(str(info["scrcpy"]), rodar=rodar)  # noqa: SLF001
    if versao is None:
        raise MapeamentoError(
            "Não consegui ler a versão do scrcpy — sem ela eu não sei se o formato "
            "do toque que eu conheço é o do seu."
        )
    if (versao[0], versao[1]) != VERSAO_VERIFICADA:
        raise MapeamentoError(
            f"O seu scrcpy é o {'.'.join(str(parte) for parte in versao)}, e o formato "
            f"do toque que eu conferi na fonte é o do {VERSAO_TESTADA}. Em outra versão "
            "o scrcpy pode ter mudado um campo e o toque não aconteceria — e o erro "
            "seria invisível. Não vou tentar adivinhar: me avise, que eu confiro a "
            "versão nova na fonte."
        )
    return versao


def testar(
    *,
    rodar: Callable[[list[str]], tuple[int, str, str]] | None = None,
    abrir_processo: Callable[..., Any] | None = None,
    conectar: Callable[..., Any] | None = None,
    dormir: Callable[[float], None] = time.sleep,
    relogio: Callable[[], float] = time.monotonic,
) -> dict[str, Any]:
    """O tijolo de ponta a ponta: sobe a conexão e dá **um arrasto curto no meio
    da tela**, com a bolinha do "mostrar toques" ligada para o dono ver.

    Devolve o relatório de cada passo — inclusive quando falha. É este relatório
    que o dono me manda; sem ele, o próximo passo seria chute.
    """
    sessao: SessaoDeToque | None = None
    log = ""
    try:
        celular._exigir_ligado()  # noqa: SLF001
        info = celular.ferramentas()
        if not info.get("adb") or not info.get("scrcpy"):
            raise MapeamentoError(
                "O `adb` e o `scrcpy` precisam estar instalados. Peça “preparar o celular”."
            )
        versao = _versao_do_scrcpy(info, rodar)
        medido = celular.estado(rodar=rodar)
        _bons, serial = celular._aparelhos_prontos(medido.get("aparelhos"))  # noqa: SLF001
        if not serial:
            raise MapeamentoError(
                "Nenhum celular conectado. Conecte o aparelho (cabo ou Depuração por "
                "Wi-Fi) e tente de novo."
            )
        executar = rodar or celular._rodar  # noqa: SLF001
        adb = str(info["adb"])
        jar = Path(str(info["scrcpy"])).parent / "scrcpy-server"
        sessao = SessaoDeToque(
            serial,
            adb=adb,
            versao=".".join(str(parte) for parte in versao),
            jar_local=jar,
            rodar=rodar,
            abrir_processo=abrir_processo,
            conectar=conectar,
            dormir=dormir,
            relogio=relogio,
            mostrar_toque=True,
        )
        try:
            # Com a tela apagada o toque até entra, mas o dono não veria nada —
            # e um "passou" que ele não viu não vale.
            inicio = relogio()
            acesa = tela_ligada(serial, adb, executar)
            if acesa is False:
                sessao.passos.append({
                    "nome": "tela do celular ligada", "ok": False, "detalhe": "apagada",
                    "ms": round((relogio() - inicio) * 1000),
                })
                raise MapeamentoError(
                    "A tela do celular está apagada. Ligue a tela e aperte de novo: "
                    "com a tela apagada o toque até entra, mas não dá para ver."
                )
            sessao.passos.append({
                "nome": "tela do celular ligada", "ok": True,
                "detalhe": "acesa" if acesa else "não deu para saber",
                "ms": round((relogio() - inicio) * 1000),
            })

            sessao.abrir()
            x, y = sessao.largura // 2, sessao.altura // 2
            xf = min(sessao.largura - 1, x + sessao.largura // 6)
            inicio = relogio()
            try:
                # Um arrasto curto, e não um toque: a bolinha fica visível por
                # meio segundo e o teste passa também pelo "mover".
                sessao.arrastar(PRIMEIRO_PONTEIRO, x, y, xf, y, passos=10, duracao=0.5)
                vivo = sessao.vivo()
            except MapeamentoError as exc:
                # A conexão caiu no meio do toque: o passo entra no relatório
                # como falha, e os passos bons continuam lá — é eles que dizem
                # até onde funcionou.
                sessao.passos.append({
                    "nome": "toque de teste",
                    "ok": False,
                    "detalhe": f"({x}, {y}) → ({xf}, {y}) — " + str(exc).split("\n")[0],
                    "ms": round((relogio() - inicio) * 1000),
                })
                raise
            ms = round((relogio() - inicio) * 1000)
            sessao.passos.append({
                "nome": "toque de teste",
                "ok": vivo,
                "detalhe": f"({x}, {y}) → ({xf}, {y})"
                + ("" if vivo else " — o servidor fechou depois do arrasto"),
                "ms": ms,
            })
            passos = list(sessao.passos)
            # O servidor fechou depois do arrasto: o que ficou de pé é o que
            # diz por quê — e isso tem de chegar ao relatório do dono.
            log = "" if vivo else "\n".join(sessao.evidencias())
        finally:
            sessao.fechar()
    except MapeamentoError as exc:
        # A tela apagada não é defeito: é uma coisa que o dono resolve sozinho,
        # e pedir print dele aí só gastaria uma ida e volta.
        pedir_print = not (
            sessao is not None and sessao.passos
            and sessao.passos[-1]["nome"] == "tela do celular ligada"
        )
        return {
            "ok": False,
            "erro": str(exc),
            "passos": (sessao.passos if sessao is not None else exc.passos),
            "log": exc.log or (sessao._log() if sessao is not None else ""),  # noqa: SLF001
            "resposta": (
                "O teste do mapeamento **parou**: " + str(exc).split("\n")[0]
                + (" Me mande esta tela — com ela eu sei onde parar." if pedir_print else "")
            ),
        }
    except celular.CelularError as exc:
        return {
            "ok": False,
            "erro": str(exc),
            "passos": [],
            "resposta": "O teste do mapeamento **parou**: " + str(exc),
        }

    if vivo:
        resposta = (
            "O **teste do mapeamento passou**: a conexão de toque subiu (scrcpy "
            f"{'.'.join(str(parte) for parte in versao)}, tela {sessao.largura}×{sessao.altura}) "
            f"e o celular recebeu um arrasto curto no meio da tela em {ms} ms, com o servidor "
            "continuando de pé depois — a bolinha branca aparece no meio e desliza para a "
            "direita. É o que eu precisava ver para construir o resto. **O que isto ainda "
            "não faz**: apertar uma tecla e o boneco andar. É o próximo passo."
        )
    else:
        resposta = (
            "A conexão subiu e o arrasto foi enviado, mas o servidor do celular **fechou** "
            "logo depois — ele não gostou de algo que eu mandei. Me mande esta tela: com "
            "ela eu sei o que foi."
        )
    return {
        "ok": vivo,
        "serial": serial,
        "versao_scrcpy": ".".join(str(parte) for parte in versao),
        "tela": {"largura": sessao.largura, "altura": sessao.altura},
        "toque": {"x": x, "y": y, "x_final": xf, "y_final": y, "ms": ms, "servidor_vivo": vivo},
        "passos": passos,
        "log": log,
        "resposta": resposta,
    }


def explicar() -> dict[str, Any]:
    """O que o mapeamento de teclas é, o que já existe e o que não existe.

    A resposta honesta é a que impede o dono de achar que o menu já faz o que
    ainda não faz.
    """
    return {
        "o_que_e": (
            "Traduzir uma tecla do PC em um toque na tela do celular: WASD vira o "
            "direcional do jogo, espaço vira o botão de pular. É o que os emuladores "
            "fazem, e o que o scrcpy **não** faz."
        ),
        "o_que_ja_existe": (
            "A conexão que injeta toque no aparelho (`celular.mapeamento` acao: "
            "\"testar\"): ela sobe, liga a bolinha que mostra o toque na tela, dá um "
            "arrasto de teste no meio da tela e diz se o servidor continuou de pé."
        ),
        "o_que_falta": (
            "Ler as teclas do PC sem atrapalhar o resto do teclado, e o mapa de botões "
            "de cada jogo — que depende de onde os botões estão na tela do seu celular."
        ),
        "por_que_o_teclado_fisico_nao_basta": (
            "Call of Duty Mobile, Forza, Need for Speed e jogos de luta são jogos de "
            "toque: o `--keyboard=uhid` entrega um teclado de verdade, e o jogo não "
            "sabe o que fazer com ele."
        ),
        "resposta": (
            "Mapeamento de teclas é traduzir tecla em toque na tela. O scrcpy não faz "
            "isso; o que o JARVIS já tem é a conexão que dá o toque, com um teste. "
            "Falta ler as teclas do PC e o mapa de cada jogo."
        ),
    }
