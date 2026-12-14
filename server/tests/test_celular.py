"""Testes da camada do celular — nenhum deles toca num aparelho de verdade."""
from __future__ import annotations

import json
import zipfile
from pathlib import Path

import pytest

from server import celular as C


@pytest.fixture()
def raiz(tmp_path, monkeypatch):
    monkeypatch.setenv("JARVIS_DADOS", str(tmp_path))
    monkeypatch.setattr(C.shutil, "which", lambda _nome: None)
    return tmp_path


@pytest.fixture()
def ligado(raiz, monkeypatch):
    monkeypatch.setenv(C.AMBIENTE, "1")
    return raiz


def _fingir_ferramentas(raiz: Path) -> tuple[Path, Path]:
    adb = raiz / "ferramentas" / "platform-tools" / "adb.exe"
    scrcpy = raiz / "ferramentas" / "scrcpy" / "scrcpy.exe"
    adb.parent.mkdir(parents=True, exist_ok=True)
    scrcpy.parent.mkdir(parents=True, exist_ok=True)
    adb.write_bytes(b"x")
    scrcpy.write_bytes(b"x")
    return adb, scrcpy


# --- ferramentas -------------------------------------------------------------

def test_sem_ferramentas_diz_o_que_falta(raiz):
    info = C.ferramentas()
    assert info["completo"] is False
    assert info["adb"] == "" and info["scrcpy"] == ""
    assert len(info["faltando"]) == 2
    assert "celular.preparar" in info["nota"]


def test_ferramentas_achadas_na_pasta_do_projeto(raiz):
    adb, scrcpy = _fingir_ferramentas(raiz)
    info = C.ferramentas()
    assert info["completo"] is True
    assert Path(info["adb"]) == adb
    assert Path(info["scrcpy"]) == scrcpy


def test_ferramentas_nao_executa_nada(raiz, monkeypatch):
    def explodir(*_args, **_kwargs):
        raise AssertionError("ferramentas() não pode executar processo")

    monkeypatch.setattr(C.subprocess, "run", explodir)
    monkeypatch.setattr(C.subprocess, "Popen", explodir)
    C.ferramentas()


# --- leitura do adb ----------------------------------------------------------

def test_parsear_dispositivos_autorizado():
    saida = (
        "List of devices attached\n"
        "R58M12345\tdevice usb:1-1 product:on7xelte model:SM_G610F device:on7xelte transport_id:3\n"
    )
    itens = C.parsear_dispositivos(saida)
    assert itens == [
        {
            "serial": "R58M12345",
            "estado": "device",
            "product": "on7xelte",
            "model": "SM_G610F",
            "device": "on7xelte",
            "transport_id": "3",
        }
    ]


def test_parsear_dispositivos_nao_autorizado():
    itens = C.parsear_dispositivos("List of devices attached\nABC123\tunauthorized\n")
    assert itens[0]["estado"] == "unauthorized"
    assert C.situacao_de(itens) == "nao-autorizado"


def test_parsear_dispositivos_vazio():
    assert C.parsear_dispositivos("List of devices attached\n\n") == []
    assert C.situacao_de([]) == "vazio"


def test_estado_sem_a_permissao_nao_roda(ligado, monkeypatch):
    _fingir_ferramentas(ligado)
    monkeypatch.delenv(C.AMBIENTE, raising=False)

    def explodir(*_a, **_k):
        raise AssertionError("não pode executar com a variável desligada")

    resultado = C.estado(rodar=explodir)
    assert resultado["executado"] is False
    assert C.AMBIENTE in resultado["motivo"]


def test_estado_com_a_permissao_le_o_aparelho(ligado):
    _fingir_ferramentas(ligado)
    chamadas = []

    def rodar(argumentos):
        chamadas.append(argumentos)
        return 0, "List of devices attached\nR58M\tdevice model:SM_G610F\n", ""

    resultado = C.estado(rodar=rodar)
    assert resultado["executado"] is True
    assert resultado["situacao"] == "autorizado"
    assert chamadas[0][1:] == ["devices", "-l"]


def test_estado_sem_adb_avisa_para_preparar(raiz):
    resultado = C.estado()
    assert resultado["executado"] is False
    assert "celular.preparar" in resultado["motivo"]


def test_estado_com_erro_do_adb_devolve_motivo(ligado):
    _fingir_ferramentas(ligado)
    resultado = C.estado(rodar=lambda _a: (1, "", "error: cannot connect to daemon"))
    assert resultado["executado"] is True
    assert "daemon" in resultado["motivo"]


# --- plano -------------------------------------------------------------------

def test_plano_sem_ferramentas_manda_baixar(raiz):
    resultado = C.plano("auto")
    assert resultado["situacao"] == "sem-ferramentas"
    assert "celular.preparar" in resultado["resposta"]
    assert "scrcpy" in resultado["resposta"]


def test_plano_desligado(ligado, monkeypatch):
    _fingir_ferramentas(ligado)
    monkeypatch.delenv(C.AMBIENTE, raising=False)
    resultado = C.plano("auto")
    assert resultado["situacao"] == "desligado"
    assert C.AMBIENTE in resultado["resposta"]


def test_plano_nao_autorizado_traz_a_sequencia_de_teclas(ligado):
    _fingir_ferramentas(ligado)
    resultado = C.plano("nao-autorizado")
    texto = resultado["resposta"]
    assert resultado["situacao"] == "nao-autorizado"
    assert "scrcpy --otg" in texto
    assert "Tab, Enter, Tab, Tab, Enter" in texto
    assert "locksettings clear" in texto
    assert resultado["total"] == 5


def test_plano_vazio_fala_de_tela_de_teste_e_frp():
    texto = C.plano("vazio")["resposta"]
    assert "BLOCKED BY FRP LOCK" in texto
    assert "tela de teste" in texto
    assert "TalkBack" in texto


def test_plano_autorizado_aponta_o_espelhamento(ligado):
    _fingir_ferramentas(ligado)
    resultado = C.plano("auto", rodar=lambda _a: (0, "List of devices attached\nR58M\tdevice\n", ""))
    assert resultado["situacao"] == "autorizado"
    assert "scrcpy" in resultado["resposta"]
    assert "celular.puxar" in resultado["resposta"]


def test_plano_recovery_resgata_arquivos():
    texto = C.plano("recovery")["resposta"]
    assert "adb pull /sdcard" in texto


def test_plano_recusa_estado_inventado():
    with pytest.raises(C.CelularError):
        C.plano("ligado-no-wifi")


def test_plano_termina_lembrando_o_limite():
    texto = C.plano("vazio")["resposta"]
    assert "Permitir depuração USB" in texto


# --- espelhar ----------------------------------------------------------------

def test_espelhar_sem_permissao_recusa(raiz, monkeypatch):
    monkeypatch.delenv(C.AMBIENTE, raising=False)
    with pytest.raises(C.CelularError):
        C.espelhar(abrir=lambda _a: None)


def test_espelhar_sem_scrcpy_recusa(ligado):
    with pytest.raises(C.CelularError) as erro:
        C.espelhar(abrir=lambda _a: None)
    assert "celular.preparar" in str(erro.value)


def test_espelhar_monta_o_comando(ligado):
    """0.99.15 — o padrão NÃO apaga a tela do dono.

    Antes este teste exigia `--turn-screen-off` no comando. O dono viu o
    resultado: "abriu mas apagou a tela do nada", e ao desbloquear a janela
    fechou (tela apagada derruba a sessão sem fio). O teste cobrava o defeito.
    """
    _fingir_ferramentas(ligado)
    abertos = []
    resultado = C.espelhar(abrir=lambda argumentos: abertos.append(argumentos))
    assert abertos and abertos[0][0].endswith("scrcpy.exe")
    assert "--turn-screen-off" not in abertos[0]
    assert resultado["aberto"] is True
    assert "--turn-screen-off" not in resultado["comando"]


def test_espelhar_com_gravacao(ligado):
    _fingir_ferramentas(ligado)
    resultado = C.espelhar(gravar=True, desligar_painel=False, abrir=lambda _a: None)
    assert "--record" in resultado["comando"]
    assert "--turn-screen-off" not in resultado["comando"]


# --- puxar -------------------------------------------------------------------

def test_puxar_sem_permissao_recusa(raiz, monkeypatch):
    monkeypatch.delenv(C.AMBIENTE, raising=False)
    with pytest.raises(C.CelularError):
        C.puxar(rodar=lambda _a: (0, "", ""))


def test_puxar_recusa_data_e_fora_da_lista(ligado):
    _fingir_ferramentas(ligado)
    for proibida in ("data", "/data", "system", "../"):
        with pytest.raises(C.CelularError):
            C.pastas_para_puxar([proibida])


def test_puxar_usa_pastas_padrao(ligado, tmp_path):
    _fingir_ferramentas(ligado)
    comandos = []

    def rodar(argumentos):
        comandos.append(argumentos)
        return 0, "1 file pulled", ""

    resultado = C.puxar(rodar=rodar)
    assert resultado["total"] == 5
    assert resultado["ok"] == 5
    assert [c[2] for c in comandos] == [
        "/sdcard/DCIM",
        "/sdcard/Pictures",
        "/sdcard/Download",
        "/sdcard/Documents",
        "/sdcard/WhatsApp",
    ]
    assert all(Path(c[3]).is_dir() for c in comandos)


def test_puxar_respeita_apelido_de_pasta(ligado):
    _fingir_ferramentas(ligado)
    assert C.pastas_para_puxar(["camera", "fotos do zap".replace("fotos do zap", "whatsapp")]) == [
        "DCIM/Camera",
        "WhatsApp",
    ]


def test_puxar_recusa_destino_fora_da_raiz(ligado):
    _fingir_ferramentas(ligado)
    with pytest.raises(C.CelularError):
        C.puxar(["DCIM"], "/etc/jarvis", rodar=lambda _a: (0, "", ""))


def test_puxar_marca_o_que_falhou(ligado):
    _fingir_ferramentas(ligado)

    def rodar(argumentos):
        if argumentos[2].endswith("WhatsApp"):
            return 1, "", "adb: error: failed to stat remote object"
        return 0, "ok", ""

    resultado = C.puxar(["DCIM", "WhatsApp"], rodar=rodar)
    assert resultado["ok"] == 1
    assert resultado["itens"][1]["ok"] is False
    assert "failed" in resultado["itens"][1]["saida"]


# --- preparar ----------------------------------------------------------------

def test_extrair_recusa_zip_slip(tmp_path):
    zipe = tmp_path / "mal.zip"
    with zipfile.ZipFile(zipe, "w") as pacote:
        pacote.writestr("../../fora.txt", "x")
    with pytest.raises(C.CelularError):
        C._extrair(zipe, tmp_path / "destino")


def test_url_do_scrcpy_escolhe_o_zip_do_windows():
    def abrir(_url):
        return {
            "tag_name": "v3.3.1",
            "assets": [
                {"name": "scrcpy-linux-v3.3.1.tar.gz", "browser_download_url": "https://x/linux"},
                {"name": "scrcpy-win64-v3.3.1.zip", "browser_download_url": "https://x/win"},
            ],
        }

    escolhido = C.url_do_scrcpy(abrir=abrir)
    assert escolhido["url"] == "https://x/win"
    assert escolhido["versao"] == "v3.3.1"


def test_url_do_scrcpy_sem_asset_explica():
    with pytest.raises(C.CelularError) as erro:
        C.url_do_scrcpy(abrir=lambda _u: {"tag_name": "v1", "assets": []})
    assert "sistema.baixar" in str(erro.value)


def test_preparar_baixa_extrai_e_nao_executa(ligado, tmp_path):
    def fabricar_zip(destino: Path, membro: str) -> Path:
        caminho = destino / f"{membro}.zip"
        destino.mkdir(parents=True, exist_ok=True)
        with zipfile.ZipFile(caminho, "w") as pacote:
            pacote.writestr(f"{membro}/binario.exe", "x")
            pacote.writestr(f"{membro}/LEIA.txt", "ok")
        return caminho

    zips = tmp_path / "quarentena"
    zips.mkdir()
    baixados = {"n": 0}

    def baixar(url, autorizacao=""):
        baixados["n"] += 1
        nome = "platform-tools" if "google" in url else "scrcpy"
        caminho = fabricar_zip(zips, nome)
        return {"arquivo": str(caminho), "sha256": "abc", "bytes": 10}

    resultado = C.preparar(
        baixar=baixar,
        resolver_scrcpy=lambda: {"url": "https://github/scrcpy.zip", "versao": "v9"},
    )
    assert baixados["n"] == 2
    assert (ligado / "ferramentas" / "platform-tools" / "LEIA.txt").is_file()
    assert (ligado / "ferramentas" / "scrcpy" / "LEIA.txt").is_file()
    assert resultado["baixados"][0]["sha256"] == "abc"
    assert resultado["baixados"][0]["extraido"] > 0


def test_preparar_sem_download_recusa(ligado):
    def baixar(url, autorizacao=""):
        return {"arquivo": str(ligado / "nao-existe.zip")}

    with pytest.raises(C.CelularError):
        C.preparar(baixar=baixar, resolver_scrcpy=lambda: {"url": "https://x/y.zip"})


# --- registro ----------------------------------------------------------------

def test_registro_tem_as_cinco_skills():
    from server.skill_registry import build_registry

    registro = build_registry(Path("/tmp/nao-usado") / "files")
    ids = {item["id"] for item in registro.list()}
    assert {"celular.status", "celular.plano", "celular.espelhar", "celular.puxar", "celular.preparar"} <= ids


def test_skill_de_plano_responde_pelo_registro():
    import asyncio

    from server.skill_registry import build_registry

    registro = build_registry(Path("/tmp/nao-usado") / "files")
    resultado = asyncio.run(registro.execute("celular.plano", {"estado": "vazio"}))
    assert resultado["situacao"] == "vazio"
    assert "BLOCKED BY FRP LOCK" in resultado["resposta"]


# --- banner e avisos ---------------------------------------------------------

def test_banner_mostra_o_estado_do_celular(capsys, tmp_path, monkeypatch):
    """O banner precisa dizer se a camada do celular está ligada."""
    from fastapi.testclient import TestClient

    from server.app import create_app
    from server.skill_registry import build_registry

    monkeypatch.setenv("JARVIS_DADOS", str(tmp_path))
    monkeypatch.setenv("JARVIS_HOST_CELULAR", "1")
    monkeypatch.setenv("JARVIS_HOST_PC", "0")
    aplicacao = create_app(registry=build_registry(tmp_path / "files"))
    with TestClient(aplicacao):
        pass
    saida = capsys.readouterr().out
    assert "celular=ligado" in saida
    assert "pc=desligado" in saida


def test_nenhum_modulo_tem_escape_invalido():
    """`\\S`, `\\M`, `\\D` em docstring viram SyntaxWarning no Python novo."""
    import warnings
    from pathlib import Path

    raiz = Path(__file__).resolve().parents[2] / "server"
    ruins = []
    for arquivo in sorted(raiz.rglob("*.py")):
        texto = arquivo.read_text(encoding="utf-8")
        try:
            with warnings.catch_warnings():
                warnings.simplefilter("error", SyntaxWarning)
                warnings.simplefilter("error", DeprecationWarning)
                compile(texto, str(arquivo), "exec")
        except (SyntaxWarning, DeprecationWarning) as exc:
            ruins.append(f"{arquivo.name}: {exc}")
    assert ruins == [], "\n".join(ruins)


# --- configurar-celular.py ---------------------------------------------------

def _carregar_configurador():
    """Importa o script da raiz sem depender do nome do módulo."""
    import importlib.util
    from pathlib import Path

    caminho = Path(__file__).resolve().parents[2] / "configurar-celular.py"
    especificacao = importlib.util.spec_from_file_location("configurar_celular", caminho)
    modulo = importlib.util.module_from_spec(especificacao)
    especificacao.loader.exec_module(modulo)
    return modulo


def test_configurador_troca_o_valor_sem_duplicar():
    modulo = _carregar_configurador()
    texto, antes, depois = modulo.ajustar("JARVIS_HOST_REDE=0\nJARVIS_HOST_CELULAR=0\nOUTRA=1\n")
    linhas = texto.splitlines()
    assert "JARVIS_HOST_REDE=1" in linhas
    assert "JARVIS_HOST_CELULAR=1" in linhas
    assert "JARVIS_HOST_REDE=0" not in linhas
    assert linhas.count("JARVIS_HOST_REDE=1") == 1
    assert "OUTRA=1" in linhas
    assert antes["JARVIS_HOST_REDE"] == "JARVIS_HOST_REDE=0"
    assert depois["JARVIS_HOST_CELULAR"] == "JARVIS_HOST_CELULAR=1"


def test_configurador_acrescenta_o_que_falta():
    modulo = _carregar_configurador()
    texto, antes, _ = modulo.ajustar("OUTRA=1\n")
    assert "OUTRA=1" in texto
    assert "JARVIS_HOST_REDE=1" in texto
    assert "JARVIS_HOST_CELULAR=1" in texto
    assert antes["JARVIS_HOST_REDE"] == "(não existia)"


def test_configurador_ignora_comentario_com_a_chave():
    modulo = _carregar_configurador()
    texto, _, _ = modulo.ajustar("# JARVIS_HOST_REDE=0\n")
    linhas = [l for l in texto.splitlines() if l.startswith("JARVIS_HOST_REDE")]
    assert linhas == ["JARVIS_HOST_REDE=1"]
    assert "# JARVIS_HOST_REDE=0" in texto


def test_configurador_e_idempotente():
    modulo = _carregar_configurador()
    primeira, _, _ = modulo.ajustar("JARVIS_HOST_REDE=0\n")
    segunda, _, _ = modulo.ajustar(primeira)
    assert primeira == segunda


def test_configurador_grava_crlf_sem_bom(tmp_path):
    modulo = _carregar_configurador()
    alvo = tmp_path / ".env"
    modulo._gravar(alvo, "A=1\nB=2\n")
    dados = alvo.read_bytes()
    assert not dados.startswith(b"\xef\xbb\xbf")
    assert dados.count(b"\n") == dados.count(b"\r\n") == 2


def test_configurador_le_arquivo_com_bom(tmp_path):
    modulo = _carregar_configurador()
    alvo = tmp_path / ".env"
    alvo.write_bytes(b"\xef\xbb\xbfJARVIS_HOST_REDE=0\r\n")
    texto = modulo._ler(alvo)
    assert texto.startswith("JARVIS_HOST_REDE=0")
    _, antes, _ = modulo.ajustar(texto)
    assert antes["JARVIS_HOST_REDE"] == "JARVIS_HOST_REDE=0"


# --- layout real dos zips (scrcpy vem com a versão no nome) ------------------

def test_acha_scrcpy_em_pasta_com_versao_no_nome(raiz):
    """O zip oficial extrai em `scrcpy-win64-v3.3.1/`; a busca tem de achar."""
    versionada = raiz / "ferramentas" / "scrcpy-win64-v3.3.1"
    versionada.mkdir(parents=True)
    (versionada / "scrcpy.exe").write_bytes(b"x")
    encontrado = C._achar(C.SCRCPY_NOMES)
    assert encontrado is not None
    assert encontrado.name == "scrcpy.exe"
    assert C.ferramentas()["scrcpy"] != ""


def test_achar_prefere_a_pasta_com_versao_a_canonica(raiz):
    """0.99.24 — inverteu de propósito: a versão decide, não o nome da pasta.

    Antes esta mesma situação devolvia `scrcpy/` só por ser o caminho canônico.
    Com o dono no Android 16 isso significava rodar a 3.3.1 para sempre, mesmo
    depois de a 5.0.1 estar no disco.
    """
    canonica = raiz / "ferramentas" / "scrcpy"
    canonica.mkdir(parents=True)
    (canonica / "scrcpy.exe").write_bytes(b"x")
    versao = raiz / "ferramentas" / "scrcpy-win64-v9"
    versao.mkdir()
    (versao / "scrcpy.exe").write_bytes(b"x")
    assert C._achar(C.SCRCPY_NOMES).parent.name == "scrcpy-win64-v9"


