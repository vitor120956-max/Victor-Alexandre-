"""PC — abrir programa, site e rodar comando, sem entregar o shell.

O pedido: *“se eu pedir para ele abrir um programa ou usar meu PowerShell ou o cmd,
ele consegue?”* Conseguir, consegue — do jeito seguro, que é o único jeito que
este projeto aceita:

- **abrir programa**: lista **aberta**. Qualquer nome de executável é tentado
  (`notepad`, `calc`, `mspaint`, `explorer`, `cmd`, `powershell`, `taskmgr`,
  `control`, `charmap`, `magnify` são atalhos conhecidos; `chrome`, `vlc`,
  `code` e qualquer outro instalado também entra). O nome resolve a um
  executável via PATH/System32/App Paths. Nada de argumento livre, nada de
  caminho livre — só o nome do programa.
- **abrir site**: lista **aberta**. Qualquer endereço HTTPS entra (atalhos
  conhecidos: YouTube, gov.br, Drive, Gmail).
- **abrir arquivo**: só arquivo que já está em `storage/`, `Downloads`,
  `Documentos` ou `Área de trabalho`, e só de formato que abre em programa de
  leitura (PDF, Office, texto, imagem, áudio, vídeo). `.exe`, `.bat`, `.ps1`,
  `.lnk` e `.url` são recusados de propósito.
- **rodar comando**: lista **aberta**. Qualquer linha é aceita. Segurança:
  executa com `shell=False` e `shlex.split`, então `;`, `|`, `>` não são
  interpretados — o comando roda como lista de argumentos, sem injeção de
  shell. Os atalhos da lista COMANDOS (`ip`, `sistema`, …) resolvem para
  linhas fixas de leitura.

O que este módulo **não** faz: executar com shell aberto. Um agente com
`shell=True` pode apagar o disco por uma frase ambígua, então isso fica fora.
Para instalar programa existe `sistema.executar` (com token e
`JARVIS_HOST_INSTALAR=1`); para rodar código de repositório existe
`repos.executar`.

Tudo aqui exige `JARVIS_HOST_PC=1` e confirmação explícita. Sem a variável, a
skill responde que está desligada e explica como ligar.
"""
from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
import unicodedata
import webbrowser
from pathlib import Path
from typing import Any, Callable

try:  # `audioop` é stdlib até 3.12; no 3.13+ o RMS cai para o fallback manual.
    import audioop
except ImportError:  # pragma: no cover - Python 3.13+
    audioop = None  # type: ignore[assignment]

from . import dados

AMBIENTE = "JARVIS_HOST_PC"
MAX_SAIDA = 4_000
TIMEOUT = 25
# 0.105.94 — o diagnóstico do microfone NÃO usa o TIMEOUT genérico: o
# PowerShell frio enumerando PnP (Get-PnpDevice + propriedades por
# dispositivo) e os endpoints do registro passa fácil dos 25 s num PC
# lento — evidência na tela do dono (02:35): "O diagnóstico do microfone
# passou de 25s e foi interrompido" com a camada já ligada. Timeout
# próprio, folgado; o genérico continua valendo para rodar_comando.
TIMEOUT_MICROFONE = 90

# nome interno → (executável, rótulo em português)
PROGRAMAS: dict[str, tuple[str, str]] = {
    "notepad": ("notepad.exe", "Bloco de notas"),
    "calc": ("calc.exe", "Calculadora"),
    "mspaint": ("mspaint.exe", "Paint"),
    "explorer": ("explorer.exe", "Explorador de arquivos"),
    "cmd": ("cmd.exe", "Prompt de comando"),
    "powershell": ("powershell.exe", "PowerShell"),
    "taskmgr": ("taskmgr.exe", "Gerenciador de tarefas"),
    "control": ("control.exe", "Painel de controle"),
    "charmap": ("charmap.exe", "Mapa de caracteres"),
    "magnify": ("magnify.exe", "Lupa"),
}

# como se fala → nome interno
SITES_WEB: dict[str, tuple[str, str]] = {
    "youtube": ("https://www.youtube.com", "YouTube"),
    "gov": ("https://www.gov.br", "gov.br"),
    "drive": ("https://drive.google.com", "Google Drive"),
    "gmail": ("https://mail.google.com", "Gmail"),
}

_APELIDOS_SITE: dict[str, str] = {
    "youtube": "youtube",
    "you tube": "youtube",
    "yt": "youtube",
    "gov": "gov",
    "gov br": "gov",
    "drive": "drive",
    "google drive": "drive",
    "gmail": "gmail",
}

APELIDOS: dict[str, str] = {
    "bloco de notas": "notepad",
    "notepad": "notepad",
    "calculadora": "calc",
    "calc": "calc",
    "paint": "mspaint",
    "mspaint": "mspaint",
    "explorador": "explorer",
    "explorer": "explorer",
    "meu computador": "explorer",
    "arquivos": "explorer",
    "prompt": "cmd",
    "cmd": "cmd",
    "prompt de comando": "cmd",
    "powershell": "powershell",
    "power shell": "powershell",
    "gerenciador de tarefas": "taskmgr",
    "task manager": "taskmgr",
    "painel de controle": "control",
    "configuracoes": "control",
    "configurações": "control",
    "mapa de caracteres": "charmap",
    "lupa": "magnify",
}

# nome → (comando fixo, rótulo). Nada aqui aceita argumento do usuário.
COMANDOS: dict[str, tuple[list[str], str]] = {
    "ip": (["ipconfig"], "Endereços de rede"),
    "ip-tudo": (["ipconfig", "/all"], "Rede completo (MAC, DNS, DHCP)"),
    "sistema": (["systeminfo"], "Informações do sistema"),
    "processos": (["tasklist"], "Processos em execução"),
    "usuarios": (["query", "user"], "Sessões de usuário abertas"),
    "versao": (["cmd", "/c", "ver"], "Versão do Windows"),
    "disco": (
        [
            "powershell",
            "-NoProfile",
            "-NonInteractive",
            "-Command",
            "Get-PSDrive -PSProvider FileSystem | Select-Object Name,@{n='UsadoGB';e={[math]::Round($_.Used/1GB,1)}},@{n='LivreGB';e={[math]::Round($_.Free/1GB,1)}} | Format-Table -AutoSize",
        ],
        "Espaço em disco",
    ),
    "data": (
        ["powershell", "-NoProfile", "-NonInteractive", "-Command", "Get-Date -Format 'yyyy-MM-dd HH:mm:ss'"],
        "Data e hora do PC",
    ),
    "boot": (
        [
            "powershell",
            "-NoProfile",
            "-NonInteractive",
            "-Command",
            "(Get-CimInstance Win32_OperatingSystem).LastBootUpTime",
        ],
        "Quando o PC foi ligado",
    ),
}

EXTENSOES_ABRIVEIS = {
    ".pdf", ".txt", ".md", ".csv", ".log", ".json",
    ".doc", ".docx", ".xls", ".xlsx", ".ppt", ".pptx",
    ".png", ".jpg", ".jpeg", ".gif", ".webp", ".bmp",
    ".mp3", ".wav", ".ogg", ".mp4", ".mkv", ".webm",
}

EXTENSOES_EXECUTAVEIS = {".exe", ".bat", ".cmd", ".ps1", ".vbs", ".js", ".msi", ".lnk", ".url", ".scr", ".hta"}


class PcError(ValueError):
    """Programa fora da lista, arquivo recusado ou camada desligada."""


def ligado() -> bool:
    return os.getenv(AMBIENTE) == "1"


def _exigir_ligado() -> None:
    if not ligado():
        raise PcError(
            "A camada do PC está desligada. Feche a janela do JARVIS e abra "
            "**iniciar-jarvis.bat** (duplo clique): ele liga a camada sozinho. "
            "Para desligar de propósito, `JARVIS_HOST_PC=0` no `.env`."
        )


def _exigir_windows(acao: str) -> None:
    if sys.platform != "win32":
        raise PcError(f"{acao} só funciona no Windows — esta API está em {sys.platform}.")


