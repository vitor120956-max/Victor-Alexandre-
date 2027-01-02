"""Testes do carimbo de versão da interface (0.79.1).

O caso real: *“já atualizei mas ainda não tem a parte para botar as APIs”*, com
o rodapé dizendo `VERSÃO 0.5.0`. Python novo, tela velha — e nenhuma forma de a
pessoa saber qual das duas metades falhou. Aqui se prova que:

1. a pasta servida é a de **maior versão carimbada**, não a de data mais nova;
2. pasta sem carimbo (build antigo) não esconde a que veio na atualização;
3. `JARVIS_INTERFACE` manda, para quem desenvolve;
4. o `estado()` só acusa “desatualizada” quando existem dois números.
"""
from __future__ import annotations

import json
import os
from pathlib import Path

import pytest

from server import interface_web


def _pasta(base: Path, nome: str, versao: str | None, *, mtime: float | None = None) -> Path:
    pasta = base / nome
    (pasta / "assets").mkdir(parents=True, exist_ok=True)
    (pasta / "index.html").write_text("<html></html>", encoding="utf-8")
    (pasta / "assets" / "app.js").write_text("console.log(1)", encoding="utf-8")
    if versao:
        (pasta / interface_web.ARQUIVO_VERSAO).write_text(
            json.dumps({"versao": versao}), encoding="utf-8"
        )
    if mtime is not None:
        os.utime(pasta / "index.html", (mtime, mtime))
    return pasta


# ------------------------------------------------------------- versão e carimbo

def test_le_a_versao_carimbada(tmp_path):
    pasta = _pasta(tmp_path, "web-dist", "0.79.1")
    assert interface_web.versao_da_pasta(pasta) == "0.79.1"


def test_sem_carimbo_nao_inventa_versao(tmp_path):
    pasta = _pasta(tmp_path, "dist", None)
    assert interface_web.versao_da_pasta(pasta) is None


def test_carimbo_quebrado_nao_derruba_nada(tmp_path):
    pasta = _pasta(tmp_path, "web-dist", None)
    (pasta / interface_web.ARQUIVO_VERSAO).write_text("{isso não é json", encoding="utf-8")
    assert interface_web.versao_da_pasta(pasta) is None


@pytest.mark.parametrize(
    "nova, velha, esperado",
    [
        ("0.79.1", "0.79.0", True),
        ("0.79.0", "0.79.1", False),
        ("0.100.0", "0.99.9", True),   # 100 > 99: comparar como texto erraria
        ("0.79.0", None, True),
        ("0.79.0", "0.79.0", False),
    ],
)
def test_compara_versao_por_numero(nova: str, velha: str | None, esperado: bool):
    assert interface_web.mais_nova(nova, velha) is esperado


# ----------------------------------------------------------- escolha da pasta

def test_sem_interface_devolve_none(tmp_path):
    assert interface_web.escolher(tmp_path) is None


def test_carimbo_vence_data_mais_nova(tmp_path):
    """`dist` recém-compilado (sem carimbo) não pode ganhar da `web-dist` 0.79.1."""
    _pasta(tmp_path, "dist", None, mtime=2_000_000_000)
    _pasta(tmp_path, "web-dist", "0.79.1", mtime=1_000_000_000)
    escolhida = interface_web.escolher(tmp_path)
    assert escolhida is not None and escolhida.name == "web-dist"


def test_entre_duas_carimbadas_ganha_a_maior(tmp_path):
    _pasta(tmp_path, "dist", "0.78.0")
    _pasta(tmp_path, "web-dist", "0.79.1")
    escolhida = interface_web.escolher(tmp_path)
    assert escolhida is not None and escolhida.name == "web-dist"


def test_sem_carimbo_nenhum_cai_na_data(tmp_path):
    """Compatível com quem tem build de antes da 0.79.1: a regra antiga vale."""
    _pasta(tmp_path, "dist", None, mtime=1_600_000_000)
    _pasta(tmp_path, "web-dist", None, mtime=1_700_000_000)
    escolhida = interface_web.escolher(tmp_path)
    assert escolhida is not None and escolhida.name == "web-dist"


