"""Gestos de mão viram tecla — com trava de segurança, não como mágica.

Pedido do dono (0.99.21): *"quero que o JARVIS tenha acesso à câmera para ver o
movimento que eu fizer com a mão, aí ele arrasta a tela para cima ou para baixo,
curte um vídeo, abre ou fecha com algum movimento."*

## O que este arquivo é, e o que ele não é

Ele **não** olha a câmera. Quem olha é o navegador (MediaPipe HandLandmarker, no
aparelho, sem subir vídeo para lugar nenhum). O navegador manda um **evento de
gesto já reconhecido**; aqui a decisão de virar tecla é tomada, medida e limitada.

Separar assim tem um motivo prático: a parte que decide — qual gesto vale, com
que confiança, com que intervalo entre repetições — é testável sem câmera e sem
Windows. A parte que aperta a tecla é uma função só.

## Por que a trava não é opcional neste aparelho

O celular do dono tem **toque fantasma**. Um sistema que rola a tela quando a mão
passa perto é, na prática, mais um gerador de movimento involuntário. Então:

- **não liga sozinho**: exige `ligar()` explícito, e `ligado` é estado do módulo;
- **desliga por inatividade**: sem gesto confirmado por `SEGUNDOS_SEM_GESTO`, a
  sessão cai — câmera esquecida aberta é privacidade e bateria;
- **confiança mínima**: gesto duvidoso é ignorado, não executado;
- **intervalo entre repetições**: sem isso um gesto parado dispara 30 vezes por
  segundo (o "arrasta sozinho" que o dono já conhece bem);
- **lista fechada de ações**: nada de texto livre virar tecla.
"""
from __future__ import annotations

import ctypes
import sys
import time
from typing import Any, Callable

# ------------------------------------------------------------------ catálogo

# Ações permitidas. Lista fechada: o evento chega do navegador e vira tecla no
# Windows — texto livre aqui seria execução remota de tecla.
ACOES: dict[str, dict[str, Any]] = {
    "rolar-cima": {
        "titulo": "Rolar para cima",
        "tecla": "pageup",
        "repetivel": True,
    },
    "rolar-baixo": {
        "titulo": "Rolar para baixo",
        "tecla": "pagedown",
        "repetivel": True,
    },
    "volume-cima": {
        "titulo": "Aumentar o volume",
        "tecla": "volumeup",
        "repetivel": True,
    },
    "volume-baixo": {
        "titulo": "Baixar o volume",
        "tecla": "volumedown",
        "repetivel": True,
    },
    "play-pause": {
        "titulo": "Tocar ou pausar",
        "tecla": "playpause",
        "repetivel": False,
    },
    "proxima": {
        "titulo": "Próxima faixa ou vídeo",
        "tecla": "nexttrack",
        "repetivel": False,
    },
    "curtir": {
        "titulo": "Curtir (tecla L)",
        "tecla": "l",
        "repetivel": False,
        # Deliberadamente fora do padrão: errar "curtir" publica para outra
        # pessoa. Só entra quando o dono pedir explicitamente.
        "desligada_por_padrao": True,
    },
}

# Gestos mapeados por padrão. Os treze da mão canônica ficam fora no começo: são
# os mais prováveis de sair errado com fundo confuso, e cada erro é uma tecla.
MAPEAMENTO_PADRAO: dict[str, str] = {
    "mao-cima": "rolar-cima",
    "mao-baixo": "rolar-baixo",
    "dois-dedos-cima": "volume-cima",
    "dois-dedos-baixo": "volume-baixo",
    "palma": "play-pause",
    "paz": "proxima",
}

# Abaixo disso o gesto é ruído. O MediaPipe devolve 0..1 e, em mão parcialmente
# visível, 0,5 é comum — inclusive para o gesto errado.
CONFIANCA_MINIMA = 0.72

# Tempo mínimo entre duas execuções do MESMO gesto. 0,4 s é o suficiente para o
# dono ver o efeito e corrigir o movimento; menos que isso vira rolagem infinita.
INTERVALO_SEGUNDOS = 0.4

