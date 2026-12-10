"""Celular — operar o Android pelo PC, inclusive com a tela morta.

O pedido: *“e se não conseguir criar um programa para o JARVIS fazer essa
depuração mesmo sem nunca ter sido ligada?”* Vale separar o que é possível do que
não é, porque prometer o impossível é o pior serviço que este projeto poderia
prestar:

- **Impossível, por desenho do Android:** ligar a Depuração USB e tocar em
  “Permitir depuração USB?” sem uma pessoa na frente da tela. O sistema exige
  consentimento local e assinatura RSA por computador. Nenhum programa no PC
  contorna isso — nem este, nem os “unlock tools” que prometem milagre.
- **Possível, e é o que este módulo faz:** tudo em volta. Achar e instalar
  `adb` + `scrcpy` com hash, medir o estado do aparelho quando a depuração já
  existe, espelhar a tela numa janela do Windows, puxar fotos e documentos sem
  perder nada, e montar o plano exato — passo a passo, com os comandos — para o
  caso em que a depuração **nunca** foi ligada.

O caminho que funciona sem depuração nenhuma é o `scrcpy --otg`: o PC se passa
por teclado e mouse USB e opera o aparelho às cegas. Este módulo entrega a
sequência de teclas, o mapa do menu e as alternativas (TalkBack, tela de teste de
bancada, TWRP quando o bootloader já está desbloqueado).

Como todo o resto do projeto: nada roda sem a variável `JARVIS_HOST_CELULAR=1`,
sem confirmação e — fora do modo dono — sem o token de host.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import socket
import subprocess
import sys
import threading
import time
import zipfile
from datetime import datetime
from pathlib import Path
from typing import Any, Callable
from urllib.request import Request, urlopen

from . import dados

AMBIENTE = "JARVIS_HOST_CELULAR"
TIMEOUT = 45
MAX_SAIDA = 4_000
MAX_ZIP = 400 * 1024 * 1024

# Fontes oficiais. O scrcpy muda de versão a cada release; o endereço do arquivo
# é resolvido na hora pela API do GitHub, e não fixado aqui.
URL_PLATFORM_TOOLS = "https://dl.google.com/android/repository/platform-tools-latest-windows.zip"
API_SCRCPY = "https://api.github.com/repos/Genymobile/scrcpy/releases/latest"
PAGINA_SCRCPY = "https://github.com/Genymobile/scrcpy/releases/latest"

# Pastas do armazenamento compartilhado que o `adb pull` pode copiar. O que não
# está aqui não é lido — nada de `/data`, nada de chave de app, nada de conta.
PASTAS_PERMITIDAS = {
    "dcim": "DCIM",
    "camera": "DCIM/Camera",
    "pictures": "Pictures",
    "download": "Download",
    "downloads": "Download",
    "documents": "Documents",
    "documentos": "Documents",
    "movies": "Movies",
    "music": "Music",
    "whatsapp": "WhatsApp",
    "telegram": "Telegram",
}

ADB_NOMES = ("adb.exe", "adb")
SCRCPY_NOMES = ("scrcpy.exe", "scrcpy")


class CelularError(RuntimeError):
    """Erro de uso do módulo, sempre em português e sempre acionável."""


def ligado() -> bool:
    return os.environ.get(AMBIENTE, "0").strip() == "1"


def _exigir_ligado() -> None:
    if not ligado():
        # 0.95.14 — o dono pediu zero trabalho manual: a saída é o arquivo de
        # duplo clique, não uma variável para digitar antes de subir a API.
        raise CelularError(
            "Operar o celular está desligado. Abra **ligar-celular.bat** (duplo clique) "
            "e depois **iniciar-jarvis.bat** — eles ligam o celular e a rede sozinhos. "
            "Se você desligou de propósito, tire o `JARVIS_HOST_CELULAR=0` do `.env`."
        )


def pasta_ferramentas() -> Path:
    return dados.raiz() / "ferramentas"


def _achar(nomes: tuple[str, ...]) -> Path | None:
    """Procura o executável no PATH e na pasta de ferramentas do projeto.

    A busca fixa cobre o layout canônico (`ferramentas/adb/adb.exe`), mas o zip do
    scrcpy extrai numa pasta com a versão no nome (`scrcpy-win64-v3.3.1/`). Por
    isso existe o passo recursivo: sem ele, ter baixado direito não bastava.
    """
    for nome in nomes:
        achado = shutil.which(nome)
        if achado:
            return Path(achado)
    base = pasta_ferramentas()
    # 0.99.30 — os caminhos fixos entram na mesma disputa que os recursivos.
    # Antes eles devolviam na hora, então `ferramentas/scrcpy/scrcpy.exe` (pasta
    # plana e antiga) vencia qualquer `scrcpy-win64-v5.0.1/` ao lado só por ser
    # encontrado primeiro — e o dono atualizava sem trocar de versão.
    fixos: list[Path] = []
    for nome in nomes:
        for raiz in (base / "platform-tools", base / "scrcpy", base):
            candidato = raiz / nome
            if candidato.is_file():
                fixos.append(candidato)
    if not base.is_dir():
        return fixos[0] if fixos else None
    for nome in nomes:
        encontrados = fixos + [caminho for caminho in base.rglob(nome) if caminho.is_file()]
        encontrados = list(dict.fromkeys(encontrados))
        if not encontrados:
            continue
        # 0.99.30 — **a versão decide**, não o alfabeto. Depois de atualizar o
        # scrcpy ficam duas pastas (`...v3.3.1` e `...v5.0.1`) e "3" vem antes de
        # "5": escolher a primeira deixaria a versão velha em uso para sempre, e
        # o dono veria a janela preta mesmo depois de atualizar.
        #
        # A versão vem **do nome da pasta**, não de executar `--version`: este
        # caminho roda em toda leitura de status, e medir por execução custaria
        # segundos por clique.
        #
        # Pasta **plana** (`ferramentas/scrcpy/scrcpy.exe`, o layout do dono)
        # vale menos que qualquer versão medida. Sem isso, o `.../scrcpy/`
        # antigo ganhava por ser mais curto e a atualização não mudava nada em
        # uso — o dono atualizava, lia "atualizado" e continuava na 3.3.1.
        encontrados.sort(
            key=lambda caminho: (
                len(caminho.parts),
                0 if _versao_pelo_nome(str(caminho)) else 1,
                tuple(-parte for parte in (_versao_pelo_nome(str(caminho)) or (0, 0, 0))),
                str(caminho),
            )
        )
        return encontrados[0]
    return None


def ferramentas() -> dict[str, Any]:
    """Onde estão `adb` e `scrcpy` — ou o que falta. Não executa nada."""
    adb = _achar(ADB_NOMES)
    scrcpy = _achar(SCRCPY_NOMES)
    faltando = [nome for nome, achado in (("adb (platform-tools)", adb), ("scrcpy", scrcpy)) if not achado]
    # 0.99.30 — a versão do scrcpy aparece na tela. Sem ela, "instalado" e
    # "instalado e funcionando no Android 16" eram a mesma frase.
    # 0.99.30 — **nunca executar o scrcpy aqui.** Esta função é chamada dezoito
    # vezes por leitura de estado (a página Máquina, o chat, cada skill do
    # celular). Um `--version` de 0,4 s aqui vira 7 s na tela — e no PC do dono
    # estourou o tempo limite da skill ("A skill excedeu o tempo limite").
    # A versão sai do NOME da pasta, que custa zero. Quem precisa da medida
    # exata (o `preparar` e o aviso do `espelhar`) mede de propósito, uma vez.
    versao = versao_do_scrcpy(str(scrcpy), medir=False) if scrcpy else None
    velho = bool(versao) and versao < _SCRCPY_MINIMO_ANDROID_16
    return {
        "ligado": ligado(),
        "variavel": AMBIENTE,
        "pasta": str(pasta_ferramentas()),
        "adb": str(adb) if adb else "",
        "scrcpy": str(scrcpy) if scrcpy else "",
        "versao_scrcpy": ".".join(map(str, versao)) if versao else "",
        "scrcpy_suporta_android_16": (not velho) if versao else None,
        "completo": not faltando,
        "faltando": faltando,
        "nota": (
            (f"Scrcpy {'.'.join(map(str, versao))} é antigo para o Android 16: "
             "a janela abre preta. Peça `celular.preparar` — baixa só o scrcpy.")
            if velho else
            "As duas ferramentas estão instaladas." if not faltando
            else "Peça `celular.preparar` para baixar e conferir as duas ferramentas."
        ),
    }


def _rodar(argumentos: list[str], timeout: int = TIMEOUT) -> tuple[int, str, str]:
    # No Windows, sem isto cada chamada do adb abre e fecha uma janela preta por
    # cima da interface. CREATE_NO_WINDOW só existe lá.
    extra: dict[str, Any] = {}
    if os.name == "nt":
        extra["creationflags"] = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    try:
        concluido = subprocess.run(
            argumentos,
            shell=False,
            capture_output=True,
            text=True,
            timeout=timeout,
            errors="replace",
            **extra,
        )
    except FileNotFoundError as exc:
        raise CelularError(f"O executável “{argumentos[0]}” não está instalado.") from exc
    except subprocess.TimeoutExpired as exc:
        raise CelularError(
            f"“{' '.join(argumentos)}” passou de {timeout}s e foi interrompido. "
            "Na primeira vez o adb sobe um serviço próprio e o antivírus costuma "
            "escaneá-lo; tente de novo. Se repetir, libere o adb no antivírus."
        ) from exc
    except OSError as exc:
        raise CelularError(f"O sistema recusou rodar “{argumentos[0]}”: {exc}") from exc
    return concluido.returncode, concluido.stdout or "", concluido.stderr or ""


def _cortar(texto: str, limite: int = MAX_SAIDA) -> str:
    limpo = (texto or "").strip()
    return limpo if len(limpo) <= limite else limpo[:limite] + "\n… (saída cortada)"


def parsear_dispositivos(saida: str) -> list[dict[str, str]]:
    """Lê a tabela do `adb devices -l` — uma linha por aparelho conectado."""
    aparelhos: list[dict[str, str]] = []
    for linha in (saida or "").splitlines():
        linha = linha.strip()
        if not linha or linha.startswith("List of devices") or linha.startswith("*"):
            continue
        partes = linha.split()
        if len(partes) < 2:
            continue
        serial, estado = partes[0], partes[1]
        if estado not in {"device", "unauthorized", "offline", "recovery", "sideload", "bootloader", "no"}:
            continue
        item = {"serial": serial, "estado": estado}
        for extra in partes[2:]:
            if ":" in extra:
                chave, valor = extra.split(":", 1)
                if chave in {"model", "product", "device", "transport_id"}:
                    item[chave] = valor
        aparelhos.append(item)
    return aparelhos


# A sonda pergunta ao Windows o que está na USB e, principalmente, o InstanceId:
# é lá que está o VID/PID. Sem isso, "USB Composite Device" — nome genérico do
# driver que qualquer webcam, hub ou teclado usa — passava por celular, e o
# plano mandava a pessoa ligar a Depuração USB de um aparelho que nem estava
# conectado.
VID_SAMSUNG = "04e8"
# A sonda pergunta por USB, mas também por tudo que um celular vira no Windows:
# "Portable Devices"/WPD (MTP), modem, Android USB, e — o mais revelador — o
# dispositivo que a porta viu e o Windows não conseguiu identificar
# ("Dispositivo USB desconhecido", VID_0000). Esse último é a assinatura de
# cabo só-carga ou conector sem contato, e sem ele a resposta diria "não é o
# celular" quando na verdade o celular está lá, mudo.
#
# A sétima coluna é o **modelo** (SM-A346B, SM-G610M): o Windows publica isso em
# `DEVPKEY_Device_BusReportedDeviceDesc` e ele é a única coisa que separa um
# Galaxy de outro quando o nome do driver é o genérico "USB Composite Device".
# A consulta só é feita nos candidatos a aparelho — numa máquina de 4 GB cada
# `Get-PnpDeviceProperty` custa uma ida ao registro.
_SONDA_WINDOWS = (
    "$d = Get-PnpDevice -PresentOnly -ErrorAction SilentlyContinue | "
    "Where-Object { $_.Class -in @('USB','WPD','Portable Devices','AndroidUsbDeviceClass','Modem') "
    "-or $_.FriendlyName -match 'SAMSUNG|Android|Galaxy|ADB|MTP|SM-|esconhecid|nknown|escritor|escriptor' "
    "-or $_.InstanceId -match 'VID_04E8' }; "
    "if ($d) { $d | ForEach-Object { "
    "$m = ''; "
    "if ($_.InstanceId -match 'VID_04E8' -or $_.FriendlyName -match 'SAMSUNG|Galaxy|SM-|MTP|Android') { "
    "try { $p = Get-PnpDeviceProperty -InstanceId $_.InstanceId "
    "-KeyName 'DEVPKEY_Device_BusReportedDeviceDesc' -ErrorAction SilentlyContinue; "
    "if ($p -and $p.Data) { $m = [string]$p.Data } } catch { $m = '' } }; "
    "\"$($_.Status)`t$($_.Class)`t$($_.FriendlyName)`t$($_.InstanceId)`t$($_.Manufacturer)`t$($_.Problem)`t$m\" } }"
)

# Nome que só existe em aparelho, não em driver genérico.
# Nomes de aparelho em pt-BR e en-US: o Windows desta maquina fala portugues,
# e um Galaxy bloqueado aparece como "Dispositivo MTP USB" / "Dispositivo
# portatil" - sem VID, porque o WPD do Windows nao publica o fabricante.
_RE_NOME_DE_APARELHO = re.compile(
    r"SAMSUNG|Galaxy|Android|ADB|MTP|SM-\w|Dispositivo port\w*til|Portable Device|Telefone|Phone",
    re.I,
)


def _vid(instance_id: str) -> str:
    achado = re.search(r"VID_([0-9A-Fa-f]{4})", instance_id or "")
    return achado.group(1).lower() if achado else ""


_RE_MODELO = re.compile(r"^(SM-[A-Z0-9]{2,}|GT-[A-Z0-9]{2,}|SCH-[A-Z0-9]{2,}|SAMSUNG[- ]?[A-Z0-9]+)$", re.I)


def _modelo_limpo(instance: str, modelo: str) -> str:
    """Aceita o modelo só quando é de aparelho e combina com o VID da Samsung.

    Em dispositivo de outro fabricante o mesmo campo traz o caminho interno do
    Windows (algo como `\\Device\\USBPDO-3`), que não ajuda ninguém.
    """
    modelo = (modelo or "").strip()
    if not modelo or modelo.startswith("\\"):
        return ""
    if not _RE_MODELO.match(modelo):
        return ""
    # Só vale em dispositivo com o VID da Samsung: um "SM-..." pendurado em
    # aparelho de outra marca é ruído do registro, não modelo de celular.
    if "vid_04e8" not in (instance or "").lower():
        return ""
    return modelo.upper()


def _limpar_sonda(linhas: list[str]) -> list[dict[str, str]]:
    """Lê a saída da sonda: status, classe, nome, InstanceId, fabricante e problema."""
    achados: list[dict[str, str]] = []
    for linha in linhas:
        partes = (linha or "").rstrip("\r").split("\t")
        if len(partes) < 3:
            continue
        nome = partes[2].strip()
        if not nome:
            continue
        instance = partes[3].strip() if len(partes) > 3 else ""
        fabricante = partes[4].strip() if len(partes) > 4 else ""
        problema = partes[5].strip() if len(partes) > 5 else ""
        # `DEVPKEY_Device_BusReportedDeviceDesc`: o modelo que o próprio aparelho
        # informa ("SM-A346B", "SM-G610M"). Sem ele, todo Galaxy é "USB Composite
        # Device" e não há como saber qual dos dois está na porta.
        modelo = partes[6].strip() if len(partes) > 6 else ""
        achados.append(
            {
                "status": partes[0].strip(),
                "classe": partes[1].strip(),
                "nome": nome,
                "instance": instance,
                "vid": _vid(instance),
                "fabricante": fabricante,
                "problema": "" if problema.upper() in {"CM_PROB_NONE", "NONE"} else problema,
                "modelo": _modelo_limpo(instance, modelo),
            }
        )
    vistos: set[str] = set()
    unicos: list[dict[str, str]] = []
    for item in achados:
        chave = (item["instance"] or item["nome"]).lower()
        if chave in vistos:
            continue
        vistos.add(chave)
        unicos.append(item)
    # 40 é teto de sanidade, não de exibição: a comparação entre duas checagens
    # precisa da lista inteira (o chat mostra só os primeiros).
    return unicos[:40]


def e_aparelho(item: dict[str, str]) -> bool:
    """É o celular — não um webcam, hub ou teclado usando o mesmo driver?

    Samsung é identificada pelo VID (04E8), que vem do hardware e não depende de
    nome de driver instalado. Nome com marca/modelo também vale; "USB Composite
    Device" sozinho, não.
    """
    if item.get("vid") == VID_SAMSUNG:
        return True
    # `SWD\WPDBUSENUM\...`: o barramento WPD do Windows. E assim que um Android
    # por MTP aparece - e o Windows mostra "desbloqueie o dispositivo para
    # liberar os recursos" justamente por isso.
    if str(item.get("instance") or "").upper().startswith("SWD"):
        return True
    if _RE_NOME_DE_APARELHO.search(item.get("nome") or ""):
        return True
    return "samsung" in (item.get("fabricante") or "").lower()


def windows_ve(*, rodar: Callable[[list[str]], tuple[int, str, str]] | None = None) -> dict[str, Any]:
    """O que o **Windows** vê na USB, sem passar pelo adb. Só leitura.

    É a pergunta que decide o próximo passo quando o `adb devices` volta vazio:
    - Windows vê o **celular** e ele está OK → cabo e porta estão bons; falta a
      Depuração USB (com a tela morta, o problema é o consentimento);
    - Windows vê o celular com problema (driver) → instalar o Samsung USB Driver;
    - Windows só vê dispositivo USB genérico → o celular **não** está na porta;
    - Windows não vê nada → cabo, porta ou aparelho desligado.
    """
    if os.name != "nt" or sys.platform != "win32":
        return {
            "consulta": False,
            "motivo": "A sonda de USB só existe no Windows.",
            "dispositivos": [],
            "telefones": [],
            "visivel": False,
            "com_problema": False,
        }
    executar = rodar or _rodar
    try:
        codigo, saida, erro = executar(
            ["powershell", "-NoProfile", "-NonInteractive", "-Command", _SONDA_WINDOWS]
        )
    except CelularError:
        return {
            "consulta": False,
            "motivo": "Não consegui consultar o Windows.",
            "dispositivos": [],
            "telefones": [],
            "visivel": False,
            "com_problema": False,
        }
    if codigo != 0 and not saida.strip():
        return {
            "consulta": False,
            "motivo": _cortar(erro or "O PowerShell não respondeu."),
            "dispositivos": [],
            "telefones": [],
            "visivel": False,
            "com_problema": False,
        }
    achados = _limpar_sonda(saida.splitlines())
    telefones = [item for item in achados if e_aparelho(item)]
    com_problema = [item for item in telefones if item["status"] and item["status"].upper() != "OK"]
    desconhecidos = [item for item in achados if item not in telefones and e_desconhecido(item)]
    genericos = [item for item in achados if item not in telefones and item not in desconhecidos]
    resultado = {
        "consulta": True,
        "dispositivos": achados,
        "telefones": telefones,
        "genericos": genericos,
        "desconhecidos": desconhecidos,
        "visivel": bool(telefones),
        "com_problema": bool(com_problema),
    }
    resultado["resumo"] = _resumo_da_sonda(resultado)
    return resultado


def sem_driver_samsung(telefones: list[dict[str, str]]) -> bool:
    """Aparelho da Samsung reconhecido pelo VID, mas com nome/driver genérico.

    Quando o driver da Samsung não está instalado, o Windows chama o aparelho de
    "USB Composite Device" ou "MTP" — mesmo com a Depuração USB ligada, o adb não
    enxerga esse aparelho. Instalar o driver é o passo que destrava.
    """
    for item in telefones:
        nome = (item.get("nome") or "").lower()
        if item.get("vid") == VID_SAMSUNG and "samsung" not in nome:
            return True
    return False


# "Dispositivo USB desconhecido (falha na solicitação do descritor do
# dispositivo)" / "Unknown USB Device (Device Descriptor Request Failed)".
_RE_DESCONHECIDO = re.compile(r"esconhecid|unknown|escritor|escriptor", re.I)


def e_desconhecido(item: dict[str, str]) -> bool:
    """A porta viu alguma coisa, mas o Windows não conseguiu perguntar o quê.

    Esse item (VID_0000, sem nome de verdade) aparece quando o PC energiza o
    aparelho e a conversa USB não acontece: cabo só de carga, conector com
    poeira/oxidação ou porta fraca. Não é falta de driver nem de Depuração USB —
    e é um diagnóstico diferente de "a porta está vazia".
    """
    return bool(_RE_DESCONHECIDO.search(item.get("nome") or ""))


def _arquivo_da_sonda() -> Path:
    """Onde fica a última lista de USB — na pasta de dados, não no repositório."""
    return dados.raiz() / "celular" / "usb-ultima.json"


def _chave(item: dict[str, str]) -> str:
    return (item.get("instance") or item.get("nome") or "").strip().lower()


def _ler_ultima_sonda() -> dict[str, Any] | None:
    try:
        anterior = json.loads(_arquivo_da_sonda().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return anterior if isinstance(anterior, dict) else None


def _guardar_ultima_sonda(dispositivos: list[dict[str, str]]) -> None:
    arquivo = _arquivo_da_sonda()
    arquivo.parent.mkdir(parents=True, exist_ok=True)
    arquivo.write_text(
        json.dumps(
            {"quando": datetime.now().isoformat(timespec="seconds"), "dispositivos": dispositivos},
            ensure_ascii=False,
            indent=1,
        ),
        encoding="utf-8",
    )


def _hora_curta(quando: str) -> str:
    try:
        return datetime.fromisoformat(str(quando)).strftime("%H:%M")
    except (TypeError, ValueError):
        return "?"


def _nomes(itens: list[dict[str, str]], limite: int = 2) -> str:
    return ", ".join(_descrever(item) for item in itens[:limite]) + (
        f" e mais {len(itens) - limite}" if len(itens) > limite else ""
    )


def comparar_com_ultima(sonda: dict[str, Any]) -> dict[str, Any]:
    """O teste conectar/desconectar, feito pelo JARVIS em vez de pela pessoa.

    A sonda de agora é comparada com a da checagem anterior (guardada em
    `storage/celular/usb-ultima.json`) e a lista atual substitui a antiga. Assim
    "nada mudou" deixa de ser uma conclusão que a pessoa tira de olho: é uma
    comparação de máquina — e ela vale para qualquer dispositivo, não só Samsung.
    """
    atual = sonda.get("dispositivos") or []
    anterior = _ler_ultima_sonda()
    _guardar_ultima_sonda(atual)
    if anterior is None:
        return {
            "primeira": True,
            "mudou": False,
            "novos": [],
            "saidos": [],
            "quando": "",
            "frase": "Guardei esta lista: na próxima checagem eu comparo sozinho e digo o que mudou.",
        }
    antes = {_chave(item): item for item in anterior.get("dispositivos") or [] if isinstance(item, dict)}
    agora = {_chave(item): item for item in atual}
    novos = [item for chave, item in agora.items() if chave not in antes]
    saidos = [item for chave, item in antes.items() if chave not in agora]
    quando = str(anterior.get("quando") or "")
    hora = _hora_curta(quando)
    if not novos and not saidos:
        frase = (
            f"Comparando com a checagem das {hora}: a lista está idêntica — a porta USB "
            "não viu nada novo entre uma vez e outra."
        )
    else:
        partes = []
        if novos:
            partes.append(f"entrou {_nomes(novos)}")
        if saidos:
            partes.append(f"saiu {_nomes(saidos)}")
        frase = f"Comparando com a checagem das {hora}: " + "; ".join(partes) + "."
        if any(e_desconhecido(item) for item in novos):
            frase += (
                " A porta viu algo, mas o Windows não identificou o que era: isso é cabo "
                "(precisa ser de dados) ou conector, não driver."
            )
        elif any(e_aparelho(item) for item in novos):
            frase += " O celular apareceu na USB agora — o próximo passo é driver/depuração."
    return {
        "primeira": False,
        "mudou": bool(novos or saidos),
        "novos": novos,
        "saidos": saidos,
        "quando": quando,
        "frase": frase,
    }


# Códigos do Windows que valem tradução; o resto sai como veio.
_PROBLEMAS = {
    "CM_PROB_FAILED_START": "driver não iniciou",
    "CM_PROB_FAILED_INSTALL": "driver não instalou",
    "CM_PROB_FAILED_POST_START": "parou logo depois de iniciar",
    "CM_PROB_DEVICE_DISABLED": "desativado",
    "CM_PROB_DRIVER_FAILED_LOAD": "driver não carregou",
}


def _traduzir_problema(codigo: str) -> str:
    return _PROBLEMAS.get((codigo or "").upper(), codigo)


def _nome_curto(item: dict[str, str], limite: int = 44) -> str:
    """Nome para caber numa linha de chat, sem cortar a parte que informa.

    No desconhecido, o que interessa é "Dispositivo USB desconhecido"; o
    "(Falha na solicitação do descritor…)" entre parênteses só ocupa espaço.
    """
    nome = (item.get("nome") or "").strip()
    if e_desconhecido(item):
        nome = (nome.split("(")[0] or nome).strip()
    return nome[:limite]


def _arquivo_de_vistos() -> Path:
    """Quem já apareceu nesta máquina — a memória que prova "a porta funciona"."""
    return dados.raiz() / "celular" / "aparelhos-vistos.json"


def _ler_vistos() -> dict[str, Any]:
    try:
        dados_lidos = json.loads(_arquivo_de_vistos().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return dados_lidos if isinstance(dados_lidos, dict) else {}


def registrar_aparelhos(telefones: list[dict[str, str]]) -> None:
    """Guarda o que apareceu, para o próximo "nada aparece" não culpar o PC.

    Quando o A34 entra e o J7 não, essa memória é o que permite dizer a verdade
    em vez de repetir o teste: **esta porta já viu um Samsung**.
    """
    if not telefones:
        return
    vistos = _ler_vistos()
    agora = datetime.now().isoformat(timespec="seconds")
    mudou = False
    for item in telefones:
        chave = f"{item.get('vid') or '?'}|{item.get('modelo') or item.get('nome') or '?'}"
        if chave in vistos and not item.get("modelo"):
            continue
        vistos[chave] = {
            "vid": item.get("vid") or "",
            "modelo": item.get("modelo") or "",
            "nome": (item.get("nome") or "")[:64],
            "quando": agora,
        }
        mudou = True
    if not mudou:
        return
    arquivo = _arquivo_de_vistos()
    arquivo.parent.mkdir(parents=True, exist_ok=True)
    arquivo.write_text(json.dumps(vistos, ensure_ascii=False, indent=1), encoding="utf-8")


def aparelhos_ja_vistos() -> list[dict[str, str]]:
    """Os aparelhos Samsung que já passaram por esta máquina, o mais recente antes."""
    itens = [
        item
        for item in _ler_vistos().values()
        if isinstance(item, dict) and item.get("vid") == VID_SAMSUNG
    ]
    itens.sort(key=lambda item: str(item.get("quando") or ""), reverse=True)
    return itens


def _frase_do_que_ja_passou() -> str:
    vistos = aparelhos_ja_vistos()
    if not vistos:
        return ""
    recente = vistos[0]
    quem = recente.get("modelo") or recente.get("nome") or "um Samsung"
    try:
        quando = datetime.fromisoformat(str(recente.get("quando"))).strftime("%d/%m %H:%M")
    except (TypeError, ValueError):
        quando = "antes"
    return (
        f"Esta porta já viu um Samsung ({quem}, em {quando}): o PC, a porta e a "
        "instalação do Windows estão provados bons. O que não aparece agora é o "
        "aparelho que você plugou — cabo de dados ou o conector dele."
    )


def _descrever(item: dict[str, str]) -> str:
    vid = ""
    if item.get("vid") and item["vid"] != "0000":
        vid = f" VID_{item['vid'].upper()}"
    modelo = f" {item['modelo']}" if item.get("modelo") else ""
    return f"{_nome_curto(item)}{modelo}{vid}"


def _resumo_da_sonda(sonda: dict[str, Any]) -> str:
    telefones = sonda.get("telefones") or []
    genericos = sonda.get("genericos") or []
    desconhecidos = sonda.get("desconhecidos") or []
    if telefones:
        nomes = ", ".join(_descrever(item) for item in telefones[:3])
        if sonda.get("com_problema"):
            return f"O Windows vê o celular, mas com problema de driver ({nomes})."
        return f"O Windows vê o celular ({nomes})."
    if desconhecidos:
        nomes = _nomes(desconhecidos)
        return (
            "A porta USB viu um dispositivo que o Windows NÃO conseguiu identificar "
            f"({nomes}). Isso é o que aparece quando o PC energiza o aparelho mas a "
            "conversa não acontece: cabo só de carga, conector com poeira/oxidação ou "
            "porta fraca — não é driver nem Depuração USB."
        )
    if genericos:
        quantos = len(genericos)
        exemplo = _descrever(genericos[0])
        return (
            f"O Windows vê {quantos} dispositivo(s) USB, mas nenhum parece ser o celular "
            f"(ex.: {exemplo}, que não é Samsung)."
        )
    return "O Windows não vê nenhum aparelho na USB."


def estado(*, rodar: Callable[[list[str]], tuple[int, str, str]] | None = None) -> dict[str, Any]:
    """Mede o que o `adb` vê. Só leitura: nenhum comando muda o aparelho."""
    info = ferramentas()
    if not info["adb"]:
        return {
            "ferramentas": info,
            "executado": False,
            "motivo": "O `adb` não está instalado. Rode `celular.preparar` primeiro.",
            "aparelhos": [],
        }
    if not ligado():
        return {
            "ferramentas": info,
            "executado": False,
            "motivo": f"{AMBIENTE} está desligado; não vou executar nada sem a variável.",
            "aparelhos": [],
        }
    executar = rodar or _rodar
    codigo, saida, erro = executar([info["adb"], "devices", "-l"])
    if codigo != 0 and "server version" in f"{saida}{erro}".lower():
        # Um adb de outra ferramenta já está na porta 5037. Derruba e sobe o nosso.
        executar([info["adb"], "kill-server"])
        codigo, saida, erro = executar([info["adb"], "devices", "-l"])
    aparelhos = parsear_dispositivos(saida)
    if codigo != 0 and not aparelhos:
        return {
            "ferramentas": info,
            "executado": True,
            "codigo": codigo,
            "motivo": _cortar(erro or saida) or f"O adb terminou com código {codigo}.",
            "aparelhos": [],
        }
    resultado = {
        "ferramentas": info,
        "executado": True,
        "codigo": codigo,
        "aparelhos": aparelhos,
        "saida": _cortar(saida),
        "situacao": situacao_de(aparelhos),
    }
    if not aparelhos:
        # Sem aparelho no adb a pergunta seguinte é sempre a mesma: o Windows vê?
        sonda = windows_ve(rodar=executar)
        if sonda.get("consulta") and sonda.get("telefones"):
            try:
                registrar_aparelhos(sonda["telefones"])
            except OSError:
                pass
        if sonda.get("consulta"):
            # O teste conectar/desconectar sai pronto daqui: comparo com a
            # checagem anterior em vez de pedir que a pessoa compare listas.
            try:
                sonda["comparacao"] = comparar_com_ultima(sonda)
            except OSError:
                sonda["comparacao"] = {}
        resultado["windows"] = sonda
    return resultado


# ------------------------------------------------------------------ rede local
#
# A pergunta que motivou isto: *"ele está no Wi-Fi de casa, não dá para acessar
# por aí?"* Não por adivinhação — por medição. O que a rede pode (e não pode) dar:
#
# - **Não substitui o cabo.** O Android não abre porta nenhuma por padrão. O
#   `adb` por rede existe em duas formas: `adb tcpip 5555`, que precisa ser
#   rodado **uma vez pelo cabo**, ou a "Depuração sem fio" do Android 11+ (com
#   código de pareamento na tela). Sem uma das duas, não há o que conectar.
# - **Dá o retrato:** se o aparelho está na rede, qual IP/MAC/nome ele tem e se
#   alguma porta está aberta (a 5555 é o jackpot; 8080/9000 aparecem quando há
#   app com servidor instalado).
# - **Derrubar o Wi-Fi não dá acesso a nada.** Quando ele volta, reconecta ao
#   roteador como antes; quem está na rede só vê tráfego, não o aparelho.
#
# Tudo aqui é leitura: um toque TCP em cada host para popular a tabela ARP, sem
# enviar pacote de dados a ninguém e sem tentar login.

PORTAS_DE_APARELHO = {
    5555: "adb sem fio",
    8022: "SSH de app (Termux)",
    8080: "servidor HTTP de app",
    8443: "servidor HTTPS de app",
    9000: "servidor de app",
    62078: "serviço de sincronização",
}

# Prefixos Samsung registrados no IEEE. Lista parcial: serve para marcar
# "provavelmente Samsung", não para provar — o nome do host diz mais.
_OUIS_SAMSUNG = frozenset(
    {
        "0012fb", "001632", "002119", "0021d1", "3423ba", "38aa3c", "503237",
        "5c0a5b", "781fdb", "78abbb", "8c7712", "8c71f8", "a02195", "b479a7",
        "c0bdd1", "c819f7", "d022be", "d857ef", "dc7144", "e8508b", "f409d8",
        "f49f54",
    }
)


def _ip_local() -> str:
    """IP desta máquina na rede — sem enviar pacote (o UDP só resolve a rota)."""
    sonda = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        sonda.connect(("8.8.8.8", 80))
        return str(sonda.getsockname()[0])
    except OSError:
        return ""
    finally:
        sonda.close()


def _prefixo(ip: str) -> str:
    partes = ip.split(".")
    return ".".join(partes[:3]) if len(partes) == 4 else ""


def _ler_arp(tabela: str) -> dict[str, str]:
    """Lê `arp -a` (Windows e Linux) e devolve {ip: mac}."""
    achados: dict[str, str] = {}
    for linha in (tabela or "").splitlines():
        mac = re.search(r"\b([0-9A-Fa-f]{2}(?:[:-][0-9A-Fa-f]{2}){5})\b", linha)
        ip = re.search(r"\b(\d{1,3}(?:\.\d{1,3}){3})\b", linha)
        if not mac or not ip:
            continue
        achados[ip.group(1)] = mac.group(1).lower().replace("-", ":")
    return achados


def _endereco_de_dispositivo(ip: str, mac: str) -> bool:
    """Broadcast, endereço de rede e multicast não são dispositivos.

    A tabela ARP guarda a linha `192.168.15.255` (broadcast) e às vezes
    `...0` da faixa — listar isso como "dispositivo que respondeu" só confunde
    quem está contando o que tem em casa.
    """
    if ip.rsplit(".", 1)[-1] in {"0", "255"}:
        return False
    if (mac or "").lower() in {"ff:ff:ff:ff:ff:ff", "00:00:00:00:00:00"}:
        return False
    return ip.split(".", 1)[0] not in {"224", "239", "255"}


def _nome_util(ip: str, nome: str) -> str:
    """`gethostbyaddr` devolve o próprio IP quando não resolve — isso não é nome."""
    nome = (nome or "").strip()
    if not nome or nome == ip or re.fullmatch(r"\d{1,3}(?:\.\d{1,3}){3}", nome):
        return ""
    return nome


def _fabricante_do_mac(mac: str) -> str:
    prefixo = (mac or "").replace(":", "")[:6].lower()
    return "prefixo Samsung" if prefixo in _OUIS_SAMSUNG else ""


def _gethostbyaddr(ip: str) -> str:
    try:
        return socket.gethostbyaddr(ip)[0]
    except (OSError, IndexError):
        return ""


def _tocar_hosts(prefixo: str, tempo: float = 0.2, limite: float = 8.0) -> None:
    """Um connect TCP em cada IP: quem existe responde ARP e entra na tabela.

    Não manda dado nenhum — a resposta não importa, só o fato de o host existir.
    """
    from concurrent.futures import ThreadPoolExecutor, wait  # noqa: PLC0415

    def tocar(numero: int) -> None:
        try:
            with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
                s.settimeout(tempo)
                s.connect_ex((f"{prefixo}.{numero}", 9))
        except OSError:
            pass

    with ThreadPoolExecutor(max_workers=64) as pool:
        futuros = [pool.submit(tocar, numero) for numero in range(1, 255)]
        wait(futuros, timeout=limite)


def _portas_abertas(hosts: list[str], tempo: float = 0.3) -> dict[str, list[int]]:
    from concurrent.futures import ThreadPoolExecutor, wait  # noqa: PLC0415

    resultado: dict[str, list[int]] = {ip: [] for ip in hosts}

    def testar(ip: str, porta: int) -> None:
        try:
            with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
                s.settimeout(tempo)
                if s.connect_ex((ip, porta)) == 0:
                    resultado[ip].append(porta)
        except OSError:
            pass

    with ThreadPoolExecutor(max_workers=64) as pool:
        futuros = [pool.submit(testar, ip, porta) for ip in hosts for porta in PORTAS_DE_APARELHO]
        wait(futuros, timeout=20.0)
    return resultado


def rede(
    *,
    rodar: Callable[[list[str]], tuple[int, str, str]] | None = None,
    tocar: Callable[[str], None] | None = None,
    ip_local: str = "",
) -> dict[str, Any]:
    """Retrato da rede local: o celular está nela? Alguma porta aberta? Só leitura."""
    if not ligado():
        return {
            "executado": False,
            "motivo": f"{AMBIENTE} está desligado, então nada foi executado.",
            "hosts": [],
        }
    meu_ip = ip_local or _ip_local()
    prefixo = _prefixo(meu_ip)
    if not prefixo:
        return {
            "executado": False,
            "motivo": "Este PC não está em rede (sem IP de rede local) — a varredura não tem o que ver.",
            "hosts": [],
        }
    executar = rodar or _rodar
    try:
        if tocar:
            tocar(prefixo)
        else:
            _tocar_hosts(prefixo)
        codigo, saida, erro = executar(["arp", "-a"])
    except (CelularError, OSError):
        return {
            "executado": False,
            "motivo": "Não consegui ler a tabela ARP do sistema (comando arp -a).",
            "hosts": [],
        }
    if codigo != 0 and not saida.strip():
        return {
            "executado": False,
            "motivo": _cortar(erro or "O comando arp não respondeu."),
            "hosts": [],
        }
    tabela = _ler_arp(saida)
    enderecos = sorted(
        (
            ip
            for ip in tabela
            if _prefixo(ip) == prefixo and ip != meu_ip and _endereco_de_dispositivo(ip, tabela[ip])
        ),
        key=lambda ip: int(ip.split(".")[-1]),
    )[:32]
    portas = _portas_abertas(enderecos) if enderecos else {}
    hosts = []
    for ip in enderecos:
        mac = tabela[ip]
        abertas = sorted(portas.get(ip) or [])
        hosts.append(
            {
                "ip": ip,
                "mac": mac,
                "nome": _nome_util(ip, _gethostbyaddr(ip)),
                "fabricante": _fabricante_do_mac(mac),
                "portas": abertas,
                "servicos": [PORTAS_DE_APARELHO.get(porta, str(porta)) for porta in abertas],
            }
        )
    return {
        "executado": True,
        "pc": meu_ip,
        "rede": f"{prefixo}.0/24",
        "hosts": hosts,
        "com_adb": [host for host in hosts if 5555 in host["portas"]],
    }


# ------------------------------------------------- o que passou (histórico)
#
# A vigia olha a USB a cada 2 segundos. Um conector com solda trincada pode
# apresentar o aparelho por menos que isso — e a janela diria "nada mudou" com
# toda a honestidade. O log de eventos do Windows guarda esses instantes: aqui a
# leitura é do canal System (não exige administrador) filtrado por PnP/USB.

_EVENTOS_WINDOWS = (
    "$desde = (Get-Date).AddMinutes(-{minutos}); "
    "try { $e = @(Get-WinEvent -FilterHashtable @{{LogName='System'; StartTime=$desde}} -ErrorAction Stop) } "
    "catch {{ $e = @() }}; "
    "$e | Where-Object {{ $_.ProviderName -match 'PnP|USB|DriverFrameworks|Hub' }} | "
    "ForEach-Object {{ \"$($_.TimeCreated.ToString('HH:mm:ss'))`t$($_.Id)`t$($_.ProviderName)`t"
    "$($_.Message -replace '`r|`n', ' ')\" }}"
)


def _linha_de_evento(linha: str) -> dict[str, str] | None:
    partes = (linha or "").rstrip("\r").split("\t")
    if len(partes) < 3:
        return None
    hora, codigo, provedor = partes[0].strip(), partes[1].strip(), partes[2].strip()
    mensagem = partes[3].strip() if len(partes) > 3 else ""
    if not hora or not provedor:
        return None
    return {
        "hora": hora,
        "codigo": codigo,
        "provedor": provedor,
        "mensagem": mensagem[:240],
    }


def _menciona_aparelho(evento: dict[str, str]) -> bool:
    texto = f"{evento.get('mensagem') or ''} {evento.get('provedor') or ''}".lower()
    return any(marca in texto for marca in ("04e8", "samsung", "galaxy", "sm-", "android"))


def eventos(*, minutos: int = 30, rodar: Callable[[list[str]], tuple[int, str, str]] | None = None) -> dict[str, Any]:
    """O que o Windows registrou na USB no período — inclusive o que durou pouco."""
    if not ligado():
        return {"executado": False, "motivo": f"{AMBIENTE} está desligado, então nada foi executado.", "eventos": []}
    if os.name != "nt" or sys.platform != "win32":
        return {"executado": False, "motivo": "O histórico de eventos do Windows só existe no Windows.", "eventos": []}
    minutos = max(1, min(int(minutos or 30), 1440))
    executar = rodar or _rodar
    try:
        codigo, saida, erro = executar(
            ["powershell", "-NoProfile", "-NonInteractive", "-Command", _EVENTOS_WINDOWS.format(minutos=minutos)]
        )
    except CelularError:
        return {"executado": False, "motivo": "Não consegui ler o histórico do Windows.", "eventos": []}
    if codigo != 0 and not saida.strip():
        return {
            "executado": False,
            "motivo": _cortar(erro or "O PowerShell não respondeu."),
            "eventos": [],
            "minutos": minutos,
        }
    lidos = [_linha_de_evento(linha) for linha in saida.splitlines()]
    lista = [evento for evento in lidos if evento]
    return {
        "executado": True,
        "minutos": minutos,
        "eventos": lista[:60],
        "total": len(lista),
        "com_aparelho": [evento for evento in lista if _menciona_aparelho(evento)][:20],
    }


def resumo_de_eventos(medido: dict[str, Any]) -> dict[str, Any]:
    """Traduz o histórico em resposta: o aparelho chegou a ser visto, mesmo rápido?"""
    if not medido.get("executado"):
        return {
            "titulo": "Não deu para ler o histórico",
            "resposta": str(medido.get("motivo") or "A leitura não rodou."),
            "proximo_passo": "A vigia (vigiar-usb-atento.bat) continua sendo o teste ao vivo; o histórico é o que fica depois.",
            "eventos": medido,
        }
    minutos = medido.get("minutos") or 30
    eventos_lidos = medido.get("eventos") or []
    com_aparelho = medido.get("com_aparelho") or []
    linhas = [f"Últimos {minutos} min no log do Windows: {medido.get('total', 0)} evento(s) de USB/PnP."]
    if eventos_lidos:
        for evento in eventos_lidos[:10]:
            linhas.append(f"• {evento['hora']} #{evento['codigo']} {evento['provedor']} — {evento['mensagem'][:140]}")
        if len(eventos_lidos) > 10:
            linhas.append(f"• … e mais {len(eventos_lidos) - 10}")
    if com_aparelho:
        titulo = "O Windows viu o aparelho — mesmo que por pouco tempo"
        resposta = "\n\n".join(
            linhas
            + [
                "Alguns eventos citam Samsung/VID_04E8/Android: o celular chegou a ser "
                "apresentado ao Windows nesta janela. Se a vigia não o mostrou, ele durou "
                "menos que o intervalo — sintoma clássico de conector com mau contato.",
            ]
        )
        proximo_passo = (
            "Rode `vigiar-usb-atento.bat` (modo evento: o Windows avisa no instante, 10 min) com o cabo "
            "plugado e mexa o conector devagar: a janela pega a piscada."
        )
    elif eventos_lidos:
        titulo = "Nenhum evento citando o celular"
        resposta = "\n\n".join(
            linhas
            + [
                "Os eventos acima são do PC (hub, controladora, driver). Nada citando "
                "Samsung, VID_04E8 ou Android: nesta janela o aparelho não foi apresentado "
                "ao Windows nenhuma vez, nem por um instante.",
            ]
        )
        proximo_passo = (
            "Isso reforça cabo ou conector: teste o mesmo cabo em outro aparelho de "
            "entrada micro-USB. Se nada aparecer lá também, o cabo é de carga."
        )
    else:
        titulo = "Nenhum evento de USB no período"
        resposta = "\n\n".join(
            linhas
            + [
                "Nem do PC: o log do Windows não registrou nada de USB nesse intervalo. "
                "Isso é normal quando a porta não teve nenhuma mudança.",
            ]
        )
        proximo_passo = (
            "Plugue o celular com a vigia aberta e confira; depois rode este histórico de "
            "novo — o que passar fica registrado mesmo com a janela fechada."
        )
    return {"titulo": titulo, "resposta": resposta, "proximo_passo": proximo_passo, "eventos": medido}


def resumo_da_rede(medido: dict[str, Any]) -> dict[str, Any]:
    """Traduz a varredura em resposta de chat — inclusive quando ela não serve."""
    if not medido.get("executado"):
        motivo = str(medido.get("motivo") or "A varredura não rodou.")
        return {
            "titulo": "Não deu para olhar a rede",
            "resposta": motivo,
            "proximo_passo": (
                "Se o celular está no Wi-Fi, nada disso muda o diagnóstico do cabo: sem "
                "Depuração USB ligada o Android não abre porta para o PC, e sem porta não "
                "existe acesso por rede."
            ),
            "rede": medido,
        }
    hosts = medido.get("hosts") or []
    com_adb = medido.get("com_adb") or []
    linhas = [f"Rede local: {medido.get('rede')} — este PC é {medido.get('pc')}."]
    if hosts:
        linhas.append(f"{len(hosts)} dispositivo(s) responderam:")
        for host in hosts[:12]:
            nome = f" {host['nome']}" if host.get("nome") else ""
            marca = f" [{host['fabricante']}]" if host.get("fabricante") else ""
            if host["portas"]:
                portas = ", ".join(f"{porta} ({servico})" for porta, servico in zip(host["portas"], host["servicos"]))
            else:
                portas = "nenhuma porta aberta"
            # O MAC entra na linha: quando o nome não diz nada ("A34", vazio), é
            # ele que permite reconhecer o aparelho.
            mac = f" · {host['mac']}" if host.get("mac") else ""
            linhas.append(f"• {host['ip']}{nome}{marca}{mac} — {portas}")
        if len(hosts) > 12:
            linhas.append(f"• … e mais {len(hosts) - 12}")
    else:
        linhas.append("Nenhum outro dispositivo respondeu na rede.")

    if com_adb:
        host = com_adb[0]
        titulo = "Tem adb por rede: dá para conectar sem cabo"
        resposta = "\n\n".join(
            linhas
            + [
                f"O aparelho em {host['ip']} tem a porta 5555 aberta — é o adb sem fio. "
                f"Com as ferramentas instaladas, `adb connect {host['ip']}:5555` conecta."
            ]
        )
        proximo_passo = (
            "Rode `celular.status` depois do connect: autorizado, o `celular.espelhar` "
            "abre a tela numa janela do PC."
        )
    elif hosts:
        titulo = "A rede não dá acesso ao celular"
        resposta = "\n\n".join(
            linhas
            + [
                "Nenhuma porta de aparelho aberta. O Android não abre nada por padrão: o adb "
                "por rede só existe depois de `adb tcpip 5555` (que se roda uma vez **pelo "
                "cabo**) ou da Depuração sem fio do Android 11+ (que pede código na tela).",
                "Ou seja: o Wi-Fi mostra que o aparelho está vivo e qual é o IP dele, mas não "
                "substitui o cabo. Derrubar o Wi-Fi para ele reconectar também não abre nada — "
                "só faz o aparelho voltar para a mesma rede.",
            ]
        )
        proximo_passo = (
            "O caminho continua sendo a linha de dados: cabo de dados, porta traseira e "
            "conector. Use `vigiar-usb-atento.bat` enquanto troca."
        )
    else:
        titulo = "Ninguém respondeu na rede"
        resposta = "\n\n".join(
            linhas
            + [
                "Nenhum vizinho respondeu: este PC pode estar em outra rede (Wi-Fi de visitante, "
                "4G, isolamento de clientes do roteador) ou o firewall bloqueia a varredura.",
            ]
        )
        proximo_passo = (
            "Confira se este PC e o celular estão no mesmo Wi-Fi de casa (mesmo nome de rede) "
            "e rode de novo."
        )
    return {
        "titulo": titulo,
        "resposta": resposta,
        "proximo_passo": proximo_passo,
        "rede": medido,
    }


def situacao_de(aparelhos: list[dict[str, str]]) -> str:
    if not aparelhos:
        return "vazio"
    # 0.95.14 — BUG: a assinatura era `list[dict[str, str]]` e o corpo fazia
    # `item["estado"]`; com uma entrada `device` e outra `offline` (o mesmo
    # aparelho conectado duas vezes pela rede) o correto é "autorizado". O que
    # existia abaixo já fazia isso — o que faltava era o plano saber o mesmo.
    if any(item["estado"] == "device" for item in aparelhos):
        return "autorizado"
    if any(item["estado"] == "unauthorized" for item in aparelhos):
        return "nao-autorizado"
    if any(item["estado"] == "recovery" for item in aparelhos):
        return "recovery"
    return "offline"


# --- o plano -----------------------------------------------------------------

def _linhas_da_usb(windows: dict[str, Any]) -> str:
    """Lista o que a sonda viu, com VID — para a pessoa julgar, não adivinhar."""
    itens = windows.get("dispositivos") or []
    if not itens:
        return ""
    linhas = []
    for item in itens[:5]:
        if e_aparelho(item):
            marca = "celular"
        elif e_desconhecido(item):
            marca = "não identificado"
        else:
            marca = "não é Samsung"
        # VID_0000 é o "não consegui perguntar": mostrar como VID daria a
        # impressão de que o Windows identificou o aparelho.
        tem_vid = bool(item.get("vid")) and item["vid"] != "0000"
        vid = f" VID_{item['vid'].upper()}" if tem_vid else " sem VID"
        status = item.get("status") or "?"
        problema = item.get("problema") or ""
        if problema and status.upper() != "OK":
            status = f"{status}: {_traduzir_problema(problema)}"
        modelo = f" {item['modelo']}" if item.get("modelo") else ""
        linhas.append(f"• {_nome_curto(item, 44)}{modelo}{vid} [{status}, {marca}]")
    if len(itens) > 5:
        linhas.append(f"• … e mais {len(itens) - 5}")
    return "\n".join(linhas)


def _linhas_dos_aparelhos(aparelhos: list[dict[str, str]]) -> list[str]:
    linhas = []
    for item in aparelhos:
        modelo = item.get("model") or item.get("produto") or ""
        detalhe = f" ({modelo})" if modelo else ""
        traduzido = {
            "device": "autorizado",
            "unauthorized": "não autorizado neste PC",
            "offline": "offline",
            "recovery": "no recovery",
            "sideload": "em sideload",
            "bootloader": "no bootloader",
        }.get(item["estado"], item["estado"])
        linhas.append(f"• {item['serial']}{detalhe}: {traduzido}")
    return linhas


def resumo(medido: dict[str, Any]) -> dict[str, Any]:
    """Traduz o que foi medido em uma resposta de chat — e o próximo passo.

    `celular.status` olhava só a pasta das ferramentas: dizia "Tudo pronto" com
    o celular desligado, sem cabo e sem depuração. Aqui a resposta parte do que
    o adb e o Windows realmente viram, e o campo `resposta` já traz a ação
    seguinte (cabo, driver, depuração ou espelhar).
    """
    info = medido.get("ferramentas") or {}
    aparelhos = medido.get("aparelhos") or []
    windows = medido.get("windows") or {}
    # `estado()` só devolve `situacao` quando chegou a rodar o adb; os caminhos de
    # recusa (sem ferramenta, trava desligada, adb quebrado) vêm com `motivo`.
    if medido.get("situacao"):
        situacao = medido["situacao"]
    elif not info.get("completo"):
        situacao = "sem-ferramentas"
    elif medido.get("executado") and medido.get("motivo"):
        situacao = "erro-adb"
    elif not medido.get("executado"):
        situacao = "desligado"
    else:
        situacao = "vazio"

    ferramentas_txt = (
        f"adb: {info.get('adb') or 'não encontrado'} · scrcpy: {info.get('scrcpy') or 'não encontrado'}"
    )
    linhas: list[str] = [ferramentas_txt]
    if aparelhos:
        linhas.append("Aparelhos no adb:\n" + "\n".join(_linhas_dos_aparelhos(aparelhos)))
    if windows and windows.get("consulta"):
        linhas.append("Windows na USB: " + str(windows.get("resumo") or "sem resposta"))
        detalhe = _linhas_da_usb(windows)
        if detalhe:
            linhas.append(detalhe)
        frase = (windows.get("comparacao") or {}).get("frase")
        if frase:
            linhas.append(str(frase))

    if situacao == "sem-ferramentas":
        acao = (
            "Faltam as ferramentas. Rode `celular.preparar` para baixar adb e scrcpy "
            "(com hash) — sem elas o JARVIS não fala com o aparelho."
        )
        titulo = "Faltam as ferramentas"
    elif situacao == "desligado":
        acao = (
            f"{AMBIENTE} está desligado, então nada foi executado. "
            "Rode `ligar-celular.bat` e reinicie a API."
        )
        titulo = "A camada do celular está desligada"
    elif situacao == "erro-adb":
        acao = (
            "O adb rodou e terminou com erro: "
            + (str(medido.get("motivo") or "sem detalhe").splitlines()[0][:240])
            + ". Se falar de versão de servidor, feche outros programas que usam adb "
            "(Android Studio, emuladores) e rode de novo."
        )
        titulo = "O adb falhou"
    elif situacao == "autorizado":
        serial = next((a["serial"] for a in aparelhos if a["estado"] == "device"), "")
        acao = (
            f"Pronto: {serial} autorizado. Próximo passo é `celular.espelhar` — a janela "
            "do scrcpy abre no PC com a tela do aparelho. Para puxar arquivo, "
            "`celular.puxar`."
        )
        titulo = "Aparelho pronto"
    elif situacao == "nao-autorizado":
        acao = (
            "A Depuração USB está ligada, mas este PC ainda não foi autorizado. Falta o "
            "toque em “Permitir depuração USB?” na tela do aparelho — nenhum programa "
            "substitui esse toque. Com a tela quebrada, `celular.plano` traz o caminho de "
            "autorizar às cegas por teclado USB."
        )
        titulo = "Depuração ligada, PC não autorizado"
    elif situacao == "recovery":
        acao = (
            "O aparelho está no recovery — é a janela boa para resgatar arquivo antes de "
            "qualquer flash: `celular.puxar` (no recovery o ADB costuma dispensar "
            "autorização)."
        )
        titulo = "Aparelho no recovery"
    elif situacao == "offline":
        # 0.95.14 — a frase antiga mandava trocar o cabo sem saber por onde o
        # aparelho está conectado. O dono viu isso num aparelho **por Wi-Fi**.
        por_rede = [a for a in aparelhos if ":" in str(a.get("serial", ""))]
        if por_rede:
            acao = (
                "O adb abriu a conexão de rede e ela caiu. Não é cabo: derrube as "
                "conexões antigas (`celular.sem-fio` acao: \"desconectar\") e descubra "
                "de novo (`acao: \"descobrir\"`)."
            )
        else:
            acao = (
                "O aparelho aparece como offline no cabo: quase sempre é o aviso "
                "“Permitir depuração USB?” esperando na tela, ou o aparelho bloqueado. "
                "Não é driver — confira a tela antes de trocar o cabo."
            )
        titulo = "Aparelho offline"
    elif windows.get("com_problema") and windows.get("telefones"):
        acao = (
            "O Windows vê o celular, mas com problema de driver — enquanto ele estiver "
            "com ⚠ no Gerenciador de Dispositivos o adb não enxerga nada. Instale o "
            "Samsung USB Driver for Mobile Phones, reconecte o cabo e rode de novo."
        )
        titulo = "Nenhum aparelho no adb: falta driver"
    elif windows.get("visivel") and sem_driver_samsung(windows.get("telefones") or []):
        quem = next((item.get("modelo") for item in windows.get("telefones") or [] if item.get("modelo")), "")
        acao = (
            "O Windows reconhece a Samsung"
            + (f" ({quem})" if quem else "")
            + " pelo VID_04E8, com nome genérico de driver. MTP (copiar arquivo à mão) "
            "funciona assim, mas o adb precisa de um driver para a interface ADB: ligue a "
            "Depuração USB e rode `status do celular`; se o adb continuar sem ver o "
            "aparelho, instale o Samsung USB Driver for Mobile Phones — é o passo que "
            "publica essa interface no Windows."
        )
        titulo = "Celular reconhecido, mas sem o driver da Samsung"
    elif windows.get("visivel"):
        sem_vid = any(not item.get("vid") for item in windows.get("telefones") or [])
        if sem_vid:
            acao = (
                "O Windows já vê o aparelho por MTP (é ele que mostra, na tela do "
                "celular, “desbloqueie o dispositivo para liberar os recursos”). Ou "
                "seja: cabo, conector e porta estão bons. O que falta é a Depuração "
                "USB, e ela se liga dentro do Android — se o toque da tela não "
                "responde (ou dá toque fantasma), o caminho é operar por mouse USB: "
                "adaptador OTG + mouse no conector do aparelho. O mouse entra pelo "
                "controlador USB do celular e não depende do digitalizador quebrado; "
                "olhando a tela, dá para destravar e chegar em Opções do desenvolvedor. "
                "Duas alternativas: `scrcpy --otg` (o PC se passa por mouse e teclado "
                "sem depuração) e o desbloqueio remoto da conta Samsung (Find My "
                "Mobile), já que o aparelho está no Wi-Fi. Depois de destravar, ligue "
                "a Depuração USB e o espelhamento completo passa a funcionar."
            )
            titulo = "O celular está na porta: falta destravar e ligar a Depuração USB"
        else:
            acao = (
                "O Windows vê o celular, mas o adb não: cabo e porta estão bons, e o que "
                "falta é ligar a Depuração USB (ou o consentimento dele). Rode "
                "`celular.plano` para o caminho sem tela."
            )
            titulo = "Nenhum aparelho no adb: falta a Depuração USB"
    elif windows.get("desconhecidos"):
        acao = (
            "A porta USB viu um dispositivo que o Windows não conseguiu identificar — é a "
            "assinatura de cabo só de carga, conector sujo/oxidado ou porta fraca: o PC "
            "manda energia e a conversa não acontece. Troque o cabo por um de dados, use a "
            "porta de trás do PC, limpe o conector do celular — e deixe `vigiar-usb-atento.bat` "
            "aberto enquanto troca: ele apita no instante em que algo entrar. Driver e "
            "Depuração USB não mudam nada enquanto isso não for resolvido."
        )
        titulo = "A porta viu algo que o Windows não identificou"
    elif windows.get("genericos"):
        comparacao = windows.get("comparacao") or {}
        passado = _frase_do_que_ja_passou()
        if comparacao and not comparacao.get("primeira") and not comparacao.get("mudou"):
            acao = (
                "A lista de USB é idêntica à da checagem anterior: nem com o cabo o Windows "
                "viu algo novo, então o aparelho não chegou a ser visto — não é driver nem "
                "Depuração USB. Teste físico, nesta ordem: cabo que transfira dados, porta "
                "de trás do PC sem hub, e o conector do celular (poeira/oxidação). Para ver "
                "o instante em que algo muda, abra `vigiar-usb-atento.bat` e deixe a janela "
                "aberta trocando de cabo. Enquanto nada novo aparecer, ligar a Depuração USB não "
                "mudaria nada."
                + (f" {_frase_do_que_ja_passou()}" if _frase_do_que_ja_passou() else "")
            )
            if passado:
                acao = f"{passado} {acao}"
            titulo = "A USB não mudou nada entre as duas checagens"
        else:
            acao = (
                "O Windows lista dispositivo(s) USB, mas nenhum é o celular (sem VID de "
                "Samsung 04E8). Pluge o cabo no celular e rode `celular.status` de novo: eu "
                "comparo com esta lista e digo exatamente o que entrou ou saiu — não precisa "
                "anotar nada no olho."
            )
            if passado:
                acao = f"{passado} {acao}"
            titulo = "O que o Windows vê não é o celular"
    elif windows.get("consulta"):
        passado = _frase_do_que_ja_passou()
        acao = (
            "O Windows não vê nada na USB: aqui é cabo, porta, bateria ou a placa USB do "
            "aparelho — antes de qualquer coisa de software. Troque o cabo, use a porta de "
            "trás do PC, segure Power por 10 s e ligue de novo. Tela bloqueada não é causa: "
            "o aparelho aparece na USB mesmo travado — o desbloqueio muda o acesso a "
            "arquivo, não a presença na porta."
        )
        if passado:
            acao = f"{passado} {acao}"
        titulo = "Nenhum aparelho no adb — e o Windows também não vê"
    else:
        acao = (
            "O adb não vê aparelho. Confira o cabo e rode `celular.plano` para o passo a "
            "passo do seu caso."
        )
        titulo = "Nenhum aparelho no adb"

    return {
        "situacao": situacao,
        "titulo": titulo,
        "aparelhos": aparelhos,
        "windows": windows,
        "ferramentas": info,
        "executado": bool(medido.get("executado")),
        "motivo": medido.get("motivo", ""),
        "proximo_passo": acao,
        "resposta": "\n\n".join([*linhas, acao]),
    }


def _passo(titulo: str, comandos: list[str], nota: str) -> dict[str, Any]:
    return {"titulo": titulo, "comandos": comandos, "nota": nota}


def _plano_sem_ferramentas(info: dict[str, Any]) -> list[dict[str, Any]]:
    return [
        _passo(
            "1. Baixar adb e scrcpy",
            ["celular.preparar"],
            "Baixa o platform-tools (Google) e o scrcpy (GitHub) para "
            f"{pasta_ferramentas()}, confere o SHA-256 de cada arquivo e não executa nada.",
        ),
        _passo(
            "2. Se preferir na mão",
            [
                f"baixar {URL_PLATFORM_TOOLS}",
                f"abrir {PAGINA_SCRCPY}",
            ],
            "Os mesmos arquivos oficiais. O scrcpy já vem com um adb próprio; o "
            "platform-tools separado evita conflito de versão.",
        ),
        _passo(
            "3. Voltar aqui",
            ["celular.status"],
            "Com as duas ferramentas no lugar, o plano passa a medir o aparelho.",
        ),
    ]


def _plano_desligado() -> list[dict[str, Any]]:
    return [
        _passo(
            "1. Ligar a permissão",
            [f"definir {AMBIENTE}=1 no .env", "reiniciar a API"],
            "Sem a variável o JARVIS não executa adb nenhum — é a mesma regra de "
            "`JARVIS_HOST_PC`, `JARVIS_HOST_INSTALAR` e `JARVIS_HOST_REDE`.",
        ),
        _passo("2. Conferir", ["celular.status"], "Deve mostrar adb e scrcpy encontrados."),
    ]


def _plano_offline(medido: dict[str, Any] | None) -> list[dict[str, Any]]:
    """Aparelho listado mas em `offline` — e a primeira pergunta é POR ONDE.

    0.95.14 — antes, `offline` caía no plano de "nenhum aparelho aparece", que
    manda trocar o cabo, testar a porta USB, tentar o modo Download e procurar
    assistência técnica. O dono viu isso num aparelho conectado **por Wi-Fi**,
    com a permissão já dada: diagnóstico certo para o problema errado, e o mais
    caro dos erros — manda a pessoa gastar dinheiro à toa.
    """
    aparelhos = (medido or {}).get("aparelhos") or []
    por_rede = [a for a in aparelhos if ":" in str(a.get("serial", ""))]
    seriais = ", ".join(str(a.get("serial")) for a in aparelhos) or "nenhum"
    if not aparelhos:
        return [
            _passo(
                "1. Antes de trocar qualquer coisa: por onde ele está conectado?",
                ["como está o sem fio", "descobre o celular de novo"],
                "`offline` significa “o adb sabe que existe, mas a sessão caiu”. Se o "
                "aparelho está por Wi-Fi, o cabo não tem nada a ver com o problema — "
                "a saída é desconectar as conexões antigas e descobrir de novo.",
            ),
            _passo(
                "2. Se for pelo cabo",
                ["conferir na tela o aviso “Permitir depuração USB?”", "tirar e recolocar o cabo"],
                "Com cabo, `offline` quase sempre é o aviso de autorização esperando na "
                "tela, ou o aparelho bloqueado. Não é driver.",
            ),
        ]
    if por_rede:
        return [
            _passo(
                "1. Isto é conexão de rede, não cabo",
                [f"conexões que o adb lista: {seriais}", "desconecta o celular do wifi", "descobre o celular de novo"],
                "O aparelho está no Wi-Fi e o adb abriu a conexão, mas ela caiu (tela "
                "apagada, economia de bateria, IP novo depois de religar o Wi-Fi). "
                "Derrubar as conexões antigas e descobrir de novo resolve na maioria "
                "das vezes — **sem cabo e sem reinstalar nada**.",
            ),
            _passo(
                "2. Se continuar offline",
                ["conferir na tela: Depuração sem fio → “Ativado”", "conferir se o Wi-Fi do celular está no mesmo roteador do PC"],
                "Rede de visitante e isolamento de clientes do roteador derrubam a "
                "conexão. O PC e o celular têm de estar na mesma rede.",
            ),
            _passo(
                "3. O caminho que sempre funciona",
                ["diga o IP e a porta que aparecem na tela, por exemplo: "
                 "\"conecta no celular em 192.168.15.22:37887\""],
                "Se o mDNS não estiver achando, o endereço está na tela do celular "
                "(Depuração sem fio → Endereço IP e porta).",
            ),
        ]
    return [
        _passo(
            "1. O cabo respondeu, mas o aparelho não autorizou a sessão",
            ["tirar e recolocar o cabo", "conferir na tela do celular o aviso “Permitir depuração USB?”"],
            "`offline` com cabo quase sempre é o aviso de autorização esperando na "
            "tela, ou o aparelho bloqueado. Não é problema de driver.",
        ),
        _passo(
            "2. Se voltar a aparecer vazio",
            ["celular.plano"],
            "Aí sim vale conferir cabo e porta — mas só depois desta medida.",
        ),
    ]


def _plano_vazio(windows: dict[str, Any] | None = None) -> list[dict[str, Any]]:
    if windows and windows.get("consulta"):
        return _plano_vazio_com_sonda(windows)
    return [
        _passo(
            "1. Testar com o cabo",
            ["trocar o cabo (de preferência o original)", "conectar na porta USB de trás do PC"],
            "`adb devices` vazio quase sempre é cabo, porta ou driver — não é o celular.",
        ),
        _passo(
            "2. Ver se o Windows vê o aparelho",
            ["Gerenciador de Dispositivos → Procurar “SAMSUNG Mobile” ou “MTP”"],
            "Se aparecer MTP, a placa inicializa e o problema é só a depuração. "
            "Se não aparecer nada, teste em outro PC antes de abrir o aparelho.",
        ),
        _passo(
            "3. Tentar o modo Download (às cegas)",
            [
                "desligar o aparelho",
                "segurar Volume − + Home + Power até vibrar",
                "apertar Volume + uma vez",
                "conferir no PC: adb devices  (no modo Download o Odin vê, o adb não)",
            ],
            "O modo Download existe sem tela e sem depuração. Ele sozinho não dá "
            "acesso a arquivo nem permite flash: o Odin recusa com *BLOCKED BY FRP "
            "LOCK* enquanto o Desbloqueio OEM não estiver ligado — e esse botão "
            "fica atrás da tela.",
        ),
        _passo(
            "4. Sem depuração nunca ligada: tela de teste",
            ["assistência técnica com display de teste (5 minutos)"],
            "Ligar uma vez `Depuração USB`, `Desativar tempo limite de autorização "
            "do adb`, `Desbloqueio OEM` e marcar “sempre permitir este computador” "
            "resolve o aparelho para sempre, mesmo que o painel seja descartado. "
            "Costuma sair mais barato que comprar o módulo.",
        ),
        _passo(
            "5. Navegar às cegas (paliativo)",
            [
                "scrcpy --otg",
                "segurar Volume + e Volume − por 3 s para ligar o TalkBack",
                "teclado USB por OTG para navegar ouvindo o foco",
            ],
            "O TalkBack fala o item focado, o que permite “ver” o menu sem ver. "
            "Funciona, mas chegar em Configurações → Sobre → Número da compilação "
            "7× sem imagem é lento e não é garantido em MIUI/One UI antigas.",
        ),
    ]


def _plano_vazio_com_sonda(windows: dict[str, Any]) -> list[dict[str, Any]]:
    """O mesmo plano, mas começando pelo que o Windows já respondeu."""
    telefones = windows.get("telefones") or []
    genericos = windows.get("genericos") or []
    nomes = "; ".join(_descrever(item) for item in telefones[:3])

    if windows.get("com_problema") and telefones:
        primeiro = _passo(
            "1. Driver, não depuração",
            [
                "Gerenciador de Dispositivos → procure o item com ⚠ amarelo",
                "instalar o Samsung USB Driver for Mobile Phones (Windows)",
                "reconectar o cabo e rodar celular.status de novo",
            ],
            f"O Windows vê o celular ({nomes}), mas com problema de driver. Enquanto "
            "o driver não estiver certo, o adb não enxerga o aparelho — e nenhum "
            "passo seguinte muda nada.",
        )
    elif telefones and sem_driver_samsung(telefones):
        primeiro = _passo(
            "1. Reconhecido pela Samsung — falta o driver",
            [
                "baixar o Samsung USB Driver for Mobile Phones (site da Samsung)",
                "instalar, reiniciar o PC se ele pedir",
                "reconectar o cabo e rodar celular.status de novo",
            ],
            f"O Windows vê um aparelho Samsung ({nomes}), mas com nome de driver "
            "genérico. MTP funciona assim; o adb precisa de um driver para a "
            "interface ADB. Ligue a Depuração USB e teste; se o adb continuar sem "
            "ver, instale o Samsung USB Driver for Mobile Phones — ele publica "
            "essa interface.",
        )
    elif telefones:
        tem_wpd = any(not item.get("vid") for item in telefones)
        primeiro = _passo(
            "1. Cabo e porta estão bons — falta destravar",
            [
                "o Windows já vê o celular (MTP): não troque cabo",
                "com o toque da tela morto, use o PC como teclado: teclado-pelo-pc.bat (scrcpy --otg, sem OTG nem mouse)",
                "no celular: notificação USB → “Carregar este dispositivo”; no PC instale o driver libusb (Zadig) se ele pedir",
                "digite o PIN com o teclado do PC e Enter; navegue com Tab/setas",
                "Configurações → Sobre o telefone → Informações do software → 7 toques em Número da versão",
                "Opções do desenvolvedor → ligar Depuração USB; depois: adb devices",
            ] if tem_wpd else [
                "o Windows já vê o celular — não troque cabo ainda",
                "ligar a Depuração USB (ver o caminho sem tela abaixo)",
                "conferir: adb devices",
            ],
            f"O Windows vê o celular ({nomes}). Ou seja: a placa e o cabo "
            "funcionam, e o adb vazio significa que a Depuração USB nunca foi "
            "ligada (ou foi desligada).",
        )
    elif windows.get("desconhecidos"):
        nomes_desc = _nomes(windows["desconhecidos"])
        primeiro = _passo(
            "1. A porta viu algo, mas não conversou",
            [
                "trocar o cabo por um que transfira dados — cabo de carga pura não serve",
                "usar a porta USB de trás do PC, direto na placa, sem hub nem extensão",
                "passar a lanterna no conector do celular: poeira e oxidação tiram o contato dos dados",
                "conferir se o celular está ligado (desligado, ele só carrega, não aparece)",
                "abrir vigiar-usb-atento.bat e trocar de cabo com a janela aberta: o Windows avisa no instante",
                "rodar celular.status com o cabo fora e de novo com ele: a comparação é automática",
            ],
            f"O Windows listou {nomes_desc}: um dispositivo que ele não conseguiu "
            "identificar. Traduzindo: o PC mandou energia, mas a conversa USB não "
            "aconteceu — a assinatura de cabo só de carga, conector sujo/oxidado ou "
            "porta fraca. Driver e Depuração USB não mudam nada enquanto isso não "
            "for resolvido.",
        )
    elif genericos:
        comparacao = windows.get("comparacao") or {}
        if comparacao and not comparacao.get("primeira") and not comparacao.get("mudou"):
            hora = _hora_curta(comparacao.get("quando", ""))
            primeiro = _passo(
                f"1. A USB está idêntica à das {hora}",
                [
                    "abrir vigiar-usb-atento.bat e deixar a janela aberta (avisa no instante)",
                    "plugar o cabo no celular e rodar celular.status",
                    "tirar o cabo do celular e rodar celular.status de novo",
                    "eu comparo as duas listas e digo exatamente o que entrou ou saiu",
                    "o que já está na lista é do PC: hub, controladora, pendrive, teclado",
                ],
                "A lista de dispositivos USB não mudou nada entre as duas checagens "
                "— nem com o cabo plugado o Windows viu algo novo. Isso descarta "
                "driver e Depuração USB: o aparelho não chegou a ser visto. O "
                "próximo teste é físico (cabo, porta, conector).",
            )
        else:
            primeiro = _passo(
                "1. O que o Windows vê não é o celular",
                [
                    "abrir vigiar-usb-atento.bat (evento do Windows: apita no instante, sem intervalo)",
                    "plugar o cabo no celular e rodar celular.status",
                    "tirar o cabo e rodar celular.status de novo — eu comparo as duas listas",
                    "se nada mudar, o aparelho não está sendo visto (cabo, porta ou conector)",
                    "se algo aparecer, o passo seguinte passa a ser driver ou Depuração USB",
                ],
                "O Windows lista dispositivo(s) USB genérico(s), sem VID de Samsung "
                "(04E8) e sem nome de aparelho. Isso NÃO prova que o celular está na "
                "porta: a comparação entre duas checagens é que prova. Enquanto o "
                "celular não aparecer, ligar a Depuração USB não muda nada.",
            )
    else:
        primeiro = _passo(
            "1. Nada aparece na USB",
            [
                "usar o MESMO cabo em outro aparelho de entrada igual (outro micro-USB): se nada aparecer, o cabo é só de carga",
                "trocar o cabo por um que transfira dados (o original da Samsung, se houver)",
                "usar a porta USB de trás do PC, sem hub — e tirar da porta os outros dispositivos (leitor de cartão, hub)",
                "se a vigia avisar 'ja entrou N vezes nesta sessao', é a porta/cabo oscilando: resolva isso antes de culpar o celular",
                "abrir vigiar-usb-atento.bat e apertar/balançar o conector devagar, olhando a janela",
                "segurar Power por 10 s e ligar de novo",
            ],
            "O Windows não vê aparelho nenhum. Aqui o problema é físico: cabo, "
            "porta, bateria ou a placa USB do aparelho — antes de qualquer coisa "
            "de software. Tela bloqueada NÃO explica: o aparelho aparece na USB "
            "mesmo travado (o desbloqueio muda o acesso a arquivo, não a presença "
            "na porta).",
        )
    # O passo 2 do plano genérico é justamente "abra o Gerenciador de Dispositivos
    # e veja se o Windows enxerga" — já respondido pela sonda, sai do caminho.
    resto = _plano_vazio()[2:]
    for indice, passo in enumerate(resto, start=2):
        passo["titulo"] = passo["titulo"].split(". ", 1)[-1]
        passo["titulo"] = f"{indice}. {passo['titulo']}"
    return [primeiro, *resto]


def _plano_nao_autorizado() -> list[dict[str, Any]]:
    return [
        _passo(
            "1. Entender o que falta",
            ["adb devices  →  unauthorized"],
            "A depuração já está ligada: falta só este computador ser autorizado. "
            "E o Android só autoriza com um toque em “Permitir” — nenhum programa "
            "no PC substitui esse toque. O resto do plano contorna a tela.",
        ),
        _passo(
            "2. Autorizar às cegas com teclado USB",
            [
                "scrcpy --otg",
                "digitar o PIN da tela de bloqueio e Enter",
                "fechar a janela",
                "scrcpy            (o popup “Permitir depuração USB?” aparece no celular)",
                "scrcpy --otg      (foco no popup: Tab, Enter, Tab, Tab, Enter)",
                "scrcpy",
            ],
            "Em alguns aparelhos o Enter é Espaço. Se o popup não aparecer, repita "
            "a sequência: o diálogo só nasce quando o adb tenta conectar.",
        ),
        _passo(
            "3. Não digitar PIN às cegas nunca mais",
            ["adb shell locksettings clear --old 1234"],
            "Troque 1234 pelo PIN atual. Depois disso o aparelho acorda sem senha, "
            "e o `scrcpy` entra direto.",
        ),
        _passo(
            "4. Fixar a autorização",
            ["Opções do desenvolvedor → Desativar tempo limite de autorização do adb"],
            "Sem isso o Android esquece este PC em 7 dias e você volta ao passo 2.",
        ),
        _passo(
            "5. Se o `--otg` não abrir no Windows",
            ["instalar o driver WinUSB/libusb pelo Zadig, apontando para o aparelho"],
            "No Linux e no macOS o `--otg` funciona direto. No Windows ele é o modo "
            "mais chato — mas é o único que não depende de depuração.",
        ),
    ]


def _plano_autorizado(nome: str) -> list[dict[str, Any]]:
    return [
        _passo(
            "1. Espelhar a tela no PC",
            [f"scrcpy -s {nome}" if nome else "celular.espelhar"],
            "A partir daqui a tela física é opcional: mouse vira toque e teclado "
            "vira digitação. `celular.espelhar` faz exatamente isso.",
        ),
        _passo(
            "2. Resgatar os arquivos antes de qualquer coisa",
            ["celular.puxar"],
            "Copia DCIM, Pictures, Download, Documents, WhatsApp e Telegram para "
            f"{dados.raiz() / 'celular'}. Nada de /data, nada de chave de aplicativo.",
        ),
        _passo(
            "3. Só então pensar em Linux",
            ["celular.espelhar → Termux (F-Droid) → proot-distro install debian"],
            "Com a tela no PC, o Termux pode ser instalado e operado normalmente; "
            "é o caminho de risco zero antes de considerar Nura/LineageOS.",
        ),
    ]


def plano(estado_atual: str = "auto", *, rodar: Callable[[list[str]], tuple[int, str, str]] | None = None) -> dict[str, Any]:
    """Monta o caminho exato para o estado medido — sem executar nada além de `adb devices`."""
    medido: dict[str, Any] | None = None
    conhecidos = {"autorizado", "nao-autorizado", "vazio", "recovery", "offline"}
    if estado_atual not in {"auto", ""}:
        if estado_atual not in conhecidos:
            raise CelularError(
                "Estado desconhecido. Use auto, autorizado, nao-autorizado, vazio, recovery ou offline."
            )
        situacao = estado_atual
    else:
        medido = estado(rodar=rodar)
        sem_ferramenta = not medido["ferramentas"]["completo"]
        desligado_ou_sem_adb = not medido["executado"]
        if sem_ferramenta:
            situacao = "sem-ferramentas"
        elif desligado_ou_sem_adb:
            situacao = "desligado"
        else:
            situacao = medido.get("situacao", "vazio")

    if situacao == "sem-ferramentas":
        passos = _plano_sem_ferramentas(medido["ferramentas"] if medido else ferramentas())
    elif situacao == "desligado":
        passos = _plano_desligado()
    elif situacao == "nao-autorizado":
        passos = _plano_nao_autorizado()
    elif situacao == "autorizado":
        nome = ""
        if medido:
            nome = next((a["serial"] for a in medido["aparelhos"] if a["estado"] == "device"), "")
        passos = _plano_autorizado(nome)
    elif situacao == "offline":
        passos = _plano_offline(medido)
    elif situacao == "recovery":
        passos = [
            _passo(
                "1. O aparelho está no recovery",
                ["adb devices  →  recovery", "adb pull /sdcard D:\\resgate\\"],
                "No recovery o ADB costuma dispensar autorização — é a janela boa "
                "para resgatar arquivo antes de qualquer flash.",
            ),
            _passo("2. Depois", ["reiniciar o aparelho", "celular.plano"], "Recalcula o estado."),
        ]
    else:
        passos = _plano_vazio((medido or {}).get("windows"))

    titulos = {
        "sem-ferramentas": "Faltam as ferramentas",
        "desligado": "A permissão está desligada",
        "vazio": "Nenhum aparelho aparece no adb",
        "nao-autorizado": "Depuração ligada, PC não autorizado",
        "autorizado": "Aparelho pronto",
        "recovery": "Aparelho no recovery",
        "offline": "Aparelho em estado offline",
    }
    linhas = [f"{titulos[situacao]}.", ""]
    for passo in passos:
        linhas.append(passo["titulo"])
        for comando in passo["comandos"]:
            linhas.append(f"    {comando}")
        linhas.append(f"    {passo['nota']}")
        linhas.append("")
    linhas.append(
        "O que nenhum programa faz: tocar em “Permitir depuração USB?”. Esse "
        "consentimento é do Android, na tela. Todo o resto acima é automatizável."
    )
    return {
        "situacao": situacao,
        "titulo": titulos[situacao],
        "passos": passos,
        "total": len(passos),
        "medido": medido,
        "resposta": "\n".join(linhas).strip(),
    }


# --- ações -------------------------------------------------------------------

# Atalhos de teclado que o Android entende por USB: o caminho para operar o
# aparelho quando o toque da tela morreu (digitalizador quebrado, toque fantasma).
ATALHOS_OTG = [
    "Tab / Shift+Tab: anda de campo em campo (Configurações vira uma lista navegável)",
    "Setas: move o foco; Enter: abre/confirma",
    "Esc: volta (equivale ao botão Voltar)",
    "Home do teclado = tela inicial; Ctrl+Home = recentes em várias versões",
    "Digite o PIN com os números do teclado e Enter: destrava sem tocar na tela",
]


def acesso() -> dict[str, Any]:
    """O mapa do acesso: o que cada caminho exige, e o que sobrou.

    A pergunta que este texto responde é a única que importa agora: *por onde se
    entra neste aparelho?* Não é retórica — sem entrada não há troca de sistema
    operacional, não há reset, não há nada. E as duas entradas normais de um
    Android estão as duas quebradas neste aparelho:

    - **toque** (digitalizador): morto, com toque fantasma;
    - **dados na USB** (pinos D+/D- do micro-USB): mortos — carrega, mas não
      enumera em nenhum ângulo, com cabos que passam dados em outro aparelho.

    Daí a conclusão que este módulo entrega sem rodeio: **trocar o sistema
    operacional também passa pela porta USB**, porque no Samsung não existe
    instalação por cartão SD — o recovery de fábrica só aceita pacote assinado
    pela Samsung. Odin/Heimdall (download mode) e TWRP são todos pela porta.

    A boa notícia, e ela é real: **uma** solda reabre tudo. Com dados na porta, o
    `scrcpy` devolve teclado e mouse pelo cabo — a tela quebrada deixa de ser
    bloqueio — e o mesmo cabo serve para o Odin. O digitalizador vira opcional.
    """
    atalho = "acesso-celular.bat"
    raiz = Path(__file__).resolve().parents[1]
    return {
        "executado": False,
        "atalho": atalho,
        "arquivo_presente": (raiz / atalho).is_file(),
        "a_pergunta": "por onde se entra neste aparelho?",
        "entradas": [
            {
                "via": "toque na tela",
                "estado": "quebrada",
                "prova": "toque fantasma: a tela acende e desenha, mas o toque dispara sozinho",
                "serve_para": "Configurações, recovery de fábrica, TWRP",
            },
            {
                "via": "dados na porta micro-USB",
                "estado": "quebrada",
                "prova": "60 s de pressão e inclinação e nada apareceu no Windows; cabos que passam dados no A34",
                "serve_para": "adb, scrcpy, MTP, Odin, Heimdall, TWRP por USB, troca de sistema",
            },
            {
                "via": "cartão microSD",
                "estado": "aberta, mas não serve para instalar sistema",
                "prova": "o leitor de cartão funciona (o Windows já o lista)",
                "serve_para": "tirar arquivos; o recovery de fábrica da Samsung só aceita OTA assinada pela Samsung, não ROM de terceiro",
            },
            {
                "via": "Wi-Fi / nuvem",
                "estado": "fechada por desenho",
                "prova": "adb sem fio exige Depuração USB já ligada, ligada por toque; flash de sistema não existe por rede",
                "serve_para": "backup que já estava configurado antes (Google Fotos, WhatsApp)",
            },
        ],
        "conclusao": (
            "Trocar o sistema operacional passa pela porta USB. Não existe instalação "
            "por cartão SD no Samsung, e o download mode (Odin) só existe pela porta. "
            "Com os dados mortos, nenhuma ROM entra — nem stock, nem LineageOS. "
            "O bloqueio é físico, e a solução também."
        ),
        "uma_solda_reabre_tudo": (
            "Consertar o conector micro-USB devolve dados. Com dados na porta, o scrcpy "
            "devolve teclado e mouse pelo cabo — a tela quebrada deixa de ser bloqueio — "
            "e o mesmo cabo serve para o Odin. O digitalizador vira opcional."
        ),
        "ordem_depois_do_conserto": [
            "ligar o celular e plugar no PC (com um cabo que já passou dados)",
            "sonda-otg.bat: tem de aparecer VID_04E8 (aí o conector voltou de verdade)",
            "teclado-pelo-pc.bat (scrcpy --otg): o mouse e o teclado do PC passam a operar o celular, mesmo com o vidro morto",
            "nas Configurações, ligar Opções do desenvolvedor → Desbloqueio OEM → Depuração USB",
            "Odin no PC + TWRP no aparelho (download mode: Volume Baixo + Home + Power, depois Volume Cima)",
            "no TWRP, sem toque: usar `adb sideload` pelo cabo para instalar a ROM",
            "LineageOS 18.1 (Android 11) tem build para o on7xelte/G610F; postmarketOS está em testing",
            "depois da ROM, celular.espelhar deixa a tela numa janela do Windows — o uso vira o de um computador pequeno",
        ],
        "o_que_isso_nao_resolve": [
            "não existe DeX neste modelo: o DeX começa no Galaxy S8 e exige USB-C com vídeo",
            "o J7 Prime não tem saída de vídeo: a Samsung confirma que MHL não é suportado, então adaptador micro-USB → HDMI não funciona",
            "se depois da solda continuar sem enumerar, o problema é o controlador USB na placa: aí é bancada, mais caro que o conector",
        ],
        "para_o_tecnico": [
            "peça: conector de carga micro-USB do Galaxy J7 Prime (SM-G610 / on7xelte), com solda em bancada",
            "diga que CARREGA mas não passa dados — não aceite teste só com carregador",
            "exija o teste com um PC: plugar, abrir o Gerenciador de Dispositivos e ver se aparece algo",
            "se aparecer algo e o driver não instalar, o conector está bom — o resto é software e é comigo",
        ],
    }


def formatar() -> dict[str, Any]:
    """Zerar o aparelho pelos BOTOES — o único caminho que sobrou.

    O digitalizador morreu (toque fantasma) e a porta micro-USB perdeu os pinos de
    dados: sai de jogo tudo o que depende de toque (Configurações) e tudo o que
    depende de USB (adb, scrcpy, MTP). Sobra o recovery de fábrica da Samsung, que
    se opera com Volume e Power.

    A armadilha que este texto existe para evitar é o **FRP**: depois do reset o
    Android exige a mesma conta Google que estava no aparelho. Com a tela sem
    toque não dá para abrir Configurações e ver *qual* conta é — então a primeira
    pergunta é essa, e a resposta "não sei" interrompe o processo.

    Nada é executado: quem aperta os botões é a mão de quem está na frente do
    aparelho. O PC só guia.
    """
    atalho = "formatar-celular.bat"
    raiz = Path(__file__).resolve().parents[1]
    return {
        "executado": False,
        "destrutivo": True,
        "atalho": atalho,
        "arquivo_presente": (raiz / atalho).is_file(),
        "a_pergunta_que_decide": (
            "Você sabe o e-mail E a senha da conta Google que está nesse celular? "
            "Se a resposta for não, NÃO zerar: o Android pede essa mesma conta depois "
            "do reset (FRP) e o aparelho para na tela de conta — nem com a tela "
            "consertada ele volta, e o que estava dentro já foi apagado."
        ),
        "checklist": [
            "bateria com pelo menos meia carga",
            "cartão microSD fora, se quiser guardar o que está nele",
            "senha da conta Google anotada ou decorada",
            "senha da conta Samsung, se havia uma no aparelho",
            "aceitar que o que está dentro não volta",
        ],
        "passos": [
            "desligar: segurar o botão de ligar por 10 segundos",
            "com o aparelho desligado, segurar JUNTOS Volume Cima + Home + Power e soltar os três no logo SAMSUNG",
            "no menu, Volume Baixo desce, Volume Cima sobe, Power confirma",
            "escolher “wipe data/factory reset” e confirmar com Power",
            "descer até “Yes -- delete all user data” e confirmar com Power",
            "escolher “Reboot system now” e confirmar com Power",
            "primeira ligação demora 5 a 15 minutos: não tirar a bateria",
            "na tela de conta, entrar com a mesma conta Google (é o FRP)",
        ],
        "teclas": {
            "volume_baixo": "desce a lista",
            "volume_cima": "sobe a lista",
            "power": "confirma o item destacado",
        },
        "se_nao_entrar": [
            "segurar Volume Cima e Home primeiro e só então o Power, mantendo os três por uns 8 segundos",
            "soltar no instante em que o logo aparece (segurar demais reinicia)",
            "se aparecer “No command” com o robô deitado: segurar Power e tocar Volume Cima uma vez",
            "se ligar normal, desligar e tentar de novo",
            "se o botão de Volume Cima estiver ruim, aí também é assistência",
        ],
        "o_que_nao_resolve": [
            "o toque da tela continua morto (digitalizador é peça)",
            "os dados da porta USB continuam mortos (segue só carregando)",
            "o aparelho continua sem receber teclado, mouse ou PC",
            "para passar das telas de boas-vindas e de conta é preciso entrada — e as três formas de entrada estão fora do ar",
        ],
        "virar_pc": (
            "Não existe neste modelo. O Samsung DeX começa no Galaxy S8 e exige USB-C "
            "com saída de vídeo; o J7 Prime é micro-USB de 2016 e nunca teve DeX. "
            "Qualquer “modo PC” em Android (Termux com área de trabalho, Sentio, "
            "Taskbar) precisa de entrada — mouse, teclado ou toque — e as três estão "
            "quebradas neste aparelho."
        ),
        "ordem_que_funciona": (
            "consertar o toque primeiro. Com a tela respondendo, o celular volta a ser "
            "útil e o reset pode ser feito em Configurações, vendo antes qual conta "
            "Google está lá."
        ),
        "depois": (
            "sem toque e sem dados na USB, zerar não devolve o aparelho ao uso: ele para "
            "nas telas de boas-vindas. O reset serve para deixar o aparelho limpo para "
            "venda, doação ou conserto — não para transformá-lo em PC."
        ),
    }


def cartao() -> dict[str, Any]:
    """As fotos saem pelo microSD quando o conector do celular morreu.

    Quando o teste de pressão não vê nada em nenhum ângulo, os pinos de dados do
    conector estão perdidos: não há driver, nem `scrcpy`, nem `adb` que resolvam.
    O caminho que não custa nada é o cartão: ele sai do aparelho, entra no leitor
    (o mesmo que o Windows já lista) e as fotos vêm para o PC.

    O limite honesto: o que estava na memória interna do celular só sai com o
    conector funcionando. Isso está escrito no texto devolvido.
    """
    atalho = "resgatar-cartao.bat"
    raiz = Path(__file__).resolve().parents[1]
    return {
        "executado": False,
        "entrada": "cartao microSD + leitor de cartao (o conector do celular nao e usado)",
        "atalho": atalho,
        "arquivo_presente": (raiz / atalho).is_file(),
        "comando": atalho,
        "passos": [
            "desligar o celular e tirar o cartao microSD (bandeja com pino de ejetar ou na lateral)",
            "encaixar o cartao no adaptador SD e por no leitor de cartao do PC",
            "duplo clique em resgatar-cartao.bat: ele acha o disco, mostra quantos arquivos e quanto espaco, e so copia depois de confirmar",
            "as fotos vao para storage\\celular\\cartao-DATA, com progresso na tela (arquivos, MB, velocidade, tempo que falta)",
            "rodar de novo nao duplica nada: arquivo com mesmo nome e mesmo tamanho e pulado",
        ],
        "so_leitura": "o cartao nao e alterado: nada e apagado, movido ou renomeado nele",
        "o_que_vem": [
            "DCIM (fotos e videos da camera, quando a camera grava no cartao)",
            "Pictures, Download, Movies, Music, Documents",
            "WhatsApp (midia), e tambem Android\\media\\com.whatsapp",
        ],
        "limite": (
            "foto que estava na memoria interna do celular, e nao no cartao, continua "
            "la: essa so sai com o conector funcionando (solda) ou por backup em nuvem "
            "que ja tenha sido feito (photos.google.com)."
        ),
        "depois": (
            "se as fotos vierem, o objetivo de recuperar as imagens esta cumprido sem "
            "conserto. Se a pessoa precisar do WhatsApp do aparelho, ainda depende do "
            "conector: o cartao tem a midia, nao o banco de mensagens."
        ),
    }


def otg(*, rodar: Callable[[list[str]], tuple[int, str, str]] | None = None) -> dict[str, Any]:
    """O PC vira teclado e mouse do celular — sem OTG, sem mouse, sem comprar nada.

    É a saída quando o toque da tela morreu: `scrcpy --otg` emula um teclado e um
    mouse USB **pelo próprio cabo**. O Android vê um teclado físico e aceita
    navegação por Tab/setas, então dá para destravar e ligar a Depuração USB sem
    encostar no vidro.

    O custo honesto: no Windows ele precisa do driver libusb (Zadig) na interface
    do aparelho, porque o driver padrão do Windows não deixa o scrcpy falar HID.
    Nada aqui executa — só mede o que existe e devolve o caminho.
    """
    info = ferramentas()
    if not ligado():
        return {
            "executado": False,
            "motivo": f"{AMBIENTE} está desligado, então nada foi executado.",
            "passos": [],
        }
    if not info["scrcpy"]:
        return {
            "executado": True,
            "disponivel": False,
            "scrcpy": "",
            "motivo": "O `scrcpy` não está instalado. Rode `celular.preparar` (baixa com hash).",
            "passos": [],
            "atalhos": ATALHOS_OTG,
        }
    caminho = Path(str(info["scrcpy"]))
    pasta = caminho.parent
    zadig = ""
    for nome in ("zadig.exe", "zadig-2.8.exe", "zadig-2.9.exe"):
        candidato = pasta / nome
        if candidato.is_file():
            zadig = str(candidato)
            break
    return {
        "executado": True,
        "disponivel": True,
        "scrcpy": str(caminho),
        "versao_pasta": pasta.name,
        "zadig": zadig,
        "comando": f'"{caminho}" --otg',
        "atalho": "teclado-pelo-pc.bat",
        "sonda": "sonda-otg.bat",
        "teste_fisico": "teste-cabo.bat",
        "teste_pressao": "vigiar-cabo.bat",
        "passos": [
            "NÃO é preciso mexer na tela do celular: quem solta o MTP é o driver do PC",
            "duplo clique em sonda-otg.bat primeiro: ele lista o driver de cada nó USB e conta o que viu (código 0 = ok, 1 = falta driver, 2 = nada na USB, 3 = a consulta ao Windows falhou)",
            "se a sonda não achar o aparelho, rode de novo e aceite o modo de espera: ela fica 30 s olhando enquanto você mexe no cabo",
            "se a sonda nunca achar nada, o Zadig não resolve (ele só lista aparelho enumerado): rode teste-cabo.bat, que separa conector do celular, porta do PC e cabo, com pausa entre as tentativas",
            "se nem o teste-cabo achar nada, rode vigiar-cabo.bat: 60 s de vigia por evento enquanto você pressiona e inclina o conector; se aparecer em algum ângulo é solda fria (dá para calçar e trabalhar), se nunca aparecer é pino quebrado",
            "se a sonda disser que falta driver, instalar o libusb com o Zadig na interface do aparelho (uma vez; o .bat e a sonda explicam o clique a clique)",
            "duplo clique em teclado-pelo-pc.bat (ele roda a sonda de novo e chama o scrcpy --otg)",
            "a partir daí o mouse e o teclado do PC controlam o celular: dá para puxar a barra de notificações arrastando do topo",
            "olhando a tela do celular, digitar o PIN com o teclado do PC e apertar Enter",
            "navegar com Tab/setas até Configurações → Sobre o telefone → Informações do software",
            "tocar 7 vezes em Número da versão (Enter 7 vezes no item)",
            "voltar e abrir Opções do desenvolvedor → ligar Depuração USB",
            "fechar a janela do scrcpy e rodar `status do celular`",
        ],
        "atalhos": ATALHOS_OTG,
        "aviso": (
            "No Windows, `ERROR: Could not find any USB device` NÃO é cabo nem celular: é "
            "driver. O driver de MTP segura o aparelho e o libusb não consegue abrir. "
            "Conserto com o Zadig: Options → List All Devices → escolher o aparelho "
            "Samsung → driver WinUSB → Replace Driver. Plano B: Google USB Driver "
            "(usb_driver_r13-windows.zip) instalado como “Android ADB Interface”, que "
            "faz adb, scrcpy e scrcpy --otg funcionarem juntos."
        ),
        "desfazer": (
            "Gerenciador de Dispositivos → clique direito no aparelho → Desinstalar "
            "dispositivo → desconectar e reconectar o cabo: o Windows reinstala o MTP."
        ),
        "depois": (
            "Com a Depuração USB ligada, `celular.espelhar` abre a tela numa janela do "
            "Windows: aí o toque fantasma deixa de importar, porque quem manda é o PC."
        ),
    }


def tela_ligada_do_celular(
    serial: str, *, rodar: Callable[[list[str]], tuple[int, str, str]] | None = None
) -> bool | None:
    """Pergunta ao Android se a tela está acesa. `None` quando não dá para saber.

    0.99.15 — serve para a vigia do espelhamento: se a tela apagou (pelo botão
    do aparelho, pela tela de bloqueio, ou pelo fantasma), a sessão sem fio cai
    em seguida e a janela do `scrcpy` morre. Saber antes permite avisar em vez de
    deixar o dono descobrir com a janela sumindo.

    `dumpsys power` é leitura e não muda nada no aparelho.
    """
    try:
        adb = _achar(ADB_NOMES) or "adb"
    except Exception:  # noqa: BLE001
        adb = "adb"
    executor = rodar or (lambda argumentos: _rodar(argumentos))
    try:
        _codigo, saida, _erro = executor([str(adb), "-s", serial, "shell", "dumpsys", "power"])
    except Exception:  # noqa: BLE001
        return None
    for linha in (saida or "").splitlines():
        limpo = linha.strip()
        # Android novo: `mWakefulness=Awake`; antigo: `mScreenOn=true`.
        if limpo.startswith("mWakefulness="):
            return limpo.split("=", 1)[1].strip().lower() == "awake"
        if limpo.startswith("mScreenOn="):
            return limpo.split("=", 1)[1].strip().lower() == "true"
    return None


def _sem_fio_serial_de_rede(serial: str) -> bool:
    """`IP:porta` é conexão de rede direta — a preferida entre as duplicatas."""
    from . import sem_fio  # noqa: PLC0415 - import tardio evita ciclo

    return sem_fio._serial_de_rede(serial)


# 0.99.18 — o serial que o **Android 11+** anuncia por mDNS não é `IP:porta`:
# é `adb-RXCW400ZV3F-NuFml5._adb-tls-connect._tcp`. A 0.99.14 só reconhecia
# `IP:porta`, então o espelhamento tratava esse aparelho como se estivesse
# **no cabo**:
#   - mandava `--stay-awake` (que só vale plugado, em TCP/IP não faz nada);
#   - e a escolha entre duplicatas ignorava a conexão de rede de verdade.
# O dono viu na tela: `scrcpy.exe -s adb-RXCW400ZV3F-NuFml5._adb-tls-connect._tcp
# --stay-awake` — janela abrindo e sem imagem.
# `adb-<serial>-<sufixo>._adb-tls-connect._tcp` — ou, em versões que já
# consomem o mDNS, só `adb-<serial>-<sufixo>`.
_CODECS_DE_VIDEO = {"h264", "h265", "av1", "vp8", "vp9"}

# Onde o som toca enquanto espelha. `celular` é o padrão: o aparelho continua
# tocando (e o Bluetooth continua valendo); `pc` traz o áudio para o computador
# e deixa o aparelho mudo — que é o padrão do próprio scrcpy, e o motivo de o
# dono ter ficado sem som dos dois lados.
_SOM_DO_ESPELHO = {"celular", "pc"}

# 0.99.30 — Android 16 só é suportado a partir do scrcpy 3.3.3/3.3.4 (a 3.3.1
# tem problema de `DisplayManager`). O A34 do dono está no Android 16 e o PC
# tinha a 3.3.1: janela preta sem nenhuma mensagem.
_SCRCPY_MINIMO_ANDROID_16 = (3, 3, 4)


def _versao_pelo_nome(caminho: str) -> tuple[int, int, int] | None:
    """Versão só pelo nome da pasta (`scrcpy-win64-v3.3.1`) — **sem executar nada**.

    Existe porque `_achar` roda em toda leitura de status, e rodar `--version`
    ali custaria segundos por clique. Instalação plana (`.../scrcpy/scrcpy.exe`)
    devolve `None`: o nome não tem versão.
    """
    from pathlib import PureWindowsPath  # noqa: PLC0415

    achado = re.search(r"v?(\d+)\.(\d+)\.(\d+)", PureWindowsPath(caminho).parent.name)
    return tuple(int(grupo) for grupo in achado.groups()) if achado else None  # type: ignore[return-value]


def medir_versao_do_scrcpy() -> tuple[int, int, int] | None:
    """Executa `--version` uma vez (com cache) e deixa pronto para leitura.

    Chamado só pelo `celular.status`, que é o que a página Máquina usa ao abrir.
    Devolver o cache quente é o que permite a tela mostrar a versão **sem**
    pagar um processo por leitura de estado.
    """
    try:
        achado = _achar(SCRCPY_NOMES)
    except Exception:  # noqa: BLE001
        return None
    return versao_do_scrcpy(str(achado)) if achado else None


# 0.99.30 — o `--version` do scrcpy custa um processo (centenas de ms no Windows,
# e o antivírus pode escanear o executável na primeira vez). Medido dentro de
# `ferramentas()` — que a tela chama dezenas de vezes — isso derrubou a skill por
# tempo limite no PC do dono. Aqui a medida é guardada por caminho **e** data de
# modificação: o mesmo arquivo só é executado uma vez, e trocar a versão invalida
# o cache sozinho porque o mtime muda.
_CACHE_VERSAO: dict[str, tuple[float, tuple[int, int, int] | None]] = {}


def _medir_uma_vez(caminho: str) -> tuple[int, int, int] | None:
    """Executa `scrcpy --version` **no máximo uma vez por arquivo**.

    Só o **sucesso** fica guardado. Guardar o fracasso era um defeito grave e
    silencioso: a primeira medição acontece justamente quando o antivírus está
    escaneando o executável recém-baixado — ela estoura o tempo, e o `None`
    ficava colado no arquivo para sempre (a data não muda). Daí em diante a tela
    não mostrava versão nenhuma, e o `espelhar` recusava **para sempre** por
    "não consegui medir", mesmo com o scrcpy são. Falha é transitória: tenta de
    novo no próximo pedido, que é o único momento em que vale pagar o processo.
    """
    try:
        marca = Path(caminho).stat().st_mtime
    except OSError:
        return None
    guardada = _CACHE_VERSAO.get(caminho)
    if guardada and guardada[0] == marca:
        return guardada[1]
    medido = _executar_version(caminho)
    if medido:
        _CACHE_VERSAO[caminho] = (marca, medido)
    return medido


def _executar_version(caminho: str) -> tuple[int, int, int] | None:
    try:
        _codigo, saida, _erro = _rodar([caminho, "--version"], timeout=15)
    except Exception:  # noqa: BLE001
        return None
    # Exige a palavra `scrcpy`: o scrcpy imprime "scrcpy 3.3.1 <https://...>",
    # e um regex solto casaria o "Version 35.0.2" de qualquer outra saída.
    achado = re.search(r"scrcpy\s+v?(\d+)\.(\d+)\.(\d+)", saida or "", re.IGNORECASE)
    return tuple(int(grupo) for grupo in achado.groups()) if achado else None  # type: ignore[return-value]


def versao_do_scrcpy(caminho: str, *, rodar: Callable[[list[str]], tuple[int, str, str]] | None = None, medir: bool = True) -> tuple[int, int, int] | None:
    """Lê a versão do `scrcpy` pela pasta (`scrcpy-win64-v3.3.1`) ou pelo `--version`.

    Serve para avisar antes: versão velha + Android 16 = janela preta sem erro
    nenhum na tela. O dono não tem como adivinhar isso.
    """
    # `PureWindowsPath` porque o caminho é do Windows: `Path` do Linux não
    # entende `\\` e devolveria o NOME DO ARQUIVO como pasta — o `test_celular`
    # roda em Linux e o `espelhar` roda em Windows, e a versão tem de ser lida
    # nos dois.
    versao = _versao_pelo_nome(caminho)
    if versao:
        return versao
    if rodar is not None:
        executor = rodar
        try:
            _codigo, saida, _erro = executor([caminho, "--version"])
        except Exception:  # noqa: BLE001
            return None
        achado = re.search(r"scrcpy\s+v?(\d+)\.(\d+)\.(\d+)", saida or "", re.IGNORECASE)
        return tuple(int(grupo) for grupo in achado.groups()) if achado else None  # type: ignore[return-value]
    if not medir:
        # Só o que já foi medido. É o modo usado por qualquer leitura de estado.
        guardada = _CACHE_VERSAO.get(caminho)
        return guardada[1] if guardada else None
    return _medir_uma_vez(caminho)


_ANDROID_VISTO: dict[str, tuple[float, str]] = {}


def _lembrar_android(serial: str, props: dict[str, str]) -> dict[str, str]:
    """Guarda o `ro.build.version.release` que já foi lido deste aparelho.

    0.99.30 — a leitura do Android é um `adb shell getprop`, e é ela que mais
    falha justamente quando a máquina está ocupada (o dono viu a página
    estourando o tempo limite). Se a resposta **dependesse** dessa leitura, uma
    falha passageira transformava "Android 16" em "não sei" e derrubava a recusa
    do scrcpy velho — foi assim que a janela preta abriu de novo depois da
    0.99.23. O que já foi medido fica lembrado por serial; `props` de agora
    sempre vence o lembrado.
    """
    achado = (props or {}).get("ro.build.version.release", "").strip()
    if not serial:
        return {}
    if achado:
        _ANDROID_VISTO[serial] = (time.time(), achado)
        return {"ro.build.version.release": achado}
    guardado = _ANDROID_VISTO.get(serial)
    return {"ro.build.version.release": guardado[1]} if guardado else {}


def _ler_propriedades_do_aparelho(
    serial: str, *, rodar: Callable[[list[str]], tuple[int, str, str]] | None = None
) -> dict[str, str]:
    """Lê `getprop` do aparelho (só leitura). Vazio quando não dá para medir."""
    try:
        adb = _achar(ADB_NOMES) or "adb"
    except Exception:  # noqa: BLE001
        return {}
    executor = rodar or (lambda argumentos: _rodar(argumentos))
    try:
        _codigo, saida, _erro = executor(
            [str(adb), "-s", serial, "shell", "getprop", "ro.build.version.release"]
        )
    except Exception:  # noqa: BLE001
        return {}
    return {"ro.build.version.release": (saida or "").strip()}


def _android_16_ou_mais(props: dict[str, str]) -> bool:
    """`ro.build.version.release` vem "16" no A34 do dono."""
    bruto = (props.get("ro.build.version.release") or "").strip()
    achado = re.match(r"(\d+)", bruto)
    return bool(achado) and int(achado.group(1)) >= 16

_RE_MDNS_ADB = re.compile(r"^adb-\S*_adb-tls-connect\._tcp$|^adb-\w+-\w+$", re.IGNORECASE)


def _serial_mdns(serial: str) -> bool:
    """`adb-XXXX._adb-tls-connect._tcp` é rede — só não é `IP:porta`."""
    return _RE_MDNS_ADB.match((serial or "").strip()) is not None


def _por_rede(serial: str) -> bool:
    """Rede de qualquer forma: `IP:porta` ou o serial anunciado por mDNS."""
    return _sem_fio_serial_de_rede(serial) or _serial_mdns(serial)


# 0.99.30 — o renderizador do PC derrubando o espelhamento.
#
# O console do dono mostrou a sequência e o culpado:
#
#   INFO: Renderer: direct3d
#   INFO: D3D11VA not available: the renderer is not Direct3D 11
#   INFO: Interop: software
#   INFO: Video decoding: software
#   ERROR: Frame update failed        (em laço, janela preta)
#
# Ele tinha acabado de atualizar — a 0.99.30 chegou, a versão está na tela — e a
# janela continuou preta. Não era versão nem Android: o scrcpy 5.x escolheu o
# renderizador **Direct3D 9**, que no PC dele não aceita o quadro decodificado.
# A correção não está no scrcpy nem no aparelho: está em pedir outro
# renderizador (`--render-driver=opengl`, o que resolve este caso no Windows) e,
# se o OpenGL também falhar, o software.
#
# O que faltava era **ouvir**: o `Popen` soltava o processo e ia embora, então
# nenhuma dessas linhas chegava ao JARVIS. Agora ele lê a saída por alguns
# segundos e, se enxergar o defeito, reabre sozinho com o próximo renderizador —
# em vez de deixar o dono com uma janela preta e uma mensagem dizendo que deu
# tudo certo.
_RENDERIZADORES: tuple[str, ...] = ("opengl", "software")
# 0.100.0 — o atraso da imagem.
#
# O dono: "o celular responde rápido mas o PC demora para mostrar a imagem".
# A imagem apareceu (0.99.30); o que sobra é o atraso — e ele tem causa medida,
# não é mistério. O console do PC dele diz:
#
#   INFO: D3D11VA not available: the renderer is not Direct3D 11
#   INFO: Interop: software
#   INFO: Video decoding: software
#
# Sem aceleração de vídeo, o PC decodifica e desenha cada quadro no processador.
# O aparelho manda a tela inteira (o A34 dele é 1080×2340) a até 120 quadros por
# segundo; o processador não acompanha, os quadros ficam na fila e a imagem
# chega atrasada. A documentação do scrcpy é direta: "menos pixels = menos carga
# para a CPU e, portanto, menos atraso".
#
# O que o JARVIS faz: quando **sabe** que este PC decodifica por software, abre
# no modo rápido — lado maior de 1024, 30 quadros por segundo, 4 Mbps. É a mesma
# tela com menos trabalho para o PC. Quem quiser a tela inteira pede
# "espelha em qualidade total".
_MARCAS_DE_DECODIFICACAO_POR_SOFTWARE = (
    "video decoding: software",
    "interop: software",
    "d3d11va not available",
    "renderer: software",
    "software decoding",
)

# Acima disso o PC tem folga para decodificar por software sem atraso. 4,5 GB
# separa "4 GB" (o PC do dono reporta 3,7 GB) de "6 GB ou mais". É só a pista
# para o **primeiro** espelhamento: depois, o que vale é o que o console do
# scrcpy respondeu.
_MEMORIA_PARA_MODO_LEVE_GB = 4.5

_MODO_LEVE = {"max_size": 1024, "max_fps": 30, "bitrate": "4M"}
_MODOS_DO_ESPELHO = {"auto", "rapido", "qualidade"}

# 0.103.0 — o perfil que o vigia usa quando a imagem **já falhou** uma vez.
# Menos pixels por segundo (o encoder do celular fica sem fôlego com jogo
# pesado, e é ele que faz a imagem) e mais bits por pixel, para o que sobrar
# de imagem não virar bloco. Não é o padrão: é o que entra quando o leve não
# deu conta.
_MODO_JOGO = {"max_size": 720, "max_fps": 20, "bitrate": "3M"}
_PERFIS_DO_ESPELHO = {"", "leve", "jogo"}

# 0.101.0 — a tela do aparelho na vertical ou na horizontal, e o teclado de
# jogos. O scrcpy **não** tem opção de linha de comando para girar a tela do
# aparelho (só o atalho `MOD+r`, que o dono teria de lembrar): quem gira é o
# Android, por `cmd window user-rotation lock 0|1` (existe do Android 12 em
# diante) ou, em aparelho antigo, pelo par `accelerometer_rotation` +
# `user_rotation`. É a mesma coisa que o atalho faz — o menu só não obriga a
# decorar atalho.
_ORIENTACOES = {"auto", "vertical", "horizontal"}
# `user_rotation` do Android: 0 = retrato, 1 = paisagem (90° no sentido horário).
_GIRO_POR_ORIENTACAO = {"vertical": 0, "horizontal": 1}
_NOME_POR_GIRO = {0: "vertical", 1: "horizontal", 2: "invertida", 3: "horizontal-270"}

# Teclado do espelho. `jogos` liga `--keyboard=uhid`: o aparelho passa a ver um
# teclado **físico** de verdade (funciona por Wi-Fi, ao contrário do `aoa`), que
# é o que os jogos que aceitam teclado esperam. O padrão (`sdk`) serve para
# digitar. Mapeamento de tecla → toque na tela é outra coisa: o scrcpy não faz.
_TECLADOS_DO_ESPELHO = {"padrao", "jogos"}

_MARCAS_DE_QUADRO_FALHO = (
    "frame update failed",
    "could not import dmabuf",
    "unsupported drm prime layout",
    "could not update texture",
)
# 0.99.30 — `D3D11VA not available` NÃO entra aqui.
#
# Ele esteve, e matou a janela que funcionava. O dono viu a imagem aparecer na
# segunda janela e ela fechar sozinha no terceiro segundo: era este código.
#
# A linha `INFO: D3D11VA not available: the renderer is not Direct3D 11` é
# **informativa**: quer dizer que a decodificação não usa a GPU e cai para
# software — e o scrcpy a imprime **também com `opengl`**, que desenha
# perfeitamente. Só falha de desenho é falha: `Frame update failed` no laço,
# `Could not create renderer`, `Renderer couldn't recover`. Sem imagem na tela
# não há aceleração que salve; com imagem na tela, aceleração é detalhe.
_MARCAS_DE_RENDERIZADOR_RUIM = (
    "renderer couldn't recover",
    "could not create renderer",
    "failed to create renderer",
)


# Uma falha de quadro **isolada** não é janela preta: o scrcpy se recupera e
# segue desenhando. Janela preta é o erro **em laço** — foi assim no console do
# dono (a linha repetia mais de seis vezes). Duas ocorrências já não são
# acidente; uma pode ser, e matar a janela por causa dela é o que fechava a
# janela boa no rosto dele.
_VEZES_PARA_CRER_EM_QUADRO_FALHO = 2


def _saida_indica_quadro_falho(saida: str) -> bool:
    """A janela abriu? Ou o scrcpy ficou reclamando de não conseguir desenhar?"""
    texto = (saida or "").lower()
    # `Could not create renderer` derruba o programa inteiro: uma vez basta.
    if any(marca in texto for marca in _MARCAS_DE_RENDERIZADOR_RUIM):
        return True
    return sum(texto.count(marca) for marca in _MARCAS_DE_QUADRO_FALHO) >= _VEZES_PARA_CRER_EM_QUADRO_FALHO


def extra_do_windows() -> dict[str, Any]:
    """Sem isto, cada scrcpy aberto pelo JARVIS mostra uma janela preta extra."""
    if os.name != "nt":
        return {}
    return {"creationflags": getattr(subprocess, "CREATE_NO_WINDOW", 0)}


def _reabrir_com_outro_renderizador(
    argumentos: list[str], saida: str, *, gravar: bool = False, pular: str = ""
) -> dict[str, Any]:
    """Reabre o scrcpy trocando o renderizador do PC, um por um.

    O console do dono terminou em `Frame update failed` com `Renderer: direct3d`
    — o Direct3D 9 do Windows, que é o padrão do scrcpy e não aceita o quadro
    decodificado na máquina dele. `--render-driver=opengl` é o que resolve esse
    caso; `software` é a rede de segurança, sem aceleração.
    """
    base = [a for a in argumentos if not a.startswith("--render-driver")]
    for nome in _RENDERIZADORES:
        if nome == pular:
            # Já falhou nesta mesma tentativa (era o lembrado): não repetir.
            continue
        tentativa = [*base, f"--render-driver={nome}"]
        try:
            processo = subprocess.Popen(
                tentativa,
                shell=False,
                close_fds=True,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                errors="replace",
                **extra_do_windows(),
            )
        except OSError:
            continue
        linhas: list[str] = []
        texto, _morreu = _ler_a_saida(processo, destino=linhas)
        if _saida_indica_quadro_falho(texto):
            try:
                processo.kill()
            except Exception:  # noqa: BLE001
                pass
            continue
        return {
            "aberto": True,
            "renderizador": nome,
            "comando": " ".join(tentativa),
            "saida": texto,
            "processo": processo,
            "linhas": linhas,
        }
    return {"aberto": False, "saida": saida}


# Quanto tempo observar a saída do scrcpy antes de responder.
#
# 0.100.0 — a espera deixou de ser cega **para a falha**. Antes eram 3 s fixos:
# quando o renderizador não desenha, o dono ficava 3 s olhando uma janela preta
# para cada tentativa. Agora a leitura para assim que a falha está **provada**
# (a marca repetida, a mesma regra de 2× da 0.99.30) e o próximo renderizador
# abre em seguida.
#
# Para o **sucesso** a espera continua cheia, de propósito. O scrcpy imprime
# `Renderer:` e `Texture:` *antes* de tentar desenhar o primeiro quadro: sair
# cedo ao ver essas linhas declararia "desenhou" numa janela que ia ficar preta
# — exatamente o defeito que a 0.99.30 corrigiu. Na dúvida, espera.
_ESPERA_MAXIMA = 3.0


def _ler_a_saida(
    processo: Any,
    segundos: float = _ESPERA_MAXIMA,
    parar: Any = None,
    destino: list[str] | None = None,
) -> tuple[str, bool]:
    """Lê a saída do scrcpy **até saber o que precisa**, sem travar o pedido.

    A leitura acontece numa thread: `readline()` **bloqueia** até chegar linha
    ou o processo fechar, e um prazo verificado só entre linhas não vale de
    nada se o scrcpy abrir a janela e ficar calado (foi o que aconteceu no
    primeiro teste: 3 s viraram 30). Com a thread, o prazo é do pedido.

    Devolve `(texto, terminou)`.

    0.100.0 — sai assim que a falha está provada, em vez de esperar o prazo
    inteiro. No sucesso, espera o prazo: ver `Renderer:` não é prova de que
    desenhou.
    """
    import time  # noqa: PLC0415

    # 0.103.0 — com `destino`, as linhas continuam chegando depois da resposta:
    # é nelas que o vigia do espelho lê a queda da conexão e os quadros por
    # segundo. A thread é daemon e o pipe fica aberto enquanto o scrcpy roda.
    linhas: list[str] = destino if destino is not None else []
    fluxo = getattr(processo, "stdout", None)
    if fluxo is None:
        return "", getattr(processo, "poll", lambda: None)() is not None

    def ler() -> None:
        try:
            for linha in fluxo:
                linhas.append(str(linha).rstrip())
                if parar is not None and parar(linhas):
                    break
        except Exception:  # noqa: BLE001 - processo morto no meio não é erro aqui
            pass

    leitor = threading.Thread(target=ler, daemon=True)
    leitor.start()

    inicio = time.monotonic()
    while True:
        if time.monotonic() - inicio >= max(0.0, segundos):
            break
        # O fluxo acabou (processo morreu ou fechou o stdout): não há mais linha
        # para vir. Com o scrcpy de verdade o pipe fica aberto enquanto ele roda,
        # então isto só dispara quando ele já terminou.
        if not leitor.is_alive():
            break
        # Falha **provada**: esperar mais não muda a decisão — o próximo
        # renderizador é a resposta, e cada segundo aqui é um segundo de janela
        # preta na frente do dono.
        if linhas and _saida_indica_quadro_falho("\n".join(linhas)):
            break
        time.sleep(0.05)

    morreu = getattr(processo, "poll", lambda: None)() is not None
    return "\n".join(linhas), morreu


# ── 0.103.0 — o vigia do espelho ─────────────────────────────────────────────
#
# O dono: "tava rodando tudo muito bem mas do nada a taxa de quadros caiu e
# ficou todo embaralhado". O print mostrava o celular "pareado, ainda não
# conectado" com a janela do espelho ainda aberta: a conexão Wi-Fi tinha caído
# e o JARVIS não sabia — ele lia o console do scrcpy por 3 s e ia embora.
#
# O vigia fica com o espelho até ele fechar. O console do scrcpy diz a
# diferença entre as três coisas que podem acontecer:
#
#   "WARN: Device disconnected"      a rede caiu → o JARVIS reconecta e reabre
#   (nada no console, processo fim)  o dono fechou a janela → não reabre
#   erro do decodificador            a imagem falhou → fecha e reabre mais leve
#
# `--print-fps` entra para "a taxa de quadros caiu" deixar de ser impressão: o
# histórico de quadros por segundo fica no `celular.status`.
_RE_FPS = re.compile(r"(\d+) fps(?:\s+\(\+(\d+) frames skipped\))?")
_RE_IMAGEM_RUIM = re.compile(
    r"concealing \d+ DC|error while decoding|Invalid NAL|corrupt(?:ed)? (?:input|packet)|"
    r"missing (?:reference|picture)|Frame update failed|decoder error|"
    r"Could not (?:decode|render) frame",
    re.IGNORECASE,
)
_RE_ESPELHO_CAIU = re.compile(
    r"Device disconnected|Demuxer error|Server error|Connection (?:reset|closed|aborted)",
    re.IGNORECASE,
)

_VIGIA_LIMITE = 120.0
"""Por quanto tempo o vigia tenta trazer o espelho de volta, em segundos."""
_VIGIA_INTERVALO = 5.0
_VIGIA_MAX_DEGRADADOS = 2
# Um aviso de imagem ruim sozinho é um tropeço de Wi-Fi (o decodificador
# conserta o quadro e segue). O que o dono descreveu — "todo embaralhado" — é
# o fluxo inteiro quebrado, e aí os avisos vêm em fila. Três avisos desde que
# o espelho abriu é o limite entre um tropeço e um espelho que não presta.
_VIGIA_RUINS_PARA_DEGRADAR = 3
# 0.103.3 — o scrcpy que **trava**. O print do dono mostrava o diálogo do
# Windows "scrcpy.exe parou de funcionar" e a janela com "(Não está
# respondendo)" no título: o processo continua vivo, mas a janela não responde
# — e o vigia, que só olhava `poll()`, achava que estava tudo bem.
#
# Quem sabe disso é o Windows (`IsHungAppWindow`, a mesma função que põe
# "(Não está respondendo)" no título). Quando não dá para olhar a janela, o
# que resta é o console: com `--print-fps` o scrcpy escreve uma linha por
# segundo (no Windows ele desliga o buffer de saída de propósito), mesmo com a
# tela do celular apagada ("0 fps"). 15 s sem nenhuma linha é um scrcpy
# travado, não um espelho lento; antes da primeira linha a paciência é maior,
# porque a partida pode demorar.
_VIGIA_SILENCIO_MAXIMO = 15.0
_VIGIA_SILENCIO_INICIAL = 45.0
_VIGIA_MAX_TRAVAMENTOS = 2

_ESPELHO: dict[str, Any] = {
    "geracao": 0,
    "processo": None,
    "serial": "",
    "perfil": "",
    "opcoes": {},
    "linhas": [],
    "visto": 0,
    "fps": [],
    "saude": "fechado",
    "motivo": "",
    "desde": 0.0,
    "reaberturas": 0,
    "degradados": 0,
    "ruins": 0,
    # 0.103.3 — quantas vezes o scrcpy travou ou morreu sozinho nesta sessão,
    # o que o Windows registrou sobre ele e com que código ele saiu.
    "travamentos": 0,
    "eventos": [],
    "codigo_de_saida": None,
}
_ESPELHO_TRAVA = threading.Lock()


def _marcar_espelho(geracao: int, **campos: Any) -> bool:
    """Atualiza o registro — **só** se ainda for o espelho desta geração."""
    with _ESPELHO_TRAVA:
        if _ESPELHO["geracao"] != geracao:
            return False
        _ESPELHO.update(campos)
        return True


def _ainda_e_o_espelho(geracao: int) -> bool:
    with _ESPELHO_TRAVA:
        return _ESPELHO["geracao"] == geracao


def _registrar_espelho(
    processo: Any, *, linhas: list[str], serial: str, perfil: str, opcoes: dict[str, Any],
    automatico: bool = False,
) -> int:
    """Abre uma geração nova de vigia. O dono abrindo de novo zera a contagem."""
    with _ESPELHO_TRAVA:
        _ESPELHO["geracao"] += 1
        _ESPELHO.update(
            processo=processo, serial=serial, perfil=perfil, opcoes=dict(opcoes),
            linhas=linhas, visto=0, fps=[], saude="ok", motivo="", desde=time.time(), ruins=0,
            codigo_de_saida=None,
        )
        if not automatico:
            # O dono abrindo de novo zera tudo: é um espelho novo, não uma
            # reabertura. A reabertura automática guarda os travamentos — é a
            # mesma sessão, e a contagem é o que faz o vigia desistir.
            _ESPELHO.update(reaberturas=0, degradados=0, travamentos=0, eventos=[])
        return _ESPELHO["geracao"]


def _absorver_linha(geracao: int, linha: str) -> None:
    """O que uma linha do console do scrcpy muda na saúde do espelho."""
    texto = str(linha).rstrip()
    fps = _RE_FPS.search(texto)
    if fps:
        with _ESPELHO_TRAVA:
            if _ESPELHO["geracao"] != geracao:
                return
            _ESPELHO["fps"].append({"qps": int(fps.group(1)), "pulados": int(fps.group(2) or 0)})
            del _ESPELHO["fps"][:-120]
        return
    if _RE_ESPELHO_CAIU.search(texto):
        _marcar_espelho(geracao, saude="caido", motivo=texto)
    elif _RE_IMAGEM_RUIM.search(texto):
        with _ESPELHO_TRAVA:
            if _ESPELHO["geracao"] == geracao and _ESPELHO["saude"] not in {"caido", "degradado"}:
                _ESPELHO["ruins"] += 1
                if _ESPELHO["ruins"] >= _VIGIA_RUINS_PARA_DEGRADAR:
                    _ESPELHO.update(saude="degradado", motivo=texto)
                else:
                    _ESPELHO["motivo"] = f"{_ESPELHO['ruins']} aviso(s) de imagem ruim: {texto}"


def _recuperar_espelho(
    geracao: int, *, motivo: str, perfil: str, dormir: Any, relogio: Any, reabrir: Any,
    limite: float, intervalo: float,
) -> None:
    """Tenta trazer o espelho de volta, sem laço infinito."""
    _marcar_espelho(geracao, saude="recuperando", motivo=motivo + " Tentando trazer o espelho de volta.")
    with _ESPELHO_TRAVA:
        opcoes = dict(_ESPELHO["opcoes"])
    fim = relogio() + limite
    while relogio() < fim:
        dormir(intervalo)
        if not _ainda_e_o_espelho(geracao):
            return  # o dono já abriu outro: este vigia não manda mais
        try:
            resultado = reabrir(perfil=perfil, **opcoes)
        except CelularError as exc:
            _marcar_espelho(geracao, motivo=motivo + " " + str(exc).splitlines()[0][:160])
            continue
        except Exception as exc:  # noqa: BLE001 - o vigia nunca derruba o servidor
            _marcar_espelho(geracao, motivo=motivo + f" ({type(exc).__name__})")
            continue
        if resultado.get("aberto"):
            with _ESPELHO_TRAVA:
                if _ESPELHO["geracao"] != geracao:
                    _ESPELHO["reaberturas"] += 1
            return
    _marcar_espelho(
        geracao, saude="desistiu",
        motivo=motivo + f" Não consegui trazer o espelho de volta em {limite:.0f} s.",
    )


_RE_EVENTO_DO_WINDOWS = re.compile(r"^Event\[\d+\]:\s*$", re.MULTILINE)
_CHAVES_FONTE = {"source", "fonte"}
_CHAVES_EVENTO = {"event id", "id do evento"}
_CABECALHOS_DE_FIM = ("binary event data:", "words:", "dados binários do evento:", "palavras:")


def _resumir_eventos_do_windows(texto: str, *, limite: int = 3) -> list[str]:
    """Os eventos do log Aplicativo que falam do `scrcpy.exe` — e só eles.

    O texto é o do `wevtutil /f:text`: blocos `Event[N]:` com campos
    `chave: valor` e, no fim, a `Description:` seguida de texto livre. Os nomes
    dos campos vêm no idioma do Windows (no do dono, "Fonte", "ID do Evento",
    "Descrição"), então o que identifica a descrição é a forma — um cabeçalho
    sozinho na linha, sem valor — e não o nome.
    """
    achados: list[str] = []
    for bloco in _RE_EVENTO_DO_WINDOWS.split(texto or ""):
        if "scrcpy" not in bloco.lower():
            continue
        campos: list[tuple[str, str]] = []
        descricao: list[str] = []
        dentro_da_descricao = False
        descricao_terminou = False
        for linha in bloco.splitlines():
            limpa = linha.strip()
            if not limpa or descricao_terminou:
                continue
            if dentro_da_descricao and limpa.lower().startswith(_CABECALHOS_DE_FIM):
                # O despejo binário vem depois da descrição e não é descrição.
                dentro_da_descricao = False
                descricao_terminou = True
                continue
            if not dentro_da_descricao and limpa.endswith(":"):
                dentro_da_descricao = True
                continue
            if dentro_da_descricao:
                descricao.append(limpa)
            elif ":" in limpa:
                chave, _, valor = limpa.partition(":")
                campos.append((chave.strip().lower(), valor.strip()))
        fonte = next((v for k, v in campos if k in _CHAVES_FONTE), None)
        ident = next((v for k, v in campos if k in _CHAVES_EVENTO), None)
        if ident is None:
            ident = next((v for _k, v in campos if v.isdigit()), "?")
        if fonte is None:
            # A ordem do `wevtutil` é fixa: nome do log, fonte, data, ID…
            fonte = campos[1][1] if len(campos) > 1 else "Windows"
        corpo = " ".join(descricao) or " ".join(f"{k}: {v}" for k, v in campos[:4])
        achados.append(f"{fonte} (evento {ident}): {corpo}"[:420])
        if len(achados) >= limite:
            break
    return achados


def janela_do_scrcpy_respondendo(pid: int | None) -> bool | None:
    """A janela do scrcpy está respondendo ao Windows?

    `True` = está; `False` = o Windows a considera travada — é o que põe
    "(Não está respondendo)" no título da janela; `None` = não há como saber
    (fora do Windows, sem janela visível ou sem `pid`).

    0.103.3 — o print do dono mostrava a janela `SM-A346M (Não está
    respondendo)` ao lado do diálogo "scrcpy.exe parou de funcionar". O console
    do scrcpy não diz nada disso e `poll()` diz que o processo está vivo: só o
    Windows sabe. `IsHungAppWindow` é a mesma função que o shell usa para o
    título — é leitura, não mexe na janela.
    """
    if os.name != "nt" or not pid:
        return None
    try:
        import ctypes
        from ctypes import wintypes

        usuario = ctypes.WinDLL("user32", use_last_error=True)  # type: ignore[attr-defined]
        enumera = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
        usuario.EnumWindows.argtypes = [enumera, wintypes.LPARAM]
        usuario.EnumWindows.restype = wintypes.BOOL
        usuario.IsWindowVisible.argtypes = [wintypes.HWND]
        usuario.IsWindowVisible.restype = wintypes.BOOL
        usuario.IsHungAppWindow.argtypes = [wintypes.HWND]
        usuario.IsHungAppWindow.restype = wintypes.BOOL
        usuario.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
        usuario.GetWindowThreadProcessId.restype = wintypes.DWORD

        janelas: list[int] = []

        def olhar(janela: int, _param: int) -> bool:
            if usuario.IsWindowVisible(janela):
                dono = wintypes.DWORD()
                usuario.GetWindowThreadProcessId(janela, ctypes.byref(dono))
                if int(dono.value) == int(pid):
                    janelas.append(int(janela))
            return True

        usuario.EnumWindows(enumera(olhar), 0)
        if not janelas:
            return None
        return not any(usuario.IsHungAppWindow(janela) for janela in janelas)
    except Exception:  # noqa: BLE001 - sem Win32 não há como saber; não é erro do dono
        return None


def eventos_do_windows_do_scrcpy(
    *, rodar: Callable[[list[str]], tuple[int, str, str]] | None = None,
    limite: int = 3, minutos: int = 15,
) -> list[str]:
    """O que o Windows registrou de erro com o `scrcpy.exe` nos últimos minutos.

    0.103.3 — o console do scrcpy não diz nada de um travamento: quem diz é o
    Visualizador de Eventos (Aplicativo → "Erro do Aplicativo" com o módulo que
    falhou e o código da exceção, ou "Travamento do Aplicativo"). Ler isso é
    **só leitura** e é o que separa "travou desenhando" de "travou decodificando".

    Fora do Windows devolve `[]` — e quem chama diz que não tinha como saber.
    """
    if os.name != "nt":
        return []
    executar = rodar or _rodar
    milissegundos = max(1, minutos) * 60_000
    consulta = (
        "*[System[(Level=2 or Level=3) and "
        f"TimeCreated[timediff(@SystemTime) <= {milissegundos}]]]"
    )
    try:
        codigo, saida, _erro = executar(  # type: ignore[call-arg]
            ["wevtutil", "qe", "Application", f"/q:{consulta}", "/c:40", "/rd:true", "/f:text"],
            timeout=10,
        )
    except Exception:  # noqa: BLE001 - sem `wevtutil`, sem leitura: não é erro do dono
        return []
    if codigo != 0:
        return []
    return _resumir_eventos_do_windows(saida or "", limite=limite)


def _tratar_travamento(
    geracao: int, *, motivo: str, perfil: str, processo: Any,
    dormir: Any, relogio: Any, reabrir: Any, limite: float, intervalo: float,
    eventos: Callable[[], list[str]],
) -> None:
    """O scrcpy travou ou morreu sozinho: fecha a janela, lê o Windows e reabre.

    No máximo `_VIGIA_MAX_TRAVAMENTOS` vezes. Na primeira, com o que o dono
    tinha; na segunda, mais leve (perfil `jogo`). Na terceira, desiste e conta
    o que o Windows registrou — é o que o dono manda no print.
    """
    if processo is not None and processo.poll() is None:
        try:
            processo.kill()
        except Exception:  # noqa: BLE001
            pass
    # O Windows registra o travamento quando o processo é encerrado: ler depois
    # do `kill` é o que pega o evento.
    dormir(1.0)
    try:
        registrados = [str(item) for item in eventos()]
    except Exception:  # noqa: BLE001 - o vigia nunca derruba o servidor
        registrados = []
    with _ESPELHO_TRAVA:
        if _ESPELHO["geracao"] != geracao:
            return  # o dono já abriu outro: este vigia não manda mais
        _ESPELHO["travamentos"] += 1
        quantos = _ESPELHO["travamentos"]
        _ESPELHO["eventos"] = registrados
        ultimas = [str(item).rstrip() for item in _ESPELHO["linhas"][-3:] if str(item).strip()]
    if ultimas:
        motivo = motivo + " Últimas linhas do scrcpy: " + " | ".join(ultimas)[:260]
    prova = f" O Windows registrou: {registrados[0]}" if registrados else ""
    if quantos > _VIGIA_MAX_TRAVAMENTOS:
        _marcar_espelho(
            geracao, saude="desistiu",
            motivo=(
                f"{motivo} Foi a {quantos}ª vez nesta sessão e eu parei de reabrir."
                + prova
                + " Me mande um print desta tela."
            ),
        )
        return
    _recuperar_espelho(
        geracao, motivo=motivo + prova,
        perfil="jogo" if quantos >= 2 and perfil != "jogo" else perfil,
        dormir=dormir, relogio=relogio, reabrir=reabrir, limite=limite, intervalo=intervalo,
    )


def _vigiar_espelho(
    geracao: int,
    *,
    dormir: Callable[[float], None] = time.sleep,
    relogio: Callable[[], float] = time.monotonic,
    medir: Callable[[], dict[str, Any]] | None = None,
    reabrir: Callable[..., dict[str, Any]] | None = None,
    eventos: Callable[[], list[str]] | None = None,
    janela: Callable[[int | None], bool | None] | None = None,
    limite: float = _VIGIA_LIMITE,
    intervalo: float = _VIGIA_INTERVALO,
) -> None:
    """Fica com o espelho até ele fechar — e o traz de volta se a rede caiu.

    `medir`, `reabrir`, `eventos` e `janela` entram por parâmetro para o vigia
    inteiro ser testado sem aparelho, sem adb, sem janela e sem Windows.

    0.103.3 — além da queda e da imagem ruim, o vigia agora pega o scrcpy que
    **travou** (a janela que o Windows marca como "Não está respondendo"; sem
    janela para olhar, o console calado por `_VIGIA_SILENCIO_MAXIMO` s) e o que
    **morreu sozinho** (código de saída diferente de zero, com o celular ainda
    no adb). Os dois viram `travamento`: a janela morta sai da frente, o
    Windows é lido e o espelho reabre — até `_VIGIA_MAX_TRAVAMENTOS` vezes.
    """
    medir = medir or (lambda: estado(rodar=_rodar))
    reabrir = reabrir or (lambda **opcoes: espelhar(rodar=_rodar, _automatico=True, **opcoes))
    eventos = eventos or eventos_do_windows_do_scrcpy
    janela = janela or janela_do_scrcpy_respondendo
    with _ESPELHO_TRAVA:
        processo = _ESPELHO["processo"]
        linhas = _ESPELHO["linhas"]
        visto = _ESPELHO["visto"]
    ultima_linha = relogio()
    ja_viu_linha = False
    while True:
        novas = linhas[visto:]
        if novas:
            visto += len(novas)
            ultima_linha = relogio()
            ja_viu_linha = True
            _marcar_espelho(geracao, visto=visto)
            for linha in novas:
                _absorver_linha(geracao, linha)
        if not _ainda_e_o_espelho(geracao):
            return
        with _ESPELHO_TRAVA:
            saude = _ESPELHO["saude"]
        if saude == "degradado":
            break
        if processo is None or processo.poll() is not None:
            break
        resposta = janela(getattr(processo, "pid", None))
        if resposta is False:
            _marcar_espelho(
                geracao, saude="travado",
                motivo=(
                    "A janela do scrcpy parou de responder: o Windows a marca como "
                    "“Não está respondendo”."
                ),
            )
            break
        if resposta is None:
            paciencia = _VIGIA_SILENCIO_MAXIMO if ja_viu_linha else _VIGIA_SILENCIO_INICIAL
            if relogio() - ultima_linha >= paciencia:
                _marcar_espelho(
                    geracao, saude="travado",
                    motivo=(
                        "O scrcpy parou de responder: nenhuma linha no console dele há "
                        f"{paciencia:.0f} s e não deu para olhar a janela."
                    ),
                )
                break
        dormir(0.5)

    codigo: Any = None
    if processo is not None:
        try:
            codigo = processo.poll()
        except Exception:  # noqa: BLE001
            codigo = None
    _marcar_espelho(geracao, codigo_de_saida=codigo)

    with _ESPELHO_TRAVA:
        saude = _ESPELHO["saude"] if _ESPELHO["geracao"] == geracao else "fechado"
        motivo = _ESPELHO["motivo"]
        perfil = _ESPELHO["perfil"]
        degradados = _ESPELHO["degradados"]

    if saude == "degradado":
        with _ESPELHO_TRAVA:
            _ESPELHO["degradados"] = degradados + 1
        if degradados + 1 > _VIGIA_MAX_DEGRADADOS:
            _marcar_espelho(
                geracao, saude="desistiu",
                motivo=(
                    "A imagem do espelho continuou falhando mesmo depois de eu reabrir "
                    "mais leve (" + motivo + "). O celular está sem fôlego para o jogo: "
                    "me mande um print desta tela."
                ),
            )
            return
        # A janela que mostra a imagem quebrada sai da frente; a nova abre leve.
        try:
            if processo is not None and processo.poll() is None:
                processo.kill()
        except Exception:  # noqa: BLE001
            pass
        _recuperar_espelho(
            geracao,
            motivo="A imagem do espelho falhou (" + motivo + ").",
            perfil="jogo" if perfil != "jogo" else "leve",
            dormir=dormir, relogio=relogio, reabrir=reabrir, limite=limite, intervalo=intervalo,
        )
        return

    if saude == "travado":
        _tratar_travamento(
            geracao, motivo=motivo, perfil=perfil, processo=processo,
            dormir=dormir, relogio=relogio, reabrir=reabrir, limite=limite, intervalo=intervalo,
            eventos=eventos,
        )
        return

    if saude != "caido":
        # Sem accuse de queda no console: ou o dono fechou a janela, ou o scrcpy
        # morreu sozinho. O que separa os dois é o **código de saída**: fechar a
        # janela é `0` (o scrcpy sai com `SCRCPY_EXIT_SUCCESS`); erro do
        # decodificador, do controlador ou do demuxer é `1`; desconexão é `2`;
        # e um travamento que o Windows encerrou vem como `0xC0000005` ou `1`.
        try:
            medido = medir()
        except Exception:  # noqa: BLE001
            medido = {}
        pronto = any(a.get("estado") == "device" for a in (medido.get("aparelhos") or []))
        if pronto and codigo not in (None, 0, 2):
            motivo = f"O scrcpy morreu sozinho (código de saída {codigo})."
            _marcar_espelho(geracao, saude="morreu", motivo=motivo)
            _tratar_travamento(
                geracao,
                motivo=motivo,
                perfil=perfil, processo=processo,
                dormir=dormir, relogio=relogio, reabrir=reabrir, limite=limite, intervalo=intervalo,
                eventos=eventos,
            )
            return
        if pronto and codigo == 2:
            # `SCRCPY_EXIT_DISCONNECTED`: o aparelho caiu e já voltou ao adb. É
            # queda de rede, não janela fechada — o console só não acusou.
            _marcar_espelho(
                geracao, saude="caido",
                motivo="O scrcpy terminou porque o aparelho desconectou (código 2).",
            )
        elif pronto:
            _marcar_espelho(geracao, saude="fechado", motivo="A janela do espelho foi fechada.")
            return
        else:
            motivo = "O celular não está mais conectado."
    _recuperar_espelho(
        geracao, motivo=motivo + ".", perfil=perfil,
        dormir=dormir, relogio=relogio, reabrir=reabrir, limite=limite, intervalo=intervalo,
    )


def estado_do_espelho() -> dict[str, Any]:
    """O que o `celular.status` conta sobre o espelho aberto."""
    with _ESPELHO_TRAVA:
        r = {k: (list(v) if isinstance(v, list) else v) for k, v in _ESPELHO.items()}
    processo = r.get("processo")
    vivo = bool(processo is not None and getattr(processo, "poll", lambda: 1)() is None)
    saude = r["saude"]
    if saude in {"ok", "degradado"} and not vivo:
        saude = "fechado"
    return {
        "aberto": vivo and saude == "ok",
        "saude": saude,
        "motivo": r["motivo"],
        "serial": r["serial"],
        "perfil": r["perfil"],
        "reaberturas": r["reaberturas"],
        "travamentos": int(r.get("travamentos") or 0),
        "eventos": [str(item) for item in (r.get("eventos") or [])],
        "codigo_de_saida": r.get("codigo_de_saida"),
        "desde": r["desde"],
        "qps": [f["qps"] for f in r["fps"][-30:]],
        "pulados": [f["pulados"] for f in r["fps"][-30:]],
        "saida": [str(linha).rstrip() for linha in r["linhas"][-12:]],
    }


def _aparelhos_prontos(
    listados: list[dict[str, str]] | None,
) -> tuple[list[dict[str, str]], str]:
    """Os aparelhos autorizados e o serial que o scrcpy (e o adb) deve usar.

    0.101.0 — era um bloco dentro de `espelhar`. Virou função porque o menu de
    orientação precisa escolher **o mesmo** aparelho que o espelho usa: dois
    critérios diferentes para "qual celular" fariam o menu girar a tela de um e
    o espelho abrir o outro.
    """
    bons = [a for a in (listados or []) if a.get("estado") == "device"]
    # O mesmo aparelho conectado duas vezes (descobrir duas vezes, porta nova)
    # faz o scrcpy recusar com "more than one device" — e a janela não abre.
    if len(bons) > 1:
        # 0.99.14 — o dono viu isto e ficou sem espelhar: o MESMO aparelho
        # conectado duas vezes (`192.168.15.22:35469` e
        # `adb-RXCW400ZV3F-nuFml5._adb-tls-connect._tcp`). Recusar com "rode
        # desconectar e descobrir" manda ele resolver o que o programa sabe
        # resolver: o `model`/`device` do `adb devices -l` diz que é o mesmo
        # aparelho, e entre as duas conexões uma é melhor.
        assinatura = lambda a: str(a.get("model") or a.get("device") or "").strip()
        marcas = {assinatura(a) for a in bons} - {""}
        if len(marcas) == 1:
            # Mesmo aparelho: preferir a de **rede por IP**, que sobrevive ao
            # mDNS e é a que o `adb` usa por padrão. A do nome mDNS depende de
            # resolução de nome e cai junto com o serviço.
            escolhido = next(
                (a for a in bons if _sem_fio_serial_de_rede(str(a.get("serial", "")))), bons[0]
            )
            bons = [escolhido]
        else:
            seriais = ", ".join(str(a.get("serial")) for a in bons)
            raise CelularError(
                f"Há mais de um aparelho conectado ({seriais}) e o scrcpy não escolhe "
                "sozinho. Peça para conectar só um, ou rode `celular.sem-fio` acao: \"desconectar\" "
                "e depois acao: \"descobrir\"."
            )
    if listados and not bons:
        raise CelularError(
            "O aparelho está listado mas não autorizou a sessão (offline). Rode "
            "`celular.sem-fio` acao: \"desconectar\" e acao: \"descobrir\" — e confira "
            "na tela do celular se a Depuração sem fio está ativa."
        )
    escolhido = str(bons[0]["serial"]) if bons else ""
    # 0.99.18 — o dono viu `scrcpy.exe -s adb-RXCW400ZV3F-NuFml5._adb-tls-connect
    # ._tcp` na tela: o JARVIS escolheu o serial **mDNS** quando havia também
    # `192.168.15.22:33881` para o mesmo aparelho. O mDNS é o anúncio do Android
    # 11+, e o `scrcpy` não lida bem com ele como alvo (`-s`) em toda versão —
    # quando há `IP:porta` do MESMO aparelho, é ele que tem de ser usado.
    if bons and _serial_mdns(escolhido):
        for candidato in bons:
            serial = str(candidato.get("serial", ""))
            if _sem_fio_serial_de_rede(serial):
                escolhido = serial
                break
    return bons, escolhido


def _adb_do_celular() -> str:
    info = ferramentas()
    return str(info.get("adb") or "adb")


def _ultimo_token(texto: str) -> str:
    """O último token de uma saída de comando — o valor, quando há aviso antes."""
    tokens = (texto or "").split()
    return tokens[-1] if tokens else ""


def _ler_giro_do_aparelho(
    serial: str, adb: str, executar: Callable[[list[str]], tuple[int, str, str]]
) -> dict[str, Any]:
    """O que o aparelho diz sobre a rotação — a leitura é a prova, não a saída
    do comando que escrevemos.

    `settings get` devolve `null` quando o valor nunca foi definido; nesse caso
    a resposta honesta é "não sei", nunca "está na vertical".
    """
    try:
        _c, saida_auto, _e = executar(
            [adb, "-s", serial, "shell", "settings", "get", "system", "accelerometer_rotation"]
        )
        _c, saida_giro, _e = executar(
            [adb, "-s", serial, "shell", "settings", "get", "system", "user_rotation"]
        )
    except CelularError:
        return {"modo": "desconhecida", "auto": "", "giro": ""}
    # O `settings get` devolve só o valor, mas alguns aparelhos escrevem uma
    # linha de aviso antes ("Warning: ..."): o valor é o **último** token, não
    # a saída inteira. Ler a linha crua como valor fazia toda leitura virar
    # "desconhecida" — e o menu diria que o aparelho não confirmou o que ele
    # acabou de fazer.
    auto = _ultimo_token(saida_auto)
    giro = _ultimo_token(saida_giro)
    if auto not in {"0", "1"} or giro not in {"0", "1", "2", "3"}:
        return {"modo": "desconhecida", "auto": auto, "giro": giro}
    if auto == "1":
        return {"modo": "auto", "auto": auto, "giro": giro}
    return {"modo": _NOME_POR_GIRO[int(giro)], "auto": auto, "giro": giro}


def orientar(
    modo: str,
    *,
    serial: str = "",
    rodar: Callable[[list[str]], tuple[int, str, str]] | None = None,
) -> dict[str, Any]:
    """Deixa a tela do aparelho na vertical, na horizontal ou automática.

    É a tela **do celular** que gira, não só a imagem no PC: o `--orientation`
    do scrcpy apenas deita a imagem (o conteúdo fica de lado, o que não serve
    para jogar). Aqui o Android gira o visor de verdade, e a janela do espelho
    acompanha — inclusive com o espelho já aberto.

    O que não muda: app que só funciona em uma posição (jogo travado em
    retrato, por exemplo) aparece deitado dentro da tela girada. Não é erro.
    """
    _exigir_ligado()
    alvo = (modo or "").strip().lower()
    if alvo not in _ORIENTACOES:
        raise CelularError(
            f"Orientação inválida: {modo!r}. Use `auto` (a tela gira sozinha, como "
            "no celular), `vertical` ou `horizontal`."
        )
    info = ferramentas()
    if not info.get("adb"):
        raise CelularError("O `adb` não está instalado. Rode `celular.preparar` primeiro.")
    executar = rodar or _rodar
    if not serial:
        medido = estado(rodar=rodar)
        _bons, serial = _aparelhos_prontos(medido.get("aparelhos"))
    if not serial:
        raise CelularError(
            "Nenhum celular conectado. Conecte o aparelho (cabo ou Depuração por "
            "Wi-Fi) e tente de novo."
        )
    adb = _adb_do_celular()

    if alvo == "auto":
        moderno = ["shell", "cmd", "window", "user-rotation", "free"]
    else:
        moderno = [
            "shell", "cmd", "window", "user-rotation", "lock",
            str(_GIRO_POR_ORIENTACAO[alvo]),
        ]
    codigo, saida, erro = executar([adb, "-s", serial, *moderno])
    texto = f"{saida}{erro}".strip()
    # Android anterior ao 12 não conhece `cmd window user-rotation`; o aparelho
    # responde "Unknown command" e o caminho é o par de ajustes de sistema.
    usou_ajustes = codigo != 0 or "unknown command" in texto.lower()
    if usou_ajustes:
        pares = (
            [("accelerometer_rotation", "1")]
            if alvo == "auto"
            else [
                ("accelerometer_rotation", "0"),
                ("user_rotation", str(_GIRO_POR_ORIENTACAO[alvo])),
            ]
        )
        for chave, valor in pares:
            codigo, saida, erro = executar(
                [adb, "-s", serial, "shell", "settings", "put", "system", chave, valor]
            )
            if codigo != 0:
                raise CelularError(
                    "O aparelho recusou mudar a rotação: "
                    + (f"{saida}{erro}".strip() or f"código {codigo}")
                    + ". A tela do celular continua como está."
                )

    lido = _ler_giro_do_aparelho(serial, adb, executar)
    confirmado = lido["modo"] == alvo
    nome = {"auto": "automática", "vertical": "na vertical", "horizontal": "na horizontal"}[alvo]
    if confirmado:
        frase = (
            f"A tela do celular está **{nome}** — o aparelho confirmou, e a janela do "
            "espelho acompanha (se estiver aberta, ela gira sozinha). "
            + (
                "Para voltar ao normal, escolha **Automática**."
                if alvo != "auto"
                else "O celular volta a girar sozinho quando você mexer nele."
            )
        )
    else:
        frase = (
            f"Pedi para deixar a tela **{nome}**, mas o aparelho não confirmou "
            f"(ele responde: {lido['modo']}). Tente de novo; se o app aberto só "
            "funciona em uma posição, ele aparece deitado — não é erro."
        )
    return {
        "ok": True,
        "modo": alvo,
        "confirmado": confirmado,
        "serial": serial,
        "comando": " ".join([adb, "-s", serial, *moderno]),
        "leitura": lido,
        "resposta": frase,
    }


def opcoes_do_espelho(
    *,
    medido: dict[str, Any] | None = None,
    rodar: Callable[[list[str]], tuple[int, str, str]] | None = None,
) -> dict[str, Any]:
    """O que está escolhido para o espelho: a orientação (lida do aparelho) e o
    teclado (o que ficou lembrado). Só leitura — nada é alterado."""
    orientacao = "desconhecida"
    try:
        info = ferramentas()
        if info.get("adb") and ligado():
            if medido is None:
                medido = estado(rodar=rodar)
            _bons, serial = _aparelhos_prontos(medido.get("aparelhos"))
            if serial:
                orientacao = _ler_giro_do_aparelho(
                    serial, _adb_do_celular(), rodar or _rodar
                )["modo"]
    except Exception:  # noqa: BLE001 - opção é conveniência; o status não pode cair
        orientacao = "desconhecida"
    return {"orientacao": orientacao, "teclado": _ler_teclado_lembrado()}


def espelhar(
    *,
    gravar: bool = False,
    desligar_painel: bool = False,
    codec: str = "h265",
    som: str = "celular",
    modo: str = "auto",
    memoria_total: float | None = None,
    teclado: str | None = None,
    perfil: str = "",
    rodar: Callable[[list[str]], tuple[int, str, str]] | None = None,
    abrir: Callable[[list[str]], Any] | None = None,
    _automatico: bool = False,
) -> dict[str, Any]:
    """Abre o aparelho numa janela do Windows — a tela física deixa de importar."""
    _exigir_ligado()
    info = ferramentas()
    if not info["scrcpy"]:
        raise CelularError("O `scrcpy` não está instalado. Rode `celular.preparar` ou `celular.plano`.")
    # 0.95.14 — antes, o `scrcpy` era aberto e a resposta dizia "Abri o
    # espelhamento" mesmo quando o processo morria no primeiro segundo. O dono
    # viu a frase, não viu janela nenhuma, e o próximo comando respondeu
    # "offline" — três pistas contraditórias para o mesmo aparelho.
    # Sem `rodar` injetado não há medida: nesse caso (teste, ou chamada antiga)
    # não se mede nada aqui — o scrcpy tem o próprio tratamento de erro.
    medido = estado(rodar=rodar) if rodar is not None else {"aparelhos": None}
    listados = medido.get("aparelhos")
    # 0.95.17 — "como peço para conectar e ficar conectado?" Não existe "ficar":
    # o modo rede cai quando o aparelho reinicia, troca de IP ou apaga a tela.
    # O que dá para fazer é o JARVIS se reconectar **na hora de usar**, em vez de
    # parar aqui e mandar o dono digitar comando. Uma tentativa, sem laço: se a
    # rede não responde agora, insistir só faz ele esperar.
    reconectou = False
    # 0.103.0 — a sonda vale também para o aparelho **listado e não pronto**
    # (`offline` é o estado em que a conexão de rede cai e fica): antes, só a
    # lista vazia tentava reconectar, e o `offline` caía direto na recusa — ou
    # num scrcpy sem `-s`, que abre e morre sem dizer nada ao dono.
    prontos = (
        [a for a in listados if a.get("estado") == "device"] if listados is not None else None
    )
    if rodar is not None and prontos is not None and not prontos:
        try:
            from . import sem_fio as _sem_fio  # noqa: PLC0415

            tentativa = _sem_fio.descobrir(rodar=rodar)
        except Exception as exc:  # noqa: BLE001 - sonda não pode derrubar o pedido
            tentativa = {"ok": False, "motivo": f"{type(exc).__name__}: {exc}"}
        if tentativa.get("ok"):
            reconectou = True
            medido = estado(rodar=rodar)
            listados = medido.get("aparelhos")
            prontos = [a for a in (listados or []) if a.get("estado") == "device"]
            if not prontos:
                tentativa = {"ok": False, "motivo": ""}
        if not tentativa.get("ok"):
            motivo = str(tentativa.get("motivo") or "").strip()
            estados = ", ".join(sorted({str(a.get("estado") or "?") for a in (listados or [])}))
            raise CelularError(
                (
                    f"O celular está na lista do adb, mas não está pronto (estado: {estados}). "
                    "Eu tentei reconectar sozinho e ele não voltou. Se for `unauthorized`, "
                    "desbloqueie o celular e toque em Permitir; se for `offline`, a conexão "
                    "de rede caiu — tente de novo em alguns segundos."
                    if estados
                    else "O celular não está conectado agora e eu tentei reconectar sozinho, sem "
                    "sucesso. Confira na tela do celular: Ajustes → Opções do desenvolvedor → "
                    "**Depuração por Wi-Fi** ligada, e o celular no mesmo Wi-Fi do PC."
                )
                + (f"\n\nO que o adb respondeu: {motivo}" if motivo else "")
                + "\n\nSe preferir, peça \"como está o sem fio\" para eu mostrar o estado."
            )
    bons, escolhido = _aparelhos_prontos(listados)
    argumentos = [info["scrcpy"]]
    if escolhido:
        argumentos += ["-s", escolhido]
    # 0.99.15 — o dono: "abriu mas apagou a tela do nada, e quando desbloqueei
    # o celular ele fechou o espelhamento".
    #
    # A tela **não** apagou do nada: quem mandou apagar foi este código, com
    # `--turn-screen-off`. E a documentação do scrcpy diz, para essa flag:
    # "turn the screen off while mirroring" — é uma mudança no aparelho, feita
    # de propósito. Num celular com toque fantasma, isso é o pior botão possível:
    # apagar o painel era justamente o que o dono faz para o fantasma parar, e
    # agora o programa fazia sozinho.
    #
    # Pior: apagar a tela derruba a sessão sem fio (`adbd` a encerra por
    # economia), então o `scrcpy` perde a conexão e **fecha a janela** — que é o
    # que ele viu ao desbloquear. O `--stay-awake` que tentamos na 0.95.18 não
    # cobre isso: a própria documentação avisa que ele "has no effect if the
    # device is not plugged in", e ele está em Wi-Fi.
    #
    # Resultado: o padrão agora é **não mexer no painel**, e `--stay-awake` só
    # entra quando faz sentido (por cabo). Quem quiser a tela apagada pede.
    if desligar_painel:
        argumentos.append("--turn-screen-off")
    # 0.99.18 — janela abre e fica **preta**: no scrcpy, é o encoder h264 do
    # aparelho gerando fluxo corrompido (issue oficial #6469, com Samsung em
    # Android 15/16). O próprio mantenedor do scrcpy responde sempre a mesma
    # coisa: trocar o codec. Com h265, a Samsung desenha normalmente.
    #
    # 0.99.30 — então h265 é o **padrão**. Antes, o dono tinha dois botões e o
    # primeiro ("Espelhar") levava o codec ruim: ele clicaria no que parece o
    # normal e concluiria que nada foi consertado. Botão cujo resultado depende
    # de o dono lembrar de escolher o outro botão é armadilha.
    # 0.99.20 — o dono: "pode deixar o PC transmitir a imagem mas o som continua
    # saindo do celular ou no bluetooth?"
    #
    # Pode, e é o certo. O padrão do scrcpy **não** é neutro: ele captura o áudio
    # e, para isso, **desliga a reprodução no aparelho** (documentação:
    # "output ... forwards the whole audio output, and disables playback on the
    # device"). Era por isso que o som sumia dos dois lados: o celular ficava
    # mudo porque o áudio foi capturado, e o PC podia não reproduzir.
    #
    # `--no-audio` significa "não capture áudio": o aparelho segue tocando
    # normalmente, e o Bluetooth continua roteando como sempre. A imagem vem.
    if som not in _SOM_DO_ESPELHO:
        raise CelularError(
            f"Som inválido: {som!r}. Use `celular` (o aparelho continua tocando, "
            "inclusive no Bluetooth) ou `pc` (o áudio vem para o PC e o aparelho fica mudo)."
        )
    if som == "celular":
        argumentos.append("--no-audio")
    if codec:
        # Lista fechada: isto vira argumento de linha de comando. Um `codec`
        # livre seria um jeito de passar flag arbitrária ao scrcpy.
        if codec not in _CODECS_DE_VIDEO:
            raise CelularError(
                f"Codec de vídeo inválido: {codec!r}. Use um de: "
                + ", ".join(sorted(_CODECS_DE_VIDEO))
            )
        argumentos += ["--video-codec", codec]
    # 0.99.30 — versão de scrcpy x Android 16. A 3.3.1 tem problema de
    # `DisplayManager` no Android 16: a janela abre e fica preta, sem erro.
    # Avisar antes evita o dono concluir que nada foi consertado.
    aviso_de_versao = ""
    # 0.99.30 — **a decisão de recusar quando a versão é velha não depende do
    # Android do aparelho.**
    #
    # A recusa nasceu (0.99.23) para impedir a janela preta do Android 16 — e
    # exigia duas medições: a versão do scrcpy e o Android do aparelho. A segunda
    # é um `adb shell getprop`, o processo mais frágil dos dois: se ele estoura
    # (e é o que o dono viu, com a página já sobrecarregada) `props` fica vazio,
    # `_android_16_ou_mais` responde falso, e **o aviso desaba**. O toast que o
    # dono mandou prova: "Abri o espelhamento — ... h265 ..." com a 3.3.1 na mão.
    #
    # O erro de raciocínio foi meu: usei a versão menor para *decidir* e o
    # Android apenas para *precisar*. Abrir uma janela preta é o pior resultado
    # possível — não dá o que clicar —, então uma versão sabidamente abaixo da
    # 3.3.4 recusa por si: o Android só decide o **texto** (com ele medido, a
    # frase é a certeza; sem ele, a mesma recusa sem afirmar o que não se leu).
    #
    # Versão **desconhecida** é outro caso e continua exigindo o Android 16:
    # num aparelho antigo a 3.3.1 funciona bem, e recusar ali seria inventar
    # defeito. `_lembrar_android` guarda o que já foi lido do aparelho, então a
    # resposta dele sobrevive a um `getprop` que falhe depois.
    versao = versao_do_scrcpy(str(info["scrcpy"]), rodar=rodar)
    # 0.99.30 — a medida que este pedido pagou fica no cache. Sem isto, o dono
    # recusava o espelhamento e a linha da tela continuava "ainda não medi a
    # versão": a informação existia e não chegava aonde ele olha. Só se guarda
    # medida feita pelo executor de verdade — teste com `rodar` falso não pode
    # envenenar o cache do módulo.
    if versao and (rodar is None or rodar is _rodar):
        try:
            _CACHE_VERSAO[str(info["scrcpy"])] = (Path(str(info["scrcpy"])).stat().st_mtime, versao)
        except OSError:
            pass
    try:
        props = _ler_propriedades_do_aparelho(escolhido, rodar=rodar)
    except Exception:  # noqa: BLE001
        props = {}
    relembrado = _lembrar_android(escolhido, props)
    android_conhecido = _android_16_ou_mais(props) or _android_16_ou_mais(relembrado)
    if versao is None and android_conhecido:
        # "Não sei" não é "está boa": no Android 16 errar para o lado de abrir
        # uma janela preta é caro, porque o dono não tem como saber se foi a
        # atualização ou o espelhamento.
        aviso_de_versao = (
            "Não consegui medir a versão do `scrcpy` que está instalado (o "
            "`--version` não respondeu) e o seu aparelho está no Android 16. "
            "Nessa combinação a janela pode abrir **preta**. Clique em “atualizar o "
            "scrcpy”: eu baixo a versão atual, meço de novo e mostro o número na tela."
        )
    elif versao is not None and versao < _SCRCPY_MINIMO_ANDROID_16:
        aviso_de_versao = (
            f"O `scrcpy` instalado é {'.'.join(map(str, versao))}"
            + (", e o seu aparelho está no Android 16" if android_conhecido else "")
            + ". Nessa combinação a janela abre **preta** (problema do `DisplayManager` "
            "corrigido na 3.3.4). Clique em “atualizar o scrcpy” — é o que resolve."
        )
    if aviso_de_versao:
        # Devolver `ok: False` (em vez de abrir) é o que faz o botão de atualizar
        # aparecer na tela — abrir uma janela preta não dá o que clicar.
        return {
            "ok": False,
            "motivo": aviso_de_versao,
            # O nome do botão é o da **tela** ("atualizar o scrcpy"). A skill
            # continua sendo `celular.preparar`, e quem preferir digitar no chat
            # não pode ficar sem a pista.
            "o_que_fazer": (
                "Clique em **atualizar o scrcpy** (ou peça “preparar o celular”): eu "
                "baixo só o scrcpy novo — o adb fica como está — e depois é só "
                "espelhar de novo."
            ),
            "precisa_atualizar_o_scrcpy": True,
            "comando": " ".join(argumentos),
            "serial": str(bons[0]["serial"]) if bons else "",
            "aberto": False,
        }
    por_cabo = bool(escolhido) and not _por_rede(escolhido)
    if por_cabo:
        argumentos.append("--stay-awake")
    else:
        # Em Wi-Fi o `--stay-awake` não faz nada (é o Android: só vale plugado).
        # O que existe é o `--keep-active`, que sinaliza atividade de tempos em
        # tempos — e a configuração do próprio aparelho, abaixo.
        argumentos.append("--keep-active")
        _manter_acordado_no_wifi(escolhido, rodar=rodar)
    if gravar:
        argumentos.append("--record")
        argumentos.append(datetime.now().strftime("celular-%Y%m%d-%H%M%S.mp4"))
    # 0.101.0 — o teclado. `None` (ou vazio) é "o que ficou lembrado"; escolher
    # de novo passa a ser o lembrado. `jogos` faz o aparelho ver um teclado
    # físico de verdade (`--keyboard=uhid`), que é o que os jogos que aceitam
    # teclado esperam — e funciona por Wi-Fi.
    teclado_escolhido = (teclado or "").strip().lower() or _ler_teclado_lembrado()
    if teclado_escolhido not in _TECLADOS_DO_ESPELHO:
        raise CelularError(
            f"Teclado inválido: {teclado!r}. Use `padrao` (digitar) ou `jogos` "
            "(o celular passa a ver um teclado físico)."
        )
    if (teclado or "").strip():
        _lembrar_teclado(teclado_escolhido)
    if teclado_escolhido == "jogos":
        argumentos.append("--keyboard=uhid")
    # 0.100.0 — modo rápido: menos pixels e menos quadros por segundo quando
    # este PC decodifica por software. A decisão é tomada **antes** de abrir: o
    # scrcpy não muda de resolução com a janela no ar, e cada reabertura
    # custaria ao dono ver a janela fechar e voltar.
    decisao_de_modo = _decidir_modo_do_espelho(
        modo, str(info["scrcpy"]), memoria_total=memoria_total
    )
    # 0.103.0 — o perfil. Vazio é "o que este PC pede" (como antes); `jogo` é o
    # que o vigia usa ao reabrir depois de a imagem falhar.
    perfil = (perfil or "").strip().lower()
    if perfil not in _PERFIS_DO_ESPELHO:
        raise CelularError(f"Perfil de imagem inválido: {perfil!r}. Use `leve` ou `jogo`.")
    perfil_escolhido = perfil or decisao_de_modo["modo"]
    if perfil_escolhido == "jogo":
        argumentos.append(f"--max-size={_MODO_JOGO['max_size']}")
        argumentos.append(f"--max-fps={_MODO_JOGO['max_fps']}")
        argumentos.append(f"--video-bit-rate={_MODO_JOGO['bitrate']}")
    elif perfil_escolhido == "leve":
        argumentos.append(f"--max-size={_MODO_LEVE['max_size']}")
        argumentos.append(f"--max-fps={_MODO_LEVE['max_fps']}")
        argumentos.append(f"--video-bit-rate={_MODO_LEVE['bitrate']}")
    # 0.103.0 — os quadros por segundo no console: é o que transforma "a taxa de
    # quadros caiu" em número, para o vigia e para o dono.
    argumentos.append("--print-fps")
    # 0.99.30 — se este PC já mostrou qual renderizador desenha, abre **direto**
    # com ele. Sem isto, cada clique repetia o teatro: 3 s de janela preta,
    # matar, reabrir. Descobrir uma vez; depois, acertar de primeira.
    lembrado = _ler_renderizador_lembrado(str(info["scrcpy"]))
    if lembrado:
        argumentos.append(f"--render-driver={lembrado}")
    comando = " ".join(argumentos)
    # 0.99.30 — o JARVIS agora **escuta** o scrcpy. Antes ele abria o processo e
    # ia embora: a janela preta chegava ao dono e a resposta dizia "abri".
    saida_do_scrcpy = ""
    renderizador = ""
    processo: Any = None
    linhas_do_console: list[str] = []
    if abrir is not None:
        try:
            abrir(argumentos)
        except OSError as exc:
            raise CelularError(f"O scrcpy não abriu: {exc}") from exc
    else:
        # `rodar is None` = caminho de produção (o handler passa `celular._rodar`).
        # Em teste ninguém quer abrir janela de verdade nem esperar 4 s.
        ouvir = rodar is None or rodar is _rodar
        try:
            processo = subprocess.Popen(
                argumentos,
                shell=False,
                close_fds=True,
                stdout=subprocess.PIPE if ouvir else None,
                stderr=subprocess.STDOUT if ouvir else None,
                text=True,
                errors="replace",
                **extra_do_windows(),
            )
        except OSError as exc:
            raise CelularError(f"O Windows recusou abrir o scrcpy: {exc}") from exc
        if ouvir and processo is not None and getattr(processo, "stdout", None) is not None:
            # A janela preta do dono aparecia depois de o scrcpy *dizer* que não
            # conseguia desenhar. Ler 3 s é barato e dá a diferença entre
            # "abri" e "abri e não tem imagem".
            saida_do_scrcpy, morreu = _ler_a_saida(processo, destino=linhas_do_console)
            if _saida_indica_quadro_falho(saida_do_scrcpy):
                if lembrado:
                    # O que desenhava antes não desenha mais: procurar de novo.
                    _esquecer_renderizador(str(info["scrcpy"]))
                # Fecha a janela que não desenha e tenta o próximo renderizador.
                try:
                    processo.kill()
                except Exception:  # noqa: BLE001
                    pass
                tentativa = _reabrir_com_outro_renderizador(
                    argumentos, saida_do_scrcpy, gravar=gravar, pular=lembrado
                )
                if tentativa.get("aberto"):
                    renderizador = tentativa["renderizador"]
                    saida_do_scrcpy += "\n" + tentativa.get("saida", "")
                    comando = tentativa["comando"]
                    processo = tentativa.get("processo") or processo
                    linhas_do_console = tentativa.get("linhas") or linhas_do_console
                    # Achou o que desenha neste PC: o próximo clique abre direto.
                    _lembrar_renderizador(str(info["scrcpy"]), renderizador)
                else:
                    return {
                        "ok": False,
                        "aberto": False,
                        "motivo": (
                            "O scrcpy abriu, mas o PC não conseguiu desenhar a imagem "
                            "(o console dele mostrava **Frame update failed**). Tentei "
                            "também com outro renderizador e não resolveu."
                        ),
                        # 0.99.30 — esta frase mandava o dono atualizar o driver de
                        # vídeo do PC. Era falso: o problema nunca foi a GPU dele (a
                        # imagem chegou a aparecer com `opengl`). Mandar mexer no
                        # driver de vídeo por causa de um bug meu custa horas dele e
                        # não conserta nada.
                        "o_que_fazer": (
                            "Isso é limitação do scrcpy com o vídeo deste PC, não do "
                            "celular: nenhum dos modos de desenho que eu sei usar "
                            "conseguiu mostrar a imagem. O que o scrcpy respondeu está "
                            "em `saida` — com ele eu escolho o próximo passo."
                        ),
                        "saida": _cortar(saida_do_scrcpy),
                        "comando": comando,
                        "serial": str(bons[0]["serial"]) if bons else "",
                        "precisa_atualizar_o_scrcpy": False,
                    }
            elif lembrado:
                # Abriu direto com o que já sabia e nada reclamou: é ele.
                renderizador = lembrado
    # 0.100.0 — o console acabou de dizer se este PC decodifica por software.
    # Guardar aqui é o que faz o **próximo** clique já abrir no modo certo, sem
    # o dono pedir nada.
    if saida_do_scrcpy:
        _aprender_do_console(str(info["scrcpy"]), saida_do_scrcpy)
    # 0.103.0 — só o processo de verdade é vigiado; dublê de teste não tem
    # console para ler nem janela para fechar.
    classe_popen = getattr(subprocess, "Popen", None)
    if isinstance(classe_popen, type) and isinstance(processo, classe_popen):
        geracao = _registrar_espelho(
            processo,
            linhas=linhas_do_console,
            serial=str(bons[0]["serial"]) if bons else "",
            perfil=perfil_escolhido,
            opcoes={
                "gravar": gravar, "desligar_painel": desligar_painel, "codec": codec,
                "som": som, "modo": modo, "teclado": teclado_escolhido,
            },
            automatico=_automatico,
        )
        threading.Thread(
            target=_vigiar_espelho, args=(geracao,), daemon=True, name="vigia-do-espelho"
        ).start()
    return {
        "comando": comando,
        "perfil": perfil_escolhido,
        "serial": str(bons[0]["serial"]) if bons else "",
        "gravando": gravar,
        "aberto": True,
        "renderizador": renderizador,
        "modo": decisao_de_modo["modo"],
        "motivo_do_modo": decisao_de_modo["motivo"],
        "teclado": teclado_escolhido,
        "saida": _cortar(saida_do_scrcpy) if saida_do_scrcpy else "",
        "reconectou": reconectou,
        "resposta": (
            ("A conexão tinha caído e eu reconectei sozinho. " if reconectou else "")
            # 0.99.30 — a frase depende do que o JARVIS **viu**, não do que ele
            # espera. Antes dizia "a janela deve aparecer" com a janela preta na
            # tela do dono; era a mesma frase que o fez desconfiar de tudo.
            + (
                "Abri o espelhamento — `"
                + comando
                + "`. O scrcpy pediu o renderizador `"
                + renderizador
                + "` porque o padrão do Windows (Direct3D 9) não desenhava o quadro "
                "neste PC — a imagem deve aparecer agora. "
                if renderizador
                else f"Abri o espelhamento — `{comando}`. A janela do celular deve aparecer. "
            )
            # 0.99.18 — o dono: "não tá transmitindo as imagens e nem saindo som".
            # São dois recursos separados no scrcpy: o **som** só existe a partir
            # da 2.0 e depende de duas coisas no aparelho — `PLAYBACK_RECORD` do
            # `audio` habilitado e o pacote `com.android.shell` autorizado — que
            # os fabricantes às vezes deixam desligados. Sem isso, a imagem pode
            # vir e o som não; e o contrário também.
            + (
                (
                    "Abri no **modo rápido** (imagem menor, 30 quadros por segundo), "
                    "como você pediu. "
                    if modo == "rapido"
                    else "Abri no **modo rápido** (imagem menor, 30 quadros por segundo) "
                    "porque "
                    + decisao_de_modo["motivo"]
                    + ": sem isso os quadros ficam na fila e a imagem chega atrasada. "
                )
                + "Para a tela inteira, peça \"espelha em qualidade total\". "
                if decisao_de_modo["modo"] == "leve"
                else ""
            )
            + (
                "Você está por **Wi-Fi**: com o cabo USB o atraso cai mais ainda. "
                if not por_cabo
                else ""
            )
            + (
                "Abri com o **teclado de jogos**: o celular passa a ver um teclado físico "
                "de verdade. Na **primeira vez**, aperte **Alt+K** na janela do celular e "
                "confirme o layout (Português) — sem isso as teclas podem sair trocadas. "
                if teclado_escolhido == "jogos"
                else ""
            )
            + ((aviso_de_versao + " ") if aviso_de_versao else "")
            + (
                "Se a imagem vier mas **não sair som**, o áudio do scrcpy precisa de "
                "duas coisas no aparelho (ele não avisa, só fica mudo): a captura de "
                "áudio liberada e o shell autorizado. Confira em Opções do "
                "desenvolvedor e no `celular.audio`. "
            )
            + (
                (
                    "O **som continua no celular** (e no Bluetooth, se você estiver com fone "
                    "conectado) — o PC mostra só a imagem. Isso é de propósito: para mandar o "
                    "áudio ao PC, o scrcpy **muta o aparelho**, e era por isso que você ficava "
                    "sem som dos dois lados. Para ouvir no PC, peça \"espelha com o som no PC\". "
                    if som == "celular"
                    else "O áudio está indo para o **PC** e o aparelho está mudo enquanto "
                    "espelha (é como o scrcpy funciona). Para ouvir no celular, use o modo "
                    "padrão, que deixa o som no aparelho. "
                )
                + "Se a janela **ainda** abrir preta, me diga: eu leio a saída do scrcpy "
                "e, se for problema de desenho, troco o renderizador sozinho antes de "
                "responder. "
            )
            + (
                "A tela do aparelho continua acesa: apagá-la derrubaria a conexão por Wi-Fi "
                "e a janela fecharia junto."
                if not desligar_painel
                else "ATENÇÃO: você pediu para apagar a tela do aparelho. Em Wi-Fi isso derruba "
                "a conexão e a janela fecha — se acontecer, é por isso."
            )
        ),
    }


# ── O renderizador que desenha NESTE PC ─────────────────────────────────────
#
# 0.99.30 — o dono viu a segunda janela (com `--render-driver=opengl`) abrir
# **com imagem** e fechar sozinha. Duas coisas erradas de uma vez: eu a matava
# (as marcas, corrigidas acima) e, mesmo corrigida, o programa ia repetir a
# dança a cada clique: abrir com Direct3D 9, esperar 3 s de janela preta, matar,
# reabrir. Funciona — e é feio de ver.
#
# O PC não muda entre um clique e outro. Quem descobriu uma vez que aqui é
# `opengl` tem de abrir **direto** com `opengl`. A memória é por pasta do
# scrcpy (outra instalação pode se comportar diferente) e fica em `storage/`,
# ao lado do resto dos dados do JARVIS.
_RENDERIZADOR_BOM: dict[str, str] = {}

# 0.100.0 — o que já se sabe sobre a aceleração de vídeo deste PC. `None`
# nunca entra aqui: "não sei" é a ausência da chave.
_SEM_ACELERACAO: dict[str, bool] = {}


def _arquivo_do_renderizador() -> Path:
    # `JARVIS_CELULAR_MEMORIA` dá aos testes um arquivo descartável: sem isto a
    # suíte escrevia no `storage/` de verdade do JARVIS (poluía a máquina de
    # quem roda os testes, e um teste contaminava o outro).
    trocado = (os.environ.get("JARVIS_CELULAR_MEMORIA") or "").strip()
    if trocado:
        return Path(trocado)
    try:
        from . import dados as _dados  # noqa: PLC0415

        return _dados.raiz() / "celular.json"
    except Exception:  # noqa: BLE001 - memória é conveniência, não requisito
        return Path(__file__).resolve().parent.parent / "storage" / "celular.json"


def _ler_renderizador_lembrado(scrcpy: str) -> str:
    """O renderizador que já desenhou neste PC — ou "" se ainda não se sabe."""
    chave = str(scrcpy)
    if chave in _RENDERIZADOR_BOM:
        return _RENDERIZADOR_BOM[chave]
    try:
        salvo = json.loads(_arquivo_do_renderizador().read_text(encoding="utf-8"))
        achado = str((salvo.get("renderizadores") or {}).get(chave) or "")
    except Exception:  # noqa: BLE001 - arquivo ausente/corrompido é "não sei"
        achado = ""
    if achado in _RENDERIZADORES:
        _RENDERIZADOR_BOM[chave] = achado
        return achado
    return ""


def _esquecer_renderizador(scrcpy: str) -> None:
    """O lembrado não desenhou mais (driver mudou, outra tela): volta a procurar."""
    chave = str(scrcpy)
    _RENDERIZADOR_BOM.pop(chave, None)
    arquivo = _arquivo_do_renderizador()
    try:
        salvo = json.loads(arquivo.read_text(encoding="utf-8"))
        (salvo.get("renderizadores") or {}).pop(chave, None)
        arquivo.write_text(json.dumps(salvo, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    except Exception:  # noqa: BLE001
        pass


def _lembrar_renderizador(scrcpy: str, nome: str) -> None:
    """Guarda o renderizador que desenhou — para o próximo clique ser direto."""
    if nome not in _RENDERIZADORES:
        return
    chave = str(scrcpy)
    _RENDERIZADOR_BOM[chave] = nome
    arquivo = _arquivo_do_renderizador()
    try:
        salvo = json.loads(arquivo.read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001
        salvo = {}
    salvo.setdefault("renderizadores", {})[chave] = nome
    try:
        arquivo.parent.mkdir(parents=True, exist_ok=True)
        arquivo.write_text(json.dumps(salvo, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    except OSError:
        # Sem disco, a memória do processo ainda vale para esta sessão.
        pass


def _ler_teclado_lembrado() -> str:
    """O teclado escolhido para o espelho — `padrao` quando nunca foi escolhido."""
    try:
        salvo = json.loads(_arquivo_do_renderizador().read_text(encoding="utf-8"))
        valor = str((salvo.get("opcoes") or {}).get("teclado") or "")
    except Exception:  # noqa: BLE001 - arquivo ausente/corrompido é o padrão
        return "padrao"
    return valor if valor in _TECLADOS_DO_ESPELHO else "padrao"


def _lembrar_teclado(nome: str) -> None:
    """Guarda o teclado escolhido — para o próximo espelho abrir com ele."""
    if nome not in _TECLADOS_DO_ESPELHO:
        return
    arquivo = _arquivo_do_renderizador()
    try:
        salvo = json.loads(arquivo.read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001
        salvo = {}
    salvo.setdefault("opcoes", {})["teclado"] = nome
    try:
        arquivo.parent.mkdir(parents=True, exist_ok=True)
        arquivo.write_text(json.dumps(salvo, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    except OSError:
        pass


def _saida_indica_decodificacao_por_software(texto: str) -> bool:
    """O console do scrcpy disse que o PC está decodificando sem aceleração."""
    baixo = (texto or "").lower()
    return any(marca in baixo for marca in _MARCAS_DE_DECODIFICACAO_POR_SOFTWARE)


def _memoria_total_do_pc() -> float | None:
    """Memória física total em GB — `None` quando não dá para medir.

    Só no Windows, onde o `GlobalMemoryStatusEx` existe. É a pista do primeiro
    espelhamento; depois dela, o console do scrcpy manda.
    """
    import ctypes  # noqa: PLC0415

    class _Status(ctypes.Structure):
        _fields_ = [
            ("dwLength", ctypes.c_ulong),
            ("dwMemoryLoad", ctypes.c_ulong),
            ("ullTotalPhys", ctypes.c_ulonglong),
            ("ullAvailPhys", ctypes.c_ulonglong),
            ("ullTotalPageFile", ctypes.c_ulonglong),
            ("ullAvailPageFile", ctypes.c_ulonglong),
            ("ullTotalVirtual", ctypes.c_ulonglong),
            ("ullAvailVirtual", ctypes.c_ulonglong),
            ("ullAvailExtendedVirtual", ctypes.c_ulonglong),
        ]

    status = _Status()
    status.dwLength = ctypes.sizeof(_Status)
    try:
        if not ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status)):  # type: ignore[attr-defined]
            return None
    except (AttributeError, OSError):
        return None
    return float(status.ullTotalPhys) / (1024**3)


def _ler_sem_aceleracao(scrcpy: str) -> bool | None:
    """`True` = este PC decodifica por software; `False` = tem aceleração;
    `None` = ainda não se sabe."""
    chave = str(scrcpy)
    if chave in _SEM_ACELERACAO:
        return _SEM_ACELERACAO[chave]
    try:
        salvo = json.loads(_arquivo_do_renderizador().read_text(encoding="utf-8"))
        valor = (salvo.get("sem_aceleracao") or {}).get(chave)
    except Exception:  # noqa: BLE001 - arquivo ausente/corrompido é "não sei"
        return None
    if isinstance(valor, bool):
        _SEM_ACELERACAO[chave] = valor
        return valor
    return None


def _lembrar_sem_aceleracao(scrcpy: str, valor: bool) -> None:
    """Guarda o que o console do scrcpy revelou sobre a aceleração deste PC."""
    chave = str(scrcpy)
    _SEM_ACELERACAO[chave] = bool(valor)
    arquivo = _arquivo_do_renderizador()
    try:
        salvo = json.loads(arquivo.read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001
        salvo = {}
    salvo.setdefault("sem_aceleracao", {})[chave] = bool(valor)
    try:
        arquivo.parent.mkdir(parents=True, exist_ok=True)
        arquivo.write_text(json.dumps(salvo, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    except OSError:
        pass


def _aprender_do_console(scrcpy: str, saida: str) -> None:
    """O que o console do scrcpy diz sobre decodificação vira memória.

    Só se aprende com **prova**: uma linha dizendo "software" é prova de que
    não há aceleração; a ausência dela não prova que há. Por isso o `False` só
    é gravado quando o console nomeia a aceleração (D3D11VA) sem a ressalva de
    "not available" — nunca por silêncio.
    """
    baixo = (saida or "").lower()
    if _saida_indica_decodificacao_por_software(baixo):
        _lembrar_sem_aceleracao(scrcpy, True)
    elif "d3d11va" in baixo and "d3d11va not available" not in baixo:
        _lembrar_sem_aceleracao(scrcpy, False)


def _decidir_modo_do_espelho(
    modo: str, scrcpy: str, *, memoria_total: float | None = None
) -> dict[str, Any]:
    """`leve` (imagem menor, 30 qps) ou `normal` (tela inteira) — e por quê.

    A ordem é a da evidência: o que o dono pediu manda; depois o que este PC já
    mostrou; por fim, a memória total, que é só uma pista para o primeiro
    espelhamento.
    """
    if modo not in _MODOS_DO_ESPELHO:
        raise CelularError(
            f"Modo inválido: {modo!r}. Use `auto` (eu escolho pelo PC), `rapido` "
            "(imagem menor, menos atraso) ou `qualidade` (tela inteira)."
        )
    if modo == "rapido":
        return {"modo": "leve", "motivo": "você pediu o modo rápido"}
    if modo == "qualidade":
        return {"modo": "normal", "motivo": "você pediu a tela inteira"}
    evidencia = _ler_sem_aceleracao(scrcpy)
    if evidencia is True:
        return {
            "modo": "leve",
            "motivo": "este PC decodifica o vídeo por software (sem aceleração de vídeo)",
        }
    if evidencia is False:
        return {"modo": "normal", "motivo": ""}
    if memoria_total is None:
        memoria_total = _memoria_total_do_pc()
    if memoria_total is not None and memoria_total <= _MEMORIA_PARA_MODO_LEVE_GB:
        return {
            "modo": "leve",
            "motivo": (
                "este PC tem " + f"{memoria_total:.1f}".replace(".", ",") + " GB de memória"
            ),
        }
    return {"modo": "normal", "motivo": ""}


def _manter_acordado_no_wifi(
    serial: str, *, rodar: Callable[[list[str]], tuple[int, str, str]] | None = None
) -> dict[str, Any]:
    """Liga "manter acordado enquanto carrega" no aparelho — vale em Wi-Fi.

    0.99.15 — em Wi-Fi, nem `--stay-awake` do scrcpy nem a tela desligada por
    nós funcionam: o `adbd` encerra a sessão sem fio quando o aparelho dorme.
    O ajuste que existe é do próprio Android (`stay_on_while_plugged_in`), que
    aceita carga sem fio no bitmask e **não exige root** — é o mesmo que o dono
    ligaria em Opções do desenvolvedor → "Manter tela ativa".

    Falha aqui não impede o espelhamento: é proteção extra, não requisito.
    """
    if not serial:
        return {"ok": False, "motivo": "sem serial"}
    try:
        adb = _achar(ADB_NOMES)
    except Exception:  # noqa: BLE001
        return {"ok": False, "motivo": "sem adb"}
    if not adb:
        return {"ok": False, "motivo": "sem adb"}
    executor = rodar or (lambda argumentos: _rodar(argumentos))
    # 7 = AC | USB | sem fio. `stay_on_while_plugged_in` não reverte sozinho:
    # fica até alguém desligar (ou o aparelho reiniciar). Por isso a tela também
    # avisa que o ajuste foi feito — mudar o aparelho sem dizer é o que não se faz.
    try:
        codigo, _saida, erro = executor(
            [str(adb), "-s", serial, "shell", "settings", "put", "global",
             "stay_on_while_plugged_in", "7"]
        )
    except Exception as exc:  # noqa: BLE001
        return {"ok": False, "motivo": str(exc)}
    if codigo != 0:
        return {"ok": False, "motivo": (erro or "").strip()[:160]}
    return {
        "ok": True,
        "resumo": (
            "Liguei \"manter acordado enquanto carrega\" no aparelho (sem fio incluído) — "
            "é o que segura a conexão. Fica ligado até você desligar em Opções do "
            "desenvolvedor."
        ),
    }


def pastas_para_puxar(nomes: list[str] | None) -> list[str]:
    """Traduz o que foi pedido para caminhos fixos do armazenamento compartilhado."""
    pedidos = [n for n in (nomes or []) if (n or "").strip()] or ["DCIM", "Pictures", "Download", "Documents", "WhatsApp"]
    escolhidas: list[str] = []
    for bruto in pedidos:
        chave = re.sub(r"[^a-z]", "", (bruto or "").lower()) or ""
        if chave not in PASTAS_PERMITIDAS:
            raise CelularError(
                f"Não copio “{bruto}”. Aceito: " + ", ".join(sorted(PASTAS_PERMITIDAS)) + "."
            )
        caminho = PASTAS_PERMITIDAS[chave]
        if caminho not in escolhidas:
            escolhidas.append(caminho)
    return escolhidas


def puxar(
    pastas: list[str] | None = None,
    pasta_destino: str = "",
    *,
    rodar: Callable[[list[str]], tuple[int, str, str]] | None = None,
) -> dict[str, Any]:
    """`adb pull` das pastas de mídia — resgate de dados sem tocar em `/data`."""
    _exigir_ligado()
    info = ferramentas()
    if not info["adb"]:
        raise CelularError("O `adb` não está instalado. Rode `celular.preparar` primeiro.")
    escolhidas = pastas_para_puxar(pastas)
    if pasta_destino.strip():
        destino = Path(pasta_destino).expanduser()
        if not destino.is_absolute():
            destino = dados.raiz() / destino
    else:
        destino = dados.raiz() / "celular" / datetime.now().strftime("%Y%m%d-%H%M%S")
    try:
        destino = destino.resolve()
    except OSError as exc:
        raise CelularError(f"Não consegui resolver o destino: {exc}") from exc
    raiz = dados.raiz().resolve()
    if raiz not in destino.parents and destino != raiz:
        raise CelularError("O destino precisa ficar dentro da raiz de dados do JARVIS.")
    executar = rodar or _rodar
    itens: list[dict[str, Any]] = []
    for pasta in escolhidas:
        alvo = destino / pasta.replace("/", "-")
        alvo.mkdir(parents=True, exist_ok=True)
        codigo, saida, erro = executar([info["adb"], "pull", f"/sdcard/{pasta}", str(alvo)])
        itens.append(
            {
                "pasta": pasta,
                "destino": str(alvo),
                "codigo": codigo,
                "ok": codigo == 0,
                "saida": _cortar(saida or erro, 600),
            }
        )
    bons = [i for i in itens if i["ok"]]
    return {
        "destino": str(destino),
        "total": len(itens),
        "ok": len(bons),
        "itens": itens,
        "resposta": (
            f"Copiei {len(bons)} de {len(itens)} pasta(s) para {destino}. "
            "Se alguma falhou, o celular provavelmente não está autorizado — veja `celular.plano`."
        ),
    }


def _extrair(zip_path: Path, destino: Path) -> int:
    """Extrai um zip recusando caminho que escape da pasta (zip-slip) e teto de tamanho.

    0.99.2 — `Permission denied` ao escrever `adb.exe` **não** é o Windows negando
    permissão: no Windows, arquivo em uso devolve exatamente esse erro, e o
    `adb.exe` fica em uso pelo servidor do adb (porta 5037) que uma tentativa
    anterior deixou de pé. Havia um segundo caso, pior: tentativa interrompida
    deixava um `adb.exe` **truncado**, e o `open("wb")` trunca de novo antes de
    escrever — então a falha se repetia para sempre.

    A correção tem três partes: escrever ao lado e **trocar** (arquivo travado
    nunca fica pela metade), seguir com os outros arquivos mesmo se um falhar, e
    se ainda houver travado explicar o que solta — nunca repetir o `Errno 13`
    sem dizer como sair dele.
    """
    destino.mkdir(parents=True, exist_ok=True)
    base = destino.resolve()
    total = 0
    travados: list[str] = []
    with zipfile.ZipFile(zip_path) as pacote:
        for info in pacote.infolist():
            alvo = (base / info.filename).resolve()
            if base != alvo and base not in alvo.parents:
                raise CelularError(f"O zip tentou escrever fora da pasta ({info.filename}); recusado.")
            total += max(info.file_size, 0)
            if total > MAX_ZIP:
                raise CelularError("O conteúdo do zip passa do teto de 400 MB; recusado.")
            if info.is_dir():
                alvo.mkdir(parents=True, exist_ok=True)
                continue
            alvo.parent.mkdir(parents=True, exist_ok=True)
            try:
                _gravar_membro(pacote, info, alvo)
            except PermissionError:
                travados.append(str(alvo))
    if travados:
        raise CelularError(
            "O Windows não deixa escrever nestes arquivos porque **estão em uso**: "
            + ", ".join(travados[:4])
            + ". O `adb.exe` fica em uso pelo servidor do adb (porta 5037). Feche o "
            "JARVIS e qualquer janela do `adb`, rode `adb kill-server` num prompt e "
            "peça `preparar celular` de novo — nada foi corrompido: a extração parou "
            "em vez de deixar executável pela metade."
        )
    return total


def _ja_instalado() -> dict[str, Any]:
    """As ferramentas que já estão aqui respondem? Se sim, não há o que baixar.

    Só considera pronto quando o `adb` **executa** (`version` responde 0) e o
    `scrcpy` existe. Arquivo presente mas quebrado não conta: um `adb.exe`
    truncado de tentativa interrompida existe e não funciona.
    """
    try:
        atual = ferramentas()
    except Exception:  # noqa: BLE001 - medir não pode impedir o download
        return {"tudo": False}
    adb = str(atual.get("adb") or "")
    scrcpy = str(atual.get("scrcpy") or "")
    if not adb or not scrcpy:
        return {"tudo": False, "ferramentas": atual}
    try:
        codigo, saida, _erro = _rodar([adb, "version"], timeout=20)
    except Exception:  # noqa: BLE001
        return {"tudo": False, "ferramentas": atual}
    if codigo != 0 or "android debug bridge" not in f"{saida}".lower():
        return {"tudo": False, "ferramentas": atual}
    primeira = next((ln for ln in (saida or "").splitlines() if "version" in ln.lower()), "").strip()
    # 0.99.30 — existir não é estar bom: a 3.3.1 no Android 16 abre janela preta.
    # Sem medir a versão, `preparar` respondia "já estava tudo instalado" e o dono
    # nunca conseguia atualizar a ferramenta que causa o problema.
    versao_scrcpy = versao_do_scrcpy(scrcpy)
    # Versão desconhecida **não** vira download: pasta com nome fora do padrão
    # não é prova de que a ferramenta está velha. Só a versão medida e antiga
    # justifica baixar de novo.
    scrcpy_bom = versao_scrcpy is None or versao_scrcpy >= _SCRCPY_MINIMO_ANDROID_16
    if not scrcpy_bom:
        return {
            "tudo": False,
            "so_o_scrcpy": True,
            "versao_scrcpy": versao_scrcpy,
            "ferramentas": atual,
        }
    return {
        "tudo": True,
        "versao_scrcpy": versao_scrcpy,
        "pasta": str(pasta_ferramentas()),
        "baixados": [],
        "ja_estava": True,
        "ferramentas": atual,
        "versao_adb": primeira[:120],
        "resposta": (
            f"As duas ferramentas já estavam instaladas e o `adb` responde ({primeira[:60]}). "
            "Não baixei nada — nada foi tocado. Se quiser forçar a reinstalação, peça "
            "`preparar celular` de novo depois de apagar a pasta `storage/ferramentas`."
        ),
    }


def _soltar_adb_em_uso() -> None:
    """Pede ao adb instalado que derrube o próprio servidor, liberando `adb.exe`.

    Só age se já existe um `adb` extraído. Nunca levanta: não conseguir soltar é
    informação, não motivo para abortar antes de tentar a extração.
    """
    try:
        atual = ferramentas().get("adb") or ""
    except Exception:  # noqa: BLE001
        return
    if not atual:
        return
    try:
        _rodar([atual, "kill-server"], timeout=15)
    except Exception:  # noqa: BLE001
        pass


def _como_soltar(exc: Exception) -> str:
    """Traduz `Errno 13` em instrução — repetir o erro não resolve nada.

    O dono recebeu `[Errno 13] Permission denied: ...\adb.exe` e não tinha como
    saber que o causador é o próprio adb rodando. Uma mensagem que só repete o
    erro empurra o problema de volta para quem não tem a informação.
    """
    texto = str(exc)
    if "Permission denied" not in texto and "WinError 5" not in texto:
        return texto
    return (
        "O Windows recusou escrever no `adb.exe` porque o arquivo **está em uso**. "
        "Não é falta de permissão na pasta: o servidor do adb (que roda na porta "
        "5037) segura o próprio executável.\n\n"
        "Para soltar, nesta ordem:\n"
        "1. feche o JARVIS (o `parar-jarvis.bat` faz isso);\n"
        "2. abra o Prompt e rode `adb kill-server` (se o `adb` não estiver no PATH, "
        "use o caminho completo: `D:\\JARVIS\\storage\\ferramentas\\platform-tools\\adb.exe kill-server`);\n"
        "3. peça **preparar celular** de novo.\n\n"
        "O arquivo que já estava lá continua íntegro — a extração parou antes de "
        "deixá-lo pela metade."
    )


def _gravar_membro(pacote: zipfile.ZipFile, info: zipfile.ZipInfo, alvo: Path) -> None:
    """Escreve um membro do zip sem truncar o que já está lá.

    Escreve ao lado, confere o tamanho e **troca** de uma vez: um arquivo travado
    nunca fica pela metade, e um arquivo existente não é truncado antes de a
    escrita nova estar pronta. Tentativa interrompida deixa o antigo intacto em
    vez de um executável quebrado.
    """
    temporario = alvo.with_name(alvo.name + ".novo")
    try:
        with pacote.open(info) as origem, open(temporario, "wb") as saida:
            shutil.copyfileobj(origem, saida)
        if temporario.stat().st_size != max(info.file_size, 0):
            raise CelularError(f"Extração incompleta em {alvo.name}: o tamanho não confere.")
        os.replace(temporario, alvo)
    finally:
        try:
            temporario.unlink(missing_ok=True)
        except OSError:
            pass


def normalizar(nome: str, executaveis: tuple[str, ...]) -> Path | None:
    """Põe a versão mais nova em uso, sem perder o nome que diz qual é.

    O zip do scrcpy vem como `scrcpy-win64-v5.0.1/`; o do platform-tools como
    `platform-tools/`. O `_achar` já sabe achar nas duas formas, então esta
    função **não precisa mais renomear para o nome canônico** — e renomear
    custava caro.

    0.99.30 — a história completa, porque ela custou duas idas e voltas:

    0.99.30 renomeava `scrcpy-win64-v5.0.1/` para `scrcpy/` "para o caminho
    ficar previsível". Só que a versão **só existia no nome da pasta**: depois
    do rename, a única medida possível era executar `--version`. Quando ele não
    respondia (antivírus, DLL faltando, saída diferente), a versão virava `None`,
    o código tratava "não sei" como "está boa" e **abria a janela preta**.
    O dono leu "atualizei" e continuou vendo preto.

    Agora: `ferramentas/scrcpy/scrcpy.exe` planar continua sendo trocado pela
    pasta com versão (é o layout do PC do dono, e lá a plana é a 3.3.1), mas uma
    pasta **que já tem versão no nome fica onde está**.
    """
    base = pasta_ferramentas()
    destino = base / nome
    achado = _achar(executaveis)
    if achado is None:
        return None
    origem = achado.parent
    if origem.resolve() == destino.resolve():
        return destino

    if _versao_pelo_nome(str(achado)):
        # Tem versão no nome: o caminho já carrega a informação. Fica como está.
        if destino.is_dir() and not _versao_pelo_nome(str(destino / executaveis[0])):
            # ...mas a pasta plana que ainda existe é a velha: sai do caminho.
            _apagar_plana(destino)
        return origem

    # Pasta sem versão no nome sendo a escolhida: aí já não há informação a
    # preservar. Usa o nome canônico, que é mais fácil de explicar na tela.
    if destino.exists():
        return destino
    try:
        origem.rename(destino)
    except OSError:
        return origem
    return destino


def _apagar_plana(destino: Path) -> None:
    """Remove a pasta plana antiga (`scrcpy/`) depois de a versionada entrar.

    Só apaga diretório sem versão no nome — nunca uma pasta que possa ser a
    própria versão em uso. Falha de permissão é ignorada: limpeza não derruba
    atualização.
    """
    if _versao_pelo_nome(str(destino / "scrcpy.exe")):
        return
    shutil.rmtree(destino, ignore_errors=True)


def _trocar_pela_versionada(destino: Path, origem: Path) -> bool:
    """Põe a pasta com versão no lugar da plana, guardando a antiga em `.antigo`.

    `os.replace` não sobrescreve diretório: mover para o lado antes é obrigatório,
    não estilo. Falha de permissão (arquivo em uso) devolve `False` e deixa tudo
    como estava — melhor a versão velha funcionando que nenhuma.
    """
    guardada = destino.with_name(destino.name + ".antigo")
    try:
        if guardada.exists():
            shutil.rmtree(guardada, ignore_errors=True)
        destino.rename(guardada)
        origem.rename(destino)
    except OSError:
        if guardada.exists() and not destino.exists():
            guardada.rename(destino)
        return False
    shutil.rmtree(guardada, ignore_errors=True)
    return True

    guardada = destino.with_name(destino.name + ".antigo")
    try:
        if destino.exists():
            if guardada.exists():
                shutil.rmtree(guardada, ignore_errors=True)
            destino.rename(guardada)
        origem.rename(destino)
    except OSError:
        # Não deu para trocar (arquivo em uso, por exemplo): fica onde está e o
        # `_achar` continua achando — melhor uma versão velha funcionando que
        # nenhuma apontada.
        if guardada.exists() and not destino.exists():
            guardada.rename(destino)
        return achado.parent
    shutil.rmtree(guardada, ignore_errors=True)
    return destino


def url_do_scrcpy(*, abrir: Callable[[str], Any] | None = None) -> dict[str, Any]:
    """Resolve o endereço do zip do scrcpy para Windows na última release."""
    if abrir is None:
        def consultar(url: str) -> Any:
            pedido = Request(url, headers={"User-Agent": "JARVIS/1.0", "Accept": "application/vnd.github+json"})
            with urlopen(pedido, timeout=30) as resposta:
                return json.loads(resposta.read().decode("utf-8", "replace"))

        abrir = consultar
    try:
        dados_release = abrir(API_SCRCPY)
    except Exception as exc:  # noqa: BLE001 - rede: qualquer falha vira instrução
        raise CelularError(
            f"Não consegui consultar a última versão do scrcpy ({type(exc).__name__}). "
            f"Baixe na mão em {PAGINA_SCRCPY} e peça `sistema.baixar` com o link."
        ) from exc
    ativos = (dados_release or {}).get("assets") or []
    for ativo in ativos:
        nome = ativo.get("name") or ""
        if re.match(r"^scrcpy-win(64|32)-.*\.zip$", nome):
            return {"versao": (dados_release or {}).get("tag_name", ""), "nome": nome, "url": ativo.get("browser_download_url", "")}
    raise CelularError(
        "A release do scrcpy não trouxe zip para Windows. "
        f"Veja {PAGINA_SCRCPY} e baixe na mão com `sistema.baixar`."
    )


def _dados_do_download(baixado: dict[str, Any]) -> dict[str, Any]:
    """Acha o arquivo no que `sistema.baixar` devolve.

    `sistema.baixar` é skill de análise: devolve o envelope (`analysis`, `rows`,
    `metrics`, `findings`) e guarda o bônus em `download`. A 0.60.0 lia
    `baixado["arquivo"]` direto e por isso nunca achava o zip — daí o
    "não deixou arquivo utilizável" logo no primeiro download real.
    """
    interno = baixado.get("download")
    if isinstance(interno, dict) and interno.get("arquivo"):
        return interno
    return baixado


def _apagar_scrcpy_antigo(novo: str) -> None:
    """Remove as pastas de scrcpy que não são a versão nova.

    Atualizar sem apagar deixa 25 MB da versão velha no pendrive do dono — e,
    pior, duas pastas com o mesmo `scrcpy.exe`. Isto é limpeza: qualquer falha
    (arquivo em uso, permissão) é ignorada, e a pasta nova nunca é tocada.
    """
    if not novo:
        return
    try:
        manter = Path(novo).parent.resolve()
        raiz = pasta_ferramentas() / "scrcpy"
        if not raiz.is_dir():
            return
        for pasta in raiz.iterdir():
            if not pasta.is_dir() or pasta.resolve() == manter:
                continue
            if versao_do_scrcpy(str(pasta / "scrcpy.exe")) is None:
                continue
            shutil.rmtree(pasta, ignore_errors=True)
    except Exception:  # noqa: BLE001 - limpeza nunca derruba a atualização
        pass


def preparar(
    *,
    baixar: Callable[..., dict[str, Any]] | None = None,
    resolver_scrcpy: Callable[[], dict[str, Any]] | None = None,
    autorizacao: str = "",
) -> dict[str, Any]:
    """Baixa platform-tools e scrcpy, confere o SHA-256 e extrai em `ferramentas/`.

    0.99.2 — antes de baixar, **pergunta ao que já está no disco**. O dono viu
    `Permission denied` ao escrever `adb.exe` que já existia: baixar 90 MB e
    sobrescrever podia ser trabalho desnecessário — se o `adb` instalado responde
    `version`, ele está bom e não precisa ser tocado. Rede lenta e arquivo travado
    deixam de ser um problema quando não há nada a fazer.
    """
    _exigir_ligado()
    pronto = _ja_instalado()
    if pronto.get("tudo"):
        return pronto
    # 0.99.30 — scrcpy antigo: baixa **só** ele. O `adb` já responde, então
    # baixar 90 MB de platform-tools de novo seria desperdício num pendrive.
    so_o_scrcpy = bool(pronto.get("so_o_scrcpy"))
    if baixar is None:
        from . import sistema

        def baixar(url: str, autorizacao: str = "") -> dict[str, Any]:  # type: ignore[misc]
            return sistema.baixar(url=url, autorizacao=autorizacao)

    resolver = resolver_scrcpy or url_do_scrcpy
    remoto = resolver() or {}
    destino = pasta_ferramentas()
    resultado: dict[str, Any] = {"pasta": str(destino), "baixados": [], "scrcpy": remoto}
    partes = [("platform-tools", URL_PLATFORM_TOOLS), ("scrcpy", remoto.get("url", ""))]
    if so_o_scrcpy:
        partes = [("scrcpy", remoto.get("url", ""))]
    for nome, url in partes:
        if not url:
            raise CelularError(f"Não achei o endereço oficial do {nome}.")
        baixado = baixar(url, autorizacao=autorizacao)
        info = _dados_do_download(baixado if isinstance(baixado, dict) else {})
        caminho = Path(str(info.get("arquivo") or ""))
        if not caminho.is_file():
            onde = f" ({caminho})" if str(caminho) not in {"", "."} else ""
            raise CelularError(
                f"O download de {nome} não deixou arquivo utilizável{onde}. "
                "Confira a pasta storage/host-downloads: se ela estiver vazia, o "
                "arquivo não chegou ao disco e o problema é a conexão."
            )
        # 0.99.2 — antes de extrair por cima, soltar o `adb.exe`: se o servidor do
        # adb está de pé (porta 5037), ele é o dono do arquivo e o Windows recusa
        # a escrita mesmo que a pasta seja dele. Isto é tentativa, não requisito:
        # se não houver adb rodando, o `kill-server` simplesmente não responde.
        if nome == "platform-tools":
            _soltar_adb_em_uso()
        try:
            extraido = _extrair(caminho, destino)
        except CelularError as exc:
            raise CelularError(_como_soltar(exc)) from exc
        # O zip já cumpriu o papel. Guardar 90 MB num pendrive de 4 GB só atrapalha
        # o próximo download; a quarentena é do próprio JARVIS, não do usuário.
        try:
            caminho.unlink(missing_ok=True)
        except OSError:
            pass
        pasta = normalizar(nome, ADB_NOMES if nome == "platform-tools" else SCRCPY_NOMES)
        resultado["baixados"].append(
            {
                "ferramenta": nome,
                "url": url,
                "arquivo": str(caminho),
                "sha256": info.get("sha256", ""),
                "bytes": info.get("bytes", 0),
                "extraido": extraido,
                "pasta": str(pasta) if pasta else "",
            }
        )
    final = ferramentas()
    if so_o_scrcpy:
        _apagar_scrcpy_antigo(str(final.get("scrcpy") or ""))
        final = ferramentas()
    resultado["ferramentas"] = final
    # 0.99.30 — quando o motivo do download foi o scrcpy velho, dizer a versão
    # que ficou no disco: é a única prova de que a janela preta foi resolvida.
    nova = versao_do_scrcpy(str(final.get("scrcpy") or ""))
    if so_o_scrcpy and nova:
        resultado["resposta"] = (
            "Atualizei o `scrcpy` para "
            f"{'.'.join(map(str, nova))} em {destino} (o `adb` foi deixado como estava). "
            "É essa versão que suporta o Android 16 — agora `espelhar` deve mostrar imagem."
        )
        return resultado
    if so_o_scrcpy and not nova:
        # 0.99.30 — não dizer "atualizei" sem ter medido o que ficou no disco.
        # O dono já leu "atualizei" e continuou com a janela preta; repetir a
        # frase sem prova seria mentir de novo.
        resultado["resposta"] = (
            "Baixei o `scrcpy` novo em "
            f"{destino}, mas **não consegui medir a versão** que ficou no disco — "
            "o `--version` dela não respondeu. Isso costuma ser o próprio executável "
            "com problema (bloqueado pelo antivírus ou DLL faltando). Confira em "
            f"`{final.get('scrcpy') or destino}` e me diga o que aparece se você abrir."
        )
        resultado["medida_falhou"] = True
        return resultado
    resultado["resposta"] = (
        "Baixei e extraí as duas ferramentas em "
        f"{destino}. adb: {final['adb'] or 'não achei'} · scrcpy: {final['scrcpy'] or 'não achei'}. "
        "Nada foi executado — o primeiro uso é `celular.status`."
    ) if final["completo"] else (
        f"Baixei os arquivos em {destino}, mas não achei os executáveis. "
        "Confira a pasta e me diga o que apareceu."
    )
    return resultado


# --- audio e microfone do celular (0.99.16) ----------------------------------


def audio_do_celular(
    serial: str = "", *, rodar: Callable[[list[str]], tuple[int, str, str]] | None = None
) -> dict[str, Any]:
    """Fotografa o caminho de áudio do Android. **Só leitura** — nada muda.

    0.99.16 — o dono: chamada funciona, WhatsApp/Chrome não gravam. Isso tem uma
    explicação concreta no Android, e ela aparece no `dumpsys`:

    - chamada e gravação usam **perfis diferentes**: `MODE_IN_COMMUNICATION` (com o
      cancelamento de eco do aparelho) contra `MODE_NORMAL`/`SOURCE_MIC`;
    - o perfil de chamada pega o microfone principal; o de gravação pode ser
      roteado para um **fone fantasma** (conector com fiapo, USB-C, Bluetooth) —
      e aí o app grava silêncio de um microfone que não existe;
    - apps de assistente de voz seguram o microfone em modo de comunicação.

    O que o `dumpsys` mostra e o que significa:
    - `mode:` diferente de `NORMAL` sem chamada em curso = alguém está com o áudio
      em modo de chamada (efeito colateral clássico de assistente de voz);
    - `Devices: ...` com `headset`/`usb`/`bluetooth` = o sistema acha que há fone;
    - `mRingerMode`/`STREAM_MUSIC muted` = volume quebrado, outro problema.
    """
    try:
        adb = _achar(ADB_NOMES) or "adb"
    except Exception:  # noqa: BLE001
        adb = "adb"
    executor = rodar or (lambda argumentos: _rodar(argumentos))

    return _audio_do_celular(serial, adb=str(adb), executor=executor)


def _audio_do_celular(
    serial: str, *, adb: str, executor: Callable[[list[str]], tuple[int, str, str]]
) -> dict[str, Any]:
    alvo = serial
    if not alvo:
        try:
            aparelhos = estado(rodar=executor).get("aparelhos", [])
        except Exception:  # noqa: BLE001
            aparelhos = []
        prontos = [a for a in aparelhos if a.get("estado") == "device"]
        if not prontos:
            return {"ok": False, "motivo": "Nenhum aparelho autorizado pelo adb."}
        alvo = str(prontos[0].get("serial") or "")
        # Por rede: `adb reverse`/`shell` funcionam, mas o serial precisa ser o IP.
        if not alvo:
            return {"ok": False, "motivo": "O aparelho não informou o serial."}

    try:
        codigo, saida, erro = executor(
            [str(adb), "-s", alvo, "shell", "dumpsys", "audio"]
        )
    except Exception as exc:  # noqa: BLE001
        return {"ok": False, "motivo": str(exc), "serial": alvo}
    if codigo != 0:
        return {
            "ok": False,
            "serial": alvo,
            "motivo": (erro or "o dumpsys audio não respondeu").strip()[:200],
        }

    texto = saida or ""
    modo = _modo_do_audio(texto)
    dispositivos = _dispositivos_do_audio(texto)
    midia = _volume_da_midia(texto)

    saida_de_fone = _tem_saida_de_fone(dispositivos)
    # O Android 12+ imprime `MODE_NORMAL`; o formato antigo, `NORMAL`.
    em_modo_de_chamada = bool(modo) and modo.upper().removeprefix("MODE_") != "NORMAL"

    # 0.105.0 — o "Acesso ao microfone" do painel rápido é outro `dumpsys`.
    bloqueado, linhas_da_privacidade = _ler_privacidade_do_microfone(
        alvo, adb=str(adb), executor=executor
    )

    return {
        "ok": True,
        "serial": alvo,
        "modo": modo,
        "dispositivos": dispositivos,
        "modo_de_chamada": em_modo_de_chamada,
        "fone_conectado": saida_de_fone,
        "linhas": linhas_de_audio(texto),
        "leitura": texto[:6000],
        # 0.105.0 — por onde a voz do JARVIS sai e por que o microfone cala.
        # `None` é "não li", que é diferente de "está tudo bem".
        "midia_muda": midia["muda"],
        "midia_volume": midia["volume"],
        "midia_max": midia["max"],
        "modo_do_toque": _modo_do_toque(texto),
        "microfone_mudo": _microfone_mudo_no_sistema(texto),
        "microfone_bloqueado": bloqueado,
        "linhas_da_privacidade": linhas_da_privacidade,
        "linhas_da_midia": linhas_da_midia(texto),
    }


# 0.103.1 — a 0.99.16 lia só duas linhas (`mode:` e a primeira `Devices:`), e o
# Android 12+ não imprime nenhuma das duas assim: `mMode=MODE_NORMAL` vem
# dentro de `mAudioModeOwner:`, e `Devices:` é o aparelho de **um** fluxo de
# volume. O resultado era "o áudio está normal" sem ter lido o modo — a leitura
# que o dono receberia agora, automática, seria um falso alívio. Estas funções
# leem os formatos que existem; `_interpretar_audio` só diz "normal" quando
# leu o modo de verdade.
_RE_MODO_DO_AUDIO = (
    re.compile(r"mAudioModeOwner:.*?mMode=(MODE_[A-Z_]+)"),
    re.compile(r"^\s*mMode=(MODE_[A-Z_]+)", re.MULTILINE),
    re.compile(r"^\s*mode:\s*([A-Za-z_]+)\s*$", re.MULTILINE),
)
_RE_DEVICE_INFO = re.compile(r"DeviceInfo:\s*type:\S+\s*\(([^)]+)\)")
_RE_TIPO_DE_DISPOSITIVO = re.compile(r"\btype:([a-z0-9_]+)")
_MARCAS_DE_FONE = (
    "headset",
    "headphone",
    "bluetooth",
    "usb_device",
    "usb_headset",
    "bt_a2dp",
    "bt_sco",
    "ble_headset",
    "ble_speaker",
    "wired_headset",
    "wired_headphone",
    "a2dp",
    "sco_state_connect",
)


def _modo_do_audio(texto: str) -> str:
    """O modo de áudio do aparelho (`MODE_NORMAL`, `MODE_IN_COMMUNICATION`…).

    Vazio quando o `dumpsys` não trouxe nenhuma das linhas conhecidas — e isso
    é diferente de "normal".
    """
    for padrao in _RE_MODO_DO_AUDIO:
        achado = padrao.search(texto)
        if achado:
            return achado.group(1).strip()
    return ""


def _dispositivos_do_audio(texto: str) -> str:
    """O que o aparelho diz que está ligado no áudio, como texto.

    Só estado de conexão: o aparelho de cada fluxo (`Devices:`), a seção
    `Connected devices:` do inventário, o nome do Bluetooth, o fone Bluetooth
    e o estado do SCO.

    0.103.2 — a 0.103.1 também olhava a linha `Current:` de cada fluxo, e o
    print do dono mostrou o estrago: no Android 12+ ela traz **todos** os
    aparelhos para os quais o fluxo guarda volume (ligação: earpiece, speaker,
    bt_sco, bt_sco_hs, bt_a2dp, ble_headset), plugados ou não. O relatório
    dizia "o aparelho acha que há um fone ativo" para um celular sem fone
    nenhum. A lista de dispositivos *disponíveis* do `AudioPolicyManager`
    também fica de fora: é o que o aparelho suporta, não o que está plugado.
    """
    achados: list[str] = []

    def guardar(valor: str) -> None:
        limpo = valor.strip()
        if limpo and limpo.lower() != "null" and limpo not in achados:
            achados.append(limpo)

    for linha in texto.splitlines():
        limpo = linha.strip()
        if limpo.startswith("Devices:"):
            guardar(limpo.split(":", 1)[1])
        elif limpo.startswith("mBluetoothName="):
            nome = limpo.split("=", 1)[1].strip()
            if nome.lower() != "null":
                guardar(f"bluetooth: {nome}")
        elif limpo.startswith("mBluetoothHeadsetDevice:"):
            aparelho = limpo.split(":", 1)[1].strip()
            if aparelho and aparelho.lower() != "null":
                guardar(f"bluetooth headset: {aparelho}")
        elif limpo.startswith("mScoAudioState:"):
            estado = limpo.split(":", 1)[1].strip()
            if estado and "INACTIVE" not in estado.upper():
                guardar(f"sco: {estado}")
        elif "DeviceInfo:" in limpo:
            for tipo in _RE_DEVICE_INFO.findall(limpo):
                guardar(tipo)
        elif limpo.startswith("APM Connected device"):
            for tipo in _RE_TIPO_DE_DISPOSITIVO.findall(limpo):
                guardar(tipo)
    return ", ".join(achados)


# 0.105.0 — a voz do JARVIS no celular não é só o microfone: a fala sai pelo
# volume de **mídia**, e o "Acesso ao microfone" do painel rápido (privacidade
# dos sensores) faz todo app receber silêncio sem erro nenhum — a medição da
# 0.103.1 vê pico 0% e o dono não tem como saber que o botão existe. Estas
# funções leem esses dois fatos; `_interpretar_audio` só afirma o que leu.

_CHAVES_DO_FLUXO = (
    "Muted:",
    "Muted Internally:",
    "Min:",
    "Max:",
    "streamVolume:",
    "Current:",
    "Devices:",
    "Volume Group:",
)
_RE_MODO_DO_TOQUE = re.compile(r"mode \((?:internal|external)\) = ([A-Z_]+)")
_RE_MIC_MUTE = re.compile(
    r"mic mute FromSwitch=(\w+) FromRestrictions=(\w+) FromApi=(\w+) from system=(\w+)",
    re.IGNORECASE,
)
_RE_MUDO_DO_FLUXO = re.compile(r"^Muted:\s*(true|false)", re.IGNORECASE)
_RE_MAX_DO_FLUXO = re.compile(r"^Max:\s*(\d+)")
_RE_VOLUME_DO_FLUXO = re.compile(r"^streamVolume:\s*(-?\d+)")
_RE_PAR_DO_VOLUME = re.compile(r"([0-9a-fA-F]+)\s*\(([^)]*)\):\s*(-?\d+)")
_RE_APARELHO_DO_FLUXO = re.compile(r"([A-Za-z0-9_]+)(?:\(([0-9a-fA-F]+)\))?")
_CODIGO_DO_APARELHO_PADRAO = "40000000"


def _modo_do_toque(texto: str) -> str:
    """`NORMAL`, `SILENT` ou `VIBRATE`; vazio quando o `dumpsys` não trouxe."""
    achado = _RE_MODO_DO_TOQUE.search(texto)
    return achado.group(1).strip().upper() if achado else ""


def _microfone_mudo_no_sistema(texto: str) -> bool | None:
    """O microfone está mudo no sistema? (`mic mute … from system=true`)

    `None` quando a linha não veio: no Android 12+ ela existe, mas um aparelho
    que não a imprima não pode ser dado como "não mudo".
    """
    achado = _RE_MIC_MUTE.search(texto)
    if not achado:
        return None
    return achado.group(4).strip().lower() == "true"


def _bloco_do_fluxo(texto: str, fluxo: str) -> list[str]:
    """As linhas de um fluxo de volume (`- STREAM_MUSIC:`) do `dumpsys audio`."""
    bloco: list[str] = []
    dentro = False
    for linha in texto.splitlines():
        limpo = linha.strip()
        if limpo.startswith("- STREAM_"):
            dentro = limpo.startswith(f"- {fluxo}")
            continue
        if not dentro:
            continue
        if not limpo.startswith(_CHAVES_DO_FLUXO):
            break
        bloco.append(limpo)
    return bloco


def _volume_da_midia(texto: str) -> dict[str, Any]:
    """O volume de mídia do aparelho — por onde a voz do JARVIS sai.

    O aparelho do fluxo manda: `Devices: speaker(2)` com `Current: 2 (speaker):
    7` é o volume que vale. A linha `Current:` traz todos os aparelhos para os
    quais o fluxo guarda volume (a 0.103.2 já aprendeu isso), então o índice do
    aparelho errado não pode ser lido como o volume atual.
    """
    bloco = _bloco_do_fluxo(texto, "STREAM_MUSIC")
    if not bloco:
        return {"muda": None, "volume": None, "max": None}

    muda: bool | None = None
    maximo: int | None = None
    do_fluxo: int | None = None
    padrao: int | None = None
    por_codigo: dict[str, int] = {}
    por_nome: dict[str, int] = {}
    aparelhos = ""
    for linha in bloco:
        achado = _RE_MUDO_DO_FLUXO.match(linha)
        if achado:
            # `Muted Internally:` não casa: a regex exige `Muted:` no início.
            muda = achado.group(1).lower() == "true"
            continue
        achado = _RE_MAX_DO_FLUXO.match(linha)
        if achado:
            maximo = int(achado.group(1))
            continue
        achado = _RE_VOLUME_DO_FLUXO.match(linha)
        if achado:
            do_fluxo = int(achado.group(1))
            continue
        if linha.startswith("Devices:"):
            aparelhos = linha.split(":", 1)[1].strip()
            continue
        if linha.startswith("Current:"):
            for codigo, nome, indice in _RE_PAR_DO_VOLUME.findall(linha):
                if codigo.lower() == _CODIGO_DO_APARELHO_PADRAO:
                    padrao = int(indice)
                else:
                    por_codigo[codigo.lower()] = int(indice)
                    por_nome[nome.strip().lower()] = int(indice)

    volume: int | None = None
    primeiro = _RE_APARELHO_DO_FLUXO.search(aparelhos)
    if primeiro:
        nome, codigo = primeiro.group(1).lower(), (primeiro.group(2) or "").lower()
        if codigo and codigo in por_codigo:
            volume = por_codigo[codigo]
        elif nome in por_nome:
            volume = por_nome[nome]
    if volume is None:
        volume = padrao if padrao is not None else do_fluxo
    return {"muda": muda, "volume": volume, "max": maximo}


# 0.105.0 — os campos são lidos em ordem (`campo=valor`), não por linha
# inteira: o aparelho pode entregar o bloco todo numa linha só, e a leitura por
# linha deixava o dono sem o estado do botão sem dizer por quê.
_RE_CAMPO_DA_PRIVACIDADE = re.compile(
    r"\b(user_id|sensor|toggle_type|state_type|mEnabled|enabled)=([^\s\]\}\[,;]+)"
)
_SENSORES_DE_MICROFONE = {"1", "microphone", "mic"}
_TOGGLE_DO_PAINEL = "1"
_TOGGLE_DE_HARDWARE = "2"
_ESTADOS_DE_PRIVACIDADE_LIGADA = {"1", "enabled", "true"}


def _privacidade_do_microfone(texto: str) -> tuple[bool | None, list[str]]:
    """O `dumpsys sensor_privacy` diz se o microfone está bloqueado para os apps.

    No Android 12+ o texto sai em blocos `sensor=1` (microfone; `2` é a câmera)
    com um ou mais `toggles`: `toggle_type=1` é o botão "Acesso ao microfone"
    do painel rápido, `2` é a chave física. O `state_type` de cada um é
    `1` = ENABLED = **privacidade ligada** (o microfone está bloqueado) ou
    `2` = DISABLED = liberado.

    0.105.0 — os campos são lidos em ordem (`campo=valor`), não por linha
    inteira: o bloco pode vir todo numa linha, e a leitura antiga devolvia
    "não li" para um aparelho que tinha respondido tudo.

    Devolve `(estado, linhas)`: `True` bloqueado, `False` liberado, `None` quando
    o texto não trouxe nenhum bloco de microfone — e as linhas que decidiram,
    para o dono ver a prova.
    """
    sensor = ""
    toggle = ""
    usuario = ""
    leu = False
    bloqueado = False
    linhas: list[str] = []
    for campo, valor in _RE_CAMPO_DA_PRIVACIDADE.findall(texto or ""):
        campo, valor = campo.lower(), valor.strip("\"':").lower()
        if campo == "user_id":
            usuario = valor
        elif campo == "sensor":
            sensor = valor
        elif campo == "toggle_type":
            toggle = valor
        elif campo in {"state_type", "menabled", "enabled"}:
            # Outro usuário (perfil de trabalho) não decide o do dono.
            if sensor not in _SENSORES_DE_MICROFONE or usuario not in {"", "0"}:
                continue
            leu = True
            if valor in _ESTADOS_DE_PRIVACIDADE_LIGADA:
                bloqueado = True
            if campo == "state_type":
                linhas.append(f"sensor={sensor} toggle_type={toggle or '?'} state_type={valor}")
            else:
                # Formato antigo: `mEnabled=true` é a privacidade ligada.
                linhas.append(f"sensor={sensor} enabled={valor}")
    if not leu:
        return None, []
    # 0.105.0 — duas linhas bastam (o botão do painel e a chave física) e
    # deixam lugar, no relatório, para a prova do modo de áudio.
    return bloqueado, linhas[:2]


_RE_SO_PONTUACAO = re.compile(r"^[\s{}\[\](),;]*$")
_RE_CAMPO_SOLTO = re.compile(r"\b(user_id|sensor|toggle_type|state_type|enabled)=", re.IGNORECASE)


def _linhas_cruas_da_privacidade(texto: str, limite: int = 2) -> list[str]:
    """As linhas do que o aparelho respondeu — a prova de "não li".

    0.105.0 — o print do dono mostrou o pedido de conferir o botão sem dizer por
    que o JARVIS não tinha lido. Quando o bloco do microfone não aparece, o que
    sobrou (a mensagem do `dumpsys`, os campos de outro sensor) vai para o
    relatório: sem isso, o dono vê um pedido de conferência e não tem como saber
    se o problema é do aparelho ou da leitura. As linhas com campo vêm primeiro;
    depois, as primeiras que não são só pontuação.
    """
    campos: list[str] = []
    outras: list[str] = []
    for linha in (texto or "").splitlines():
        limpo = " ".join(linha.split())
        if not limpo or _RE_SO_PONTUACAO.match(limpo):
            continue
        alvo = campos if _RE_CAMPO_SOLTO.search(limpo) else outras
        if limpo not in alvo:
            alvo.append(limpo)
    return [f"sensor_privacy: {linha}"[:110] for linha in (campos + outras)[:limite]]


def _ler_privacidade_do_microfone(
    alvo: str, *, adb: str, executor: Callable[[list[str]], tuple[int, str, str]]
) -> tuple[bool | None, list[str]]:
    """Roda o `dumpsys sensor_privacy` (só leitura) e interpreta.

    0.105.0 — quando o aparelho não traz o bloco do microfone (ou o `dumpsys`
    falha), devolve as primeiras linhas cruas: o relatório mostra o que o
    aparelho respondeu, em vez de só dizer que não leu.
    """
    try:
        codigo, saida, erro = executor(
            [str(adb), "-s", alvo, "shell", "dumpsys", "sensor_privacy"]
        )
    except Exception:  # noqa: BLE001 - sem `adb`, sem aparelho, sem serviço
        return None, []
    if codigo != 0:
        return None, [
            f"sensor_privacy: dumpsys falhou (código {codigo})",
            *_linhas_cruas_da_privacidade(erro or saida, 2),
        ]
    estado, linhas = _privacidade_do_microfone(saida or "")
    if estado is None:
        return None, _linhas_cruas_da_privacidade(saida or "")
    return estado, linhas


def linhas_de_audio(texto: str, limite: int = 4) -> list[str]:
    """As linhas do `dumpsys audio` que a leitura usou — a prova do diagnóstico.

    0.103.2 — o relatório da tela passou a mostrar isto: com a conclusão errada
    da 0.103.1, só o texto do dono (`earpiece, speaker, bt_sco, bt_a2dp…`)
    permitia descobrir que a leitura tinha olhado a tabela de volumes.
    """
    modo: list[str] = []
    microfone: list[str] = []
    outros: list[str] = []
    for linha in texto.splitlines():
        limpo = linha.strip()
        if not limpo:
            continue
        if "mMode=" in limpo or limpo.startswith("mode:"):
            alvo = modo
        elif limpo.startswith("mic mute"):
            alvo = microfone
        elif (
            limpo.startswith("Devices:")
            or limpo.startswith("mBluetoothName=")
            or limpo.startswith("mBluetoothHeadsetDevice:")
            or limpo.startswith("mScoAudioState:")
            or "DeviceInfo:" in limpo
        ):
            alvo = outros
        else:
            continue
        if limpo not in modo and limpo not in microfone and limpo not in outros:
            alvo.append(limpo[:110])
    # 0.105.0 — o que prova a conclusão vem primeiro: o modo de áudio (normal,
    # chamada ou comunicação) e o microfone mudo no sistema. No print do dono
    # as quatro linhas da prova eram só `Devices:` e o nome do Bluetooth, e a
    # frase "o áudio está normal" ficava sem a linha que a sustenta.
    return (modo + microfone + outros)[:limite]


def linhas_da_midia(texto: str, limite: int = 3) -> list[str]:
    """As linhas do fluxo de mídia do `dumpsys audio` — a prova da fala.

    A voz do JARVIS sai pelo volume de mídia; quando o dono pergunta por que
    o JARVIS não fala, é este bloco que responde.
    """
    bloco = _bloco_do_fluxo(texto, "STREAM_MUSIC")
    achadas: list[str] = []
    for linha in bloco:
        if linha.startswith(("Muted:", "Current:", "Devices:")) and len(achadas) < limite:
            achadas.append(f"STREAM_MUSIC {linha}"[:110])
    return achadas


def _tem_saida_de_fone(dispositivos: str) -> bool:
    """O que o aparelho listou como ligado tem fone, USB de áudio ou Bluetooth?"""
    baixo = dispositivos.lower()
    return any(marca in baixo for marca in _MARCAS_DE_FONE)


def diagnostico_de_audio_do_celular(
    serial: str = "",
    *,
    rodar: Callable[[list[str]], tuple[int, str, str]] | None = None,
    foco: str = "tudo",
) -> dict[str, Any]:
    """A leitura do `dumpsys audio` já interpretada — o que o dono lê.

    `audio_do_celular` devolve os campos crus; `_interpretar_audio` transforma
    em resumo e passos. Quem só quer o diagnóstico (a rota `/api/voz/falha`,
    0.103.1) chama esta. Continua sendo **só leitura**.

    0.105.0 — `foco` diz a quem o resumo vai: `"microfone"` (o que explica o
    microfone mudo), `"voz"` (o volume de mídia, por onde a fala sai) ou
    `"tudo"` (a skill `celular.audio`). Sem isto, o relatório da fala receberia
    a conclusão do microfone — "o problema está nos apps ou no microfone de
    gravação" —, que não tem nada a ver com a voz que não sai.
    """
    dados = audio_do_celular(serial, rodar=rodar)
    leitura = _interpretar_audio(dados, foco=foco)
    if foco == "voz":
        leitura["linhas"] = list(dados.get("linhas_da_midia") or [])
        return leitura
    linhas = list(dados.get("linhas") or [])
    prova = list(dados.get("linhas_da_privacidade") or [])
    if prova:
        # A prova do `sensor_privacy` é a mais importante quando existe: é ela
        # que diz por que o microfone cala. Fica dentro do limite de 4 linhas.
        linhas = linhas[: max(0, 4 - len(prova))] + prova
    leitura["linhas"] = linhas
    return leitura


def _interpretar_voz_de_saida(dados: dict[str, Any]) -> dict[str, Any]:
    """O que o aparelho diz da **fala** do JARVIS: o volume de mídia.

    A voz do navegador sai pelo canal de mídia. Mudo ou em zero é a causa; um
    volume normal é o que o JARVIS afirma quando leu — e "não consegui ler"
    quando o `dumpsys` não trouxe o bloco.
    """
    if not dados.get("ok"):
        return {
            "ok": False,
            "resumo": (
                "Não consegui ler o áudio do aparelho. Sem `adb` falando com ele, "
                "não dá para dizer nada sobre o volume."
            ),
            "motivo": dados.get("motivo", ""),
        }

    achados: list[str] = []
    passos: list[str] = []
    muda = dados.get("midia_muda")
    volume = dados.get("midia_volume")
    maximo = dados.get("midia_max")
    if muda is True or volume == 0:
        achados.append(
            "O **volume de mídia** do aparelho está mudo ou em zero — e é por ele "
            "que a voz do JARVIS sai."
        )
        passos.append(
            "Aumente o volume de mídia: botão de volume → ⋮ (três pontinhos) → "
            "Multimídia."
        )
    elif volume is not None:
        escala = f" de {maximo}" if isinstance(maximo, int) and maximo > 0 else ""
        achados.append(
            f"O volume de mídia do aparelho está em {volume}{escala} e não está mudo."
        )
    else:
        achados.append("Não consegui ler o volume de mídia do aparelho.")

    modo_do_toque = str(dados.get("modo_do_toque") or "").upper()
    if modo_do_toque in {"SILENT", "VIBRATE"}:
        achados.append("O aparelho está em modo silencioso ou vibrar.")
        passos.append(
            "Tire o aparelho do modo silencioso: botão de volume → modo de som."
        )

    return {
        "ok": True,
        "resumo": " ".join(achados),
        "achados": achados,
        "passos": passos,
        "modo_de_chamada": bool(dados.get("modo_de_chamada")),
        "fone_conectado": bool(dados.get("fone_conectado")),
        "modo_lido": bool(str(dados.get("modo") or "").strip()),
        "microfone_bloqueado": dados.get("microfone_bloqueado"),
        "microfone_mudo": dados.get("microfone_mudo"),
        "midia_muda": muda,
        "midia_volume": volume,
        "linhas": list(dados.get("linhas") or []),
    }


def _interpretar_audio(dados: dict[str, Any], *, foco: str = "tudo") -> dict[str, Any]:
    """Transforma a leitura do `dumpsys` em algo que o dono entende — sem inventar."""
    if foco == "voz":
        return _interpretar_voz_de_saida(dados)
    if not dados.get("ok"):
        return {
            "ok": False,
            "resumo": (
                "Não consegui ler o áudio do aparelho. Sem `adb` falando com ele, "
                "não dá para dizer nada — e chutar aqui é o que faz o dono perder "
                "tempo trocando app por app."
            ),
            "motivo": dados.get("motivo", ""),
        }

    achados: list[str] = []
    passos: list[str] = []
    modo = str(dados.get("modo") or "")
    if dados.get("modo_de_chamada"):
        achados.append(
            f"O áudio está em **modo de chamada** (`{modo}`) sem chamada em curso."
        )
        passos.append(
            "Feche o app de assistente de voz (Bixby, Google, JARVIS aberto na aba do "
            "celular) — e ligue o Bluetooth de novo só depois do teste."
        )
    if dados.get("fone_conectado"):
        achados.append(
            f"O aparelho acha que há um **fone/áudio externo** ativo: `{dados.get('dispositivos')}`."
        )
        passos.append(
            "Se você **não** colocou fone nenhum: tire o que estiver no conector e "
            "limpe a porta USB-C com uma luz e um palito sem ponta. Com fiapo lá "
            "dentro, o Android manda a gravação para um microfone que não existe — "
            "e a ligação continua, porque usa outro caminho."
        )
        # 0.105.0 — o dono confirmou que no A34 o áudio só funciona em chamada.
        # Num aparelho assim, o fone com microfone é a saída, não o problema:
        # mandar tirar um fone que ele colocou de propósito seria conselho errado.
        passos.append(
            "Se você colocou o fone **de propósito** (para usar o microfone dele), o "
            "aparelho está certo em usá-lo: é o microfone do fone que os apps vão ouvir."
        )

    # 0.105.0 — o que a 0.103.2 não olhava: o "Acesso ao microfone" do painel
    # rápido, o microfone mudo no sistema e o volume de mídia (por onde a voz
    # do JARVIS sai). `None` é "não li" — e aí o passo de conferir o botão vai
    # para a lista, em vez de a leitura fingir que está tudo bem.
    bloqueado = dados.get("microfone_bloqueado")
    if bloqueado is True:
        achados.append(
            "O **acesso ao microfone está desligado** no sistema do aparelho: o "
            "botão “Acesso ao microfone” do painel rápido. Com ele desligado, "
            "todo app recebe silêncio — é o que a medição do microfone mostra."
        )
        passos.append(
            "Puxe o painel rápido do celular e ligue **Acesso ao microfone** "
            "(ou Ajustes → Privacidade → Acesso ao microfone)."
        )
    if dados.get("microfone_mudo") is True:
        achados.append(
            "O microfone está **mudo no sistema** (`mic mute … from system=true`)."
        )
        passos.append(
            "Se o aparelho tiver chave ou botão físico de mudo do microfone, "
            "confira que está na posição de ligado."
        )
    midia_muda = dados.get("midia_muda")
    midia_volume = dados.get("midia_volume")
    modo_do_toque = str(dados.get("modo_do_toque") or "").upper()
    # O volume de mídia é assunto da fala, não do microfone: no relatório do
    # microfone ele só entraria como ruído.
    if foco == "tudo":
        if midia_muda is True or midia_volume == 0:
            achados.append(
                "O **volume de mídia** do aparelho está mudo ou em zero — e é por ele "
                "que a voz do JARVIS sai."
            )
            passos.append(
                "Aumente o volume de mídia: botão de volume → ⋮ (três pontinhos) → "
                "Multimídia."
            )
        if modo_do_toque in {"SILENT", "VIBRATE"}:
            passos.append(
                "O aparelho está em modo silencioso ou vibrar; a voz do JARVIS sai "
                "pelo canal de mídia, mas alguns aparelhos zeram a mídia junto."
            )

    # "Normal" só vale quando o modo foi lido. Sem ele, o certo é dizer que não
    # deu para saber — a 0.99.16 dizia "está normal" com o modo vazio.
    leu_o_modo = bool(str(dados.get("modo") or "").strip())
    # O que já foi achado acima explica a falha; o resto é o que ainda falta
    # o dono conferir.
    explicado = bool(achados)
    if not achados and leu_o_modo:
        achados.append(
            "Do lado do sistema, o áudio está normal: **não há fone fantasma nem "
            "modo de chamada preso**. O problema está dentro dos apps (permissão) "
            "ou no microfone de gravação."
        )
    elif not achados:
        achados.append(
            "Não achei fone fantasma, mas **não consegui ler o modo de áudio** "
            "neste aparelho — então não posso dizer que está normal."
        )
    if not explicado:
        # 0.105.0 — o dono não tem o Gravador de Voz da Samsung: o teste que
        # separa "é o aparelho" de "é o app" passa a ser um áudio no WhatsApp.
        passos.append(
            "Grave um áudio de 5 segundos no **WhatsApp** e ouça. Se sair mudo, é "
            "o aparelho — não o JARVIS."
        )
        passos.append(
            "Configurações → Privacidade → Gerenciador de permissões → Microfone: "
            "confirme Chrome e WhatsApp em *Permitir*."
        )
        if bloqueado is None:
            achados.append(
                "Não consegui ler o botão **“Acesso ao microfone”** do painel rápido "
                "neste aparelho."
            )
            # 0.105.0 — o print do dono mostrou este passo duas vezes: a tela já
            # traz o mesmo texto, e `juntarPassos` só tira repetição de texto
            # igual. O texto aqui é o da tela, palavra por palavra.
            passos.append(
                "No painel rápido do celular, confira se **“Acesso ao microfone”** "
                "está ligado. Com ele desligado, todo app recebe silêncio."
            )

    return {
        "ok": True,
        "resumo": " ".join(achados),
        "achados": achados,
        "passos": passos,
        "modo_de_chamada": bool(dados.get("modo_de_chamada")),
        "fone_conectado": bool(dados.get("fone_conectado")),
        "modo_lido": leu_o_modo,
        "microfone_bloqueado": bloqueado if bloqueado is None else bool(bloqueado),
        "microfone_mudo": dados.get("microfone_mudo"),
        "midia_muda": midia_muda,
        "midia_volume": midia_volume,
        # 0.103.2 — a prova: as linhas do `dumpsys` que a leitura usou.
        "linhas": list(dados.get("linhas") or []),
    }