def test_normalizar_nao_renomeia_pasta_que_ja_tem_versao(raiz):
    """0.99.25 — inverteu de propósito: o nome com versão **é a medida**.

    0.99.24 renomeava `scrcpy-win64-v3.3.1/` para `scrcpy/`. A informação da
    versão sumia do caminho e a única medida passava a ser executar
    `--version`; quando ele não respondia, a janela abria preta. Renomear foi
    o que criou o problema — agora a pasta fica onde está, com os arquivos dela.
    """
    versionada = raiz / "ferramentas" / "scrcpy-win64-v3.3.1"
    versionada.mkdir(parents=True)
    (versionada / "scrcpy.exe").write_bytes(b"x")
    (versionada / "aviso.txt").write_text("junto", encoding="utf-8")
    pasta = C.normalizar("scrcpy", C.SCRCPY_NOMES)
    assert pasta == versionada
    assert (pasta / "scrcpy.exe").is_file()
    assert (pasta / "aviso.txt").is_file()
    assert not (raiz / "ferramentas" / "scrcpy").exists()


def test_normalizar_nao_mexe_quando_ja_esta_certo(raiz):
    canonica = raiz / "ferramentas" / "platform-tools"
    canonica.mkdir(parents=True)
    (canonica / "adb.exe").write_bytes(b"x")
    assert C.normalizar("platform-tools", C.ADB_NOMES) == canonica
    assert (canonica / "adb.exe").is_file()


def test_preparar_deixa_o_layout_que_as_skills_enxergam(ligado):
    """Depois do preparo, `ferramentas()` tem de dizer completo."""
    def fabricar(destino: Path, pasta: str, nome_exe: str) -> Path:
        caminho = destino / f"{pasta}.zip"
        destino.mkdir(parents=True, exist_ok=True)
        with zipfile.ZipFile(caminho, "w") as pacote:
            pacote.writestr(f"{pasta}/{nome_exe}", "x")
        return caminho

    quarentena = ligado / "quarentena"
    quarentena.mkdir()

    def baixar(url, autorizacao=""):
        if "google" in url:
            caminho = fabricar(quarentena, "platform-tools", "adb.exe")
        else:
            caminho = fabricar(quarentena, "scrcpy-win64-v3.3.1", "scrcpy.exe")
        return {"arquivo": str(caminho), "sha256": "abc", "bytes": 10}

    resultado = C.preparar(baixar=baixar, resolver_scrcpy=lambda: {"url": "https://g/scrcpy.zip"})
    assert resultado["ferramentas"]["completo"] is True, resultado["ferramentas"]
    assert resultado["ferramentas"]["adb"].endswith("adb.exe")
    assert resultado["ferramentas"]["scrcpy"].endswith("scrcpy.exe")
    assert "Nada foi executado" in resultado["resposta"]


def test_configurador_liga_o_modo_dono():
    modulo = _carregar_configurador()
    texto, _, depois = modulo.ajustar("")
    assert "JARVIS_HOST_CONFIAR_LOCAL=1" in texto
    assert depois["JARVIS_HOST_CONFIAR_LOCAL"] == "JARVIS_HOST_CONFIAR_LOCAL=1"


# --- o caminho exato do bug de 0.75.0 ---------------------------------------

def test_preparar_com_token_acentuado_recusa_com_explicacao(ligado, monkeypatch):
    """`hmac.compare_digest` levanta TypeError com acento; aqui vira mensagem."""
    from server import sistema

    monkeypatch.setattr(sistema, "token_host", lambda: "abc123XYZ_ok-token")
    monkeypatch.delenv("JARVIS_HOST_CONFIAR_LOCAL", raising=False)
    with pytest.raises(sistema.SistemaError) as erro:
        sistema.baixar(url="https://example.com/x.zip", autorizacao="não, pode")
    texto = str(erro.value)
    assert "compar" not in texto.lower()
    assert "não é um token" in texto


def test_preparar_sem_token_explica_que_nao_veio_da_maquina(ligado, monkeypatch):
    from server import sistema

    monkeypatch.setattr(sistema, "token_host", lambda: "abc123XYZ_ok-token")
    monkeypatch.delenv("JARVIS_HOST_CONFIAR_LOCAL", raising=False)
    monkeypatch.delenv("JARVIS_HOST_EXIGIR_TOKEN_LOCAL", raising=False)
    with pytest.raises(sistema.SistemaError) as erro:
        sistema.baixar(url="https://example.com/x.zip", autorizacao="")
    assert "não veio da própria máquina" in str(erro.value)


def test_preparar_sem_token_com_trava_local_explica_a_trava(ligado, monkeypatch):
    from server import sistema

    monkeypatch.setattr(sistema, "token_host", lambda: "abc123XYZ_ok-token")
    monkeypatch.delenv("JARVIS_HOST_CONFIAR_LOCAL", raising=False)
    monkeypatch.setenv("JARVIS_HOST_EXIGIR_TOKEN_LOCAL", "1")
    with pytest.raises(sistema.SistemaError) as erro:
        sistema.baixar(url="https://example.com/x.zip", autorizacao="")
    assert "JARVIS_HOST_EXIGIR_TOKEN_LOCAL" in str(erro.value)


def test_agente_nao_tira_token_da_frase():
    from server import agente_local

    schema = {
        "properties": {
            "autorizacao": {"type": "string"},
            "arquivo": {"type": "string"},
        },
        "required": [],
    }
    valores, _ = agente_local.extrair_parametros("sim, pode", schema)
    assert "autorizacao" not in valores

    explicitos = agente_local.parametros_explicitos("autorizacao=sim pode", schema)
    assert "autorizacao" not in explicitos


def test_atualizar_bat_avisa_para_fechar_a_api_antes():
    raiz = Path(__file__).resolve().parents[2]
    texto = (raiz / "atualizar.bat").read_text(encoding="utf-8", errors="replace")
    # o aviso tem de vir ANTES do robocopy, senao copia com arquivo em uso
    aviso = texto.index("feche a janela da API")
    copia = texto.index("robocopy")
    assert aviso < copia
    assert "Ctrl+C" not in texto


def test_nenhum_texto_de_atalho_manda_digitar_ctrl_c():
    """Quem usa o JARVIS fecha a janela; Ctrl+C digitado no prompt nao existe."""
    raiz = Path(__file__).resolve().parents[2]
    alvos = ["configurar-celular.py", "iniciar.py", "mover-dados.py", "atualizar.bat"]
    for nome in alvos:
        texto = (raiz / nome).read_text(encoding="utf-8", errors="replace")
        assert "Ctrl+C" not in texto, nome


# --- contrato com o sistema.baixar de verdade --------------------------------

class _Resposta:
    """Imita o que `urllib` devolve: contexto, read em blocos e headers."""

    def __init__(self, conteudo: bytes) -> None:
        self._conteudo = conteudo
        self._posicao = 0
        self.headers = {"content-type": "application/zip"}

    def __enter__(self):
        return self

    def __exit__(self, *_):
        return False

    def read(self, tamanho: int = -1) -> bytes:
        if tamanho < 0:
            tamanho = len(self._conteudo) - self._posicao
        bloco = self._conteudo[self._posicao : self._posicao + tamanho]
        self._posicao += len(bloco)
        return bloco


def _zip_em_memoria(pasta: str, executavel: str) -> bytes:
    import io

    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as pacote:
        pacote.writestr(f"{pasta}/{executavel}", "x")
        pacote.writestr(f"{pasta}/LEIA.txt", "ok")
    return buffer.getvalue()


def test_sistema_baixar_guarda_o_arquivo_em_download(ligado, monkeypatch):
    """O contrato que o bug da 0.74.0 quebrou: o caminho mora em `download`."""
    from server import sistema

    monkeypatch.setattr(sistema, "_exigir_rede", lambda *_a, **_k: None)
    monkeypatch.setattr(sistema, "_url_segura", lambda url: url)
    monkeypatch.setattr(sistema, "_auditar", lambda *_a, **_k: None)
    monkeypatch.setattr(
        sistema, "urlopen", lambda *_a, **_k: _Resposta(_zip_em_memoria("platform-tools", "adb.exe"))
    )
    resultado = sistema.baixar(url="https://dl.google.com/android/repository/platform-tools.zip")
    assert "arquivo" not in resultado  # é envelope, não o bônus
    assert resultado["download"]["arquivo"].endswith(".zip")
    assert Path(resultado["download"]["arquivo"]).is_file()


def test_preparar_com_o_sistema_baixar_de_verdade(ligado, monkeypatch):
    """O teste que faltava: preparar lendo o retorno real de `sistema.baixar`."""
    from server import sistema

    zips = {
        "platform-tools": _zip_em_memoria("platform-tools", "adb.exe"),
        "scrcpy": _zip_em_memoria("scrcpy-win64-v3", "scrcpy.exe"),
    }

    def urlopen(pedido, timeout=None):
        url = getattr(pedido, "full_url", str(pedido))
        return _Resposta(zips["scrcpy"] if "github" in url else zips["platform-tools"])

    monkeypatch.setattr(sistema, "_exigir_rede", lambda *_a, **_k: None)
    monkeypatch.setattr(sistema, "_url_segura", lambda url: url)
    monkeypatch.setattr(sistema, "_auditar", lambda *_a, **_k: None)
    monkeypatch.setattr(sistema, "urlopen", urlopen)

    resultado = C.preparar(
        resolver_scrcpy=lambda: {"url": "https://github.com/x/scrcpy-win64-v3.zip", "versao": "v3"},
    )
    ferramentas = resultado["ferramentas"]
    assert ferramentas["completo"] is True, resultado
    assert Path(ferramentas["adb"]).is_file()
    assert Path(ferramentas["scrcpy"]).is_file()
    assert len(resultado["baixados"]) == 2
    assert all(item["sha256"] for item in resultado["baixados"])


def test_mensagem_de_download_sem_arquivo_diz_o_caminho(ligado, tmp_path):
    sumido = tmp_path / "nao-existe" / "platform-tools.zip"

    def baixar(url, autorizacao=""):
        return {"download": {"arquivo": str(sumido)}}

    with pytest.raises(C.CelularError) as erro:
        C.preparar(baixar=baixar, resolver_scrcpy=lambda: {"url": "https://x/y.zip"})
    assert str(sumido) in str(erro.value)
    assert "host-downloads" in str(erro.value)


def test_preparar_apaga_o_zip_depois_de_extrair(ligado):
    """90 MB no pendrive não podem ficar de enfeite na quarentena."""
    zips = ligado / "quarentena"
    zips.mkdir(parents=True, exist_ok=True)
    criados: list[Path] = []

    def baixar(url, autorizacao=""):
        pasta, exe = ("platform-tools", "adb.exe") if "google" in url else ("scrcpy-win64-v9", "scrcpy.exe")
        caminho = zips / f"{pasta}.zip"
        with zipfile.ZipFile(caminho, "w") as pacote:
            pacote.writestr(f"{pasta}/{exe}", "x")
        criados.append(caminho)
        return {"download": {"arquivo": str(caminho), "sha256": "abc", "bytes": 10}}

    C.preparar(baixar=baixar, resolver_scrcpy=lambda: {"url": "https://github/scrcpy.zip"})
    assert criados and all(not caminho.exists() for caminho in criados)


# --- sonda do Windows: cabo/driver/depuração, três respostas diferentes ------

def test_sonda_recusa_fora_do_windows():
    resultado = C.windows_ve()
    assert resultado["consulta"] is False
    assert "Windows" in resultado["motivo"]


def test_sonda_le_o_que_o_powershell_devolveu(monkeypatch):
    monkeypatch.setattr(C.os, "name", "nt")
    monkeypatch.setattr(C.sys, "platform", "win32")

    def rodar(argumentos):
        assert argumentos[0] == "powershell"
        return 0, (
            "OK\tUSB\tSAMSUNG Mobile USB Composite Device\tUSB\\VID_04E8&PID_6860\\R58M1\tSamsung Electronics Co., Ltd.\n"
            "Error\tUSB\tSAMSUNG Mobile USB Composite Device\tUSB\\VID_04E8&PID_6861\\R58M2\tSamsung Electronics Co., Ltd.\n"
            "OK\tUSB\tSAMSUNG Mobile USB Composite Device\tUSB\\VID_04E8&PID_6860\\R58M1\tSamsung Electronics Co., Ltd.\n"
        ), ""

    resultado = C.windows_ve(rodar=rodar)
    assert resultado["consulta"] is True
    assert resultado["visivel"] is True
    assert resultado["com_problema"] is True
    assert len(resultado["dispositivos"]) == 2  # linha repetida não conta
    assert resultado["telefones"][0]["vid"] == "04e8"
    assert "driver" in resultado["resumo"].lower()


def test_sonda_sem_aparelho_nao_inventa_driver(monkeypatch):
    monkeypatch.setattr(C.os, "name", "nt")
    monkeypatch.setattr(C.sys, "platform", "win32")
    resultado = C.windows_ve(rodar=lambda argumentos: (0, "", ""))
    assert resultado["consulta"] is True
    assert resultado["dispositivos"] == []
    assert resultado["telefones"] == []
    assert resultado["visivel"] is False
    assert resultado["com_problema"] is False
    assert resultado["resumo"] == "O Windows não vê nenhum aparelho na USB."


def _sonda(telefones=(), genericos=(), problema=False, desconhecidos=(), comparacao=None):
    sonda = {
        "consulta": True,
        "dispositivos": [*telefones, *genericos, *desconhecidos],
        "telefones": list(telefones),
        "genericos": list(genericos),
        "desconhecidos": list(desconhecidos),
        "visivel": bool(telefones),
        "com_problema": problema,
    }
    if comparacao is not None:
        sonda["comparacao"] = comparacao
    return sonda


def test_plano_vazio_muda_o_primeiro_passo_quando_a_sonda_responde():
    visivel = _sonda([{"status": "OK", "classe": "USB", "nome": "SAMSUNG Mobile", "vid": "04e8"}])
    driver = _sonda([{"status": "Error", "classe": "USB", "nome": "SAMSUNG Mobile", "vid": "04e8"}], problema=True)
    nada = _sonda()

    assert "cabo e porta estão bons" in C._plano_vazio(visivel)[0]["titulo"].lower()
    assert "driver" in C._plano_vazio(driver)[0]["titulo"].lower()
    assert "nada aparece" in C._plano_vazio(nada)[0]["titulo"].lower()
    # o passo "abra o Gerenciador de Dispositivos" sai quando a sonda já respondeu
    assert all("Gerenciador" not in passo["titulo"] for passo in C._plano_vazio(visivel))
    # e continua lá quando não há sonda
    assert any("Windows vê" in passo["titulo"] for passo in C._plano_vazio())


def test_status_sonda_o_windows_so_quando_o_adb_nao_ve_nada(ligado, monkeypatch):
    from pathlib import Path as _Path

    adb = ligado / "adb.exe"
    adb.write_text("x", encoding="utf-8")
    monkeypatch.setattr(C, "ferramentas", lambda: {"adb": str(adb), "scrcpy": "x", "completo": True})
    monkeypatch.setenv("JARVIS_HOST_CELULAR", "1")
    monkeypatch.setattr(C, "windows_ve", lambda rodar=None: {"consulta": True, "visivel": True, "com_problema": False, "dispositivos": []})

    vazio = C.estado(rodar=lambda argumentos: (0, "List of devices attached\n\n", ""))
    assert vazio["situacao"] == "vazio"
    assert vazio["windows"]["visivel"] is True

    cheio = C.estado(
        rodar=lambda argumentos: (0, "List of devices attached\nABC123\tdevice product:on7xelte\n", "")
    )
    assert cheio["situacao"] == "autorizado"
    assert "windows" not in cheio  # não pergunta o que não precisa


def test_status_derruba_adb_de_outra_versao_e_tenta_de_novo(ligado, monkeypatch):
    adb = ligado / "adb.exe"
    adb.write_text("x", encoding="utf-8")
    monkeypatch.setattr(C, "ferramentas", lambda: {"adb": str(adb), "scrcpy": "x", "completo": True})
    monkeypatch.setenv("JARVIS_HOST_CELULAR", "1")
    monkeypatch.setattr(C, "windows_ve", lambda rodar=None: {"consulta": False, "dispositivos": []})
    chamadas: list[list[str]] = []

    def rodar(argumentos):
        chamadas.append(argumentos)
        if argumentos[1] == "kill-server":
            return 0, "", ""
        if len(chamadas) == 1:
            return 1, "", "adb server version (40) doesn't match this client (41); killing..."
        return 0, "List of devices attached\nXYZ9000\tdevice product:on7xelte\n", ""

    resultado = C.estado(rodar=rodar)
    assert resultado["situacao"] == "autorizado"
    assert chamadas[1][1] == "kill-server"


# --- celular.status mede o aparelho (0.60.8) ---------------------------------

def _status_handler_com(monkeypatch, medido):
    from server import skill_registry

    monkeypatch.setattr(skill_registry.celular, "estado", lambda **_k: medido)
    registro = skill_registry.build_registry(Path("/tmp/status-files") / "files")
    import asyncio

    return asyncio.run(registro.execute("celular.status", {}, False))


def test_status_conectado_e_autorizado_diz_o_proximo_passo(monkeypatch):
    resultado = _status_handler_com(
        monkeypatch,
        {
            "ferramentas": {"completo": True, "adb": "C:\\J\\adb.exe", "scrcpy": "C:\\J\\scrcpy.exe"},
            "executado": True,
            "codigo": 0,
            "aparelhos": [{"serial": "R58M12ABC", "estado": "device", "model": "SM-G610M"}],
            "situacao": "autorizado",
        },
    )
    assert resultado["situacao"] == "autorizado"
    assert "R58M12ABC" in resultado["resposta"]
    assert "celular.espelhar" in resultado["proximo_passo"]


def test_status_com_tudo_pronto_mas_sem_cabo_nao_diz_tudo_pronto(monkeypatch):
    """O bug da 0.74.0: respondia "Tudo pronto" com o celular desligado na gaveta."""
    resultado = _status_handler_com(
        monkeypatch,
        {
            "ferramentas": {"completo": True, "adb": "a", "scrcpy": "s"},
            "executado": True,
            "codigo": 0,
            "aparelhos": [],
            "situacao": "vazio",
            "windows": {"consulta": True, "visivel": False, "com_problema": False, "dispositivos": [], "resumo": "O Windows não vê nenhum aparelho na USB."},
        },
    )
    assert resultado["situacao"] == "vazio"
    assert "tudo pronto" not in resultado["resposta"].lower()
    assert "cabo" in resultado["proximo_passo"].lower()


def test_status_sem_cabo_mas_com_windows_cego_manda_trocar_cabo(monkeypatch):
    resultado = C.resumo(
        {
            "ferramentas": {"completo": True, "adb": "a", "scrcpy": "s"},
            "executado": True,
            "codigo": 0,
            "aparelhos": [],
            "situacao": "vazio",
            "windows": _sonda(),
        }
    )
    assert "Windows também não vê" in resultado["titulo"]
    assert "cabo" in resultado["proximo_passo"]


