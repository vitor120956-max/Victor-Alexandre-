"""Fichas de programas de fora — e o veredito que não pode ser otimista.

O caso que este arquivo protege: o dono pediu o ARTEX, o ARTEX exige Docker, e o
Docker Desktop **não instala** no Windows 10 build 14393 dele. Dizer "instale o
ARTEX" sem isso seria mandá-lo bater numa porta fechada.
"""
from __future__ import annotations

import pytest

from server import ferramentas_fora as f


def test_os_quatro_pedidos_originais_continuam_na_lista():
    # 0.100.0 — a lista cresceu (trading, conteúdo, automação). O que este teste
    # protege continua sendo o mesmo: as quatro fichas originais não somem.
    ids = {item["id"] for item in f.listar()}
    assert {"mickey", "artex", "artex-global", "artex-devcomputaria"} <= ids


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
    """0.95.14 — eu esqueci a vírgula no fim de um `SkillDefinition` **três vezes**
    (0.95.2, 0.95.14 e agora). O arquivo não compila e nada mais roda.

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


# ── A lista de 23/10: trading, conteúdo e automação ─────────────────────────
#
# O dono mandou 9 repositórios (Freqtrade, StockSharp, Howtrader, Riskfolio-Lib,
# MoneyPrinterTurbo, PeakCut, Postiz, n8n, skills de day trade) com um pedido:
# *“quero o JARVIS fazendo isso por mim”*, para **ganhar dinheiro**.
#
# A resposta que ele precisa não é "o repositório é famoso" — é **esta máquina
# roda isto, e isso paga o esforço?** Estes testes prendem o veredito para ele
# não virar opinião que muda de humor: quando a resposta é "não roda aqui", o
# motivo tem de estar escrito, com a medida que o sustenta.

def test_as_nove_da_lista_estao_catalogadas():
    from server import ferramentas_fora as fora

    ids = {f["id"] for f in fora.FERRAMENTAS}
    for esperado in ("freqtrade", "stocksharp", "howtrader", "riskfolio",
                     "moneyprinterturbo", "peakcut", "postiz", "n8n", "traderskill"):
        assert esperado in ids, f"{esperado} sumiu da lista"


def test_repositorios_novos_ficam_no_catalogo_com_licencas_e_decisoes():
    from server import ferramentas_fora as fora

    esperados = {
        "freecad": "LGPL-2.1",
        "kdenlive": "GPL-3.0",
        "peertube": "AGPL-3.0",
        "focalboard": "Termos Mattermost",
        "karakeep": "AGPL-3.0",
        "opencut": "MIT",
        "ollama": "MIT",
        "comfyui": "GPL-3.0",
        "crewai": "MIT",
        "transformers": "Apache-2.0",
        "blender-anything": "MIT",
        "caramel-2": "Apache-2.0",
        "awesome-free-ai-apis": "CC0-1.0",
        "claude-code": "Não declarada",
    }
    for nome, licenca in esperados.items():
        ficha = fora.avaliar(nome)
        assert ficha["licenca"].startswith(licenca)
        assert ficha["site"].startswith("https://github.com/")
        assert ficha["o_que_e"]
        assert ficha["comecar_por"]
        assert ficha["observacao"]
        assert fora.em_texto(nome)


def test_aliases_e_areas_dos_repositorios_novos():
    from server import ferramentas_fora as fora

    assert fora.avaliar("FreeCAD/FreeCAD")["id"] == "freecad"
    assert fora.avaliar("mattermost-community/focalboard")["id"] == "focalboard"
    assert fora.avaliar("comfyanonymous/ComfyUI")["id"] == "comfyui"
    assert fora.avaliar("TiElixir/blender-anything")["id"] == "blender-anything"
    assert fora.avaliar("naklecha/caramel-2")["id"] == "caramel-2"
    assert fora.avaliar("anthropics/claude-code")["id"] == "claude-code"
    for area, identificador in (("design", "freecad"), ("video", "peertube"),
                                ("produtividade", "focalboard"), ("leitura", "karakeep"),
                                ("ia", "awesome-free-ai-apis")):
        assert identificador in {item["id"] for item in fora.por_area(area)}


def test_novos_projetos_preservam_limites_de_integracao_e_verificacao():
    from server import ferramentas_fora as fora

    blender = fora.avaliar("blender anything")
    assert "não instala" in blender["observacao"].lower()
    assert "quadros" in blender["observacao"].lower()

    caramel = fora.avaliar("Caramel-2")
    assert "português" in caramel["observacao"].lower()
    assert "pesos" in caramel["observacao"].lower()

    apis = fora.avaliar("Awesome Free AI APIs")
    assert "não" in apis["veredito"].lower()
    assert "garantia" in apis["veredito"].lower()
    assert "muda" in apis["veredito"].lower()

    claude = fora.avaliar("anthropics/claude-code")
    assert "Loop de verificação" in claude["observacao"]
    assert "humana" in claude["observacao"].lower()
    assert "Não declarada" in claude["licenca"]


def test_focalboard_alerta_repositorio_sem_manutencao_e_licenca():
    from server import ferramentas_fora as fora

    ficha = fora.avaliar("mattermost/focalboard")
    texto = (ficha["veredito"] + " " + ficha["licenca"]).lower()
    assert "não é mantido" in texto
    assert "agpl" in texto and "comercial" in texto


def test_ollama_ja_tem_protocolo_no_jarvis_mas_nao_no_host_antigo(monkeypatch):
    from server import ferramentas_fora as fora

    monkeypatch.setattr(fora.platform, "system", lambda: "Windows")
    monkeypatch.setattr(fora.platform, "version", lambda: "10.0.14393")
    monkeypatch.setattr(fora.shutil, "which", lambda _nome: None)
    ficha = fora.avaliar("ollama")
    assert ficha["roda_aqui"] is False
    assert "já existe" in ficha["observacao"]
    assert "14393" in ficha["veredito"]


def test_a_lista_antiga_nao_foi_quebrada_pela_nova():
    """As fichas do Mickey e do ARTEX não têm os campos novos e não podem quebrar."""
    from server import ferramentas_fora as fora

    mickey = fora.avaliar("mickey")
    assert mickey["roda_aqui"] is True
    assert mickey["o_que_faz"], "a ficha antiga perdeu o 'o que faz'"
    assert mickey["por_que_instalar"]


def test_o_docker_continua_decidindo_o_artex():
    from server import ferramentas_fora as fora

    artex = fora.avaliar("artex")
    assert "Docker" in artex["veredito"] or "docker" in artex["veredito"].lower()


@pytest.mark.parametrize("nome", ["postiz", "stocksharp"])
def test_o_que_nao_roda_aqui_diz_por_que_e_o_que_fazer(nome):
    """“Não roda” sem motivo e sem alternativa é o mesmo que dizer nada.

    O dono já foi mandado bater em porta fechada uma vez (Docker no Windows
    build 14393). O veredito tem de vir com a razão medida e com o caminho.
    """
    from server import ferramentas_fora as fora

    ficha = fora.avaliar(nome)
    assert ficha["roda_aqui"] is False
    assert len(ficha["veredito"]) > 60, "veredito curto demais para ser explicação"
    assert ficha["comecar_por"], "não diz por onde começar"
    assert ficha["alternativas"], "não oferece caminho nenhum"


def test_o_n8n_roda_mas_o_gatilho_nao_vive_num_pc_que_desliga():
    """O n8n não precisa de Docker — dizer isso seria erro de fato.

    Ele roda por `npx`. O que falta é **alguém ouvindo 24 h**: no PC do dono,
    fluxo de gatilho só existe com a máquina ligada. Montar e rodar na mão
    funciona; é a diferença entre "não roda" e "não fica de pé sozinho".
    """
    from server import ferramentas_fora as fora

    ficha = fora.avaliar("n8n")
    assert ficha["roda_aqui"] is True
    assert "24 h" in ficha["veredito"] or "ligado" in ficha["veredito"]
    # A frase pode mencionar Docker — desde que seja para dizer que **não**
    # precisa. O que não se admite é mandar o dono instalar um pré-requisito
    # que o n8n não tem.
    assert "precisa de Docker" not in ficha["veredito"]
    assert "sem Docker" in ficha["veredito"]


def test_o_freqtrade_roda_mas_pesa_e_isso_e_dito():
    """Três vereditos, não dois: "difícil" é **roda, mas pesa**.

    Marcar o Freqtrade como "não roda" seria falso (backtest de poucos pares
    cabe); marcar como "roda" sem ressalva faria o dono esperar um bot leve.
    """
    from server import ferramentas_fora as fora

    ficha = fora.avaliar("freqtrade")
    assert ficha["roda_aqui"] is True
    assert ficha["esforco"] == "pesado"
    assert "corretora" in " ".join(ficha["exige"]).lower(), (
        "a ficha não diz que operar exige corretora e dinheiro em risco"
    )


def test_o_que_roda_aqui_e_dito_com_ressalva():
    """Riskfolio-Lib roda — mas 3 meses de histórico não sustentam a conta."""
    from server import ferramentas_fora as fora

    ficha = fora.avaliar("riskfolio")
    assert ficha["roda_aqui"] is True
    assert "3 meses" in ficha["comecar_por"] or "histórico" in ficha["comecar_por"]


def test_o_plano_comeca_pelo_que_ja_esta_pronto():
    """A ordem do esforço: primeiro o que não instala nada.

    Se a primeira coisa que o dono lê fosse "instale o Freqtrade", ele gastaria
    um fim de semana baixando 1,5 GB para descobrir que precisa de corretora,
    chave e dinheiro em risco. O que já funciona hoje vem primeiro.
    """
    from server import ferramentas_fora as fora

    plano = fora.plano_do_dinheiro()
    primeiro = plano["ordem"][0]
    assert "já funciona" in primeiro["passo"].lower()
    junto = " ".join(primeiro["itens"]).lower()
    assert "mercado.cotacao" in junto, "o que já está pronto não aparece primeiro"
    assert "instalar" in junto or "sem instalar" in " ".join(primeiro["passo"].split()).lower()
    assert "dinheiro" in plano["o_que_nao_entra_agora"].lower()


def test_o_plano_nao_promete_bot_operando():
    """Prometer ganho automático com dinheiro do dono é o que não se faz."""
    from server import ferramentas_fora as fora

    plano = fora.plano_do_dinheiro()
    texto = (plano["resumo"] + " " + plano["o_que_nao_entra_agora"]).lower()
    assert "não" in texto or "nao" in texto
    assert "decide" in texto or "decisão" in texto or "decisao" in texto


def test_a_area_filtra_e_area_errada_lista_as_certas():
    from server import ferramentas_fora as fora
    from server.sistema import SistemaError

    trading = fora.por_area("trading")
    assert {f["id"] for f in trading} >= {"freqtrade", "stocksharp", "riskfolio"}
    assert all(f["area"] == "trading" for f in trading)

    with pytest.raises(SistemaError) as erro:
        fora.por_area("culinaria")
    assert "trading" in str(erro.value), "o erro não diz quais áreas existem"


def test_o_pedido_do_dono_pelo_handler_devolve_o_plano():
    """O caminho real: skill → handler → `plano_do_dinheiro`."""
    from pathlib import Path

    from server.skill_registry import build_registry

    registry = build_registry(files_root=Path("."))
    resultado = registry.execute("sistema.ferramenta-externa", {"plano": True}, False)
    import asyncio

    dados = asyncio.run(resultado)
    assert dados["ordem"], "o plano veio vazio"
    assert dados["ja_pronto"]["trading"]
