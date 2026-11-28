"""Fichas de programas de fora — e o veredito que não pode ser otimista.

O caso que este arquivo protege: o dono pediu o ARTEX, o ARTEX exige Docker, e o
Docker Desktop **não instala** no Windows 10 build 14393 dele. Dizer "instale o
ARTEX" sem isso seria mandá-lo bater numa porta fechada.
"""
from __future__ import annotations

import pytest

from server import ferramentas_fora as f


def test_os_quatro_pedidos_estao_na_lista():
    ids = {item["id"] for item in f.listar()}
    assert ids == {"mickey", "artex", "artex-global", "artex-devcomputaria"}


def test_mickey_diz_que_precisa_de_dois_pcs():
    """Com um computador só, o Mickey não tem o que fazer — e a ficha diz isso."""
    dados = f.avaliar("mickey")
    assert dados["roda_aqui"] is True
    assert "dois ou mais" in dados["veredito"].lower()


@pytest.mark.parametrize("nome", ["artex", "artex global", "devcomputaria"])
def test_artex_confere_o_build_do_windows_antes_de_prometer(nome, monkeypatch):
    """Windows antigo: o veredito é NÃO, com o motivo do build."""
    monkeypatch.setattr(f.platform, "system", lambda: "Windows")
    monkeypatch.setattr(f.platform, "version", lambda: "10.0.14393")
    monkeypatch.setattr(f.shutil, "which", lambda _n: None)
    dados = f.avaliar(nome)
    assert dados["roda_aqui"] is False
    assert "14393" in dados["veredito"]
    assert "19044" in dados["veredito"]
    # e tem de oferecer saída, não só o não
    assert dados["alternativas"]


def test_windows_novo_libera_o_docker(monkeypatch):
    monkeypatch.setattr(f.platform, "system", lambda: "Windows")
    monkeypatch.setattr(f.platform, "version", lambda: "10.0.19045")
    monkeypatch.setattr(f.shutil, "which", lambda _n: None)
    dados = f.avaliar("artex")
    assert dados["roda_aqui"] is True


def test_linux_com_docker_roda(monkeypatch):
    monkeypatch.setattr(f.platform, "system", lambda: "Linux")
    monkeypatch.setattr(f.shutil, "which", lambda n: f"/usr/bin/{n}" if n == "docker" else None)
    dados = f.avaliar("artex")
    assert dados["roda_aqui"] is True
    assert "Docker" in dados["veredito"]


def test_o_build_exato_do_dono_e_recusado(monkeypatch):
    """O número que a tela dele mostrou: 10.0.14393 (Windows 10 de 2016)."""
    assert 14393 < f.BUILD_MINIMO_DOCKER


def test_nome_desconhecido_lista_o_que_existe():
    with pytest.raises(f.SistemaError) as erro:
        f.avaliar("obsidian")
    assert "mickey" in str(erro.value).lower()


def test_artex_avisa_do_risco_de_ferramenta_ofensiva():
    """Pentest sem autorização é crime — a ficha não pode ser neutra nisso."""
    dados = f.avaliar("artex")
    texto = dados["observacao"].lower()
    assert "autoriza" in texto or "autorizado" in texto
    assert "crime" in texto
    assert dados["risco"] == "alto"


def test_a_copia_do_devcomputaria_manda_para_o_original():
    dados = f.avaliar("devcomputaria")
    assert any("BaaRai/ARTEX" in c for c in dados["como_instalar"])
    assert "mesmo código" in dados["observacao"].lower() or "cópia" in dados["observacao"].lower()


def test_o_handler_executa_de_verdade():
    """Lição da 0.95.2: teste que só lê schema deixa `undefined name` passar."""
    from pathlib import Path

    from server import skill_registry as sr

    definicao = sr.build_registry(Path.cwd()).get("sistema.ferramenta-externa")
    dados = definicao.input_model(nome="mickey")
    resultado = definicao.handler(dados, False)
    assert resultado["nome"] == "Mickey"
    assert resultado["linguagem"] == "Rust"


def test_em_texto_e_legivel():
    texto = f.em_texto("artex")
    assert "Roda neste PC?" in texto
    assert "Exige:" in texto
    assert "Como instalar:" in texto


def test_todo_o_registro_de_skills_compila():
    """0.95.10 — eu esqueci a vírgula no fim de um `SkillDefinition` **três vezes**
    (0.95.2, 0.95.10 e agora). O arquivo não compila e nada mais roda.

    Este teste compila o arquivo como texto antes de importar: se a vírgula
    faltar de novo, a falha aparece aqui com o número da linha, e não num
    `pytest --collect-only` que engole o erro.
    """
    import ast
    from pathlib import Path

    caminho = Path(__file__).resolve().parents[1] / "skill_registry.py"
    fonte = caminho.read_text(encoding="utf-8")
    try:
        ast.parse(fonte)
    except SyntaxError as erro:
        pytest.fail(f"skill_registry.py não compila: linha {erro.lineno}: {erro.msg}")


def test_scanner_ferramentas_e_uma(capsys):
    """O caminho do terminal: lista e ficha detalhada."""
    import importlib.util
    from pathlib import Path

    alvo = Path(__file__).resolve().parents[2] / "escanear-celular.py"
    spec = importlib.util.spec_from_file_location("escanear_fer", alvo)
    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)

    assert modulo.main(["--ferramentas"]) == 0
    lista = capsys.readouterr().out
    for nome in ("Mickey", "ARTEX", "DevComputaria"):
        assert nome in lista

    assert modulo.main(["--ferramentas", "--uma", "artex"]) == 0
    ficha = capsys.readouterr().out
    assert "Roda neste PC?" in ficha
    assert "Docker" in ficha
