"""0.104.0 — reconhecer o jogo em execução no celular e adaptar os controles a ele.

O pedido do dono: *"faça o jarvis reconhecer o jogo e se adaptar ao meu jogo"*.
E a escolha dele, quando perguntado: adaptar **os controles** — a tecla do PC
vira toque no botão do jogo — e as posições dos botões são aprendidas **do
próprio toque dele no aparelho** ("Aprender do meu toque").

## O que este módulo faz

1. **Reconhece** o app que está na frente da tela do celular (o
   `dumpsys window displays`, o mesmo que o `diagnostico_celular` já lê) e diz
   se é um jogo para o qual o dono já ensinou controles.
2. **Aprende** um botão: espera o dono tocar no aparelho, lê onde o dedo
   encostou (`toque_do_aparelho`) e guarda o ponto como fração da tela.
3. **Adapta**: com os controles ligados, cada tecla aprendida vira um toque na
   tela do celular — pelo gancho de teclado do PC (`teclado_do_pc`, só no
   Windows) ou pela própria página do JARVIS quando ela está em foco.

## O que ele **não** faz

- Não adivinha o nome do jogo: o que o JARVIS reconhece é o **pacote** do app
  (`com.exemplo.luta`). O nome amigável é o que o dono quiser dar.
- Não inventa ponto: se o aparelho não publicar o toque, a captura falha com
  uma mensagem que diz o que fazer — e a tela tem o ajuste manual (clicar na
  imagem da tela do celular).
- Não mexe no espelho: o perfil de imagem (`jogo`/`leve`) continua sendo
  escolhido pelo dono na tela.

## Por que a sessão de jogo não usa `celular.estado()`

O `estado()` roda `adb kill-server` quando o `adb devices` acusa versão de
servidor diferente (o que o dono viu como `[WinError 10053]` na 0.103.3, sem
causa medida). Com os controles ligados, isso derrubaria a conexão de toque no
meio de uma luta. Aqui o serial vem do espelho aberto ou de um `adb devices -l`
direto, e o vigia só roda `dumpsys window displays` — nada que reinicie o
servidor do `adb`.
"""

from __future__ import annotations

import json
import os
import queue
import re
import struct
import subprocess
import threading
import time
from datetime import datetime
from pathlib import Path
from typing import Any, Callable

from . import celular
from . import dados
from . import diagnostico_celular
from . import mapeamento
from . import teclado_do_pc
from . import toque_do_aparelho

_NOME_DO_ARQUIVO = "jogos.json"
_RE_PACOTE = re.compile(r"^[A-Za-z][A-Za-z0-9_.]{2,120}$")
_RE_LINHA_DO_ADB = re.compile(r"^(\S+)\s+device\b")

# O dedo do JARVIS fica na tela pelo menos isto: um toque de 5 ms some antes de
# o jogo processar. E o toque de teste (o botão "Testar" da tela) dura um pouco
# mais, para o dono ver a bolinha.
_TOQUE_MINIMO = 0.05
_TOQUE_DE_TESTE = 0.09

# De quanto em quanto tempo o vigia relê o app que está na frente da tela do
# celular. É esse vigia que liga e desliga as teclas do gancho: com o jogo na
# tela, as teclas aprendidas viram toque; com outro app, elas voltam a ser
# teclas normais.
INTERVALO_DO_VIGIA = 1.5
_FALHAS_ATE_SEGURANCA = 4

# Por quanto tempo a página do JARVIS vale como "em foco" depois de dizer que
# está. Ela renova de 4 em 4 s enquanto continua em foco.
VALIDADE_DO_FOCO_DA_PAGINA = 6.0

# Apps que aparecem como janela em foco sem ser o jogo: a barra de notificações,
# a tela inicial, o teclado. Se um deles estiver na frente, o toque aprendido
# não é do jogo — e o JARVIS diz isso em vez de gravar no pacote errado.
_PACOTES_DO_SISTEMA = {
    "com.android.systemui",
    "com.samsung.android.systemui",
    "com.android.settings",
    "com.android.launcher3",
    "com.sec.android.app.launcher",
    "com.google.android.apps.nexuslauncher",
    "com.android.shell",
    "com.android.inputmethod.latin",
    "com.google.android.inputmethod.latin",
    "com.samsung.android.honeyboard",
}
_RE_TECLADO_VIRTUAL = re.compile(r"inputmethod|honeyboard|keyboard", re.IGNORECASE)


class JogoError(RuntimeError):
    """Algo que o dono precisa resolver (ou me contar) antes de continuar."""


# ── os mapas salvos ──────────────────────────────────────────────────────────
def caminho(raiz: Path | None = None) -> Path:
    return (raiz or dados.raiz()) / "celular" / _NOME_DO_ARQUIVO