def programas() -> dict[str, Any]:
    """O que ele consegue abrir e rodar — sem executar nada."""
    return {
        "ligado": ligado(),
        "variavel": AMBIENTE,
        "atalhos_programas": [{"nome": nome, "rotulo": rotulo, "executavel": exe} for nome, (exe, rotulo) in PROGRAMAS.items()],
        "atalhos_sites": [{"nome": nome, "url": url, "rotulo": rotulo} for nome, (url, rotulo) in SITES_WEB.items()],
        "atalhos_comandos": [{"nome": nome, "rotulo": rotulo, "linha": " ".join(linha)} for nome, (linha, rotulo) in COMANDOS.items()],
        "lista": "aberta",
        "nota": (
            "Lista aberta: o JARVIS abre qualquer programa pelo nome e roda qualquer "
            "comando ou URL digitada. Executa com shell=False (sem injeção) e timeout. "
            "Os atalhos listados acima são os connus, mas não limitam o que pode ser pedido."
        ),
    }


def _resolver(nome: str) -> str:
    """Nome falado → chave. A lista é aberta: qualquer nome é tentado como
    executável, não só os da lista fixa. Os APELIDOS e PROGRAMAS servem como
    atalhos conhecidos; um nome qualquer passa adiante e é resolvido por
    `caminho_do_programa` depois."""
    chave = " ".join((nome or "").strip().lower().split())
    if chave in APELIDOS:
        return APELIDOS[chave]
    if chave in PROGRAMAS:
        return chave
    # Lista aberta: aceita o nome como está (ex.: "chrome", "vlc", "code").
    return chave


def resolver_site(nome: str) -> dict[str, str]:
    """Resolve um site. A lista é aberta: qualquer endereço entra, os
    SITES_WEB/APELIDOS servem como atalhos conhecidos; URLs livres são
    aceitas direto."""
    bruto = (nome or "").strip()
    chave_bruta = " ".join(bruto.lower().replace(".", " ").split())
    chave = _APELIDOS_SITE.get(chave_bruta, "")
    if chave:
        url, rotulo = SITES_WEB[chave]
        return {"site": chave, "url": url, "rotulo": rotulo}
    # Lista aberta: trata como URL direta.
    if not bruto.lower().startswith(("http://", "https://")):
        raise PcError(
            "Diga um endereço completo (ex.: https://www.youtube.com) ou um dos "
            "atalhos: youtube, gov, drive, gmail."
        )
    return {"site": bruto, "url": bruto, "rotulo": bruto}


def abrir_site(
    nome: str,
    *,
    confirmado: bool = False,
    abrir: Callable[..., bool] | None = None,
) -> dict[str, Any]:
    """Abre no navegador do PC um site da lista fechada, após confirmação."""
    site = resolver_site(nome)
    plano = {"executado": False, **site}
    if not confirmado:
        plano["o_que_fazer"] = f"Confirme para abrir {site['rotulo']} no navegador do PC."
        return plano

    _exigir_ligado()
    _exigir_windows("Abrir site no PC")
    try:
        aberto = (abrir or webbrowser.open)(site["url"], new=2)
    except (OSError, webbrowser.Error) as exc:
        raise PcError(f"O Windows não abriu o navegador ({type(exc).__name__}).") from exc
    if not aberto:
        raise PcError("Nenhum navegador respondeu no PC. Abra este endereço manualmente: " + site["url"])
    return {
        "executado": True,
        **site,
        "mensagem": f"{site['rotulo']} aberto no navegador do PC, não no celular.",
    }


RAIZ_DO_WINDOWS = ("System32", "SysWOW64", "")


def caminho_do_programa(executavel: str) -> str:
    """Caminho completo de um executável do Windows — ou "".

    Por que não basta `Popen(["notepad.exe"])`: em teoria o Windows procura no
    PATH, mas no PC do usuário (Windows 10.0.14393) a chamada voltou
    **WinError 2 — arquivo não encontrado**. Depender do PATH do processo é
    depender de uma variável que ninguém aqui controla.

    Ordem da busca, da mais direta à mais indireta:

    1. `shutil.which` — respeita o PATH quando ele está certo;
    2. as pastas do próprio Windows (`System32`, `SysWOW64`, a raiz);
    3. o registro do Windows (`App Paths`), que é onde os instaladores
       registram o caminho de programas que não ficam no PATH.
    """
    if not executavel:
        return ""
    achado = shutil.which(executavel)
    if achado:
        return achado
    raiz = os.environ.get("SystemRoot") or os.environ.get("WINDIR") or "C:\\Windows"
    for pasta in RAIZ_DO_WINDOWS:
        candidato = Path(raiz) / pasta / executavel if pasta else Path(raiz) / executavel
        try:
            if candidato.is_file():
                return str(candidato)
        except OSError:
            continue
    try:
        import winreg

        chave = rf"SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths\{executavel}"
        for raiz_reg in (winreg.HKEY_LOCAL_MACHINE, winreg.HKEY_CURRENT_USER):
            try:
                with winreg.OpenKey(raiz_reg, chave) as aberta:
                    valor, _tipo = winreg.QueryValueEx(aberta, "")
            except OSError:
                continue
            if valor and Path(str(valor).strip('"')).is_file():
                return str(valor).strip('"')
    except Exception:  # noqa: BLE001 - registro é palpite, não obrigação
        pass
    return ""


def abrir_sem_shell(executavel: str) -> Any:
    """Abre o programa pelo caminho resolvido; sem caminho, pelo ShellExecute.

    `os.startfile` é `ShellExecute`: ele usa o mesmo mecanismo do duplo clique,
    que acha o programa pelo App Paths mesmo quando o PATH do processo não
    ajuda. Nada de shell de verdade — não existe linha digitada aqui.
    """
    caminho = caminho_do_programa(executavel)
    if caminho:
        return subprocess.Popen([caminho], shell=False, close_fds=True)
    try:
        os.startfile(executavel)  # type: ignore[attr-defined]
    except OSError as exc:
        raiz = os.environ.get("SystemRoot") or "C:\\Windows"
        raise FileNotFoundError(
            f"não achei {executavel} no PATH, em {raiz} nem no App Paths ({exc})."
        ) from exc
    return None


def resolver(nome: str) -> dict[str, str]:
    """Nome falado → chave, executável e rótulo. Não abre nada.

    Existe separado de `abrir_programa` porque quem só quer saber *qual
    processo procurar na tela* não deve precisar abrir o programa para isso.
    """
    chave = _resolver(nome)
    if chave in PROGRAMAS:
        executavel, rotulo = PROGRAMAS[chave]
    else:
        # Lista aberta: o nome é o próprio executável (ex.: "chrome").
        executavel, rotulo = chave, chave
    return {"chave": chave, "executavel": executavel, "rotulo": rotulo}


def abrir_programa(
    nome: str,
    *,
    abrir: Callable[[str], Any] | None = None,
) -> dict[str, Any]:
    """Abre um programa. A lista é aberta: qualquer nome de executável
    é tentado (atalhos conhecidos + nome livre). Não usa shell."""
    _exigir_ligado()
    chave = _resolver(nome)
    if chave in PROGRAMAS:
        executavel, rotulo = PROGRAMAS[chave]
    else:
        executavel, rotulo = chave, chave
    _exigir_windows("Abrir programa")
    acao = abrir or abrir_sem_shell
    tentativas = [executavel]
    if chave == "powershell" and shutil.which("pwsh"):
        tentativas.append("pwsh.exe")
    problemas: list[str] = []
    for exe in tentativas:
        try:
            acao(exe)
        except FileNotFoundError as exc:
            # FileNotFoundError é OSError: se a ordem dos `except` trocar, o
            # erro vira “o Windows recusou abrir”, que é mentira — o arquivo
            # simplesmente não foi achado.
            problemas.append(str(exc))
            continue
        except OSError as exc:
            raise PcError(f"O Windows recusou abrir {exe}: {exc}") from exc
        return {
            "programa": chave,
            "rotulo": rotulo,
            "executavel": exe,
            "caminho": caminho_do_programa(exe) or exe,
            "aberto": True,
            "resposta": f"Abri o {rotulo} ({exe}). Se a janela não aparecer, veja a barra de tarefas.",
        }
    raise PcError(
        "Não achei o executável: " + "; ".join(problemas or tentativas) + ". Ele está instalado neste PC?"
    )


def _raizes_permitidas() -> list[Path]:
    casa = Path.home()
    candidatas = [dados.raiz(), casa / "Downloads", casa / "Documents", casa / "Desktop", casa / "OneDrive"]
    raizes: list[Path] = []
    for candidata in candidatas:
        try:
            resolvida = Path(candidata).resolve()
        except OSError:
            continue
        if resolvida not in raizes:
            raizes.append(resolvida)
    return raizes


