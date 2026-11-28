"""Programas de fora que o dono mandou adicionar — com o veredito desta máquina.

Pedido (0.95.12): *“adicione mickey.hypedeveloper.com, BaaRai/ARTEX,
DevComputaria/ARTEX e jiwoochris/artex-global”*.

Nenhum dos quatro é uma skill do JARVIS, então não entram no catálogo de
habilidades (`catalogo.py`). São **programas de terceiros** que o dono quer
conhecer. O que este módulo faz é o que o resto do projeto faz: mede em vez de
supor.

Cada ficha diz:

- **o que é**, quem mantém, licença e linguagem — do repositório, não de memória;
- **o que exige** para rodar;
- **roda nesta máquina?** — com o motivo, e não com um “talvez”;
- **como instalar**, e se o JARVIS consegue fazer (skill `sistema.instalar`).

O caso que obrigou o módulo a existir: ARTEX exige Docker, e o Docker Desktop
não instala no Windows 10 build 14393 do dono — ele pede 19044 ou mais novo.
Dizer “instale o ARTEX” sem isso seria mandá-lo bater numa porta fechada.
"""
from __future__ import annotations

import platform
import shutil
from pathlib import Path
from typing import Any

from .sistema import SistemaError

# Build em que o Docker Desktop passou a instalar (Windows 10 21H2).
BUILD_MINIMO_DOCKER = 19044


def _build_do_windows() -> int | None:
    """O número de build, quando roda no Windows. `None` fora dele."""
    if platform.system() != "Windows":
        return None
    try:
        return int(platform.version().split(".")[-1])
    except (AttributeError, ValueError):
        return None


def _medir() -> dict[str, Any]:
    """O que esta máquina tem, para o veredito não ser palpite."""
    return {
        "sistema": platform.system(),
        "versao": platform.release(),
        "build": _build_do_windows(),
        "arquitetura": platform.machine(),
        "docker": bool(shutil.which("docker")),
        "wsl": bool(shutil.which("wsl")),
        "virtualbox": bool(shutil.which("VBoxManage")),
        "ollama": bool(shutil.which("ollama")),
        "windows_para_docker": (lambda b: b is None or b >= BUILD_MINIMO_DOCKER)(_build_do_windows()),
    }


def _roda_docker(aqui: dict[str, Any]) -> tuple[bool, str]:
    """Docker neste PC? Devolve (roda, motivo)."""
    if aqui["sistema"] != "Windows":
        return (aqui["docker"], "Docker instalado." if aqui["docker"] else "Docker não encontrado.")
    build = aqui["build"]
    if build is None:
        return False, "Não consegui ler a versão do Windows."
    if build < BUILD_MINIMO_DOCKER:
        return False, (
            f"Seu Windows é build {build}. O Docker Desktop só instala a partir do build "
            f"{BUILD_MINIMO_DOCKER} (Windows 10 21H2) — em versão mais antiga ele é "
            "bloqueado na instalação, não é questão de configurar."
        )
    return True, f"Windows build {build} comporta o Docker Desktop."


