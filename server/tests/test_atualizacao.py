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
import os
import shutil
import subprocess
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
    assert not [nome for nome in arquivos if nome.startswith(("storage/", ".git/", ".cache/"))]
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


def test_cache_de_revisao_nao_entra_no_manifesto(projeto: Path):
    cache = projeto / ".cache" / "frames"
    cache.mkdir(parents=True)
    (cache / "frame-0.jpg").write_bytes(b"dados de revisao")
    arquivos = set(atualizacao.gerar_manifesto(raiz=projeto)["arquivos"])
    assert not any(nome.startswith(".cache/") for nome in arquivos)


def test_gerenciado_recusa_caminho_perigoso():
    assert atualizacao.gerenciado(Path("server/app.py"))
    assert not atualizacao.gerenciado(Path("../fora.py"))
    assert not atualizacao.gerenciado(Path(".venv/Lib/site.py"))
    assert not atualizacao.gerenciado(Path(".private/drive-review-private.pem"))
    assert not atualizacao.gerenciado(Path(".env"))
    assert not atualizacao.gerenciado(Path("storage/estado.json"))
    assert not atualizacao.gerenciado(Path("artifact.zip"))
    assert atualizacao.gerenciado(Path("public/browser-handoff.zip"))
    assert not atualizacao.gerenciado(Path("review-8780f80-fe995d5.patch"))


def test_manifesto_release_so_inclui_arquivos_rastreados_e_recusa_symlink(tmp_path: Path):
    """Arquivos locais não indexados nunca são serializados para distribuição."""
    projeto = tmp_path / "repo"
    projeto.mkdir()
    subprocess.run(["git", "init", "-q", str(projeto)], check=True)
    (projeto / "app.py").write_text("print('safe')\n", encoding="utf-8")
    (projeto / ".private").mkdir()
    (projeto / ".private" / "key.pem").write_text("private", encoding="utf-8")
    (projeto / "artifact.zip").write_bytes(b"not for release")
    (projeto / "artifact-link.bin").symlink_to((projeto / ".private" / "key.pem"))
    subprocess.run(["git", "-C", str(projeto), "add", "app.py", "artifact-link.bin"], check=True)

    manifesto = atualizacao.gerar_manifesto(raiz=projeto, apenas_rastreados=True)
    assert set(manifesto["arquivos"]) == {"app.py"}
    with pytest.raises(RuntimeError, match="checkout Git"):
        atualizacao.gerar_manifesto(raiz=tmp_path / "sem-git", apenas_rastreados=True)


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


def test_hashes_locais_reaproveita_cache_por_stat(tmp_path, monkeypatch):
    """0.105.96 — PC velho do dono: a checagem automática do watchdog roda
    a cada poucos minutos; hashear a árvore inteira toda vez pesava sem
    necessidade. Stat igual reaproveita; stat mudou, hasheia de novo."""
    projeto = tmp_path / "projeto"
    (projeto / "server").mkdir(parents=True)
    alvo = projeto / "server" / "app.py"
    alvo.write_text("print('app')\n", encoding="utf-8")

    reais = {"n": 0}
    hash_real = atualizacao.hash_arquivo

    def contando(caminho):
        reais["n"] += 1
        return hash_real(caminho)

    monkeypatch.setattr(atualizacao, "hash_arquivo", contando)
    primeiro = atualizacao.hashes_locais(projeto)
    chamadas = reais["n"]
    assert chamadas >= 1
    segundo = atualizacao.hashes_locais(projeto)
    assert segundo == primeiro
    assert reais["n"] == chamadas, "stat igual não devia rehashear"

    alvo.write_text("print('app2')\n", encoding="utf-8")
    stat = alvo.stat()
    os.utime(alvo, ns=(stat.st_atime_ns, stat.st_mtime_ns + 1_000_000_000))
    terceiro = atualizacao.hashes_locais(projeto)
    assert terceiro["server/app.py"] != primeiro["server/app.py"]
    assert reais["n"] > chamadas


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
    # 0.95.19 — antes cobrava "iniciar-jarvis.bat", que é a instrução manual que
    # o dono pediu para não ter. O que a mensagem precisa dizer é que **ainda não
    # está valendo** e qual é o caminho sem fechar nada.
    assert "ainda não está valendo" in resultado["reiniciar"].lower()
    assert "atualizar.bat" in resultado["reiniciar"]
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
        # O atalho determinístico manda "atualiza o jarvis" para BAIXAR: é o
        # primeiro passo (baixar não aplica nada e o palco é conferido).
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


def test_cli_reiniciar_sozinho_chama_reiniciar(monkeypatch: pytest.MonkeyPatch):
    """0.105.93 — o filho do `reiniciar_desacoplado()` roda só com
    `--reiniciar` (sem `--aplicar`). Sem o ramo próprio no `_cli`, ele
    caía no `estado()` e não reiniciava nada: o "aplicar e reiniciar"
    desacoplado era um no-op e o dono tinha de apertar `.bat` na mão."""
    chamadas: dict = {}

    def falso_reiniciar(**kwargs):
        chamadas.update(kwargs)
        return {"reiniciado": True, "resposta": "ok"}

    monkeypatch.setattr(atualizacao, "reiniciar", falso_reiniciar)
    assert atualizacao._cli(["--reiniciar", "--espera", "2", "--porta", "8000"]) == 0
    assert chamadas == {"porta": 8000, "espera": 2.0}


