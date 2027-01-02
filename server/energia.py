"""Energia do PC — desligar, hibernar e acordar de novo.

0.99.0 — o dono: *"tem como ligar e desligar o PC pela BIOS? se eu pedisse para o
JARVIS?"* e depois: *"a ideia é poder desligar e ligar a qualquer momento, e sim
ele está no cabo"*.

**Três coisas diferentes, e só duas são software.**

1. **Desligar** — `shutdown /s`. É software puro.
2. **Acordar** — o JARVIS roda *dentro* do PC: desligado, ele não existe. A
   ordem tem de chegar de fora, e há dois caminhos:
   - **timer de despertar** (`/s /t N` com despertar agendado, ou hibernar):
     o PC acorda sozinho no horário. Funciona **sempre**, sem roteador.
   - **Wake-on-LAN**: um "magic packet" que acorda o PC de fora, a qualquer
     hora. Exige **cabo Ethernet** (Wi-Fi praticamente nunca), `Power On By
     PCI-E` na BIOS e Fast Startup desligado — e o firmware tem de aceitar
     acordar do S5, o que **não é universal**.
3. **Pela BIOS** — não. A UEFI é firmware que roda antes do sistema: sem rede,
   sem serviço, sem porta. Não existe comando. O que dá para fazer é **ler** o
   que ela decidiu e dizer o que falta.

**Por que hibernar bate desligar** para "ligar a qualquer momento": de S4 o
Windows **arma** a placa de rede para acordar e o próprio firmware guarda o
pedido; de S5 o Windows **não arma nada** — só funciona se a BIOS fizer isso por
conta própria. Hibernar é o caminho que não depende de sorte de firmware. O custo
é o arquivo de hibernação em disco (uma fração da RAM) e a memória voltar como
estava.

Este módulo **mede** antes de prometer: sem antes saber o MAC, se o adaptador
está no cabo e se ele é capaz de acordar, dizer "ligo para você" é mentira
educada.
"""

from __future__ import annotations

import os
import re
import socket
import struct
import subprocess
import sys
from typing import Any, Callable

VERSAO = "0.105.0"

AMBIENTE = "JARVIS_HOST_PC"

# Rótulos amigáveis do estado em que o PC dorme. O número é o estado ACPI.
MODOS = {
    "hibernar": ("S4", "hibernação: grava a memória em disco e desliga de verdade"),
    "desligar": ("S5", "desligado: só acorda com Wake-on-LAN e se a BIOS aceitar"),
    "suspender": ("S3", "suspensão: memória energizada, acorda rápido e gasta um pouco"),
}


class EnergiaError(ValueError):
    """Camada desligada, sistema errado ou ação fora da lista."""


def ligado() -> bool:
    return os.getenv(AMBIENTE) == "1"


def _exigir_ligado() -> None:
    if not ligado():
        raise EnergiaError(
            "A camada do PC está desligada. Feche a janela do JARVIS e abra "
            "**iniciar-jarvis.bat** (duplo clique): ele liga a camada sozinho. "
            "Para desligar de propósito, `JARVIS_HOST_PC=0` no `.env`."
        )


def _exigir_windows(acao: str) -> None:
    if sys.platform != "win32":
        raise EnergiaError(f"{acao} só funciona no Windows — esta API está em {sys.platform}.")


# ------------------------------------------------------------------ leitura


def _rodar(argumentos: list[str], timeout: int = 30) -> tuple[int, str, str]:
    extra: dict[str, Any] = {}
    if os.name == "nt":
        extra["creationflags"] = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    try:
        concluido = subprocess.run(
            argumentos, shell=False, capture_output=True, text=True, timeout=timeout, errors="replace", **extra
        )
    except (OSError, subprocess.SubprocessError) as exc:
        return 1, "", str(exc)
    return concluido.returncode, concluido.stdout or "", concluido.stderr or ""


def _mac_de(texto: str) -> str:
    achado = re.search(r"([0-9A-Fa-f]{2}(?:[-:][0-9A-Fa-f]{2}){5})", texto or "")
    return achado.group(1).replace("-", ":").upper() if achado else ""