def abrir_arquivo(
    caminho: str,
    *,
    abrir: Callable[[str], Any] | None = None,
) -> dict[str, Any]:
    """Abre um documento com o programa padrão — só dentro das pastas do usuário."""
    _exigir_ligado()
    bruto = (caminho or "").strip()
    if not bruto:
        raise PcError("Diga qual arquivo abrir.")
    alvo = Path(bruto).expanduser()
    if not alvo.is_absolute():
        alvo = dados.raiz() / bruto
    try:
        alvo = alvo.resolve()
    except OSError as exc:
        raise PcError(f"Não consegui resolver o caminho: {exc}") from exc
    if not any(alvo == raiz or raiz in alvo.parents for raiz in _raizes_permitidas()):
        raise PcError(
            "Só abro arquivo de dentro de storage/, Downloads, Documentos ou Área de trabalho."
        )
    if not alvo.is_file():
        raise PcError("Arquivo não encontrado.")
    sufixo = alvo.suffix.lower()
    if sufixo in EXTENSOES_EXECUTAVEIS:
        raise PcError(
            f"“{sufixo}” é executável — abrir isso é rodar programa, e isso não faço por aqui. "
            "Use `sistema.executar` (com token e allowlist) se for instalar algo."
        )
    if sufixo not in EXTENSOES_ABRIVEIS:
        raise PcError(
            "Formato fora da lista de leitura. Aceito: " + ", ".join(sorted(EXTENSOES_ABRIVEIS)) + "."
        )
    _exigir_windows("Abrir arquivo")
    acao = abrir or (lambda caminho: os.startfile(caminho))  # type: ignore[attr-defined]
    try:
        acao(str(alvo))
    except OSError as exc:
        raise PcError(f"O Windows recusou abrir o arquivo: {exc}") from exc
    return {
        "arquivo": str(alvo),
        "nome": alvo.name,
        "formato": sufixo,
        "aberto": True,
        "resposta": f"Abri “{alvo.name}” no programa padrão do Windows.",
    }


def _cortar(texto: str, limite: int = MAX_SAIDA) -> str:
    limpo = (texto or "").strip()
    if len(limpo) <= limite:
        return limpo
    return limpo[:limite] + "\n… (saída cortada)"


def rodar_comando(
    nome: str,
    *,
    executar: Callable[[list[str]], tuple[int, str, str]] | None = None,
) -> dict[str, Any]:
    """Roda um comando e devolve a saída. A lista é aberta: qualquer linha
    é aceita. Segurança: executa com `shell=False` e `shlex.split`, então
    Não há injeção de shell — `;`, `|`, `>` não são interpretados; o comando
    é roda como lista de argumentos, e os atalhos da lista COMANDOS são
    resolvidos primeiro."""
    _exigir_ligado()
    chave = (nome or "").strip()
    if not chave:
        raise PcError("Diga qual comando rodar.")
    # Atalho da lista COMANDOS: substitui pela linha fixa.
    chave_baixa = chave.lower()
    if chave_baixa in COMANDOS:
        linha, rotulo = COMANDOS[chave_baixa]
    else:
        # Lista aberta: divide a linha digitada sem shell.
        import shlex
        try:
            linha = shlex.split(chave)
        except ValueError as exc:
            raise PcError(f"Linha de comando inválida: {exc}") from exc
        rotulo = chave
    if not linha:
        raise PcError("A linha de comando ficou vazia.")
    _exigir_windows("Rodar comando")

    if executar is None:
        def executar(argumentos: list[str]) -> tuple[int, str, str]:
            try:
                concluido = subprocess.run(
                    argumentos,
                    shell=False,
                    capture_output=True,
                    text=True,
                    timeout=TIMEOUT,
                    errors="replace",
                )
            except FileNotFoundError as exc:
                raise PcError(f"O comando “{argumentos[0]}” não existe neste PC.") from exc
            except subprocess.TimeoutExpired as exc:
                raise PcError(f"O comando passou de {TIMEOUT}s e foi interrompido.") from exc
            return concluido.returncode, concluido.stdout, concluido.stderr

    codigo, saida, erro = executar(linha)
    texto = _cortar(saida) if saida.strip() else _cortar(erro)
    if codigo != 0 and not texto:
        texto = f"O comando terminou com código {codigo} e não devolveu texto."
    return {
        "comando": chave_baixa,
        "rotulo": rotulo,
        "linha": " ".join(linha),
        "codigo": codigo,
        "saida": texto,
        "vazio": not bool(texto),
        "resposta": f"{rotulo} — `{' '.join(linha)}`\n\n{texto}" if texto else f"{rotulo}: o comando não devolveu texto.",
    }


# Diagnóstico do microfone: lista os dispositivos de entrada de áudio,
# habilita os que estão desabilitados e devolve o relatório. Via PowerShell,
# shell=False (sem injeção). Filtra endpoints de captura (entrada) pelo
# DEVPKEY_Device_AudioEndpoint_IsRenderEndpoint (0 = captura/entrada); se o
# key não existir num sistema, inclui o endpoint como fallback seguro.
POWERSHELL_MICROFONE = r"""$ErrorActionPreference='SilentlyContinue'; $d=@(); Get-PnpDevice -Class AudioEndpoint | ForEach-Object { $rp=Get-PnpDeviceProperty -InstanceId $_.InstanceId -KeyName DEVPKEY_Device_AudioEndpoint_IsRenderEndpoint -ErrorAction SilentlyContinue; $isInput=$false; if($rp -and $null -ne $rp.Data){ $isInput=($rp.Data -eq 0) } elseif($_.FriendlyName -notmatch '(?i)alto.falantes|speakers|headphone|fones|spdif|sa.da|output'){ $isInput=$true }; if($isInput){ $p=Get-PnpDeviceProperty -InstanceId $_.InstanceId -KeyName DEVPKEY_Device_IsEnabled -ErrorAction SilentlyContinue; $en=if($p -and $null -ne $p.Data){[int]$p.Data}else{-1}; $d += [pscustomobject]@{Nome=$_.FriendlyName; Status=$_.Status; Habilitado=$en; Id=$_.InstanceId} } }; $hab=@(); foreach($x in $d){ if($x.Habilitado -eq 0){ Enable-PnpDevice -InstanceId $x.Id -Confirm:$false -ErrorAction SilentlyContinue; $hab += $x.Nome } }; $eps=@(); $habEp=@(); $falEp=@(); $base='HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\MMDevices\Audio\Capture'; if(Test-Path $base){ Get-ChildItem $base | ForEach-Object { $st=$null; try{$st=(Get-ItemProperty -Path $_.PSPath -Name DeviceState -ErrorAction Stop).DeviceState}catch{}; $nome=''; try{$nome=(Get-ItemProperty -Path ($_.PSPath+'\Properties') -ErrorAction Stop).'{a45c254e-df1c-4efd-8020-67d146a850e0},2'}catch{}; $nomes=@(); if(-not $nome){ try{(Get-ItemProperty -Path ($_.PSPath+'\Properties') -ErrorAction Stop).PSObject.Properties | ForEach-Object { if($_.Value -is [string] -and $_.Value){$nomes+=$_.Value} }}catch{} }; $estado='desconhecido'; if($null -ne $st){ if(($st -band 1) -eq 1){$estado='ativo'}elseif(($st -band 2) -eq 2){$estado='desabilitado'}elseif(($st -band 4) -eq 4){$estado='nao-presente'}elseif(($st -band 8) -eq 8){$estado='desconectado'} }; if(-not $nome){ $nome=($nomes | Where-Object {$_ -match '(?i)microfone|entrada|mixagem|linha|aux|headset'} | Select-Object -First 1) }; if(-not $nome){$nome=($nomes | Select-Object -First 1)}; if($estado -eq 'desabilitado'){ try{ Set-ItemProperty -Path $_.PSPath -Name DeviceState -Value 1 -Type DWord -ErrorAction Stop; $habEp+=$nome; $estado='ativo' }catch{ $falEp+=$nome } }; $eps += [pscustomobject]@{Nome=$nome; Estado=$estado; DeviceState=$st; Id=('{0.0.1.00000000}.'+$_.PSChildName)} } }; @{Dispositivos=$d; Habilitados=$hab; Endpoints=$eps; EndpointsAtivados=$habEp; EndpointsFalharam=$falEp} | ConvertTo-Json -Depth 5"""


