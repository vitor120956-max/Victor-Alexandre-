"""Atualização delta: baixar só o que mudou, e saber que há versão nova.

Duas ideias viraram uma camada só:

1. *“em vez de baixar tudo, baixar e alterar só o que foi mexido”*;
2. *“o JARVIS reconhecer sempre que houver atualização e puxar as melhorias”*.

## Por que o zip inteiro era desperdício

A instalação por zip (sem `.git`) baixa ~3,5 MB e passa o `robocopy` por ~460
arquivos a cada versão. Numa versão pequena — um `.py`, duas páginas, um doc —
isso é 99% de bytes e de tempo desperdiçados, e num pendrive é pior, porque cada
arquivo reescrito custa a mais do que o tamanho dele.

Com `.git` isso já era delta de verdade (`fetch` só transfere objeto novo). O que
não existia era o mesmo para quem instalou pelo zip.

## O desenho

`manifest.json`, na raiz do projeto, lista cada arquivo gerenciado com `sha256` e
tamanho. No seu computador o JARVIS:

1. calcula o hash dos arquivos locais;
2. baixa **só o `manifest.json`** (~135 KB no snapshot atual) do GitHub;
3. compara e monta a lista do que mudou;
4. baixa **só esses arquivos** (cada um de ~2–60 KB);
5. guarda em `storage/atualizacao/<versão>/` — ainda **sem** tocar no que roda;
6. aplica quando você manda, com backup do que foi substituído em
   `storage/atualizacao/backup-<data>/`.

Numa versão típica isso é ~1% do zip. E o `atualizar.bat` continua existindo como
plano B para falhas de rede/hash, baixando o ZIP da branch estável `main`. Se o
manifesto oferecer uma versão mais antiga, o fluxo para sem fallback para impedir
a cópia de uma fonte regressiva.

## O que este módulo **não** faz

- não apaga arquivo seu: o que deixou de existir no projeto aparece como
  “sobras”, e apagar continua sendo decisão sua;
- não mexe em `.env`, `storage/`, `.venv/` ou `node_modules/` — por definição,
  eles nem entram no manifesto;
- não aplica sozinho: baixar é silencioso, aplicar exige confirmação (skill) ou o
  `.bat` com `--sim`, e o código novo só vale depois de reiniciar a API. Aplicar
  com o processo velho rodando é o jeito mais fácil de ficar com metade de cada
  versão na memória;
- não confia no GitHub cegamente: cada arquivo baixado é conferido contra o
  `sha256` do manifesto antes de entrar no palco. Arquivo que não confere é
  recusado, não “aplicado assim mesmo”.
"""
from __future__ import annotations

import ast
import hashlib
import json
import os
import re
import shutil
import subprocess
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

from . import dados as dados_locais


def _versao_do_pacote(base: Path | None = None) -> str:
    """A versão publicada vive em `package.json`; o backend não a duplica."""
    raiz = Path(base) if base is not None else Path(__file__).resolve().parents[1]
    try:
        return str(json.loads((raiz / "package.json").read_text(encoding="utf-8")).get("version") or "")
    except (OSError, json.JSONDecodeError):
        return ""


VERSAO = _versao_do_pacote()
NOME_MANIFESTO = "manifest.json"

# Onde o manifesto e os arquivos moram. Trocável por `JARVIS_ATUALIZACAO_URL`
# (útil para testar contra um servidor local e para quem fizer fork).
REF_ATUALIZACAO = "main"
BASE_PADRAO = (
    "https://raw.githubusercontent.com/vitor120956-max/Victor-Alexandre-"
    f"/{REF_ATUALIZACAO}"
)
# Migra instalações antigas que gravaram a referência de branch arquivada no
# .env: a URL era a padrão do JARVIS, não uma escolha de fork do usuário.
BASE_ANTIGA = (
    "https://raw.githubusercontent.com/vitor120956-max/Victor-Alexandre-"
    "/arena/cb946edc-victor-alexandre"
)

# 0.95.14 — fonte alternativa, para quando `raw.githubusercontent.com` está
# bloqueado. Isso não é hipótese: no ambiente de teste do próprio projeto o
# `raw` devolveu **000** (conexão derrubada) enquanto `codeload` e
# `api.github.com` respondiam 200. Operadora, DNS de escola e filtro
# corporativo bloqueiam o `raw` com frequência — e o updater falhava calado,
# deixando o dono meses numa versão velha sem saber.
#
# `codeload` entrega o repositório **inteiro** em zip, não um arquivo por vez;
# por isso ele não substitui a base normal e sim o plano B: baixa o zip, extrai
# o palco. Custa mais banda e resolve o caso em que a rota principal morre.
# 0.99.1 — terceira rota, e a que salvou o dono: **a API do GitHub**.
#
# Medido no PC dele (e no ambiente de teste): `raw.githubusercontent.com`
# devolve **000** (conexão derrubada) enquanto `api.github.com` responde 200 com
# o mesmo arquivo. Sem esta rota o updater desistia do delta e caía no
# `codeload` — o **zip inteiro**, 3,5 MB e ~460 arquivos, para trocar 5.
#
# A API entrega **arquivo por arquivo** com `Accept: application/vnd.github.raw`,
# então ela preserva o delta de verdade. O conteúdo é verificado pelo sha256 do
# manifesto, como todas as outras rotas: rota alternativa não afrouxa a régua.
API_ARQUIVO = (
    "https://api.github.com/repos/vitor120956-max/Victor-Alexandre-"
    f"/contents/{{caminho}}?ref={REF_ATUALIZACAO}"
)

BASE_CODELOAD = (
    "https://codeload.github.com/vitor120956-max/Victor-Alexandre-"
    f"/zip/refs/heads/{REF_ATUALIZACAO}"
)

AMBIENTE = "JARVIS_ATUALIZACAO"
# Modo automático: quem aplica a atualização sozinho, **antes** de a API
# subir. Desligável no `.env` com `JARVIS_AUTO_ATUALIZAR=0`.
AMBIENTE_AUTO = "JARVIS_AUTO_ATUALIZAR"

# O que **nunca** entra no manifesto nem na comparação: dado do usuário,
# ambiente, build local e o próprio manifesto (que não pode se hashear).
PASTAS_IGNORADAS = {
    # Dados temporários de revisão podem conter quadros/áudio privado; não os
    # publique nem os atualize junto com o código do produto.
    ".cache",
    ".git", ".private", ".venv", "storage", "node_modules", "__pycache__", "dist",
    ".pytest_cache", ".mypy_cache", ".ruff_cache", "coverage", ".next", "out",
    "build", ".idea", ".vscode", "google_drive",
    # O perfil do Chrome do JARVIS (0.91.33). Milhares de arquivos, centenas de
    # MB e dados de login: jamais no manifesto — e jamais baixado por cima do
    # perfil do dono.
    "perfil-cdp",
}
ARQUIVOS_IGNORADOS = {
    NOME_MANIFESTO, ".env", ".env.local", ".DS_Store", "Thumbs.db",
}
# Cache de build do TypeScript: muda a cada `tsc -b` e não é código. Se entrasse,
# a cópia do usuário apareceria sempre “divergente” por causa de um arquivo que
# ninguém edita à mão.
SUFIXOS_IGNORADOS = (".pyc", ".pyo", ".log", ".tmp", ".swp", ".tsbuildinfo", ".patch", ".zip")
# Extensão distribuída de propósito como parte do produto (link em NavegadorPage).
ARQUIVOS_BINARIOS_PUBLICOS = {"public/browser-handoff.zip"}

MAX_ARQUIVO = 12 * 1024 * 1024  # o maior arquivo do projeto é bem menor
MAX_ARQUIVOS = 5_000
TIMEOUT = 30


def ligado() -> bool:
    """A checagem automática de versão está ligada?

    Ligada por padrão **pelo `iniciar-jarvis.bat`** (mesmo padrão dos braços),
    desligável no `.env` com `JARVIS_ATUALIZACAO=0`. Só a checagem: o download e
    a aplicação sempre pedem a sua decisão.
    """
    return os.environ.get(AMBIENTE, "0").strip() == "1"


def auto_ligado(projeto: Path | None = None) -> bool:
    """O JARVIS pode se atualizar sozinho ao subir?

    Ligado por padrão **pelo `iniciar-jarvis.bat`**, que exporta
    `JARVIS_AUTO_ATUALIZAR=1`. Desligado com `JARVIS_AUTO_ATUALIZAR=0` no `.env`.

    O **`.env` manda mais que a variável de ambiente**, e a ordem é de propósito:
    o `.bat` exporta `1` antes de o Python existir, então se a variável ganhasse,
    escrever `=0` no `.env` não desligaria nada — e o dono ficaria com um
    automático que não consegue parar. Lido por arquivo porque o `.env` só entra
    em `os.environ` depois, dentro do `create_app`.

    O momento importa: isto roda antes de a API existir, então aplicar arquivo
    aqui é seguro — não há processo com a versão antiga na memória. É por isso
    que o automático mora no start e não no meio do expediente.
    """
    raiz = Path(projeto) if projeto is not None else Path(__file__).resolve().parents[1]
    env = raiz / ".env"
    if env.is_file():
        try:
            texto = env.read_bytes().decode("utf-8", errors="replace")
        except OSError:  # pragma: no cover - disco sem permissão
            texto = ""
        for linha in texto.splitlines():
            limpa = linha.strip()
            if limpa.startswith("#") or "=" not in limpa:
                continue
            nome, _, valor = limpa.partition("=")
            if nome.strip() == AMBIENTE_AUTO:
                return valor.strip().strip('"').strip("'").lower() not in {"0", "nao", "não", "false", "off"}
    return os.environ.get(AMBIENTE_AUTO, "0").strip() == "1"