FERRAMENTAS: tuple[dict[str, Any], ...] = (
    {
        "id": "mickey",
        "nome": "Mickey",
        "site": "https://mickey.hypedeveloper.com",
        "repo": "EduardoMG12/mickey",
        "linguagem": "Rust",
        "licenca": "GPL-3.0",
        "versao": "0.6.0",
        "o_que_e": (
            "Compartilha **um teclado e um mouse** entre vários computadores na mesma "
            "rede. O cursor atravessa a borda da tela e aparece no outro PC; a área de "
            "transferência vai junto, cifrada. Tem versão para Windows e Linux."
        ),
        "o_que_faz": (
            "• achar os PCs que rodam Mickey na rede local e conectar com um clique;",
            "• empurrar o mouse para a borda e ele entra no monitor do outro PC;",
            "• Ctrl+C num PC e Ctrl+V em outro, com o texto/imagem/arquivo indo cifrado;",
            "• pareamento por código de seis dígitos, para ninguém entrar sem você ver.",
        ),
        "exige": ("Dois ou mais computadores na mesma rede.", "Windows ou Linux em cada um."),
        "como_instalar": (
            "Windows: baixe Mickey-Setup-0.6.0.exe e rode (abre junto com o Windows, fica na bandeja).",
            "Linux: tar xf mickey-linux-x86_64.tar.gz && ./install.sh",
        ),
        "via_jarvis": "sistema.instalar",
        "release_assinado": True,
        "observacao": (
            "Serve para **vários** PCs. Com um computador só, ele não tem o que fazer — "
            "não é defeito, é o caso de uso."
        ),
        "risco": "baixo",
    },
    {
        "id": "artex",
        "nome": "ARTEX",
        "site": "https://github.com/BaaRai/ARTEX",
        "repo": "BaaRai/ARTEX",
        "linguagem": "Go + Next.js",
        "licenca": "AGPL-3.0",
        "versao": "—",
        "o_que_e": (
            "Plataforma **autônoma de teste de invasão** (pentest) movida por LLM, que "
            "roda na sua máquina (self-hosted). Não é um chat com scanner: um planejador "
            "divide o objetivo, agentes executam ferramentas de verdade, e cada achado "
            "fica preso à requisição/resposta que o comprova."
        ),
        "o_que_faz": (
            "• planejador + agentes (multiagente) com orçamento de tempo e de tokens;",
            "• dois grafos ligados: o que existe no alvo e o que já foi tentado;",
            "• proxy MITM que grava o tráfego, para o achado ter prova;",
            "• aprovação humana, regras de escopo e lista de bloqueio antes de agir.",
        ),
        "exige": (
            "Docker (Docker Desktop no Windows ou Docker Engine no Linux).",
            "PostgreSQL — vem no docker compose.",
            "Uma chave de LLM (Anthropic ou compatível com OpenAI) **ou** Ollama local.",
            "~8 GB de RAM livre para o compose subir confortável.",
        ),
        "como_instalar": (
            "git clone https://github.com/BaaRai/ARTEX.git",
            "cd ARTEX && cp .env.example .env   (defina POSTGRES_PASSWORD)",
            "docker compose up -d --build",
            "abra http://localhost:8787 e siga o /setup (token de instalação aparece no start)",
        ),
        "via_jarvis": "",
        "release_assinado": False,
        "observacao": (
            "É ferramenta **ofensiva**: use só em alvo seu ou com autorização escrita. "
            "Apontar isso para qualquer outro sistema é crime no Brasil (Lei 12.737/2012)."
        ),
        "risco": "alto",
    },
    {
        "id": "artex-global",
        "nome": "ARTEX Global Edition",
        "site": "https://github.com/jiwoochris/artex-global",
        "repo": "jiwoochris/artex-global",
        "linguagem": "Go + Next.js",
        "licenca": "AGPL-3.0",
        "versao": "—",
        "o_que_e": (
            "A **mesma plataforma ARTEX**, em edição global: inglês como padrão, com "
            "tradução para coreano. Os tópicos do repositório mostram o foco extra em "
            "**blue team** — regras Sigma e detecção de ameaça."
        ),
        "o_que_faz": (
            "• tudo do ARTEX (planejador, agentes, prova por requisição);",
            "• interface internacionalizada, com inglês por padrão;",
            "• material de detecção (Sigma) para quem defende, além do teste ofensivo.",
        ),
        "exige": (
            "As mesmas do ARTEX: Docker, PostgreSQL, chave de LLM ou Ollama.",
        ),
        "como_instalar": (
            "git clone https://github.com/jiwoochris/artex-global.git",
            "cd artex-global && cp .env.example .env",
            "docker compose up -d --build",
        ),
        "via_jarvis": "",
        "release_assinado": False,
        "observacao": (
            "É a mesma base do ARTEX com outro idioma e foco. Manter **as duas** "
            "instaladas não faz sentido: escolha uma."
        ),
        "risco": "alto",
    },
    {
        "id": "artex-devcomputaria",
        "nome": "ARTEX (cópia DevComputaria)",
        "site": "https://github.com/DevComputaria/ARTEX",
        "repo": "DevComputaria/ARTEX",
        "linguagem": "Go + Next.js",
        "licenca": "AGPL-3.0",
        "versao": "—",
        "o_que_e": (
            "Repositório do mesmo código ARTEX, sem descrição e **sem estrelas**. Não "
            "está marcado como *fork* no GitHub, mas tem a mesma linguagem, a mesma "
            "licença e os últimos commits vieram de ramos `DevComputaria/...` "
            "misturados ao histórico do BaaRai."
        ),
        "o_que_faz": (
            "• o mesmo produto, mantido numa cópia separada;",
            "• não é a fonte das atualizações nem das versões publicadas.",
        ),
        "exige": (
            "As mesmas do ARTEX: Docker, PostgreSQL, chave de LLM ou Ollama.",
        ),
        "como_instalar": ("Prefira o original: https://github.com/BaaRai/ARTEX",),
        "via_jarvis": "",
        "release_assinado": False,
        "observacao": (
            "Cópia sem releases: instalar esta em vez do original significa não receber "
            "correção de segurança. Se a ideia é contribuir, é o mesmo código — "
            "mande o PR no BaaRai."
        ),
        "risco": "alto",
    },
)