def test_status_com_usb_generico_nao_culpa_a_depuracao():
    """O bug da 0.74.0: webcam com nome de driver generico virava "o celular"."""
    generico = {"status": "OK", "classe": "USB", "nome": "USB Composite Device", "vid": "", "fabricante": "(Generic USB Hub)"}
    resultado = C.resumo(
        {
            "ferramentas": {"completo": True, "adb": "a", "scrcpy": "s"},
            "executado": True,
            "codigo": 0,
            "aparelhos": [],
            "situacao": "vazio",
            "windows": _sonda(genericos=[generico]),
        }
    )
    assert "não é o celular" in resultado["titulo"]
    assert "nenhum é o celular" in resultado["proximo_passo"]
    assert "eu comparo" in resultado["proximo_passo"]  # 0.75.0: sem pedir anotação
    assert "VID" not in resultado["titulo"]


def test_status_com_samsung_de_verdade_manda_ligar_depuracao():
    samsung = {"status": "OK", "classe": "USB", "nome": "SAMSUNG Mobile USB Composite Device", "vid": "04e8"}
    resultado = C.resumo(
        {
            "ferramentas": {"completo": True, "adb": "a", "scrcpy": "s"},
            "executado": True,
            "codigo": 0,
            "aparelhos": [],
            "situacao": "vazio",
            "windows": _sonda([samsung]),
        }
    )
    assert "Depuração USB" in resultado["titulo"]
    assert "04E8" in resultado["resposta"]


def test_vid_da_samsung_desempatou_nome_generico():
    """VID vem do hardware: nao depende do driver instalado."""
    assert C.e_aparelho({"nome": "USB Composite Device", "vid": "04e8"}) is True
    assert C.e_aparelho({"nome": "USB Composite Device", "vid": "1bcf"}) is False
    assert C.e_aparelho({"nome": "USB Composite Device", "vid": "", "fabricante": "Samsung Electronics"}) is True
    assert C.e_aparelho({"nome": "MTP", "vid": ""}) is True
    assert C.e_aparelho({"nome": "USB Composite Device", "vid": ""}) is False


def test_status_sem_cabo_com_driver_ruim_manda_instalar_driver(monkeypatch):
    resultado = C.resumo(
        {
            "ferramentas": {"completo": True, "adb": "a", "scrcpy": "s"},
            "executado": True,
            "codigo": 0,
            "aparelhos": [],
            "situacao": "vazio",
            "windows": _sonda([{"status": "Error", "classe": "USB", "nome": "SAMSUNG Mobile", "vid": "04e8"}], problema=True),
        }
    )
    assert "driver" in resultado["titulo"].lower()
    assert "Samsung USB Driver" in resultado["proximo_passo"]


def test_status_sem_cabo_mas_windows_vendo_manda_ligar_depuracao():
    resultado = C.resumo(
        {
            "ferramentas": {"completo": True, "adb": "a", "scrcpy": "s"},
            "executado": True,
            "codigo": 0,
            "aparelhos": [],
            "situacao": "vazio",
            "windows": _sonda([{"status": "OK", "classe": "USB", "nome": "SAMSUNG Mobile", "vid": "04e8"}]),
        }
    )
    assert "Depuração USB" in resultado["titulo"]
    assert "celular.plano" in resultado["proximo_passo"]


def test_status_nao_autorizado_explica_o_toque():
    resultado = C.resumo(
        {
            "ferramentas": {"completo": True, "adb": "a", "scrcpy": "s"},
            "executado": True,
            "codigo": 0,
            "aparelhos": [{"serial": "ABC", "estado": "unauthorized"}],
            "situacao": "nao-autorizado",
        }
    )
    assert "não autorizado" in resultado["resposta"]
    assert "Permitir" in resultado["proximo_passo"]


def test_status_quando_o_adb_falha_nao_culpa_a_trava():
    resultado = C.resumo(
        {
            "ferramentas": {"completo": True, "adb": "a", "scrcpy": "s"},
            "executado": True,
            "codigo": 1,
            "motivo": "adb server version (40) doesn't match this client",
            "aparelhos": [],
        }
    )
    assert resultado["situacao"] == "erro-adb"
    assert "adb" in resultado["titulo"].lower()
    assert "JARVIS_HOST_CELULAR" not in resultado["resposta"]


def test_samsung_com_nome_generico_e_driver_faltando():
    """VID 04E8 + nome genérico = Samsung reconhecida sem o driver dela."""
    generico = {"status": "OK", "classe": "USB", "nome": "USB Composite Device", "vid": "04e8"}
    completo = {"status": "OK", "classe": "USB", "nome": "SAMSUNG Mobile USB Composite Device", "vid": "04e8"}
    assert C.sem_driver_samsung([generico]) is True
    assert C.sem_driver_samsung([completo]) is False
    assert C.sem_driver_samsung([]) is False
    assert C.sem_driver_samsung([{"nome": "USB Composite Device", "vid": "1bcf"}]) is False

    resultado = C.resumo(
        {
            "ferramentas": {"completo": True, "adb": "a", "scrcpy": "s"},
            "executado": True,
            "codigo": 0,
            "aparelhos": [],
            "situacao": "vazio",
            "windows": _sonda([generico]),
        }
    )
    assert "driver" in resultado["titulo"].lower()
    assert "Samsung USB Driver" in resultado["proximo_passo"]
    assert "VID_04E8" in resultado["proximo_passo"]
    assert C._plano_vazio(_sonda([generico]))[0]["titulo"].startswith("1. Reconhecido")


def test_lista_da_usb_marca_quem_e_celular():
    sonda = _sonda(
        [{"status": "OK", "classe": "USB", "nome": "SAMSUNG Mobile", "vid": "04e8"}],
        [{"status": "OK", "classe": "USB", "nome": "USB Composite Device", "vid": ""}],
    )
    texto = C._linhas_da_usb(sonda)
    linhas = texto.splitlines()
    assert "celular" in linhas[0]
    assert "não é Samsung" in linhas[1]
    assert "VID_04E8" in linhas[0]


def test_status_mostra_a_lista_com_vid_no_chat(monkeypatch):
    from server import skill_registry

    sonda = _sonda([{"status": "OK", "classe": "USB", "nome": "SAMSUNG Mobile", "vid": "04e8"}])
    medido = {
        "ferramentas": {"completo": True, "adb": "a", "scrcpy": "s"},
        "executado": True,
        "codigo": 0,
        "aparelhos": [],
        "situacao": "vazio",
        "windows": sonda,
    }
    monkeypatch.setattr(skill_registry.celular, "estado", lambda **_k: medido)
    import asyncio

    resultado = asyncio.run(skill_registry.build_registry(Path("/tmp/vid") / "files").execute("celular.status", {}, False))
    assert "VID_04E8" in resultado["resposta"]
    assert "celular" in resultado["resposta"]


# --- 0.75.0: a porta viu algo / a lista não mudou ---------------------------

DESCONHECIDO = {
    "status": "Error",
    "classe": "USB",
    "nome": "Dispositivo USB desconhecido (Falha na solicitação do descritor)",
    "instance": "USB\\VID_0000&PID_0000\\5&2A0F",
    "vid": "0000",
    "fabricante": "(Standard USB Host Controller)",
    "problema": "CM_PROB_FAILED_START",
}


def test_limpar_sonda_le_o_codigo_do_problema():
    itens = C._limpar_sonda(
        ["Error\tUSB\tDispositivo USB desconhecido\tUSB\\VID_0000&PID_0000\\1\t(Generic)\tCM_PROB_FAILED_START",
         "OK\tUSB\tUSB Root Hub\tUSB\\ROOT_HUB30\\2\t(Generic)\tCM_PROB_NONE"]
    )
    assert itens[0]["problema"] == "CM_PROB_FAILED_START"
    assert itens[1]["problema"] == ""  # "sem problema" não é problema
    assert itens[0]["vid"] == "0000"


def test_sonda_nao_descarta_a_lista_depois_de_dez_itens():
    """O teto antigo de 10 escondia justamente o que mudou entre duas checagens."""
    linhas = [f"OK\tUSB\tHub {i}\tUSB\\HUB{i}\\1\t(Generic)\tCM_PROB_NONE" for i in range(14)]
    assert len(C._limpar_sonda(linhas)) == 14


def test_identifica_o_dispositivo_que_o_windows_nao_conseguiu_ler():
    assert C.e_desconhecido(DESCONHECIDO) is True
    assert C.e_desconhecido({"nome": "Unknown USB Device (Device Descriptor Request Failed)"}) is True
    assert C.e_desconhecido({"nome": "USB Composite Device"}) is False
    assert C.e_desconhecido({"nome": "USB Root Hub"}) is False


def test_sonda_com_desconhecido_nao_culpa_driver_nem_depuracao(monkeypatch, raiz):
    monkeypatch.setattr(C.os, "name", "nt")
    monkeypatch.setattr(C.sys, "platform", "win32")
    linha = (
        "Error\tUSB\tDispositivo USB desconhecido (Falha na solicitação do descritor)\t"
        "USB\\VID_0000&PID_0000\\5&2A0F\t(Standard)\tCM_PROB_FAILED_START"
    )
    resultado = C.windows_ve(rodar=lambda _argumentos: (0, linha + "\n", ""))

    assert resultado["desconhecidos"] and not resultado["telefones"]
    assert "NÃO conseguiu identificar" in resultado["resumo"]
    assert "cabo só de carga" in resultado["resumo"]


def test_comparacao_guarda_a_primeira_lista(raiz):
    sonda = {"dispositivos": [{"nome": "USB Root Hub", "instance": "USB\\ROOT_HUB\\1", "vid": ""}]}
    comparacao = C.comparar_com_ultima(sonda)

    assert comparacao["primeira"] is True
    assert "Guarda" in comparacao["frase"] or "Guardei" in comparacao["frase"]
    guardado = C._ler_ultima_sonda()
    assert guardado["dispositivos"][0]["nome"] == "USB Root Hub"


def test_comparacao_ve_que_a_lista_nao_mudou(raiz):
    sonda = {"dispositivos": [{"nome": "USB Root Hub", "instance": "USB\\ROOT_HUB\\1", "vid": ""}]}
    C.comparar_com_ultima(sonda)
    segunda = C.comparar_com_ultima(sonda)

    assert segunda["primeira"] is False
    assert segunda["mudou"] is False
    assert "idêntica" in segunda["frase"]
    assert "não viu nada novo" in segunda["frase"]


def test_comparacao_mostra_o_que_entrou_e_o_que_saiu(raiz):
    hub = {"nome": "USB Root Hub", "instance": "USB\\ROOT_HUB\\1", "vid": ""}
    celular = {"nome": "SAMSUNG Mobile USB Composite Device", "instance": "USB\\VID_04E8&PID_6860\\ABC", "vid": "04e8"}
    C.comparar_com_ultima({"dispositivos": [hub]})

    entrou = C.comparar_com_ultima({"dispositivos": [hub, celular]})
    assert entrou["mudou"] is True
    assert entrou["novos"][0]["vid"] == "04e8"
    assert "entrou" in entrou["frase"] and "SAMSUNG" in entrou["frase"]

    saiu = C.comparar_com_ultima({"dispositivos": [hub]})
    assert saiu["mudou"] is True
    assert "saiu" in saiu["frase"]


def test_comparacao_sobrevive_a_arquivo_corrompido(raiz):
    arquivo = C._arquivo_da_sonda()
    arquivo.parent.mkdir(parents=True, exist_ok=True)
    arquivo.write_text("{isto não é json", encoding="utf-8")

    comparacao = C.comparar_com_ultima({"dispositivos": []})
    assert comparacao["primeira"] is True


def test_plano_comeca_pelo_fisico_quando_a_porta_viu_algo_mas_nao_identificou():
    plano = C._plano_vazio(_sonda(desconhecidos=[DESCONHECIDO]))
    primeiro = plano[0]

    assert "não conversou" in primeiro["titulo"]
    assert any("cabo" in comando for comando in primeiro["comandos"])
    assert "Depuração USB não mudam nada" in primeiro["nota"]


def test_plano_diz_que_a_lista_esta_identica_quando_nada_mudou():
    generico = {"status": "OK", "classe": "USB", "nome": "USB Mass Storage Device", "vid": "058f"}
    comparacao = {
        "primeira": False,
        "mudou": False,
        "novos": [],
        "saidos": [],
        "quando": "2026-10-28T21:38:00",
        "frase": "idêntica",
    }
    plano = C._plano_vazio(_sonda(genericos=[generico], comparacao=comparacao))

    assert "idêntica" in plano[0]["titulo"]
    assert "21:38" in plano[0]["titulo"]


def test_status_mostra_a_comparacao_no_chat(ligado, monkeypatch):
    adb = ligado / "adb.exe"
    adb.write_text("x", encoding="utf-8")
    monkeypatch.setattr(C, "ferramentas", lambda: {"adb": str(adb), "scrcpy": "x", "completo": True})
    monkeypatch.setenv("JARVIS_HOST_CELULAR", "1")

    def sonda(rodar=None):
        return {
            "consulta": True,
            "dispositivos": [],
            "telefones": [],
            "genericos": [],
            "desconhecidos": [],
            "visivel": False,
            "com_problema": False,
            "resumo": "O Windows não vê nenhum aparelho na USB.",
        }

    monkeypatch.setattr(C, "windows_ve", sonda)
    medido = C.estado(rodar=lambda _argumentos: (0, "List of devices attached\n\n", ""))
    assert medido["windows"]["comparacao"]["primeira"] is True

    resposta = C.resumo(medido)
    assert "Guarda" in resposta["resposta"] or "Guardei" in resposta["resposta"]


def test_nome_do_desconhecido_nao_gasta_a_linha_com_o_parenteses():
    assert C._descrever(DESCONHECIDO) == "Dispositivo USB desconhecido"


def test_codigo_do_windows_vira_palavra_que_se_entende():
    linha = C._linhas_da_usb({"dispositivos": [DESCONHECIDO]})
    assert "driver não iniciou" in linha
    assert "CM_PROB_FAILED_START" not in linha
    assert "VID_0000" not in linha
    assert "não identificado" in linha


def test_comparacao_avisa_quando_o_que_entrou_e_o_desconhecido(raiz):
    hub = {"nome": "USB Root Hub", "instance": "USB\\ROOT_HUB\\1", "vid": ""}
    C.comparar_com_ultima({"dispositivos": [hub]})
    comparacao = C.comparar_com_ultima({"dispositivos": [hub, DESCONHECIDO]})

    assert "não identificou o que era" in comparacao["frase"]
    assert "cabo" in comparacao["frase"]


def test_comparacao_avisa_quando_o_celular_apareceu(raiz):
    hub = {"nome": "USB Root Hub", "instance": "USB\\ROOT_HUB\\1", "vid": ""}
    celular = {"nome": "SAMSUNG Mobile USB Composite Device", "instance": "USB\\VID_04E8&PID_6860\\A", "vid": "04e8"}
    C.comparar_com_ultima({"dispositivos": [hub]})
    comparacao = C.comparar_com_ultima({"dispositivos": [hub, celular]})

    assert "O celular apareceu na USB" in comparacao["frase"]


# --- 0.75.0: a rede local responde "dá para acessar pelo Wi-Fi?" -------------

ARP_WINDOWS = """
Interface: 192.168.0.10 --- 0x6
  Internet Address      Physical Address      Type
  192.168.0.1           b0-4e-26-11-22-33     dynamic
  192.168.0.12          8c-77-12-aa-bb-cc     dynamic
  192.168.0.50          00-11-22-33-44-55     dynamic
  192.168.1.7           aa-bb-cc-dd-ee-ff     dynamic
"""


def test_le_a_tabela_arp_do_windows_e_do_linux():
    iphone = C._ler_arp(ARP_WINDOWS)
    assert iphone["192.168.0.12"] == "8c:77:12:aa:bb:cc"

    linux = "192.168.0.12     0x1   0x2    8c:77:12:aa:bb:cc     *        eth0"
    assert C._ler_arp(linux)["192.168.0.12"] == "8c:77:12:aa:bb:cc"


def test_marca_prefixo_samsung_sem_afirmar_o_que_nao_sabe():
    assert C._fabricante_do_mac("8c:77:12:aa:bb:cc") == "prefixo Samsung"
    assert C._fabricante_do_mac("00:11:22:33:44:55") == ""


def test_rede_recusa_quando_a_camada_esta_desligada(raiz):
    medido = C.rede(rodar=lambda _a: (0, ARP_WINDOWS, ""), tocar=lambda _p: None, ip_local="192.168.0.10")
    assert medido["executado"] is False
    assert "desligado" in medido["motivo"]
    resposta = C.resumo_da_rede(medido)
    assert resposta["titulo"] == "Não deu para olhar a rede"


def test_rede_so_olha_a_propria_faixa_e_nao_a_si_mesma(ligado, monkeypatch):
    monkeypatch.setattr(C, "_portas_abertas", lambda hosts: {ip: [] for ip in hosts})
    monkeypatch.setattr(C, "_gethostbyaddr", lambda ip: "Galaxy-J7" if ip.endswith(".12") else "")
    medido = C.rede(
        rodar=lambda _a: (0, ARP_WINDOWS, ""),
        tocar=lambda _p: None,
        ip_local="192.168.0.10",
    )

    assert medido["executado"] is True
    assert medido["rede"] == "192.168.0.0/24"
    ips = [host["ip"] for host in medido["hosts"]]
    assert "192.168.1.7" not in ips          # outra faixa
    assert "192.168.0.10" not in ips         # o próprio PC
    assert ips == ["192.168.0.1", "192.168.0.12", "192.168.0.50"]  # ordem numérica
    assert medido["hosts"][1]["nome"] == "Galaxy-J7"


def _medido_rede(hosts, com_adb=()):
    return {"executado": True, "pc": "192.168.0.10", "rede": "192.168.0.0/24", "hosts": hosts, "com_adb": list(com_adb)}


def test_rede_sem_porta_aberta_explica_que_wifi_nao_substitui_o_cabo():
    host = {"ip": "192.168.0.12", "mac": "8c:77:12:aa:bb:cc", "nome": "Galaxy-J7", "fabricante": "prefixo Samsung", "portas": [], "servicos": []}
    resposta = C.resumo_da_rede(_medido_rede([host]))

    assert resposta["titulo"] == "A rede não dá acesso ao celular"
    assert "adb tcpip 5555" in resposta["resposta"]
    assert "não substitui o cabo" in resposta["resposta"]
    assert "derrubar o Wi-Fi" in resposta["resposta"].lower() or "Derrubar o Wi-Fi" in resposta["resposta"]


def test_rede_com_5555_aberta_manda_conectar():
    host = {"ip": "192.168.0.12", "mac": "8c:77:12:aa:bb:cc", "nome": "Galaxy-J7", "fabricante": "prefixo Samsung", "portas": [5555], "servicos": ["adb sem fio"]}
    resposta = C.resumo_da_rede(_medido_rede([host], com_adb=[host]))

    assert "adb por rede" in resposta["titulo"]
    assert "adb connect 192.168.0.12:5555" in resposta["resposta"]


def test_rede_sem_ninguem_aponta_wifi_de_visitante():
    resposta = C.resumo_da_rede(_medido_rede([]))
    assert resposta["titulo"] == "Ninguém respondeu na rede"
    assert "mesmo Wi-Fi" in resposta["proximo_passo"]


def test_rede_lista_porta_com_nome_do_servico():
    host = {"ip": "192.168.0.20", "mac": "aa:bb:cc:dd:ee:ff", "nome": "", "fabricante": "", "portas": [8080, 9000], "servicos": ["servidor HTTP de app", "servidor de app"]}
    resposta = C.resumo_da_rede(_medido_rede([host]))
    assert "8080 (servidor HTTP de app)" in resposta["resposta"]


def test_a_skill_de_rede_esta_no_registro(tmp_path):
    from server.skill_registry import build_registry

    registro = build_registry(tmp_path)
    definicao = registro.get("celular.rede")
    assert definicao is not None
    # só leitura: não pede confirmação nem declara efeito colateral
    assert getattr(definicao, "requires_confirmation", False) is False