def _carregar_env(raiz: Path | None = None) -> None:
    '''Carrega `.env` do projeto para o ambiente do processo.

    O updater é um subprocesso próprio (`python -m server.atualizacao --auto`,
    disparado pelo `iniciar-jarvis.bat` antes da API subir). Esse processo
    **não** passa por `create_app`, que é o único lugar que carregava `.env`.
    Sem este carregamento, uma variável como `JARVIS_ATUALIZACAO_URL` gravada
    em `.env` nunca chegaria ao `_base()`: o checker usaria `main` mesmo que o
    `.env` aponte para uma fonte customizada (fork), e o `auto_atualizar` não
    respeitaria `JARVIS_AUTO_ATUALIZAR=0`. `load_dotenv` não sobrescreve
    variável já definida no ambiente — a variável do `.bat`/shell ganha.
    '''
    try:
        from dotenv import load_dotenv
    except ImportError:
        return
    caminho = (raiz if raiz is not None else Path(__file__).resolve().parents[1]) / ".env"
    if caminho.is_file():
        load_dotenv(caminho)


def _base() -> str:
    configurada = (os.environ.get("JARVIS_ATUALIZACAO_URL", "") or "").strip().rstrip("/")
    # 0.105.66 — a migração da branch arquivada não pode depender de igualdade
    # exata de string: o `.env` pode ter a URL com case diferente ou barra
    # final. Normaliza ambos os lados antes de comparar, para que a branch
    # arquivada `arena/cb946edc-victor-alexandre` seja neutralizada de verdade
    # e o updater sirva `main` (a fonte atual) em vez de 404.
    #
    # 0.105.70 — o PC do dono tinha `JARVIS_ATUALIZACAO_URL` apontando para a
    # branch antiga por uma URL **diferente** da base raw (ex.: a URL da API
    # com `?ref=arena/cb946edc-victor-alexandre`, ou a URL do codeload), que
    # a igualdade exata não neutralizava: o updater continuava baixando a
    # 0.105.16 (branch antiga), o delta falhava nos sha256 e caía no zip
    # inteiro. Agora **qualquer rota** (raw, API, codeload) do **repositório
    # do JARVIS** que contenha a branch arquivada vira `main` — o updater
    # sempre serve a fonte atual, nunca a branch defasada. Um **fork**
    # (outro repositório) com branch de nome igual não é tocado: a escolha
    # do fork é do usuário.
    ref_antiga = BASE_ANTIGA.split("/arena/")[-1] if "/arena/" in BASE_ANTIGA else ""
    repos = "vitor120956-max/Victor-Alexandre-"
    cfg = configurada.lower()
    baixa_antiga = (
        ref_antiga
        and ref_antiga.lower() in cfg
        and repos.lower() in cfg
    )
    # 0.105.90 — a classe inteira, não só a cb946edc: qualquer branch de
    # sessão arena/<...> DESTE repositório gravada no .env é fonte morta
    # (branch de sessão é efêmera; quem publica é a main). O PC do dono
    # seguiu mostrando v0.105.75 depois da 0.105.89 na main: com a URL
    # apontando para uma sessão arquivada qualquer, o updater continuava
    # servindo o manifesto velho e nunca via a versão nova. Fork (outro
    # repositório) com branch arena/ continua respeitado — a guarda é o
    # nome do repo aparecer na URL.
    branch_arena_do_repo = repos.lower() in cfg and any(
        marca in cfg for marca in ("/arena/", "ref=arena/", "ref=arena%2f", "%2farena%2f")
    )
    if not configurada or cfg == BASE_ANTIGA.lower() or baixa_antiga or branch_arena_do_repo:
        return BASE_PADRAO
    return configurada


def _tripla_versao(versao: str) -> tuple[int, int, int] | None:
    """Versão de produto MAJOR.MINOR.PATCH; versões não padronizadas não ordenam."""
    if not re.fullmatch(r"\d+\.\d+\.\d+", versao or ""):
        return None
    partes = tuple(int(parte) for parte in versao.split("."))
    return partes[0], partes[1], partes[2]


# ---------------------------------------------------------------------------
# Manifesto
# ---------------------------------------------------------------------------


def hash_arquivo(caminho: Path) -> str:
    digest = hashlib.sha256()
    with caminho.open("rb") as origem:
        for bloco in iter(lambda: origem.read(1 << 16), b""):
            digest.update(bloco)
    return digest.hexdigest()


def gerenciado(relativo: Path) -> bool:
    """Este caminho entra no manifesto auto-atualizável?"""
    partes = relativo.parts
    if not partes or relativo.is_absolute() or ".." in partes:
        return False
    if any(parte in PASTAS_IGNORADAS for parte in partes):
        return False
    if relativo.name in ARQUIVOS_IGNORADOS:
        return False
    if relativo.suffix.lower() in SUFIXOS_IGNORADOS and relativo.as_posix() not in ARQUIVOS_BINARIOS_PUBLICOS:
        return False
    if relativo.name.startswith(".env"):
        return False
    return True


def _caminhos_rastreados_git(base: Path) -> list[Path]:
    """Lista caminhos do índice Git para empacotar sem arquivos locais ignorados.

    O gerador do manifesto deve falhar fechado se não estiver em um checkout:
    enumerar tudo que existe no disco pode publicar segredos ou artefatos locais.
    """
    try:
        resultado = subprocess.run(
            ["git", "-C", str(base), "ls-files", "--cached", "-z"],
            check=True, capture_output=True, timeout=15,
        )
    except (OSError, subprocess.SubprocessError) as erro:
        raise RuntimeError("Manifesto release exige checkout Git; caminhos locais não rastreados foram recusados.") from erro
    return [Path(os.fsdecode(parte)) for parte in resultado.stdout.split(b"\0") if parte]


def arquivos_gerenciaveis(raiz: Path | None = None, *, apenas_rastreados: bool = False) -> list[Path]:
    """Arquivos do projeto que o atualizador controla, em ordem estável."""
    base = Path(raiz) if raiz is not None else Path(__file__).resolve().parents[1]
    candidatos = ((base / relativo for relativo in _caminhos_rastreados_git(base))
                  if apenas_rastreados else base.rglob("*"))
    encontrados: list[Path] = []
    for caminho in sorted(candidatos):
        if caminho.is_symlink() or not caminho.is_file():
            continue
        relativo = caminho.relative_to(base)
        if not gerenciado(relativo):
            continue
        try:
            if caminho.stat().st_size > MAX_ARQUIVO:
                continue
        except OSError:
            continue
        encontrados.append(relativo)
    return encontrados


def gerar_manifesto(*, raiz: Path | None = None, versao: str = "", agora: datetime | None = None,
                     apenas_rastreados: bool = False) -> dict[str, Any]:
    """Monta o manifesto. Para release, restringe a arquivos do índice Git."""
    base = Path(raiz) if raiz is not None else Path(__file__).resolve().parents[1]
    arquivos: dict[str, dict[str, Any]] = {}
    for relativo in arquivos_gerenciaveis(base, apenas_rastreados=apenas_rastreados):
        puro = relativo.as_posix()
        try:
            arquivos[puro] = {
                "sha256": hash_arquivo(base / relativo),
                "bytes": (base / relativo).stat().st_size,
            }
        except OSError:
            continue
    return {
        "versao": versao or _versao_do_pacote(base),
        "gerado": (agora or datetime.now(timezone.utc)).isoformat(timespec="seconds"),
        "arquivos": arquivos,
    }


def _cache_de_hashes(base: Path) -> Path:
    return base / "storage" / "atualizacao" / "hash-cache.json"


def hashes_locais(raiz: Path | None = None) -> dict[str, str]:
    """`caminho -> sha256` do que está no disco agora (só o gerenciável).

    0.105.96 — com cache por (mtime_ns, tamanho) em
    `storage/atualizacao/hash-cache.json`: o watchdog roda esta varredura
    a cada checagem automática, e hashear os ~1170 arquivos toda vez
    pesava no PC velho do dono sem necessidade. Arquivo com stat igual ao
    da última vez reaproveita o hash; mudou stat, hasheia de novo. O
    compromisso é o caso patológico de conteúdo trocado mantendo tamanho
    e mtime_ns idênticos — a aplicação de atualização sempre reescreve o
    arquivo (mtime muda), então o delta real não é afetado."""
    base = Path(raiz) if raiz is not None else Path(__file__).resolve().parents[1]
    caminho_cache = _cache_de_hashes(base)
    cache: dict[str, Any] = {}
    try:
        lido = json.loads(caminho_cache.read_text(encoding="utf-8"))
        if isinstance(lido, dict):
            cache = lido
    except (OSError, ValueError):
        cache = {}
    saida: dict[str, str] = {}
    mudou = False
    for relativo in arquivos_gerenciaveis(base):
        puro = relativo.as_posix()
        caminho = base / relativo
        try:
            stat = caminho.stat()
        except OSError:
            continue
        entrada = cache.get(puro)
        if (
            isinstance(entrada, list) and len(entrada) == 3
            and entrada[0] == stat.st_mtime_ns and entrada[1] == stat.st_size
            and isinstance(entrada[2], str)
        ):
            saida[puro] = entrada[2]
            continue
        try:
            digest = hash_arquivo(caminho)
        except OSError:
            continue
        saida[puro] = digest
        cache[puro] = [stat.st_mtime_ns, stat.st_size, digest]
        mudou = True
    obsoletas = [chave for chave in cache if chave not in saida]
    if obsoletas:
        for chave in obsoletas:
            del cache[chave]
        mudou = True
    if mudou:
        try:
            caminho_cache.parent.mkdir(parents=True, exist_ok=True)
            caminho_cache.write_text(
                json.dumps(cache, ensure_ascii=False), encoding="utf-8"
            )
        except OSError:
            pass
    return saida