def test_variavel_de_ambiente_manda(tmp_path, monkeypatch: pytest.MonkeyPatch):
    _pasta(tmp_path, "dist", "0.78.0")
    _pasta(tmp_path, "web-dist", "0.79.1")
    monkeypatch.setenv(interface_web.AMBIENTE_ESCOLHA, "dist")
    escolhida = interface_web.escolher(tmp_path)
    assert escolhida is not None and escolhida.name == "dist"


def test_variavel_invalida_e_ignorada(tmp_path, monkeypatch: pytest.MonkeyPatch):
    _pasta(tmp_path, "web-dist", "0.79.1")
    monkeypatch.setenv(interface_web.AMBIENTE_ESCOLHA, "outra-coisa")
    escolhida = interface_web.escolher(tmp_path)
    assert escolhida is not None and escolhida.name == "web-dist"


# ------------------------------------------------------------------- estado()

def test_estado_acusa_tela_mais_velha(tmp_path):
    _pasta(tmp_path, "web-dist", "0.76.1")
    quadro = interface_web.estado(tmp_path, versao_servidor="0.79.1")
    assert quadro["servida"] == "web-dist"
    assert quadro["versao"] == "0.76.1"
    assert quadro["desatualizada"] is True
    assert "0.76.1" in (quadro["aviso"] or "") and "0.79.1" in (quadro["aviso"] or "")


def test_estado_acusa_tela_mais_nova_que_o_servidor(tmp_path):
    """0.105.97 — disco .95 com processo .93 no ar (a atualização aplicou,
    o reinício falhou): o aviso tem de dizer "não reiniciou", não mandar
    baixar de novo o que já está no disco."""
    _pasta(tmp_path, "web-dist", "0.105.95")
    quadro = interface_web.estado(tmp_path, versao_servidor="0.105.93")
    assert quadro["desatualizada"] is True
    aviso = quadro["aviso"] or ""
    assert "mais nova" in aviso
    assert "não reiniciou" in aviso
    assert "atualizar.bat" not in aviso


def test_estado_calado_quando_bate(tmp_path):
    _pasta(tmp_path, "web-dist", "0.79.1")
    quadro = interface_web.estado(tmp_path, versao_servidor="0.79.1")
    assert quadro["desatualizada"] is False
    assert quadro["aviso"] is None


def test_estado_sem_carimbo_nao_alarma(tmp_path):
    """“Não sei” é melhor do que alarme sem motivo."""
    _pasta(tmp_path, "dist", None)
    quadro = interface_web.estado(tmp_path, versao_servidor="0.79.1")
    assert quadro["servida"] == "dist"
    assert quadro["versao"] is None
    assert quadro["desatualizada"] is False
    assert quadro["candidatas"][0]["carimbo"] is False


def test_estado_sem_interface_explica(tmp_path):
    quadro = interface_web.estado(tmp_path, versao_servidor="0.79.1")
    assert quadro["servida"] is None
    assert "npm run build" in (quadro["aviso"] or "")


# --------------------------------------------------- o repositório de verdade

def test_a_interface_embutida_do_repositorio_tem_carimbo():
    """`web-dist` versionada precisa declarar a própria versão — é o que a API lê."""
    raiz = Path(__file__).resolve().parents[2]
    versao = interface_web.versao_da_pasta(raiz / "web-dist")
    assert versao, "web-dist sem versao.json: rode `npm run build:embutido`"
    from server.atualizacao import VERSAO

    assert versao == VERSAO, f"web-dist é {versao} e o servidor é {VERSAO}"