def _normalizar(bruto: Any) -> dict[str, Any]:
    """Só o que presta entra: pacote válido, tecla canônica e ponto na tela."""
    jogos: dict[str, Any] = {}
    if not isinstance(bruto, dict):
        return {"versao": 1, "jogos": jogos}
    for pacote, jogo in (bruto.get("jogos") or {}).items():
        pacote = str(pacote)
        if not _RE_PACOTE.match(pacote) or not isinstance(jogo, dict):
            continue
        # Um jogo sem tecla nenhuma não é um jogo ensinado: sai do mapa, para
        # a tela não mostrar uma linha vazia.
        if not (jogo.get("teclas") or {}):
            continue
        teclas: dict[str, Any] = {}
        for nome, ponto in (jogo.get("teclas") or {}).items():
            canonica = teclado_do_pc.canonicalizar(str(nome))
            if not canonica or not isinstance(ponto, dict):
                continue
            try:
                fx = float(ponto["fx"])
                fy = float(ponto["fy"])
            except (KeyError, TypeError, ValueError):
                continue
            if not (0.0 <= fx <= 1.0 and 0.0 <= fy <= 1.0):
                continue
            teclas[canonica] = {
                "fx": round(fx, 4),
                "fy": round(fy, 4),
                "quando": str(ponto.get("quando") or ""),
            }
        jogos[pacote] = {
            "nome": str(jogo.get("nome") or "").strip()[:60],
            "teclas": teclas,
        }
    return {"versao": 1, "jogos": jogos}