def _achar(nome: str) -> dict[str, Any]:
    chave = (nome or "").strip().lower()
    apelidos = {
        "mickey": "mickey",
        "mickey.hypedeveloper.com": "mickey",
        "hypedeveloper": "mickey",
        "artex": "artex",
        "baa rai": "artex",
        "baara i": "artex",
        "baarai": "artex",
        "artex global": "artex-global",
        "artex-global": "artex-global",
        "jiwoochris": "artex-global",
        "devcomputaria": "artex-devcomputaria",
        "dev computaria": "artex-devcomputaria",
    }
    alvo = apelidos.get(chave, chave)
    for ferramenta in FERRAMENTAS:
        if ferramenta["id"] == alvo:
            return ferramenta
    conhecidas = ", ".join(f["nome"] for f in FERRAMENTAS)
    raise SistemaError(f"Não conheço “{nome}”. Tenho: {conhecidas}.")


def listar() -> list[dict[str, Any]]:
    """A lista curta — o que o dono vê primeiro, sem medir a máquina."""
    return [
        {
            "id": f["id"],
            "nome": f["nome"],
            "site": f["site"],
            "linguagem": f["linguagem"],
            "licenca": f["licenca"],
            "risco": f["risco"],
            "o_que_e": f["o_que_e"],
        }
        for f in FERRAMENTAS
    ]


def avaliar(nome: str) -> dict[str, Any]:
    """A ficha inteira **desta** máquina — inclusive quando a resposta é “não”."""
    ferramenta = _achar(nome)
    aqui = _medir()
    resposta: dict[str, Any] = {
        "id": ferramenta["id"],
        "nome": ferramenta["nome"],
        "site": ferramenta["site"],
        "repo": ferramenta["repo"],
        "linguagem": ferramenta["linguagem"],
        "licenca": ferramenta["licenca"],
        "o_que_e": ferramenta["o_que_e"],
        "o_que_faz": list(ferramenta["o_que_faz"]),
        "exige": list(ferramenta["exige"]),
        "como_instalar": list(ferramenta["como_instalar"]),
        "por_que_instalar": ferramenta["via_jarvis"],
        "observacao": ferramenta["observacao"],
        "risco": ferramenta["risco"],
        "esta_maquina": {
            "sistema": aqui["sistema"],
            "build": aqui["build"],
            "arquitetura": aqui["arquitetura"],
        },
    }

    if ferramenta["id"] == "mickey":
        resposta["roda_aqui"] = True
        resposta["veredito"] = (
            "Roda neste PC. Mas ele serve para ligar **dois ou mais** computadores: "
            "com um só, não há o que atravessar."
        )
        resposta["instalacao_pelo_jarvis"] = bool(ferramenta["via_jarvis"])
        return resposta

    # ARTEX (as três variantes) exige Docker — é o que decide tudo no Windows do dono.
    roda, motivo = _roda_docker(aqui)
    resposta["roda_aqui"] = roda
    resposta["veredito"] = motivo if roda else f"Não roda aqui: {motivo}"
    resposta["alternativas"] = [] if roda else [
        "Rodar o ARTEX numa máquina Linux (ou VM) com Docker — é o ambiente previsto para ele.",
        "No seu Windows, o VirtualBox funciona: uma VM Ubuntu com Docker roda o compose inteiro.",
        "Atualizar o Windows para 21H2+ destrava o Docker Desktop, mas isso é decisão sua.",
    ]
    if aqui.get("ollama"):
        resposta["modelo_local"] = "Ollama encontrado: o ARTEX aceita modelo local, sem chave paga."
    return resposta


def em_texto(nome: str) -> str:
    dados = avaliar(nome)
    linhas = [f"{dados['nome']} — {dados['linguagem']} · {dados['licenca']}", ""]
    linhas.append(dados["o_que_e"])
    linhas.append("")
    linhas.append("O que faz:")
    linhas.extend(f"  {item}" for item in dados["o_que_faz"])
    linhas.append("")
    linhas.append("Exige:")
    linhas.extend(f"  - {item}" for item in dados["exige"])
    linhas.append("")
    linhas.append(f"Roda neste PC? {'SIM' if dados['roda_aqui'] else 'NÃO'}")
    linhas.append(f"  {dados['veredito']}")
    for alternativa in dados.get("alternativas", []):
        linhas.append(f"  -> {alternativa}")
    linhas.append("")
    linhas.append("Como instalar:")
    linhas.extend(f"  {comando}" for comando in dados["como_instalar"])
    linhas.append("")
    linhas.append(f"Atenção: {dados['observacao']}")
    return "\n".join(linhas)