def comparar(remoto: dict[str, Any], local: dict[str, str]) -> dict[str, Any]:
    """O que baixar, o que já está igual e o que sobrou de versões antigas."""
    arquivos = remoto.get("arquivos") or {}
    if not isinstance(arquivos, dict) or not arquivos:
        raise ValueError("O manifesto remoto está vazio ou em formato desconhecido.")
    baixar: list[dict[str, Any]] = []
    iguais = 0
    bytes_total = 0
    for caminho, dados in sorted(arquivos.items()):
        esperado = str((dados or {}).get("sha256") or "")
        tamanho = int((dados or {}).get("bytes") or 0)
        if not esperado:
            continue
        if local.get(caminho) == esperado:
            iguais += 1
            continue
        baixar.append({"caminho": caminho, "sha256": esperado, "bytes": tamanho,
                       "novo": caminho not in local})
        bytes_total += tamanho
    extras = sorted(caminho for caminho in local if caminho not in arquivos)
    return {
        "baixar": baixar,
        "iguais": iguais,
        "extras": extras,
        "bytes": bytes_total,
        "total_remoto": len(arquivos),
    }


# ---------------------------------------------------------------------------
# Rede — uma função só, trocável em teste
# ---------------------------------------------------------------------------


def _baixar_url(url: str) -> bytes:
    """GET simples com teto de tamanho. Sem token, sem redirecionamento aberto."""
    import httpx  # noqa: PLC0415

    with httpx.Client(timeout=TIMEOUT, follow_redirects=True) as cliente:
        resposta = cliente.get(url, headers={"User-Agent": "JARVIS-atualizacao"})
        resposta.raise_for_status()
        if len(resposta.content) > MAX_ARQUIVO:
            raise ValueError(f"arquivo grande demais para atualização ({len(resposta.content)} bytes)")
        return resposta.content


def _baixar_pela_api(caminho: str) -> bytes:
    """Baixa **um** arquivo pela API do GitHub — a rota que passa onde o `raw` não passa.

    `raw.githubusercontent.com` é bloqueado por DNS/operadora com frequência (no PC
    do dono devolvia 000). A API entrega o mesmo conteúdo e responde 200. Falha
    aqui não é problema: o chamador registra a falha por arquivo e o `.bat` ainda
    tem o zip inteiro como último recurso.
    """
    import httpx  # noqa: PLC0415

    url = API_ARQUIVO.format(caminho=caminho.replace("\\", "/"))
    with httpx.Client(timeout=TIMEOUT, follow_redirects=True) as cliente:
        resposta = cliente.get(
            url,
            headers={
                "User-Agent": "JARVIS-atualizacao",
                "Accept": "application/vnd.github.raw",
                "X-GitHub-Api-Version": "2022-11-28",
            },
        )
        resposta.raise_for_status()
        if len(resposta.content) > MAX_ARQUIVO:
            raise ValueError(f"arquivo grande demais para atualização ({len(resposta.content)} bytes)")
        return resposta.content


def rota_funciona(baixar: Callable[[str], bytes] | None = None) -> dict[str, Any]:
    """A rota principal responde? Se não, qual usar.

    0.95.14 — o dono não pode ser obrigado a descobrir que o `raw` está
    bloqueado. Esta função **mede** antes: tenta o manifesto pela base normal
    e, se falhar, confirma se o `codeload` está de pé (é de lá que vem o zip).

    Nunca lança: uma sonda que quebra não pode impedir a mensagem de sair.
    """
    obter = baixar or _baixar_url
    try:
        obter(f"{_base()}/{NOME_MANIFESTO}")
        return {"rota": "raw", "funciona": True, "motivo": ""}
    except Exception as exc:  # noqa: BLE001 - a falha é o resultado
        primeiro = f"{type(exc).__name__}: {exc}"
    try:
        pedaco = obter(BASE_CODELOAD)
        if pedaco[:2] == b"PK":
            return {
                "rota": "codeload",
                "funciona": True,
                "motivo": primeiro,
                "tamanho_zip": len(pedaco),
            }
        return {"rota": "nenhuma", "funciona": False, "motivo": primeiro}
    except Exception as exc:  # noqa: BLE001
        return {
            "rota": "nenhuma",
            "funciona": False,
            "motivo": f"{primeiro} / codeload: {type(exc).__name__}: {exc}",
        }