def rede(
    *,
    rodar: Callable[[list[str]], tuple[int, str, str]] | None = None,
) -> dict[str, Any]:
    """Mede a placa de rede: é cabo? sabe acordar? qual é o MAC?

    Sem estas três respostas, "eu ligo o PC para você" é promessa sem base. O
    Wi-Fi quase nunca acorda o PC do S5, e o MAC é o que o magic packet precisa.
    """
    executar = rodar or _rodar
    codigo, saida, erro = executar(
        [
            "powershell", "-NoProfile", "-NonInteractive", "-Command",
            "$a = Get-NetAdapter -Physical | Where-Object Status -eq 'Up'; "
            "foreach ($x in $a) { "
            "'{0}|{1}|{2}' -f $x.Name, $x.InterfaceDescription, $x.MacAddress; "
            "'WOL=' + (Get-NetAdapterPowerManagement -Name $x.Name -ErrorAction SilentlyContinue).WakeOnMagicPacket "
            "}",
        ]
    )
    if codigo != 0 and not saida.strip():
        return {
            "medido": False,
            "motivo": (erro or "O PowerShell não respondeu.").strip()[:300],
            "mac": "",
            "cabo": None,
            "acorda": None,
        }
    linhas = [linha.strip() for linha in (saida or "").splitlines() if linha.strip()]
    descricao = ""
    for linha in linhas:
        if "|" in linha:
            partes = linha.split("|")
            if len(partes) >= 3:
                descricao = partes[1]
    minusculo = descricao.lower()
    # A distinção que decide tudo: Wi-Fi e adaptador USB não acordam de S5.
    por_cabo = any(marca in minusculo for marca in ("ethernet", "gbe", "gigabit", "i219", "i211", "realtek pcie"))
    sem_fio = any(marca in minusculo for marca in ("wi-fi", "wifi", "wireless", "802.11", "wlan"))
    wol = ""
    for linha in linhas:
        if linha.lower().startswith("wol="):
            wol = linha.split("=", 1)[1].strip().lower()
    return {
        "medido": True,
        "adaptador": descricao,
        "mac": _mac_de(saida),
        "cabo": True if por_cabo and not sem_fio else (False if sem_fio else None),
        "acorda": True if wol == "true" else (False if wol == "false" else None),
        "bruto": (saida or "").strip()[:500],
    }


def capacidade_de_acordar(
    *,
    rodar: Callable[[list[str]], tuple[int, str, str]] | None = None,
) -> dict[str, Any]:
    """O veredito honesto sobre ligar o PC de fora, em uma frase por caminho.

    Devolve `timer` e `wol` separados porque eles não dependem da mesma coisa:
    o timer é do Windows e funciona em qualquer máquina; o WoL depende de cabo,
    de firmware e de a BIOS aceitar acordar do desligado.
    """
    placa = rede(rodar=rodar)
    if not placa.get("medido"):
        return {
            "timer": True,
            "timer_motivo": "Agendar o despertar é do Windows e funciona sem medir a placa.",
            "wol": None,
            "wol_motivo": f"Não deu para medir a placa: {placa.get('motivo', '')}",
            "placa": placa,
        }
    if placa.get("cabo") is False:
        wol, motivo = False, "O adaptador ativo é Wi-Fi: Wake-on-LAN por Wi-Fi quase nunca funciona."
    elif placa.get("acorda") is False:
        wol, motivo = False, "A placa está no cabo, mas a opção “Acordar com pacote mágico” está desligada."
    elif not placa.get("mac"):
        wol, motivo = None, "Achei a placa, mas não o MAC — sem ele não há magic packet."
    else:
        wol, motivo = True, (
            f"Placa no cabo com MAC {placa['mac']}. Falta confirmar na BIOS "
            "(Power On By PCI-E) e desligar o Fast Startup."
        )
    return {
        "timer": True,
        "timer_motivo": (
            "Agendar acordar no horário funciona sempre — inclusive em máquina que não "
            "acorda por rede."
        ),
        "wol": wol,
        "wol_motivo": motivo,
        "placa": placa,
    }