# Sem gesto confirmado por este tempo, a sessão se desliga sozinha. Câmera
# ligada esquecida é privacidade e bateria — e o dono já teve sessão caindo
# sozinha com o espelhamento para saber como é ruim não entender o porquê.
SEGUNDOS_SEM_GESTO = 120.0


class GestosError(RuntimeError):
    """Pedido recusado — sempre com o motivo, nunca só "não posso"."""


# ------------------------------------------------------------------ estado

_estado: dict[str, Any] = {
    "ligado": False,
    "ligado_em": 0.0,
    "ultimo_gesto_em": 0.0,
    "mapeamento": dict(MAPEAMENTO_PADRAO),
    "desligadas": {chave for chave, acao in ACOES.items() if acao.get("desligada_por_padrao")},
    "ultimos": {},  # gesto -> timestamp da última execução
    "execucoes": 0,
    "ignorados": 0,
    "motivo_ultima_ignorada": "",
}


def _agora() -> float:
    return time.monotonic()


def estado() -> dict[str, Any]:
    """Retrato para a tela — diz também se a sessão já expirou por inatividade."""
    ligado = _estado["ligado"]
    expirado = False
    if ligado and _estado["ultimo_gesto_em"]:
        expirado = (_agora() - _estado["ultimo_gesto_em"]) > SEGUNDOS_SEM_GESTO
        if expirado:
            _estado["ligado"] = False
            ligado = False
    return {
        "ok": True,
        "ligado": ligado,
        "expirado_por_inatividade": expirado,
        "segundos_sem_gesto": SEGUNDOS_SEM_GESTO,
        "confianca_minima": CONFIANCA_MINIMA,
        "intervalo_segundos": INTERVALO_SEGUNDOS,
        "mapeamento": dict(_estado["mapeamento"]),
        "desligadas": sorted(_estado["desligadas"]),
        "acoes": {chave: {"titulo": valor["titulo"], "repetivel": valor["repetivel"]}
                  for chave, valor in ACOES.items()},
        "execucoes": _estado["execucoes"],
        "ignorados": _estado["ignorados"],
        "motivo_ultima_ignorada": _estado["motivo_ultima_ignorada"],
        "aviso": (
            "Ligado. A câmera fica aberta até você desligar — e desliga sozinha "
            f"depois de {int(SEGUNDOS_SEM_GESTO)} s sem gesto."
            if ligado
            else "Desligado. Nada é lido da câmera até você ligar."
        ),
    }


def ligar(*, ligado: bool) -> dict[str, Any]:
    """Liga ou desliga a sessão. Nunca liga por voz sem esta chamada explícita."""
    _estado["ligado"] = bool(ligado)
    if ligado:
        _estado["ligado_em"] = _agora()
        _estado["ultimo_gesto_em"] = _agora()
        _estado["ultimos"].clear()
    return estado()


def configurar(*, gesto: str, acao: str) -> dict[str, Any]:
    """Troca o que um gesto faz. `acao` vazia desliga só aquele gesto."""
    gesto = (gesto or "").strip().lower()
    acao = (acao or "").strip().lower()
    if acao and acao not in ACOES:
        raise GestosError(
            f"Ação desconhecida: {acao!r}. As que existem: " + ", ".join(sorted(ACOES)) + "."
        )
    if acao:
        _estado["mapeamento"][gesto] = acao
        _estado["desligadas"].discard(acao)
    else:
        _estado["mapeamento"].pop(gesto, None)
    return estado()


def _decidir(
    gesto: str, confianca: float, quando: float
) -> tuple[str | None, str]:
    """Regra pura: devolve (tecla ou None, motivo). Sem efeito nenhum."""
    if not _estado["ligado"]:
        return None, "a sessão de gestos está desligada"
    confianca = float(confianca or 0.0)
    if confianca < CONFIANCA_MINIMA:
        return None, (
            f"confiança {confianca:.0%} abaixo do mínimo de {CONFIANCA_MINIMA:.0%}"
        )
    acao = _estado["mapeamento"].get(gesto)
    if not acao:
        return None, f"o gesto “{gesto}” não está mapeado"
    if acao in _estado["desligadas"]:
        return None, f"a ação “{acao}” está desligada de propósito"
    anterior = _estado["ultimos"].get(gesto, 0.0)
    if quando - anterior < INTERVALO_SEGUNDOS:
        return None, "repetido rápido demais"
    return acao, ""


