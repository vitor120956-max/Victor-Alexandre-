from __future__ import annotations

from pathlib import Path

from server.repositorios_locais import buscar_repositorios, raiz_repositorio


def _criar_repo(pasta: Path) -> Path:
    pasta.mkdir(parents=True, exist_ok=True)
    (pasta / ".git").mkdir()
    return pasta


def test_raiz_repositorio_encontra_ancestral_git(tmp_path: Path) -> None:
    raiz = _criar_repo(tmp_path / "Projeto")
    arquivo = raiz / "src" / "main.py"
    arquivo.parent.mkdir()
    arquivo.write_text("pass\n", encoding="utf-8")

    assert raiz_repositorio(arquivo) == raiz
    assert raiz_repositorio(raiz / "src") == raiz


def test_raiz_repositorio_nao_inventa_raiz_para_pasta_comum(tmp_path: Path) -> None:
    pasta = tmp_path / "sem-git"
    pasta.mkdir()
    assert raiz_repositorio(pasta) is None


def test_busca_inclui_projeto_atual_e_repositorios_em_pastas_comuns(tmp_path: Path) -> None:
    home = tmp_path / "home"
    home.mkdir()
    atual = _criar_repo(tmp_path / "jarvis")
    alpha = _criar_repo(home / "Projects" / "Projeto Alpha")
    beta = _criar_repo(home / "Documents" / "Equipe" / "Projeto Beta")

    resultado = buscar_repositorios(atual, home=home)
    encontrados = {item["caminho"]: item for item in resultado["repositorios"]}

    assert encontrados[str(atual.resolve())]["atual"] is True
    assert encontrados[str(alpha.resolve())]["atual"] is False
    assert encontrados[str(beta.resolve())]["atual"] is False
    assert resultado["diretorios_verificados"] > 0


def test_busca_filtra_nome_sem_diferenciar_acentos_ou_caixa(tmp_path: Path) -> None:
    home = tmp_path / "home"
    home.mkdir()
    repo = _criar_repo(home / "Projects" / "Projeto Coração")

    resultado = buscar_repositorios(None, "coracao", home=home)

    assert [item["caminho"] for item in resultado["repositorios"]] == [str(repo.resolve())]


def test_busca_nao_percorre_node_modules(tmp_path: Path) -> None:
    home = tmp_path / "home"
    home.mkdir()
    oculto = _criar_repo(home / "Projects" / "App" / "node_modules" / "repo-oculto")

    resultado = buscar_repositorios(None, home=home)

    assert str(oculto.resolve()) not in {item["caminho"] for item in resultado["repositorios"]}


def test_busca_nao_abre_repositorio_e_para_na_raiz_encontrada(tmp_path: Path) -> None:
    home = tmp_path / "home"
    home.mkdir()
    raiz = _criar_repo(home / "Projects" / "App")
    nested = _criar_repo(raiz / "vendor" / "nested-repo")

    resultado = buscar_repositorios(None, home=home)
    caminhos = {item["caminho"] for item in resultado["repositorios"]}

    assert str(raiz.resolve()) in caminhos
    assert str(nested.resolve()) not in caminhos