# --- 0.75.0: o que apareceu na varredura de casa -----------------------------

ARP_DA_CASA = """
Interface: 192.168.15.8 --- 0x4
  Internet Address      Physical Address      Type
  192.168.15.1          2c-4d-54-11-22-33     dynamic
  192.168.15.5          00-11-22-33-44-55     dynamic
  192.168.15.12         3c-5a-37-aa-bb-cc     dynamic
  192.168.15.22         8c-77-12-dd-ee-ff     dynamic
  192.168.15.255        ff-ff-ff-ff-ff-ff     static
  192.168.15.0          01-00-5e-00-00-fb     static
"""


def test_broadcast_e_endereco_de_rede_nao_sao_dispositivos():
    """A 0.75.0 listava `192.168.15.255` como "dispositivo que respondeu"."""
    assert C._endereco_de_dispositivo("192.168.15.22", "8c:77:12:dd:ee:ff") is True
    assert C._endereco_de_dispositivo("192.168.15.255", "ff:ff:ff:ff:ff:ff") is False
    assert C._endereco_de_dispositivo("192.168.15.0", "01:00:5e:00:00:fb") is False
    assert C._endereco_de_dispositivo("224.0.0.1", "01:00:5e:00:00:01") is False


def test_nome_que_e_o_proprio_ip_nao_e_nome():
    """`gethostbyaddr` devolve o IP quando não resolve — a linha saía repetida."""
    assert C._nome_util("192.168.15.12", "192.168.15.12") == ""
    assert C._nome_util("192.168.15.12", "") == ""
    assert C._nome_util("192.168.15.22", "A34") == "A34"


def test_a_varredura_da_casa_mostra_mac_e_nao_conta_broadcast(ligado, monkeypatch):
    monkeypatch.setattr(C, "_portas_abertas", lambda hosts: {ip: [] for ip in hosts})

    def nome(ip):
        return "192.168.15.12" if ip.endswith(".12") else ("A34" if ip.endswith(".22") else "")

    monkeypatch.setattr(C, "_gethostbyaddr", nome)
    medido = C.rede(rodar=lambda _a: (0, ARP_DA_CASA, ""), tocar=lambda _p: None, ip_local="192.168.15.8")

    ips = [host["ip"] for host in medido["hosts"]]
    assert ips == ["192.168.15.1", "192.168.15.5", "192.168.15.12", "192.168.15.22"]
    nomes = {host["ip"]: host["nome"] for host in medido["hosts"]}
    assert nomes["192.168.15.12"] == ""
    assert nomes["192.168.15.22"] == "A34"

    resposta = C.resumo_da_rede(medido)
    assert "8c:77:12:dd:ee:ff" in resposta["resposta"]
    assert "[prefixo Samsung]" in resposta["resposta"]
    assert ".255" not in resposta["resposta"]
    assert "192.168.15.12 192.168.15.12" not in resposta["resposta"]


def test_a_frase_dos_aparelhos_na_rede_chega_na_skill(tmp_path):
    """"quais dispositivos estão na rede local" ficou presa em 0,47 na 0.74.0."""
    from server.agente_local import entrada_de_skill, pesquisar
    from server.skill_registry import build_registry

    registro = build_registry(tmp_path)
    entradas = [entrada_de_skill(item) for item in registro.list()]
    # 0.95.14 — "dá para acessar pelo wifi" deixou de ser pergunta sobre a rede:
    # agora existe skill que FAZ a depuração por Wi-Fi (`celular.sem-fio`).
    # `celular.rede` continua sendo o retrato da rede local.
    # 0.95.14 — a rede deixou de ser só diagnóstico: existe skill que FAZ a
    # depuração por Wi-Fi. Perguntas de "quem está na rede" continuam em
    # `celular.rede`; perguntas de "conectar sem cabo" vão para `celular.sem-fio`.
    ranking = pesquisar("quais dispositivos estao na rede local", entradas)
    assert ranking[0]["entrada"].skill_id == "celular.rede"
    assert ranking[0]["score"] >= 0.5

    # 0.95.14 — "quais aparelhos estao conectados no wifi" é pedido de RETRATO:
    # quer a lista de quem está na rede. `celular.sem-fio` sem ação devolve só a
    # lista do `adb` — não responde a pergunta. A asserção anterior (0.95.9)
    # mandava essa frase para a skill que CONECTA, e estava errada.
    ranking = pesquisar("quais aparelhos estao conectados no wifi", entradas)
    assert ranking[0]["entrada"].skill_id == "celular.rede"
    assert ranking[0]["score"] >= 0.5

    for frase in ("da para acessar o celular pelo wifi sem cabo", "descobre o celular na rede"):
        ranking = pesquisar(frase, entradas)
        assert ranking[0]["entrada"].skill_id == "celular.sem-fio", frase
        assert ranking[0]["score"] >= 0.5, (frase, ranking[0]["score"])
    # e o pedido de status continua indo para a skill de status
    assert pesquisar("status do celular", entradas)[0]["entrada"].skill_id == "celular.status"


# --- 0.75.0: o A34 provou a porta; o J7 não apareceu -------------------------

A34 = "OK\tUSB\tUSB Composite Device\tUSB\\VID_04E8&PID_6860\\R58M9\tSamsung Electronics Co., Ltd.\tCM_PROB_NONE\tSM-A346B"
J7 = "OK\tUSB\tUSB Composite Device\tUSB\\VID_04E8&PID_6860\\R28M1\tSamsung Electronics Co., Ltd.\tCM_PROB_NONE\tSM-G610M"


def test_a_sonda_le_o_modelo_do_aparelho():
    itens = C._limpar_sonda([A34, J7])
    assert [item["modelo"] for item in itens] == ["SM-A346B", "SM-G610M"]


def test_modelo_de_outro_fabricante_nao_e_apresentado_como_modelo():
    """O mesmo campo traz caminho interno do Windows em webcam/hub."""
    itens = C._limpar_sonda(
        ["OK\tUSB\tWebcam\tUSB\\VID_046D&PID_0825\\A\tLogitech\tCM_PROB_NONE\t\\Device\\USBPDO-3",
         "OK\tUSB\tLeitor\tUSB\\VID_046D&PID_0825\\B\tLogitech\tCM_PROB_NONE\tSM-A346B"]
    )
    assert itens[0]["modelo"] == ""   # caminho interno do Windows
    assert itens[1]["modelo"] == ""   # modelo de Samsung em aparelho de outra marca


def test_o_modelo_aparece_na_linha_do_chat():
    itens = C._limpar_sonda([A34])
    linha = C._linhas_da_usb({"dispositivos": itens})
    assert "SM-A346B" in linha
    assert "celular" in linha


def test_o_que_ja_apareceu_fica_guardado(ligado):
    itens = C._limpar_sonda([A34])
    C.registrar_aparelhos(itens)

    vistos = C.aparelhos_ja_vistos()
    assert vistos[0]["modelo"] == "SM-A346B"
    assert "porta já viu um Samsung" in C._frase_do_que_ja_passou()
    assert "SM-A346B" in C._frase_do_que_ja_passou()


def test_memoria_so_conta_samsung(ligado):
    generico = C._limpar_sonda(
        ["OK\tUSB\tUSB Mass Storage Device\tUSB\\VID_058F&PID_6366\\X\tAlcor\tCM_PROB_NONE\t"]
    )
    C.registrar_aparelhos(generico)
    assert C.aparelhos_ja_vistos() == []
    assert C._frase_do_que_ja_passou() == ""


def test_nada_aparecendo_depois_do_a34_nao_culpa_o_pc(ligado, monkeypatch):
    """O caso real: A34 entrou, J7 (cabo só-carga) não entrou e a lista ficou igual."""
    C.registrar_aparelhos(C._limpar_sonda([A34]))
    resposta = C.resumo(
        {
            "ferramentas": {"completo": True, "adb": "a", "scrcpy": "s"},
            "executado": True,
            "codigo": 0,
            "aparelhos": [],
            "situacao": "vazio",
            "windows": _sonda(),
        }
    )
    assert resposta["titulo"] == "Nenhum aparelho no adb — e o Windows também não vê"
    assert "porta já viu um Samsung" in resposta["proximo_passo"]
    assert "SM-A346B" in resposta["proximo_passo"]
    assert "cabo de dados ou o conector" in resposta["proximo_passo"]
    # e a tela bloqueada não entra como suspeita
    assert "Tela bloqueada não é causa" in resposta["proximo_passo"]


def test_tela_bloqueada_nao_aparece_como_causa_em_nenhum_texto():
    texto = (RAIZ_TESTE := __import__("pathlib").Path(__file__).resolve().parents[2] / "server" / "celular.py").read_text(encoding="utf-8")
    assert "Tela bloqueada NÃO explica" in texto
    assert "o aparelho aparece na USB" in texto


def test_plano_manda_testar_o_cabo_em_outro_aparelho_igual():
    plano = C._plano_vazio(_sonda())
    comandos = " ".join(plano[0]["comandos"])
    assert "MESMO cabo em outro aparelho" in comandos
    assert "vigiar-usb-atento.bat" in comandos


def test_a_memoria_da_porta_aparece_tambem_quando_ha_dispositivo_generico(ligado):
    C.registrar_aparelhos(C._limpar_sonda([A34]))
    generico = {"status": "OK", "classe": "USB", "nome": "USB Mass Storage Device", "vid": "058f", "modelo": ""}
    resposta = C.resumo(
        {
            "ferramentas": {"completo": True, "adb": "a", "scrcpy": "s"},
            "executado": True,
            "codigo": 0,
            "aparelhos": [],
            "situacao": "vazio",
            "windows": _sonda(genericos=[generico]),
        }
    )
    assert "porta já viu um Samsung" in resposta["proximo_passo"]


# --- 0.75.0: histórico do Windows e vigia atenta -----------------------------

EVENTOS = (
    "09:27:26\t400\tMicrosoft-Windows-Kernel-PnP\tDevice USB\\ROOT_HUB\\1 was configured\n"
    "09:27:31\t20001\tMicrosoft-Windows-UserPnp\tDriver installed for USB Composite Device\n"
    "09:27:33\t441\tMicrosoft-Windows-Kernel-PnP\tDevice USB\\VID_04E8&PID_6860\\R58M9 could not be started\n"
)


def test_le_uma_linha_de_evento_do_log():
    evento = C._linha_de_evento("09:27:33\t441\tMicrosoft-Windows-Kernel-PnP\tDevice falhou")
    assert evento["hora"] == "09:27:33"
    assert evento["codigo"] == "441"
    assert "falhou" in evento["mensagem"]
    assert C._linha_de_evento("linha sem tabulação") is None


def test_historico_recusa_fora_do_windows(ligado):
    medido = C.eventos(rodar=lambda _a: (0, "", ""))
    assert medido["executado"] is False
    assert "Windows" in medido["motivo"]


def _medido_eventos(linhas, minutos=30):
    return {
        "executado": True,
        "minutos": minutos,
        "eventos": [e for e in (C._linha_de_evento(l) for l in linhas) if e],
        "total": len(linhas),
        "com_aparelho": [e for e in (C._linha_de_evento(l) for l in linhas) if e and C._menciona_aparelho(e)],
    }


def test_historico_avisa_quando_o_aparelho_apareceu_mesmo_rapido():
    resposta = C.resumo_de_eventos(_medido_eventos(EVENTOS.splitlines()))
    assert "mesmo que por pouco tempo" in resposta["titulo"]
    assert "menos que o intervalo" in resposta["resposta"]
    assert "vigiar-usb-atento.bat" in resposta["proximo_passo"]


def test_historico_sem_aparelho_reforca_cabo_ou_conector():
    so_pc = [EVENTOS.splitlines()[0], EVENTOS.splitlines()[1]]
    resposta = C.resumo_de_eventos(_medido_eventos(so_pc))
    assert resposta["titulo"] == "Nenhum evento citando o celular"
    assert "cabo" in resposta["proximo_passo"]


def test_historico_vazio_nao_inventa():
    resposta = C.resumo_de_eventos(_medido_eventos([]))
    assert resposta["titulo"] == "Nenhum evento de USB no período"


def test_a_skill_de_historico_esta_no_registro(tmp_path):
    from server.skill_registry import build_registry

    registro = build_registry(tmp_path)
    assert registro.get("celular.eventos") is not None


def _ps1() -> str:
    from pathlib import Path as _Path

    return (_Path(__file__).resolve().parents[2] / "vigiar-usb.ps1").read_text(encoding="utf-8", errors="replace")


def test_vigia_atenta_usa_modo_evento_e_nao_intervalo_curto():
    """A 0.75.0 pedia 400 ms, mas a consulta levava 4,7 s: o modo atento nao existia."""
    from pathlib import Path as _Path

    raiz = _Path(__file__).resolve().parents[2]
    bat = (raiz / "vigiar-usb-atento.bat").read_text(encoding="utf-8", errors="replace")
    assert "vigiar-usb.ps1" in bat
    assert "-Modo evento" in bat
    assert "-Minutos 10" in bat
    assert "-Intervalo 400" not in bat


def test_vigia_escuta_evento_do_windows_em_vez_de_reconsultar():
    """`Get-PnpDevice` custa ~4,7 s nesta maquina; o evento custa zero."""
    ps1 = _ps1()
    assert "Register-WmiEvent" in ps1
    assert "Wait-Event" in ps1
    assert "__InstanceOperationEvent" in ps1
    assert "Win32_PnPEntity" in ps1
    # e continua sabendo cair para a consulta se o Windows recusar a assinatura
    assert "Unregister-Event" in ps1
    assert "$Modo = 'consulta'" in ps1


def test_vigia_nao_confunde_mudanca_com_entrada_ou_saida():
    """`__InstanceModificationEvent` tambem dispara: tratar como saida daria SAIU falso."""
    ps1 = _ps1()
    assert "Modification" in ps1 or "modificacao" in ps1.lower() or "mudou" in ps1
    assert "'entrou'" in ps1 and "'saiu'" in ps1 and "'mudou'" in ps1


def test_aviso_de_consulta_lenta_nao_repete_a_cada_volta():
    """Na 0.74.0 a linha saia em toda volta e enchia o log (medido: 4.746 ms)."""
    ps1 = _ps1()
    assert "TotalSeconds -ge 60" in ps1


def test_vigia_grava_log_e_diz_onde():
    from pathlib import Path as _Path

    raiz = _Path(__file__).resolve().parents[2]
    ps1 = (raiz / "vigiar-usb.ps1").read_text(encoding="utf-8", errors="replace")
    assert "vigia-" in ps1
    assert "Add-Content" in ps1
    assert "storage\\celular" in ps1


# --- 0.75.0: o ruido do leitor de cartao escondia o que interessava ----------

def test_vigia_atenta_filtra_o_que_nao_e_aparelho():
    """Um leitor de cartao gera 5 linhas por evento; o celular e o que importa."""
    from pathlib import Path as _Path

    raiz = _Path(__file__).resolve().parents[2]
    bat = (raiz / "vigiar-usb-atento.bat").read_text(encoding="utf-8", errors="replace")
    assert "-SoAparelhos" in bat
    assert "-Modo evento" in bat


def test_o_filtro_reconhece_aparelho_e_desconhecido():
    ps1 = _ps1()
    trecho = ps1.split("function Testa-Aparelho")[1].split("# ---------------")[0]
    assert "04E8" in trecho          # VID da Samsung
    assert "0000" in trecho          # porta viu, Windows nao identificou
    assert "Modelo" in trecho        # SM-A346B / SM-G610M
    assert "esconhecid" in trecho


def test_o_ruido_continua_no_log_mesmo_filtrado():
    ps1 = _ps1()
    trecho = ps1.split("$deAparelho = Testa-Aparelho $item")[1].split("Remove-Event")[0]
    assert "Registrar" in trecho     # o que nao aparece na tela vai para o arquivo
    assert "ruidoEntrou" in trecho and "ruidoSaiu" in trecho


def test_sinal_de_vida_nao_diz_que_nada_mudou_quando_algo_mudou():
    """O log de 09:55 tinha 10 eventos e a tela dizia "nada mudou na USB"."""
    ps1 = _ps1()
    assert "nenhum aparelho; {1} evento(s) de outros dispositivos USB" in ps1
    assert "{1} evento(s) de aparelho ate agora" in ps1
    assert "Nesta sessao: {0} evento(s) de USB, {1} de aparelho" in ps1


# --- 0.75.0: a porta que oscila ---------------------------------------------

def test_vigia_detecta_dispositivo_que_fica_entrando_e_saindo():
    """O leitor de cartao entrou 5 vezes na sessao: isso e a porta, nao o celular."""
    ps1 = _ps1()
    assert "Contar-Entrada" in ps1
    assert "entradasPorDispositivo" in ps1
    assert "ja entrou {1} vezes nesta sessao" in ps1
    assert "oscilacao de porta/cabo" in ps1


def test_aviso_de_oscilacao_so_sai_uma_vez_por_dispositivo():
    ps1 = _ps1()
    assert "jaAvisouOscilacao" in ps1
    assert "quantas -ge 3" in ps1


def test_resumo_final_lista_quem_oscilou():
    ps1 = _ps1()
    assert "Dispositivo(s) que ficaram entrando e saindo" in ps1
    assert "resolva essa oscilacao antes" in ps1


def test_oscilacao_conta_nos_dois_modos():
    ps1 = _ps1()
    assert ps1.count("Contar-Entrada $item") == 2  # evento e consulta


# --- 0.75.0: o celular aparece por MTP (WPD) e fala portugues ---------------

WPD_PT = {
    "status": "OK",
    "classe": "WPD",
    "nome": "Dispositivo MTP USB",
    "instance": "SWD\\WPDBUSENUM\\{6F1A5C1E-0000-0000-0000-000000000000}\\0000",
    "vid": "",
    "fabricante": "",
    "problema": "",
    "modelo": "",
}


def test_dispositivo_wpd_e_o_celular_mesmo_sem_vid():
    """`SWD\\WPDBUSENUM` é o MTP do Windows: é assim que o Android bloqueado aparece."""
    assert C.e_aparelho(WPD_PT) is True


def test_nome_em_portugues_tambem_conta():
    assert C.e_aparelho({"nome": "Dispositivo portátil", "vid": "", "instance": ""}) is True
    assert C.e_aparelho({"nome": "Telefone", "vid": "", "instance": ""}) is True


def test_sonda_do_windows_aceita_a_classe_wpd():
    from server import celular as _C

    assert "WPD" in _C._SONDA_WINDOWS
    assert "Portable Devices" in _C._SONDA_WINDOWS


def test_mtp_visivel_nao_manda_trocar_cabo_e_sim_destravar():
    resposta = C.resumo(
        {
            "ferramentas": {"completo": True, "adb": "a", "scrcpy": "s"},
            "executado": True,
            "codigo": 0,
            "aparelhos": [],
            "situacao": "vazio",
            "windows": _sonda(telefones=[WPD_PT]),
        }
    )
    assert "falta destravar" in resposta["titulo"]
    assert "cabo, conector e porta estão bons" in resposta["proximo_passo"]
    assert "OTG" in resposta["proximo_passo"]


def test_o_plano_com_mtp_manda_usar_mouse_otg_quando_o_toque_morre():
    plano = C._plano_vazio(_sonda(telefones=[WPD_PT]))
    comandos = " ".join(plano[0]["comandos"])
    assert "OTG" in comandos
    assert "Depuração USB" in comandos


# --- 0.75.0: o PC como teclado (sem OTG, sem mouse) -------------------------

