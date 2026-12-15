"""Descoberta local, limitada e explícita de repositórios Git.

A busca só acontece quando a tela da Estação pede. Ela inclui o repositório do
JARVIS e pastas comuns de desenvolvimento; não percorre unidades inteiras e não
abre o conteúdo dos arquivos encontrados.
"""
from __future__ import annotations

import os
import unicodedata
from pathlib import Path
from typing import Any

MAX_DIRETORIOS = 3_000
MAX_ENTRADAS_POR_PASTA = 500
MAX_REPOSITORIOS = 40
PROFUNDIDADE_MAXIMA = 4

PASTAS_IGNORADAS = frozenset(
    {
        ".cache", ".gradle", ".local", ".next", ".npm", ".pytest_cache",
        ".ruff_cache", ".venv", "appdata", "application support", "build",
        "dist", "library", "node_modules", "program files", "program files (x86)",
        "system volume information", "target", "vendor", "venv", "windows",
        "__pycache__", "$recycle.bin",
    }
)

RAIZES_COMUNS = (
    "Desktop",
    "Área de Trabalho",
    "Documents",
    "Documentos",
    "OneDrive",
    "Projects",
    "Projetos",
    "GitHub",
    "source",
    "src",
    "code",
    "dev",
    "repos",
    "repositories",
    "workspace",
    "work",
)
RAIZES_ANINHADAS = (
    ("Documents", "GitHub"),
    ("Documents", "Projects"),
    ("Documents", "Repos"),
    ("OneDrive", "Documents", "GitHub"),
    ("OneDrive", "Documents", "Projects"),
    ("OneDrive", "GitHub"),
)


def _normalizar(texto: str) -> str:
    decomposicao = unicodedata.normalize("NFKD", texto)
    sem_acentos = "".join(caractere for caractere in decomposicao if not unicodedata.combining(caractere))
    return sem_acentos.casefold().strip()


def _tem_git(caminho: Path) -> bool:
    marcador = caminho / ".git"
    try:
        return marcador.is_dir() or marcador.is_file()
    except OSError:
        return False


def raiz_repositorio(caminho: Path | str | None) -> Path | None:
    """Encontra a raiz Git que contém `caminho`, sem executar comandos do shell."""
    if caminho is None:
        return None
    try:
        alvo = Path(caminho).expanduser().resolve(strict=True)
        if alvo.is_file():
            alvo = alvo.parent
    except (OSError, RuntimeError, ValueError):
        return None
    for candidato in (alvo, *alvo.parents):
        if _tem_git(candidato):
            return candidato
    return None


def _raizes_de_busca(projeto_atual: Path | None, home: Path) -> list[Path]:
    candidatas: list[Path] = []
    if projeto_atual is not None:
        candidatas.append(projeto_atual)
    candidatas.extend(home / nome for nome in RAIZES_COMUNS)
    candidatas.extend(home.joinpath(*partes) for partes in RAIZES_ANINHADAS)

    unicas: list[Path] = []
    vistas: set[str] = set()
    for candidata in candidatas:
        try:
            caminho = candidata.expanduser().resolve(strict=False)
        except (OSError, RuntimeError, ValueError):
            continue
        chave = os.path.normcase(str(caminho))
        if chave in vistas:
            continue
        vistas.add(chave)
        unicas.append(caminho)
    return unicas


def buscar_repositorios(
    projeto_atual: Path | str | None,
    consulta: str = "",
    *,
    home: Path | str | None = None,
) -> dict[str, Any]:
    """Lista repositórios Git em locais conhecidos com limites de custo claros.

    `consulta` filtra pelo nome da pasta, ignorando maiúsculas e acentos. O
    repositório atual aparece primeiro quando corresponde. A busca não segue
    symlinks encontrados durante a travessia, ignora pastas de build/cache e para
    ao atingir os limites acima.
    """
    termo = _normalizar(consulta)
    raiz_atual = raiz_repositorio(projeto_atual)
    try:
        pasta_usuario = Path(home).expanduser().resolve(strict=False) if home else Path.home().resolve()
    except (OSError, RuntimeError, ValueError):
        pasta_usuario = Path.home()

    resultados: dict[str, dict[str, Any]] = {}

    def adicionar(caminho: Path, *, atual: bool = False) -> None:
        try:
            raiz = caminho.resolve(strict=True)
        except (OSError, RuntimeError, ValueError):
            return
        if not _tem_git(raiz):
            return
        nome = raiz.name or str(raiz)
        if termo and termo not in _normalizar(nome):
            return
        chave = os.path.normcase(str(raiz))
        resultados[chave] = {"nome": nome, "caminho": str(raiz), "atual": atual}

    if raiz_atual is not None:
        adicionar(raiz_atual, atual=True)

    visitadas: set[str] = set()
    diretorios_verificados = 0
    busca_limitada = False
    raizes = _raizes_de_busca(raiz_atual, pasta_usuario)

    for raiz in raizes:
        if len(resultados) >= MAX_REPOSITORIOS or diretorios_verificados >= MAX_DIRETORIOS:
            busca_limitada = True
            break
        try:
            if not raiz.is_dir():
                continue
        except OSError:
            continue

        pilha: list[tuple[Path, int]] = [(raiz, 0)]
        while pilha:
            if diretorios_verificados >= MAX_DIRETORIOS or len(resultados) >= MAX_REPOSITORIOS:
                busca_limitada = True
                break
            pasta, profundidade = pilha.pop()
            try:
                chave_pasta = os.path.normcase(str(pasta.resolve(strict=True)))
            except (OSError, RuntimeError, ValueError):
                continue
            if chave_pasta in visitadas:
                continue
            visitadas.add(chave_pasta)
            diretorios_verificados += 1

            # O primeiro local de uma busca pode ser o próprio repositório.
            if _tem_git(pasta):
                adicionar(pasta, atual=raiz_atual is not None and chave_pasta == os.path.normcase(str(raiz_atual)))
                continue
            if profundidade >= PROFUNDIDADE_MAXIMA:
                continue

            try:
                with os.scandir(pasta) as entradas:
                    for indice, entrada in enumerate(entradas):
                        if indice >= MAX_ENTRADAS_POR_PASTA:
                            busca_limitada = True
                            break
                        try:
                            if not entrada.is_dir(follow_symlinks=False):
                                continue
                        except OSError:
                            continue
                        nome = entrada.name
                        caminho_filho = Path(entrada.path)
                        if _tem_git(caminho_filho):
                            adicionar(caminho_filho)
                            continue
                        nome_normalizado = _normalizar(nome)
                        if nome.startswith(".") or nome_normalizado in PASTAS_IGNORADAS:
                            continue
                        pilha.append((caminho_filho, profundidade + 1))
            except (PermissionError, FileNotFoundError, NotADirectoryError, OSError):
                continue

    if len(resultados) >= MAX_REPOSITORIOS:
        busca_limitada = True
    ordenados = sorted(
        resultados.values(),
        key=lambda item: (not item["atual"], _normalizar(item["nome"]), item["caminho"].casefold()),
    )
    return {
        "repositorios": ordenados,
        "diretorios_verificados": diretorios_verificados,
        "busca_limitada": busca_limitada,
    }