def _buscar_manifesto(baixar: Callable[[str], bytes] | None = None) -> dict[str, Any]:
    """O manifesto, pela rota que responder.

    0.99.1 — sem o plano B aqui, nada do delta presta quando o `raw` cai: o
    manifesto falha primeiro, a checagem desiste, e o `.bat` baixa o zip inteiro.
    Foi exatamente a causa de "está baixando todos os arquivos em vez de só os
    alterados". A rota da API usa o mesmo endpoint de conteúdo, com o mesmo
    sha256 conferido depois por arquivo.
    """
    obter = baixar or _baixar_url
    try:
        bruto = obter(f"{_base()}/{NOME_MANIFESTO}")
    except Exception:  # noqa: BLE001 - a próxima rota decide
        if baixar is not None:
            raise  # executor injetado é a rede inteira nos testes
        bruto = _baixar_pela_api(NOME_MANIFESTO)
    try:
        return json.loads(bruto.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ValueError("O manifesto remoto não é JSON válido.") from exc


# ---------------------------------------------------------------------------
# Palco: baixar para um canto, sem tocar no que roda
# ---------------------------------------------------------------------------


def _projeto(projeto: Path | None = None) -> Path:
    return Path(projeto) if projeto is not None else Path(__file__).resolve().parents[1]


def _pasta_palco(versao: str, raiz: Path | None = None) -> Path:
    base = Path(raiz) if raiz is not None else Path(dados_locais.raiz())
    seguro = re.sub(r"[^0-9A-Za-z._-]+", "-", versao or "sem-versao")[:40]
    return base / "atualizacao" / seguro


def _estado_arquivo(raiz: Path | None = None) -> Path:
    base = Path(raiz) if raiz is not None else Path(dados_locais.raiz())
    return base / "atualizacao" / "estado.json"


def estado(raiz: Path | None = None) -> dict[str, Any]:
    """O que a última checagem e o último palco deixaram registrado."""
    arquivo = _estado_arquivo(raiz)
    try:
        salvo = json.loads(arquivo.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        salvo = {}
    pronto: list[str] = []
    base = Path(raiz) if raiz is not None else Path(dados_locais.raiz())
    pasta_raiz = base / "atualizacao"
    if pasta_raiz.is_dir():
        pronto = sorted(
            caminho.name for caminho in pasta_raiz.iterdir()
            if caminho.is_dir() and (caminho / "pronto.json").is_file()
        )
    projeto = Path(__file__).resolve().parents[1]
    return {
        "ligado": ligado(),
        # Duas coisas diferentes: "avisar" (ligado) e "aplicar sozinho" (automático).
        "automatico": auto_ligado(projeto) and not (projeto / ".git").exists(),
        "motivo_auto": (
            "pasta com Git: use o atualizar.bat"
            if (projeto / ".git").exists() and auto_ligado(projeto)
            else ""
        ),
        "base": _base(),
        "local": _versao_local(),
        "ultima_checagem": salvo.get("ultima_checagem", ""),
        "disponivel": salvo.get("disponivel", False),
        "remota": salvo.get("remota", ""),
        "remota_mais_antiga": salvo.get("remota_mais_antiga", False),
        "a_baixar": salvo.get("a_baixar", 0),
        "bytes": salvo.get("bytes", 0),
        "palcos_prontos": pronto,
        "como_aplicar": "skill `atualizacao.aplicar` (ou atualizar.bat) e depois reiniciar a API",
    }


def _versao_local(projeto: Path | None = None) -> str:
    return _versao_do_pacote(_projeto(projeto)) or VERSAO


def _gravar_estado(dados: dict[str, Any], raiz: Path | None = None) -> None:
    arquivo = _estado_arquivo(raiz)
    arquivo.parent.mkdir(parents=True, exist_ok=True)
    arquivo.write_text(json.dumps(dados, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def verificar(
    *,
    raiz: Path | None = None,
    projeto: Path | None = None,
    baixar: Callable[[str], bytes] | None = None,
    forcar: bool = False,
) -> dict[str, Any]:
    """Há versão nova? Baixa **só o manifesto** e compara com os hashes locais.

    `forcar=True` checa mesmo com `JARVIS_ATUALIZACAO=0` — é o que a skill faz
    quando você pede de propósito (“tem versão nova?”).
    """
    if not forcar and not ligado():
        return {
            "ligado": False,
            "checou": False,
            "motivo": (
                "A checagem automática está desligada. Peça de novo com `forcar` "
                "(skill) ou ligue `JARVIS_ATUALIZACAO=1` no `.env`."
            ),
        }
    inicio = time.perf_counter()
    try:
        remoto = _buscar_manifesto(baixar)
        versao_remota = str(remoto.get("versao") or "")
        versao_local = _versao_local(projeto)
        tripla_remota = _tripla_versao(versao_remota)
        tripla_local = _tripla_versao(versao_local)
        if tripla_remota is not None and tripla_local is not None and tripla_remota < tripla_local:
            # Uma branch/manifesto velho pode ter muitos hashes diferentes e
            # parecer uma atualização. Nunca deixe o usuário aplicar downgrade.
            resultado_antigo = {
                "ligado": True,
                "checou": True,
                "local": versao_local,
                "remota": versao_remota,
                "remota_mais_antiga": True,
                "disponivel": False,
                "a_baixar": 0,
                "iguais": 0,
                "total_remoto": len(remoto.get("arquivos") or {}),
                "bytes": 0,
                "ms": round((time.perf_counter() - inicio) * 1000, 1),
                "publicado": str(remoto.get("gerado") or ""),
                "resumo": (
                    f"Fonte de atualização atrasada: o manifesto oferece {versao_remota}, "
                    f"mais antiga que a instalação {versao_local}. Bloqueei a atualização; "
                    "nenhum arquivo foi baixado ou alterado. Corrija a fonte para a branch main."
                ),
                "motivo": "downgrade bloqueado; nenhuma cópia ou fallback deve ser executado",
            }
            salvo = dict(estado(raiz))
            salvo.update({
                "ultima_checagem": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                "disponivel": False,
                "remota": versao_remota,
                "a_baixar": 0,
                "bytes": 0,
                "remota_mais_antiga": True,
            })
            _gravar_estado(salvo, raiz)
            return resultado_antigo
        local_hashes = hashes_locais(projeto)
        diferenca = comparar(remoto, local_hashes)
    except Exception as exc:  # rede, json, manifesto vazio
        sonda = rota_funciona(baixar)
        if sonda["rota"] == "codeload":
            plano = (
                "`raw.githubusercontent.com` está bloqueado nesta rede, mas o `codeload` "
                "funciona. O `atualizar.bat` já cai para ele sozinho: rode o `.bat` e ele "
                "baixa o zip inteiro. Esta checagem por arquivo não passa dessa porta."
            )
        else:
            plano = (
                "Nenhuma das duas rotas respondeu (raw e codeload). Verifique a internet "
                "e, se estiver em rede com filtro, use outra rede. O `atualizar.bat` "
                "tenta o zip inteiro mesmo assim."
            )
        return {
            "ligado": True,
            "checou": False,
            "motivo": f"Não consegui falar com o GitHub: {type(exc).__name__}: {exc}",
            "rota": sonda["rota"],
            "plano_b": plano,
        }

    mudou = bool(diferenca["baixar"])
    resultado = {
        "ligado": True,
        "checou": True,
        "local": versao_local,
        "remota": versao_remota,
        "disponivel": mudou,
        "a_baixar": len(diferenca["baixar"]),
        "iguais": diferenca["iguais"],
        "total_remoto": diferenca["total_remoto"],
        "bytes": diferenca["bytes"],
        "extras": diferenca["extras"][:50],
        "ms": round((time.perf_counter() - inicio) * 1000, 1),
        "publicado": str(remoto.get("gerado") or ""),
        "resumo": (
            _resumo(
                versao_local,
                versao_remota,
                len(diferenca["baixar"]),
                diferenca["bytes"],
                str(remoto.get("gerado") or ""),
            )
            if mudou
            else _JA_NA_ULTIMA.format(
                versao=versao_local,
                quando=(
                    f" (publicada em {data_publicada(str(remoto.get('gerado') or ''))})"
                    if data_publicada(str(remoto.get("gerado") or ""))
                    else ""
                ),
            )
        ),
    }
    salvo = dict(estado(raiz))
    salvo.update({
        "ultima_checagem": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "disponivel": mudou,
        "remota": versao_remota,
        "remota_mais_antiga": False,
        "a_baixar": len(diferenca["baixar"]),
        "bytes": diferenca["bytes"],
    })
    _gravar_estado(salvo, raiz)
    return resultado


_JA_NA_ULTIMA = "Já está na última versão publicada: {versao}{quando}."


def data_publicada(gerado: str) -> str:
    """A data do manifesto numa forma curta e honesta: “17/11 09:12 UTC”.

    O dono pergunta “tem versão nova?” e recebe um número. Só o número não diz
    se a resposta é de hoje ou de semana passada — e foi assim que ele atualizou
    e continuou sem saber se algo tinha mudado (0.91.33).
    """
    texto = (gerado or "").strip()
    if not texto:
        return ""
    from datetime import datetime, timezone

    try:
        quando = datetime.fromisoformat(texto.replace("Z", "+00:00"))
    except ValueError:
        return ""
    if quando.tzinfo is not None:
        quando = quando.astimezone(timezone.utc)
    nome = "UTC" if quando.tzinfo is not None else "local"
    return f"{quando.strftime('%d/%m %H:%M')} {nome}"


def _resumo(
    versao_local: str,
    versao_remota: str,
    quantos: int,
    bytes_: int,
    gerado: str = "",
) -> str:
    """A frase do aviso — e ela não pode mentir sobre a versão.

    Se o número da versão é o mesmo mas o conteúdo diverge (arquivo editado à
    mão, cópia antiga com um arquivo novo), dizer “versão nova: 0.75.0 (a sua é
    0.75.0)” confunde. Aí a frase é sobre arquivos, não sobre versão.
    """
    quando = data_publicada(gerado)
    quando_txt = f", publicada em {quando}" if quando else ""
    if versao_remota and versao_remota != versao_local:
        return (
            f"Versão nova: {versao_remota} (a sua é {versao_local}){quando_txt}. "
            f"{quantos} arquivo(s), {_mb(bytes_)} — em vez do zip inteiro."
        )
    if not versao_remota:
        return f"{quantos} arquivo(s) diferente(s) do publicado: {_mb(bytes_)}."
    return (
        f"Mesma versão ({versao_local}){quando_txt.replace(', publicada', ', publicada')}, "
        f"{quantos} arquivo(s) diferente(s) do publicado: {_mb(bytes_)}."
    )


def _mb(bytes_: int) -> str:
    if bytes_ >= 1024 * 1024:
        return f"{bytes_ / (1024 * 1024):.1f} MB"
    return f"{max(1, round(bytes_ / 1024))} KB"


def preparar(
    *,
    raiz: Path | None = None,
    projeto: Path | None = None,
    baixar: Callable[[str], bytes] | None = None,
) -> dict[str, Any]:
    """Baixa **só os arquivos que mudaram** para o palco. Nada é aplicado ainda."""
    checagem = verificar(raiz=raiz, projeto=projeto, baixar=baixar, forcar=True)
    if not checagem.get("checou"):
        return checagem
    if not checagem.get("disponivel"):
        return {**checagem, "preparado": False, "motivo": "Nada mudou: não há o que baixar."}

    remoto = _buscar_manifesto(baixar)
    local_hashes = hashes_locais(projeto)
    diferenca = comparar(remoto, local_hashes)
    pasta = _pasta_palco(str(remoto.get("versao") or ""), raiz)
    if pasta.is_dir():
        shutil.rmtree(pasta, ignore_errors=True)
    (pasta / "files").mkdir(parents=True, exist_ok=True)

    obter = baixar or _baixar_url
    baixados: list[dict[str, Any]] = []
    falhas: list[dict[str, str]] = []
    for item in diferenca["baixar"]:
        caminho = item["caminho"]
        url = f"{_base()}/{caminho}"
        conteudo = b""
        erro_raw = ""
        try:
            conteudo = obter(url)
        except Exception as exc:  # noqa: BLE001 - a próxima rota decide
            erro_raw = f"{type(exc).__name__}: {exc}"
        if not conteudo and baixar is None:
            # 0.99.1 — `raw` bloqueado é o caso real do dono (000). Antes de
            # desistir do delta, tenta a **API**, que entrega arquivo por arquivo
            # e passa por onde o `raw` não passa. Sem isto, cada arquivo falhava e
            # o `.bat` caía no zip inteiro — baixando tudo para trocar poucos.
            try:
                conteudo = _baixar_pela_api(caminho)
            except Exception as exc:  # noqa: BLE001
                falhas.append({
                    "caminho": caminho,
                    "motivo": f"raw: {erro_raw} / api: {type(exc).__name__}: {exc}",
                })
                continue
        elif not conteudo:
            falhas.append({"caminho": caminho, "motivo": erro_raw or "conteúdo vazio"})
            continue
        if hashlib.sha256(conteudo).hexdigest() != item["sha256"]:
            # Não “aplica assim mesmo”: arquivo que não confere é recusado.
            falhas.append({"caminho": caminho, "motivo": "sha256 não confere com o manifesto"})
            continue
        destino = pasta / "files" / caminho
        destino.parent.mkdir(parents=True, exist_ok=True)
        destino.write_bytes(conteudo)
        baixados.append({"caminho": caminho, "bytes": len(conteudo), "novo": item["novo"]})

    pronto = not falhas
    registro = {
        "versao": str(remoto.get("versao") or ""),
        "quando": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "baixados": baixados,
        "falhas": falhas,
        "extras": diferenca["extras"],
        "pronto": pronto,
    }
    (pasta / "pronto.json").write_text(json.dumps(registro, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    # 0.99.4 — `motivo` **nominal**. Antes, o palco falho voltava sem `motivo` e o
    # `--auto` caía no genérico "o download não fechou": o dono via a mensagem e
    # não sabia **qual** arquivo tinha falhado nem por quê. Agora o terminal diz o
    # nome e a razão do primeiro que falhou — e a lista inteira vai em `falhas`.
    motivo = ""
    if not pronto:
        primeiro = next((f for f in falhas if f.get("caminho")), None)
        if primeiro:
            motivo = f"{primeiro['caminho']}: {primeiro.get('motivo') or 'falhou'}"
            if len(falhas) > 1:
                motivo += f" (e mais {len(falhas) - 1})"
        else:
            motivo = f"{len(falhas)} arquivo(s) não conferiram"

    return {
        **checagem,
        "preparado": pronto,
        "palco": str(pasta),
        "baixados": len(baixados),
        "bytes_baixados": sum(item["bytes"] for item in baixados),
        "falhas": falhas,
        "motivo": motivo,
        "resumo": (
            f"Baixei {len(baixados)} arquivo(s), {_mb(sum(i['bytes'] for i in baixados))}, "
            f"para o palco. Nada foi aplicado ainda."
            if pronto
            else f"Baixei {len(baixados)} e falharam {len(falhas)}: o palco não é confiável. "
                 f"{motivo}. Use o atualizar.bat."
        ),
    }


def aplicar(
    *,
    versao: str = "",
    raiz: Path | None = None,
    confirmado: bool = False,
    projeto: Path | None = None,
    agora: datetime | None = None,
) -> dict[str, Any]:
    """Copia o palco para o projeto, com backup do que for substituído.

    Só roda com `confirmado=True` e só a partir de um palco marcado como pronto —
    isto é, com todos os arquivos baixados e conferidos. Depois de aplicar, a API
    precisa reiniciar: é o processo velho carregado na memória.
    """
    if not confirmado:
        raise ValueError("Falta confirmação explícita para aplicar a atualização.")
    base_dados = Path(raiz) if raiz is not None else Path(dados_locais.raiz())
    raiz_projeto = Path(projeto) if projeto is not None else Path(__file__).resolve().parents[1]
    pasta_raiz = base_dados / "atualizacao"
    if versao:
        pasta = _pasta_palco(versao, raiz)
    else:
        candidatos = sorted(
            (c for c in pasta_raiz.iterdir() if c.is_dir() and (c / "pronto.json").is_file()),
            key=lambda c: (c / "pronto.json").stat().st_mtime,
        ) if pasta_raiz.is_dir() else []
        if not candidatos:
            raise ValueError("Não há atualização baixada e conferida para aplicar.")
        pasta = candidatos[-1]

    registro = json.loads((pasta / "pronto.json").read_text(encoding="utf-8"))
    if not registro.get("pronto"):
        raise ValueError("O palco tem falhas: aplicar agora deixaria a instalação pela metade.")

    carimbo = (agora or datetime.now(timezone.utc)).strftime("%Y%m%d-%H%M%S")
    backup = pasta_raiz / f"backup-{carimbo}"
    aplicados: list[str] = []
    novos: list[str] = []
    recusados: list[str] = []
    falharam: list[dict[str, str]] = []
    for item in registro.get("baixados") or []:
        relativo = str(item.get("caminho") or "")
        alvo_relativo = Path(relativo)
        # O pronto.json veio da rede: caminho com "..", raiz absoluta ou fora do
        # que o manifesto gerencia não se aplica nem com confirmação.
        if (
            not relativo
            or alvo_relativo.is_absolute()
            or ".." in alvo_relativo.parts
            or not gerenciado(alvo_relativo)
        ):
            recusados.append(relativo or "(vazio)")
            continue
        origem = pasta / "files" / relativo
        if not origem.is_file():
            recusados.append(relativo)
            continue
        destino = raiz_projeto / relativo
        try:
            if destino.exists():
                alvo = backup / relativo
                alvo.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(destino, alvo)
                aplicados.append(relativo)
            else:
                novos.append(relativo)
            destino.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(origem, destino)
        except OSError as exc:
            # 0.95.15 — no Windows o arquivo pode estar aberto pelo processo em
            # execução (o `.py` que está rodando, o `.pyc` que ele acabou de
            # gravar). Antes, isto estourava no meio da cópia: metade aplicada,
            # nenhum relatório. Agora entra como pendência e os outros seguem.
            if relativo in aplicados:
                aplicados.remove(relativo)
            if relativo in novos:
                novos.remove(relativo)
            falharam.append({"caminho": relativo, "motivo": f"{type(exc).__name__}: {exc}"})

    resultado = {
        "aplicado": True,
        "versao": registro.get("versao", ""),
        "substituidos": aplicados,
        "adicionados": novos,
        "backup": str(backup) if aplicados else "",
        "recusados": recusados,
        "falharam": falharam,
        "abaixo_de_storage": str(pasta),
        # 0.95.15 — o dono pediu "atualizar sem precisar fechar o servidor".
        # Pedir para fechar a janela no X era trabalho manual e o único caminho.
        "reiniciar": (
            f"{len(falharam)} arquivo(s) não puderam ser gravados (provavelmente abertos "
            "pelo processo). Rode **atualizar.bat** (duplo clique): ele para a API, "
            "aplica o que faltou e sobe de novo — você não fecha janela nenhuma."
            if falharam else
            "**Isto ainda não está valendo.** O código novo está no disco, mas o "
            "processo que responde agora continua o antigo — é por isso que uma "
            "correção aplicada parece não ter efeito. Peça \"aplica a atualização\" "
            "de novo (o reinício vem junto) ou rode **atualizar.bat** (duplo clique), "
            "que reinicia sozinho."
        ),
        "como_voltar": (
            f"Copie de volta o conteúdo de `{backup}` por cima do projeto."
            if aplicados else "Nada foi substituído: só arquivos novos."
        ),
    }
    salvo = dict(estado(raiz))
    salvo.update({"aplicada": registro.get("versao", ""), "aplicada_em": carimbo, "disponivel": False})
    _gravar_estado(salvo, raiz)
    return resultado


# ---------------------------------------------------------------------------
# Desfazer e conferir a árvore (0.99.4)
# ---------------------------------------------------------------------------
#
# O dono levou `ImportError: cannot import name 'LeanError' from 'server.lean'`
# **depois** de atualizar: `skill_registry.py` era novo e `lean.py` era velho. A
# atualização tem três travas para não aplicar palco incompleto, e ainda assim a
# árvore dele ficou mista — o que faltava era (a) poder **voltar** e (b) alguém
# **conferir** a árvore antes de a API subir. Sem isso, um arquivo velho no meio
# de arquivos novos derruba o JARVIS e não há saída a não ser baixar 4,8 MB com
# a mão.


def _backups_do_palco(raiz: Path | None = None) -> list[Path]:
    """Pastas `backup-*` da mais nova para a mais velha."""
    base = Path(raiz) if raiz is not None else Path(dados_locais.raiz())
    pasta_raiz = base / "atualizacao"
    if not pasta_raiz.is_dir():
        return []
    return sorted(
        (c for c in pasta_raiz.iterdir() if c.is_dir() and c.name.startswith("backup-")),
        key=lambda c: c.name,
        reverse=True,
    )


def desfazer(*, raiz: Path | None = None, projeto: Path | None = None) -> dict[str, Any]:
    """Devolve os arquivos do backup mais recente para o projeto.

    Existe porque uma atualização que deixa a instalação pior do que estava
    precisa ter volta. O `aplicar` já copia o que vai substituir para
    `atualizacao/backup-<carimbo>`; isto é o caminho de volta, sem git e sem
    baixar nada.

    Não apaga o arquivo novo que só existia na versão nova: devolver o antigo é o
    objetivo, e remover por conta própria poderia apagar algo que o dono criou.
    Esses ficam listados em `sobraram` para ele decidir.
    """
    projeto = Path(projeto) if projeto is not None else Path(__file__).resolve().parents[1]
    backups = _backups_do_palco(raiz)
    if not backups:
        return {
            "desfeito": False,
            "motivo": "Não há backup de atualização para onde voltar.",
            "restaurados": [],
        }
    origem = backups[0]
    restaurados: list[str] = []
    falharam: list[dict[str, str]] = []
    for arquivo in sorted(origem.rglob("*")):
        if not arquivo.is_file():
            continue
        relativo = arquivo.relative_to(origem).as_posix()
        if not gerenciado(Path(relativo)):
            continue
        destino = projeto / relativo
        try:
            destino.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(arquivo, destino)
            restaurados.append(relativo)
        except OSError as exc:
            falharam.append({"caminho": relativo, "motivo": f"{type(exc).__name__}: {exc}"})

    # A instalação volta a ser a de antes, e o carimbo de "já apliquei" tem de
    # sair junto: `estado()` guarda `aplicada` em `atualizacao.json`, e se ele
    # continuar apontando para a versão que acabei de desfazer a próxima subida
    # acha que está tudo em dia e **nunca** tenta de novo — o JARVIS ficaria
    # parado na versão velha sem ninguém entender por quê.
    if restaurados:
        try:
            arquivo_estado = (Path(raiz) if raiz is not None else Path(dados_locais.raiz())) / "atualizacao.json"
            if arquivo_estado.is_file():
                salvo = json.loads(arquivo_estado.read_text(encoding="utf-8"))
                salvo.pop("aplicada", None)
                salvo.pop("aplicada_em", None)
                salvo["disponivel"] = True
                arquivo_estado.write_text(
                    json.dumps(salvo, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
                )
        except (OSError, ValueError):
            # Não poder limpar o carimbo não invalida a volta: os arquivos já
            # voltaram, que é o que faz o JARVIS subir de novo.
            pass

    return {
        "desfeito": bool(restaurados),
        "backup": str(origem),
        "restaurados": restaurados,
        "falharam": falharam,
        "resumo": (
            f"Voltei {len(restaurados)} arquivo(s) do backup {origem.name}."
            if restaurados
            else "O backup estava vazio: nada a restaurar."
        ),
    }


def conferir_arvore(projeto: Path | None = None) -> dict[str, Any]:
    """A árvore consegue ser importada? Roda **antes** de a API subir.

    O defeito real não foi o `ImportError`: foi descobrir isso só quando a API
    tentou subir, com o processo já morto e o dono na frente de um traceback. Uma
    varredura de import é barata perto de um JARVIS que não abre.

    Não importa de verdade — isso carregaria meio projeto e teria efeito
    colateral. Pergunta ao `ast` se todo `from .X import a, b` existe como
    definição (ou import) no arquivo `X`. É a checagem que pega exatamente o caso
    do `LeanError`.
    """
    raiz = Path(projeto) if projeto is not None else Path(__file__).resolve().parents[1]
    problemas: list[dict[str, str]] = []

    def nomes_definidos(caminho: Path) -> set[str]:
        try:
            arvore = ast.parse(caminho.read_text(encoding="utf-8", errors="replace"))
        except (OSError, SyntaxError):
            return set()
        nomes: set[str] = set()

        def colher_alvo(alvo: ast.expr) -> None:
            if isinstance(alvo, ast.Name):
                nomes.add(alvo.id)
            elif isinstance(alvo, (ast.Tuple, ast.List)):
                for item in alvo.elts:
                    colher_alvo(item)

        def colher(corpo: list[ast.stmt]) -> None:
            # 0.105.92 — só o corpo principal não basta: `pydantic_compat.py`
            # define BaseModel/Field/ConfigDict... dentro de `if _MAJOR >= 2:
            # ... else: ...` (pydantic v2/v1). Sem descer nos ramos de
            # módulo, o conferidor via 13 imports "quebrados" numa árvore
            # sã e desfazia TODA atualização automática (o PC ficou na
            # 0.105.90 com a 0.105.91 "incompleta"). Desce em If/Try/With/
            # laços de módulo; NÃO desce em def/class (nome de função ou de
            # método não é nome de módulo).
            for no in corpo:
                if isinstance(no, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                    nomes.add(no.name)
                elif isinstance(no, ast.Assign):
                    for alvo in no.targets:
                        colher_alvo(alvo)
                elif isinstance(no, ast.AnnAssign):
                    colher_alvo(no.target)
                elif isinstance(no, ast.Import):
                    for alias in no.names:
                        nomes.add(alias.asname or alias.name.split(".")[0])
                elif isinstance(no, ast.ImportFrom):
                    for alias in no.names:
                        nomes.add(alias.asname or alias.name)
                elif isinstance(no, ast.If):
                    colher(no.body)
                    colher(no.orelse)
                elif isinstance(no, ast.Try) or type(no).__name__ == "TryStar":
                    colher(no.body)  # type: ignore[attr-defined]
                    for tratador in no.handlers:  # type: ignore[attr-defined]
                        colher(tratador.body)
                    colher(no.orelse)  # type: ignore[attr-defined]
                    colher(no.finalbody)  # type: ignore[attr-defined]
                elif isinstance(no, (ast.With, ast.AsyncWith)):
                    colher(no.body)
                elif isinstance(no, (ast.For, ast.AsyncFor)):
                    colher_alvo(no.target)
                    colher(no.body)
                    colher(no.orelse)
                elif isinstance(no, ast.While):
                    colher(no.body)
                    colher(no.orelse)

        colher(arvore.body)
        return nomes

    for arquivo in sorted((raiz / "server").glob("*.py")):
        try:
            arvore = ast.parse(arquivo.read_text(encoding="utf-8", errors="replace"))
        except (OSError, SyntaxError) as exc:
            problemas.append({"arquivo": arquivo.name, "motivo": f"não abre: {exc}"})
            continue
        for no in ast.walk(arvore):
            if not isinstance(no, ast.ImportFrom) or no.level != 1 or not no.module:
                continue
            irmao = raiz / "server" / f"{no.module.split('.')[0]}.py"
            if not irmao.is_file():
                continue
            definidos = nomes_definidos(irmao)
            for alias in no.names:
                if alias.name == "*":
                    continue
                if alias.name not in definidos:
                    problemas.append({
                        "arquivo": arquivo.name,
                        "falta": alias.name,
                        "em": irmao.name,
                    })

    return {
        "ok": not problemas,
        "problemas": problemas,
        "resumo": (
            "A árvore confere: tudo o que é importado existe."
            if not problemas
            else f"{len(problemas)} import(s) apontam para nome que não existe "
                 f"(primeiro: {problemas[0]['arquivo']} pede {problemas[0].get('falta')} "
                 f"de {problemas[0].get('em')})."
        ),
    }


# ---------------------------------------------------------------------------
# Modo automático: atualizar sozinho ao subir (0.78.0)
# ---------------------------------------------------------------------------

# Arquivos que, se mudarem, exigem `pip install` antes de a API subir.
_ARQUIVOS_DE_DEPENDENCIA = ("requirements.txt", "requirements-dev.txt", "requirements-rapido.txt")


def auto_atualizar(
    *,
    raiz: Path | None = None,
    projeto: Path | None = None,
    baixar: Callable[[str], bytes] | None = None,
) -> dict[str, Any]:
    """Verifica, baixa só o que mudou e aplica — **antes** de a API subir.

    O pedido: *“ué, o JARVIS ainda não se auto atualiza?”*. Não se atualizava
    porque aplicar com o processo velho na memória é o jeito mais fácil de ficar
    com metade de cada versão rodando. A solução não é aplicar no meio do
    expediente: é aplicar **no start**, quando ainda não há processo nenhum.

    ## As três travas

    1. **Nunca derruba o start.** Rede fora, GitHub bloqueado, arquivo com hash
       estranho: o JARVIS sobe na versão atual e diz o motivo no terminal.
    2. **Nunca aplica palco com falha.** Se um único arquivo não conferiu, nada é
       copiado.
    3. **Nunca em pasta com `.git`.** Ali quem manda é `git`, e aplicar arquivo
       por cima deixaria a árvore suja — o `evoluir.promover` exige árvore
       limpa, então o automático se recusa em vez de atrapalhar.

    Devolve sempre um dicionário com `resumo` e `motivo`, para o terminal ter o
    que mostrar mesmo quando não havia nada a fazer.
    """
    raiz_projeto = Path(projeto) if projeto is not None else Path(__file__).resolve().parents[1]
    _carregar_env(raiz_projeto)
    if not auto_ligado(raiz_projeto):
        return {
            "automatico": False,
            "pulou": True,
            "motivo": f"desligado ({AMBIENTE_AUTO}=0 no .env).",
            "resumo": "Atualização automática desligada.",
        }

    if (raiz_projeto / ".git").exists():
        return {
            "automatico": True,
            "pulou": True,
            "motivo": "esta pasta é um repositório Git: use atualizar.bat (git fetch + pull).",
            "resumo": "Pasta com Git: atualização automática não se aplica aqui.",
        }

    checagem = verificar(raiz=raiz, projeto=raiz_projeto, baixar=baixar, forcar=True)
    if not checagem.get("checou"):
        return {
            "automatico": True,
            "pulou": True,
            "motivo": checagem.get("motivo") or "não consegui checar",
            "resumo": "Não deu para checar versão nova — seguindo com a atual.",
        }
    if not checagem.get("disponivel"):
        return {
            "automatico": True,
            "pulou": True,
            "ja_ultima": True,
            "versao": checagem.get("local"),
            "motivo": "já está na última versão",
            "resumo": f"Já é a última versão ({checagem.get('local')}).",
        }

    estagio = preparar(raiz=raiz, projeto=raiz_projeto, baixar=baixar)
    if not estagio.get("preparado"):
        return {
            "automatico": True,
            "pulou": True,
            "falhou": True,
            "motivo": estagio.get("motivo") or "o download não fechou",
            "falhas": estagio.get("falhas") or [],
            "resumo": "A atualização não veio inteira — seguindo com a versão atual.",
        }

    aplicada = aplicar(versao=str(estagio.get("remota") or ""), raiz=raiz, projeto=raiz_projeto, confirmado=True)
    mexidos = list(aplicada.get("substituidos") or []) + list(aplicada.get("adicionados") or [])

    # 0.99.4 — aplicado nao e o mesmo que inteiro. O dono levou
    # `ImportError: cannot import name 'LeanError'` **depois** de aplicar: os
    # arquivos vieram, mas um ficou de versao antiga e o JARVIS nao subiu. Aqui
    # a conta fecha antes do start: se a arvore nao importa, volta o backup.
    conferencia = conferir_arvore(raiz_projeto)
    # 0.105.92 — só problema em arquivo MEXIDO por esta atualização pode
    # desfazer. Import quebrado entre dois arquivos que esta atualização
    # não tocou é problema pré-existente (ou falso positivo do conferidor):
    # desfazer por causa dele trava o PC na versão velha para sempre — foi
    # o que aconteceu com a 0.105.91 (13 imports do pydantic_compat, que a
    # atualização nem tocou). O caso LeanError continua barrado: quem pede
    # o nome (`arquivo`) ou quem devia defini-lo (`em`) está nos mexidos.
    if mexidos and not conferencia.get("ok"):
        mexidos_set = set(mexidos)
        relevantes = [
            prob for prob in (conferencia.get("problemas") or [])
            if f"server/{prob.get('arquivo')}" in mexidos_set
            or f"server/{prob.get('em')}" in mexidos_set
        ]
        conferencia = {
            **conferencia,
            "ok": not relevantes,
            "problemas": relevantes,
            "resumo": (
                "A árvore confere: tudo o que é importado existe."
                if not relevantes
                else (
                    f"{len(relevantes)} import(s) apontam para nome que não existe "
                    f"(primeiro: {relevantes[0]['arquivo']} pede {relevantes[0].get('falta')} "
                    f"de {relevantes[0].get('em')})."
                )
            ),
        }
    volta: dict[str, Any] | None = None
    if mexidos and not conferencia.get("ok"):
        volta = desfazer(raiz=raiz, projeto=raiz_projeto)
        return {
            "automatico": True,
            "pulou": False,
            "atualizou": False,
            "desfeito": bool(volta.get("desfeito")),
            "de": checagem.get("local"),
            "para": checagem.get("local"),
            "versao_nova": aplicada.get("versao"),
            "arquivos": mexidos,
            "conferencia": conferencia,
            "motivo": conferencia.get("resumo"),
            "resumo": (
                f"A versao {aplicada.get('versao')} veio incompleta ({conferencia.get('resumo')}). "
                + (
                    f"Voltei {len(volta.get('restaurados') or [])} arquivo(s) e segue a {checagem.get('local')}."
                    if volta.get("desfeito")
                    else "Nao consegui voltar sozinho; rode consertar-arquivos.bat."
                )
            ),
        }
    dependencias = any(caminho in _ARQUIVOS_DE_DEPENDENCIA for caminho in mexidos)
    return {
        "automatico": True,
        "pulou": False,
        "atualizou": True,
        "de": checagem.get("local"),
        "para": aplicada.get("versao"),
        "arquivos": mexidos,
        "backup": aplicada.get("backup"),
        "como_voltar": aplicada.get("como_voltar"),
        "instalar_dependencias": dependencias,
        "resumo": (
            f"Atualizado de {checagem.get('local')} para {aplicada.get('versao')} "
            f"({len(mexidos)} arquivo(s))."
            + (" Dependências mudaram: rodando pip install." if dependencias else "")
        ),
    }


# ---------------------------------------------------------------------------
# CLI — o `atualizar.bat` usa este caminho antes de partir para o zip
# ---------------------------------------------------------------------------


def _cli(argv: list[str] | None = None) -> int:
    import argparse  # noqa: PLC0415

    _carregar_env()

    parser = argparse.ArgumentParser(description="Atualização delta do JARVIS (só o que mudou).")
    parser.add_argument("--verificar", action="store_true")
    parser.add_argument("--preparar", action="store_true")
    parser.add_argument("--aplicar", action="store_true")
    parser.add_argument("--sim", action="store_true", help="Não perguntar (usar só em script).")
    parser.add_argument(
        "--reiniciar",
        action="store_true",
        help="Depois de aplicar, encerra a API antiga e sobe a nova (sem fechar janela).",
    )
    parser.add_argument(
        "--porta",
        type=int,
        default=8000,
        help="Porta da API (para o reinício saber quem encerrar).",
    )
    parser.add_argument(
        "--espera",
        type=float,
        default=0.0,
        help="Segundos a esperar antes de matar a API antiga (usado pelo reinício desacoplado).",
    )
    parser.add_argument(
        "--auto",
        action="store_true",
        help="Atualizar sozinho, sem perguntar (usado pelo iniciar-jarvis.bat antes de subir).",
    )
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)

    try:
        if args.auto:
            dados_auto: dict[str, Any] = auto_atualizar()
            if args.json:
                print(json.dumps(dados_auto, ensure_ascii=False, indent=2))
            else:
                print(f"  {dados_auto.get('resumo', '')}")
                if dados_auto.get("motivo") and not dados_auto.get("atualizou"):
                    print(f"  ({dados_auto['motivo']})")
                for caminho in (dados_auto.get("arquivos") or [])[:8]:
                    print(f"    - {caminho}")
                if dados_auto.get("backup"):
                    print(f"  backup: {dados_auto['backup']}")
            # 4 = atualizou e as dependências mudaram: o .bat roda pip antes de subir.
            if dados_auto.get("atualizou"):
                return 4 if dados_auto.get("instalar_dependencias") else 0
            return 0
        if args.verificar:
            dados: dict[str, Any] = verificar(forcar=True)
        elif args.preparar:
            dados = preparar()
        elif args.aplicar:
            if not args.sim:
                resposta = input("  Aplicar a atualização baixada? [s/N] ").strip().lower()
                if resposta not in {"s", "sim", "y", "yes"}:
                    print("  Cancelado. Nada foi alterado.")
                    return 0
            dados = aplicar(confirmado=True)
            if args.reiniciar:
                dados["reinicio"] = reiniciar(porta=args.porta, espera=args.espera)
        elif args.reiniciar:
            # 0.105.93 — o filho do `reiniciar_desacoplado()` roda SÓ com
            # --reiniciar (sem --aplicar): sem este ramo ele caía no
            # `estado()` e não reiniciava nada — o "aplicar e reiniciar"
            # desacoplado era um no-op em produção. Aqui é reiniciar puro:
            # espera a resposta sair, encerra a API antiga e sobe a nova.
            dados = reiniciar(porta=args.porta, espera=args.espera)
        else:
            dados = estado()
    except Exception as exc:
        print(f"  Falhou: {type(exc).__name__}: {exc}")
        return 1

    if args.json:
        print(json.dumps(dados, ensure_ascii=False, indent=2))
        return 0
    resumo = dados.get("resumo") or dados.get("resposta") or dados.get("motivo") or dados.get("reiniciar") or ""
    if resumo:
        print(f"  {resumo}")
    if dados.get("aplicado") and dados.get("reinicio"):
        reinicio = dados["reinicio"]
        if reinicio.get("reiniciado"):
            print("  API reiniciada: a versao nova ja esta no ar.")
        else:
            print(f"  Aplicado, mas o reinicio nao completou: {reinicio.get('motivo')}")
            print("  Rode atualizar.bat de novo ou abra iniciar-jarvis.bat.")
    # Códigos que o `atualizar.bat` lê: 0 seguiu, 1 falhou (cai no zip),
    # 2 palco com falha (cai no zip), 3 já está na última, 5 fonte mais velha
    # que a instalação (bloqueia sem fallback para um zip possivelmente antigo).
    if "reiniciado" in dados and not dados.get("reiniciado"):
        return 1
    if dados.get("remota_mais_antiga"):
        return 5
    if dados.get("falhas"):
        return 2
    if dados.get("checou") is False:
        return 1
    if dados.get("preparado") is False and not dados.get("aplicado"):
        return 3 if not dados.get("disponivel", True) else 2
    if dados.get("checou") and not dados.get("disponivel") and not dados.get("aplicado"):
        return 3
    return 0


# ---------------------------------------------------------------------------
# Reiniciar sem fechar janela (0.95.15)
# ---------------------------------------------------------------------------

COMANDO_REINICIO = (
    'import time, sys; '
    'time.sleep({espera}); '
    'import subprocess; '
    'subprocess.Popen([sys.executable, "iniciar.py"], cwd={cwd!r}, '
    'creationflags=(0x00000008 if sys.platform == "win32" else 0))'
)


def plano_de_reinicio(*, porta: int = 8000, projeto: Path | None = None) -> dict[str, Any]:
    """Como reiniciar **sem o dono fechar janela nenhuma**.

    O pedido foi literal: *"fui tentar atualizar o jarvis sem precisar fechar o
    servidor"*. Até aqui, a resposta era sempre "feche a janela da API no X e
    rode iniciar-jarvis.bat" — o que é trabalho manual e, no caso dele, deixava
    a atualização pela metade (o processo velho continua com os arquivos na mão
    no Windows).

    A ordem importa: quem manda o processo velho sair é um **filho separado**,
    que espera a resposta sair pela rede e só então mata o pai e sobe o novo.
    Matar de dentro do próprio processo derrubaria a resposta do HTTP.
    """
    raiz = Path(projeto) if projeto is not None else Path(__file__).resolve().parents[1]
    espera = 1.5
    comando = COMANDO_REINICIO.format(espera=espera, cwd=str(raiz))
    return {
        "porta": porta,
        "espera": espera,
        "comando": comando,
        "como": (
            "Reinício automático: o JARVIS encerra o processo antigo (conferindo pelo "
            "`/api/health` que é ele mesmo) e sobe `iniciar.py` de novo. A tela "
            "reconecta sozinha. Você não fecha janela."
        ),
        "se_falhar": (
            "Se a porta continuar respondendo, rode **atualizar.bat** (duplo clique) — "
            "ele faz o mesmo caminho, com a janela visível para você ver o erro."
        ),
    }



def _log_reinicio(raiz: Path, mensagem: str) -> None:
    """Trilha do reinício em `storage/atualizacao/reinicio.log`.

    O filho desacoplado roda com stdout/stderr para DEVNULL (para não
    prender a janela de ninguém): sem este arquivo, uma falha no meio do
    caminho sumia sem deixar rastro nenhum — foi assim que o disco foi
    para a .98 e o processo ficou na .97 sem ninguém ver por quê.
    Melhor esforço: qualquer erro aqui é engolido.
    """
    try:
        destino = Path(raiz) / "storage" / "atualizacao" / "reinicio.log"
        destino.parent.mkdir(parents=True, exist_ok=True)
        carimbo = time.strftime("%Y-%m-%d %H:%M:%S")
        with destino.open("a", encoding="utf-8") as arq:
            arq.write(f"[{carimbo}] {mensagem}\n")
    except Exception:  # noqa: BLE001 - log nunca pode derrubar o reinício
        pass


def _confirmar_versao_no_ar(porta: int, *, esperada: str, prazo: float = 60.0) -> str:
    """Espera a versão nova responder na porta.

    Devolve "nova" (a esperada está no ar), "antiga" (um JARVIS mais velho
    ainda responde — o novo morreu no bind ou o velho não morreu) ou
    "muda" (ninguém respondeu até o prazo).
    """
    from . import instancia  # noqa: PLC0415

    limite = time.monotonic() + max(float(prazo), 0.0)
    while True:
        health = instancia.ler_health(porta=porta, timeout=1.0)
        if health and health.get("service") == instancia.SERVICO:
            return "nova" if str(health.get("version") or "") == esperada else "antiga"
        if time.monotonic() >= limite:
            return "muda"
        time.sleep(1.0)


def reiniciar(
    *,
    porta: int = 8000,
    projeto: Path | None = None,
    espera: float = 0.0,
    encerrar: Callable[..., dict[str, Any]] | None = None,
    abrir: Callable[..., Any] | None = None,
    confirmar: Callable[[int], str] | None = None,
    confirmar_por: float = 60.0,
    tentativas: int = 3,
) -> dict[str, Any]:
    """Reinicia a API por conta própria — e confere se a versão nova subiu.

    `encerrar` e `abrir` são injetáveis porque o teste não pode matar o processo
    que roda a suíte — e porque no Linux (aqui) `taskkill` não existe.
    `confirmar` (porta → "nova"/"antiga"/"muda") é da mesma família.

    `espera` é o tempo que se dorme **antes** de matar a API antiga. O
    `reiniciar_desacoplado()` usa um valor positivo para deixar a resposta HTTP
    sair antes do `taskkill`; o CLI (`--reiniciar`, processo separado) usa 0.

    0.105.100 — `abrir()` não é prova de nada: o print das 03:10 do dono
    mostrou disco .98 com o processo .97 servindo (disco novo, processo
    velho), ou seja, o caminho encerrou/subiu — ou nem isso — e ninguém
    conferiu o resultado; a saída do filho vai para DEVNULL e o estado
    travado durava até a mão humana. Agora cada rodada confere a versão
    que está respondendo na porta e, se não for a nova, tenta de novo
    (encerrar + subir) até `tentativas` rodadas. Cada passo fica em
    `storage/atualizacao/reinicio.log`.

    0.105.110 — falha de `encerrar` (PID não achado, porta ainda respondendo)
    NÃO é terminal na primeira rodada: as seguintes tentam de novo (era o
    estado travado do print do dono: disco .105, processo .104, ninguém
    tentando). Terminal continua sendo: quem responde não é o JARVIS
    (segurança) e erro ao subir depois de encerrar.
    """
    import sys  # noqa: PLC0415

    raiz = Path(projeto) if projeto is not None else Path(__file__).resolve().parents[1]
    plano = plano_de_reinicio(porta=porta, projeto=raiz)
    if espera > 0:
        time.sleep(espera)
    if encerrar is None or abrir is None:
        try:
            from . import instancia  # noqa: PLC0415
        except Exception:  # noqa: BLE001 - sem o módulo, só o plano
            instancia = None  # type: ignore[assignment]
        encerrar = encerrar or (getattr(instancia, "encerrar", None) if instancia else None)
        abrir = abrir or _abrir_processo

    if encerrar is None:
        return {
            "reiniciado": False,
            "plano": plano,
            "motivo": "Não tenho como encerrar o processo nesta máquina (falta o módulo de instância).",
        }

    confirmar_local = confirmar or (
        lambda p: _confirmar_versao_no_ar(p, esperada=VERSAO, prazo=confirmar_por)
    )
    total = max(int(tentativas), 1)
    encerrado: dict[str, Any] = {}
    estado = "muda"
    ultimo_motivo = ""
    abriu = False
    for rodada in range(1, total + 1):
        encerrado = encerrar(porta=porta)
        if not encerrado.get("encerrado"):
            motivo = str(encerrado.get("motivo") or "")
            ultimo_motivo = motivo
            if motivo.startswith("Quem responde na porta não é o JARVIS"):
                # Segurança: nunca brigar com outro programa pela porta.
                _log_reinicio(
                    raiz,
                    f"reiniciar porta {porta}: quem responde não é o JARVIS — abortando sem tocar em nada",
                )
                return {
                    "reiniciado": False,
                    "confirmado": False,
                    "tentativas": rodada,
                    "plano": plano,
                    "encerrado": encerrado,
                    "motivo": motivo,
                }
            if not encerrado.get("porta_livre"):
                # 0.105.110 — encerrar falhou de verdade (PID não achado no
                # PowerShell frio do PC antigo, porta ainda respondendo):
                # a próxima rodada tenta de novo em vez de desistir na
                # primeira. Era o estado do print do dono: processo .104
                # preso com o disco já na .105 e ninguém tentando.
                _log_reinicio(
                    raiz,
                    f"reiniciar porta {porta}: rodada {rodada} — encerrar falhou "
                    f"({motivo or 'sem motivo'}); tentando de novo",
                )
                continue
            _log_reinicio(
                raiz,
                f"reiniciar porta {porta}: rodada {rodada}, encerrar devolveu "
                f"'{motivo or 'porta livre'}' — subindo mesmo assim",
            )
        try:
            abriu = True
            abrir([sys.executable, "iniciar.py", "--sem-atualizar"], raiz)
        except OSError as exc:
            _log_reinicio(raiz, f"reiniciar porta {porta}: rodada {rodada} não subiu: {exc}")
            return {
                "reiniciado": False,
                "confirmado": False,
                "tentativas": rodada,
                "plano": plano,
                "encerrado": encerrado,
                "motivo": f"Encerrei o processo antigo, mas não consegui subir o novo: {exc}",
            }
        estado = confirmar_local(porta)
        _log_reinicio(
            raiz,
            f"reiniciar porta {porta}: rodada {rodada} — versão {VERSAO} no ar? {estado}",
        )
        if estado == "nova":
            return {
                "reiniciado": True,
                "confirmado": True,
                "tentativas": rodada,
                "plano": plano,
                "encerrado": encerrado,
                "resposta": (
                    "Encerrei a API antiga e subi a nova — a versão nova já está "
                    "respondendo na porta. A tela reconecta em alguns segundos — "
                    "se ela pedir para recarregar, o F5 resolve."
                ),
            }
    _log_reinicio(
        raiz,
        f"reiniciar porta {porta}: DESISTI após {total} rodadas; última confirmação: {estado}",
    )
    if not abriu:
        motivo_final = (
            f"Não consegui encerrar o processo antigo em {total} rodadas"
            + (f": {ultimo_motivo}" if ultimo_motivo else "")
            + ". O rastro completo está em storage/atualizacao/reinicio.log."
        )
    else:
        motivo_final = (
            f"Subi o processo novo {total}x, mas a versão {VERSAO} não passou a "
            f"responder na porta {porta} (última confirmação: {estado}). "
            "O rastro completo está em storage/atualizacao/reinicio.log."
        )
    return {
        "reiniciado": False,
        "confirmado": False,
        "tentativas": total,
        "plano": plano,
        "encerrado": encerrado,
        "motivo": motivo_final,
    }

def reiniciar_desacoplado(
    *,
    porta: int = 8000,
    projeto: Path | None = None,
    espera: float = 2.0,
) -> dict[str, Any]:
    """Reinicia a API por um **processo desacoplado** — seguro para chamar de dentro da API.

    O problema de chamar `reiniciar()` em processo: a skill roda **no próprio
    processo da API**, e `encerrar()` faz `taskkill /F` nesse processo — corta a
    resposta HTTP que está sendo servida e, como o processo morre, `abrir()`
    (sobrar a nova) nem chega a rodar. A API fica morta sem ninguém subir.

    O jeito seguro é disparar um **filho separado** (`python -m
    server.atualizacao --reiniciar --espera N`), que espera a resposta HTTP sair,
    só então mata a API antiga e sobe a nova. A skill devolve a resposta
    normalmente; o reinício acontece depois, sozinho. É o mesmo mecanismo que o
    CLI `--reiniciar` já usa, só que acionado de dentro, sem tocar na resposta.
    """
    import subprocess  # noqa: PLC0415
    import sys  # noqa: PLC0415

    raiz = Path(projeto) if projeto is not None else Path(__file__).resolve().parents[1]
    plano = plano_de_reinicio(porta=porta, projeto=raiz)
    comando = [
        sys.executable, "-m", "server.atualizacao",
        "--reiniciar", "--espera", str(espera), "--porta", str(porta),
    ]
    flags = 0
    if sys.platform == "win32":
        flags = 0x00000008 | 0x00000200  # DETACHED_PROCESS | NEW_PROCESS_GROUP
    try:
        subprocess.Popen(
            comando, cwd=str(raiz), creationflags=flags, close_fds=True,
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )
    except OSError as exc:
        _log_reinicio(raiz, f"reiniciar_desacoplado porta {porta}: NÃO consegui lançar o filho: {exc}")
        return {
            "reiniciado": False,
            "desacoplado": True,
            "motivo": f"Não consegui lançar o processo de reinício: {exc}",
            "plano": plano,
        }
    _log_reinicio(raiz, f"reiniciar_desacoplado porta {porta}: filho lançado (espera {espera}s)")
    return {
        "reiniciado": True,
        "desacoplado": True,
        "espera": espera,
        "resposta": (
            f"Reinício lançado: em ~{espera:.0f}s a API antiga é encerrada e a nova "
            "sobe. A tela reconecta sozinha — se pedir recarregar, o F5 resolve."
        ),
    }


def _abrir_processo(argumentos: list[str], cwd: Path) -> None:
    """Sobe o novo processo **desacoplado**, para ele sobreviver ao pedido HTTP."""
    import subprocess  # noqa: PLC0415
    import sys  # noqa: PLC0415

    flags = 0
    if sys.platform == "win32":
        flags = 0x00000008 | 0x00000200  # DETACHED_PROCESS | NEW_PROCESS_GROUP
    subprocess.Popen(argumentos, cwd=str(cwd), creationflags=flags, close_fds=True)


# O `__main__` tem de ficar no **fim** do arquivo, e não é estilo: `_cli()` chama
# `reiniciar()`, que está definida abaixo. Rodando como módulo (`python -m
# server.atualizacao --aplicar --reiniciar`), o Python executava `_cli()` antes de
# chegar na definição — e o dono levava `NameError: name 'reiniciar' is not
# defined` **depois** de os arquivos já estarem aplicados. Importado, funcionava;
# era só pelo `.bat` que quebrava, que é justamente como ele usa.
if __name__ == "__main__":
    raise SystemExit(_cli())