def test_a_interface_embutida_nao_e_mais_velha_que_o_codigo():
    """O carimbo batia e o **código** era de quatro versões atrás.

    0.99.27 — o dono mandou quatro prints em que nada do que eu tinha feito
    aparecia, e ele estava certo: o `web-dist/` versionado (a interface que
    viaja no zip e no git) não era reconstruído desde a 0.99.22. Todos os meus
    comandos foram `npm run build`, que escreve em `dist/` — ignorado pelo git.
    E o teste que existia comparava só o `versao.json`, que eu atualizava à mão:
    ele **passava** dizendo 0.99.27 enquanto o JavaScript dentro de `web-dist`
    não tinha uma linha das correções.

    As marcas abaixo são trechos de **texto que aparece na tela** — o minificador
    preserva o conteúdo das strings, então elas sobrevivem ao build.
    """
    raiz = Path(__file__).resolve().parents[2]
    # As rotas usam import dinâmico: as strings da interface podem estar em
    # chunks de página, não apenas no entrypoint index-*.js.
    bundles = sorted((raiz / "web-dist" / "assets").glob("*.js"))
    assert bundles, "web-dist sem chunks JavaScript: rode `npm run build:embutido`"
    codigo = "\n".join(bundle.read_text(encoding="utf-8", errors="replace") for bundle in bundles)

    marcas = {
        "linha do scrcpy sem medida (0.99.27)": "ainda não medi a versão",
        "versão do app no topo (0.99.27)": "Servidor ",
        "aviso de bundle velho (0.99.28)": "mas o código compilado dela é outro",
    }
    faltando = [nome for nome, marca in marcas.items() if marca not in codigo]
    assert not faltando, (
        "web-dist é mais velho que o código-fonte: falta "
        + ", ".join(faltando)
        + ". Rode `npm run build:embutido` (não `npm run build`) e commite web-dist/."
    )


def test_carimbo_de_conteudo_pega_bundle_velho_com_numero_novo(tmp_path):
    """O caso exato do dono na 0.99.27.

    `web-dist/versao.json` dizia 0.99.27 (eu atualizava à mão) e o JavaScript
    dentro dele era da 0.99.22. A API comparava **só o número**, respondia
    "tudo bem", e quatro versões de correções nunca chegaram à tela.

    Aqui as duas pastas declaram a mesma versão e têm conteúdo diferente: o
    `dist/` é o que o build acabou de gerar, e é ele que manda.
    """
    from server import interface_web

    def montar(nome: str, conteudo: str) -> Path:
        pasta = tmp_path / nome
        (pasta / "assets").mkdir(parents=True)
        (pasta / "assets" / "index-x.js").write_text(conteudo, encoding="utf-8")
        (pasta / "index.html").write_text("<html></html>", encoding="utf-8")
        (pasta / "versao.json").write_text('{"versao": "0.99.27"}', encoding="utf-8")
        return pasta

    montar("dist", "console.log('codigo novo')")
    velho = montar("web-dist", "console.log('codigo de quatro versoes atras')")

    estado = interface_web.estado(tmp_path, versao_servidor="0.99.27", servida=velho)

    assert estado["desatualizada"] is True, (
        "número igual não pode esconder bundle velho — foi assim que o dono ficou "
        "quatro versões sem ver as correções"
    )
    assert estado["conteudoVelho"] is True
    assert "build:embutido" in estado["aviso"]


def test_a_interface_embutida_do_repositorio_tem_o_conteudo_do_build():
    """`web-dist` tem de ser a cópia do `dist` — não um carimbo com código velho."""
    raiz = Path(__file__).resolve().parents[2]
    embutida = raiz / "web-dist"
    gerado = raiz / "dist"
    if not (gerado / "assets").is_dir():
        pytest.skip("sem dist/ nesta árvore (build não rodou aqui)")
    from server import interface_web

    assert interface_web.carimbo_dos_assets(embutida) == interface_web.carimbo_dos_assets(gerado), (
        "web-dist não é a cópia do dist: rode `npm run build:embutido`"
    )