def test_otg_lista_os_passos_mesmo_sem_scrcpy(ligado):
    """Sem scrcpy instalado ainda dá para explicar o caminho."""
    medido = C.otg()
    assert medido["executado"] is True
    assert medido["disponivel"] is False
    assert "celular.preparar" in medido["motivo"]
    assert any("Tab" in atalho for atalho in medido["atalhos"])


def test_otg_com_scrcpy_devolve_comando_e_atalho(ligado, monkeypatch):
    from pathlib import Path as _Path

    raiz = _Path(__file__).resolve().parents[2]
    monkeypatch.setattr(
        C,
        "ferramentas",
        lambda: {"adb": "a", "scrcpy": str(raiz / "scrcpy.exe"), "completo": True},
    )
    medido = C.otg()
    assert medido["disponivel"] is True
    assert medido["comando"].endswith("--otg")
    assert medido["atalho"] == "teclado-pelo-pc.bat"
    assert any("7 vezes" in passo or "7 toques" in passo for passo in medido["passos"])
    assert "libusb" in medido["aviso"]
    assert "espelhar" in medido["depois"]


def test_otg_recusa_com_a_camada_desligada(raiz):
    medido = C.otg()
    assert medido["executado"] is False
    assert "desligado" in medido["motivo"]


def test_atalhos_explicam_como_destravar_sem_tocar():
    texto = " ".join(C.ATALHOS_OTG)
    assert "PIN" in texto
    assert "Tab" in texto and "Enter" in texto and "Esc" in texto


def test_o_bat_do_teclado_existe_e_nao_tem_acento():
    from pathlib import Path as _Path

    raiz = _Path(__file__).resolve().parents[2]
    bat = raiz / "teclado-pelo-pc.bat"
    assert bat.is_file()
    bruto = bat.read_bytes()
    assert [(i, b) for i, b in enumerate(bruto) if b > 127] == []
    texto = bruto.decode("utf-8")
    assert "--otg" in texto
    assert "chcp 65001" in texto
    # 0.75.0: o passo antigo mandava puxar a barra de notificacao no celular —
    # impossivel com a tela sem toque. Agora o .bat diz o contrario.
    assert "NAO precisa mexer na tela" in texto
    assert "puxe a barra" not in texto
    # nada de credencial nem de exclusao de arquivo por aqui
    assert "del " not in texto.lower()


def test_o_bat_acha_o_scrcpy_em_subpasta_e_avisa_quando_falta():
    from pathlib import Path as _Path

    raiz = _Path(__file__).resolve().parents[2]
    texto = (raiz / "teclado-pelo-pc.bat").read_text(encoding="utf-8")
    assert 'for /r "storage\\ferramentas" %%f in (scrcpy.exe)' in texto
    assert "celular.preparar" in texto


def test_a_skill_de_otg_esta_no_registro(tmp_path):
    from server.skill_registry import build_registry

    registro = build_registry(tmp_path)
    assert registro.get("celular.otg") is not None


def test_o_bat_do_teclado_ensina_o_zadig_e_desfazer():
    """Quem chega aqui esta na frente do PC: o passo do driver tem de estar na tela."""
    from pathlib import Path as _Path

    raiz = _Path(__file__).resolve().parents[2]
    texto = (raiz / "teclado-pelo-pc.bat").read_text(encoding="utf-8")
    assert "zadig.akeo.ie" in texto
    assert "List All Devices" in texto
    assert "Replace Driver" in texto
    assert "Desinstalar dispositivo" in texto          # como voltar atras
    assert "desculpe" not in texto.lower()


def test_o_bat_do_teclado_explica_o_cursor_do_pc_na_tela_do_celular():
    from pathlib import Path as _Path

    raiz = _Path(__file__).resolve().parents[2]
    texto = (raiz / "teclado-pelo-pc.bat").read_text(encoding="utf-8")
    assert "cursor do mouse do PC" in texto
    assert "clique = toque" in texto
    assert "digite o PIN no teclado do PC" in texto


def test_o_bat_do_teclado_avisa_quando_o_scrcpy_e_antigo():
    from pathlib import Path as _Path

    raiz = _Path(__file__).resolve().parents[2]
    texto = (raiz / "teclado-pelo-pc.bat").read_text(encoding="utf-8")
    assert "--version" in texto
    assert "unknown option --otg" in texto
    assert "celular.preparar" in texto


def test_o_bat_explica_o_erro_real_do_windows():
    """`Could not find any USB device` = driver, não cabo — confirmado na FAQ do scrcpy."""
    from pathlib import Path as _Path

    raiz = _Path(__file__).resolve().parents[2]
    texto = (raiz / "teclado-pelo-pc.bat").read_text(encoding="utf-8")
    assert "Could not find any USB device" in texto
    assert "NAO e o cabo e NAO e o celular" in texto
    assert "WinUSB" in texto and "Replace Driver" in texto
    assert "usb_driver_r13-windows.zip" in texto          # plano B oficial
    assert "android_winusb.inf" in texto


def test_o_bat_ensina_a_voltar_o_driver_do_mtp():
    from pathlib import Path as _Path

    raiz = _Path(__file__).resolve().parents[2]
    texto = (raiz / "teclado-pelo-pc.bat").read_text(encoding="utf-8")
    assert "Para voltar o aparelho ao normal" in texto
    assert "Desinstalar dispositivo" in texto


def test_otg_avisa_do_driver_e_do_desfazer(ligado, monkeypatch):
    from pathlib import Path as _Path

    raiz = _Path(__file__).resolve().parents[2]
    monkeypatch.setattr(
        C, "ferramentas", lambda: {"adb": "a", "scrcpy": str(raiz / "scrcpy.exe"), "completo": True}
    )
    medido = C.otg()
    assert "Could not find any USB device" in medido["aviso"]
    assert "Zadig" in medido["aviso"]
    assert "MTP" in medido["desfazer"]




def test_a_sonda_do_driver_existe_em_ascii_e_crlf():
    from pathlib import Path as _Path

    raiz = _Path(__file__).resolve().parents[2]
    for nome in ("sonda-otg.ps1", "sonda-otg.bat"):
        bruto = (raiz / nome).read_bytes()
        assert bruto, nome
        assert not any(b > 127 for b in bruto), nome
        assert bruto.count(b"\r\n") == bruto.count(b"\n"), nome


def test_a_sonda_nao_tem_erro_de_sintaxe_powershell():
    from pathlib import Path as _Path

    import pytest as _pytest

    sintaxe = _pytest.importorskip("tree_sitter_powershell", reason="parser opcional")
    from tree_sitter import Language, Parser

    arvore = Parser(Language(sintaxe.language())).parse(
        (_Path(__file__).resolve().parents[2] / "sonda-otg.ps1").read_bytes()
    )
    assert arvore.root_node.has_error is False


def test_a_sonda_distingue_otg_de_mtp():
    """O no pai (usbccgp) é normal; quem denuncia o MTP é o driver da interface."""
    from pathlib import Path as _Path

    texto = (_Path(__file__).resolve().parents[2] / "sonda-otg.ps1").read_text(encoding="utf-8")
    assert "VID_04E8" in texto
    assert "winusb|libusbk|libusb0|libwdi" in texto
    assert "wudfrd|wpdusb" in texto
    assert "exit 0" in texto and "exit 1" in texto and "exit 2" in texto
    assert "Zadig" in texto and "Replace Driver" in texto


def test_a_sonda_avisa_que_ausencia_de_samsung_e_cabo_e_nao_driver():
    from pathlib import Path as _Path

    texto = (_Path(__file__).resolve().parents[2] / "sonda-otg.ps1").read_text(encoding="utf-8")
    assert "nao ha driver a consertar" in texto
    assert "porta de tras do PC" in texto


def test_o_bat_do_teclado_confere_o_driver_antes_de_abrir():
    from pathlib import Path as _Path

    texto = (_Path(__file__).resolve().parents[2] / "teclado-pelo-pc.bat").read_text(encoding="utf-8")
    assert "sonda-otg.ps1" in texto
    assert texto.index("sonda-otg.ps1") < texto.index('"%SCRCPY%" --otg')
    assert ":depoisSonda" in texto


def test_o_selo_de_versao_do_bat_bate_com_o_package_json():
    """O usuário rodou o .bat antigo duas vezes sem saber: agora tem número na tela."""
    import json
    from pathlib import Path as _Path

    raiz = _Path(__file__).resolve().parents[2]
    versao = json.loads((raiz / "package.json").read_text(encoding="utf-8"))["version"]
    texto = (raiz / "teclado-pelo-pc.bat").read_text(encoding="utf-8")
    assert f"Versao deste arquivo: {versao}" in texto


def test_todo_bat_e_ps1_do_repositorio_e_ascii_e_crlf():
    """Trava do repositorio: console do Windows com chcp 65001 embaralha acento,
    e .bat/.ps1 com LF quebra o cmd (o `goto` le a linha errada)."""
    from pathlib import Path as _Path

    raiz = _Path(__file__).resolve().parents[2]
    ruins = []
    for sufixo in ("*.bat", "*.ps1"):
        for caminho in sorted(raiz.glob(sufixo)):
            bruto = caminho.read_bytes()
            if any(b > 127 for b in bruto) or bruto.count(b"\r\n") != bruto.count(b"\n"):
                ruins.append(caminho.name)
    assert ruins == [], ruins


def test_otg_aponta_a_sonda_e_nao_comeca_pelo_zadig(ligado, monkeypatch):
    """Quem não sabe se o problema é driver não deve começar instalando driver."""
    from pathlib import Path as _Path

    raiz = _Path(__file__).resolve().parents[2]
    monkeypatch.setattr(
        C, "ferramentas", lambda: {"adb": "a", "scrcpy": str(raiz / "scrcpy.exe"), "completo": True}
    )
    medido = C.otg()
    assert medido["sonda"] == "sonda-otg.bat"
    junto = " ".join(medido["passos"])
    assert "sonda-otg.bat" in junto
    assert junto.index("sonda-otg.bat") < junto.index("Zadig")


def test_a_sonda_olha_todos_os_nos_e_nao_so_os_que_comecam_com_usb():
    """0.62.3 perguntava `DeviceID LIKE 'USB%'` e procurava MTP DENTRO disso.

    O MTP do celular vive em `SWD\\WPDBUSENUM\\...`, que não começa com USB: a
    sonda nunca poderia ver o "Dispositivo portátil" que ela mandava procurar.
    Este teste trava a consulta única, sem filtro WQL.
    """
    from pathlib import Path as _Path

    texto = (_Path(__file__).resolve().parents[2] / "sonda-otg.ps1").read_text(encoding="utf-8")
    codigo = "\n".join(
        linha for linha in texto.splitlines() if not linha.strip().startswith("#")
    )
    assert "DeviceID LIKE 'USB%'" not in codigo
    assert "SWD\\WPDBUSENUM" in texto
    assert "Win32_PnPEntity" in texto
    assert "Get-WmiObject -Class Win32_PnPEntity" in texto


def test_a_sonda_distingue_consulta_falha_de_aparelho_ausente():
    """Se o WMI falhar, `SilentlyContinue` fazia a lista vir vazia e a sonda
    dizia 'não há aparelho'. Agora falha é código 3, nunca 2."""
    from pathlib import Path as _Path

    texto = (_Path(__file__).resolve().parents[2] / "sonda-otg.ps1").read_text(encoding="utf-8")
    assert "exit 3" in texto
    assert "NAO CONSEGUI CONSULTAR O WINDOWS" in texto
    assert texto.index("exit 3") < texto.index("exit 2")


def test_a_sonda_mostra_os_vids_e_conta_os_nos():
    """Quem lê precisa de prova do que foi visto, não de um 'nada' sem lastro."""
    from pathlib import Path as _Path

    texto = (_Path(__file__).resolve().parents[2] / "sonda-otg.ps1").read_text(encoding="utf-8")
    assert "VID dos nos USB ligados agora" in texto
    assert "04E8 seria Samsung" in texto
    assert "058F e o leitor de cartao" in texto
    assert "sao nos USB" in texto


def test_a_sonda_sabe_esperar_o_cabo_ser_plugado():
    from pathlib import Path as _Path

    texto = (_Path(__file__).resolve().parents[2] / "sonda-otg.ps1").read_text(encoding="utf-8")
    assert "param([int]$Segundos" in texto
    assert "aguardando o celular aparecer" in texto
    assert "Start-Sleep" in texto


def test_o_bat_da_sonda_oferece_o_modo_de_espera_so_quando_nao_acha():
    from pathlib import Path as _Path

    texto = (_Path(__file__).resolve().parents[2] / "sonda-otg.bat").read_text(encoding="utf-8")
    assert 'if not "%CODIGO%"=="2" goto fim' in texto
    assert "-Segundos 30" in texto
    assert "set /p RESP=" in texto


# --------------------------------------------------------------- cartão (0.75.0)


def test_cartao_aponta_o_resgate_e_os_passos(ligado):
    """Conector sem pinos de dados: nenhum driver resolve; o cartão resolve."""
    medido = C.cartao()
    assert medido["atalho"] == "resgatar-cartao.bat"
    assert medido["arquivo_presente"] is True
    assert medido["executado"] is False
    junto = " ".join(medido["passos"])
    assert "microSD" in junto
    assert "adaptador SD" in junto


def test_cartao_diz_o_limite_da_memoria_interna():
    """Sem essa frase a skill vira promessa falsa de 'todas as fotos'."""
    medido = C.cartao()
    assert "memoria interna" in medido["limite"]
    assert "conector funcionando" in medido["limite"]


def test_cartao_garante_somente_leitura():
    medido = C.cartao()
    assert "nao e alterado" in medido["so_leitura"]
    assert "apagado" in medido["so_leitura"]


def test_cartao_diz_o_que_vem_do_cartao():
    medido = C.cartao()
    junto = " ".join(medido["o_que_vem"])
    assert "DCIM" in junto
    assert "WhatsApp" in junto


# ---------------------------------------------------------------------------
# 0.95.14 — o print do dono: duas conexões, e o plano mandava trocar o cabo
# ---------------------------------------------------------------------------
# Sequência dele: "descobre o celular na rede" -> ok (mdns, 42077). Depois de
# novo -> ok (mdns, 37887). Então "celular.plano" respondeu "Aparelho em estado
# offline" com cabo quebrado, porta USB, modo Download e assistência técnica —
# num aparelho que estava conectado POR WI-FI, com a permissão já dada.

REDE_DUPLICADA = """List of devices attached
192.168.15.22:42077\toffline
192.168.15.22:37887\tdevice
"""

REDE_SO_OFFLINE = """List of devices attached
192.168.15.22:42077\toffline
"""


def test_offline_no_wifi_nao_manda_trocar_o_cabo(monkeypatch):
    """Rede não tem cabo. O plano de "trocar o cabo" não pode aparecer aqui."""
    monkeypatch.setenv("JARVIS_HOST_CELULAR", "1")
    monkeypatch.setattr(C, "ferramentas", lambda: {"ligado": True, "adb": "/fake/adb", "scrcpy": "/fake/scrcpy", "completo": True})
    medido = C.estado(rodar=lambda _a: (0, REDE_SO_OFFLINE, ""))
    assert medido["situacao"] == "offline"
    plano = C.plano(rodar=lambda _a: (0, REDE_SO_OFFLINE, ""))
    assert plano["situacao"] == "offline"
    texto = plano["resposta"].lower()
    assert "trocar o cabo" not in texto, "mandou trocar cabo num aparelho por wifi"
    assert "assistência" not in texto and "assistencia" not in texto
    assert "modo download" not in texto
    # o que resolve de verdade conexão de rede caída
    assert "desconectar" in texto or "reconectar" in texto or "descobrir" in texto


def test_plano_com_uma_conexao_boa_nao_chama_de_offline(monkeypatch):
    """Um aparelho, duas entradas no adb: a que está `device` manda."""
    monkeypatch.setenv("JARVIS_HOST_CELULAR", "1")
    monkeypatch.setattr(C, "ferramentas", lambda: {"ligado": True, "adb": "/fake/adb", "scrcpy": "/fake/scrcpy", "completo": True})
    plano = C.plano(rodar=lambda _a: (0, REDE_DUPLICADA, ""))
    assert plano["situacao"] == "autorizado", f"leu {plano['situacao']} com uma conexão boa"
    assert "offline" not in plano["titulo"].lower()


def test_espelhar_com_uma_conexao_boa_escolhe_o_serial_certo(monkeypatch):
    """Uma boa + uma caída não é conflito: o `-s` fixa a conexão que funciona."""
    monkeypatch.setenv("JARVIS_HOST_CELULAR", "1")
    monkeypatch.setattr(C, "ferramentas", lambda: {"ligado": True, "adb": "/fake/adb", "scrcpy": "/fake/scrcpy", "completo": True})
    abertos = []
    resultado = C.espelhar(rodar=lambda _a: (0, REDE_DUPLICADA, ""), abrir=abertos.append)
    assert abertos and "-s" in abertos[0]
    assert "192.168.15.22:37887" in abertos[0], f"não escolheu a conexão boa: {abertos[0]}"
    assert resultado["serial"] == "192.168.15.22:37887"


def test_estado_mostra_as_duas_entradas_e_qual_esta_boa(monkeypatch):
    monkeypatch.setenv("JARVIS_HOST_CELULAR", "1")
    monkeypatch.setattr(C, "ferramentas", lambda: {"ligado": True, "adb": "/fake/adb", "scrcpy": "/fake/scrcpy", "completo": True})
    medido = C.estado(rodar=lambda _a: (0, REDE_DUPLICADA, ""))
    seriais = {a["serial"]: a["estado"] for a in medido["aparelhos"]}
    assert seriais == {"192.168.15.22:42077": "offline", "192.168.15.22:37887": "device"}
    assert medido["situacao"] == "autorizado"


def test_espelhar_nao_diz_abri_quando_o_scrcpy_nao_abriu(monkeypatch):
    """`scrcpy` que morre na hora não é "janela aberta" — é erro com o motivo."""
    monkeypatch.setenv("JARVIS_HOST_CELULAR", "1")
    monkeypatch.setattr(C, "ferramentas", lambda: {"ligado": True, "adb": "/fake/adb", "scrcpy": "/fake/scrcpy", "completo": True})

    def abrir_que_falha(_argumentos):
        raise OSError("scrcpy: ERROR: Could not find any ADB device")

    with pytest.raises(C.CelularError) as erro:
        C.espelhar(rodar=lambda _a: (0, "List of devices attached\n" + REDE_DUPLICADA, ""), abrir=abrir_que_falha)
    assert "adb" in str(erro.value).lower() or "aparelho" in str(erro.value).lower()


def test_espelhar_com_duas_conexoes_avisa_do_conflito_antes_de_abrir(monkeypatch):
    """Duas entradas e o scrcpy recusa com "more than one device": diz qual usar."""
    monkeypatch.setenv("JARVIS_HOST_CELULAR", "1")
    monkeypatch.setattr(C, "ferramentas", lambda: {"ligado": True, "adb": "/fake/adb", "scrcpy": "/fake/scrcpy", "completo": True})
    chamadas = []

    def abrir(_argumentos):
        chamadas.append(_argumentos)

    # Duas conexões VIVAS do mesmo aparelho (descobrir duas vezes); com uma boa e
    # uma caída o scrcpy não reclama, então esse caso não é conflito.
    duas_vivas = "List of devices attached\n192.168.15.22:42077\tdevice\n192.168.15.22:37887\tdevice\n"
    with pytest.raises(C.CelularError) as erro:
        C.espelhar(rodar=lambda _a: (0, duas_vivas, ""), abrir=abrir)
    texto = str(erro.value).lower()
    assert "duas" in texto or "mais de um" in texto or "conex" in texto
    assert not chamadas, "abriu o scrcpy sem resolver a ambiguidade"