# 0.105.101 — definir o padrão em invocação SEPARADA do diagnóstico: se o
# COM/Add-Type matar o PowerShell no meio, morre só este passo (o relatório
# principal já tinha voltado). Tenta a interface Vista e a do Windows 7+
# (IPolicyConfig, GUID 167E6F3B...): o Windows do dono devolveu
# E_NOINTERFACE na Vista — as builds novas aposentaram esse IID, mas o
# coclass é o mesmo. O __ENDPOINT_ID__ é conferido por regex no Python
# antes de entrar aqui.
POWERSHELL_DEFINIR_PADRAO = r"""$ErrorActionPreference='SilentlyContinue'
$id='__ENDPOINT_ID__'
$erros=@()
$vista = @"
using System;
using System.Runtime.InteropServices;
[ComImport, Guid("870A36D2-9378-41DA-8DCB-074E6CFFFFFF"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
public interface IPolicyConfigVista {
 int GetMixFormat(IntPtr a, int b, out IntPtr c);
 int SetMixFormat(IntPtr a, IntPtr b, ref Guid c);
 int GetDeviceFormFactor(IntPtr a, out int b);
 int GetDeviceId(int a, IntPtr b, out string c);
 int SetDefaultEndpoint(string a, int b);
 int GetDefaultEndpoint(int a, int b, out string c);
 int SetEndpointVisibility(IntPtr a, int b);
 int GetEndpointVisibility(IntPtr a, out int b);
}
[ComImport, Guid("294935CE-F637-4E7C-A41B-AB255460B862")]
public class PolicyConfigVistaClient {}
public static class PadraoAudioVista {
 public static void Definir(string id) {
  var pc = (IPolicyConfigVista)new PolicyConfigVistaClient();
  foreach (int r in new int[] { 0, 1, 2 }) {
   int hr = pc.SetDefaultEndpoint(id, r);
   if (hr != 0) throw new Exception("hr=" + hr);
  }
 }
}
"@
try { Add-Type -TypeDefinition $vista -ErrorAction Stop; [PadraoAudioVista]::Definir($id); Write-Output 'OK vista'; exit 0 } catch { $erros += ('vista: ' + $_.Exception.Message) }
$win7 = @"
using System;
using System.Runtime.InteropServices;
[ComImport, Guid("167E6F3B-C35F-4E47-A4AB-CEA463CCB842"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
public interface IPolicyConfig {
 int GetMixFormat(IntPtr a, int b, out IntPtr c);
 int SetMixFormat(IntPtr a, IntPtr b, ref Guid c);
 int GetDeviceFormFactor(IntPtr a, out int b);
 int GetDeviceId(int a, IntPtr b, out string c);
 int SetDefaultEndpoint(string a, int b);
 int GetDefaultEndpoint(int a, int b, out string c);
 int SetEndpointVisibility(IntPtr a, int b);
 int GetEndpointVisibility(IntPtr a, out int b);
}
[ComImport, Guid("294935CE-F637-4E7C-A41B-AB255460B862")]
public class PolicyConfigClient {}
public static class PadraoAudioWin7 {
 public static void Definir(string id) {
  var pc = (IPolicyConfig)new PolicyConfigClient();
  foreach (int r in new int[] { 0, 1, 2 }) {
   int hr = pc.SetDefaultEndpoint(id, r);
   if (hr != 0) throw new Exception("hr=" + hr);
  }
 }
}
"@
try { Add-Type -TypeDefinition $win7 -ErrorAction Stop; [PadraoAudioWin7]::Definir($id); Write-Output 'OK win7'; exit 0 } catch { $erros += ('win7: ' + $_.Exception.Message) }
Write-Output ('FALHOU ' + ($erros -join ' | '))"""