def carregar(raiz: Path | None = None) -> dict[str, Any]:
    """Os jogos que o dono já ensinou. Arquivo ausente ou quebrado = nenhum."""
    try:
        bruto = json.loads(caminho(raiz).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {"versao": 1, "jogos": {}}
    return _normalizar(bruto)


def guardar(mapa: dict[str, Any], raiz: Path | None = None) -> None:
    """Grava o mapa inteiro de uma vez, sem deixar meio arquivo para trás."""
    alvo = caminho(raiz)
    alvo.parent.mkdir(parents=True, exist_ok=True)
    temporario = alvo.with_name(alvo.name + ".tmp")
    temporario.write_text(
        json.dumps(mapa, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    os.replace(temporario, alvo)


def _jogo_para_tela(pacote: str, jogo: dict[str, Any]) -> dict[str, Any]:
    teclas = [
        {
            "tecla": nome,
            "rotulo": teclado_do_pc.rotulo(nome),
            "codigos": teclado_do_pc.codigos_do_navegador(nome),
            "fx": float(ponto["fx"]),
            "fy": float(ponto["fy"]),
        }
        for nome, ponto in sorted((jogo.get("teclas") or {}).items())
    ]
    return {
        "pacote": pacote,
        "nome": str(jogo.get("nome") or "").strip() or pacote,
        "teclas": teclas,
    }


def listar(raiz: Path | None = None) -> list[dict[str, Any]]:
    """Todos os jogos com controles aprendidos, na ordem dos pacotes."""
    mapa = carregar(raiz)
    return [_jogo_para_tela(pacote, jogo) for pacote, jogo in sorted(mapa["jogos"].items())]


def _fracao(valor: Any, lado: str) -> float:
    try:
        numero = float(valor)
    except (TypeError, ValueError) as exc:
        raise JogoError(f"O ponto do botão não é um número ({lado} = {valor!r}).") from exc
    if not 0.0 <= numero <= 1.0:
        raise JogoError(
            f"O ponto do botão tem de estar dentro da tela (0 a 1 em cada lado); "
            f"veio {lado} = {numero}."
        )
    return round(numero, 4)


def salvar_tecla(
    pacote: str,
    tecla: str,
    fx: Any = None,
    fy: Any = None,
    *,
    nome: str | None = None,
    raiz: Path | None = None,
) -> dict[str, Any]:
    """Guarda que a tecla `tecla` é o ponto (`fx`, `fy`) do jogo `pacote`.

    Sem `fx`/`fy`, usa o último ponto aprendido por `aprender` — é o caminho do
    chat, em que o dono diz só a tecla depois de tocar.
    """
    pacote = (pacote or "").strip()
    if not pacote and _PONTO_PENDENTE:
        pacote = str(_PONTO_PENDENTE.get("pacote") or "")
    if not _RE_PACOTE.match(pacote):
        raise JogoError(
            "Não sei de qual jogo é esse botão. Abra o jogo no celular e use "
            "“Aprender do meu toque”."
        )
    canonica = teclado_do_pc.canonicalizar(tecla)
    if not canonica:
        raise JogoError(
            f"A tecla {tecla!r} não pode ser usada no jogo. As teclas dos atalhos "
            "do Windows (Esc, Alt, Ctrl, Delete, Backspace) ficam de fora."
        )
    if fx is None or fy is None:
        if not _PONTO_PENDENTE:
            raise JogoError("Não há nenhum ponto aprendido para salvar. Use “Aprender do meu toque”.")
        fx = _PONTO_PENDENTE.get("fx")
        fy = _PONTO_PENDENTE.get("fy")
    fx = _fracao(fx, "x")
    fy = _fracao(fy, "y")

    mapa = carregar(raiz)
    jogo = mapa["jogos"].setdefault(pacote, {"nome": "", "teclas": {}})
    if nome is not None and str(nome).strip():
        jogo["nome"] = str(nome).strip()[:60]
    jogo["teclas"][canonica] = {
        "fx": fx,
        "fy": fy,
        "quando": datetime.now().isoformat(timespec="seconds"),
    }
    guardar(mapa, raiz)
    _recarregar_sessao()
    return {**_jogo_para_tela(pacote, jogo), "tecla": canonica, "ponto": {"fx": fx, "fy": fy}}


def esquecer_tecla(pacote: str, tecla: str, *, raiz: Path | None = None) -> bool:
    """Tira uma tecla do jogo. `False` quando ela não estava lá."""
    mapa = carregar(raiz)
    jogo = mapa["jogos"].get((pacote or "").strip())
    canonica = teclado_do_pc.canonicalizar(tecla)
    if not jogo or not canonica or canonica not in jogo["teclas"]:
        return False
    del jogo["teclas"][canonica]
    guardar(mapa, raiz)
    _recarregar_sessao()
    return True


def esquecer_jogo(pacote: str, *, raiz: Path | None = None) -> bool:
    """Apaga o jogo inteiro e todas as suas teclas."""
    mapa = carregar(raiz)
    pacote = (pacote or "").strip()
    if pacote not in mapa["jogos"]:
        return False
    del mapa["jogos"][pacote]
    guardar(mapa, raiz)
    _recarregar_sessao()
    return True


# ── o aparelho e o app que está na frente da tela ────────────────────────────
def _seriais_conectados(saida: str) -> list[str]:
    seriais: list[str] = []
    for linha in (saida or "").splitlines():
        achado = _RE_LINHA_DO_ADB.match(linha.strip())
        if achado and achado.group(1) not in seriais:
            seriais.append(achado.group(1))
    return seriais


def aparelho_atual(
    rodar: Callable[..., tuple[int, str, str]] | None = None,
    serial: str | None = None,
) -> tuple[str, str, Callable[..., tuple[int, str, str]]]:
    """O serial do celular ligado, o `adb` e o executor — sem `celular.estado()`.

    A ordem é: o serial pedido; o do espelho aberto (é o aparelho que o dono
    está olhando); o primeiro `device` do `adb devices -l`.
    """
    try:
        celular._exigir_ligado()  # noqa: SLF001
    except celular.CelularError as exc:
        raise JogoError(str(exc)) from exc
    info = celular.ferramentas()
    adb = str(info.get("adb") or "")
    if not adb:
        raise JogoError(
            "O `adb` não está instalado. Peça “preparar o celular” e tente de novo."
        )
    executar = rodar or celular._rodar  # noqa: SLF001
    if serial:
        return serial, adb, executar
    do_espelho = str(celular.estado_do_espelho().get("serial") or "")
    try:
        _codigo, saida, _erro = executar([adb, "devices", "-l"], timeout=10)
    except Exception as exc:  # noqa: BLE001 - o `adb` pode não existir ou demorar
        raise JogoError(f"Não consegui falar com o `adb`: {exc}") from exc
    seriais = _seriais_conectados(saida)
    if not seriais:
        raise JogoError(
            "Nenhum celular conectado. Conecte o aparelho (cabo ou Depuração por "
            "Wi-Fi) e tente de novo."
        )
    escolhido = do_espelho if do_espelho in seriais else seriais[0]
    return escolhido, adb, executar


def _do_sistema(pacote: str, atividade: str) -> bool:
    return pacote in _PACOTES_DO_SISTEMA or bool(
        _RE_TECLADO_VIRTUAL.search(f"{pacote}/{atividade}")
    )


def app_em_foco(texto: str) -> dict[str, str]:
    """Qual app está na frente da tela do celular: pacote e atividade.

    O `dumpsys window displays` publica `mCurrentFocus` (a janela) e
    `mFocusedApp` (o app). Quando o teclado virtual está aberto, a janela em
    foco é o teclado — e o app atrás dele continua sendo o que o dono vê. Por
    isso o JARVIS pula os pacotes do sistema e fica com o primeiro app de
    verdade; se só houver sistema, diz que é sistema.
    """
    reserva = ""
    for linha in (texto or "").splitlines():
        janela = diagnostico_celular.ler_janela_em_foco(linha)
        if not janela or "/" not in janela:
            continue
        pacote, atividade = janela.split("/", 1)
        if _do_sistema(pacote, atividade):
            reserva = reserva or janela
            continue
        return {"pacote": pacote, "atividade": atividade, "janela": janela, "do_sistema": ""}
    if reserva:
        pacote, atividade = reserva.split("/", 1)
        return {"pacote": pacote, "atividade": atividade, "janela": reserva, "do_sistema": "1"}
    return {"pacote": "", "atividade": "", "janela": "", "do_sistema": ""}


def _janelas_do_aparelho(serial: str, adb: str, executar: Callable[..., Any]) -> str:
    try:
        _codigo, saida, _erro = executar(
            [adb, "-s", serial, "shell", "dumpsys", "window", "displays"], timeout=10
        )
    except Exception as exc:  # noqa: BLE001
        raise JogoError(f"Não consegui ler o que está na tela do celular: {exc}") from exc
    return saida or ""


_SEM_FOCO: dict[str, str] = {"pacote": "", "atividade": "", "janela": "", "do_sistema": ""}


def _montar_relatorio(
    serial: str, foco: dict[str, str], tela: Any, mapa: dict[str, Any]
) -> dict[str, Any]:
    """O que a tela mostra: o app na frente do celular e os jogos já ensinados."""
    jogo = mapa.get(foco["pacote"])
    reconhecido = bool(jogo and jogo["teclas"])
    return {
        "ok": True,
        "erro": "",
        "serial": serial,
        "pacote": foco["pacote"],
        "atividade": foco["atividade"],
        "do_sistema": foco["do_sistema"],
        "reconhecido": reconhecido,
        "nome": (str(jogo.get("nome") or "").strip() if jogo else "") or foco["pacote"],
        "teclas": _jogo_para_tela(foco["pacote"], jogo)["teclas"] if reconhecido else [],
        "jogos": [_jogo_para_tela(pacote, item) for pacote, item in sorted(mapa.items())],
        "tela": tela,
    }


def reconhecer(
    *,
    rodar: Callable[..., tuple[int, str, str]] | None = None,
    raiz: Path | None = None,
    serial: str | None = None,
) -> dict[str, Any]:
    """O app na frente da tela do celular — e se é um jogo já ensinado.

    Nunca levanta: sem aparelho, sem `adb` ou com o `adb` lento, responde
    `ok: False` com o motivo e a lista de jogos salvos (que não depende do
    aparelho).
    """
    mapa = carregar(raiz)["jogos"]
    try:
        serial_atual, adb, executar = aparelho_atual(rodar, serial)
        janelas = _janelas_do_aparelho(serial_atual, adb, executar)
    except (JogoError, celular.CelularError) as exc:
        # A lista de jogos não depende do aparelho: a tela continua mostrando.
        return {**_montar_relatorio("", _SEM_FOCO, None, mapa), "ok": False, "erro": str(exc)}
    foco = app_em_foco(janelas)
    return _montar_relatorio(
        serial_atual, foco, toque_do_aparelho.tela_e_giro(janelas), mapa
    )


# ── aprender do toque ────────────────────────────────────────────────────────
_PONTO_PENDENTE: dict[str, Any] = {}


def aprender(
    *,
    espera: float = 25.0,
    rodar: Callable[..., tuple[int, str, str]] | None = None,
    serial: str | None = None,
    dormir: Callable[[float], None] = time.sleep,
    relogio: Callable[[], float] = time.monotonic,
) -> dict[str, Any]:
    """Espera o dono tocar num botão do jogo e devolve o ponto, em fração da tela.

    O `pacote` é o app que estava na frente da tela quando a captura começou:
    é a ele que o ponto pertence.
    """
    serial_atual, adb, executar = aparelho_atual(rodar, serial)
    janelas = _janelas_do_aparelho(serial_atual, adb, executar)
    foco = app_em_foco(janelas)
    if not foco["pacote"]:
        raise JogoError(
            "Não há nenhum app aberto na tela do celular. Abra o jogo e tente de novo."
        )
    if foco["do_sistema"]:
        raise JogoError(
            "O que está na frente da tela é a barra do sistema (ou o teclado), não o "
            "jogo. Deixe o jogo aberto e tente de novo."
        )
    try:
        ponto = toque_do_aparelho.capturar_toque(
            serial_atual, adb, executar,
            tela=toque_do_aparelho.tela_e_giro(janelas),
            dormir=dormir, relogio=relogio, espera=espera,
        )
    except toque_do_aparelho.ToqueError as exc:
        raise JogoError(str(exc)) from exc
    _PONTO_PENDENTE.clear()
    _PONTO_PENDENTE.update({"pacote": foco["pacote"], "fx": ponto["fx"], "fy": ponto["fy"]})
    return {
        "ok": True,
        "serial": serial_atual,
        "pacote": foco["pacote"],
        "atividade": foco["atividade"],
        "ponto": ponto,
        "resposta": (
            f"Achei o toque em ({ponto['x']}, {ponto['y']}) da tela de "
            f"{ponto['tela']['largura']}×{ponto['tela']['altura']} (giro "
            f"{ponto['tela']['giro']}°), no app {foco['pacote']}. Confira a mira na "
            "imagem da tela do celular antes de salvar a tecla."
        ),
    }


def capturar_tela(
    *,
    rodar: Callable[..., tuple[int, str, str]] | None = None,
    serial: str | None = None,
) -> tuple[bytes, dict[str, int]]:
    """Uma foto da tela do celular (PNG) e o tamanho dela em pixels.

    A foto está **na rotação de agora** — é a mesma tela que o dono vê e o
    mesmo espaço em que o toque é injetado. Por isso a mira da tela do JARVIS
    pode ser desenhada direto em cima dela.
    """
    serial_atual, adb, _executar = aparelho_atual(rodar, serial)
    argumentos = [adb, "-s", serial_atual, "exec-out", "screencap", "-p"]
    try:
        concluido = subprocess.run(
            argumentos, capture_output=True, timeout=20, **celular.extra_do_windows()
        )
    except FileNotFoundError as exc:
        raise JogoError("O `adb` não está instalado.") from exc
    except subprocess.TimeoutExpired as exc:
        raise JogoError("O aparelho demorou demais para tirar a foto da tela.") from exc
    except OSError as exc:
        raise JogoError(f"O sistema recusou rodar o `adb`: {exc}") from exc
    dados_png = concluido.stdout or b""
    if not dados_png.startswith(b"\x89PNG\r\n\x1a\n") or len(dados_png) < 24:
        erro = (concluido.stderr or b"").decode("utf-8", "replace").strip()[:200]
        raise JogoError(
            "O aparelho não devolveu uma imagem da tela. A tela está acesa? "
            + (f"O que ele disse: {erro}" if erro else "")
        )
    largura, altura = struct.unpack(">II", dados_png[16:24])
    return dados_png, {"largura": int(largura), "altura": int(altura)}


# ── a sessão de jogo: tecla → toque ──────────────────────────────────────────
class _Pedido:
    """Um comando que veio da tela e quer saber se deu certo."""

    def __init__(self) -> None:
        self.evento = threading.Event()
        self.resultado: dict[str, Any] = {"ok": False, "erro": "A sessão não respondeu."}


class SessaoDeJogo:
    """A conexão de toque aberta e o gancho de teclado, enquanto o dono joga.

    Tudo que toca o sistema operacional entra por parâmetro (`rodar`,
    `abrir_processo`, `conectar`, `dormir`, `relogio`, `plataforma`, `win32`):
    é o que permite testar a sessão inteira sem aparelho e sem Windows.
    """

    def __init__(
        self,
        *,
        rodar: Callable[..., tuple[int, str, str]] | None = None,
        abrir_processo: Callable[..., Any] | None = None,
        conectar: Callable[..., Any] | None = None,
        dormir: Callable[[float], None] = time.sleep,
        relogio: Callable[[], float] = time.monotonic,
        raiz: Path | None = None,
        plataforma: str | None = None,
        win32: Any = None,
        fila: "queue.Queue[tuple[Any, ...]] | None" = None,
    ):
        self._rodar = rodar
        self._abrir_processo = abrir_processo
        self._conectar = conectar
        self._dormir = dormir
        self._relogio = relogio
        self._raiz = raiz
        self._plataforma = plataforma
        self._win32 = win32
        self._fila = fila if fila is not None else queue.Queue()

        self._sessao: Any = None
        self._serial = ""
        self._adb = ""
        self._executar: Callable[..., Any] = rodar or celular._rodar  # noqa: SLF001
        self._ouvinte: teclado_do_pc.OuvinteDeTeclas | None = None
        self._thread: threading.Thread | None = None
        self._vigia: threading.Thread | None = None
        self._parar = threading.Event()
        self._caiu = False

        self._mapas: dict[str, Any] = {}
        self._pacote_ativo = ""
        self._foco: dict[str, str] = {"pacote": "", "atividade": "", "janela": "", "do_sistema": ""}
        self._tela: dict[str, Any] | None = None
        self._teclas_ativas: list[str] = []
        self._abaixadas: dict[str, tuple[int, int, int, float]] = {}
        self._pagina_em_foco_ate = 0.0
        self._falhas_do_vigia = 0
        self._teclado_erro = ""
        self._erro = ""
        self._desde = ""

    # ── ligar e desligar ─────────────────────────────────────────────────────
    @property
    def viva(self) -> bool:
        return self._sessao is not None and not self._parar.is_set()

    def ligar(self) -> dict[str, Any]:
        """Abre a conexão de toque e o gancho de teclado. Idempotente."""
        if self.viva:
            return self.estado()
        try:
            celular._exigir_ligado()  # noqa: SLF001
            info = celular.ferramentas()
            if not info.get("adb") or not info.get("scrcpy"):
                raise JogoError(
                    "O `adb` e o `scrcpy` precisam estar instalados. Peça “preparar o celular”."
                )
            versao = mapeamento._versao_do_scrcpy(info, self._rodar)  # noqa: SLF001
            serial, adb, executar = aparelho_atual(self._rodar)
        except celular.CelularError as exc:
            raise JogoError(str(exc)) from exc
        except mapeamento.MapeamentoError as exc:
            raise JogoError(str(exc)) from exc

        sessao = mapeamento.SessaoDeToque(
            serial,
            adb=adb,
            versao=".".join(str(parte) for parte in versao),
            jar_local=Path(str(info["scrcpy"])).parent / "scrcpy-server",
            rodar=self._rodar,
            abrir_processo=self._abrir_processo,
            conectar=self._conectar,
            dormir=self._dormir,
            relogio=self._relogio,
            mostrar_toque=True,
        )
        try:
            sessao.abrir()
        except mapeamento.MapeamentoError as exc:
            try:
                sessao.fechar()
            except Exception:  # noqa: BLE001 - já está falhando
                pass
            raise JogoError(str(exc)) from exc

        self._sessao = sessao
        self._serial = serial
        self._adb = adb
        self._executar = executar
        self._caiu = False
        self._erro = ""
        self._parar.clear()
        self._mapas = carregar(self._raiz)["jogos"]
        self._desde = datetime.now().isoformat(timespec="seconds")

        # O gancho do teclado é só do Windows. Fora dele a sessão continua: as
        # teclas chegam pela página do JARVIS em foco.
        self._teclado_erro = ""
        try:
            ouvinte = teclado_do_pc.OuvinteDeTeclas(
                self._fila, plataforma=self._plataforma, win32=self._win32,
                relogio=self._relogio,
            )
            ouvinte.iniciar()
            self._ouvinte = ouvinte
        except teclado_do_pc.TecladoError as exc:
            self._ouvinte = None
            self._teclado_erro = str(exc)

        self._thread = threading.Thread(target=self._trabalhar, name="jogo-toque", daemon=True)
        self._thread.start()
        self._vigia = threading.Thread(target=self._vigiar, name="jogo-vigia", daemon=True)
        self._vigia.start()
        return self.estado()

    def desligar(self) -> dict[str, Any]:
        """Solta os dedos, tira o gancho e fecha a conexão de toque."""
        if self._parar.is_set() and self._sessao is None:
            return self.estado()
        self._parar.set()
        self._fila.put(("parar",))
        for thread in (self._thread, self._vigia):
            if thread is not None and thread.is_alive() and thread is not threading.current_thread():
                thread.join(2.0)
        self._thread = None
        self._vigia = None
        if self._ouvinte is not None:
            self._ouvinte.parar()
            self._ouvinte = None
        # Os dedos que o JARVIS ainda tem na tela são soltos pelo `fechar` da
        # sessão de toque (que solta um por um, na ordem).
        sessao, self._sessao = self._sessao, None
        if sessao is not None:
            try:
                sessao.fechar()
            except Exception as exc:  # noqa: BLE001 - desligar nunca falha por isso
                self._erro = f"A conexão de toque não fechou direito: {exc}"
        self._abaixadas.clear()
        self._teclas_ativas = []
        self._pacote_ativo = ""
        return self.estado()

    # ── o que a tela pergunta ────────────────────────────────────────────────
    def estado(self) -> dict[str, Any]:
        ouvinte = self._ouvinte
        return {
            "ligado": self.viva,
            "serial": self._serial,
            "pacote_ativo": self._pacote_ativo,
            "teclas_ativas": list(self._teclas_ativas),
            "abaixadas": sorted(self._abaixadas),
            "teclado": "gancho" if ouvinte is not None and ouvinte.ativo else "pagina",
            "teclado_erro": self._teclado_erro,
            "erro": self._erro,
            "tela": self._tela,
            "desde": self._desde,
        }

    def relatorio(self) -> dict[str, Any]:
        """O que o vigia já leu do aparelho — sem chamar o `adb` de novo.

        Com os controles ligados, a página pergunta o tempo todo como está o
        jogo; quem responde é o vigia, que já leu o app da frente da tela.
        """
        return _montar_relatorio(self._serial, self._foco, self._tela, self._mapas)

    def recarregar(self) -> None:
        """Os mapas mudaram no disco (o dono salvou ou apagou uma tecla)."""
        self._mapas = carregar(self._raiz)["jogos"]
        self._definir_teclas_ativas()

    def relatar_foco_da_pagina(self, em_foco: bool) -> None:
        """A página do JARVIS está em foco? Enquanto está, o gancho não engole
        nada: é a página que cuida das teclas, e o dono digita no chat."""
        self._pagina_em_foco_ate = (
            self._relogio() + VALIDADE_DO_FOCO_DA_PAGINA if em_foco else 0.0
        )
        self._definir_teclas_ativas()

    def pagina_em_foco(self) -> bool:
        return self._relogio() < self._pagina_em_foco_ate

    def testar_teclado(self, *, espera: float = 10.0, dormir: Callable[[float], None] | None = None) -> dict[str, Any]:
        ouvinte = self._ouvinte
        if ouvinte is None or not ouvinte.ativo:
            return {"ok": False, "erro": self._teclado_erro or "O gancho de teclado não está instalado."}
        return ouvinte.testar(espera=espera, dormir=dormir or self._dormir)

    def _pedir(self, tipo: str, pacote: str, tecla: str, espera: float = 3.0) -> dict[str, Any]:
        if not self.viva:
            raise JogoError("Os controles estão desligados. Ligue os controles e tente de novo.")
        canonica = teclado_do_pc.canonicalizar(tecla)
        if not canonica:
            raise JogoError(f"A tecla {tecla!r} não é uma tecla de jogo.")
        pedido = _Pedido()
        self._fila.put((tipo, (pacote or "").strip(), canonica, pedido))
        if not pedido.evento.wait(espera):
            raise JogoError("A sessão de jogo não respondeu em 3 s. Tente de novo.")
        resultado = dict(pedido.resultado)
        if not resultado.get("ok"):
            raise JogoError(str(resultado.get("erro") or "Não consegui dar o toque."))
        return resultado

    def apertar(self, pacote: str, tecla: str) -> dict[str, Any]:
        """Desce o dedo do ponto da tecla (a página do JARVIS ou o chat)."""
        return self._pedir("apertar", pacote, tecla)

    def soltar(self, pacote: str, tecla: str) -> dict[str, Any]:
        """Solta o dedo da tecla."""
        return self._pedir("soltar", pacote, tecla)

    def tocar(self, pacote: str, tecla: str) -> dict[str, Any]:
        """Um toque completo: desce, espera um instante e solta."""
        return self._pedir("tocar", pacote, tecla, espera=5.0)

    # ── a thread que aperta ──────────────────────────────────────────────────
    def _trabalhar(self) -> None:
        while True:
            item = self._fila.get()
            try:
                tipo = item[0]
                if tipo == "parar":
                    break
                if tipo == "tecla":
                    self._tecla_do_gancho(int(item[1]), bool(item[2]))
                    continue
                pacote, tecla, pedido = item[1], item[2], item[3]
                try:
                    if tipo == "apertar":
                        feito = self._apertar(pacote, tecla)
                    elif tipo == "soltar":
                        feito = self._soltar(tecla)
                    else:
                        feito = self._tocar(pacote, tecla)
                    pedido.resultado = {"ok": True, "tecla": tecla, **(feito or {})}
                except Exception as exc:  # noqa: BLE001 - o erro vai para a tela
                    pedido.resultado = {"ok": False, "erro": str(exc)}
                    self._registrar_erro(exc)
                finally:
                    pedido.evento.set()
            finally:
                self._fila.task_done()

    def _registrar_erro(self, exc: Exception) -> None:
        """Só a queda da **conexão** derruba a sessão; o resto é recado."""
        if not isinstance(exc, mapeamento.MapeamentoError):
            return
        self._erro = str(exc)
        sessao, self._sessao = self._sessao, None
        self._caiu = True
        self._abaixadas.clear()
        if sessao is not None:
            try:
                sessao.fechar()
            except Exception:  # noqa: BLE001
                pass
        self._definir_teclas_ativas()

    def _tecla_do_gancho(self, vk: int, abaixada: bool) -> None:
        nome = teclado_do_pc.nome_de(vk)
        pacote = self._pacote_ativo
        if not nome or not pacote:
            return
        try:
            if abaixada:
                self._apertar(pacote, nome)
            else:
                self._soltar(nome)
        except Exception as exc:  # noqa: BLE001
            self._registrar_erro(exc)

    def _sincronizar_tela(self) -> None:
        """A tela pode ter girado: o tamanho do protocolo é o de agora."""
        tela = self._tela
        sessao = self._sessao
        if not tela or sessao is None:
            return
        largura, altura = int(tela.get("largura") or 0), int(tela.get("altura") or 0)
        if largura > 0 and altura > 0 and (largura, altura) != (sessao.largura, sessao.altura):
            sessao.largura, sessao.altura = largura, altura

    def _apertar(self, pacote: str, tecla: str) -> dict[str, int] | None:
        """Desce o dedo no ponto da tecla. `None` quando ela já estava na tela."""
        sessao = self._sessao
        if sessao is None:
            raise JogoError("A conexão de toque não está aberta.")
        jogo = self._mapas.get(pacote)
        ponto = (jogo or {}).get("teclas", {}).get(tecla)
        if not ponto:
            raise JogoError(
                f"O jogo {pacote or '(nenhum)'} não tem a tecla {tecla} aprendida."
            )
        if tecla in self._abaixadas:
            return None  # o teclado repete a tecla enquanto ela fica apertada
        self._sincronizar_tela()
        x, y = sessao.ponto(float(ponto["fx"]), float(ponto["fy"]))
        usados = {item[0] for item in self._abaixadas.values()}
        ponteiro = next(
            (
                numero for numero in range(
                    mapeamento.PRIMEIRO_PONTEIRO,
                    mapeamento.PRIMEIRO_PONTEIRO + mapeamento.MAX_PONTEIROS,
                )
                if numero not in usados
            ),
            None,
        )
        if ponteiro is None:
            raise JogoError("Já há dez dedos do JARVIS na tela; solte uma tecla.")
        sessao.descer(ponteiro, x, y)
        self._abaixadas[tecla] = (ponteiro, x, y, self._relogio())
        return {"x": x, "y": y}

    def _soltar(self, tecla: str) -> dict[str, int] | None:
        """Solta o dedo da tecla. `None` quando ela não estava na tela."""
        baixo = self._abaixadas.pop(tecla, None)
        sessao = self._sessao
        if baixo is None or sessao is None:
            return None
        ponteiro, x, y, quando = baixo
        falta = _TOQUE_MINIMO - (self._relogio() - quando)
        if falta > 0:
            self._dormir(falta)
        sessao.soltar(ponteiro, x, y)
        return {"x": x, "y": y}

    def _tocar(self, pacote: str, tecla: str) -> dict[str, int] | None:
        """Um toque completo: desce, espera um instante e solta."""
        feito = self._apertar(pacote, tecla)
        self._dormir(_TOQUE_DE_TESTE)
        self._soltar(tecla)
        return feito

    # ── a thread que vigia o app da frente ───────────────────────────────────
    def _vigiar(self) -> None:
        while not self._parar.is_set():
            try:
                self._atualizar_foco()
            except Exception as exc:  # noqa: BLE001 - o vigia não morre por uma sonda
                self._falhas_do_vigia += 1
                if self._falhas_do_vigia >= _FALHAS_ATE_SEGURANCA:
                    # Sem saber o que está na tela, o seguro é parar de engolir.
                    self._pacote_ativo = ""
                    self._definir_teclas_ativas()
                    self._erro = f"Não consegui acompanhar o app da tela do celular: {exc}"
            self._parar.wait(INTERVALO_DO_VIGIA)

    def _atualizar_foco(self) -> None:
        janelas = _janelas_do_aparelho(self._serial, self._adb, self._executar)
        foco = app_em_foco(janelas)
        self._mapas = carregar(self._raiz)["jogos"]
        jogo = self._mapas.get(foco["pacote"])
        self._foco = foco
        self._tela = toque_do_aparelho.tela_e_giro(janelas)
        self._falhas_do_vigia = 0
        self._pacote_ativo = foco["pacote"] if jogo and jogo["teclas"] else ""
        self._definir_teclas_ativas()

    def _definir_teclas_ativas(self) -> None:
        teclas: set[str] = set()
        if self._pacote_ativo and self._sessao is not None and not self.pagina_em_foco():
            teclas = set(self._mapas[self._pacote_ativo]["teclas"])
        self._teclas_ativas = sorted(teclas)
        if self._ouvinte is not None:
            self._ouvinte.definir_teclas(teclas)


_SESSAO: SessaoDeJogo | None = None
_TRAVA = threading.Lock()

_SEM_SESSAO: dict[str, Any] = {
    "ligado": False,
    "serial": "",
    "pacote_ativo": "",
    "teclas_ativas": [],
    "abaixadas": [],
    "teclado": "indisponivel",
    "teclado_erro": "",
    "erro": "",
    "tela": None,
    "desde": "",
}


def _recarregar_sessao() -> None:
    with _TRAVA:
        if _SESSAO is not None:
            _SESSAO.recarregar()


def sessao() -> SessaoDeJogo | None:
    return _SESSAO


def ligar(*, rodar: Callable[..., tuple[int, str, str]] | None = None, **k: Any) -> dict[str, Any]:
    """Liga os controles: abre a conexão de toque e o gancho de teclado."""
    global _SESSAO
    with _TRAVA:
        if _SESSAO is None or not _SESSAO.viva:
            _SESSAO = SessaoDeJogo(rodar=rodar, **k)
        atual = _SESSAO
    try:
        return atual.ligar()
    except Exception:
        with _TRAVA:
            if _SESSAO is atual and not atual.viva:
                _SESSAO = None
        raise


def desligar() -> dict[str, Any]:
    """Desliga os controles e deixa o teclado do PC como estava."""
    global _SESSAO
    with _TRAVA:
        atual, _SESSAO = _SESSAO, None
    if atual is None:
        return dict(_SEM_SESSAO)
    return atual.desligar()


def estado() -> dict[str, Any]:
    with _TRAVA:
        atual = _SESSAO
    return atual.estado() if atual is not None else dict(_SEM_SESSAO)


def _com_sessao() -> SessaoDeJogo:
    with _TRAVA:
        atual = _SESSAO
    if atual is None or not atual.viva:
        raise JogoError("Os controles estão desligados. Ligue os controles e tente de novo.")
    return atual


def apertar(pacote: str, tecla: str) -> dict[str, Any]:
    atual = _com_sessao()
    return atual.apertar(pacote or atual.estado()["pacote_ativo"], tecla)


def soltar(pacote: str, tecla: str) -> dict[str, Any]:
    atual = _com_sessao()
    return atual.soltar(pacote or atual.estado()["pacote_ativo"], tecla)


def tocar(pacote: str, tecla: str) -> dict[str, Any]:
    atual = _com_sessao()
    return atual.tocar(pacote or atual.estado()["pacote_ativo"], tecla)


def relatar_foco_da_pagina(em_foco: bool) -> None:
    with _TRAVA:
        atual = _SESSAO
    if atual is not None:
        atual.relatar_foco_da_pagina(em_foco)


def testar_teclado(
    *,
    espera: float = 10.0,
    plataforma: str | None = None,
    win32: Any = None,
    dormir: Callable[[float], None] = time.sleep,
) -> dict[str, Any]:
    """O dono aperta uma tecla e o JARVIS diz qual ouviu.

    Com os controles ligados, usa o gancho que já está instalado (sem engolir
    nada). Sem eles, instala um só para o teste e o tira em seguida.
    """
    with _TRAVA:
        atual = _SESSAO
    if atual is not None and atual.viva:
        return atual.testar_teclado(espera=espera, dormir=dormir)
    ouvinte = teclado_do_pc.OuvinteDeTeclas(plataforma=plataforma, win32=win32)
    try:
        ouvinte.iniciar()
    except teclado_do_pc.TecladoError as exc:
        return {"ok": False, "erro": str(exc)}
    try:
        return ouvinte.testar(espera=espera, dormir=dormir)
    finally:
        ouvinte.parar()


def relatar(
    *,
    rodar: Callable[..., tuple[int, str, str]] | None = None,
    raiz: Path | None = None,
) -> dict[str, Any]:
    """O que a tela do JARVIS mostra: o app na frente do celular e a sessão."""
    with _TRAVA:
        atual = _SESSAO
    base = atual.relatorio() if atual is not None and atual.viva else reconhecer(rodar=rodar, raiz=raiz)
    base["sessao"] = estado()
    return base


def explicar() -> dict[str, Any]:
    """O que esta skill faz — e o que ela não faz. Para o chat."""
    return {
        "o_que_e": (
            "Reconhece o app que está na frente da tela do celular e adapta os "
            "controles a ele: cada tecla do PC que o dono escolher vira um toque "
            "no botão do jogo."
        ),
        "como_se_aprende": (
            "`aprender` espera o dono tocar no botão do jogo (e segurar por um "
            "segundo) e lê onde o dedo encostou. Depois `salvar` liga aquele ponto "
            "a uma tecla."
        ),
        "como_se_joga": (
            "`ligar` abre a conexão de toque e, no Windows, o gancho que ouve o "
            "teclado do PC. Enquanto o jogo estiver na tela do celular, as teclas "
            "aprendidas viram toque. `desligar` devolve o teclado ao normal."
        ),
        "o_que_nao_faz": (
            "Não adivinha o nome do jogo (reconhece o pacote do app), não inventa "
            "ponto se o aparelho não publicar o toque, e o gancho de teclado só "
            "existe no Windows — fora dele, as teclas funcionam com a página do "
            "JARVIS em foco."
        ),
        "resposta": (
            "Esta skill reconhece o jogo na tela do celular e transforma tecla do "
            "PC em toque no botão dele. Aprenda um botão com `aprender` (toque no "
            "celular), grave a tecla com `salvar` e jogue com `ligar`."
        ),
    }