# ---------------------------------------------------------------- 0.95.16
# O print: "Abri o espelhamento — scrcpy.exe --turn-screen-off", **sem `-s`**.
# A 0.95.14 pôs a escolha do serial dentro de `espelhar()`, mas o handler da
# skill chama `espelhar()` sem injetar `rodar` — então `medido` era sempre
# `{"aparelhos": None}`, a função nunca media nada, e o `-s` nunca entrava.
# A correção existia e não estava ligada em nada.

def test_o_handler_de_espelhar_mede_o_aparelho_e_escolhe_o_serial(monkeypatch, tmp_path):
    """O caminho real: skill → handler → `espelhar()`.

    A 0.95.14 pôs a escolha do serial dentro de `espelhar()`, mas o handler
    chamava a função **sem** `rodar`: `medido` era sempre `{"aparelhos": None}`,
    a medição nunca acontecia e o `-s` nunca entrava. A correção existia e não
    estava ligada em nada — foi o que o print mostrou.
    """
    from server import celular, skill_registry

    vistos = {}

    original = celular.espelhar

    def espelhar_espiao(
        *, gravar=False, desligar_painel=True, codec="", som="celular",
        modo="auto", memoria_total=None, teclado=None, rodar=None, abrir=None,
    ):
        vistos["rodar"] = rodar
        vistos["medindo"] = rodar is not None
        vistos["modo"] = modo
        vistos["teclado"] = teclado
        return {"comando": "scrcpy", "serial": "192.168.15.22:37887"}

    monkeypatch.setattr(celular, "espelhar", espelhar_espiao)
    monkeypatch.setattr(celular, "_exigir_ligado", lambda: None)
    monkeypatch.setattr(celular, "ferramentas", lambda: {"scrcpy": r"C:\scrcpy.exe"})
    registro = skill_registry.build_registry(Path(__file__).resolve().parents[2])
    import asyncio as _asyncio

    _asyncio.run(
        registro.execute(
            "celular.espelhar", {"gravar": False, "desligar_painel": True}, dry_run=False
        )
    )
    assert vistos["modo"] == "auto", (
        "sem pedir nada, o handler tem de deixar o JARVIS escolher o modo da imagem"
    )
    assert vistos["teclado"] is None, (
        "sem pedir nada, o teclado é o que ficou lembrado — não o padrão"
    )
    assert vistos["medindo"], (
        "o handler chamou espelhar() sem como medir: sem medição não há `-s`, e o "
        "scrcpy recusa com duas conexões"
    )
    assert celular.espelhar is espelhar_espiao


# ---------------------------------------------------------------- 0.95.17
# "e como eu tenho que pedir para o jarvis conectar no meu celular e ficar
# conectado para eu poder fazer os testes, como o espelhamento?"
#
# Não existe "ficar conectado" no Android: o modo rede cai quando o aparelho
# reinicia, quando ele troca de IP, e a tela apagada derruba a sessão. O que dá
# para fazer — e o que faltava — é o JARVIS se reconectar sozinho na hora de
# usar. Antes, com a conexão caída, o espelhamento só dizia "não há aparelho".

def test_espelhar_reconecta_sozinho_quando_a_conexao_caiu(monkeypatch):
    """Conexão caída não é beco sem saída: tenta descobrir e segue se voltar."""
    from server import celular

    estado_chamadas = {"n": 0}
    descobertas = []

    def estado_falso(*, rodar=None):
        estado_chamadas["n"] += 1
        # 1ª medida: nada. 2ª (depois de reconectar): o aparelho de volta.
        if estado_chamadas["n"] == 1:
            return {"aparelhos": []}
        return {"aparelhos": [{"serial": "192.168.15.22:37887", "estado": "device"}]}

    def descobrir_falso(*, rodar=None):
        descobertas.append(True)
        return {"ok": True, "serial": "192.168.15.22:37887", "sem_cabo": True}

    monkeypatch.setattr(celular, "estado", estado_falso)
    monkeypatch.setattr(celular, "ferramentas", lambda: {"scrcpy": r"C:\scrcpy.exe"})
    monkeypatch.setattr(celular, "_exigir_ligado", lambda: None)
    monkeypatch.setattr("server.sem_fio.descobrir", descobrir_falso, raising=False)

    aberto = {}

    def abrir_falso(argumentos):
        aberto["args"] = argumentos

    resultado = celular.espelhar(rodar=lambda *a: (0, "", ""), abrir=abrir_falso)
    assert descobertas, "não tentou reconectar: o dono fica sem o espelhamento"
    assert "-s" in aberto["args"], "abriu sem escolher o aparelho depois de reconectar"
    assert resultado["reconectou"] is True


def test_espelhar_diz_o_que_fazer_quando_a_reconexao_tambem_falha(monkeypatch):
    """Se nem reconectando achou, a mensagem tem de dizer o passo, não "sem aparelho"."""
    from server import celular

    monkeypatch.setattr(celular, "estado", lambda *, rodar=None: {"aparelhos": []})
    monkeypatch.setattr(celular, "ferramentas", lambda: {"scrcpy": r"C:\scrcpy.exe"})
    monkeypatch.setattr(celular, "_exigir_ligado", lambda: None)
    monkeypatch.setattr(
        "server.sem_fio.descobrir",
        lambda *, rodar=None: {"ok": False, "motivo": "mDNS não viu nada"},
        raising=False,
    )
    with pytest.raises(celular.CelularError) as erro:
        celular.espelhar(rodar=lambda *a: (0, "", ""), abrir=lambda a: None)
    texto = str(erro.value)
    assert "Depuração por Wi-Fi" in texto or "sem fio" in texto.lower(), texto
    assert "mDNS não viu nada" in texto, "engoliu o motivo real da falha"


# ---------------------------------------------------------------- 0.95.17
def test_pedir_conectar_sem_ip_descobre_sozinho_em_vez_de_recusar():
    """"conecta no meu celular" sem IP respondia “não é `IP:PORTA`”.

    O IP muda (DHCP), o dono não sabe qual é, e o endereço nem precisa ser
    digitado: o `adb` acha o aparelho pareado pelo mDNS. Mandar digitar um IP
    que muda é mandar fazer o que o programa sabe fazer.
    """
    from server import sem_fio

    chamou = {}

    def descobrir_falso(*, rodar=None):
        chamou["descobriu"] = True
        return {"ok": True, "serial": "192.168.15.22:37887", "sem_cabo": True}

    original = sem_fio.descobrir
    sem_fio.descobrir = descobrir_falso
    try:
        resultado = sem_fio.conectar(endereco="", rodar=lambda a: (0, "", ""))
    finally:
        sem_fio.descobrir = original

    assert chamou.get("descobriu"), "recusou em vez de procurar o aparelho na rede"
    assert resultado.get("ok") is True
    assert resultado.get("como") == "mdns"


def test_conectar_com_endereco_escrito_nao_desvia_para_o_mdns(monkeypatch):
    """Endereço digitado é para ser usado — não descartado em favor de outro."""
    from server import sem_fio

    def descobrir_que_nao_deveria(*, rodar=None):
        raise AssertionError("não devia procurar na rede quando o endereço foi dado")

    monkeypatch.setattr(sem_fio, "descobrir", descobrir_que_nao_deveria)
    monkeypatch.setattr(sem_fio.anatomia, "_adb", lambda: "adb", raising=False)
    # `aparelhos_conectados` passa por `celular.ligado()`, que lê a variável de
    # ambiente. Sem isto o teste mediria "sem permissão", não "conectou".
    from server import celular as celular_mod

    monkeypatch.setattr(celular_mod, "ligado", lambda: True)
    rodados = []

    def rodar_falso(argumentos):
        rodados.append(argumentos)
        # 0.99.7 — `connected to` não basta: o aparelho tem de aparecer em
        # `adb devices` como `device`, senão pode estar `offline` e o JARVIS
        # estaria comemorando uma conexão que não existe.
        verbo = argumentos[1] if len(argumentos) > 1 else ""
        if verbo == "devices":
            return (0, "List of devices attached\n10.0.0.5:5555\tdevice\n", "")
        if verbo == "connect":
            return (0, "connected to 10.0.0.5:5555", "")
        return (0, "", "")

    resultado = sem_fio.conectar(endereco="10.0.0.5", rodar=rodar_falso)
    assert resultado.get("ok") is True
    assert resultado.get("estado") == "device"
    assert any("connect" in " ".join(a) for a in rodados)


# ---------------------------------------------------------------- 0.95.18
# O print: "quando pedi para espelhar meu celular parou e apagou a tela; por
# consequência da tela apagada o jarvis foi desconectado". O comando montado era
#   scrcpy.exe -s 192.168.15.22:35461 --turn-screen-off
# `--turn-screen-off` apaga o painel mas NÃO impede o aparelho de dormir. Sem
# `--stay-awake` o celular dorme, a sessão do adb cai e a janela morre — a causa
# que o próprio dono apontou. A documentação do scrcpy diz o mesmo: "keep the
# phone awake with --stay-awake"; Wi-Fi "drops when phones sleep".

def test_espelhar_mantem_o_aparelho_acordado(monkeypatch):
    """Dormir derruba a conexão — mas em Wi-Fi o remédio não é `--stay-awake`.

    0.99.15 — este teste cobrava `--turn-screen-off` **e** `--stay-awake`, e o
    dono viu as duas falharem juntas: a tela apagou (por nossa causa) e o
    `--stay-awake` não segura nada em TCP/IP, porque a documentação do scrcpy
    diz que ele "has no effect if the device is not plugged in". Em Wi-Fi, o que
    existe é `--keep-active` mais o ajuste `stay_on_while_plugged_in` no aparelho.
    """
    from server import celular

    monkeypatch.setattr(
        celular, "estado",
        lambda *, rodar=None: {"aparelhos": [{"serial": "192.168.15.22:1", "estado": "device"}]},
    )
    monkeypatch.setattr(celular, "ferramentas", lambda: {"scrcpy": r"C:\scrcpy.exe"})
    monkeypatch.setattr(celular, "_exigir_ligado", lambda: None)
    monkeypatch.setattr(celular, "_manter_acordado_no_wifi", lambda *a, **k: {"ok": True})

    aberto = {}
    celular.espelhar(rodar=lambda *a: (0, "", ""), abrir=lambda args: aberto.update(args=args))
    assert "--turn-screen-off" not in aberto["args"], (
        "o programa apagou a tela do dono sozinho — foi exatamente a queixa dele"
    )
    assert "--keep-active" in aberto["args"], (
        "sem keep-active e sem stay-awake (inútil em Wi-Fi), o aparelho dorme, "
        "o adb cai e o espelhamento fecha sozinho"
    )


def test_espelhar_sem_apagar_a_tela_tambem_fica_acordado(monkeypatch):
    """Dormir derruba a conexão com ou sem `--turn-screen-off`."""
    from server import celular

    monkeypatch.setattr(
        celular, "estado",
        lambda *, rodar=None: {"aparelhos": [{"serial": "192.168.15.22:1", "estado": "device"}]},
    )
    monkeypatch.setattr(celular, "ferramentas", lambda: {"scrcpy": r"C:\scrcpy.exe"})
    monkeypatch.setattr(celular, "_exigir_ligado", lambda: None)

    aberto = {}
    celular.espelhar(desligar_painel=False, rodar=lambda *a: (0, "", ""), abrir=lambda args: aberto.update(args=args))
    assert "--turn-screen-off" not in aberto["args"]
    # 0.99.15 — este aparelho está por rede (`192.168.15.22:1`), e em TCP/IP o
    # `--stay-awake` não faz nada (a documentação do scrcpy é explícita). Quem
    # mantém vivo ali é o `--keep-active`.
    assert "--stay-awake" not in aberto["args"]
    assert "--keep-active" in aberto["args"]


def test_descobrir_prefere_a_conexao_que_ja_esta_viva(monkeypatch):
    """O print mostrou `:35461` e, um minuto depois, `:45727` — porta nova.

    Cada `descobrir` conectava de novo, e o `adb` **acumula** conexões: o mesmo
    aparelho passa a aparecer em duas portas, e o scrcpy escolhe uma delas sem
    saber qual está viva. Conectar de novo o que já está conectado é o que
    multiplica as sessões.
    """
    from server import sem_fio

    monkeypatch.setattr(
        sem_fio, "_servicos_mdns",
        lambda **k: [{"nome": "adb-X", "endereco": "192.168.15.22:45727"}],
    )
    monkeypatch.setattr(
        sem_fio, "aparelhos_conectados",
        lambda **k: [
            {"serial": "192.168.15.22:35461", "estado": "device"},
            {"serial": "192.168.15.22:45727", "estado": "offline"},
        ],
    )
    rodados = []

    def rodar_falso(argumentos):
        rodados.append(argumentos)
        return (0, "connected", "")

    resultado = sem_fio.descobrir(rodar=rodar_falso)
    assert resultado.get("ok") is True
    assert resultado.get("serial") == "192.168.15.22:35461", (
        "conectou na porta nova em vez de usar a que já estava viva"
    )
    assert resultado.get("ja_estava") is True


def test_descobrir_limpa_conexao_morta_antes_de_procurar(monkeypatch):
    """Conexão `offline` do mesmo aparelho ocupa lugar e confunde o scrcpy."""
    from server import sem_fio

    # A lista muda depois do `connect` — é o que o `adb` real faz. Devolver
    # sempre a mesma lista deixava o teste impossível de passar: o aparelho
    # recém-conectado nunca aparecia.
    estado = {"conectado": False}
    monkeypatch.setattr(
        sem_fio, "aparelhos_conectados",
        lambda **k: (
            [{"serial": "192.168.15.22:22222", "estado": "device"}]
            if estado["conectado"]
            else [{"serial": "192.168.15.22:11111", "estado": "offline"}]
        ),
    )
    monkeypatch.setattr(sem_fio, "_servicos_mdns", lambda **k: [{"nome": "adb-X", "endereco": "192.168.15.22:22222"}])
    monkeypatch.setattr(sem_fio.anatomia, "_adb", lambda: "adb", raising=False)

    comandos = []

    def rodar_falso(argumentos):
        comandos.append(argumentos)
        verbo = argumentos[1] if len(argumentos) > 1 else ""
        # 0.99.7 — o `devices` também é chamado, e devolver "connected to" para
        # ele é devolver lixo: o aparelho tem de aparecer como `device` para a
        # conexão contar como feita.
        if verbo == "devices":
            return (0, "List of devices attached\n192.168.15.22:22222\tdevice\n", "")
        if verbo == "connect":
            estado["conectado"] = True
            return (0, "connected to 192.168.15.22:22222", "")
        return (0, "", "")

    resultado = sem_fio.descobrir(rodar=rodar_falso)
    assert resultado.get("ok") is True
    assert any("disconnect" in c and "11111" in " ".join(c) for c in comandos), (
        "deixou a conexão morta ocupando entrada; é o que faz o scrcpy recusar"
    )
    assert resultado.get("serial") == "192.168.15.22:22222"


# ------------------------------------------- escrita travada (0.99.2)

def test_extrair_troca_o_arquivo_em_vez_de_truncar(tmp_path):
    """Tentativa interrompida deixava `adb.exe` truncado e o erro se repetia.

    O `open("wb")` trunca ANTES de escrever: um arquivo em uso (ou pela metade de
    uma tentativa anterior) recebia `Permission denied` para sempre. Escrever ao
    lado e trocar resolve os dois casos.
    """
    import zipfile

    from server import celular

    origem = tmp_path / "p.zip"
    with zipfile.ZipFile(origem, "w") as pacote:
        pacote.writestr("platform-tools/adb.exe", b"conteudo-novo-completo")
    destino = tmp_path / "destino"
    (destino / "plat" / "platform-tools").mkdir(parents=True)
    # o arquivo já existe, truncado (como uma tentativa interrompida deixaria)
    alvo = destino / "plat" / "platform-tools" / "adb.exe"
    alvo.write_bytes(b"x")

    celular._extrair(origem, destino / "plat")
    assert alvo.read_bytes() == b"conteudo-novo-completo"


def test_extrair_nao_deixa_arquivo_pela_metade_quando_falha(tmp_path, monkeypatch):
    """Se a escrita falhar, o original continua íntegro — não vira lixo."""
    import zipfile

    from server import celular

    origem = tmp_path / "p.zip"
    with zipfile.ZipFile(origem, "w") as pacote:
        pacote.writestr("platform-tools/adb.exe", b"novo")
    destino = tmp_path / "d"
    (destino / "platform-tools").mkdir(parents=True)
    alvo = destino / "platform-tools" / "adb.exe"
    alvo.write_bytes(b"antigo-inteiro")

    def recusa(origem_arquivo, alvo_arquivo):  # noqa: ANN001
        raise PermissionError(13, "Permission denied")

    monkeypatch.setattr(celular.os, "replace", recusa)
    with pytest.raises(celular.CelularError) as erro:
        celular._extrair(origem, destino)
    assert alvo.read_bytes() == b"antigo-inteiro", "o arquivo bom foi destruído"
    assert "em uso" in str(erro.value)
    assert not list(destino.rglob("*.novo")), "sobrou arquivo temporário no disco"


def test_erro_de_permissao_diz_como_soltar_o_adb():
    """`Errno 13` sozinho não diz nada; a mensagem tem de dar a saída."""
    from server import celular

    texto = celular._como_soltar(PermissionError(13, "Permission denied"))
    assert "em uso" in texto
    assert "kill-server" in texto
    assert "5037" in texto
    assert "preparar celular" in texto
    assert "íntegro" in texto, "o dono precisa saber que nada foi corrompido"


def test_outro_erro_nao_e_vestido_de_permissao():
    """Erro que não é de arquivo travado passa como está, sem inventar causa."""
    from server import celular

    assert celular._como_soltar(ValueError("zip corrompido")) == "zip corrompido"


def test_preparar_nao_baixa_se_o_adb_ja_responde(monkeypatch, tmp_path):
    """Baixar 90 MB por cima de um `adb` que funciona é o desperdício que travou.

    O dono viu `Permission denied` ao escrever um `adb.exe` que **já existia**.
    Se o que está lá responde `version`, não há o que instalar.
    """
    from server import celular

    monkeypatch.setenv("JARVIS_HOST_CELULAR", "1")
    monkeypatch.setattr(celular, "ferramentas", lambda: {"adb": "C:\\adb.exe", "scrcpy": "C:\\scrcpy.exe"})
    monkeypatch.setattr(
        celular, "_rodar",
        lambda argumentos, timeout=30: (0, "Android Debug Bridge version 1.0.41\nVersion 35.0.2", ""),
    )
    chamou = []
    resultado = celular.preparar(baixar=lambda url, autorizacao="": chamou.append(url) or {})
    assert resultado.get("ja_estava") is True
    assert resultado["baixados"] == []
    assert chamou == [], "não podia baixar nada"
    assert "já estavam instaladas" in resultado["resposta"]


def test_adb_que_existe_mas_nao_responde_conta_como_quebrado(monkeypatch):
    """`adb.exe` truncado existe e não roda: presença não é funcionamento."""
    from server import celular

    monkeypatch.setattr(celular, "ferramentas", lambda: {"adb": "C:\\adb.exe", "scrcpy": "C:\\scrcpy.exe"})
    monkeypatch.setattr(celular, "_rodar", lambda argumentos, timeout=30: (1, "", "não é um aplicativo válido"))
    assert celular._ja_instalado().get("tudo") is not True


def test_sem_scrcpy_nao_considera_pronto(monkeypatch):
    from server import celular

    monkeypatch.setattr(celular, "ferramentas", lambda: {"adb": "C:\\adb.exe", "scrcpy": ""})
    monkeypatch.setattr(celular, "_rodar", lambda argumentos, timeout=30: (0, "Android Debug Bridge version", ""))
    assert celular._ja_instalado().get("tudo") is not True

