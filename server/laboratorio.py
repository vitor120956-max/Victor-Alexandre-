"""Laboratório de treino: medir o PC **antes** de prometer que ele aguenta.

Pedido do dono (0.96.0): *"instalar e configurar na minha máquina ... mas antes
ele verifica se o PC e os sistemas vão rodar; se não, a gente sobe um site fake
para fazer testes e ensina a montar as redes como uma empresa fictícia e com
setores"*.

A ordem dele é a certa, e é o que este módulo garante: **medida primeiro**. Um
laboratório de segurança é duas VMs (Kali + Metasploitable) rodando junto com o
Windows e o JARVIS; num PC de 4 GB isso não "roda devagar", trava a máquina
inteira e o dono conclui que o programa é ruim.

Duas coisas aqui, e a diferença importa:

1. **`avaliar()`** mede e decide entre três caminhos: VM de verdade, laboratório
   web (containers/site local) ou nenhum dos dois. Sem medida → `da: None`;
   nunca "deve funcionar".
2. **`eh_alvo_de_treino()`** separa alvo de treino de alvo de verdade. O
   Metasploitable vive na rede local; o módulo recusa qualquer endereço que não
   seja de rede privada. Hack ético sem essa cerca é só hack.

O que este módulo **não** faz: baixar ISO, criar VM ou executar ataque. Ele mede,
planeja e confere — a execução passa pelas skills, uma etapa por vez.
"""
from __future__ import annotations

import ipaddress
import platform
import shutil
import subprocess
from pathlib import Path
from typing import Any

VERSAO = "0.96.0"

# Requisito mínimo para Kali + Metasploitable + Windows + JARVIS ao mesmo tempo.
# Abaixo disso o caminho é o laboratório web — não é "menos seguro", é o que roda.
RAM_MINIMA_GB = 8.0
DISCO_MINIMO_GB = 60.0
NUCLEOS_MINIMOS = 4


def _medir_windows() -> dict[str, Any]:
    """RAM, disco e núcleos pelo próprio Windows — sem psutil obrigatório."""
    script = (
        "[Console]::OutputEncoding=[Text.Encoding]::UTF8;"
        "$c=Get-CimInstance Win32_ComputerSystem;"
        "$d=Get-CimInstance Win32_LogicalDisk -Filter \"DeviceID='C:'\";"
        "$p=Get-CimInstance Win32_Processor;"
        "Write-Output \"$([math]::Round($c.TotalPhysicalMemory/1GB,1))|"
        "$([math]::Round($d.FreeSpace/1GB,1))|$($p.NumberOfLogicalProcessors)\""
    )
    try:
        saida = subprocess.run(
            ["powershell", "-NoProfile", "-Command", script],
            capture_output=True, text=True, timeout=25,
        )
    except (OSError, subprocess.SubprocessError):
        return {}
    partes = (saida.stdout or "").strip().split("|")
    if len(partes) != 3:
        return {}
    try:
        return {
            "ram_gb": float(partes[0].replace(",", ".")),
            "disco_livre_gb": float(partes[1].replace(",", ".")),
            "nucleos": int(partes[2]),
        }
    except ValueError:
        return {}