def fast_startup(
    *,
    rodar: Callable[[list[str]], tuple[int, str, str]] | None = None,
) -> dict[str, Any]:
    """O Fast Startup está ligado? É a causa nº 1 de "WoL não funciona".

    Com ele ligado, "desligar" na verdade hiberna o kernel — e o Windows não arma
    a placa para acordar nesse estado. Ler o registro é leitura pura.
    """
    executar = rodar or _rodar
    codigo, saida, _erro = executar(
        [
            "reg", "query",
            r"HKLM\SYSTEM\CurrentControlSet\Control\Session Manager\Power",
            "/v", "HiberbootEnabled",
        ]
    )
    texto = (saida or "").strip()
    achado = re.search(r"HiberbootEnabled\s+REG_DWORD\s+0x([0-9a-fA-F]+)", texto)
    if codigo != 0 or not achado:
        return {"medido": False, "ligado": None, "motivo": "Não consegui ler o registro."}
    ativo = int(achado.group(1), 16) == 1
    return {
        "medido": True,
        "ligado": ativo,
        "motivo": (
            "Fast Startup ligado: “desligar” hiberna o kernel e a placa não é armada para acordar."
            if ativo else "Fast Startup desligado — é o estado que o Wake-on-LAN precisa."
        ),
    }


# ------------------------------------------------------------------ ação


def desligar(
    *,
    modo: str = "hibernar",
    segundos: int = 60,
    confirmado: bool = False,
    rodar: Callable[[list[str]], tuple[int, str, str]] | None = None,
) -> dict[str, Any]:
    """Desliga (ou hiberna) com aviso e cancelamento.

    `segundos` de espera é de propósito: o dono pode ter pedido do celular e
    mudado de ideia. Sem `confirmado`, isto só devolve o plano — desligar não é
    reversível por chat, porque o chat vai junto.
    """
    _exigir_ligado()
    if modo not in MODOS:
        raise EnergiaError(f"Modo fora da lista: {modo}. Use {', '.join(MODOS)}.")
    estado, descricao = MODOS[modo]
    plano = {
        "modo": modo,
        "estado": estado,
        "efeito": descricao,
        "espera_segundos": max(0, min(int(segundos), 3600)),
        "cancelar": "`shutdown /a` (ou peça “cancela o desligamento”)",
        "acordar": (
            "De hibernação o timer de despertar funciona e o Wake-on-LAN é mais confiável."
            if modo == "hibernar" else
            "De desligado só o Wake-on-LAN acorda — e depende de a BIOS aceitar."
        ),
    }
    if not confirmado:
        plano["pode"] = True
        plano["confirmacao"] = "chame de novo com `confirmado: true`"
        return plano

    _exigir_windows("Desligar o PC")
    # `/h` hiberna; `/s` desliga. Os dois aceitam `/t` com aviso na tela.
    chave = "/h" if modo == "hibernar" else ("/r" if modo == "suspender" else "/s")
    argumentos = ["shutdown", chave, "/t", str(plano["espera_segundos"])]
    executar = rodar or _rodar
    codigo, saida, erro = executar(argumentos)
    if codigo != 0:
        return {
            **plano,
            "ok": False,
            "motivo": (erro or saida or "O Windows recusou o comando.").strip()[:300],
            "dica": (
                "Hibernação precisa estar habilitada: `powercfg /h on` (uma vez, como "
                "administrador). Sem ela, `/h` é recusado."
            ),
        }
    return {
        **plano,
        "ok": True,
        "comando": argumentos,
        "resumo": (
            f"O PC vai {modo} em {plano['espera_segundos']}s. Para cancelar: `shutdown /a` "
            "ou me peça “cancela o desligamento”."
        ),
    }