def test_versao_do_scrcpy_le_a_pasta_do_windows():
    """`D:\\...\\scrcpy-win64-v3.3.1\\scrcpy.exe` → (3, 3, 1).

    O caminho é do Windows mesmo quando o teste roda em Linux — por isso
    `PureWindowsPath`. Com `Path` simples a versão saía `None` e o aviso de
    tela preta nunca aparecia.
    """
    from server import celular

    assert celular.versao_do_scrcpy(r"D:\JARVIS\ferramentas\scrcpy\scrcpy-win64-v3.3.1\scrcpy.exe") == (3, 3, 1)
    assert celular.versao_do_scrcpy(r"C:\x\scrcpy-win64-v5.0.1\scrcpy.exe") == (5, 0, 1)


def test_android_16_com_scrcpy_velho_avisa_na_tela():
    """Android 16 + scrcpy 3.3.1 = janela preta. O dono precisa saber o motivo."""
    from server import celular

    props = {"ro.build.version.release": "16"}
    assert celular._android_16_ou_mais(props) is True
    assert celular._android_16_ou_mais({"ro.build.version.release": "15"}) is False
    assert celular._SCRCPY_MINIMO_ANDROID_16 == (3, 3, 4)


def test_preparar_atualiza_o_scrcpy_velho_sem_baixar_o_adb(monkeypatch, tmp_path):
    """O caso do dono: scrcpy 3.3.1 instalado, Android 16, janela preta.

    `_ja_instalado` dizia "tudo pronto" só porque o `scrcpy.exe` existia. O dono
    pedia "preparar celular", recebia "já estavam instaladas" e a tela continuava
    preta para sempre. Agora a versão é medida: velha → baixa só o scrcpy.
    """
    from server import celular

    monkeypatch.setenv("JARVIS_HOST_CELULAR", "1")
    monkeypatch.setattr(
        celular, "ferramentas",
        lambda: {
            "adb": r"D:\JARVIS\ferramentas\platform-tools\adb.exe",
            "scrcpy": r"D:\JARVIS\ferramentas\scrcpy\scrcpy-win64-v3.3.1\scrcpy.exe",
        },
    )
    monkeypatch.setattr(
        celular, "_rodar",
        lambda argumentos, timeout=30: (0, "Android Debug Bridge version 1.0.41", ""),
    )

    assert celular._ja_instalado().get("tudo") is not True, "scrcpy 3.3.1 não é 'pronto'"

    zip_do_scrcpy = tmp_path / "scrcpy-win64-v5.0.1.zip"
    zip_do_scrcpy.write_bytes(b"PK\x03\x04")
    pedidos: list[str] = []

    def baixar(url: str, autorizacao: str = "") -> dict:
        pedidos.append(url)
        # devolve o zip do scrcpy, nunca o do platform-tools
        return {"download": {"arquivo": str(zip_do_scrcpy)}}

    def extrair(caminho, destino):
        # simula a extração: o executável novo aparece com a pasta certa
        nova = destino / "scrcpy" / "scrcpy-win64-v5.0.1"
        nova.mkdir(parents=True, exist_ok=True)
        (nova / "scrcpy.exe").write_bytes(b"MZ")
        return str(nova)

    # O "disco" só troca de versão depois que a extração roda: antes disso o
    # `preparar` tem de ver a 3.3.1 e decidir baixar.
    instalado = {"scrcpy": r"D:\JARVIS\ferramentas\scrcpy\scrcpy-win64-v3.3.1\scrcpy.exe"}

    def extrair_de_verdade(caminho, destino):
        instalado["scrcpy"] = str(extrair(caminho, destino)) + r"\scrcpy.exe"
        return destino

    monkeypatch.setattr(celular, "_extrair", extrair_de_verdade)
    monkeypatch.setattr(celular, "normalizar", lambda nome, executaveis: None)
    monkeypatch.setattr(
        celular, "ferramentas",
        lambda: {
            "adb": r"D:\JARVIS\ferramentas\platform-tools\adb.exe",
            "scrcpy": instalado["scrcpy"],
            "completo": True, "faltando": [], "ligado": True, "pasta": str(tmp_path),
        },
    )

    resultado = celular.preparar(
        baixar=baixar,
        resolver_scrcpy=lambda: {"url": "https://exemplo/scrcpy.zip", "nome": "scrcpy-win64-v5.0.1.zip"},
    )

    assert len(pedidos) == 1, f"baixou coisas demais: {pedidos}"
    assert "scrcpy" in pedidos[0]
    assert "5.0.1" in resultado["resposta"], resultado["resposta"]


def test_atualizar_apaga_a_pasta_velha_do_scrcpy(monkeypatch, tmp_path):
    """Duas pastas de scrcpy = 25 MB no pendrive e o risco de rodar a velha.

    A pasta nova **nunca** pode ser apagada; a velha some.
    """
    from server import celular

    monkeypatch.setattr(celular, "pasta_ferramentas", lambda: tmp_path)
    raiz = tmp_path / "scrcpy"
    for versao in ("3.3.1", "5.0.1"):
        pasta = raiz / f"scrcpy-win64-v{versao}"
        pasta.mkdir(parents=True)
        (pasta / "scrcpy.exe").write_bytes(b"MZ")

    celular._apagar_scrcpy_antigo(str(raiz / "scrcpy-win64-v5.0.1" / "scrcpy.exe"))

    sobrou = sorted(p.name for p in raiz.iterdir())
    assert sobrou == ["scrcpy-win64-v5.0.1"], sobrou


def test_achar_escolhe_a_versao_mais_nova_do_scrcpy(monkeypatch, tmp_path):
    """`v3.3.1` vem antes de `v5.0.1` no alfabeto — e isso manteria a janela preta."""
    from server import celular

    monkeypatch.setattr(celular, "pasta_ferramentas", lambda: tmp_path)
    monkeypatch.setattr(celular.shutil, "which", lambda nome: None)
    for versao in ("3.3.1", "5.0.1"):
        pasta = tmp_path / "scrcpy" / f"scrcpy-win64-v{versao}"
        pasta.mkdir(parents=True)
        (pasta / "scrcpy.exe").write_bytes(b"MZ")

    achado = celular._achar(("scrcpy.exe",))
    assert "v5.0.1" in str(achado), achado


def test_pasta_plana_do_scrcpy_e_substituida_pela_versao_nova(monkeypatch, tmp_path):
    """O layout real do dono, lido da tela: `ferramentas/scrcpy/scrcpy.exe`.

    Sem pasta de versão no caminho. O zip novo extrai em
    `scrcpy-win64-v5.0.1/` **ao lado**, e `normalizar` devolvia o `destino`
    porque ele já existia — o 5.0.1 nunca entrava em uso. O dono atualizaria,
    leria "atualizado" na tela e continuaria na 3.3.1, com a janela preta.
    """
    from server import celular

    monkeypatch.setattr(celular.shutil, "which", lambda nome: None)
    monkeypatch.setattr(celular, "pasta_ferramentas", lambda: tmp_path)
    plana = tmp_path / "scrcpy"
    plana.mkdir()
    (plana / "scrcpy.exe").write_bytes(b"3.3.1")

    celular.normalizar("scrcpy", ("scrcpy.exe",))
    assert (plana / "scrcpy.exe").read_bytes() == b"3.3.1", "sem versão nova, nada muda"

    nova = tmp_path / "scrcpy-win64-v5.0.1"
    nova.mkdir()
    (nova / "scrcpy.exe").write_bytes(b"5.0.1")

    destino = celular.normalizar("scrcpy", ("scrcpy.exe",))
    # 0.99.25 — o destino passa a ser a pasta **com versão no nome**: renomear
    # para `scrcpy/` apagava a única medida que não dependia de executar nada.
    assert destino == nova, destino
    assert (nova / "scrcpy.exe").read_bytes() == b"5.0.1", "a plana velha continuou em uso"
    assert not plana.exists(), "a pasta plana velha devia ter saído do caminho"
    assert celular._achar(("scrcpy.exe",)) == nova / "scrcpy.exe"


def test_achar_prefere_versao_medida_a_pasta_plana(monkeypatch, tmp_path):
    """Pasta plana é mais curta — ganhava por tamanho de caminho, não por versão."""
    from server import celular

    monkeypatch.setattr(celular.shutil, "which", lambda nome: None)
    monkeypatch.setattr(celular, "pasta_ferramentas", lambda: tmp_path)
    plana = tmp_path / "scrcpy"
    plana.mkdir()
    (plana / "scrcpy.exe").write_bytes(b"MZ")
    nova = tmp_path / "scrcpy-win64-v5.0.1"
    nova.mkdir()
    (nova / "scrcpy.exe").write_bytes(b"MZ")

    assert "v5.0.1" in str(celular._achar(("scrcpy.exe",)))


def test_layout_plano_sem_versao_no_nome_ainda_e_medido_pelo_version(monkeypatch, tmp_path):
    """O caminho do dono: `storage\\ferramentas\\scrcpy\\scrcpy.exe`, sem `vX.Y.Z`.

    A pasta não diz a versão, então ela tem de vir do `--version`. Se não vier,
    o JARVIS não pode fingir que sabe — e por isso o teste também confere que
    um scrcpy que não abre devolve `None` (e não uma versão inventada).
    """
    from server import celular

    caminho = str(tmp_path / "ferramentas" / "scrcpy" / "scrcpy.exe")
    lida = celular.versao_do_scrcpy(
        caminho, rodar=lambda a: (0, "scrcpy 3.3.1 <https://github.com/Genymobile/scrcpy>", "")
    )
    assert lida == (3, 3, 1)

    quebrado = celular.versao_do_scrcpy(caminho, rodar=lambda a: (1, "", "não abre"))
    assert quebrado is None, "versão não medida não pode virar número"

    assert celular._versao_pelo_nome(caminho) is None, "pasta plana não tem versão no nome"


def test_preparar_nao_apaga_a_versao_do_nome_da_pasta(monkeypatch, tmp_path):
    """O ciclo que deixou a janela preta na tela do dono (0.99.25).

    1. `scrcpy-win64-v3.3.1/` → `preparar` renomeia para `scrcpy/` (nome canônico);
    2. a versão **some do caminho** e só existe se o `--version` responder;
    3. o `--version` não respondeu → versão `None` → o código tratava como boa;
    4. `espelhar` abria e a janela vinha preta — de novo, depois de "atualizado".

    O nome canônico só serve para achar o executável. Ele não pode custar a
    única medida que funcionava sem executar nada.
    """
    from server import celular

    monkeypatch.setattr(celular.shutil, "which", lambda nome: None)
    monkeypatch.setattr(celular, "pasta_ferramentas", lambda: tmp_path)
    versionada = tmp_path / "scrcpy-win64-v3.3.1"
    versionada.mkdir()
    (versionada / "scrcpy.exe").write_bytes(b"MZ")

    destino = celular.normalizar("scrcpy", ("scrcpy.exe",))

    assert destino is not None
    assert "v3.3.1" in destino.name, f"a versão sumiu do caminho: {destino}"
    assert celular._versao_pelo_nome(str(destino / "scrcpy.exe")) == (3, 3, 1)
    assert not (tmp_path / "scrcpy").exists()


def test_espelhar_recusa_quando_nao_consegue_medir_a_versao(monkeypatch, tmp_path):
    monkeypatch.setenv("JARVIS_HOST_CELULAR", "1")
    """Não saber a versão não é o mesmo que saber que ela está boa.

    O dono viu a janela preta **depois** de atualizar justamente porque "não sei"
    caía no caminho de "pode abrir". No Android 16 a aposta custa uma tela preta.
    """
    from server import celular

    monkeypatch.setattr(celular, "ferramentas", lambda: {
        "scrcpy": str(tmp_path / "scrcpy" / "scrcpy.exe"),
        "adb": "adb", "completo": True, "faltando": [], "ligado": True, "pasta": str(tmp_path),
    })
    monkeypatch.setattr(celular, "estado", lambda **k: {"aparelhos": [
        {"serial": "192.168.15.22:36907", "estado": "device", "model": "SM_A346M"},
    ]})
    monkeypatch.setattr(celular, "_manter_acordado_no_wifi", lambda *a, **k: {"ok": True})
    monkeypatch.setattr(celular, "versao_do_scrcpy", lambda *a, **k: None)
    monkeypatch.setattr(celular, "_ler_propriedades_do_aparelho", lambda *a, **k: {
        "ro.build.version.release": "16"
    })
    abertos: list[list[str]] = []
    monkeypatch.setattr(celular.subprocess, "Popen", lambda a, **k: abertos.append(a))

    resultado = celular.espelhar(rodar=lambda a: (0, "", ""))

    assert resultado["ok"] is False
    assert resultado["precisa_atualizar_o_scrcpy"] is True
    assert abertos == [], "abriu a janela sem saber a versão"
    assert "não consegui medir" in resultado["motivo"].lower()


def test_espelhar_abre_normal_quando_a_versao_medida_e_boa(monkeypatch, tmp_path):
    monkeypatch.setenv("JARVIS_HOST_CELULAR", "1")
    """A recusa tem de ser estreita: versão boa e Android 16 abre normalmente."""
    from server import celular

    monkeypatch.setattr(celular, "ferramentas", lambda: {
        "scrcpy": str(tmp_path / "scrcpy" / "scrcpy.exe"),
        "adb": "adb", "completo": True, "faltando": [], "ligado": True, "pasta": str(tmp_path),
    })
    monkeypatch.setattr(celular, "estado", lambda **k: {"aparelhos": [
        {"serial": "192.168.15.22:36907", "estado": "device", "model": "SM_A346M"},
    ]})
    monkeypatch.setattr(celular, "_manter_acordado_no_wifi", lambda *a, **k: {"ok": True})
    monkeypatch.setattr(celular, "versao_do_scrcpy", lambda *a, **k: (5, 0, 1))
    monkeypatch.setattr(celular, "_ler_propriedades_do_aparelho", lambda *a, **k: {
        "ro.build.version.release": "16"
    })
    abertos: list[list[str]] = []
    monkeypatch.setattr(celular.subprocess, "Popen", lambda a, **k: abertos.append(a))

    resultado = celular.espelhar(rodar=lambda a: (0, "", ""))

    # A resposta de sucesso não traz "ok": o critério é a janela ter sido aberta.
    assert resultado.get("ok") is not False, resultado.get("motivo")
    assert resultado.get("aberto") is True
    assert len(abertos) == 1


def test_ferramentas_nao_executa_o_scrcpy(monkeypatch, tmp_path):
    """A página morreu com "A skill excedeu o tempo limite" por causa disto.

    `ferramentas()` é chamada dezoito vezes por leitura de estado. Quando a
    medição da versão passou a morar lá dentro, cada chamada virou um processo
    do `scrcpy --version` — e no Windows isso custa centenas de ms (antivírus
    escaneia o executável). A tela estourou o limite da skill.

    Regra: leitura de estado **nunca** executa nada.
    """
    from server import celular

    monkeypatch.setattr(celular, "pasta_ferramentas", lambda: tmp_path)
    monkeypatch.setattr(celular.shutil, "which", lambda nome: None)
    monkeypatch.setattr(celular, "_CACHE_VERSAO", {}, raising=False)
    pasta = tmp_path / "scrcpy"
    pasta.mkdir()
    (pasta / "scrcpy.exe").write_bytes(b"MZ")

    def nao_podia(argumentos, timeout=30):
        raise AssertionError(f"ferramentas() executou: {argumentos}")

    monkeypatch.setattr(celular, "_rodar", nao_podia)

    for _ in range(18):
        estado = celular.ferramentas()
    assert estado["scrcpy"], "o executável tem de ser achado mesmo sem executar"


def test_versao_e_medida_uma_vez_e_fica_em_cache(monkeypatch, tmp_path):
    """Medir de propósito é uma execução; depois disso, zero."""
    from server import celular

    monkeypatch.setattr(celular, "pasta_ferramentas", lambda: tmp_path)
    monkeypatch.setattr(celular.shutil, "which", lambda nome: None)
    monkeypatch.setattr(celular, "_CACHE_VERSAO", {}, raising=False)
    pasta = tmp_path / "scrcpy"
    pasta.mkdir()
    (pasta / "scrcpy.exe").write_bytes(b"MZ")
    executou: list[list[str]] = []

    def rodar(argumentos, timeout=30):
        executou.append(argumentos)
        return (0, "scrcpy 3.3.1 <https://github.com/Genymobile/scrcpy>", "")

    monkeypatch.setattr(celular, "_rodar", rodar)

    assert celular.medir_versao_do_scrcpy() == (3, 3, 1)
    assert len(executou) == 1
    assert celular.medir_versao_do_scrcpy() == (3, 3, 1)
    assert len(executou) == 1, "mediu de novo o mesmo arquivo"

    # agora a tela lê sem executar nada, e o número aparece
    estado = celular.ferramentas()
    assert estado["versao_scrcpy"] == "3.3.1"
    assert estado["scrcpy_suporta_android_16"] is False
    assert len(executou) == 1


def test_cache_expira_quando_o_arquivo_muda(monkeypatch, tmp_path):
    """Atualizar o scrcpy tem de refletir sem reiniciar o JARVIS."""
    from server import celular
    import os

    monkeypatch.setattr(celular, "_CACHE_VERSAO", {}, raising=False)
    exe = tmp_path / "scrcpy.exe"
    exe.write_bytes(b"MZ")
    respostas = iter([(0, "scrcpy 3.3.1 <x>", ""), (0, "scrcpy 5.0.1 <x>", "")])
    monkeypatch.setattr(celular, "_rodar", lambda a, timeout=30: next(respostas))

    assert celular.versao_do_scrcpy(str(exe)) == (3, 3, 1)
    # o arquivo novo chega: mtime muda
    exe.write_bytes(b"MZ NOVO")
    os.utime(exe, (1_800_000_000, 1_800_000_000))
    assert celular.versao_do_scrcpy(str(exe)) == (5, 0, 1)


def test_a_falha_de_medicao_nao_fica_guardada_para_sempre(monkeypatch, tmp_path):
    """O defeito que fez a tela do dono ficar **sem** a linha da versão.

    A primeira medição acontece quando o antivírus está escaneando o executável
    recém-baixado — ela estoura. Guardar esse `None` no cache (achando que era
    "medido") colava a falha no arquivo para sempre, porque a data dele não
    muda. Daí: a tela mostrava "scrcpy" sem número, e o `espelhar` recusava
    sempre por "não consegui medir" — mesmo com o scrcpy são.

    Falha é transitória e não se guarda; sucesso, sim.
    """
    from server import celular

    caminho = tmp_path / "scrcpy" / "scrcpy.exe"
    caminho.parent.mkdir(parents=True)
    caminho.write_bytes(b"MZ")

    tentativas = {"n": 0}

    def rodar(argumentos, timeout=45):
        tentativas["n"] += 1
        if tentativas["n"] == 1:
            raise celular.CelularError("passou de 15s e foi interrompido")
        return 0, "scrcpy 3.3.1 <https://github.com/Genymobile/scrcpy>", ""

    monkeypatch.setattr(celular, "_rodar", rodar)
    celular._CACHE_VERSAO.clear()

    assert celular._medir_uma_vez(str(caminho)) is None, "a primeira falhou"
    assert str(caminho) not in celular._CACHE_VERSAO, "guardou a falha no cache"
    assert celular._medir_uma_vez(str(caminho)) == (3, 3, 1), (
        "a segunda tentativa tem de medir de novo — o arquivo agora responde"
    )
    assert tentativas["n"] == 2
    # O sucesso fica guardado: a terceira não executa nada.
    assert celular._medir_uma_vez(str(caminho)) == (3, 3, 1)
    assert tentativas["n"] == 2
    celular._CACHE_VERSAO.clear()


