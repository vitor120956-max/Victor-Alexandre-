"""Atualização delta: baixar só o que mudou e perceber que há versão nova.

O contrato que estes testes protegem, em uma frase: *o manifesto é a verdade, o
hash é a prova, e o que roda em memória não é tocado até você mandar.*

- `gerar_manifesto` não pode incluir `.env`, `storage/`, `.git/` nem a si mesmo;
- `comparar` não pode marcar como alterado o que é igual (senão o delta vira
  zip de novo, só mais lento);
- `preparar` não pode aceitar arquivo cujo `sha256` não confere;
- `aplicar` não pode rodar sem confirmação, não pode sair da pasta do projeto e
  não pode deixar de guardar o backup do que substituiu;
- nada disso pode acontecer por causa de um teste: a raiz de dados é temporária.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from server import atualizacao
from server.agente_local import _pedido_direto_de_atualizacao
from server.app import create_app
from server.skill_registry import build_registry


# ------------------------------------------------------------------ auxiliares

def _sha(conteudo: bytes) -> str:
    return hashlib.sha256(conteudo).hexdigest()


@pytest.fixture()
def projeto(tmp_path: Path) -> Path:
    base = tmp_path / "projeto"
    (base / "server").mkdir(parents=True)
    (base / "src" / "pages").mkdir(parents=True)
    (base / "server" / "app.py").write_text("print('app')\n", encoding="utf-8")
    (base / "src" / "pages" / "Home.tsx").write_text("export const A = 1;\n", encoding="utf-8")
    (base / "package.json").write_text('{"version":"0.75.0"}\n', encoding="utf-8")
    (base / ".env").write_text("SEGREDO=1\n", encoding="utf-8")
    (base / "storage").mkdir()
    (base / "storage" / "dados.json").write_text("{}\n", encoding="utf-8")
    (base / ".git").mkdir()
    (base / ".git" / "config").write_text("[core]\n", encoding="utf-8")
    return base


@pytest.fixture()
def dados(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    raiz = tmp_path / "dados"
    raiz.mkdir()
    monkeypatch.setenv("JARVIS_DADOS", str(raiz))
    return raiz


# Versão remota usada nos testes: nunca é a do projeto, então sobrevive a bump.
REMOTA = "9.9.9"


def _remoto_alterando(projeto: Path, mudancas: dict[str, bytes]) -> tuple[dict, dict[str, bytes]]:
    """Manifesto remoto + conteúdo servido pela rede falsa."""
    manifesto = atualizacao.gerar_manifesto(raiz=projeto)
    manifesto["versao"] = REMOTA
    fonte: dict[str, bytes] = {}
    for caminho, conteudo in mudancas.items():
        manifesto["arquivos"][caminho] = {"sha256": _sha(conteudo), "bytes": len(conteudo)}
        fonte[caminho] = conteudo
    fonte[atualizacao.NOME_MANIFESTO] = json.dumps(manifesto).encode("utf-8")
    return manifesto, fonte


def _rede(fonte: dict[str, bytes]):
    base = atualizacao._base()

    def baixar(url: str) -> bytes:
        chave = url[len(base) + 1:]
        return fonte[chave]

    return baixar


# ------------------------------------------------------------------- manifesto

def test_o_manifesto_ignora_dado_do_usuario_e_o_proprio_manifesto(projeto: Path):
    manifesto = atualizacao.gerar_manifesto(raiz=projeto)
    arquivos = set(manifesto["arquivos"])
    assert "server/app.py" in arquivos
    assert manifesto["versao"] == "0.75.0"
    assert not any(nome.startswith(".env") for nome in arquivos)
    assert not [nome for nome in arquivos if nome.startswith(("storage/", ".git/"))]
    assert atualizacao.NOME_MANIFESTO not in arquivos
    assert manifesto["arquivos"]["server/app.py"]["bytes"] == len("print('app')\n")


def test_arquivo_pesado_ou_de_log_nao_entra(projeto: Path):
    (projeto / "server" / "debug.log").write_text("x", encoding="utf-8")
    (projeto / "server" / "antigo.pyc").write_bytes(b"\x00")
    arquivos = set(atualizacao.gerar_manifesto(raiz=projeto)["arquivos"])
    assert "server/debug.log" not in arquivos
    assert "server/antigo.pyc" not in arquivos


def test_cache_de_build_do_typescript_nao_entra(projeto: Path):
    """`tsconfig.tsbuildinfo` não é versionado: se entrasse, toda cópia ficaria
    “divergente” por causa de um arquivo que muda a cada `tsc -b`."""
    (projeto / "tsconfig.tsbuildinfo").write_text("{}", encoding="utf-8")
    assert "tsconfig.tsbuildinfo" not in atualizacao.gerar_manifesto(raiz=projeto)["arquivos"]


def test_gerenciado_recusa_caminho_perigoso():
    assert atualizacao.gerenciado(Path("server/app.py"))
    assert not atualizacao.gerenciado(Path("../fora.py"))
    assert not atualizacao.gerenciado(Path(".venv/Lib/site.py"))
    assert not atualizacao.gerenciado(Path(".env"))
    assert not atualizacao.gerenciado(Path("storage/estado.json"))


def test_comparar_nao_marca_igual_como_alterado(projeto: Path):
    manifesto = atualizacao.gerar_manifesto(raiz=projeto)
    local = atualizacao.hashes_locais(projeto)
    diferenca = atualizacao.comparar(manifesto, local)
    assert diferenca["baixar"] == []
    assert diferenca["iguais"] == len(manifesto["arquivos"])
    assert diferenca["extras"] == []


def test_comparar_acha_o_alterado_o_novo_e_a_sobra(projeto: Path):
    manifesto = atualizacao.gerar_manifesto(raiz=projeto)
    manifesto["arquivos"]["server/app.py"]["sha256"] = "0" * 64
    manifesto["arquivos"]["server/novo.py"] = {"sha256": "1" * 64, "bytes": 10}
    local = atualizacao.hashes_locais(projeto)
    local["server/sobra.py"] = "2" * 64
    diferenca = atualizacao.comparar(manifesto, local)
    caminhos = {item["caminho"]: item["novo"] for item in diferenca["baixar"]}
    assert caminhos == {"server/app.py": False, "server/novo.py": True}
    # bytes é o total a baixar: o alterado (13) + o novo (10)
    assert diferenca["bytes"] == 13 + 10
    assert diferenca["extras"] == ["server/sobra.py"]


def test_comparar_recusa_manifesto_vazio():
    with pytest.raises(ValueError):
        atualizacao.comparar({"arquivos": {}}, {})


# ------------------------------------------------------------------- verificar

def test_sem_a_variavel_a_checagem_automatica_esta_desligada(dados: Path, projeto: Path, monkeypatch):
    monkeypatch.delenv("JARVIS_ATUALIZACAO", raising=False)
    resultado = atualizacao.verificar(projeto=projeto)
    assert resultado["checou"] is False
    assert resultado["ligado"] is False
    assert "desligada" in resultado["motivo"]


def test_checagem_forcada_funciona_com_a_automatica_desligada(dados: Path, projeto: Path, monkeypatch):
    monkeypatch.delenv("JARVIS_ATUALIZACAO", raising=False)
    _, fonte = _remoto_alterando(projeto, {"server/app.py": b"print('novo')\n"})
    resultado = atualizacao.verificar(projeto=projeto, baixar=_rede(fonte), forcar=True)
    assert resultado["checou"] is True
    assert resultado["disponivel"] is True
    assert resultado["a_baixar"] == 1
    assert resultado["remota"] == REMOTA
    assert "em vez do zip" in resultado["resumo"]
    # ficou registrado no estado, para a tela não precisar checar de novo
    estado = json.loads((dados / "atualizacao" / "estado.json").read_text(encoding="utf-8"))
    assert estado["disponivel"] is True
    assert estado["remota"] == REMOTA
    assert estado["ultima_checagem"]


def test_ja_na_ultima_nao_inventa_atualizacao(dados: Path, projeto: Path):
    manifesto = atualizacao.gerar_manifesto(raiz=projeto)
    fonte = {atualizacao.NOME_MANIFESTO: json.dumps(manifesto).encode("utf-8")}
    resultado = atualizacao.verificar(projeto=projeto, baixar=_rede(fonte), forcar=True)
    assert resultado["disponivel"] is False
    assert resultado["a_baixar"] == 0
    assert "última" in resultado["resumo"]


def test_o_resumo_nao_finge_versao_nova_quando_a_versao_e_a_mesma():
    """Editar um arquivo à mão não pode virar “versão nova: X (a sua é X)”."""
    # Versões literais próprias do teste: um bump de versão não pode mudar o que
    # este teste verifica (foi o que aconteceu no bump para 0.75.0).
    assert "Versão nova: 9.9.9" in atualizacao._resumo("0.1.0", REMOTA, 2, 2_048)
    assert "Mesma versão (0.1.0)" in atualizacao._resumo("0.1.0", "0.1.0", 1, 100)
    assert "diferente(s) do publicado" in atualizacao._resumo("0.1.0", "", 1, 100)


def test_falha_de_rede_nao_derruba_e_aponta_o_plano_b(dados: Path, projeto: Path):
    def sem_rede(_url: str) -> bytes:
        raise OSError("sem rota para o host")

    resultado = atualizacao.verificar(projeto=projeto, baixar=sem_rede, forcar=True)
    assert resultado["checou"] is False
    assert "OSError" in resultado["motivo"]
    assert "atualizar.bat" in resultado["plano_b"]


# -------------------------------------------------------------------- preparar

def test_preparar_baixa_so_o_que_mudou(dados: Path, projeto: Path):
    _, fonte = _remoto_alterando(projeto, {
        "server/app.py": b"print('novo')\n",
        "src/pages/Nova.tsx": b"export const B = 2;\n",
    })
    resultado = atualizacao.preparar(projeto=projeto, baixar=_rede(fonte))
    assert resultado["preparado"] is True
    assert resultado["baixados"] == 2
    palco = Path(resultado["palco"])
    assert (palco / "files" / "server" / "app.py").read_bytes() == b"print('novo')\n"
    assert (palco / "files" / "src" / "pages" / "Nova.tsx").read_bytes() == b"export const B = 2;\n"
    # o que não mudou não foi baixado nem copiado para o palco
    assert not (palco / "files" / "src" / "pages" / "Home.tsx").exists()
    assert not (palco / "files" / "package.json").exists()
    # e o projeto continua intocado
    assert (projeto / "server" / "app.py").read_text(encoding="utf-8") == "print('app')\n"


def test_preparar_recusa_arquivo_com_hash_errado(dados: Path, projeto: Path):
    _, fonte = _remoto_alterando(projeto, {"server/app.py": b"print('novo')\n"})
    # a rede entrega outra coisa (arquivo corrompido no caminho ou servidor errado)
    fonte["server/app.py"] = b"print('malicioso')\n"
    resultado = atualizacao.preparar(projeto=projeto, baixar=_rede(fonte))
    assert resultado["preparado"] is False
    assert resultado["baixados"] == 0
    assert resultado["falhas"][0]["motivo"] == "sha256 não confere com o manifesto"
    assert "atualizar.bat" in resultado["resumo"]


def test_preparar_sem_nada_novo_nao_cria_palco(dados: Path, projeto: Path):
    manifesto = atualizacao.gerar_manifesto(raiz=projeto)
    fonte = {atualizacao.NOME_MANIFESTO: json.dumps(manifesto).encode("utf-8")}
    resultado = atualizacao.preparar(projeto=projeto, baixar=_rede(fonte))
    assert resultado["preparado"] is False
    assert "Nada mudou" in resultado["motivo"]


# --------------------------------------------------------------------- aplicar

def test_aplicar_exige_confirmacao(dados: Path, projeto: Path):
    with pytest.raises(ValueError):
        atualizacao.aplicar(projeto=projeto, confirmado=False)


def test_aplicar_sem_palco_explica_em_vez_de_quebrar(dados: Path, projeto: Path):
    with pytest.raises(ValueError, match="Não há atualização"):
        atualizacao.aplicar(projeto=projeto, confirmado=True)


def test_aplicar_troca_arquivo_guarda_backup_e_manda_reiniciar(dados: Path, projeto: Path):
    _, fonte = _remoto_alterando(projeto, {
        "server/app.py": b"print('novo')\n",
        "src/pages/Nova.tsx": b"export const B = 2;\n",
    })
    atualizacao.preparar(projeto=projeto, baixar=_rede(fonte))
    resultado = atualizacao.aplicar(versao=REMOTA, projeto=projeto, confirmado=True)
    assert resultado["aplicado"] is True
    assert resultado["versao"] == REMOTA
    assert resultado["substituidos"] == ["server/app.py"]
    assert resultado["adicionados"] == ["src/pages/Nova.tsx"]
    assert (projeto / "server" / "app.py").read_bytes() == b"print('novo')\n"
    assert (projeto / "src" / "pages" / "Nova.tsx").exists()
    backup = Path(resultado["backup"])
    assert (backup / "server" / "app.py").read_text(encoding="utf-8") == "print('app')\n"
    assert "iniciar-jarvis.bat" in resultado["reiniciar"]
    assert resultado["como_voltar"].startswith("Copie de volta")
    # `.env` e `storage/` não são tocados nem por engano
    assert (projeto / ".env").read_text(encoding="utf-8") == "SEGREDO=1\n"
    assert (projeto / "storage" / "dados.json").exists()


def test_aplicar_recusa_caminho_que_sai_do_projeto(dados: Path, projeto: Path):
    _, fonte = _remoto_alterando(projeto, {"server/app.py": b"print('novo')\n"})
    atualizacao.preparar(projeto=projeto, baixar=_rede(fonte))
    palco = dados / "atualizacao" / REMOTA
    pronto = json.loads((palco / "pronto.json").read_text(encoding="utf-8"))
    pronto["baixados"].append({"caminho": "../../fora.py", "bytes": 3, "novo": True})
    forjado = palco / "files" / "server" / "forjado.py"
    forjado.write_text("print(1)\n", encoding="utf-8")
    (palco / "pronto.json").write_text(json.dumps(pronto), encoding="utf-8")
    resultado = atualizacao.aplicar(versao=REMOTA, projeto=projeto, confirmado=True)
    assert resultado["recusados"] == ["../../fora.py"]
    assert not (projeto.parent.parent / "fora.py").exists()


def test_palco_com_falha_nao_aplica(dados: Path, projeto: Path):
    _, fonte = _remoto_alterando(projeto, {"server/app.py": b"print('novo')\n"})
    fonte["server/app.py"] = b"outro conteudo"
    atualizacao.preparar(projeto=projeto, baixar=_rede(fonte))
    with pytest.raises(ValueError, match="palco tem falhas"):
        atualizacao.aplicar(versao=REMOTA, projeto=projeto, confirmado=True)


# ------------------------------------------------------------------- integração

def test_as_quatro_skills_estao_no_catalogo(tmp_path: Path):
    registro = build_registry(tmp_path / "files")
    ids = {skill["id"] for skill in registro.list()}
    assert {
        "atualizacao.estado",
        "atualizacao.verificar",
        "atualizacao.preparar",
        "atualizacao.aplicar",
    } <= ids
    baixar = registro.get("atualizacao.preparar")
    aplicar = registro.get("atualizacao.aplicar")
    verificar = registro.get("atualizacao.verificar")
    assert baixar.side_effects is True and baixar.requires_confirmation is True
    assert aplicar.side_effects is True and aplicar.requires_confirmation is True
    # checar é barato e não muda nada: não pede confirmação
    assert verificar.side_effects is False and verificar.requires_confirmation is False


def test_a_api_checa_e_para_no_aviso(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    """Pela API: a checagem devolve o resumo e não aplica nada."""
    monkeypatch.setenv("JARVIS_DADOS", str(tmp_path / "dados"))
    projeto = tmp_path / "projeto"
    (projeto / "server").mkdir(parents=True)
    (projeto / "server" / "app.py").write_text("print('app')\n", encoding="utf-8")
    (projeto / "package.json").write_text('{"version":"0.75.0"}\n', encoding="utf-8")
    _, fonte = _remoto_alterando(projeto, {"server/app.py": b"print('novo')\n"})
    monkeypatch.setattr(atualizacao, "_baixar_url", _rede(fonte))

    cliente = TestClient(create_app(registry=build_registry(tmp_path / "files")))
    with cliente:
        resposta = cliente.post(
            "/api/skills/atualizacao.verificar/execute",
            json={"parameters": {"forcar": True}, "confirmed": False},
        )
    assert resposta.status_code == 200
    corpo = resposta.json()
    assert corpo["ok"] is True
    assert corpo["result"]["checou"] is True
    # a checagem não aplica nada: o arquivo é do teste e continua igual
    assert (projeto / "server" / "app.py").read_text(encoding="utf-8") == "print('app')\n"


# ------------------------------------------------------------------ no chat

@pytest.mark.parametrize(
    ("frase", "skill"),
    [
        ("tem versão nova?", "atualizacao.verificar"),
        ("saiu atualização?", "atualizacao.verificar"),
        ("atualiza o jarvis", "atualizacao.preparar"),
        ("baixa só o que mudou", "atualizacao.preparar"),
        ("puxa as melhorias", "atualizacao.preparar"),
        ("aplica a atualização", "atualizacao.aplicar"),
        ("como atualizo o windows", None),
        ("atualizar o celular", None),
        ("arruma o pc", None),
    ],
)
def test_o_pedido_de_atualizacao_cai_na_skill_certa(frase: str, skill: str | None):
    pedido = _pedido_direto_de_atualizacao(frase)
    assert (pedido or {}).get("skill_id") == skill


# ------------------------------------------------------------------ versão única

def test_a_versao_tem_uma_fonte_so():
    """Saúde, manifesto e package.json não podem divergir — foi o que aconteceu
    na 0.76.1: o `/api/health` ainda dizia 0.75.0 porque estava escrito à mão."""
    import json
    from pathlib import Path as _Path

    raiz = _Path(__file__).resolve().parents[2]
    do_pacote = json.loads((raiz / "package.json").read_text(encoding="utf-8"))["version"]
    assert atualizacao.VERSAO == do_pacote
    manifesto = json.loads((raiz / atualizacao.NOME_MANIFESTO).read_text(encoding="utf-8"))
    assert manifesto["versao"] == do_pacote


# ------------------------------------------------- atualização automática (0.78.0)

@pytest.fixture()
def projeto_zip(tmp_path: Path) -> Path:
    """Instalação pelo zip: sem `.git`, que é o caso do D:\\JARVIS do dono."""
    base = tmp_path / "jarvis-zip"
    (base / "server").mkdir(parents=True)
    (base / "src" / "pages").mkdir(parents=True)
    (base / "server" / "app.py").write_text("print('app')\n", encoding="utf-8")
    (base / "src" / "pages" / "Home.tsx").write_text("export const A = 1;\n", encoding="utf-8")
    (base / "package.json").write_text('{"version":"0.77.1"}\n', encoding="utf-8")
    (base / ".env").write_text("JARVIS_AUTO_ATUALIZAR=1\n", encoding="utf-8")
    (base / "storage").mkdir()
    (base / "storage" / "dados.json").write_text("{}\n", encoding="utf-8")
    return base


def _ligar_auto(projeto: Path, monkeypatch: pytest.MonkeyPatch, valor: str = "1") -> None:
    (projeto / ".env").write_text(f"JARVIS_AUTO_ATUALIZAR={valor}\n", encoding="utf-8")
    monkeypatch.setenv("JARVIS_AUTO_ATUALIZAR", valor)


def test_auto_aplica_antes_de_subir_e_guarda_backup(projeto_zip: Path, dados: Path, monkeypatch: pytest.MonkeyPatch):
    """O pedido: 'ué, o JARVIS ainda não se auto atualiza?' — agora se atualiza."""
    _ligar_auto(projeto_zip, monkeypatch)
    _, fonte = _remoto_alterando(projeto_zip, {"server/app.py": b"print('novo')\n"})
    resultado = atualizacao.auto_atualizar(projeto=projeto_zip, baixar=_rede(fonte))
    assert resultado["atualizou"] is True
    assert resultado["para"] == REMOTA
    assert resultado["arquivos"] == ["server/app.py"]
    assert (projeto_zip / "server" / "app.py").read_bytes() == b"print('novo')\n"
    backup = Path(resultado["backup"])
    assert (backup / "server" / "app.py").read_text(encoding="utf-8") == "print('app')\n"
    assert "atualizado" in resultado["resumo"].lower() or "Atualizado" in resultado["resumo"]


def test_auto_nao_toca_no_env_nem_no_storage(projeto_zip: Path, dados: Path, monkeypatch: pytest.MonkeyPatch):
    _ligar_auto(projeto_zip, monkeypatch)
    _, fonte = _remoto_alterando(projeto_zip, {"src/pages/Home.tsx": b"export const A = 2;\n"})
    atualizacao.auto_atualizar(projeto=projeto_zip, baixar=_rede(fonte))
    assert (projeto_zip / ".env").read_text(encoding="utf-8") == "JARVIS_AUTO_ATUALIZAR=1\n"
    assert (projeto_zip / "storage" / "dados.json").exists()


def test_auto_quando_ja_e_a_ultima_nao_faz_nada(projeto_zip: Path, dados: Path, monkeypatch: pytest.MonkeyPatch):
    _ligar_auto(projeto_zip, monkeypatch)
    manifesto = atualizacao.gerar_manifesto(raiz=projeto_zip)
    fonte = {atualizacao.NOME_MANIFESTO: json.dumps(manifesto).encode("utf-8")}
    resultado = atualizacao.auto_atualizar(projeto=projeto_zip, baixar=_rede(fonte))
    assert resultado["pulou"] is True
    assert resultado["ja_ultima"] is True
    assert "última" in resultado["resumo"]


def test_auto_respeita_o_desligado_no_env(projeto_zip: Path, dados: Path, monkeypatch: pytest.MonkeyPatch):
    """`.env` manda mais que a variável que o .bat exporta — senão não desliga."""
    _ligar_auto(projeto_zip, monkeypatch, valor="0")
    _, fonte = _remoto_alterando(projeto_zip, {"server/app.py": b"print('novo')\n"})
    resultado = atualizacao.auto_atualizar(projeto=projeto_zip, baixar=_rede(fonte))
    assert resultado["pulou"] is True
    assert "desligada" in resultado["resumo"].lower()
    assert (projeto_zip / "server" / "app.py").read_bytes() == b"print('app')\n"


def test_auto_nao_aplica_palco_com_falha_de_hash(projeto_zip: Path, dados: Path, monkeypatch: pytest.MonkeyPatch):
    _ligar_auto(projeto_zip, monkeypatch)
    _, fonte = _remoto_alterando(projeto_zip, {"server/app.py": b"print('novo')\n"})
    fonte["server/app.py"] = b"outro conteudo"  # não confere com o manifesto
    resultado = atualizacao.auto_atualizar(projeto=projeto_zip, baixar=_rede(fonte))
    assert resultado["pulou"] is True
    assert resultado["falhou"] is True
    assert (projeto_zip / "server" / "app.py").read_bytes() == b"print('app')\n"


def test_auto_sem_internet_sobe_com_a_versao_atual(projeto_zip: Path, dados: Path, monkeypatch: pytest.MonkeyPatch):
    """A trava mais importante: automático que trava o start seria pior que nenhum."""
    _ligar_auto(projeto_zip, monkeypatch)

    def sem_rede(_url: str) -> bytes:
        raise OSError("sem rota para o host")

    resultado = atualizacao.auto_atualizar(projeto=projeto_zip, baixar=sem_rede)
    assert resultado["pulou"] is True
    assert "atual" in resultado["resumo"]
    assert (projeto_zip / "server" / "app.py").exists()


def test_auto_recusa_pasta_com_git(projeto: Path, dados: Path, monkeypatch: pytest.MonkeyPatch):
    """Ali quem manda é o git; aplicar por cima deixaria a árvore suja."""
    monkeypatch.setenv("JARVIS_AUTO_ATUALIZAR", "1")
    (projeto / ".env").write_text("JARVIS_AUTO_ATUALIZAR=1\n", encoding="utf-8")
    resultado = atualizacao.auto_atualizar(projeto=projeto, baixar=lambda _url: b"{}")
    assert resultado["pulou"] is True
    assert "Git" in resultado["motivo"]


def test_auto_avisa_quando_as_dependencias_mudaram(projeto_zip: Path, dados: Path, monkeypatch: pytest.MonkeyPatch):
    _ligar_auto(projeto_zip, monkeypatch)
    (projeto_zip / "requirements.txt").write_text("fastapi>=0.115\n", encoding="utf-8")
    _, fonte = _remoto_alterando(projeto_zip, {"requirements.txt": b"fastapi>=0.115\nhttpx>=0.27\n"})
    resultado = atualizacao.auto_atualizar(projeto=projeto_zip, baixar=_rede(fonte))
    assert resultado["atualizou"] is True
    assert resultado["instalar_dependencias"] is True


def test_cli_auto_devolve_4_quando_precisa_pip(projeto_zip: Path, dados: Path, monkeypatch: pytest.MonkeyPatch, capsys):
    """O .bat decide o `pip install` pelo código 4.

    A CLI roda com o projeto do repositório (`__file__`), então o teste troca a
    função inteira: o que se prova aqui é a **tradução** de `instalar_dependencias`
    em código de saída, não a atualização de novo.
    """
    monkeypatch.setattr(
        atualizacao,
        "auto_atualizar",
        lambda **_k: {"atualizou": True, "instalar_dependencias": True, "resumo": "ok"},
    )
    assert atualizacao._cli(["--auto"]) == 4
    saida = capsys.readouterr().out
    assert "ok" in saida


def test_cli_auto_devolve_0_quando_nao_havia_nada(projeto_zip: Path, dados: Path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(
        atualizacao,
        "auto_atualizar",
        lambda **_k: {"pulou": True, "motivo": "já está na última", "resumo": "Já é a última versão."},
    )
    assert atualizacao._cli(["--auto"]) == 0


def test_a_pergunta_do_dono_cai_no_estado_e_nao_em_checagem():
    """“ué, o JARVIS ainda não se auto atualiza?” tem de explicar, não checar."""
    for frase in (
        "ue o jarvis ainda nao se auto atualiza",
        "por que o jarvis nao se atualiza sozinho?",
        "ele atualiza automatico?",
        "o jarvis se auto-atualiza?",
    ):
        pedido = _pedido_direto_de_atualizacao(frase)
        assert pedido is not None, frase
        assert pedido["skill_id"] == "atualizacao.estado", frase
        assert pedido["confirma"] is False


def test_o_resumo_do_estado_diz_se_atualiza_sozinho():
    from server.agente_local import _formatar_atualizacao

    texto = _formatar_atualizacao({
        "ligado": True,
        "automatico": True,
        "local": "0.78.0",
        "ultima_checagem": "2026-11-01T10:00:00+00:00",
        "palcos_prontos": [],
    })
    assert "Atualiza sozinho ao subir: ligado" in texto

    desligado = _formatar_atualizacao({
        "ligado": True,
        "automatico": False,
        "motivo_auto": "pasta com Git: use o atualizar.bat",
        "local": "0.78.0",
        "palcos_prontos": [],
    })
    assert "desligado" in desligado and "atualizar.bat" in desligado


def test_o_resumo_diz_quando_a_versao_nova_foi_publicada():
    """0.91.32 — “Versão nova: 0.91.29” não dizia se a resposta era de hoje.

    O dono atualizou, continuou na mesma, e a tela não dava como saber se havia
    algo mais novo no ar. O manifesto já traz `gerado`; agora ele aparece.
    """
    texto = atualizacao._resumo(
        "0.91.29", "0.91.31", 32, 578_000, "2026-11-17T09:12:44+00:00"
    )
    assert "Versão nova: 0.91.31 (a sua é 0.91.29)" in texto
    assert "publicada em 17/11 09:12 UTC" in texto


def test_sem_data_no_manifesto_a_frase_continua_certa():
    texto = atualizacao._resumo("0.91.29", "0.91.31", 2, 2048)
    assert "Versão nova: 0.91.31" in texto
    assert "publicada em" not in texto


def test_quando_ja_esta_na_ultima_a_frase_diz_a_data_do_publicado():
    texto = atualizacao._JA_NA_ULTIMA.format(
        versao="0.91.31",
        quando=f" (publicada em {atualizacao.data_publicada('2026-11-17T09:12:44+00:00')})",
    )
    assert texto == "Já está na última versão publicada: 0.91.31 (publicada em 17/11 09:12 UTC)."


@pytest.mark.parametrize("entrada", ["", "lixo", "2026-13-99T99:99:99"])
def test_data_estragada_vira_texto_vazio_e_nao_quebra(entrada):
    assert atualizacao.data_publicada(entrada) == ""


def test_verificar_devolve_a_data_e_a_frase_com_a_data(tmp_path):
    """O campo `publicado` é o que a tela e o `conferir-versao.bat` podem mostrar."""
    projeto = tmp_path / "jarvis"
    projeto.mkdir()
    (projeto / "package.json").write_text('{"version": "0.1.0"}', encoding="utf-8")
    (projeto / "a.txt").write_text("antigo", encoding="utf-8")
    remoto = {
        "versao": "9.9.9",
        "gerado": "2026-11-17T09:12:44+00:00",
        "arquivos": {"a.txt": {"sha256": "0" * 64, "bytes": 6}},
    }
    dados = atualizacao.verificar(
        forcar=True,
        baixar=lambda _url: json.dumps(remoto).encode(),
        projeto=projeto,
        raiz=tmp_path / "estado",
    )
    assert dados["checou"] is True, dados.get("motivo")
    assert dados["publicado"] == "2026-11-17T09:12:44+00:00"
    assert "publicada em 17/11 09:12 UTC" in dados["resumo"]


# ---------------------------------------------------------------------------
# 0.95.11 — quando o `raw.githubusercontent.com` está bloqueado
# ---------------------------------------------------------------------------
# O dono já provou que isso acontece: `curl` no `raw` devolve 000 enquanto
# `github.com` e `codeload` respondem 200. A pergunta que ele faz ("tem versão
# nova?") não pode morrer num `ConnectionError` sem dizer o que fazer.


def test_rota_funciona_quando_o_raw_responde(monkeypatch):
    r = atualizacao.rota_funciona(lambda _url: b'{"versao": "1.0.0"}')
    assert r == {"rota": "raw", "funciona": True, "motivo": ""}


def test_rota_funciona_cai_para_o_codeload_quando_o_raw_esta_bloqueado():
    """A mensagem tem de apontar o plano B — é o `.bat`, que baixa o zip."""

    def rede(url: str) -> bytes:
        if "raw.githubusercontent.com" in url:
            raise ConnectionError("TLS handshake eof")
        assert "codeload" in url
        return b"PK\x03\x04" + b"\x00" * 100

    r = atualizacao.rota_funciona(rede)
    assert r["rota"] == "codeload"
    assert r["funciona"] is True
    assert "TLS handshake eof" in r["motivo"]
    assert r["tamanho_zip"] == 104


def test_rota_funciona_diz_nenhuma_quando_as_duas_rotas_caem():
    """Sem rede nenhuma, a resposta é honesta — não um falso 'está tudo bem'."""

    def rede(_url: str) -> bytes:
        raise ConnectionError("sem rede")

    r = atualizacao.rota_funciona(rede)
    assert r["rota"] == "nenhuma"
    assert r["funciona"] is False
    assert "sem rede" in r["motivo"]


def test_rota_funciona_nao_confunde_html_de_erro_com_zip():
    """`codeload` respondendo 200 com página de erro não é rota boa."""

    def rede(url: str) -> bytes:
        if "raw.githubusercontent.com" in url:
            raise ConnectionError("bloqueado")
        return b"<!DOCTYPE html><html>404</html>"

    r = atualizacao.rota_funciona(rede)
    assert r["rota"] == "nenhuma"
    assert r["funciona"] is False


def test_verificar_com_raw_bloqueado_explica_o_plano_b(tmp_path):
    """O `except` de `verificar` precisa dizer *o que fazer*, não só que falhou."""
    projeto = tmp_path / "jarvis"
    projeto.mkdir()
    (projeto / "package.json").write_text('{"version": "0.1.0"}', encoding="utf-8")

    def rede(url: str) -> bytes:
        raise ConnectionError("TLS handshake eof")

    dados = atualizacao.verificar(forcar=True, baixar=rede, projeto=projeto, raiz=tmp_path / "estado")
    assert dados["checou"] is False
    texto = json.dumps(dados, ensure_ascii=False).lower()
    assert "rota" in texto
    # e a saída tem de mandar o dono para o `.bat`, que é quem funciona
    assert ".bat" in texto or "atualizar" in texto