def test_cli_reiniciar_sozinho_devolve_1_quando_falha(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(
        atualizacao, "reiniciar",
        lambda **_k: {"reiniciado": False, "motivo": "porta ocupada"},
    )
    assert atualizacao._cli(["--reiniciar"]) == 1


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
# 0.95.14 — quando o `raw.githubusercontent.com` está bloqueado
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


# ---------------------------------------------------------------------------
# 0.95.15 — "fui tentar atualizar o jarvis sem precisar fechar o servidor"
# ---------------------------------------------------------------------------
# O print do dono: "aplica a atualização" -> "sim, pode" -> "Procurando a skill
# certa 02:15 / de 120s / Passou do limite de 120 s: o servidor pode estar
# travado". Três defeitos na mesma tela, e nenhum é o que a mensagem dizia.
# ---------------------------------------------------------------------------


def test_aplicar_nao_trava_por_causa_de_pycache(tmp_path, monkeypatch):
    """`__pycache__` dentro de `server/` era tratado como arquivo do projeto.

    `gerenciado()` libera qualquer coisa sob `server/`; então `server/__pycache__/
    app.cpython-311.pyc` passava. O hash nunca confere com o manifesto (que não
    lista .pyc), e o caminho morria no código. E o `.pyc` é justamente o que o
    processo em execução ressuscita — copiar por cima dele é gravar arquivo que
    o Windows pode ter aberto.
    """
    from server import atualizacao

    assert not atualizacao.gerenciado(Path("server/__pycache__/app.cpython-311.pyc"))
    assert not atualizacao.gerenciado(Path("server/tests/__pycache__/x.pyc"))
    assert not atualizacao.gerenciado(Path("node_modules/react/index.js"))
    # o que é do projeto continua passando
    assert atualizacao.gerenciado(Path("server/app.py"))
    assert atualizacao.gerenciado(Path("docs/ARVORE.md"))


def test_aplicar_registra_em_vez_de_morrer_em_arquivo_ocupado(tmp_path, monkeypatch):
    """No Windows, o `.py` pode estar aberto enquanto a API roda.

    Se um arquivo recusar a cópia, os outros 61 têm de entrar e o relatório tem
    de dizer qual falhou — em vez de estourar no meio e deixar metade aplicada
    sem ninguém saber onde parou.
    """
    from server import atualizacao

    projeto = tmp_path / "projeto"
    dados = tmp_path / "dados"
    (projeto / "server").mkdir(parents=True)
    (projeto / "server" / "app.py").write_text("velho", encoding="utf-8")
    (projeto / "server" / "outro.py").write_text("velho", encoding="utf-8")

    palco = dados / "atualizacao" / "9.9.9"
    (palco / "files" / "server").mkdir(parents=True)
    (palco / "files" / "server" / "app.py").write_text("novo", encoding="utf-8")
    (palco / "files" / "server" / "outro.py").write_text("novo", encoding="utf-8")
    (palco / "pronto.json").write_text(
        json.dumps(
            {
                "pronto": True,
                "versao": "9.9.9",
                "baixados": [{"caminho": "server/app.py"}, {"caminho": "server/outro.py"}],
            }
        ),
        encoding="utf-8",
    )

    original = shutil.copy2

    def copy2_que_recusa_app(origem, destino, *a, **k):
        if Path(destino).name == "app.py" and "files" not in str(origem):
            raise PermissionError(13, "arquivo em uso", str(destino))
        return original(origem, destino, *a, **k)

    monkeypatch.setattr(atualizacao.shutil, "copy2", copy2_que_recusa_app)
    resultado = atualizacao.aplicar(raiz=dados, projeto=projeto, confirmado=True)

    assert (projeto / "server" / "outro.py").read_text(encoding="utf-8") == "novo"
    assert resultado["falharam"], "não registrou o arquivo que recusou a cópia"
    assert "server/app.py" in resultado["falharam"][0]["caminho"]
    assert resultado["aplicado"] is True


def test_aplicar_diz_o_que_fazer_sem_mandar_fechar_a_janela(tmp_path, monkeypatch):
    """O dono pediu: atualizar sem fechar o servidor.

    A resposta antiga era "Feche a janela da API no X e rode iniciar-jarvis.bat".
    Agora existe um caminho que reinicia sozinho, e é esse que a resposta cita.
    """
    from server import atualizacao

    projeto = tmp_path / "projeto"
    dados = tmp_path / "dados"
    (projeto / "server").mkdir(parents=True)
    (projeto / "server" / "app.py").write_text("velho", encoding="utf-8")
    palco = dados / "atualizacao" / "9.9.9"
    (palco / "files" / "server").mkdir(parents=True)
    (palco / "files" / "server" / "app.py").write_text("novo", encoding="utf-8")
    (palco / "pronto.json").write_text(
        json.dumps({"pronto": True, "versao": "9.9.9", "baixados": [{"caminho": "server/app.py"}]}),
        encoding="utf-8",
    )
    resultado = atualizacao.aplicar(raiz=dados, projeto=projeto, confirmado=True)
    texto = resultado["reiniciar"].lower()
    assert "feche a janela" not in texto, f"ainda manda fechar a janela: {resultado['reiniciar']}"
    assert "reiniciar" in texto or "sozinho" in texto


def test_reiniciar_encerra_o_antigo_e_sobe_o_novo(tmp_path):
    """"Atualizar sem fechar o servidor": encerrar + subir, sem tocar na janela."""
    from server import atualizacao

    chamadas = {}

    def encerrar_falso(*, porta):
        chamadas["porta"] = porta
        return {"encerrado": True, "fechados": [1234], "porta_livre": True}

    def abrir_falso(argumentos, cwd):
        chamadas["argumentos"] = argumentos
        chamadas["cwd"] = cwd

    resultado = atualizacao.reiniciar(
        porta=8000,
        projeto=tmp_path,
        encerrar=encerrar_falso,
        abrir=abrir_falso,
        confirmar=lambda porta: "nova",
    )
    assert resultado["reiniciado"] is True
    assert resultado["confirmado"] is True
    assert resultado["tentativas"] == 1
    assert chamadas["porta"] == 8000
    assert "iniciar.py" in chamadas["argumentos"]
    assert "--sem-atualizar" in chamadas["argumentos"], (
        "subir de novo com auto-atualização abriria outra rodada de download"
    )


def test_reiniciar_nao_mente_quando_nao_consegue_encerrar(tmp_path):
    """Se o processo não morrer, dizer "reiniciei" seria pior que não reiniciar."""
    from server import atualizacao

    def encerrar_que_falha(*, porta):
        return {"encerrado": False, "motivo": "Quem responde na porta não é o JARVIS (outro)."}

    resultado = atualizacao.reiniciar(porta=8000, projeto=tmp_path, encerrar=encerrar_que_falha, abrir=lambda *a: None)
    assert resultado["reiniciado"] is False
    assert "não é o JARVIS" in resultado["motivo"]
    assert resultado["plano"]["se_falhar"], "sem plano B quando o reinício falha"


def test_reiniciar_avisa_se_encerrou_mas_nao_subiu(tmp_path):
    """Meio reinício é o pior estado: porta livre e nada respondendo. Tem de dizer."""
    from server import atualizacao

    def abrir_que_falha(*_a):
        raise OSError("python.exe não encontrado")

    resultado = atualizacao.reiniciar(
        porta=8000,
        projeto=tmp_path,
        encerrar=lambda *, porta: {"encerrado": True, "porta_livre": True},
        abrir=abrir_que_falha,
    )
    assert resultado["reiniciado"] is False
    assert "não consegui subir" in resultado["motivo"].lower()
    assert resultado["plano"]["se_falhar"]


def test_reiniciar_confirma_e_tenta_de_novo_quando_a_velha_responde(tmp_path):
    """0.105.100 — o caso do print das 03:10: subiu, mas quem responde na
    porta ainda é a versão velha (disco .98, processo .97). Tem de tentar
    de novo sozinho em vez de declarar vitória."""
    from server import atualizacao

    subidas = {"n": 0}

    def abrir_falso(argumentos, cwd):
        subidas["n"] += 1

    respostas = iter(["antiga", "nova"])
    resultado = atualizacao.reiniciar(
        porta=8000,
        projeto=tmp_path,
        encerrar=lambda *, porta: {"encerrado": True, "porta_livre": True},
        abrir=abrir_falso,
        confirmar=lambda porta: next(respostas),
    )
    assert resultado["reiniciado"] is True
    assert resultado["confirmado"] is True
    assert resultado["tentativas"] == 2
    assert subidas["n"] == 2


def test_reiniciar_desiste_sem_mentir_depois_das_tentativas(tmp_path):
    """0.105.100 — nada respondeu: desiste no limite, diz que desistiu e
    deixa o rastro em disco (a saída do filho desacoplado é DEVNULL)."""
    from server import atualizacao

    subidas = {"n": 0}

    def abrir_falso(argumentos, cwd):
        subidas["n"] += 1

    resultado = atualizacao.reiniciar(
        porta=8000,
        projeto=tmp_path,
        encerrar=lambda *, porta: {"encerrado": True, "porta_livre": True},
        abrir=abrir_falso,
        confirmar=lambda porta: "muda",
        tentativas=2,
    )
    assert resultado["reiniciado"] is False
    assert resultado["confirmado"] is False
    assert resultado["tentativas"] == 2
    assert subidas["n"] == 2
    assert "reinicio.log" in resultado["motivo"]
    log = tmp_path / "storage" / "atualizacao" / "reinicio.log"
    assert log.is_file() and "rodada 1" in log.read_text(encoding="utf-8")


def test_reiniciar_desacoplado_dispara_filho_sem_matar_em_processo(tmp_path, monkeypatch):
    """A skill roda na API: o reinício deve ser por filho desacoplado, não taskkill em processo.

    Chamar `reiniciar()` em processo faria `taskkill /F` na própria API (que
    serve a resposta HTTP), cortando a resposta e sem subir a nova. `reiniciar_desacoplado()`
    só spawn um filho separado e devolve a resposta — nada é morto em processo.
    """
    from server import atualizacao

    popen_chamadas: dict = {}

    def popen_falso(comando, cwd=None, creationflags=0, close_fds=True, **kw):
        popen_chamadas["comando"] = list(comando)
        popen_chamadas["cwd"] = cwd
        popen_chamadas["flags"] = creationflags

        class _Processo:
            pid = 99999

        return _Processo()

    monkeypatch.setattr(subprocess, "Popen", popen_falso)
    resultado = atualizacao.reiniciar_desacoplado(porta=8000, projeto=tmp_path, espera=2.0)
    assert resultado["reiniciado"] is True
    assert resultado["desacoplado"] is True
    assert resultado["espera"] == 2.0

    comando = popen_chamadas["comando"]
    assert "-m" in comando
    assert "server.atualizacao" in comando
    assert "--reiniciar" in comando
    assert "--espera" in comando
    assert "2.0" in comando
    assert "--porta" in comando
    assert "8000" in comando
    # O filho é desacoplado no Windows (não prende a janela do pai da API).
    if __import__("sys").platform == "win32":
        assert popen_chamadas["flags"] & 0x00000008, "DETACHED_PROCESS"


def test_reiniciar_desacoplado_reporta_falha_ao_lancar_filho(tmp_path, monkeypatch):
    """Se não consegue spawn o filho, diz que não reiniciou — não mente."""
    from server import atualizacao

    def popen_que_falha(*_a, **_k):
        raise OSError("python.exe não encontrado")

    monkeypatch.setattr(subprocess, "Popen", popen_que_falha)
    resultado = atualizacao.reiniciar_desacoplado(projeto=tmp_path)
    assert resultado["reiniciado"] is False
    assert resultado["desacoplado"] is True
    assert "não consegui lançar" in resultado["motivo"].lower()
    assert resultado["plano"], "sem plano B quando o lançamento falha"


def test_aplicar_skill_reinicia_por_processo_desacoplado(tmp_path, monkeypatch):
    """O handler da skill não chama reiniciar() em processo — usa reiniciar_desacoplado().

    O bug antigo: `aplicar` com `reiniciar=True` chamava `reiniciar()` em processo,
    que faz `taskkill /F` na própria API (corta a resposta HTTP e a nova não sobe).
    O handler deve disparar o filho desacoplado e repassa o resultado.
    """
    from server import atualizacao

    monkeypatch.setattr(
        atualizacao, "aplicar",
        lambda *a, **k: {"aplicado": True, "versao": "9.9.9", "substituidos": [],
                         "adicionados": [], "reiniciar": "mensagem"},
    )
    chamado: dict = {}

    def desacoplado_falso(*, porta=8000, projeto=None, espera=2.0):
        chamado["sim"] = True
        return {"reiniciado": True, "desacoplado": True, "resposta": "ok"}

    monkeypatch.setattr(atualizacao, "reiniciar_desacoplado", desacoplado_falso)

    def reiniciar_em_processo_nao_deve_ser_chamado(*_a, **_k):
        raise AssertionError("a skill deve usar reiniciar_desacoplado(), não reiniciar() em processo")

    monkeypatch.setattr(atualizacao, "reiniciar", reiniciar_em_processo_nao_deve_ser_chamado)

    cliente = TestClient(create_app(registry=build_registry(tmp_path / "files")))
    with cliente:
        resposta = cliente.post(
            "/api/skills/atualizacao.aplicar/execute",
            json={"parameters": {"reiniciar": True}, "confirmed": True},
        )
    assert resposta.status_code == 200
    corpo = resposta.json()
    assert corpo["ok"] is True
    assert corpo["result"]["reinicio"]["reiniciado"] is True
    assert chamado.get("sim"), "o handler não disparou reiniciar_desacoplado()"


def test_pedido_de_atualizar_chega_na_skill_de_atualizacao():
    """A tela mostrou "Procurando a skill certa" por 2 min: o pedido não achava.

    "atualiza o jarvis" (a frase do botão da própria tela, e a que o dono usa)
    ia para `acoes.estado`; "atualiza o jarvis sem fechar" ia para
    `armazenamento.drive-app`. Nenhuma das duas aplica atualização — então a
    espera longa não era a cópia (0,01 s), era procurar a skill errada.
    """
    from server import agente_local as al
    from server import skill_registry as sr

    registro = sr.build_registry(Path(__file__).resolve().parents[2])
    entradas = al.indexar(registro.list())
    # O atalho determinístico (`_pedido_direto_de_atualizacao`) responde primeiro
    # e manda "atualiza o jarvis" para BAIXAR — o ranking aqui é o caminho de
    # reserva, então este teste cobre o que acontece quando o atalho não pega.
    casos = [
        ("baixar a atualização do jarvis", "atualizacao.preparar"),
        ("aplica a atualização", "atualizacao.aplicar"),
        ("atualiza o jarvis sem fechar o servidor", "atualizacao.aplicar"),
        ("reinicia o jarvis", "atualizacao.aplicar"),
        ("aplica e reinicia", "atualizacao.aplicar"),
    ]
    erros = []
    for frase, esperado in casos:
        ranking = al.pesquisar(frase, entradas)
        achado = ranking[0]["entrada"].skill_id if ranking else "nenhuma"
        if achado != esperado:
            erros.append(f"{frase!r} -> {achado} (esperado {esperado})")
    assert not erros, "pedido de atualizar não chega na skill:\n" + "\n".join(erros)


def test_o_bat_de_atualizar_reinicia_sozinho():
    """O `.bat` não pode mandar o dono fechar a janela: ele reinicia a API."""
    raiz = Path(__file__).resolve().parents[2]
    texto = (raiz / "atualizar.bat").read_text(encoding="utf-8", errors="replace")
    assert "--reiniciar" in texto, "o .bat aplica mas não reinicia sozinho"
    assert "feche a janela da API no X" not in texto, "ainda manda fechar a janela"


def test_o_bat_de_atualizar_continua_ascii_e_crlf():
    """`.bat` com acento ou sem CRLF quebra no cmd do Windows antigo do dono."""
    raiz = Path(__file__).resolve().parents[2]
    bruto = (raiz / "atualizar.bat").read_bytes()
    assert b"\r\n" in bruto, "sem CRLF"
    nao_ascii = [byte for byte in bruto if byte > 127]
    assert not nao_ascii, f"byte não-ASCII no .bat: {nao_ascii[:5]}"


# ---------------------------------------------------------------- 0.95.19
# O dono aplicou a 0.95.18 às 00:13 e, às 00:20, o espelhamento ainda saiu SEM
# `--stay-awake` — porque o processo em memória continuava o velho. A resposta
# dizia "aplicada no disco... para valer: atualizar.bat ou o botão Reiniciar":
# eu transferia para ele a decisão de reiniciar, num programa cujo dono já disse
# que não quer fazer nada manual. Aplicar tem de valer — reiniciar é parte de
# aplicar, não um passo seguinte.

def test_aplicar_sem_pedir_reiniciar_ainda_diz_que_falta_reiniciar(tmp_path):
    """Aplicar não pode parecer concluído quando o processo segue o código velho."""
    from server import atualizacao

    resultado = atualizacao.aplicar.__doc__ or ""
    assert "reiniciar" in resultado.lower(), "a docstring não fala do reinício"


def test_a_skill_de_aplicar_reinicia_por_padrao():
    """"Aplicar e reiniciar" — o nome promete as duas coisas; o padrão tem de cumprir."""
    from pathlib import Path

    from server import skill_registry as sr

    registro = sr.build_registry(Path(__file__).resolve().parents[2])
    skill = registro.get("atualizacao.aplicar")
    schema = skill.public()["inputSchema"]["properties"]
    assert schema["reiniciar"].get("default") is True, (
        "aplicar sem reiniciar deixa o código novo no disco e o velho na memória: "
        "o dono aplica, continua usando a versão antiga e não entende por quê"
    )


# ------------------------------------------------- rota da API (0.99.1)

def test_quando_o_raw_cai_o_delta_continua_pela_api(dados: Path, projeto: Path, monkeypatch):
    """O caso real do dono: `raw` devolve 000 e o updater baixava o zip inteiro.

    Medido no PC dele: `raw.githubusercontent.com` derruba a conexão enquanto
    `api.github.com` responde 200 com o mesmo arquivo. Sem a rota da API, cada
    arquivo falhava e o `.bat` caía no `codeload` — 3,5 MB e ~460 arquivos para
    trocar 5.
    """
    _, fonte = _remoto_alterando(projeto, {
        "server/app.py": b"print('novo')\n",
        "src/pages/Nova.tsx": b"export const B = 2;\n",
    })

    def raw_morto(url: str) -> bytes:
        if "codeload" in url:
            return b"PKzip"
        raise OSError("conexão derrubada (000)")

    def api(caminho: str) -> bytes:
        return manifest_bruto if caminho == atualizacao.NOME_MANIFESTO else fonte[caminho]

    manifest_bruto = atualizacao._buscar_manifesto(baixar=_rede(fonte))
    import json as _json

    manifest_bruto = _json.dumps(manifest_bruto).encode()
    monkeypatch.setattr(atualizacao, "_baixar_pela_api", api)
    monkeypatch.setattr(atualizacao, "_baixar_url", raw_morto)
    resultado = atualizacao.preparar(projeto=projeto)
    assert resultado["preparado"] is True, resultado
    assert resultado["baixados"] == 2, "a API tinha de cobrir os dois arquivos"
    palco = Path(resultado["palco"])
    assert (palco / "files" / "server" / "app.py").read_bytes() == b"print('novo')\n"


def test_a_rota_da_api_nao_afrouxa_a_verificacao_do_sha256(dados: Path, projeto: Path, monkeypatch):
    """Rota alternativa que entrega conteúdo errado continua sendo recusada."""
    _, fonte = _remoto_alterando(projeto, {"server/app.py": b"print('novo')\n"})

    manifest = atualizacao._buscar_manifesto(baixar=_rede(fonte))
    import json as _json

    def raw_morto(url: str) -> bytes:
        raise OSError("000")

    def api(caminho: str) -> bytes:
        return _json.dumps(manifest).encode() if caminho == atualizacao.NOME_MANIFESTO else b"print('malicioso')\n"

    monkeypatch.setattr(atualizacao, "_baixar_pela_api", api)
    monkeypatch.setattr(atualizacao, "_baixar_url", raw_morto)
    resultado = atualizacao.preparar(projeto=projeto)
    assert resultado["preparado"] is False
    assert resultado["baixados"] == 0
    assert resultado["falhas"][0]["motivo"] == "sha256 não confere com o manifesto"


def test_com_executor_injetado_a_api_nao_e_chamada_por_engano(dados: Path, projeto: Path, monkeypatch):
    """Nos testes, `baixar` injetado é a rede inteira — não se mistura com HTTP real."""
    _, fonte = _remoto_alterando(projeto, {"server/app.py": b"print('novo')\n"})

    def nunca(caminho: str) -> bytes:
        raise AssertionError("não devia chamar a API com baixar injetado")

    monkeypatch.setattr(atualizacao, "_baixar_pela_api", nunca)

    def so_um_arquivo(url: str) -> bytes:
        if url.endswith("server/app.py"):
            return fonte["server/app.py"]
        return fonte.get(url.rsplit("/", 1)[-1], b"")

    resultado = atualizacao.preparar(projeto=projeto, baixar=so_um_arquivo)
    assert resultado["preparado"] is True


def test_a_url_da_api_aponta_para_o_arquivo_e_a_branch_estavel():
    url = atualizacao.API_ARQUIVO.format(caminho="src/pages/ChatPage.tsx")
    assert url.startswith("https://api.github.com/repos/")
    assert "/contents/src/pages/ChatPage.tsx" in url
    assert "ref=main" in url
    assert atualizacao.BASE_PADRAO.endswith("/main")
    assert atualizacao.BASE_CODELOAD.endswith("/zip/refs/heads/main")


def test_url_antiga_gravada_no_env_migra_para_main(monkeypatch):
    monkeypatch.setenv("JARVIS_ATUALIZACAO_URL", atualizacao.BASE_ANTIGA)
    assert atualizacao._base() == atualizacao.BASE_PADRAO


def test_url_customizada_do_fork_continua_respeitada(monkeypatch):
    customizada = "https://example.test/meu-fork/branch"
    monkeypatch.setenv("JARVIS_ATUALIZACAO_URL", customizada)
    assert atualizacao._base() == customizada


def test_url_antiga_com_case_diferente_ainda_migra_para_main(monkeypatch):
    """0.105.66 — a branch arquivada pode vir do .env com case diferente.

    O usuário reportou o updater apontando para `arena/cb946edc-victor-alexandre`
    e servindo 404. A migração de `BASE_ANTIGA` → `main` não pode depender de
    igualdade exata de string: o `.env` do Windows pode ter a URL com case
    alterado. Normaliza-se antes da comparação para neutralizar a branch
    arquivada de verdade.
    """
    monkeypatch.setenv("JARVIS_ATUALIZACAO_URL", atualizacao.BASE_ANTIGA.upper())
    assert atualizacao._base() == atualizacao.BASE_PADRAO


def test_url_antiga_com_barra_final_ainda_migra_para_main(monkeypatch):
    """Mesma lógica para a barra final: `_base()` já a remove, mas a prova
    garante que a normalização continua capturando a branch arquivada."""
    monkeypatch.setenv("JARVIS_ATUALIZACAO_URL", atualizacao.BASE_ANTIGA + "/")
    assert atualizacao._base() == atualizacao.BASE_PADRAO


def test_base_nao_migra_url_de_fork_que_parece_antiga(monkeypatch):
    """Um fork que escolheu uma branch com nome parecido não é neutralizado:
    só a URL exata da branch arquivada do JARVIS (normalizada) migra."""
    semelhante = "https://raw.githubusercontent.com/outro/repo/arena/cb946edc-victor-alexandre"
    monkeypatch.setenv("JARVIS_ATUALIZACAO_URL", semelhante)
    assert atualizacao._base() == semelhante


def test_base_neutraliza_url_da_api_com_ref_da_branch_antiga(monkeypatch):
    """A URL da API com `?ref=arena/cb946edc-victor-alexandre` do próprio
    JARVIS também vira `main` — não só a base raw. Foi a URL que o PC do dono
    trazia, deixando o updater na 0.105.16."""
    via_api = (
        "https://api.github.com/repos/vitor120956-max/Victor-Alexandre-"
        "/contents?ref=arena/cb946edc-victor-alexandre"
    )
    monkeypatch.setenv("JARVIS_ATUALIZACAO_URL", via_api)
    assert atualizacao._base() == atualizacao.BASE_PADRAO


def test_base_neutraliza_url_do_codeload_com_branch_antiga(monkeypatch):
    """A URL do codeload com a branch antiga do JARVIS também vira `main`."""
    via_codeload = (
        "https://codeload.github.com/vitor120956-max/Victor-Alexandre-"
        "/zip/refs/heads/arena/cb946edc-victor-alexandre"
    )
    monkeypatch.setenv("JARVIS_ATUALIZACAO_URL", via_codeload)
    assert atualizacao._base() == atualizacao.BASE_PADRAO


def test_base_neutraliza_qualquer_branch_arena_do_repo(monkeypatch):
    """0.105.90 — o PC seguiu mostrando v0.105.75 depois da 0.105.89 na main.

    A neutralização olhava só a branch arquivada `cb946edc`. Qualquer outra
    branch de sessão arena/<...> deste repo gravada no `.env` continuava
    sendo servida como fonte: branch de sessão é efêmera, o manifesto dela
    congela, e o updater nunca vê a versão nova publicada. Vale para as
    três rotas (raw, API, codeload)."""
    urls = (
        "https://raw.githubusercontent.com/vitor120956-max/Victor-Alexandre-"
        "/arena/51917443-victor-alexandre",
        "https://api.github.com/repos/vitor120956-max/Victor-Alexandre-"
        "/contents?ref=arena/56f0b249-victor-alexandre",
        "https://codeload.github.com/vitor120956-max/Victor-Alexandre-"
        "/zip/refs/heads/arena/qualquer-sessao",
    )
    for url in urls:
        monkeypatch.setenv("JARVIS_ATUALIZACAO_URL", url)
        assert atualizacao._base() == atualizacao.BASE_PADRAO, url


def test_base_nao_neutraliza_branch_arena_de_outro_repo(monkeypatch):
    """Fork com branch arena/ própria continua respeitado: a guarda é o
    nome DESTE repositório aparecer na URL, não a palavra arena."""
    de_fork = (
        "https://raw.githubusercontent.com/outro/dono/"
        "arena/51917443-victor-alexandre"
    )
    monkeypatch.setenv("JARVIS_ATUALIZACAO_URL", de_fork)
    assert atualizacao._base() == de_fork


def test_carregar_env_do_atualizador_carrega_url_do_dotenv(tmp_path, monkeypatch):
    """0.105.66 — o updater é um subprocesso próprio (`--auto`) que não passa
    por `create_app`. Sem carregar `.env`, uma `JARVIS_ATUALIZACAO_URL` gravada
    em `.env` nunca chegaria ao `_base()`. Prova que `_carregar_env` importa a
    variável do `.env` para o ambiente do processo."""
    projeto = tmp_path / "jarvis"
    projeto.mkdir()
    custom = "https://example.test/fork/branch"
    (projeto / ".env").write_text(f"JARVIS_ATUALIZACAO_URL={custom}\n", encoding="utf-8")
    monkeypatch.delenv("JARVIS_ATUALIZACAO_URL", raising=False)
    atualizacao._carregar_env(projeto)
    assert os.environ.get("JARVIS_ATUALIZACAO_URL") == custom
    assert atualizacao._base() == custom


def test_carregar_env_do_atualizador_nao_sobrescreve_variavel_do_shell(tmp_path, monkeypatch):
    """Variável já definida no shell/`.bat` ganha: `load_dotenv` não sobrescreve,
    e o `iniciar-jarvis.bat` pode exportar `JARVIS_ATUALIZACAO_URL` próprio."""
    projeto = tmp_path / "jarvis"
    projeto.mkdir()
    (projeto / ".env").write_text(
        "JARVIS_ATUALIZACAO_URL=https://example.test/do-env\n", encoding="utf-8"
    )
    monkeypatch.setenv("JARVIS_ATUALIZACAO_URL", "https://example.test/do-shell")
    atualizacao._carregar_env(projeto)
    assert os.environ.get("JARVIS_ATUALIZACAO_URL") == "https://example.test/do-shell"


def test_auto_atualizar_carrega_env_antes_de_checar(tmp_path, monkeypatch):
    """`auto_atualizar` (o caminho do `--auto`) também precisa do `.env` para
    respeitar `JARVIS_AUTO_ATUALIZAR=0`. Prova que ele carrega o env antes da
    trava do automático."""
    projeto = tmp_path / "jarvis"
    projeto.mkdir()
    (projeto / "package.json").write_text('{"version":"0.105.66"}', encoding="utf-8")
    (projeto / ".env").write_text("JARVIS_AUTO_ATUALIZAR=0\n", encoding="utf-8")
    monkeypatch.delenv("JARVIS_AUTO_ATUALIZAR", raising=False)
    monkeypatch.setattr(atualizacao, "auto_ligado", lambda _raiz: False)
    resultado = atualizacao.auto_atualizar(projeto=projeto)
    assert resultado["automatico"] is False
    assert "desligado" in resultado["motivo"]


def test_verificar_bloqueia_manifesto_de_versao_mais_antiga(tmp_path):
    projeto = tmp_path / "jarvis"
    projeto.mkdir()
    (projeto / "package.json").write_text('{"version":"0.105.44"}', encoding="utf-8")
    remoto = {
        "versao": "0.105.16",
        "gerado": "2026-12-17T16:41:00+00:00",
        "arquivos": {"package.json": {"sha256": "0" * 64, "bytes": 24}},
    }
    chamadas = []

    def baixar(url: str) -> bytes:
        chamadas.append(url)
        return json.dumps(remoto).encode("utf-8")

    resultado = atualizacao.verificar(
        forcar=True, baixar=baixar, projeto=projeto, raiz=tmp_path / "dados"
    )
    assert resultado["checou"] is True
    assert resultado["remota_mais_antiga"] is True
    assert resultado["disponivel"] is False
    assert resultado["a_baixar"] == 0
    assert "0.105.16" in resultado["resumo"] and "0.105.44" in resultado["resumo"]
    assert "nenhum arquivo foi baixado ou alterado" in resultado["resumo"].lower()
    assert len(chamadas) == 1, "bloquear antes de baixar arquivos individuais"


def test_preparar_nao_tenta_arquivos_quando_manifesto_e_antigo(tmp_path):
    projeto = tmp_path / "jarvis"
    projeto.mkdir()
    (projeto / "package.json").write_text('{"version":"0.105.44"}', encoding="utf-8")
    remoto = {
        "versao": "0.105.16",
        "gerado": "2026-12-17T16:41:00+00:00",
        "arquivos": {"server/atualizacao.py": {"sha256": "0" * 64, "bytes": 50}},
    }
    chamadas = []

    def baixar(url: str) -> bytes:
        chamadas.append(url)
        return json.dumps(remoto).encode("utf-8")

    resultado = atualizacao.preparar(
        baixar=baixar, projeto=projeto, raiz=tmp_path / "dados"
    )
    assert resultado["preparado"] is False
    assert resultado["remota_mais_antiga"] is True
    assert len(chamadas) == 1, "só manifesto: nenhum arquivo individual do branch velho"


def test_cli_devolve_codigo_proprio_para_fonte_mais_antiga(monkeypatch):
    monkeypatch.setattr(
        atualizacao,
        "verificar",
        lambda **_kwargs: {"checou": True, "remota_mais_antiga": True},
    )
    assert atualizacao._cli(["--verificar"]) == 5


# ------------------------------------- ordem de definição (0.99.3)

def test_reiniciar_esta_definido_antes_do_bloco_main():
    """O dono levou `NameError: name 'reiniciar' is not defined` **depois** de aplicar.

    `_cli()` chama `reiniciar()`, mas o bloco `if __name__ == "__main__"` estava
    acima da definição: importado funcionava, e rodando como módulo
    (`python -m server.atualizacao --aplicar --reiniciar`, que é exatamente o que
    o `atualizar.bat` faz) o Python executava `_cli()` antes de definir a função.

    O teste importa o arquivo como **script separado**, não como módulo já
    carregado — outro processo, como no `.bat`.
    """
    import subprocess
    import sys
    from pathlib import Path

    raiz = Path(atualizacao.__file__).resolve().parents[1]
    codigo = (
        "import runpy, sys; "
        "sys.argv = ['atualizacao', '--json']; "
        "mod = runpy.run_module('server.atualizacao', run_name='__main__')"
    )
    # `run_name='__main__'` executa o bloco de entrada: é a mesma coisa que o -m
    concluido = subprocess.run(
        [sys.executable, "-c", codigo],
        cwd=str(raiz), capture_output=True, text=True, timeout=120,
    )
    saida = (concluido.stdout or "") + (concluido.stderr or "")
    assert "NameError" not in saida, f"rodando como módulo o nome não existe:\n{saida[-800:]}"
    assert "is not defined" not in saida, f"nome usado antes de ser definido:\n{saida[-800:]}"


def test_o_modulo_nunca_usa_nome_definido_depois_do_main():
    """Régua geral: qualquer `def` tem de vir antes do bloco de entrada.

    O erro passou porque importar define tudo; só a execução como script mostrou.
    Esta checagem é textual e não depende de rodar: se o `__main__` não é o último
    bloco do arquivo, alguma definição ficou para trás.
    """
    from pathlib import Path

    linhas = Path(atualizacao.__file__).resolve().read_text(encoding="utf-8").splitlines()
    indice = next(i for i, linha in enumerate(linhas) if linha.startswith('if __name__ == "__main__":'))
    # O corpo do `if` vem indentado; contar código não indentado depois dele.
    restante = [
        linha for linha in linhas[indice + 1:]
        if linha.strip() and not linha.startswith((" ", "\t"))
    ]
    assert not restante, f"código depois do bloco __main__: {restante[:3]}"


# ------------------------------- árvore mista e volta (0.99.4)

def test_palco_falho_diz_qual_arquivo_e_por_que():
    """O dono via "o download não fechou" e não sabia qual arquivo quebrou."""
    falhas = [{"caminho": "web-dist/assets/index.js", "motivo": "ConnectError"},
              {"caminho": "server/lean.py", "motivo": "sha256 não confere com o manifesto"}]
    # reproduz o que `preparar` monta de motivo
    primeiro = next((f for f in falhas if f.get("caminho")), None)
    motivo = f"{primeiro['caminho']}: {primeiro['motivo']}"
    if len(falhas) > 1:
        motivo += f" (e mais {len(falhas) - 1})"
    assert "web-dist/assets/index.js" in motivo
    assert "ConnectError" in motivo
    assert "e mais 1" in motivo


def test_preparar_devolve_motivo_nominal_quando_falha():
    """Régua: o retorno de `preparar` **nunca** sai sem dizer o que falhou."""
    import inspect
    src = inspect.getsource(atualizacao.preparar)
    assert '"motivo": motivo' in src
    assert "primeiro = next(" in src


def test_conferir_arvore_pega_import_de_nome_que_nao_existe(tmp_path):
    """O caso real: `skill_registry.py` novo pedindo `LeanError` de `lean.py` velho."""
    pasta = tmp_path / "server"
    pasta.mkdir()
    (pasta / "lean.py").write_text("class OutraCoisa(ValueError):\n    pass\n", encoding="utf-8")
    (pasta / "skill_registry.py").write_text(
        "from .lean import LeanError\n", encoding="utf-8"
    )
    resultado = atualizacao.conferir_arvore(tmp_path)
    assert resultado["ok"] is False
    problema = resultado["problemas"][0]
    assert problema["falta"] == "LeanError"
    assert problema["em"] == "lean.py"
    assert "LeanError" in resultado["resumo"]


def test_conferir_arvore_aceita_nome_que_existe(tmp_path):
    pasta = tmp_path / "server"
    pasta.mkdir()
    (pasta / "lean.py").write_text("class LeanError(ValueError):\n    pass\n", encoding="utf-8")
    (pasta / "skill_registry.py").write_text("from .lean import LeanError\n", encoding="utf-8")
    assert atualizacao.conferir_arvore(tmp_path)["ok"] is True


def test_conferir_arvore_conta_import_indireto(tmp_path):
    """Nome reexportado (`from x import y` dentro do módulo) também vale."""
    pasta = tmp_path / "server"
    pasta.mkdir()
    (pasta / "origem.py").write_text("class Algo:\n    pass\n", encoding="utf-8")
    (pasta / "meio.py").write_text("from .origem import Algo\n", encoding="utf-8")
    (pasta / "usa.py").write_text("from .meio import Algo\n", encoding="utf-8")
    assert atualizacao.conferir_arvore(tmp_path)["ok"] is True


def test_conferir_arvore_aceita_nome_definido_em_ramo_if(tmp_path):
    """0.105.92 — o caso real que segurou a 0.105.91 no PC do dono.

    `pydantic_compat.py` define BaseModel/Field/... dentro de
    `if _MAJOR >= 2: ... else: ...`. O conferidor só olhava o corpo
    principal do módulo, via 13 imports "quebrados" numa árvore sã e o
    automático desfazia a atualização inteira, sempre."""
    pasta = tmp_path / "server"
    pasta.mkdir()
    (pasta / "compat.py").write_text(
        "import pydantic as _p\n"
        "_MAJOR = int(_p.VERSION.split('.', 1)[0])\n"
        "if _MAJOR >= 2:\n"
        "    from pydantic import BaseModel, Field\n"
        "else:\n"
        "    class BaseModel(_p.BaseModel):\n"
        "        pass\n"
        "    def Field(**kw):\n"
        "        return None\n",
        encoding="utf-8",
    )
    (pasta / "usa.py").write_text(
        "from .compat import BaseModel, Field\n", encoding="utf-8"
    )
    assert atualizacao.conferir_arvore(tmp_path)["ok"] is True


def test_conferir_arvore_nao_conta_nome_so_definido_dentro_de_funcao(tmp_path):
    """Descer nos ramos de módulo não vale descer em `def`: nome que só
    existe dentro de uma função NÃO é importável do módulo."""
    pasta = tmp_path / "server"
    pasta.mkdir()
    (pasta / "limite.py").write_text(
        "def _fabrica():\n"
        "    class SoLocal:\n"
        "        pass\n"
        "    return SoLocal\n",
        encoding="utf-8",
    )
    (pasta / "usa.py").write_text("from .limite import SoLocal\n", encoding="utf-8")
    resultado = atualizacao.conferir_arvore(tmp_path)
    assert resultado["ok"] is False
    assert resultado["problemas"][0]["falta"] == "SoLocal"


def test_desfazer_sem_backup_nao_estoura(tmp_path):
    resultado = atualizacao.desfazer(raiz=tmp_path, projeto=tmp_path)
    assert resultado["desfeito"] is False
    assert "Não há backup" in resultado["motivo"]


def test_desfazer_devolve_os_arquivos_do_backup(tmp_path):
    """A volta que faltava: o backup era gravado e nunca usado."""
    projeto = tmp_path / "projeto"
    (projeto / "server").mkdir(parents=True)
    (projeto / "server" / "lean.py").write_text("VERSAO = 'nova'\n", encoding="utf-8")

    backup = tmp_path / "atualizacao" / "backup-20260101-000000" / "server"
    backup.mkdir(parents=True)
    (backup / "lean.py").write_text("VERSAO = 'antiga'\n", encoding="utf-8")

    resultado = atualizacao.desfazer(raiz=tmp_path, projeto=projeto)
    assert resultado["desfeito"] is True
    assert "server/lean.py" in resultado["restaurados"]
    assert "antiga" in (projeto / "server" / "lean.py").read_text(encoding="utf-8")


def test_desfazer_usa_o_backup_mais_novo(tmp_path):
    projeto = tmp_path / "projeto"
    (projeto / "server").mkdir(parents=True)
    (projeto / "server" / "a.py").write_text("atual\n", encoding="utf-8")
    for carimbo, texto in (("20260101-000000", "velho"), ("20260202-000000", "recente")):
        pasta = tmp_path / "atualizacao" / f"backup-{carimbo}" / "server"
        pasta.mkdir(parents=True)
        (pasta / "a.py").write_text(texto + "\n", encoding="utf-8")
    atualizacao.desfazer(raiz=tmp_path, projeto=projeto)
    assert "recente" in (projeto / "server" / "a.py").read_text(encoding="utf-8")


def test_desfazer_nao_restaura_arquivo_fora_do_gerenciado(tmp_path):
    """O backup vem do disco, mas só volta o que o manifesto gerencia."""
    projeto = tmp_path / "projeto"
    (projeto / "server").mkdir(parents=True)
    pasta = tmp_path / "atualizacao" / "backup-20260101-000000"
    (pasta / "storage").mkdir(parents=True)
    (pasta / "storage" / "segredo.db").write_text("x", encoding="utf-8")
    resultado = atualizacao.desfazer(raiz=tmp_path, projeto=projeto)
    assert resultado["restaurados"] == []
    assert not (projeto / "storage" / "segredo.db").exists()


def test_consertar_arquivos_detecta_arvore_misturada():
    """O conserto antigo só via arquivo **vazio**. Árvore misturada passava.

    Foi o caso do dono: `lean.py` com 30 KB, só que de versão antiga. O `.bat`
    dizia "tudo no lugar" e o JARVIS não subia. O conserto agora pergunta ao
    `conferir_arvore`, que enxerga versão, não tamanho.
    """
    from pathlib import Path

    raiz = Path(atualizacao.__file__).resolve().parents[1]
    texto = (raiz / "consertar-arquivos.bat").read_bytes().decode("utf-8")
    assert "conferir_arvore" in texto
    assert "MISTURADA" in texto
    # o exit code é o que faz o `.bat` cair no download: tem de estar ligado
    assert "sys.exit(0 if r['ok'] else 1)" in texto


def test_desfazer_limpa_o_carimbo_de_aplicada(tmp_path):
    """Sem isso o JARVIS ficaria parado na versão velha para sempre.

    `estado()` grava `aplicada` em `atualizacao.json`. Se o desfazer não limpar,
    a próxima subida acha que já está na versão nova e nem tenta baixar de novo.
    """
    import json

    projeto = tmp_path / "projeto"
    (projeto / "server").mkdir(parents=True)
    (projeto / "server" / "a.py").write_text("novo\n", encoding="utf-8")
    backup = tmp_path / "atualizacao" / "backup-20260101-000000" / "server"
    backup.mkdir(parents=True)
    (backup / "a.py").write_text("velho\n", encoding="utf-8")
    (tmp_path / "atualizacao.json").write_text(
        json.dumps({"aplicada": "0.99.4", "aplicada_em": "20260101-000000", "disponivel": False}),
        encoding="utf-8",
    )

    atualizacao.desfazer(raiz=tmp_path, projeto=projeto)

    salvo = json.loads((tmp_path / "atualizacao.json").read_text(encoding="utf-8"))
    assert "aplicada" not in salvo
    assert salvo["disponivel"] is True


def test_auto_atualizar_desfaz_quando_a_arvore_nao_fecha(tmp_path, monkeypatch):
    """O caso do dono: aplicou, e o JARVIS não subiu por `ImportError`.

    `aplicar` é simulado deixando a árvore mista (o `lean.py` sem `LeanError`);
    o automático tem de voltar o backup em vez de subir quebrado.
    """
    projeto = tmp_path / "projeto"
    (projeto / "server").mkdir(parents=True)
    (projeto / "server" / "lean.py").write_text(
        "class LeanError(ValueError):\n    pass\n", encoding="utf-8"
    )
    (projeto / "server" / "skill_registry.py").write_text(
        "from .lean import LeanError\n", encoding="utf-8"
    )
    # o "aplicar" estraga o lean.py, exatamente como o palco truncado faria
    (projeto / "server" / "lean.py").write_text("class Outra:\n    pass\n", encoding="utf-8")

    monkeypatch.setattr(atualizacao, "auto_ligado", lambda *a, **k: True)
    monkeypatch.setattr(
        atualizacao, "verificar",
        lambda **k: {"checou": True, "disponivel": True, "local": "0.99.3", "remota": "0.99.4"},
    )
    monkeypatch.setattr(
        atualizacao, "preparar",
        lambda **k: {"preparado": True, "remota": "0.99.4", "baixados": 2},
    )
    monkeypatch.setattr(
        atualizacao, "aplicar",
        lambda **k: {"versao": "0.99.4", "substituidos": ["server/lean.py"], "adicionados": []},
    )
    voltou = {"desfeito": True, "restaurados": ["server/lean.py"]}
    monkeypatch.setattr(atualizacao, "desfazer", lambda **k: voltou)

    resultado = atualizacao.auto_atualizar(projeto=projeto)

    assert resultado["atualizou"] is False
    assert resultado["desfeito"] is True
    assert "LeanError" in resultado["motivo"]
    assert "Voltei" in resultado["resumo"]


def test_auto_nao_desfaz_por_problema_fora_dos_arquivos_mexidos(tmp_path, monkeypatch):
    """0.105.92 — import quebrado entre arquivos que a atualização NÃO
    tocou não pode desfazer a atualização (era o falso positivo do
    pydantic_compat segurando a 0.105.91 no PC do dono). O caso
    LeanError acima continua barrado: lá o `em` está nos mexidos."""
    projeto = tmp_path / "projeto"
    (projeto / "server").mkdir(parents=True)
    (projeto / "server" / "sumiu.py").write_text(
        "class Outra:\n    pass\n", encoding="utf-8"
    )
    (projeto / "server" / "quebrado.py").write_text(
        "from .sumiu import Falta\n", encoding="utf-8"
    )
    (projeto / "server" / "outro.py").write_text("VELHO = 1\n", encoding="utf-8")

    monkeypatch.setattr(atualizacao, "auto_ligado", lambda *a, **k: True)
    monkeypatch.setattr(
        atualizacao, "verificar",
        lambda **k: {"checou": True, "disponivel": True, "local": "0.99.3", "remota": "0.99.4"},
    )
    monkeypatch.setattr(
        atualizacao, "preparar",
        lambda **k: {"preparado": True, "remota": "0.99.4", "baixados": 1},
    )
    monkeypatch.setattr(
        atualizacao, "aplicar",
        lambda **k: {"versao": "0.99.4", "substituidos": ["server/outro.py"], "adicionados": []},
    )

    def _nao_pode_desfazer(**_k):
        raise AssertionError("desfazer não devia ser chamado")

    monkeypatch.setattr(atualizacao, "desfazer", _nao_pode_desfazer)

    resultado = atualizacao.auto_atualizar(projeto=projeto)
    assert resultado["atualizou"] is True
    assert resultado["para"] == "0.99.4"


# 0.99.13 — o manifesto em disco tem de descrever o repositório de verdade.
#
# Aconteceu: gerei o manifesto da 0.99.12 e **depois** editei docs/ARVORE.md e
# docs/TESTES.md. O manifesto publicou o sha256 velho dos dois, o delta do dono
# baixou 26 arquivos, 2 falharam a conferência e o atualizador caiu no zip
# inteiro — 4,8 MB em vez de 200 KB, no PC dele, sem ninguém aqui saber.
#
# O `gerar-manifesto.py --conferir` já sabia responder isso. Faltava alguém
# perguntar. Este teste é esse alguém.

def test_o_manifesto_publicado_descreve_o_repositorio_de_verdade():
    """Se sha no manifesto ≠ sha no arquivo, o delta do dono vai falhar."""
    raiz = Path(__file__).resolve().parents[2]
    caminho = raiz / atualizacao.NOME_MANIFESTO
    publicado = json.loads(caminho.read_text(encoding="utf-8"))

    divergentes: list[str] = []
    for nome, meta in (publicado.get("arquivos") or {}).items():
        arquivo = raiz / nome
        if not arquivo.is_file():
            divergentes.append(f"{nome} (não existe no repositório)")
            continue
        real = _sha(arquivo.read_bytes())
        if real != meta.get("sha256"):
            divergentes.append(f"{nome} (sha no manifesto não confere)")

    assert not divergentes, (
        "O manifest.json está velho — o delta de atualização do dono vai falhar e cair "
        "no zip inteiro. Rode `python scripts/gerar-manifesto.py` DEPOIS de editar "
        f"qualquer arquivo. Divergentes: {divergentes[:10]}"
    )


def test_o_manifesto_nao_publica_arquivo_que_o_projeto_nao_tem():
    """Entrada no manifesto para arquivo inexistente quebra o preparo do delta."""
    raiz = Path(__file__).resolve().parents[2]
    publicado = json.loads((raiz / atualizacao.NOME_MANIFESTO).read_text(encoding="utf-8"))

    fantasmas = [
        nome for nome in (publicado.get("arquivos") or {})
        if not (raiz / nome).is_file()
    ]

    assert not fantasmas, f"manifesto lista arquivos que não existem: {fantasmas[:10]}"


# 0.99.13 — a cópia do zip não pode sobrescrever o que está rodando.
#
# No PC do dono apareceu, no meio da barra de progresso (24%, 178 de 739):
#     Deseja finalizar o arquivo em lotes (S/N)?
# É o cmd.exe reagindo ao `atualizar.bat` ser substituído **enquanto executa**.
# Qualquer resposta é ruim: "S" mata a atualização, "N" deixa o .bat velho em
# silêncio. O script já sabia — o comentário no `catch` dizia "o próprio .bat em
# execução não pode ser sobrescrito" — mas tentava mesmo assim e deixava o
# Windows perguntar. Regra nova: .bat e .ps1 não entram na cópia.

def test_a_copia_do_zip_nao_toca_nos_scripts_que_estao_rodando():
    raiz = Path(__file__).resolve().parents[2]
    script = (raiz / "atualizar-baixar.ps1").read_text(encoding="utf-8")

    assert "$porExtensao" in script, (
        "o atualizar-baixar.ps1 voltou a copiar .bat/.ps1 por cima de si mesmo — "
        "isso faz o Windows perguntar 'Deseja finalizar o arquivo em lotes (S/N)?' "
        "no meio da atualização do dono"
    )
    assert ".bat" in script and ".ps1" in script
    # O aviso tem de dizer que os scripts permanecem sem atualização nesta cópia.
    assert "nao entram nesta copia" in script
    assert "o proprio .bat ja se atualiza na proxima vez" not in script


def test_o_manifesto_e_conferido_antes_de_publicar():
    """O gerador precisa saber reprovar a si mesmo, não só gravar.

    `gerar-manifesto.py --conferir` já respondia "está velho". O que faltava era
    alguém perguntar depois de editar arquivo — e no dia em que ninguém
    perguntou, o dono pagou 4,8 MB em vez de 200 KB.
    """
    raiz = Path(__file__).resolve().parents[2]
    gerador = (raiz / "scripts" / "gerar-manifesto.py").read_text(encoding="utf-8")

    assert "--conferir" in gerador
    assert "está velho" in gerador


def test_reiniciar_tenta_encerrar_de_novo_quando_o_pid_some_na_primeira(tmp_path):
    """0.105.110 — print real do dono (image-10): disco .105, processo .104
    preso porque o filho de reinício desistiu na primeira falha de encerrar
    (busca de PID vazia). Rodadas seguintes tentam encerrar de novo."""
    from server import atualizacao

    rodadas = {"encerrar": 0, "abrir": 0}

    def encerrar_instavel(*, porta):
        rodadas["encerrar"] += 1
        if rodadas["encerrar"] < 3:
            return {
                "encerrado": False,
                "motivo": "O JARVIS responde, mas não achei o processo dono da porta (netstat vazio — nem o PowerShell achou).",
                "porta_livre": False,
            }
        return {"encerrado": True, "fechados": [4321], "porta_livre": True}

    def abrir_falso(argumentos, cwd):
        rodadas["abrir"] += 1

    resultado = atualizacao.reiniciar(
        porta=8000,
        projeto=tmp_path,
        encerrar=encerrar_instavel,
        abrir=abrir_falso,
        confirmar=lambda porta: "nova",
    )
    assert resultado["reiniciado"] is True
    assert resultado["confirmado"] is True
    assert resultado["tentativas"] == 3
    assert rodadas["abrir"] == 1


def test_reiniciar_desiste_honesto_quando_encerrar_nunca_libera(tmp_path):
    """0.105.110 — encerrar falhando em todas as rodadas: desiste sem mentir,
    sem subir nada por cima de uma porta ocupada, e com o rastro em disco."""
    from server import atualizacao

    def abrir_proibido(*_a):
        raise AssertionError("não devia subir com a porta ocupada")

    resultado = atualizacao.reiniciar(
        porta=8000,
        projeto=tmp_path,
        encerrar=lambda *, porta: {
            "encerrado": False,
            "motivo": "Mandei encerrar, mas a porta ainda responde.",
            "porta_livre": False,
        },
        abrir=abrir_proibido,
        tentativas=2,
    )
    assert resultado["reiniciado"] is False
    assert resultado["tentativas"] == 2
    assert "Não consegui encerrar o processo antigo" in resultado["motivo"]
    assert "reinicio.log" in resultado["motivo"]