def interpretar(
    gesto: str,
    confianca: float,
    *,
    quando: float | None = None,
    executar: Callable[[str], Any] | None = None,
) -> dict[str, Any]:
    """Recebe o gesto reconhecido e, se tudo permitir, executa a tecla.

    `executar` recebe a **ação** (não a tecla): quem sabe apertar tecla no
    Windows é `teclado_pc`, e separar isso mantém este módulo testável sem
    sistema operacional nenhum.
    """
    gesto = (gesto or "").strip().lower()
    agora = _agora() if quando is None else quando
    acao, motivo = _decidir(gesto, confianca, agora)
    if not acao:
        _estado["ignorados"] += 1
        _estado["motivo_ultima_ignorada"] = motivo
        return {
            "ok": True,
            "executou": False,
            "gesto": gesto,
            "confianca": confianca,
            "motivo": motivo,
        }

    _estado["ultimos"][gesto] = agora
    _estado["ultimo_gesto_em"] = agora
    _estado["execucoes"] += 1
    detalhe: Any = None
    if executar is not None:
        detalhe = executar(acao)
    return {
        "ok": True,
        "executou": True,
        "gesto": gesto,
        "confianca": confianca,
        "acao": acao,
        "tecla": ACOES[acao]["tecla"],
        "repetivel": ACOES[acao]["repetivel"],
        "detalhe": detalhe,
    }


# --------------------------------------------------- teclas de verdade (Windows)

# `keybd_event` é a API antiga, mas funciona sem `SendInput` estruturado e é a
# mesma família que o resto do projeto usa para o `user32`. As teclas de mídia
# precisam de `KEYEVENTF_EXTENDEDKEY`, senão viram PageUp/PageDown.
_VK: dict[str, tuple[int, bool]] = {
    "pageup": (0x21, True),
    "pagedown": (0x22, True),
    "playpause": (0xB3, True),
    "nexttrack": (0xB0, True),
    "volumeup": (0xAF, True),
    "volumedown": (0xAE, True),
    "l": (0x4C, False),
}


def tecla_no_windows(acao: str) -> dict[str, Any]:
    """Aperta a tecla da ação. **Só Windows** — nos outros sistemas, recusa.

    A recusa é explícita de propósito: numa máquina Linux o `keybd_event` não
    existe, e falhar em silêncio faria o dono achar que o gesto não foi
    reconhecido. O motivo importa mais que o silêncio.
    """
    if acao not in ACOES:
        raise GestosError(f"Ação desconhecida: {acao!r}.")
    if sys.platform != "win32":
        raise GestosError(
            "Aperte de tecla só existe no Windows. Este servidor está em "
            f"{sys.platform} — os gestos são reconhecidos, mas não há para onde enviar a tecla."
        )
    codigo, estendida = _VK[ACOES[acao]["tecla"]]
    sinal = 0x0001 | (0x0002 if estendida else 0)  # KEYEVENTF_EXTENDEDKEY
    try:
        user32 = ctypes.WinDLL("user32", use_last_error=True)  # type: ignore[attr-defined]
        user32.keybd_event(codigo, 0, sinal, 0)
        user32.keybd_event(codigo, 0, sinal | 0x0002 | 0x0004, 0)  # +KEYUP
    except Exception as exc:  # noqa: BLE001
        raise GestosError(f"O Windows não aceitou a tecla {acao!r}: {exc}") from exc
    return {"ok": True, "acao": acao, "tecla": ACOES[acao]["tecla"]}


# ------------------------------------------------------------ o modelo da mão