def cancelar(*, rodar: Callable[[list[str]], tuple[int, str, str]] | None = None) -> dict[str, Any]:
    """`shutdown /a` — desfaz um desligamento agendado antes de acontecer."""
    _exigir_ligado()
    _exigir_windows("Cancelar o desligamento")
    executar = rodar or _rodar
    codigo, saida, erro = executar(["shutdown", "/a"])
    texto = (saida or erro or "").strip()[:300]
    if codigo != 0:
        return {"ok": False, "motivo": texto or "Não havia desligamento agendado."}
    return {"ok": True, "resumo": "Desligamento cancelado."}


def magic_packet(mac: str) -> bytes:
    """O pacote que acorda: 6 bytes `FF` + o MAC repetido 16 vezes.

    É só isso. O que decide se o PC acorda não é o pacote — é a placa estar
    energizada e o firmware aceitar acordar do estado em que ele está.
    """
    limpo = re.sub(r"[^0-9A-Fa-f]", "", mac or "")
    if len(limpo) != 12:
        raise EnergiaError(f"MAC inválido: {mac!r}. Precisa de 12 dígitos hexadecimais.")
    dados = bytes.fromhex(limpo)
    return b"\xff" * 6 + dados * 16


def acordar(
    *,
    mac: str = "",
    broadcast: str = "255.255.255.255",
    porta: int = 9,
    rodar: Callable[[list[str]], tuple[int, str, str]] | None = None,
) -> dict[str, Any]:
    """Manda o magic packet. Não há como confirmar daqui — o PC é este.

    Devolve o que foi feito e **a verdade**: quem manda o pacote é este PC, então
    esta ação só faz sentido disparada de outro aparelho (celular, roteador) ou
    antes de dormir, para testar.
    """
    _exigir_ligado()
    alvo = mac or (rede(rodar=rodar).get("mac") or "")
    if not alvo:
        return {
            "ok": False,
            "motivo": "Não achei o MAC da placa. Sem MAC não há magic packet.",
            "o_que_fazer": "Peça `pc.energia` com `acao: \"diagnostico\"` para medir a placa.",
        }
    pacote = magic_packet(alvo)
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
            sock.sendto(pacote, (broadcast, porta))
    except OSError as exc:
        return {"ok": False, "motivo": f"A rede recusou o envio: {exc}", "mac": alvo}
    return {
        "ok": True,
        "mac": alvo,
        "destino": f"{broadcast}:{porta}",
        "bytes": len(pacote),
        "aviso": (
            "Pacote enviado **deste** PC. Se ele está ligado, isto não prova nada: o teste "
            "de verdade é mandar do celular com o PC desligado."
        ),
    }


def diagnostico(
    *,
    rodar: Callable[[list[str]], tuple[int, str, str]] | None = None,
) -> dict[str, Any]:
    """Tudo o que decide "ligar a qualquer momento", medido e explicado."""
    placa = rede(rodar=rodar)
    capacidade = capacidade_de_acordar(rodar=rodar)
    rapido = fast_startup(rodar=rodar)
    faltas: list[str] = []
    if capacidade.get("wol") is not True:
        faltas.append(str(capacidade.get("wol_motivo") or "Wake-on-LAN não confirmado."))
    if rapido.get("ligado") is True:
        faltas.append("Fast Startup ligado: desligue em Painel → Energia → Escolher o que os botões fazem.")
    if placa.get("acorda") is True and capacidade.get("wol") is True and rapido.get("ligado") is False:
        faltas = []
    timer = (
        "Hibernar em vez de desligar: o timer de despertar funciona e o WoL é mais "
        "confiável de S4. É o caminho que não depende do firmware."
    )
    return {
        "placa": placa,
        "capacidade": capacidade,
        "fast_startup": rapido,
        "timer": timer,
        "pode_ligar_de_fora": capacidade.get("wol") is True and rapido.get("ligado") is not True,
        "faltando": faltas,
        "o_que_nao_da": (
            "Mudar a BIOS pelo JARVIS: a UEFI roda antes do sistema, sem rede e sem "
            "serviço. Não existe comando — só leitura do que ela decidiu."
        ),
    }