def test_espelhar_recusa_scrcpy_velho_mesmo_sem_ler_o_android(monkeypatch, tmp_path):
    """O toast do dono: *"Abri o espelhamento — ... --video-codec h265 --keep-active"*.

    O scrcpy era 3.3.1 e o aparelho Android 16, mas a leitura do Android
    (`getprop`) falhou naquele instante. A recusa exigia as **duas** medidas no
    mesmo pedido e desabou; a janela preta abriu de novo.

    O Android já tinha sido lido antes (é o mesmo aparelho, `192.168.15.22`):
    essa resposta é lembrada, e o `getprop` que falha agora não apaga o que já
    se sabia.
    """
    monkeypatch.setenv("JARVIS_HOST_CELULAR", "1")
    from server import celular

    monkeypatch.setattr(celular, "ferramentas", lambda: {
        "scrcpy": str(tmp_path / "scrcpy" / "scrcpy.exe"),
        "adb": "adb", "completo": True, "faltando": [], "ligado": True, "pasta": str(tmp_path),
    })
    monkeypatch.setattr(celular, "estado", lambda **k: {"aparelhos": [
        {"serial": "192.168.15.22:38413", "estado": "device", "model": "SM_A346M"},
    ]})
    monkeypatch.setattr(celular, "_manter_acordado_no_wifi", lambda *a, **k: {"ok": True})
    monkeypatch.setattr(celular, "versao_do_scrcpy", lambda *a, **k: (3, 3, 1))
    # O Android foi lido numa chamada anterior; agora a leitura estoura.
    celular._ANDROID_VISTO["192.168.15.22:38413"] = (0.0, "16")

    def explodir(*a, **k):
        raise celular.CelularError("getprop passou de 45s")

    monkeypatch.setattr(celular, "_ler_propriedades_do_aparelho", explodir)
    abertos: list[list[str]] = []
    monkeypatch.setattr(celular.subprocess, "Popen", lambda a, **k: abertos.append(a))

    resultado = celular.espelhar(rodar=lambda a: (0, "", ""))

    assert abertos == [], "abriu a janela preta de novo com o scrcpy 3.3.1"
    assert resultado["ok"] is False
    assert resultado["precisa_atualizar_o_scrcpy"] is True
    assert "3.3.1" in resultado["motivo"]
    assert "Android 16" in resultado["motivo"], "o aparelho é o mesmo: isso já era sabido"
    celular._ANDROID_VISTO.clear()


def test_espelhar_abre_em_aparelho_antigo_mesmo_sem_saber_a_versao(monkeypatch, tmp_path):
    """Estreiteza da recusa: "não sei a versão" só basta **no Android 16**.

    Num aparelho antigo a 3.3.1 funciona bem — recusar ali seria inventar
    defeito e travar o dono de aparelho velho. A recusa por versão
    desconhecida continua de pé (0.99.25), mas exige o Android medido.
    """
    monkeypatch.setenv("JARVIS_HOST_CELULAR", "1")
    from server import celular

    monkeypatch.setattr(celular, "ferramentas", lambda: {
        "scrcpy": str(tmp_path / "scrcpy" / "scrcpy.exe"),
        "adb": "adb", "completo": True, "faltando": [], "ligado": True, "pasta": str(tmp_path),
    })
    monkeypatch.setattr(celular, "estado", lambda **k: {"aparelhos": [
        {"serial": "192.168.15.22:38413", "estado": "device", "model": "SM_A346M"},
    ]})
    monkeypatch.setattr(celular, "_manter_acordado_no_wifi", lambda *a, **k: {"ok": True})
    monkeypatch.setattr(celular, "versao_do_scrcpy", lambda *a, **k: None)
    monkeypatch.setattr(celular, "_ler_propriedades_do_aparelho", lambda *a, **k: {
        "ro.build.version.release": "13"
    })
    celular._ANDROID_VISTO.clear()
    abertos: list[list[str]] = []
    monkeypatch.setattr(celular.subprocess, "Popen", lambda a, **k: abertos.append(a))

    resultado = celular.espelhar(rodar=lambda a: (0, "", ""))

    assert len(abertos) == 1, "Android 13 abre normalmente: não há janela preta a evitar"
    assert resultado["aberto"] is True


def test_a_versao_medida_no_espelhar_chega_a_tela(monkeypatch, tmp_path):
    """O dono recusava o espelhamento e a tela dizia "ainda não medi a versão".

    O `espelhar` media a versão para decidir (via `_rodar`) e jogava a medida
    fora; o `celular.status` tentava medir de novo, e se a segunda tentativa
    falhasse a tela ficava sem o número. A informação existia e não chegava
    aonde ele olha.
    """
    monkeypatch.setenv("JARVIS_HOST_CELULAR", "1")
    from server import celular

    caminho = tmp_path / "scrcpy" / "scrcpy.exe"
    caminho.parent.mkdir(parents=True)
    caminho.write_bytes(b"MZ")
    # `ferramentas()` **de verdade**, achando este arquivo: é justamente ele que
    # monta o que a tela lê (versão + "suporta o Android 16").
    monkeypatch.setattr(celular.shutil, "which", lambda nome: None)
    monkeypatch.setattr(celular, "pasta_ferramentas", lambda: tmp_path)
    (tmp_path / "platform-tools").mkdir()
    (tmp_path / "platform-tools" / "adb.exe").write_bytes(b"MZ")
    monkeypatch.setattr(celular, "estado", lambda **k: {"aparelhos": [
        {"serial": "192.168.15.22:38413", "estado": "device", "model": "SM_A346M"},
    ]})
    monkeypatch.setattr(celular, "_manter_acordado_no_wifi", lambda *a, **k: {"ok": True})
    monkeypatch.setattr(celular, "_ler_propriedades_do_aparelho", lambda *a, **k: {
        "ro.build.version.release": "16"
    })
    celular._CACHE_VERSAO.clear()

    def rodar(argumentos, timeout=45):
        if argumentos[0].endswith("scrcpy.exe"):
            return 0, "scrcpy 3.3.1 <https://github.com/Genymobile/scrcpy>", ""
        return 0, "", ""

    # `rodar is _rodar`: é o caminho do handler de verdade (o do teste acima não
    # pode envenenar o cache do módulo).
    salvo = celular._rodar
    celular._rodar = rodar
    try:
        resultado = celular.espelhar(rodar=celular._rodar, abrir=lambda a: None)
        assert resultado["ok"] is False
        assert celular.ferramentas()["versao_scrcpy"] == "3.3.1", (
            "a tela continua sem o número mesmo depois de medir no espelhar"
        )
        assert celular.ferramentas()["scrcpy_suporta_android_16"] is False
    finally:
        celular._rodar = salvo
        celular._CACHE_VERSAO.clear()


# Reproduz o console do dono **como ele era**: o erro em laço, não uma linha
# solta. Uma falha isolada o scrcpy supera e a imagem segue; o laço é a janela
# preta. (Foi por tratar as duas igual que a 0.99.29 fechou a janela boa.)
SAIDA_DO_CONSOLE_DO_DONO = (
    "INFO: Renderer: direct3d\n"
    "INFO: D3D11VA not available: the renderer is not Direct3D 11\n"
    "INFO: D3D11VA interop unavailable\n"
    "INFO: Interop: software\n"
    "INFO: Video decoding: software\n"
    "ERROR: Frame update failed\n"
    "ERROR: Frame update failed\n"
    "ERROR: Frame update failed\n"
    "ERROR: Frame update failed\n"
)


class ProcessoFalso:
    """Imita o `Popen` do scrcpy: `args` e um `stdout` iterável."""

    def __init__(self, argumentos, saida):
        self.args = argumentos
        self.stdout = iter(saida.splitlines(keepends=True))
        self.morto = False

    def kill(self):
        self.morto = True

    def poll(self):
        return None if not self.morto else 0


def test_o_jarvis_escuta_o_scrcpy_e_troca_o_renderizador(monkeypatch, tmp_path):
    """O console do dono (0.99.29), linha por linha:

        INFO: Renderer: direct3d
        INFO: D3D11VA not available: the renderer is not Direct3D 11
        INFO: Interop: software
        INFO: Video decoding: software
        ERROR: Frame update failed      <- em laço, janela preta

    Ele tinha atualizado (a versão aparecia na tela) e a janela continuou
    preta. Não era versão nem Android: o scrcpy escolheu o Direct3D 9 do
    Windows, que naquele PC não desenha o quadro decodificado.

    O JARVIS abria o processo e ia embora, sem ler nada: a resposta dizia
    "abri" e o dono ficava com a janela preta. Agora ele escuta e reabre com
    `--render-driver=opengl`.
    """
    monkeypatch.setenv("JARVIS_HOST_CELULAR", "1")
    from server import celular

    monkeypatch.setattr(celular, "ferramentas", lambda: {
        "scrcpy": str(tmp_path / "scrcpy" / "scrcpy.exe"),
        "adb": "adb", "completo": True, "faltando": [], "ligado": True, "pasta": str(tmp_path),
    })
    monkeypatch.setattr(celular, "estado", lambda **k: {"aparelhos": [
        {"serial": "192.168.15.22:38413", "estado": "device", "model": "SM_A346M"},
    ]})
    monkeypatch.setattr(celular, "_manter_acordado_no_wifi", lambda *a, **k: {"ok": True})
    monkeypatch.setattr(celular, "versao_do_scrcpy", lambda *a, **k: (5, 0, 1))
    monkeypatch.setattr(celular, "_ler_propriedades_do_aparelho", lambda *a, **k: {
        "ro.build.version.release": "16"
    })

    abertos: list[list[str]] = []
    processos: list[ProcessoFalso] = []

    def abrir(argumentos, **k):
        # Sem `--render-driver`, é o padrão do Windows: Direct3D 9, quadro falho.
        # Com OpenGL, a imagem aparece.
        falha = not any("--render-driver" in a for a in argumentos)
        processo = ProcessoFalso(argumentos, SAIDA_DO_CONSOLE_DO_DONO if falha else "INFO: Renderer: opengl\nINFO: Texture: 1080x2340\n")
        abertos.append(argumentos)
        processos.append(processo)
        return processo

    monkeypatch.setattr(celular.subprocess, "Popen", abrir)
    salvo = celular._rodar
    celular._rodar = lambda a, timeout=45: (0, "", "")
    try:
        resultado = celular.espelhar(rodar=celular._rodar, abrir=None)
    finally:
        celular._rodar = salvo

    assert resultado["aberto"] is True
    assert resultado["renderizador"] == "opengl", (
        "o JARVIS abriu com o renderizador que não desenha e não tentou o outro"
    )
    assert len(abertos) >= 2, f"não reabriu: {abertos}"
    assert any("--render-driver=opengl" in argumento for argumento in abertos[-1]), abertos[-1]
    assert "renderizador" in resultado["resposta"].lower(), (
        "a resposta não pode dizer só 'a janela deve aparecer' quando ela já veio preta"
    )
    # A primeira janela (que não desenhava) tem de ser fechada.
    assert processos[0].morto, "deixou aberta a janela preta do dono"


def test_quando_nenhum_renderizador_funciona_o_jarvis_diz_isso(monkeypatch, tmp_path):
    """Sem este caso, o JARVIS diria "abri" com a janela preta na tela."""
    monkeypatch.setenv("JARVIS_HOST_CELULAR", "1")
    from server import celular

    monkeypatch.setattr(celular, "ferramentas", lambda: {
        "scrcpy": str(tmp_path / "scrcpy" / "scrcpy.exe"),
        "adb": "adb", "completo": True, "faltando": [], "ligado": True, "pasta": str(tmp_path),
    })
    monkeypatch.setattr(celular, "estado", lambda **k: {"aparelhos": [
        {"serial": "192.168.15.22:38413", "estado": "device", "model": "SM_A346M"},
    ]})
    monkeypatch.setattr(celular, "_manter_acordado_no_wifi", lambda *a, **k: {"ok": True})
    monkeypatch.setattr(celular, "versao_do_scrcpy", lambda *a, **k: (5, 0, 1))
    monkeypatch.setattr(celular, "_ler_propriedades_do_aparelho", lambda *a, **k: {
        "ro.build.version.release": "16"
    })
    monkeypatch.setattr(celular.subprocess, "Popen",
                        lambda a, **k: ProcessoFalso(a, SAIDA_DO_CONSOLE_DO_DONO))
    salvo = celular._rodar
    celular._rodar = lambda a, timeout=45: (0, "", "")
    try:
        resultado = celular.espelhar(rodar=celular._rodar, abrir=None)
    finally:
        celular._rodar = salvo

    assert resultado["ok"] is False
    assert "Frame update failed" in resultado["saida"]
    assert "driver de vídeo" not in resultado["o_que_fazer"], (
        "mandar mexer no driver do PC por um erro do programa custa horas do dono"
    )
    assert "aparelho" in resultado["o_que_fazer"] or "celular" in resultado["o_que_fazer"]


# O console do dono com `--render-driver=opengl`: a imagem APARECEU. Repare que
# a linha `D3D11VA not available` continua ali — ela é informativa, não erro.
SAIDA_OPENGL_QUE_DESENHOU = """INFO: scrcpy 5.0.1
INFO: Renderer: opengl
INFO: D3D11VA not available: the renderer is not Direct3D 11
INFO: D3D11VA interop unavailable
INFO: OpenGL version: 4.6
INFO: Interop: software
INFO: Video decoding: software
INFO: Texture: 1080x2340
"""


def test_a_janela_que_desenha_nao_pode_ser_fechada(monkeypatch, tmp_path):
    """0.99.30 — o dono: "abriu imagens no segundo que gerei mas se fechou".

    A segunda janela (com `opengl`) **desenhou a imagem** e este código a
    matou. O motivo estava no console que ele já tinha mandado: a linha
    `D3D11VA not available` aparece também com `opengl`, e eu a tinha posto na
    lista de "renderizador ruim". Aos 3 s, o programa matava uma janela que
    estava funcionando perfeitamente — e ainda devolvia "não resolveu, atualize
    o driver de vídeo do PC", culpando a máquina dele por um erro meu.
    """
    monkeypatch.setenv("JARVIS_HOST_CELULAR", "1")
    from server import celular

    monkeypatch.setattr(celular, "ferramentas", lambda: {
        "scrcpy": str(tmp_path / "scrcpy" / "scrcpy.exe"),
        "adb": "adb", "completo": True, "faltando": [], "ligado": True, "pasta": str(tmp_path),
    })
    monkeypatch.setattr(celular, "estado", lambda **k: {"aparelhos": [
        {"serial": "192.168.15.22:38413", "estado": "device", "model": "SM_A346M"},
    ]})
    monkeypatch.setattr(celular, "_manter_acordado_no_wifi", lambda *a, **k: {"ok": True})
    monkeypatch.setattr(celular, "versao_do_scrcpy", lambda *a, **k: (5, 0, 1))
    monkeypatch.setattr(celular, "_ler_propriedades_do_aparelho", lambda *a, **k: {
        "ro.build.version.release": "16"
    })
    # Sem memória: é o primeiro clique, o programa ainda vai tentar o padrão.
    monkeypatch.setattr(celular, "_ler_renderizador_lembrado", lambda *a: "")
    guardados: list[str] = []
    monkeypatch.setattr(celular, "_lembrar_renderizador",
                        lambda _s, nome: guardados.append(nome))

    processos: list[ProcessoFalso] = []

    def abrir(argumentos, **k):
        # O padrão do Windows: Direct3D 9, quadro falho em laço.
        # Com `opengl`: o MESMO `D3D11VA not available`, e a imagem aparece.
        falha = not any("--render-driver" in a for a in argumentos)
        processo = ProcessoFalso(
            argumentos,
            SAIDA_DO_CONSOLE_DO_DONO if falha else SAIDA_OPENGL_QUE_DESENHOU,
        )
        processos.append(processo)
        return processo

    monkeypatch.setattr(celular.subprocess, "Popen", abrir)
    salvo = celular._rodar
    celular._rodar = lambda a, timeout=45: (0, "", "")
    try:
        resultado = celular.espelhar(rodar=celular._rodar, abrir=None)
    finally:
        celular._rodar = salvo

    assert resultado["aberto"] is True
    assert resultado["renderizador"] == "opengl"
    assert guardados == ["opengl"], "não lembrou o renderizador que desenhou"
    # A janela que desenhou tem de estar VIVA. Este é o defeito que o dono viu.
    assert processos[-1].morto is False, (
        "fechou a janela que estava mostrando a imagem — foi exatamente o que o dono viu"
    )
    # E a frase não pode culpar o driver de vídeo do PC.
    assert "driver de vídeo" not in json.dumps(resultado, ensure_ascii=False), resultado


def test_o_renderizador_que_desenha_fica_lembrado(monkeypatch, tmp_path):
    """Abrir direto com o que funciona: sem 3 s de janela preta a cada clique."""
    monkeypatch.setenv("JARVIS_HOST_CELULAR", "1")
    from server import celular

    guardado: dict[str, str] = {}
    monkeypatch.setattr(celular, "_ler_renderizador_lembrado", lambda *a: guardado.get("nome", ""))
    monkeypatch.setattr(celular, "_lembrar_renderizador", lambda _s, nome: guardado.__setitem__("nome", nome))
    monkeypatch.setattr(celular, "_esquecer_renderizador", lambda *a: guardado.pop("nome", None))
    monkeypatch.setattr(celular, "ferramentas", lambda: {
        "scrcpy": str(tmp_path / "scrcpy" / "scrcpy.exe"),
        "adb": "adb", "completo": True, "faltando": [], "ligado": True, "pasta": str(tmp_path),
    })
    monkeypatch.setattr(celular, "estado", lambda **k: {"aparelhos": [
        {"serial": "192.168.15.22:38413", "estado": "device", "model": "SM_A346M"},
    ]})
    monkeypatch.setattr(celular, "_manter_acordado_no_wifi", lambda *a, **k: {"ok": True})
    monkeypatch.setattr(celular, "versao_do_scrcpy", lambda *a, **k: (5, 0, 1))
    monkeypatch.setattr(celular, "_ler_propriedades_do_aparelho", lambda *a, **k: {
        "ro.build.version.release": "16"
    })

    def abrir(argumentos, **k):
        # Primeiro clique: o padrão do Windows não desenha, o `opengl` desenha.
        falha = not any("--render-driver" in a for a in argumentos)
        return ProcessoFalso(
            argumentos, SAIDA_DO_CONSOLE_DO_DONO if falha else SAIDA_OPENGL_QUE_DESENHOU
        )

    monkeypatch.setattr(celular.subprocess, "Popen", abrir)
    salvo = celular._rodar
    celular._rodar = lambda a, timeout=45: (0, "", "")
    try:
        # 1º clique: não sabemos nada — ele descobre e guarda para a próxima.
        primeiro = celular.espelhar(rodar=celular._rodar, abrir=None)
        assert primeiro["aberto"] is True
        assert primeiro["renderizador"] == "opengl"
        assert guardado.get("nome") == "opengl", guardado

        # 2º clique: tem de sair já com `--render-driver=opengl`, sem tentativa.
        vistos: list[list[str]] = []

        def abrir2(argumentos, **k):
            vistos.append(list(argumentos))
            return ProcessoFalso(argumentos, SAIDA_OPENGL_QUE_DESENHOU)

        monkeypatch.setattr(celular.subprocess, "Popen", abrir2)
        segundo = celular.espelhar(rodar=celular._rodar, abrir=None)
    finally:
        celular._rodar = salvo
    assert segundo["aberto"] is True
    assert any("--render-driver=opengl" in a for a in vistos[0]), (
        "abriu de novo com o padrão do Windows sabendo que aqui é opengl: "
        f"{vistos[0]}"
    )