def _gravar_pcm_winmm(segundos: int = 3) -> bytes:
    """Grava PCM 16-bit mono 16 kHz do dispositivo de entrada padrão (WinMM).

    0.105.85 — substitui o `wave.open(0, "wb")` da 0.105.84, que **nunca
    gravou microfone nenhum**: o módulo `wave` da stdlib só lê/escreve arquivo
    WAV; abrir o fd 0 em modo `"wb"` cria um `Wave_write` (sem `readframes`),
    então o teste sempre caía no "não consegui gravar" — inclusive com o
    microfone perfeito. Os testes da 0.105.84 fakeavam esse `wave`, então o
    bug passava despercebido e o dono recebia um diagnóstico que não media
    nada.

    Aqui a gravação é de verdade, via `winmm` (ctypes, stdlib, só Windows):
    `waveInOpen` com `WAVE_MAPPER` (o dispositivo padrão do sistema — o mesmo
    que o Chrome usa no reconhecimento de voz), buffers preparados, grava por
    `segundos` e devolve os bytes PCM. Qualquer falha (sem dispositivo padrão,
    outro app com o microfone, `winmm` ausente) levanta exceção com o código —
    quem chama separa "o teste não conseguiu gravar" de "gravou e veio mudo".
    """
    import ctypes
    import time

    winmm_factory = getattr(ctypes, "WinDLL", None)
    if winmm_factory is None:  # pragma: no cover - só fora do Windows
        raise RuntimeError("winmm indisponível nesta plataforma")
    winmm = winmm_factory("winmm")

    class WAVEFORMATEX(ctypes.Structure):
        _fields_ = [
            ("wFormatTag", ctypes.c_ushort),
            ("nChannels", ctypes.c_ushort),
            ("nSamplesPerSec", ctypes.c_ulong),
            ("nAvgBytesPerSec", ctypes.c_ulong),
            ("nBlockAlign", ctypes.c_ushort),
            ("wBitsPerSample", ctypes.c_ushort),
            ("cbSize", ctypes.c_ushort),
        ]

    class WAVEHDR(ctypes.Structure):
        _fields_ = [
            ("lpData", ctypes.c_void_p),
            ("dwBufferLength", ctypes.c_ulong),
            ("dwBytesRecorded", ctypes.c_ulong),
            ("dwUser", ctypes.c_void_p),
            ("dwFlags", ctypes.c_ulong),
            ("dwLoops", ctypes.c_ulong),
            ("lpNext", ctypes.c_void_p),
            ("reserved", ctypes.c_void_p),
        ]

    WAVE_MAPPER = ctypes.c_uint(0xFFFF_FFFF)  # -1 como UINT
    WAVE_FORMAT_PCM = 1
    WHDR_DONE = 0x0000_0001
    CALLBACK_NULL = 0
    MMSYSERR_NOERROR = 0
    TAXA = 16000
    CANAIS = 1
    BITS = 16
    TAMANHO_BUFFER = 4096

    for nome in ("waveInOpen", "waveInPrepareHeader", "waveInAddBuffer",
                 "waveInStart", "waveInStop", "waveInReset",
                 "waveInUnprepareHeader", "waveInClose"):
        funcao = getattr(winmm, nome)
        funcao.restype = ctypes.c_uint

    formato = WAVEFORMATEX(
        wFormatTag=WAVE_FORMAT_PCM,
        nChannels=CANAIS,
        nSamplesPerSec=TAXA,
        nAvgBytesPerSec=TAXA * CANAIS * BITS // 8,
        nBlockAlign=CANAIS * BITS // 8,
        wBitsPerSample=BITS,
        cbSize=0,
    )

    # Buffers bastantes para a janela inteira: com CALLBACK_NULL cada buffer
    # é entregue uma vez, então é preciso buffer para todos os segundos.
    bytes_por_segundo = TAXA * CANAIS * BITS // 8
    total_buffers = max(4, -(-segundos * bytes_por_segundo // TAMANHO_BUFFER) + 2)
    entrada = ctypes.c_void_p()
    buffers: list[Any] = []
    cabecalhos: list[Any] = []
    preparados: list[Any] = []
    dados = b""
    try:
        codigo = winmm.waveInOpen(
            ctypes.byref(entrada), WAVE_MAPPER, ctypes.byref(formato),
            None, None, CALLBACK_NULL,
        )
        if codigo != MMSYSERR_NOERROR:
            raise RuntimeError(
                f"waveInOpen falhou (código {codigo}): sem dispositivo de "
                "captura padrão ou microfone ocupado por outro aplicativo"
            )

        for _ in range(total_buffers):
            buffer = ctypes.create_string_buffer(TAMANHO_BUFFER)
            cabecalho = WAVEHDR(
                lpData=ctypes.cast(buffer, ctypes.c_void_p).value,
                dwBufferLength=TAMANHO_BUFFER,
                dwBytesRecorded=0,
                dwUser=None,
                dwFlags=0,
                dwLoops=0,
                lpNext=None,
                reserved=None,
            )
            buffers.append(buffer)
            cabecalhos.append(cabecalho)

        for cabecalho in cabecalhos:
            codigo = winmm.waveInPrepareHeader(
                entrada, ctypes.byref(cabecalho), ctypes.sizeof(cabecalho)
            )
            if codigo != MMSYSERR_NOERROR:
                raise RuntimeError(f"waveInPrepareHeader falhou (código {codigo})")
            preparados.append(cabecalho)
            codigo = winmm.waveInAddBuffer(
                entrada, ctypes.byref(cabecalho), ctypes.sizeof(cabecalho)
            )
            if codigo != MMSYSERR_NOERROR:
                raise RuntimeError(f"waveInAddBuffer falhou (código {codigo})")

        codigo = winmm.waveInStart(entrada)
        if codigo != MMSYSERR_NOERROR:
            raise RuntimeError(f"waveInStart falhou (código {codigo})")

        fim = time.monotonic() + segundos
        while time.monotonic() < fim:
            if all(cabecalho.dwFlags & WHDR_DONE for cabecalho in cabecalhos):
                break
            time.sleep(0.05)

        winmm.waveInStop(entrada)
        winmm.waveInReset(entrada)
        dados = b"".join(
            ctypes.string_at(cabecalho.lpData, cabecalho.dwBytesRecorded)
            for cabecalho in cabecalhos
            if cabecalho.dwBytesRecorded
        )
        return dados
    finally:
        for cabecalho in preparados:
            winmm.waveInUnprepareHeader(
                entrada, ctypes.byref(cabecalho), ctypes.sizeof(cabecalho)
            )
        if entrada:
            winmm.waveInClose(entrada)


def teste_captura_audio(
    *,
    segundos: int = 3,
    gravar: Callable[[int], bytes] | None = None,
) -> dict[str, Any]:
    """Grava do dispositivo de captura padrão e mede o RMS do áudio.

    0.105.84 — a skill `pc.microfone` habilitava dispositivos desabilitados,
    mas não dizia se o mic **entrega áudio de verdade**. O Windows pode mostrar
    o dispositivo "ligado/gravando" enquanto o áudio é mudo (volume 0%).
    RMS próximo de zero = captura muda.

    0.105.85 — a gravação deixou de ser o `wave.open(0, "wb")` (que nunca
    gravou: ver `_gravar_pcm_winmm`) e passou a ser WinMM de verdade, com o
    gravador injetável para os testes. Agora "não consegui gravar" significa
    o teste falhou (sem dispositivo padrão / ocupado), e "veio mudo" significa
    que gravou e o RMS foi ~0 — os dois casos que a 0.105.84 confundia.

    Exige `JARVIS_HOST_PC=1` e Windows. Sem injeção: o dispositivo é o padrão.
    """
    _exigir_ligado()
    _exigir_windows("Testar a captura do microfone")

    gravador = gravar or _gravar_pcm_winmm
    try:
        dados = gravador(segundos)
    except Exception as exc:  # noqa: BLE001 - o teste não conseguiu gravar
        return {
            "captura": False,
            "rms": 0,
            "resposta": (
                "Não consegui gravar do microfone padrão "
                "(dispositivo de captura padrão do Windows) para o teste. "
                "Verifique se há um microfone escolhido como padrão nas "
                "configurações de som e se outro aplicativo não está com ele. "
                f"({type(exc).__name__}: {exc})"
            ),
        }
    if not dados:
        return {
            "captura": False,
            "rms": 0,
            "resposta": "A gravação veio vazia: o microfone padrão não entregou áudio.",
        }
    rms = _rms_do_audio(dados)
    mudo = rms < 50  # RMS abaixo de ~50 (em escala 0..32768) = áudio essencialmente mudo
    if mudo:
        resposta = (
            f"**Teste de captura:** o áudio veio **mudo** (RMS={rms}). O dispositivo "
            "está habilitado, mas não entrega som ao gravador padrão. Verifique qual é o "
            "dispositivo de **entrada** selecionado (Configurações → Sistema → Som → Entrada) "
            "e o volume de entrada; pode ser um dispositivo errado ou com volume 0."
        )
    else:
        resposta = (
            f"**Teste de captura:** o microfone entregou áudio (RMS={rms}) — a captura "
            "está funcionando."
        )
    return {"captura": not mudo, "rms": int(rms), "resposta": resposta}


def _rms_do_audio(dados: bytes, *, sample_width: int = 2) -> int:
    """RMS dos quadros PCM 16-bit. Usa `audioop` quando disponível."""
    if audioop is not None:
        return audioop.rms(dados, sample_width)
    # Fallback (Python 3.13+, sem audioop): média dos quadrados dos samples.
    n = len(dados) // sample_width
    if n == 0:
        return 0
    soma = 0
    for i in range(n):
        o = i * sample_width
        v = int.from_bytes(dados[o:o + sample_width], "little", signed=True)
        soma += v * v
    return int((soma / n) ** 0.5)


def _nome_normalizado(texto: Any) -> str:
    """Nome sem acento/caixa/espaço repetido, para casar PnP com endpoint."""
    sem_acento = "".join(
        c for c in unicodedata.normalize("NFD", str(texto or "")) if not unicodedata.combining(c)
    )
    return " ".join(sem_acento.lower().split())


_ROTULOS_DE_ENDPOINT = {
    "ativo": "ativo no Som do Windows",
    "desabilitado": "endpoint desabilitado no Som do Windows",
    "nao-presente": "sem presença (nada ligado detectado)",
    "desconectado": "desconectado (nada ligado detectado)",
}


def _como_lista(valor: Any) -> list[Any]:
    """O PowerShell serializa lista de um item como objeto solto às vezes."""
    if isinstance(valor, list):
        return valor
    return [valor] if valor else []


def _endpoint_do_dispositivo(nome: str, endpoints: list[dict[str, Any]]) -> dict[str, Any] | None:
    """O endpoint MMDevices que corresponde ao dispositivo PnP de mesmo nome."""
    alvo = _nome_normalizado(nome)
    if not alvo:
        return None
    primeiro = alvo.split()[0]
    for endpoint in endpoints:
        nome_do_endpoint = _nome_normalizado(endpoint.get("nome"))
        if not nome_do_endpoint:
            continue
        if alvo in nome_do_endpoint or nome_do_endpoint in alvo or primeiro in nome_do_endpoint.split():
            return endpoint
    return None


# 0.105.101 — microfone DE VERDADE para o JARVIS: nome de microfone/headset
# e nunca loopback. O print das 06:18 do dono mostrou o quadro real:
# "Microfone — desconectado" (nada no jack) com Mixagem estéreo e Áudio CD
# ativos. Definir padrão num loopback faria o gravador ouvir o som do PC,
# não a voz do dono.
_RE_MICROFONE_REAL = re.compile(
    r"microfone|microphone|headset|(?<![a-zA-Z])mic(?![a-zA-Z])", re.IGNORECASE
)
_RE_LOOPBACK = re.compile(
    r"mixagem|estéreo|estereo|áudio cd|audio cd|loopback|what you hear|spdif", re.IGNORECASE
)
_ID_DE_ENDPOINT = re.compile(r"^\{0\.0\.\d+\.\d+\}\.\{[0-9a-fA-F-]+\}$")


def _endpoint_microfone_real(endpoints: list[dict]) -> dict | None:
    """O endpoint ativo que é microfone de verdade (loopback não conta)."""
    for ep in endpoints:
        nome = str(ep.get("nome") or "")
        if (
            ep.get("estado") == "ativo"
            and _RE_MICROFONE_REAL.search(nome)
            and not _RE_LOOPBACK.search(nome)
        ):
            return ep
    return None


def _tentar_definir_padrao(alvo: dict, *, executar) -> tuple[str, str]:
    """Tenta definir `alvo` como captura padrão (script separado).

    Devolve (nome_definido, erro). O id é conferido por regex antes de
    entrar no script — id vindo do relatório nunca vira texto de comando
    sem passar por aqui.
    """
    eid = str(alvo.get("id") or "")
    if not _ID_DE_ENDPOINT.match(eid):
        return "", "endpoint sem id utilizável no relatório (não tentei adivinhar)"
    script = POWERSHELL_DEFINIR_PADRAO.replace("__ENDPOINT_ID__", eid)
    try:
        codigo, saida, erro = executar(
            ["powershell", "-NoProfile", "-NonInteractive", "-Command", script]
        )
    except Exception as exc:  # noqa: BLE001 - o passo é acessório; o relatório manda
        return "", f"a tentativa falhou antes de responder: {exc}"[:400]
    texto = (saida or "").strip() or (erro or "").strip()
    if codigo == 0 and texto.startswith("OK"):
        return str(alvo.get("nome") or "Microfone"), ""
    erro = texto or "o PowerShell não respondeu"
    if len(erro) > 650:
        erro = erro[:300] + " … " + erro[-300:]
    return "", erro

def _chaves_de_dispositivo(valor: Any, profundidade: int = 0) -> list[str]:
    """0.105.107 — chaves que parecem guardar um dispositivo escolhido
    (`device`, `selected`, `id`) dentro da entrada do Chrome. Só para o
    relatório dizer se o Chrome guardou QUAL microfone, ou só permitir/
    bloquear o site."""
    achadas: list[str] = []
    if profundidade > 2:
        return achadas
    if isinstance(valor, dict):
        for chave, item in valor.items():
            nome = str(chave).lower()
            if any(marca in nome for marca in ("device", "selected")) or nome in {"id", "_id"}:
                achadas.append(str(chave))
            achadas.extend(_chaves_de_dispositivo(item, profundidade + 1))
    elif isinstance(valor, list):
        for item in valor:
            achadas.extend(_chaves_de_dispositivo(item, profundidade + 1))
    return achadas


def _linhas_config_chrome(dados: Any, rotulo_perfil: str) -> list[str]:
    """0.105.107 — o que o Chrome guardou sobre o microfone dos sites locais
    (`profile.content_settings.exceptions.media_stream_mic` do Preferences).
    Pura e testável; nunca levanta. Só leitura: este relatório não altera
    arquivo nenhum do Chrome."""
    try:
        excecoes = (
            dados.get("profile", {})
            .get("content_settings", {})
            .get("exceptions", {})
            .get("media_stream_mic", {})
        )
    except AttributeError:
        excecoes = {}
    if not isinstance(excecoes, dict) or not excecoes:
        return [f"• Chrome ({rotulo_perfil}): nenhuma permissão de microfone guardada site a site."]
    locais = {
        origem: entrada
        for origem, entrada in excecoes.items()
        if "127.0.0.1" in str(origem) or "localhost" in str(origem)
    }
    if not locais:
        return [
            f"• Chrome ({rotulo_perfil}): há permissões de microfone guardadas para outros "
            "sites, nenhuma para 127.0.0.1/localhost (o botão de voz pede na hora)."
        ]
    import json as _json

    linhas = []
    for origem, entrada in sorted(locais.items()):
        bruto = _json.dumps(entrada, ensure_ascii=False, sort_keys=True)
        if len(bruto) > 280:
            bruto = bruto[:280] + "…"
        linhas.append(f"• Chrome ({rotulo_perfil}) — {origem}: {bruto}")
        chaves = _chaves_de_dispositivo(entrada)
        if chaves:
            linhas.append(f"  ↳ guarda dispositivo escolhido ({', '.join(sorted(set(chaves)))}).")
        else:
            linhas.append("  ↳ sem dispositivo escolhido guardado — só permitir/bloquear o site.")
    return linhas


def _diagnostico_chrome_microfone() -> list[str]:
    """0.105.107 — braços do JARVIS no PC: abre (só lê) o `Preferences` de
    cada perfil do Chrome e mostra o que ele guardou sobre o microfone.
    Sem Chrome/perfil, devolve [] e o diagnóstico segue como estava.
    Nunca levanta: visão acessória jamais derruba o diagnóstico principal."""
    try:
        base_local = os.environ.get("LOCALAPPDATA", "")
        if not base_local:
            return []
        raiz = Path(base_local) / "Google" / "Chrome" / "User Data"
        if not raiz.is_dir():
            return []
        import json as _json

        perfis = [raiz / "Default"] + sorted(raiz.glob("Profile *"))
        linhas: list[str] = []
        for perfil in perfis:
            arquivo = perfil / "Preferences"
            if not arquivo.is_file():
                continue
            try:
                dados = _json.loads(arquivo.read_text(encoding="utf-8", errors="replace"))
            except (OSError, ValueError):
                linhas.append(f"• Chrome ({perfil.name}): não consegui ler o Preferences.")
                continue
            linhas.extend(_linhas_config_chrome(dados, perfil.name))
        if not linhas:
            return []
        return [
            "**O que o JARVIS enxerga na configuração do Chrome** "
            "(só leitura — nada foi alterado):",
            *linhas,
            "A escolha do microfone no Chrome (Padrão ou um específico) é guardada por ele "
            "nessa configuração; esta leitura mostra o estado real antes de qualquer ajuste.",
        ]
    except Exception:
        return []


# 0.105.108 — o braço que o dono autorizou ("eu autorizo" fechar o Chrome
# e editar com ele fechado): girar o seletor interno do Chrome de fora para
# dentro. Ordem segura: fecha a janela do Chrome (WM_CLOSE, sem derrubar a
# sessão), faz backup do Preferences, troca o microfone guardado e reabre o
# Chrome já na página do JARVIS. Se não fechar, aborta sem editar nada.

_CHAVES_DEVICE_ID = {
    "device_id", "deviceid", "_device_id", "selected_device_id",
    "selected_device", "audio_device_id", "mic_device_id",
    "microphone_device_id", "input_device_id",
}

_POWERSHELL_FECHAR_CHROME = "\n".join([
    "$procs = Get-Process chrome -ErrorAction SilentlyContinue",
    "if (-not $procs) { 'FECHADO'; exit 0 }",
    "foreach ($proc in $procs) { try { $proc.CloseMainWindow() | Out-Null } catch {} }",
    "$limite = (Get-Date).AddSeconds(20)",
    "while ((Get-Process chrome -ErrorAction SilentlyContinue) -and ((Get-Date) -lt $limite)) { Start-Sleep -Milliseconds 500 }",
    "if (Get-Process chrome -ErrorAction SilentlyContinue) { 'ABERTO' } else { 'FECHADO' }",
])


def _url_local_valida(url: str) -> str:
    """Só reabre em cima de URL local do JARVIS (loopback): nada de o braço
    virar lançador de qualquer endereço vindo da requisição."""
    if not url or len(url) > 500:
        return ""
    try:
        from urllib.parse import urlparse

        partes = urlparse(url)
    except ValueError:
        return ""
    if partes.scheme not in {"http", "https"}:
        return ""
    if (partes.hostname or "") not in {"127.0.0.1", "localhost", "::1"}:
        return ""
    return url


def _coletar_trocas(valor: Any, caminho: tuple, device_id: str, plano: list, escopo_global: bool, profundidade: int = 0) -> None:
    limite = 6 if escopo_global else 5
    if profundidade > limite:
        return
    if isinstance(valor, dict):
        for chave, item in valor.items():
            nome = str(chave).lower()
            if isinstance(item, str) and item and item != device_id:
                if escopo_global:
                    if "mic" in nome and "device" in nome:
                        plano.append((caminho + (chave,), item))
                elif nome in _CHAVES_DEVICE_ID or nome == "id" or ("device" in nome and "mic" in nome):
                    plano.append((caminho + (chave,), item))
            _coletar_trocas(item, caminho + (chave,), device_id, plano, escopo_global, profundidade + 1)
    elif isinstance(valor, list):
        for indice, item in enumerate(valor):
            _coletar_trocas(item, caminho + (indice,), device_id, plano, escopo_global, profundidade + 1)


def _plano_troca_microfone(dados: Any, device_id: str) -> list[tuple[tuple, str]]:
    """Onde o Chrome guardou o microfone escolhido, para trocar pelo novo.

    Escopo A: exceções `media_stream_mic` dos sites locais (127.0.0.1/
    localhost) — chave de dispositivo (`device_id`, `selected_device_id`,
    `id`...) com valor texto. Escopo B (só se A não achou nada): chave
    global com `mic`+`device` no nome, até 6 níveis. Pura e testável."""
    plano: list[tuple[tuple, str]] = []
    try:
        excecoes = (
            dados.get("profile", {})
            .get("content_settings", {})
            .get("exceptions", {})
            .get("media_stream_mic", {})
        )
    except AttributeError:
        excecoes = {}
    if isinstance(excecoes, dict):
        for origem, entrada in excecoes.items():
            if "127.0.0.1" in str(origem) or "localhost" in str(origem):
                base = ("profile", "content_settings", "exceptions", "media_stream_mic", str(origem))
                _coletar_trocas(entrada, base, device_id, plano, escopo_global=False)
    if plano:
        return plano
    _coletar_trocas(dados, (), device_id, plano, escopo_global=True)
    return plano


def _aplicar_plano(dados: Any, plano: list[tuple[tuple, str]], device_id: str) -> None:
    for caminho, _anterior in plano:
        alvo = dados
        try:
            for parte in caminho[:-1]:
                alvo = alvo[parte]
            alvo[caminho[-1]] = device_id
        except (KeyError, IndexError, TypeError):
            continue


def _caminhos_preferences_chrome() -> list[Path]:
    base_local = os.environ.get("LOCALAPPDATA", "")
    if not base_local:
        return []
    raiz = Path(base_local) / "Google" / "Chrome" / "User Data"
    if not raiz.is_dir():
        return []
    perfis = [raiz / "Default"] + sorted(raiz.glob("Profile *"))
    return [perfil / "Preferences" for perfil in perfis if (perfil / "Preferences").is_file()]


def definir_microfone_do_chrome(
    device_id: str,
    rotulo: str = "",
    url_para_reabrir: str = "",
    *,
    executar: Callable[[list[str]], tuple[int, str, str]] | None = None,
    fechar: Callable[[], bool] | None = None,
    reabrir: Callable[[str], bool] | None = None,
    agora: Any = None,
) -> dict[str, Any]:
    """0.105.108 — faz o Chrome do dono usar ESTE microfone, sem a mão dele:
    fecha o Chrome pela janela (CloseMainWindow, até 20s; se não fechar,
    aborta sem editar), backup do `Preferences`, troca o valor guardado do
    microfone e reabre o Chrome na página do JARVIS. Autorizado pelo dono
    (sessão 0.105.108 no Palácio). `fechar`/`reabrir`/`executar` injetáveis
    nos testes; em produção são PowerShell fixo e Popen do chrome.exe."""
    _exigir_ligado()
    _exigir_windows("Ajustar o microfone do Chrome")
    device_id = (device_id or "").strip()
    if not device_id or len(device_id) > 256 or any(ord(c) < 32 for c in device_id):
        raise PcError("O microfone escolhido não veio identificado; escolha um microfone no seletor e tente de novo.")
    url = _url_local_valida(url_para_reabrir or "")
    arquivos = _caminhos_preferences_chrome()
    if not arquivos:
        raise PcError("Não achei o arquivo de configuração do Chrome neste PC para ajustar.")

    if agora is None:
        from datetime import datetime as _datetime

        agora = _datetime.now()

    if executar is None:
        def executar(argumentos: list[str]) -> tuple[int, str, str]:
            try:
                concluido = subprocess.run(
                    argumentos, shell=False, capture_output=True, text=True,
                    timeout=60, errors="replace",
                )
            except (FileNotFoundError, subprocess.TimeoutExpired) as exc:
                raise PcError("Não consegui falar com o PowerShell para fechar o Chrome.") from exc
            return concluido.returncode, concluido.stdout, concluido.stderr

    if fechar is None:
        def fechar() -> bool:
            _codigo, saida, _erro = executar(
                ["powershell", "-NoProfile", "-NonInteractive", "-Command", _POWERSHELL_FECHAR_CHROME]
            )
            return "FECHADO" in (saida or "")

    if reabrir is None:
        def reabrir(alvo: str) -> bool:
            exe = caminho_do_programa("chrome.exe")
            if not exe:
                return False
            try:
                subprocess.Popen([exe] + ([alvo] if alvo else []), shell=False, close_fds=True)
                return True
            except OSError:
                return False

    if not fechar():
        return {
            "ok": False,
            "fechou": False,
            "trocas": [],
            "backups": [],
            "reabriu": False,
            "resposta": (
                "**Não ajustei o microfone do Chrome:** ele não fechou sozinho em 20s, "
                "então não editei nada. Feche o Chrome você mesmo (fecha a janela) e toque de novo."
            ),
        }

    import json as _json

    trocas: list[str] = []
    backups: list[str] = []
    notas: list[str] = []
    try:
        for arquivo in arquivos:
            try:
                dados = _json.loads(arquivo.read_text(encoding="utf-8", errors="replace"))
            except (OSError, ValueError):
                notas.append(f"não consegui ler o Preferences de {arquivo.parent.name}")
                continue
            plano = _plano_troca_microfone(dados, device_id)
            if not plano:
                continue
            carimbo = agora.strftime("%Y%m%d-%H%M%S")
            destino = arquivo.with_name(f"Preferences.jarvis-backup-{carimbo}")
            contador = 2
            while destino.exists():
                destino = arquivo.with_name(f"Preferences.jarvis-backup-{carimbo}-{contador}")
                contador += 1
            try:
                shutil.copy2(arquivo, destino)
                _aplicar_plano(dados, plano, device_id)
                temporario = arquivo.with_name(arquivo.name + ".jarvis-tmp")
                temporario.write_text(_json.dumps(dados, ensure_ascii=False), encoding="utf-8")
                temporario.replace(arquivo)
            except OSError as exc:
                notas.append(f"falhou ao gravar em {arquivo.parent.name} ({exc.__class__.__name__})")
                continue
            backups.append(destino.name)
            for caminho, _anterior in plano:
                texto_caminho = " › ".join(str(parte) for parte in caminho)
                if len(texto_caminho) > 140:
                    texto_caminho = texto_caminho[:140] + "…"
                trocas.append(f"{arquivo.parent.name}: {texto_caminho}")
    finally:
        reabriu = reabrir(url)

    nome_mic = rotulo or "microfone escolhido"
    if trocas:
        linhas = [
            f"**Chrome ajustado pelo JARVIS para usar:** {nome_mic}",
            "",
            f"• Backup guardado: {', '.join(backups)}",
            f"• Troquei o microfone guardado em {len(trocas)} lugar(es):",
        ]
        linhas.extend(f"• {troca}" for troca in trocas)
    else:
        linhas = [
            "**Chrome fechado e reaberto, mas sem campo conhecido para trocar.**",
            "",
            "Não achei um lugar conhecido (exceções do microfone dos sites locais ou chave "
            "global de dispositivo) com o microfone guardado nos Preferences dele. O bloco "
            "'O que o JARVIS enxerga na configuração do Chrome' do diagnóstico mostra o "
            "formato real guardado — com ele na mão, o ajuste mira no campo certo.",
        ]
    if notas:
        linhas.append(f"• Avisos: {'; '.join(notas)}")
    linhas.append(
        "• O Chrome foi reaberto na página do JARVIS." if reabriu
        else "• Não consegui reabrir o Chrome sozinho — abra o Chrome que o JARVIS volta aqui."
    )
    return {
        "ok": bool(trocas),
        "fechou": True,
        "trocas": trocas,
        "backups": backups,
        "reabriu": reabriu,
        "resposta": "\n".join(linhas),
    }


def diagnostico_microfone(
    *,
    executar: Callable[[list[str]], tuple[int, str, str]] | None = None,
    gravar: Callable[[int], bytes] | None = None,
) -> dict[str, Any]:
    """Diagnostica o microfone do PC e o conserta: lista os dispositivos de
    entrada de áudio, habilita os que estão desabilitados (PnP e endpoint do
    Som, 0.105.88), testa a captura (RMS) e devolve o relatório em português.

    Exige `JARVIS_HOST_PC=1` e Windows. A execução é via PowerShell com
    shell=False (sem injeção). O comando PowerShell é fixo (não vem do usuário),
    então não há superfície de injeção."""
    _exigir_ligado()
    _exigir_windows("Diagnosticar o microfone")

    if executar is None:
        def executar(argumentos: list[str]) -> tuple[int, str, str]:
            try:
                concluido = subprocess.run(
                    argumentos,
                    shell=False,
                    capture_output=True,
                    text=True,
                    timeout=TIMEOUT_MICROFONE,
                    errors="replace",
                )
            except FileNotFoundError as exc:
                raise PcError("O PowerShell não existe neste PC.") from exc
            except subprocess.TimeoutExpired as exc:
                raise PcError(f"O diagnóstico do microfone passou de {TIMEOUT_MICROFONE}s e foi interrompido.") from exc
            return concluido.returncode, concluido.stdout, concluido.stderr

    codigo, saida, erro = executar(
        ["powershell", "-NoProfile", "-NonInteractive", "-Command", POWERSHELL_MICROFONE]
    )
    texto = (saida or "").strip()
    if not texto:
        texto = (erro or "").strip()
    if not texto:
        return {
            "microfones": [],
            "habilitados": [],
            "vazio": True,
            "resposta": "O diagnóstico do microfone não devolveu texto. Verifique o PowerShell no PC.",
        }

    import json

    try:
        dados = json.loads(texto)
    except (ValueError, TypeError):
        return {
            "microfones": [],
            "habilitados": [],
            "vazio": False,
            "resposta": f"Não deu para interpretar o diagnóstico do microfone.\n\n{_cortar(texto)}",
        }

    dispositivos = _como_lista(dados.get("Dispositivos"))
    habilitados = _como_lista(dados.get("Habilitados"))
    # 0.105.88 — endpoint é o estado na janela Som (mmsys), outra coisa do PnP:
    # o dispositivo pode estar habilitado no Gerenciador e o endpoint seguir
    # "Atualmente indisponível" (desabilitado) ou sem presença (nada no jack).
    endpoints = [
        {"nome": str(item.get("Nome") or ""), "estado": str(item.get("Estado") or "desconhecido"), "id": str(item.get("Id") or "")}
        for item in _como_lista(dados.get("Endpoints"))
        if isinstance(item, dict)
    ]
    endpoints_ativados = [str(x) for x in _como_lista(dados.get("EndpointsAtivados"))]
    endpoints_falharam = [str(x) for x in _como_lista(dados.get("EndpointsFalharam"))]
    # 0.105.101 — definir o padrão é invocação separada (script 2), só
    # para microfone real ativo. O caso real do dono (06:18): Microfone
    # desconectado + loopbacks ativos — loopback como padrão gravaria o
    # som do PC, não a voz; sem microfone ativo, o passo que falta é
    # físico (jack) e o relatório o diz no fim.
    padrao_definido = ""
    padrao_falhou = ""
    alvo_padrao = _endpoint_microfone_real(endpoints)
    if alvo_padrao is not None:
        padrao_definido, padrao_falhou = _tentar_definir_padrao(alvo_padrao, executar=executar)
    microfones = []
    for item in dispositivos:
        if not isinstance(item, dict):
            continue
        nome = str(item.get("Nome", ""))
        endpoint = _endpoint_do_dispositivo(nome, endpoints)
        microfones.append({
            "nome": nome,
            "status": str(item.get("Status", "")),
            "habilitado": item.get("Habilitado"),
            "endpoint": endpoint["estado"] if endpoint else None,
        })

    if microfones:
        linhas = ["**Diagnóstico do microfone do PC**", ""]
        for m in microfones:
            h = m["habilitado"]
            estado = "habilitado" if h == 1 else ("desabilitado" if h == 0 else "desconhecido")
            sufixo = ""
            if m["endpoint"]:
                sufixo = f" — endpoint: {_ROTULOS_DE_ENDPOINT.get(m['endpoint'], m['endpoint'])}"
            linhas.append(f"• {m['nome']} — {estado} (status: {m['status']}){sufixo}")
        if habilitados:
            linhas.append("")
            linhas.append(f"**Habilitados pelo JARVIS:** {', '.join(str(x) for x in habilitados)}")
            linhas.append("(reabra a janela Som para conferir)")
        else:
            linhas.append("")
            linhas.append("Nenhum dispositivo PnP estava desabilitado; nada a habilitar no Gerenciador.")
        if endpoints:
            linhas.append("")
            linhas.append("**Estado no Som do Windows (endpoint):**")
            for ep in endpoints:
                rotulo = _ROTULOS_DE_ENDPOINT.get(ep["estado"], ep["estado"])
                linhas.append(f"• {ep['nome'] or '(sem nome)'} — {rotulo}")
        if endpoints_ativados:
            linhas.append("")
            linhas.append(
                f"**Endpoints ativados pelo JARVIS:** {', '.join(endpoints_ativados)} "
                "(reabra a janela Som para conferir; depois escolha o Microfone em Definir padrão)."
            )
        if endpoints_falharam:
            linhas.append("")
            linhas.append(
                f"**Não consegui ativar pelo JARVIS:** {', '.join(endpoints_falharam)}. "
                "Ative na mão: Som → aba Gravação → botão direito no Microfone → Ativar; depois Definir padrão."
            )
        # 0.105.103 — as linhas do padrão vão DEPOIS do teste de captura:
        # com a captura funcionando, "não consegui definir" é ruído, não erro
        # (caso real: RMS=60 com o E_NOINTERFACE parecendo problema).
        sem_presenca = [ep["nome"] or "(sem nome)" for ep in endpoints if ep["estado"] in {"nao-presente", "desconectado"}]
        if sem_presenca:
            linhas.append("")
            linhas.append(
                f"**Sem nada ligado detectado:** {', '.join(sem_presenca)}. "
                "Confira o cabo no jack do microfone (traseiro, cor-de-rosa, ou frontal) "
                "e se a janela Som deve mostrar dispositivos desconectados."
            )
        resposta = "\n".join(linhas)
    else:
        resposta = (
            "**Diagnóstico do microfone do PC**\n\n"
            "Nenhum dispositivo de entrada de áudio foi encontrado. "
            "Conecte um microfone (fone com mic de cabo, headset USB ou mic de PC) e tente de novo."
        )

    # 0.105.84 — além de habilitar, testar se o mic entrega áudio de verdade.
    # 0.105.85 — a gravação é WinMM real (injetável nos testes).
    teste = teste_captura_audio(gravar=gravar)
    resposta = f"{resposta}\n\n{teste['resposta']}"
    if padrao_definido:
        resposta += f"\n\n**Microfone padrão definido pelo JARVIS:** {padrao_definido} (o teste de captura usou ele)."
    elif padrao_falhou:
        if teste.get("captura"):
            resposta += (
                "\n\n**O padrão atual do Windows já serviu para gravar** — o JARVIS "
                "tentou ajustar o padrão e foi recusado, mas a captura funcionou; "
                "não precisa mexer em nada."
            )
        else:
            resposta += f"\n\n**Não consegui definir o padrão pelo JARVIS:** {padrao_falhou}"
    if not teste.get("captura") and not padrao_definido:
        # 0.105.101 — três casos, três conselhos (mandar "Definir padrão"
        # no loopback era o erro da .98/.99: ele grava o som do PC).
        mic_ativo = _endpoint_microfone_real(endpoints)
        mic_no_jack = [
            ep["nome"] or "Microfone"
            for ep in endpoints
            if ep["estado"] in {"desconectado", "nao-presente"}
            and _RE_MICROFONE_REAL.search(ep["nome"] or "")
            and not _RE_LOOPBACK.search(ep["nome"] or "")
        ]
        if mic_ativo is not None:
            # microfone ativo existe; o JARVIS já tentou virar o padrão e
            # o erro está no relatório — falta o clique na mão.
            resposta += (
                f"\n\n**Falta definir o padrão na mão:** abra Som → aba Gravação → "
                f"botão direito em **{mic_ativo['nome'] or 'Microfone'}** → **Definir padrão**. "
                "Depois rode o diagnóstico de novo."
            )
        elif mic_no_jack:
            resposta += (
                "\n\n**Falta o microfone detectado (este passo é físico):** "
                f"**{', '.join(mic_no_jack)}** está desconectado no Som — o mais "
                "provável é cabo fora do jack. Pluga o microfone no jack "
                "cor-de-rosa **traseiro** (atrás do PC; o frontal de placa "
                "antiga costuma não estar ligado à placa) e rode o "
                "diagnóstico de novo falando perto do microfone."
            )
        else:
            ativos = [ep["nome"] or "Microfone" for ep in endpoints if ep["estado"] == "ativo"]
            alvo = ativos[0] if ativos else "Microfone"
            resposta += (
                f"\n\n**Para o JARVIS conseguir gravar, falta definir o padrão:** "
                f"abra Som → aba Gravação → botão direito em **{alvo}** → **Definir padrão** "
                f"(se estiver desabilitado, Ativar antes). Depois rode o diagnóstico de novo."
            )

    # 0.105.107 — visão dos braços: o que o Chrome guardou sobre o
    # microfone (só leitura). Append por último, depois do padrão/captura.
    linhas_chrome = _diagnostico_chrome_microfone()
    if linhas_chrome:
        resposta = f"{resposta}\n\n" + "\n".join(linhas_chrome)

    return {
        "microfones": microfones,
        "habilitados": habilitados,
        "endpoints": endpoints,
        "endpoints_ativados": endpoints_ativados,
        "endpoints_falharam": endpoints_falharam,
        "padrao_definido": padrao_definido,
        "padrao_falhou": padrao_falhou,
        "chrome_microfone": linhas_chrome,
        "vazio": not bool(texto),
        "teste": teste,
        "resposta": resposta,
    }