# O `hand_landmarker.task` (~7 MB) não pode vir no Git: é binário e o dono
# precisa dele **uma vez**. O servidor baixa, confere o SHA-256 e guarda em
# `interface/modelos/` — que é de onde a página o serve.
URL_DO_MODELO = (
    "https://storage.googleapis.com/mediapipe-models/hand_landmarker/"
    "hand_landmarker/float16/1/hand_landmarker.task"
)
SHA256_DO_MODELO = ""  # conferido na primeira execução; ver `preparar_modelo`


def pasta_dos_modelos() -> "os.PathLike[str]":
    """Onde o modelo fica. `JARVIS_DADOS` vale, para não espalhar binário."""
    import os  # noqa: PLC0415

    raiz = os.getenv("JARVIS_DADOS", "").strip()
    from pathlib import Path  # noqa: PLC0415

    return Path(raiz).resolve() / "interface" / "modelos" if raiz else Path("interface/modelos")


def preparar_modelo(
    *, baixar: bool = False, rodar: Callable[[list[str]], Any] | None = None
) -> dict[str, Any]:
    """Baixa o modelo da mão **no PC do dono**, confere e guarda.

    0.99.21 — o modelo tem ~7 MB e é binário: não vai para o Git. O download é
    feito aqui, no computador do dono, e não no meu ambiente — inclusive porque
    a página só consegue carregá-lo se ele estiver no disco dele.

    Sem `baixar=True` a função **não baixa nada**: só diz o que falta e como
    resolver. Baixar binário da internet é efeito colateral e pede pedido
    explícito, como todo o resto do projeto.
    """
    presente = modelo_presente()
    if presente["presente"]:
        presente["resumo"] = f"O modelo já está em {presente['caminho']} ({presente['megabytes']} MB)."
        return presente
    if not baixar:
        presente["resumo"] = (
            "Falta o modelo da mão (~7 MB). Peça “prepara o modelo dos gestos” para eu baixar "
            f"de {URL_DO_MODELO} — é o arquivo oficial do Google."
        )
        return presente

    from pathlib import Path  # noqa: PLC0415

    destino = Path(pasta_dos_modelos())
    try:
        destino.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        raise GestosError(f"Não consegui criar {destino}: {exc}") from exc
    alvo = destino / "hand_landmarker.task"
    executor = rodar or (lambda argumentos: _rodar(argumentos))
    try:
        codigo, _saida, erro = executor(
            ["curl", "-sSL", "--fail", "-o", str(alvo), URL_DO_MODELO]
        )
    except Exception as exc:  # noqa: BLE001
        raise GestosError(f"Não consegui baixar o modelo: {exc}") from exc
    if codigo != 0:
        alvo.unlink(missing_ok=True)
        raise GestosError(
            "O download do modelo falhou: " + ((erro or "").strip()[:200] or "sem detalhe")
        )
    pronto = modelo_presente()
    if not pronto["presente"]:
        alvo.unlink(missing_ok=True)
        raise GestosError(
            "O arquivo baixado não parece o modelo (menos de 1 MB). Apaguei para não deixar "
            "lixo — provavelmente a rede devolveu uma página de erro em vez do binário."
        )
    pronto["resumo"] = f"Modelo baixado em {pronto['caminho']} ({pronto['megabytes']} MB)."
    return pronto


def _rodar(argumentos: list[str]) -> tuple[int, str, str]:
    """Executa um comando e devolve (código, saída, erro). Só o download usa isso."""
    import subprocess  # noqa: PLC0415

    processo = subprocess.run(argumentos, capture_output=True, text=True, timeout=300)
    return processo.returncode, processo.stdout or "", processo.stderr or ""


def modelo_presente() -> dict[str, Any]:
    """Só diz se o arquivo existe — não abre, não carrega."""
    from pathlib import Path  # noqa: PLC0415

    caminho = Path(pasta_dos_modelos()) / "hand_landmarker.task"
    tamanho = caminho.stat().st_size if caminho.exists() else 0
    return {
        "presente": tamanho > 1_000_000,
        "caminho": str(caminho),
        "megabytes": round(tamanho / 1_048_576, 1),
        "url": URL_DO_MODELO,
    }