def _tem_virtualizacao() -> bool | None:
    """`VirtualizationFirmwareEnabled` — o VT-x/SVM ligado na BIOS.

    `None` quando não deu para medir: "não sei" é diferente de "não tem", e o
    plano diz o que conferir em vez de mandar mexer na BIOS por engano.
    """
    if platform.system() != "Windows":
        return None
    script = (
        "$p=Get-CimInstance Win32_Processor;"
        "if ($p.VirtualizationFirmwareEnabled -eq $null) { Write-Output 'null' } "
        "else { Write-Output $p.VirtualizationFirmwareEnabled }"
    )
    try:
        saida = subprocess.run(
            ["powershell", "-NoProfile", "-Command", script],
            capture_output=True, text=True, timeout=20,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    texto = (saida.stdout or "").strip().lower()
    if texto == "true":
        return True
    if texto == "false":
        return False
    return None


def _hipervisor_conflitando() -> str | None:
    """Hyper-V/WSL2 seguram o VT-x e o VirtualBox cai para modo lento."""
    if platform.system() != "Windows":
        return None
    script = (
        "$f=Get-WindowsOptionalFeature -Online -FeatureName Microsoft-Hyper-V-All "
        "-ErrorAction SilentlyContinue; if ($f) { $f.State } else { 'Indisponivel' }"
    )
    try:
        saida = subprocess.run(
            ["powershell", "-NoProfile", "-Command", script],
            capture_output=True, text=True, timeout=25,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    texto = (saida.stdout or "").strip()
    return texto or None


def medir() -> dict[str, Any]:
    """O retrato da máquina. Campo que não deu para medir vem `None`, não zero."""
    base = _medir_windows()
    if not base:
        # Fora do Windows (ou PowerShell bloqueado): o que dá para ler sem ele.
        nucleos = 0
        try:
            import os  # noqa: PLC0415

            nucleos = os.cpu_count() or 0
        except Exception:  # noqa: BLE001
            nucleos = 0
        total, livre, _ = shutil.disk_usage(Path.home())
        base = {
            "ram_gb": None,
            "disco_livre_gb": round(livre / (1024**3), 1),
            "nucleos": nucleos,
        }
    base["virtualizacao"] = _tem_virtualizacao()
    base["hipervisor"] = _hipervisor_conflitando()
    base["sistema"] = f"{platform.system()} {platform.release()}"
    return base


def avaliar(maquina: dict[str, Any] | None = None) -> dict[str, Any]:
    """Diz qual laboratório cabe nesta máquina — e o que falta quando não cabe."""
    if maquina is None:
        return {
            "da": None,
            "motivo": "Sem medida da máquina: não dá para afirmar que o laboratório roda.",
            "o_que_fazer": "Rode a avaliação de novo — ela mede RAM, disco, núcleos e virtualização.",
        }

    ram = maquina.get("ram_gb")
    disco = maquina.get("disco_livre_gb")
    nucleos = maquina.get("nucleos")
    virt = maquina.get("virtualizacao")

    faltando: list[str] = []
    if ram is not None and ram < RAM_MINIMA_GB:
        faltando.append(
            f"RAM: {ram:.1f} GB de {RAM_MINIMA_GB:.0f} GB — duas VMs + Windows não cabem; "
            "o PC não fica lento, ele congela."
        )
    if disco is not None and disco < DISCO_MINIMO_GB:
        faltando.append(
            f"Disco livre: {disco:.1f} GB de {DISCO_MINIMO_GB:.0f} GB — Kali (~15 GB) + "
            "Metasploitable (~10 GB) + snapshots não cabem."
        )
    if nucleos is not None and nucleos and nucleos < NUCLEOS_MINIMOS:
        faltando.append(f"Núcleos: {nucleos} de {NUCLEOS_MINIMOS} — VM de 1 núcleo trava em atualização.")
    if virt is False:
        faltando.append(
            "Virtualização desligada na BIOS (VT-x/AMD-V): **não baixe nenhuma ISO antes de ligar**. "
            "Reinicie, entre na BIOS/UEFI (F2/Del) e ative Intel Virtualization Technology ou SVM."
        )
    if virt is None:
        faltando.append(
            "Não consegui ler se a virtualização está ligada — confira na BIOS antes de baixar."
        )

    if not faltando:
        return {
            "da": True,
            "alternativa": "vm",
            "maquina": maquina,
            "faltando": [],
            "plano": plano_vm(),
            "motivo": (
                f"{ram:.1f} GB de RAM, {disco:.1f} GB livres e {nucleos} núcleos: cabe o "
                "laboratório de verdade (Kali + Metasploitable)."
            ),
        }

    # Sem RAM/disco não é "quase": o caminho honesto é o web, que roda hoje.
    return {
        "da": False,
        "alternativa": "web",
        "maquina": maquina,
        "faltando": faltando,
        "plano": plano_web(),
        "motivo": (
            "Esta máquina não aguenta duas VMs ao mesmo tempo com o Windows. "
            "O laboratório web dá os mesmos exercícios sem travar o PC."
        ),
    }


def plano_vm() -> list[dict[str, str]]:
    """A ordem certa — e o motivo de cada passo vir antes do seguinte."""
    return [
        {
            "passo": "1. Virtualização ligada",
            "por_que": "Sem VT-x/SVM nenhuma VM roda em velocidade usável; é o erro mais comum.",
        },
        {
            "passo": "2. VirtualBox",
            "por_que": "Instalador oficial da Oracle. Se o Hyper-V estiver ligado, o VirtualBox "
                       "cai para modo lento — o Hyper-V é desligado antes.",
        },
        {
            "passo": "3. Kali Linux (VM pronta)",
            "por_que": "A imagem oficial `kali-linux-*-virtualbox-amd64.7z` já vem configurada; "
                       "instalar do zero gasta uma tarde e ensina pouco.",
        },
        {
            "passo": "4. Metasploitable 2",
            "por_que": "É o alvo. Fica em rede **isolada** (`rede interna` no VirtualBox) para "
                       "não haver caminho entre ele e a sua casa.",
        },
        {
            "passo": "5. Rede interna entre Kali e alvo",
            "por_que": "Kali e Metasploitable na mesma rede interna, sem NAT: o ataque não sai "
                       "da máquina.",
        },
        {
            "passo": "6. Primeiro exercício: reconhecimento",
            "por_que": "`nmap` no alvo é a primeira aula de verdade — e é o que a trilha de "
                       "segurança usa depois.",
        },
    ]


def plano_web() -> list[dict[str, str]]:
    """O laboratório que roda em 4 GB: uma empresa fictícia com setores."""
    return [
        {
            "passo": "1. Empresa fictícia",
            "por_que": "Um site local com setores (RH, financeiro, TI, diretoria) — cada setor "
                       "esconde uma falha clássica, na ordem da trilha.",
        },
        {
            "passo": "2. Vulnerabilidades didáticas",
            "por_que": "SQL injection no login do RH, XSS no mural, IDOR no financeiro. Cada uma "
                       "só existe na sua máquina, em `127.0.0.1`.",
        },
        {
            "passo": "3. Alvo na rede local",
            "por_que": "`eh_alvo_de_treino()` recusa qualquer endereço fora da rede privada: "
                       "não há como apontar isto para um site de verdade por engano.",
        },
        {
            "passo": "4. Mesmos exercícios",
            "por_que": "As lições são as mesmas do Metasploitable; muda só onde elas moram.",
        },
    ]


def eh_alvo_de_treino(endereco: str) -> bool:
    """Alvo de treino mora na rede privada. Fora dela, não é laboratório: é ataque."""
    texto = (endereco or "").strip()
    if not texto:
        return False
    try:
        ip = ipaddress.ip_address(texto)
    except ValueError:
        return False
    return bool(ip.is_private)


def resumo(endereco: str | None = None, maquina: dict[str, Any] | None = None) -> dict[str, Any]:
    """Tudo em um retrato: quanto a máquina aguenta e onde fica o alvo."""
    avaliacao = avaliar(maquina=maquina)
    if endereco is not None:
        avaliacao["alvo_valido"] = eh_alvo_de_treino(endereco)
        if not avaliacao["alvo_valido"]:
            avaliacao["alvo_motivo"] = (
                f"“{endereco}” não é endereço de rede privada. Alvo de treino é a sua "
                "máquina local — apontar para fora não é laboratório."
            )
    return avaliacao
