"""0.104.0 — reconhecer o jogo e adaptar os controles (`jogo_no_celular`).

O que este arquivo prova, e o que ele **não** prova.

**Prova:** que o mapa salvo em disco só aceita pacote, tecla e ponto válidos e
sobrevive a um arquivo quebrado; que o JARVIS pega o app certo mesmo com o
teclado virtual na frente; que “aprender” só grava o ponto do app que estava na
tela; e que a sessão de jogo transforma **tecla em toque** no ponto aprendido —
um dedo por tecla, no máximo dez, com o gancho do Windows engolindo a tecla só
quando o jogo está na tela e a página do JARVIS não está em foco.

**Não prova:** que o Samsung do dono publica o toque, nem que o gancho de
teclado funciona no Windows dele. O `adb`, o `scrcpy-server` e o Windows dos
testes são de mentira. O que o dono confere no PC dele: a mira em cima da
imagem da tela do celular, o botão “Testar” de cada tecla e o “Testar o
teclado”.
"""

from __future__ import annotations

import json
import socket
import struct
import subprocess
import threading
import time
from pathlib import Path
from typing import Any

import pytest

from server import celular
from server import jogo_no_celular as jogo
from server import mapeamento
from server import teclado_do_pc
from server.tests.test_layout_do_jogo import tela_de_mentira
from server.tests.test_teclado_do_pc import _Win32Falso
from server.tests.test_toque_do_aparelho import _despejo

SERIAL = "192.168.15.22:39373"
JAR = "/data/local/tmp/scrcpy-server-jarvis-mapa.jar"
PACOTE = "com.jogo.luta"

EM_PE = (
    "  Display: mDisplayId=0\n"
    "    init=1080x2340 420dpi cur=1080x2340 app=1080x2340 rng=1080x1080-2340x2340\n"
    "    mCurrentRotation=ROTATION_0\n"
)
DEITADA = (
    "  Display: mDisplayId=0\n"
    "    init=1080x2340 420dpi cur=2340x1080 app=2340x1080 rng=1080x1080-2340x2340\n"
    "    mCurrentRotation=ROTATION_90\n"
)
FOCO_JOGO = (
    "  mCurrentFocus=Window{3f2a1b u0 com.jogo.luta/com.jogo.luta.MainActivity}\n"
    "  mFocusedApp=ActivityRecord{1a2b3c u0 com.jogo.luta/.MainActivity t42}\n"
)
FOCO_OUTRO = "  mCurrentFocus=Window{4d5e6f u0 com.whatsapp/com.whatsapp.HomeActivity}\n"
FOCO_TECLADO = (
    "  mCurrentFocus=Window{7a8b9c u0 com.google.android.inputmethod.latin/"
    "com.android.inputmethod.latin.LatinIME}\n"
    "  mFocusedApp=ActivityRecord{1a2b3c u0 com.jogo.luta/.MainActivity t42}\n"
)


# ── os dublês ────────────────────────────────────────────────────────────────
class _AdbFalso:
    """Um `adb` de mentira que sabe o que a sessão de jogo pergunta."""

    def __init__(
        self,
        *,
        janelas: list[str] | None = None,
        despejos: list[str] | None = None,
        dispositivos: str | None = None,
    ):
        self.janelas = janelas or [FOCO_JOGO + EM_PE]
        self.despejos = despejos or [_despejo()]
        # `""` é um aparelho nenhum ligado; `None` é o padrão com o celular.
        self.dispositivos = (
            f"{SERIAL}  device product:a34x model:SM_A346M"
            if dispositivos is None else dispositivos
        )
        self.comandos: list[list[str]] = []
        self.bolinha = "0"
        self.jar_no_aparelho = False
        self.jar_removido = False
        self.tunel_removido = False
        self._janelas_lidas = 0
        self._despejos_lidos = 0

    def __call__(self, argumentos, timeout=45):
        self.comandos.append(list(argumentos))
        cauda = list(argumentos[3:]) if argumentos[1:2] == ["-s"] else list(argumentos)

        # `cauda` é o que sobra depois do `adb -s <serial>`; para o `adb devices`
        # (sem `-s`) ela é o comando inteiro.
        if argumentos[1:2] == ["-s"]:
            cauda = list(argumentos[3:])
        elif argumentos[:1] == ["adb"]:
            cauda = list(argumentos[1:])
        else:
            cauda = list(argumentos)
        if argumentos[0].endswith(("scrcpy.exe", "scrcpy")) and "--version" in argumentos:
            return 0, "scrcpy 5.0.1", ""
        if cauda == ["devices", "-l"]:
            return 0, f"List of devices attached\n{self.dispositivos}\n", ""
        if cauda[:2] == ["shell", "ls"]:
            if not self.jar_no_aparelho:
                return 1, "", "No such file or directory"
            return 0, f"-rw-r--r-- 1 shell shell 123456 2026-10-23 12:00 {JAR}", ""
        if cauda[:1] == ["push"]:
            self.jar_no_aparelho = True
            return 0, "1 file pushed", ""
        if cauda[:1] == ["forward"]:
            if "--list" in cauda:
                return 0, f"{SERIAL} tcp:51234 localabstract:scrcpy_2aac2880\n", ""
            if "--remove" in cauda:
                self.tunel_removido = True
                return 0, "", ""
            return 0, "51234\n", ""
        if cauda[:2] == ["shell", "wm"]:
            return 0, "Physical size: 1080x2340", ""
        if cauda[:3] == ["shell", "dumpsys", "window"]:
            self._janelas_lidas += 1
            return 0, self.janelas[min(self._janelas_lidas - 1, len(self.janelas) - 1)], ""
        if cauda[:3] == ["shell", "dumpsys", "input"]:
            self._despejos_lidos += 1
            return 0, self.despejos[min(self._despejos_lidos - 1, len(self.despejos) - 1)], ""
        if cauda[:3] == ["shell", "dumpsys", "power"]:
            return 0, "Power Manager State:\n  mDirty=0\n  mWakefulness=Awake\n", ""
        if cauda[:3] == ["shell", "settings", "get"] and cauda[4] == "show_touches":
            return 0, self.bolinha, ""
        if cauda[:3] == ["shell", "settings", "put"] and cauda[4] == "show_touches":
            self.bolinha = cauda[5]
            return 0, "", ""
        if cauda[:2] == ["shell", "rm"]:
            self.jar_removido = True
            return 0, "", ""
        if cauda[:1] == ["get-state"]:
            return 0, "device\n", ""
        return 0, "", ""


class _ProcessoFalso:
    """O `adb shell` que roda o servidor de toque: PID na primeira linha."""

    def __init__(self, argumentos, saida="4321\n[server] INFO: Device: [samsung] SM-A346M\n", **k):
        self.args = argumentos
        self.stdout = iter(saida.splitlines(keepends=True))
        self.morto = False

    def poll(self):
        return None if not self.morto else 0

    def kill(self):
        self.morto = True


class _Relogio:
    """Um relógio que anda `passo` por chamada: os testes não esperam nada."""

    def __init__(self, passo: float = 0.1):
        self.t = 0.0
        self.passo = passo
        self._trava = threading.Lock()

    def __call__(self) -> float:
        with self._trava:
            self.t += self.passo
            return self.t


def _esperar(condicao, limite: float = 3.0) -> bool:
    fim = time.monotonic() + limite
    while time.monotonic() < fim:
        if condicao():
            return True
        time.sleep(0.01)
    return False


def _toque(dados: bytes) -> tuple[int, int, int, int, int]:
    """Ação, ponteiro, x, y, largura — dos 32 bytes do toque."""
    _tipo, acao, ponteiro, x, y, largura, _altura, _pressao, _botao, _botoes = struct.unpack(
        mapeamento.FORMATO_DO_TOQUE, dados
    )
    return acao, ponteiro, x, y, largura


@pytest.fixture(autouse=True)
def _sem_sessao_global():
    """Nenhum teste deixa a sessão de jogo ou o ponto pendente para o outro."""
    jogo._PONTO_PENDENTE.clear()
    yield
    jogo.desligar()
    jogo._SESSAO = None
    jogo._PONTO_PENDENTE.clear()


@pytest.fixture
def sem_aparelho(monkeypatch, tmp_path: Path):
    """O `celular` sem aparelho: `adb` e `scrcpy` instalados, nada conectado."""
    scrcpy = tmp_path / "scrcpy.exe"
    scrcpy.write_bytes(b"x")
    (tmp_path / "scrcpy-server").write_bytes(b"x" * 123456)
    monkeypatch.setattr(celular, "_exigir_ligado", lambda: None)
    monkeypatch.setattr(celular, "ferramentas", lambda: {"adb": "adb", "scrcpy": str(scrcpy)})
    monkeypatch.setattr(celular, "estado_do_espelho", lambda: {"serial": ""})
    return scrcpy


@pytest.fixture
def par_de_soquetes():
    a, b = socket.socketpair()
    b.settimeout(3.0)
    yield a, b
    for s in (a, b):
        try:
            s.close()
        except OSError:
            pass


def _sessao(raiz: Path, a, adb: _AdbFalso | None = None, **k) -> jogo.SessaoDeJogo:
    return jogo.SessaoDeJogo(
        rodar=adb or _AdbFalso(),
        abrir_processo=lambda argumentos, **kw: _ProcessoFalso(argumentos),
        conectar=lambda endereco, timeout: a,
        dormir=lambda _s: None,
        relogio=_Relogio(),
        raiz=raiz,
        **k,
    )


# ── 1. o mapa salvo ──────────────────────────────────────────────────────────
def test_salvar_e_listar(tmp_path: Path):
    salvo = jogo.salvar_tecla(PACOTE, "KeyJ", 0.9, 0.5, nome="Luta 3D", raiz=tmp_path)
    assert salvo == {
        "pacote": PACOTE,
        "nome": "Luta 3D",
        "teclas": [
            {"tecla": "J", "rotulo": "J", "codigos": ["KeyJ"], "tipo": "botao", "fx": 0.9, "fy": 0.5}
        ],
        "tecla": "J",
        "ponto": {"fx": 0.9, "fy": 0.5},
        "tipo": "botao",
        "destino": None,
    }
    # A lista da tela não tem o "recado" de quem salvou: só o jogo e as teclas.
    assert jogo.listar(tmp_path) == [
        {
            "pacote": PACOTE,
            "nome": "Luta 3D",
            "teclas": [
                {"tecla": "J", "rotulo": "J", "codigos": ["KeyJ"], "tipo": "botao", "fx": 0.9, "fy": 0.5}
            ],
        }
    ]
    # O que está no disco é o que volta: o mapa sobrevive a fechar e abrir.
    assert jogo.carregar(tmp_path)["jogos"][PACOTE]["teclas"]["J"]["fx"] == 0.9
    assert jogo.caminho(tmp_path).is_file()


def test_cada_tecla_tem_o_codigo_do_navegador(tmp_path: Path):
    """A página só sabe o `code` (`KeyJ`); o gancho só sabe o nome (`J`)."""
    for nome in teclado_do_pc.teclas_validas():
        codigos = teclado_do_pc.codigos_do_navegador(nome)
        assert codigos, nome
        for codigo in codigos:
            assert teclado_do_pc.canonicalizar(codigo) == nome, (nome, codigo)
    assert teclado_do_pc.codigos_do_navegador("Escape") == []
    jogo.salvar_tecla(PACOTE, "seta para cima", 0.5, 0.1, raiz=tmp_path)
    assert jogo.listar(tmp_path)[0]["teclas"][0]["codigos"] == ["ArrowUp"]


def test_ponto_fora_da_tela_e_recusado(tmp_path: Path):
    for fx, fy in ((1.5, 0.5), (0.5, -0.1), ("abc", 0.5)):
        with pytest.raises(jogo.JogoError) as erro:
            jogo.salvar_tecla(PACOTE, "J", fx, fy, raiz=tmp_path)
        assert "dentro da tela" in str(erro.value) or "não é um número" in str(erro.value)
    assert jogo.listar(tmp_path) == []


def test_tecla_de_atalho_do_sistema_e_recusada(tmp_path: Path):
    with pytest.raises(jogo.JogoError) as erro:
        jogo.salvar_tecla(PACOTE, "Escape", 0.5, 0.5, raiz=tmp_path)
    assert "atalhos do Windows" in str(erro.value)


def test_pacote_invalido_e_recusado(tmp_path: Path):
    for pacote in ("", "não é pacote", "123", "a"):
        with pytest.raises(jogo.JogoError):
            jogo.salvar_tecla(pacote, "J", 0.5, 0.5, raiz=tmp_path)


def test_arquivo_quebrado_vira_nenhum_jogo(tmp_path: Path):
    jogo.caminho(tmp_path).parent.mkdir(parents=True, exist_ok=True)
    jogo.caminho(tmp_path).write_text("{isto não é json", encoding="utf-8")
    assert jogo.carregar(tmp_path) == {"versao": 1, "jogos": {}}
    assert jogo.listar(tmp_path) == []


def test_arquivo_com_lixo_e_normalizado(tmp_path: Path):
    """Um mapa salvo por uma versão errada não pode derrubar a tela: o que não
    presta sai, o que presta fica."""
    jogo.caminho(tmp_path).parent.mkdir(parents=True, exist_ok=True)
    jogo.caminho(tmp_path).write_text(
        '{"jogos": {"com.jogo.luta": {"nome": "Luta", "teclas": {'
        '"J": {"fx": 0.9, "fy": 0.5}, "Escape": {"fx": 0.1, "fy": 0.1}, '
        '"K": {"fx": 5, "fy": 0.5}, "L": {"fy": 0.5}}}}, '
        '"com.sem.teclas": {"teclas": {}}}',
        encoding="utf-8",
    )
    mapa = jogo.carregar(tmp_path)
    assert set(mapa["jogos"][PACOTE]["teclas"]) == {"J"}
    assert set(mapa["jogos"]) == {PACOTE}, "jogo sem tecla nenhuma não fica no mapa"
    assert jogo.listar(tmp_path)[0]["nome"] == "Luta"


def test_esquecer_tecla_e_jogo(tmp_path: Path):
    jogo.salvar_tecla(PACOTE, "J", 0.9, 0.5, raiz=tmp_path)
    jogo.salvar_tecla(PACOTE, "K", 0.8, 0.6, raiz=tmp_path)
    assert jogo.esquecer_tecla(PACOTE, "KeyJ", raiz=tmp_path) is True
    assert jogo.esquecer_tecla(PACOTE, "J", raiz=tmp_path) is False
    assert [t["tecla"] for t in jogo.listar(tmp_path)[0]["teclas"]] == ["K"]
    assert jogo.esquecer_jogo(PACOTE, raiz=tmp_path) is True
    assert jogo.esquecer_jogo(PACOTE, raiz=tmp_path) is False
    assert jogo.listar(tmp_path) == []


def test_salvar_sem_ponto_usa_o_ultimo_aprendido(tmp_path: Path):
    """No chat o dono diz só a tecla depois de tocar: o ponto vem do último
    `aprender`."""
    jogo._PONTO_PENDENTE.update({"pacote": PACOTE, "fx": 0.75, "fy": 0.25})
    salvo = jogo.salvar_tecla("", "k", raiz=tmp_path)
    assert salvo["pacote"] == PACOTE
    assert salvo["teclas"][0] == {
        "tecla": "K", "rotulo": "K", "codigos": ["KeyK"], "tipo": "botao", "fx": 0.75, "fy": 0.25,
    }
    jogo._PONTO_PENDENTE.clear()
    with pytest.raises(jogo.JogoError) as erro:
        jogo.salvar_tecla(PACOTE, "J", raiz=tmp_path)
    assert "Aprender do meu toque" in str(erro.value)


def test_guardar_nao_deixa_arquivo_pela_metade(tmp_path: Path):
    jogo.salvar_tecla(PACOTE, "J", 0.9, 0.5, raiz=tmp_path)
    assert sorted(p.name for p in jogo.caminho(tmp_path).parent.iterdir()) == ["jogos.json"]


# ── 2. reconhecer ────────────────────────────────────────────────────────────
def test_app_em_foco_prefere_o_jogo_ao_teclado_virtual():
    """Com o teclado aberto, a janela em foco é o teclado; o app atrás dele é
    o que o dono vê."""
    foco = jogo.app_em_foco(FOCO_TECLADO)
    assert foco["pacote"] == PACOTE
    assert foco["atividade"] == ".MainActivity"
    assert foco["do_sistema"] == ""


def test_app_em_foco_so_sistema():
    foco = jogo.app_em_foco("  mCurrentFocus=Window{1 u0 com.android.systemui/com.android.systemui.ImageWallpaper}\n")
    assert foco["pacote"] == "com.android.systemui"
    assert foco["do_sistema"] == "1"
    assert jogo.app_em_foco("  mCurrentFocus=null\n") == {
        "pacote": "", "atividade": "", "janela": "", "do_sistema": "",
    }


def test_reconhecer_jogo_conhecido(sem_aparelho, tmp_path: Path):
    jogo.salvar_tecla(PACOTE, "J", 0.9, 0.5, nome="Luta 3D", raiz=tmp_path)
    adb = _AdbFalso(janelas=[FOCO_JOGO + DEITADA])
    lido = jogo.reconhecer(rodar=adb, raiz=tmp_path)
    assert lido["ok"] is True
    assert lido["serial"] == SERIAL
    assert lido["pacote"] == PACOTE
    assert lido["reconhecido"] is True
    assert lido["nome"] == "Luta 3D"
    assert [t["tecla"] for t in lido["teclas"]] == ["J"]
    assert lido["tela"] == {"largura": 2340, "altura": 1080, "giro": 90, "fonte": "dumpsys window"}
    assert [j["pacote"] for j in lido["jogos"]] == [PACOTE]


def test_reconhecer_app_desconhecido(sem_aparelho, tmp_path: Path):
    lido = jogo.reconhecer(rodar=_AdbFalso(janelas=[FOCO_OUTRO + EM_PE]), raiz=tmp_path)
    assert lido["ok"] is True
    assert lido["pacote"] == "com.whatsapp"
    assert lido["reconhecido"] is False
    assert lido["nome"] == "com.whatsapp"
    assert lido["teclas"] == []


def test_reconhecer_sem_aparelho_nao_levanta(sem_aparelho, tmp_path: Path):
    jogo.salvar_tecla(PACOTE, "J", 0.9, 0.5, raiz=tmp_path)
    lido = jogo.reconhecer(rodar=_AdbFalso(dispositivos=""), raiz=tmp_path)
    assert lido["ok"] is False
    assert "Nenhum celular conectado" in lido["erro"]
    # A lista de jogos não depende do aparelho: a tela continua mostrando.
    assert [j["pacote"] for j in lido["jogos"]] == [PACOTE]


def test_reconhecer_com_o_adb_falhando(sem_aparelho, tmp_path: Path):
    def quebrar(argumentos, timeout=45):
        raise RuntimeError("adb: device offline")

    lido = jogo.reconhecer(rodar=quebrar, raiz=tmp_path)
    assert lido["ok"] is False
    assert "device offline" in lido["erro"]


def test_o_serial_do_espelho_aberto_tem_preferencia(sem_aparelho, tmp_path: Path, monkeypatch):
    """Com dois aparelhos, o que vale é o que o dono está olhando."""
    monkeypatch.setattr(celular, "estado_do_espelho", lambda: {"serial": "adb-OUTRO"})
    adb = _AdbFalso(dispositivos=f"adb-OUTRO  device\n{SERIAL}  device")
    assert jogo.reconhecer(rodar=adb, raiz=tmp_path)["serial"] == "adb-OUTRO"


# ── 3. aprender do toque ─────────────────────────────────────────────────────
def test_aprender_pega_o_ponto_do_app_que_estava_na_tela(sem_aparelho, tmp_path: Path):
    com_dedo = _despejo(cozido=((7, 500.0, 1200.0),), cru=((7, 500, 1200),))
    adb = _AdbFalso(janelas=[FOCO_JOGO + DEITADA], despejos=[_despejo(), com_dedo])
    aprendido = jogo.aprender(rodar=adb, dormir=lambda _s: None, relogio=_Relogio(0.3), espera=30.0)
    assert aprendido["ok"] is True
    assert aprendido["pacote"] == PACOTE
    assert aprendido["ponto"]["x"] == 1139 and aprendido["ponto"]["y"] == 500
    assert "mira" in aprendido["resposta"]
    assert aprendido["sugestao"] == "botao", "um dedo parado é um botão"
    pendente = jogo._PONTO_PENDENTE
    assert pendente["pacote"] == PACOTE
    assert (pendente["fx"], pendente["fy"]) == (aprendido["ponto"]["fx"], aprendido["ponto"]["fy"])
    assert (pendente["inicio"]["fx"], pendente["inicio"]["fy"]) == (
        aprendido["ponto"]["fx"], aprendido["ponto"]["fy"],
    )


def test_aprender_recusa_a_barra_do_sistema(sem_aparelho):
    adb = _AdbFalso(janelas=["  mCurrentFocus=Window{1 u0 com.android.systemui/com.android.systemui.ImageWallpaper}\n"])
    with pytest.raises(jogo.JogoError) as erro:
        jogo.aprender(rodar=adb, dormir=lambda _s: None, relogio=_Relogio())
    assert "barra do sistema" in str(erro.value)


def test_aprender_sem_app_aberto(sem_aparelho):
    with pytest.raises(jogo.JogoError) as erro:
        jogo.aprender(rodar=_AdbFalso(janelas=["  mCurrentFocus=null\n"]), dormir=lambda _s: None, relogio=_Relogio())
    assert "nenhum app aberto" in str(erro.value)


def test_aprender_sem_toque_diz_o_que_fazer(sem_aparelho):
    with pytest.raises(jogo.JogoError) as erro:
        jogo.aprender(rodar=_AdbFalso(), dormir=lambda _s: None, relogio=_Relogio(0.3), espera=2.0)
    assert "segure" in str(erro.value)


def test_aprender_com_o_celular_desligado(sem_aparelho, monkeypatch):
    def desligado():
        raise celular.CelularError("Operar o celular está desligado.")

    monkeypatch.setattr(celular, "_exigir_ligado", desligado)
    with pytest.raises(jogo.JogoError) as erro:
        jogo.aprender(rodar=_AdbFalso())
    assert "desligado" in str(erro.value)


# ── 4. a foto da tela ────────────────────────────────────────────────────────
class _Concluido:
    def __init__(self, stdout: bytes, stderr: bytes = b""):
        self.stdout = stdout
        self.stderr = stderr


def _png(largura: int, altura: int) -> bytes:
    return (
        b"\x89PNG\r\n\x1a\n"
        + struct.pack(">I", 13) + b"IHDR"
        + struct.pack(">II", largura, altura)
        + b"\x00" * 8
    )


def test_a_foto_da_tela_tem_o_tamanho_da_tela_de_agora(sem_aparelho, monkeypatch):
    monkeypatch.setattr(jogo.subprocess, "run", lambda *a, **k: _Concluido(_png(2340, 1080)))
    dados, tamanho = jogo.capturar_tela(rodar=_AdbFalso())
    assert dados.startswith(b"\x89PNG")
    assert tamanho == {"largura": 2340, "altura": 1080}


def test_a_foto_que_nao_e_imagem_vira_erro(sem_aparelho, monkeypatch):
    monkeypatch.setattr(jogo.subprocess, "run", lambda *a, **k: _Concluido(b"", b"error: closed"))
    with pytest.raises(jogo.JogoError) as erro:
        jogo.capturar_tela(rodar=_AdbFalso())
    assert "tela está acesa" in str(erro.value)
    assert "closed" in str(erro.value)


def test_a_foto_que_demora_vira_erro(sem_aparelho, monkeypatch):
    def demorar(*a, **k):
        raise subprocess.TimeoutExpired(cmd="adb", timeout=20)

    monkeypatch.setattr(jogo.subprocess, "run", demorar)
    with pytest.raises(jogo.JogoError) as erro:
        jogo.capturar_tela(rodar=_AdbFalso())
    assert "demorou demais" in str(erro.value)


# ── 5. a sessão de jogo: tecla → toque ───────────────────────────────────────
def test_ligar_abre_a_conexao_e_desligar_devolve_o_aparelho(sem_aparelho, tmp_path, par_de_soquetes):
    a, b = par_de_soquetes
    adb = _AdbFalso()
    sessao = _sessao(tmp_path, a, adb, plataforma="posix")
    estado = sessao.ligar()
    assert estado["ligado"] is True
    assert estado["serial"] == SERIAL
    assert estado["teclado"] == "pagina"
    assert "Windows" in estado["teclado_erro"]
    assert adb.bolinha == "1", "a bolinha do toque fica ligada para o dono ver"
    # Ligar de novo não abre uma segunda conexão.
    assert sessao.ligar()["desde"] == estado["desde"]

    depois = sessao.desligar()
    assert depois["ligado"] is False
    assert adb.tunel_removido is True
    assert adb.jar_removido is True
    assert adb.bolinha == "0", "a bolinha volta ao que estava"
    assert b.recv(64) == b"", "o outro lado do socket foi fechado"
    assert sessao.desligar()["ligado"] is False


def test_tecla_aprendida_vira_toque_no_ponto(sem_aparelho, tmp_path, par_de_soquetes):
    a, b = par_de_soquetes
    jogo.salvar_tecla(PACOTE, "J", 0.9, 0.5, raiz=tmp_path)
    sessao = _sessao(tmp_path, a, plataforma="posix")
    sessao.ligar()
    try:
        feito = sessao.tocar(PACOTE, "KeyJ")
        assert feito == {"ok": True, "tecla": "J", "x": 972, "y": 1170}
        desceu = _toque(b.recv(32))
        soltou = _toque(b.recv(32))
        assert desceu[0] == mapeamento.ACAO_DOWN
        assert soltou[0] == mapeamento.ACAO_UP
        # A tela do teste está em pé (1080×2340): 0,9 e 0,5 dela.
        assert desceu[2:] == (972, 1170, 1080)
        assert soltou[1:4] == desceu[1:4]
        assert sessao.estado()["abaixadas"] == []
    finally:
        sessao.desligar()


def test_tecla_que_o_jogo_nao_tem_nao_vira_toque(sem_aparelho, tmp_path, par_de_soquetes):
    a, b = par_de_soquetes
    jogo.salvar_tecla(PACOTE, "J", 0.9, 0.5, raiz=tmp_path)
    sessao = _sessao(tmp_path, a, plataforma="posix")
    sessao.ligar()
    try:
        with pytest.raises(jogo.JogoError) as erro:
            sessao.tocar(PACOTE, "K")
        assert "não tem a tecla K" in str(erro.value)
        with pytest.raises(jogo.JogoError):
            sessao.tocar("com.outro.jogo", "J")
        with pytest.raises(jogo.JogoError):
            sessao.tocar(PACOTE, "Escape")
        b.settimeout(0.2)
        with pytest.raises(socket.timeout):
            b.recv(32)  # nenhum toque foi enviado
    finally:
        sessao.desligar()


def test_apertar_e_soltar_sao_um_dedo_so(sem_aparelho, tmp_path, par_de_soquetes):
    a, b = par_de_soquetes
    jogo.salvar_tecla(PACOTE, "J", 0.5, 0.5, raiz=tmp_path)
    jogo.salvar_tecla(PACOTE, "K", 0.6, 0.5, raiz=tmp_path)
    sessao = _sessao(tmp_path, a, plataforma="posix")
    sessao.ligar()
    try:
        sessao.apertar(PACOTE, "J")
        sessao.apertar(PACOTE, "K")
        assert sessao.estado()["abaixadas"] == ["J", "K"]
        primeiro = _toque(b.recv(32))
        segundo = _toque(b.recv(32))
        assert primeiro[0] == mapeamento.ACAO_DOWN and segundo[0] == mapeamento.ACAO_DOWN
        assert primeiro[1] != segundo[1], "cada tecla é um dedo diferente"
        assert primeiro[2] != segundo[2]
        sessao.soltar(PACOTE, "J")
        soltou = _toque(b.recv(32))
        assert soltou[0] == mapeamento.ACAO_UP and soltou[1] == primeiro[1]
        assert sessao.estado()["abaixadas"] == ["K"]
        # Soltar de novo não manda nada.
        sessao.soltar(PACOTE, "J")
        b.settimeout(0.2)
        with pytest.raises(socket.timeout):
            b.recv(32)
    finally:
        sessao.desligar()


def test_tecla_repetida_nao_desce_outro_dedo(sem_aparelho, tmp_path, par_de_soquetes):
    """O teclado repete a tecla enquanto ela fica apertada; o dedo não pode
    descer duas vezes."""
    a, b = par_de_soquetes
    jogo.salvar_tecla(PACOTE, "J", 0.5, 0.5, raiz=tmp_path)
    sessao = _sessao(tmp_path, a, plataforma="posix")
    sessao.ligar()
    try:
        sessao.apertar(PACOTE, "J")
        sessao.apertar(PACOTE, "J")
        sessao.apertar(PACOTE, "J")
        _toque(b.recv(32))
        b.settimeout(0.2)
        with pytest.raises(socket.timeout):
            b.recv(32)
    finally:
        sessao.desligar()


def test_dez_dedos_e_o_limite(sem_aparelho, tmp_path, par_de_soquetes):
    a, b = par_de_soquetes
    teclas = [teclado_do_pc.teclas_validas()[i] for i in range(11)]
    for tecla in teclas:
        jogo.salvar_tecla(PACOTE, tecla, 0.5, 0.5, raiz=tmp_path)
    sessao = _sessao(tmp_path, a, plataforma="posix")
    sessao.ligar()
    try:
        for tecla in teclas[:10]:
            sessao.apertar(PACOTE, tecla)
        with pytest.raises(jogo.JogoError) as erro:
            sessao.apertar(PACOTE, teclas[10])
        assert "dez dedos" in str(erro.value)
        assert sessao.estado()["abaixadas"] == sorted(teclas[:10])
        # Desligar com os dedos na tela solta todos: nenhum fica preso. No
        # socket estão os dez `DOWN` e, atrás deles, os dez `UP`.
        sessao.desligar()
        mensagens = [_toque(b.recv(32)) for _ in range(20)]
        assert [m[0] for m in mensagens[:10]] == [mapeamento.ACAO_DOWN] * 10
        assert [m[0] for m in mensagens[10:]] == [mapeamento.ACAO_UP] * 10
        assert {m[1] for m in mensagens} == set(range(100, 110))
    finally:
        sessao.desligar()


def test_a_tela_girando_muda_o_tamanho_do_toque(sem_aparelho, tmp_path, par_de_soquetes):
    """A conexão abriu com a tela em pé; o dono deitou o celular e o ponto,
    que é fração da tela, tem de acompanhar."""
    a, b = par_de_soquetes
    jogo.salvar_tecla(PACOTE, "J", 0.9, 0.5, raiz=tmp_path)
    adb = _AdbFalso(janelas=[FOCO_JOGO + EM_PE, FOCO_JOGO + DEITADA])
    sessao = _sessao(tmp_path, a, adb, plataforma="posix")
    sessao.ligar()
    try:
        assert _esperar(lambda: (sessao._tela or {}).get("largura") == 2340)
        sessao.tocar(PACOTE, "J")
        desceu = _toque(b.recv(32))
        assert desceu[2:] == (2106, 540, 2340)
    finally:
        sessao.desligar()


# ── 6. o gancho do teclado, com a sessão ligada ──────────────────────────────
def _sessao_com_gancho(tmp_path, a, adb=None):
    sessao = _sessao(tmp_path, a, adb, plataforma="nt", win32=_Win32Falso())
    sessao.ligar()
    return sessao


def test_o_gancho_engole_a_tecla_do_jogo_e_a_sessao_injeta(sem_aparelho, tmp_path, par_de_soquetes):
    a, b = par_de_soquetes
    jogo.salvar_tecla(PACOTE, "J", 0.5, 0.5, raiz=tmp_path)
    sessao = _sessao_com_gancho(tmp_path, a)
    try:
        assert sessao.estado()["teclado"] == "gancho"
        assert _esperar(lambda: sessao._ouvinte.teclas_ativas() == ["J"])
        assert sessao.estado()["pacote_ativo"] == PACOTE
        assert sessao.estado()["teclas_ativas"] == ["J"]

        assert sessao._ouvinte._decidir(0x4A, True) is True
        desceu = _toque(b.recv(32))
        assert desceu[0] == mapeamento.ACAO_DOWN and desceu[2:4] == (540, 1170)
        assert _esperar(lambda: sessao.estado()["abaixadas"] == ["J"])

        assert sessao._ouvinte._decidir(0x4A, False) is True
        soltou = _toque(b.recv(32))
        assert soltou[0] == mapeamento.ACAO_UP
        assert sessao.estado()["abaixadas"] == []
    finally:
        sessao.desligar()


def test_com_a_pagina_em_foco_o_gancho_nao_engole(sem_aparelho, tmp_path, par_de_soquetes):
    """Com a página do JARVIS em foco, é ela que cuida das teclas — e o dono
    continua podendo digitar no chat."""
    a, b = par_de_soquetes
    jogo.salvar_tecla(PACOTE, "J", 0.5, 0.5, raiz=tmp_path)
    sessao = _sessao_com_gancho(tmp_path, a)
    try:
        assert _esperar(lambda: sessao._ouvinte.teclas_ativas() == ["J"])
        sessao.relatar_foco_da_pagina(True)
        assert sessao.pagina_em_foco() is True
        assert sessao._ouvinte.teclas_ativas() == []
        assert sessao._ouvinte._decidir(0x4A, True) is False
        # E a página ainda consegue dar o toque por conta própria.
        assert sessao.tocar(PACOTE, "J")["ok"] is True
        sessao.relatar_foco_da_pagina(False)
        assert sessao.pagina_em_foco() is False
        assert sessao._ouvinte.teclas_ativas() == ["J"]
    finally:
        sessao.desligar()


def test_o_foco_da_pagina_exige_renovacao(sem_aparelho, tmp_path, par_de_soquetes):
    a, _b = par_de_soquetes
    relogio = _Relogio(1.0)
    sessao = jogo.SessaoDeJogo(
        rodar=_AdbFalso(), abrir_processo=lambda argumentos, **kw: _ProcessoFalso(argumentos),
        conectar=lambda endereco, timeout: a, dormir=lambda _s: None, relogio=relogio,
        raiz=tmp_path, plataforma="posix",
    )
    sessao.relatar_foco_da_pagina(True)
    assert sessao.pagina_em_foco() is True
    relogio.t += jogo.VALIDADE_DO_FOCO_DA_PAGINA
    assert sessao.pagina_em_foco() is False, "a página fechou sem avisar: o teclado volta"


def test_com_outro_app_na_tela_o_gancho_nao_engole(sem_aparelho, tmp_path, par_de_soquetes):
    a, _b = par_de_soquetes
    jogo.salvar_tecla(PACOTE, "J", 0.5, 0.5, raiz=tmp_path)
    adb = _AdbFalso(janelas=[FOCO_JOGO + EM_PE, FOCO_OUTRO + EM_PE])
    sessao = _sessao_com_gancho(tmp_path, a, adb)
    try:
        assert _esperar(lambda: sessao._pacote_ativo == "")
        assert sessao._ouvinte.teclas_ativas() == []
        assert sessao._ouvinte._decidir(0x4A, True) is False
    finally:
        sessao.desligar()


def test_a_pagina_ganhando_foco_com_a_tecla_presa_solta_o_dedo(sem_aparelho, tmp_path, par_de_soquetes):
    """0.105.0 — o dono clica na página do JARVIS com uma tecla ainda apertada.

    O gancho parou de engolir a tecla, então o "soltar" nunca chegaria: o dedo
    ficaria para sempre no ponto dela. Num direcional, o boneco pula sem parar.
    """
    a, b = par_de_soquetes
    jogo.salvar_tecla(PACOTE, "J", 0.5, 0.5, raiz=tmp_path)
    sessao = _sessao_com_gancho(tmp_path, a)
    try:
        assert _esperar(lambda: sessao._ouvinte.teclas_ativas() == ["J"])
        assert sessao._ouvinte._decidir(0x4A, True) is True
        assert _toque(b.recv(32))[0] == mapeamento.ACAO_DOWN
        assert _esperar(lambda: sessao.estado()["abaixadas"] == ["J"])

        sessao.relatar_foco_da_pagina(True)
        assert _esperar(lambda: sessao.estado()["abaixadas"] == [])
        assert _toque(b.recv(32))[0] == mapeamento.ACAO_UP
        # O gancho já não engole o J: soltar de novo não manda nada.
        assert sessao._ouvinte._decidir(0x4A, False) is False
        b.settimeout(0.2)
        with pytest.raises(socket.timeout):
            b.recv(32)
    finally:
        sessao.desligar()


def test_o_jogo_saindo_da_tela_com_a_tecla_presa_solta_o_dedo(sem_aparelho, tmp_path, par_de_soquetes):
    """0.105.0 — o jogo sai da frente da tela (notificação, outro app) com uma
    tecla apertada: o dedo sai da tela em vez de ficar preso."""
    a, b = par_de_soquetes
    jogo.salvar_tecla(PACOTE, "J", 0.5, 0.5, raiz=tmp_path)
    adb = _AdbFalso(janelas=[FOCO_JOGO + EM_PE])
    sessao = _sessao_com_gancho(tmp_path, a, adb)
    try:
        assert _esperar(lambda: sessao._ouvinte.teclas_ativas() == ["J"])
        assert sessao._ouvinte._decidir(0x4A, True) is True
        assert _toque(b.recv(32))[0] == mapeamento.ACAO_DOWN
        assert _esperar(lambda: sessao.estado()["abaixadas"] == ["J"])
        # O jogo sai da frente da tela (uma notificação, outro app) com o J apertado.
        adb.janelas = [FOCO_OUTRO + EM_PE]
        assert _esperar(lambda: sessao._pacote_ativo == "")
        assert _esperar(lambda: sessao.estado()["abaixadas"] == [])
        assert _toque(b.recv(32))[0] == mapeamento.ACAO_UP
        # E a tecla, que o gancho já não engole, não deixa outro dedo.
        assert sessao._ouvinte._decidir(0x4A, True) is False
    finally:
        sessao.desligar()


def test_a_tecla_engolida_antes_da_troca_nao_desce_o_dedo(sem_aparelho, tmp_path, par_de_soquetes):
    """0.105.0 — o gancho engoliu a tecla um instante antes de a janela trocar:
    o "soltar" não viria por ele, então o dedo não desce."""
    a, b = par_de_soquetes
    jogo.salvar_tecla(PACOTE, "J", 0.5, 0.5, raiz=tmp_path)
    sessao = _sessao(tmp_path, a, plataforma="posix")
    sessao.ligar()
    try:
        sessao._teclas_ativas = []  # a troca já aconteceu; a tecla ficou na fila
        sessao._tecla_do_gancho("J", True)
        assert sessao.estado()["abaixadas"] == []
        b.settimeout(0.2)
        with pytest.raises(socket.timeout):
            b.recv(32)
    finally:
        sessao.desligar()


def test_o_pedido_da_pagina_antes_da_troca_solta_o_dedo_logo_que_desce(sem_aparelho, tmp_path, par_de_soquetes):
    """0.105.0 — o pedido de apertar foi feito antes de a janela trocar: o dedo
    desce e já sai da tela, porque o "soltar" da página não viria."""
    a, b = par_de_soquetes
    jogo.salvar_tecla(PACOTE, "J", 0.5, 0.5, raiz=tmp_path)
    sessao = _sessao(tmp_path, a, plataforma="posix")
    sessao.ligar()
    try:
        epoca = sessao._epoca_das_teclas
        sessao.apertar(PACOTE, "J")
        assert _toque(b.recv(32))[0] == mapeamento.ACAO_DOWN
        sessao._epoca_das_teclas = epoca + 1
        sessao._soltar_se_mudou_o_contexto("J", epoca)
        assert _toque(b.recv(32))[0] == mapeamento.ACAO_UP
        assert sessao.estado()["abaixadas"] == []
        # Com a época certa (ninguém trocou de janela), o dedo fica.
        sessao.apertar(PACOTE, "J")
        assert _toque(b.recv(32))[0] == mapeamento.ACAO_DOWN
        sessao._soltar_se_mudou_o_contexto("J", sessao._epoca_das_teclas)
        assert _esperar(lambda: sessao.estado()["abaixadas"] == ["J"])
    finally:
        sessao.desligar()


def test_salvar_o_layout_com_o_dedo_na_tela_solta_o_dedo(sem_aparelho, tmp_path, par_de_soquetes):
    """0.105.0 — o layout mudou debaixo dos dedos: o que estava na tela era o antigo."""
    a, b = par_de_soquetes
    jogo.salvar_tecla(PACOTE, "J", 0.5, 0.5, raiz=tmp_path)
    sessao = _sessao(tmp_path, a, plataforma="posix")
    sessao.ligar()
    try:
        sessao.apertar(PACOTE, "J")
        assert _toque(b.recv(32))[0] == mapeamento.ACAO_DOWN
        jogo.salvar_tecla(PACOTE, "K", 0.6, 0.5, raiz=tmp_path)
        sessao.recarregar()
        assert _esperar(lambda: sessao.estado()["abaixadas"] == [])
        assert _toque(b.recv(32))[0] == mapeamento.ACAO_UP
        # E o que foi salvo depois continua funcionando.
        assert sessao.tocar(PACOTE, "K")["ok"] is True
    finally:
        sessao.desligar()


def test_a_conexao_caindo_solta_as_teclas(sem_aparelho, tmp_path, par_de_soquetes):
    a, b = par_de_soquetes
    jogo.salvar_tecla(PACOTE, "J", 0.5, 0.5, raiz=tmp_path)
    sessao = _sessao_com_gancho(tmp_path, a)
    try:
        assert _esperar(lambda: sessao._ouvinte.teclas_ativas() == ["J"])
        b.close()  # o aparelho foi embora
        with pytest.raises(jogo.JogoError) as erro:
            sessao.tocar(PACOTE, "J")
        assert "caiu" in str(erro.value)
        estado = sessao.estado()
        assert estado["ligado"] is False
        assert "caiu" in estado["erro"]
        assert sessao._ouvinte.teclas_ativas() == []
        with pytest.raises(jogo.JogoError):
            sessao.tocar(PACOTE, "J")
    finally:
        sessao.desligar()


def test_testar_teclado_com_a_sessao_ligada(sem_aparelho, tmp_path, par_de_soquetes):
    a, _b = par_de_soquetes
    sessao = _sessao_com_gancho(tmp_path, a)
    try:
        apertou = {"feito": False}

        def dormir(_s):
            if not apertou["feito"]:
                apertou["feito"] = True
                sessao._ouvinte._decidir(0x4B, True)  # o dono aperta `K`

        resposta = sessao.testar_teclado(espera=5.0, dormir=dormir)
        assert resposta == {"ok": True, "tecla": "K", "vk": 0x4B, "abaixada": True}
    finally:
        sessao.desligar()


def test_fora_do_windows_a_sessao_continua_pela_pagina(sem_aparelho, tmp_path, par_de_soquetes):
    a, b = par_de_soquetes
    jogo.salvar_tecla(PACOTE, "J", 0.5, 0.5, raiz=tmp_path)
    sessao = _sessao(tmp_path, a, plataforma="posix")
    sessao.ligar()
    try:
        estado = sessao.estado()
        assert estado["teclado"] == "pagina"
        assert "Windows" in estado["teclado_erro"]
        assert sessao.tocar(PACOTE, "J")["ok"] is True
        assert _toque(b.recv(32))[0] == mapeamento.ACAO_DOWN
        assert sessao.testar_teclado()["ok"] is False
    finally:
        sessao.desligar()


# ── 7. as funções do módulo ──────────────────────────────────────────────────
def test_ligar_e_desligar_pelo_modulo(sem_aparelho, tmp_path, par_de_soquetes):
    a, _b = par_de_soquetes
    jogo.salvar_tecla(PACOTE, "J", 0.5, 0.5, raiz=tmp_path)
    estado = jogo.ligar(
        rodar=_AdbFalso(), abrir_processo=lambda argumentos, **kw: _ProcessoFalso(argumentos),
        conectar=lambda endereco, timeout: a, dormir=lambda _s: None, relogio=_Relogio(),
        raiz=tmp_path, plataforma="posix",
    )
    assert estado["ligado"] is True
    assert jogo.estado()["ligado"] is True
    assert jogo.tocar(PACOTE, "J")["ok"] is True
    assert jogo.apertar(PACOTE, "J")["ok"] is True
    assert jogo.soltar(PACOTE, "J")["ok"] is True
    assert jogo.desligar()["ligado"] is False
    assert jogo.estado()["ligado"] is False


def test_sem_sessao_as_funcoes_recusam_com_mensagem_clara():
    assert jogo.estado() == jogo._SEM_SESSAO
    for acao in (jogo.apertar, jogo.soltar, jogo.tocar):
        with pytest.raises(jogo.JogoError) as erro:
            acao(PACOTE, "J")
        assert "controles estão desligados" in str(erro.value)
    assert jogo.desligar()["ligado"] is False
    jogo.relatar_foco_da_pagina(True)  # sem sessão: não faz nada, não quebra


def test_ligar_sem_aparelho_conectado(sem_aparelho, monkeypatch):
    monkeypatch.setattr(celular, "estado_do_espelho", lambda: {"serial": "celular-fantasma"})
    with pytest.raises(jogo.JogoError) as erro:
        jogo.ligar(rodar=_AdbFalso(dispositivos=""), plataforma="posix")
    assert "Nenhum celular conectado" in str(erro.value)
    assert jogo.sessao() is None, "a sessão que não subiu não fica pendurada"


def test_testar_teclado_sem_sessao_fora_do_windows():
    resposta = jogo.testar_teclado(plataforma="posix", espera=0.1, dormir=lambda _s: None)
    assert resposta["ok"] is False
    assert "Windows" in resposta["erro"]


def test_testar_teclado_sem_sessao_no_windows():
    """Sem sessão, o teste instala um gancho só para ele — e o tira depois."""
    win32 = _Win32Falso()
    # O gancho de mentira não recebe tecla nenhuma: o teste tem de desistir.
    resposta = jogo.testar_teclado(
        plataforma="nt", win32=win32, espera=0.5, dormir=lambda _s: None,
    )
    assert resposta["ok"] is False
    assert "administrador" in resposta["erro"]
    assert win32.desinstalado == 1, "o gancho do teste é sempre removido"


def test_relatar_junta_o_app_da_tela_e_a_sessao(sem_aparelho, tmp_path):
    lido = jogo.relatar(rodar=_AdbFalso(), raiz=tmp_path)
    assert lido["ok"] is True
    assert lido["pacote"] == PACOTE
    assert lido["sessao"] == jogo._SEM_SESSAO


def test_relatar_com_a_sessao_ligada_nao_chama_o_adb_de_novo(sem_aparelho, tmp_path, par_de_soquetes):
    a, _b = par_de_soquetes
    jogo.salvar_tecla(PACOTE, "J", 0.9, 0.5, raiz=tmp_path)
    adb = _AdbFalso(janelas=[FOCO_JOGO + EM_PE, FOCO_JOGO + DEITADA])
    jogo.ligar(
        rodar=adb, abrir_processo=lambda argumentos, **kw: _ProcessoFalso(argumentos),
        conectar=lambda endereco, timeout: a, dormir=lambda _s: None, relogio=_Relogio(),
        raiz=tmp_path, plataforma="posix",
    )
    try:
        assert _esperar(lambda: (jogo.estado().get("tela") or {}).get("largura") == 2340)
        antes = len(adb.comandos)
        lido = jogo.relatar(raiz=tmp_path)
        assert len(adb.comandos) == antes, "quem responde é o vigia, que já leu"
        assert lido["pacote"] == PACOTE
        assert lido["reconhecido"] is True
        assert lido["tela"] == {"largura": 2340, "altura": 1080, "giro": 90, "fonte": "dumpsys window"}
        assert lido["sessao"]["ligado"] is True
    finally:
        jogo.desligar()


def test_explicar_diz_o_que_a_skill_nao_faz():
    texto = jogo.explicar()
    assert "pacote" in texto["o_que_nao_faz"]
    assert "Windows" in texto["o_que_nao_faz"]
    assert "aprender" in texto["como_se_aprende"]


# ── 8. a skill e o chat ──────────────────────────────────────────────────────
def _registro(tmp_path: Path):
    from server import skill_registry

    return skill_registry.build_registry(tmp_path / "files")


def _executar(registro, parametros, dry_run: bool = False):
    import asyncio

    return asyncio.run(registro.execute("celular.jogo", parametros, dry_run=dry_run))


def test_a_skill_reconhecer_traz_a_mensagem_pronta(sem_aparelho, monkeypatch, tmp_path):
    monkeypatch.setattr(jogo.dados, "raiz", lambda: tmp_path)
    monkeypatch.setattr(celular, "_rodar", _AdbFalso(janelas=[FOCO_JOGO + EM_PE]))
    jogo.salvar_tecla(PACOTE, "J", 0.9, 0.5, nome="Luta 3D", raiz=tmp_path)
    dados = _executar(_registro(tmp_path), {"acao": "reconhecer"})
    assert dados["fonte"] == "celular.jogo"
    assert dados["reconhecido"] is True
    assert "Luta 3D" in dados["mensagem"] and "J" in dados["mensagem"]


def test_a_skill_reconhecer_app_desconhecido(sem_aparelho, monkeypatch, tmp_path):
    monkeypatch.setattr(jogo.dados, "raiz", lambda: tmp_path)
    monkeypatch.setattr(celular, "_rodar", _AdbFalso(janelas=[FOCO_OUTRO + EM_PE]))
    dados = _executar(_registro(tmp_path), {})
    assert dados["pacote"] == "com.whatsapp"
    assert "ainda não tenho controles" in dados["mensagem"]


def test_a_skill_listar(sem_aparelho, monkeypatch, tmp_path):
    monkeypatch.setattr(jogo.dados, "raiz", lambda: tmp_path)
    vazio = _executar(_registro(tmp_path), {"acao": "listar"})
    assert vazio["jogos"] == []
    assert "Nenhum jogo" in vazio["mensagem"]
    jogo.salvar_tecla(PACOTE, "J", 0.9, 0.5, nome="Luta 3D", raiz=tmp_path)
    jogo.salvar_tecla(PACOTE, "espaço", 0.5, 0.9, raiz=tmp_path)
    cheio = _executar(_registro(tmp_path), {"acao": "listar"})
    assert "Luta 3D" in cheio["mensagem"] and "ESPAÇO" in cheio["mensagem"]


def test_a_skill_aprender_e_salvar(sem_aparelho, monkeypatch, tmp_path):
    monkeypatch.setattr(jogo.dados, "raiz", lambda: tmp_path)
    com_dedo = _despejo(cozido=((7, 500.0, 1200.0),), cru=((7, 500, 1200),))
    monkeypatch.setattr(
        celular, "_rodar",
        _AdbFalso(janelas=[FOCO_JOGO + DEITADA], despejos=[_despejo(), com_dedo]),
    )
    monkeypatch.setattr(jogo.time, "sleep", lambda _s: None)
    aprendido = _executar(_registro(tmp_path), {"acao": "aprender"})
    assert aprendido["pacote"] == PACOTE
    assert "(1139, 500)" in aprendido["mensagem"]
    assert "salva a tecla" in aprendido["mensagem"]
    salvo = _executar(_registro(tmp_path), {"acao": "salvar", "tecla": "KeyJ"})
    assert salvo["tecla"] == "J"
    assert "Guardei" in salvo["mensagem"] and "49%" in salvo["mensagem"]
    assert jogo.listar(tmp_path)[0]["teclas"][0]["tecla"] == "J"


def test_a_skill_salvar_sem_ponto_recusa(sem_aparelho, monkeypatch, tmp_path):
    from server.skill_registry import SkillError

    monkeypatch.setattr(jogo.dados, "raiz", lambda: tmp_path)
    with pytest.raises(SkillError) as erro:
        _executar(_registro(tmp_path), {"acao": "salvar", "tecla": "J"})
    assert "Aprender do meu toque" in str(erro.value)


def test_a_skill_em_simulacao_nao_toca_nem_grava(sem_aparelho, monkeypatch, tmp_path):
    def nao_chamar(*a, **k):
        raise AssertionError("dry-run não pode tocar no aparelho nem gravar")

    monkeypatch.setattr(jogo.dados, "raiz", lambda: tmp_path)
    for nome in ("aprender", "salvar_tecla", "esquecer_tecla", "esquecer_jogo", "ligar", "tocar"):
        monkeypatch.setattr(jogo, nome, nao_chamar)
    # `desligar` é o que a limpeza entre testes chama: ele registra, não explode.
    chamadas: list[str] = []
    monkeypatch.setattr(jogo, "desligar", lambda: chamadas.append("desligar") or {"ligado": False})
    for acao in ("aprender", "salvar", "esquecer", "ligar", "desligar", "tocar"):
        dados = _executar(_registro(tmp_path), {"acao": acao, "pacote": PACOTE, "tecla": "J"}, dry_run=True)
        assert dados["simulacao"] is True
        assert acao in dados["mensagem"]
    assert chamadas == [], "a simulação de desligar não pode desligar nada"
    assert jogo.listar(tmp_path) == []


def test_a_skill_ligar_desligar_e_tocar(sem_aparelho, monkeypatch, tmp_path):
    monkeypatch.setattr(jogo.dados, "raiz", lambda: tmp_path)
    monkeypatch.setattr(jogo, "ligar", lambda **k: {
        "ligado": True, "serial": SERIAL, "teclas_ativas": ["J", "K"], "teclado": "gancho", "erro": "",
    })
    monkeypatch.setattr(jogo, "desligar", lambda: {"ligado": False})
    monkeypatch.setattr(jogo, "tocar", lambda pacote, tecla: {"ok": True, "tecla": tecla, "x": 972, "y": 1170})
    ligado = _executar(_registro(tmp_path), {"acao": "ligar"})
    assert "Controles ligados" in ligado["mensagem"]
    assert "J, K" in ligado["mensagem"] and "teclado do PC está sendo ouvido" in ligado["mensagem"]
    desligado = _executar(_registro(tmp_path), {"acao": "desligar"})
    assert "voltou ao normal" in desligado["mensagem"]
    toque = _executar(_registro(tmp_path), {"acao": "tocar", "pacote": PACOTE, "tecla": "J"})
    assert toque["mensagem"] == "Toque dado: J em (972, 1170)."


def test_a_skill_ligar_sem_gancho_diz_o_motivo(sem_aparelho, monkeypatch, tmp_path):
    monkeypatch.setattr(jogo.dados, "raiz", lambda: tmp_path)
    monkeypatch.setattr(jogo, "ligar", lambda **k: {
        "ligado": True, "serial": SERIAL, "teclas_ativas": [], "teclado": "pagina",
        "teclado_erro": "O gancho de teclado só existe no Windows.", "erro": "",
    })
    dados = _executar(_registro(tmp_path), {"acao": "ligar"})
    assert "Nenhuma tecla ativa" in dados["mensagem"]
    assert "só existe no Windows" in dados["mensagem"]


def test_a_skill_esquecer(sem_aparelho, monkeypatch, tmp_path):
    monkeypatch.setattr(jogo.dados, "raiz", lambda: tmp_path)
    jogo.salvar_tecla(PACOTE, "J", 0.9, 0.5, raiz=tmp_path)
    jogo.salvar_tecla(PACOTE, "K", 0.8, 0.6, raiz=tmp_path)
    uma = _executar(_registro(tmp_path), {"acao": "esquecer", "pacote": PACOTE, "tecla": "J"})
    assert uma["removida"] is True and "Esqueci a tecla J" in uma["mensagem"]
    nada = _executar(_registro(tmp_path), {"acao": "esquecer", "pacote": PACOTE, "tecla": "J"})
    assert nada["removida"] is False and "Não havia" in nada["mensagem"]
    tudo = _executar(_registro(tmp_path), {"acao": "esquecer", "pacote": PACOTE})
    assert tudo["removido"] is True and "todas as suas teclas" in tudo["mensagem"]
    assert jogo.listar(tmp_path) == []


def test_a_skill_recusa_o_que_nao_conhece(sem_aparelho, tmp_path):
    from server.skill_registry import SkillError

    registro = _registro(tmp_path)
    with pytest.raises(SkillError):
        _executar(registro, {"acao": "jogar"})
    with pytest.raises(SkillError):
        _executar(registro, {"acao": "listar", "fx": 0.5})


def test_a_skill_so_pede_confirmacao_para_o_que_mexe(tmp_path):
    from server.skill_registry import precisa_confirmar

    definicao = _registro(tmp_path).get("celular.jogo")
    for acao in ("aprender", "salvar", "esquecer", "ligar", "desligar", "tocar", "montar"):
        assert precisa_confirmar(definicao, {"acao": acao}) is True
    for acao in ("reconhecer", "listar", "layout", "explicar"):
        assert precisa_confirmar(definicao, {"acao": acao}) is False
    assert precisa_confirmar(definicao, {}) is False, "sem ação, o padrão é reconhecer"


def test_o_chat_escolhe_a_skill_do_jogo(tmp_path):
    """O pedido do dono, com as palavras dele, tem de cair nesta skill."""
    from server import agente_local

    entradas = [agente_local.entrada_de_skill(skill) for skill in _registro(tmp_path).list()]
    ranking = agente_local.pesquisar("faça o jarvis reconhecer o jogo e se adaptar ao meu jogo", entradas)
    assert ranking, "nenhuma skill casou com o pedido"
    assert ranking[0]["entrada"].skill_id == "celular.jogo"
    assert ranking[0]["score"] > ranking[1]["score"], "a segunda colocada não pode empatar"


def test_o_chat_escolhe_a_skill_do_jogo_pelo_botao(tmp_path):
    from server import agente_local

    entradas = [agente_local.entrada_de_skill(skill) for skill in _registro(tmp_path).list()]
    for frase in ("aprende o botao do jogo", "liga os controles do jogo", "qual jogo esta aberto"):
        ranking = agente_local.pesquisar(frase, entradas)
        assert ranking[0]["entrada"].skill_id == "celular.jogo", frase


def test_o_chat_mostra_a_mensagem_pronta_do_jogo():
    from server import agente_local

    resultado = {
        "fonte": "celular.jogo",
        "ok": True,
        "pacote": PACOTE,
        "teclas": [{"tecla": "J", "fx": 0.9, "fy": 0.5}],
        "mensagem": "Na tela do celular está Luta 3D (com.jogo.luta), e eu reconheço: as teclas J viram toque.",
    }
    assert agente_local.formatar_resultado(resultado) == resultado["mensagem"]
    # Sem a marca da skill, o formatador genérico continua o de sempre.
    assert "Luta 3D" not in agente_local.formatar_resultado({"ok": True, "pacote": PACOTE})


# ── 9. o analógico e o layout que o JARVIS monta (0.105.0) ───────────────────
# O que o dono pediu: *"foi meio ruim para configurar o analógico"* e *"a ideia
# é o jarvis ver o layout q o jogo dá e ele mesmo montar as configurações, ai
# se eu quiser mudar o botão ou arrumar a posição vc deixa disponível"*.

def test_salvar_analogico_guarda_centro_e_direcao(tmp_path: Path):
    salvo = jogo.salvar_tecla(
        PACOTE, "W", 0.2, 0.7, tipo="analogico", destino={"fx": 0.2, "fy": 0.55}, raiz=tmp_path,
    )
    assert salvo["tipo"] == "analogico"
    assert salvo["destino"] == {"fx": 0.2, "fy": 0.55}
    assert salvo["teclas"][0] == {
        "tecla": "W", "rotulo": "W", "codigos": ["KeyW"], "tipo": "analogico",
        "fx": 0.2, "fy": 0.7, "destino": {"fx": 0.2, "fy": 0.55},
    }
    # O que está no disco é o que volta.
    assert jogo.listar(tmp_path)[0]["teclas"][0]["destino"] == {"fx": 0.2, "fy": 0.55}


def test_analogico_sem_direcao_nao_pode(tmp_path: Path):
    with pytest.raises(jogo.JogoError) as erro:
        jogo.salvar_tecla(PACOTE, "W", 0.2, 0.7, tipo="analogico", raiz=tmp_path)
    assert "precisa da direção" in str(erro.value)
    with pytest.raises(jogo.JogoError) as erro:
        jogo.salvar_tecla(
            PACOTE, "W", 0.2, 0.7, tipo="analogico", destino={"fx": 0.2, "fy": 0.7}, raiz=tmp_path,
        )
    assert "diferentes" in str(erro.value)
    with pytest.raises(jogo.JogoError) as erro:
        jogo.salvar_tecla(PACOTE, "W", 0.2, 0.7, tipo="manivela", raiz=tmp_path)
    assert "analogico" in str(erro.value)
    assert jogo.listar(tmp_path) == []


def test_analogico_sem_direcao_no_arquivo_volta_a_ser_botao(tmp_path: Path):
    """Um mapa salvo por uma versão errada não pode virar um analógico que
    não sabe para onde ir."""
    jogo.caminho(tmp_path).parent.mkdir(parents=True, exist_ok=True)
    jogo.caminho(tmp_path).write_text(
        json.dumps({"jogos": {PACOTE: {"teclas": {
            "W": {"fx": 0.2, "fy": 0.7, "tipo": "analogico"},
            "A": {"fx": 0.2, "fy": 0.7, "tipo": "analogico", "destino": {"fx": 0.1, "fy": 0.7}},
            "S": {"fx": 0.2, "fy": 0.7, "tipo": "analogico", "destino": {"fx": 5, "fy": 0.7}},
        }}}}),
        encoding="utf-8",
    )
    teclas = {item["tecla"]: item for item in jogo.listar(tmp_path)[0]["teclas"]}
    assert teclas["W"]["tipo"] == "botao" and "destino" not in teclas["W"]
    assert teclas["A"]["tipo"] == "analogico" and teclas["A"]["destino"] == {"fx": 0.1, "fy": 0.7}
    assert teclas["S"]["tipo"] == "botao"


def test_aprender_reconhece_o_arrasto_do_analogico(sem_aparelho, tmp_path: Path):
    encostou = _despejo(cozido=((7, 500.0, 1900.0),))
    arrastou = _despejo(cozido=((7, 500.0, 2100.0),))
    adb = _AdbFalso(janelas=[FOCO_JOGO + DEITADA], despejos=[_despejo(), encostou, arrastou, arrastou])
    aprendido = jogo.aprender(rodar=adb, dormir=lambda _s: None, relogio=_Relogio(0.3), espera=30.0)
    assert aprendido["sugestao"] == "analogico"
    assert "arrastou" in aprendido["resposta"]
    assert jogo._PONTO_PENDENTE["sugestao"] == "analogico"
    assert jogo._PONTO_PENDENTE["inicio"] == aprendido["ponto"]["inicio"]

    # No chat o dono diz só a tecla: o centro é onde o dedo encostou e a
    # direção é onde ele parou.
    salvo = jogo.salvar_tecla("", "W", raiz=tmp_path)
    assert salvo["tipo"] == "analogico"
    assert salvo["ponto"] == {
        "fx": aprendido["ponto"]["inicio"]["fx"], "fy": aprendido["ponto"]["inicio"]["fy"],
    }
    assert salvo["destino"] == {"fx": aprendido["ponto"]["fx"], "fy": aprendido["ponto"]["fy"]}
    assert salvo["destino"] != salvo["ponto"]


def test_montar_grava_varias_teclas_sem_apagar_as_outras(tmp_path: Path):
    jogo.salvar_tecla(PACOTE, "J", 0.9, 0.5, raiz=tmp_path)
    feito = jogo.montar(
        PACOTE,
        [
            {"tecla": "W", "tipo": "analogico", "fx": 0.2, "fy": 0.7, "destino": {"fx": 0.2, "fy": 0.55}},
            {"tecla": "NUMPAD_1", "fx": 0.87, "fy": 0.54},
        ],
        nome="Luta 3D",
        raiz=tmp_path,
    )
    assert feito["ok"] is True
    assert feito["salvas"] == 2
    assert feito["removidas"] == []
    teclas = {item["tecla"]: item for item in jogo.listar(tmp_path)[0]["teclas"]}
    assert set(teclas) == {"J", "W", "NUMPAD_1"}
    assert teclas["W"]["tipo"] == "analogico"
    assert teclas["W"]["destino"] == {"fx": 0.2, "fy": 0.55}
    assert teclas["NUMPAD_1"]["tipo"] == "botao"


def test_montar_troca_o_nome_da_tecla(tmp_path: Path):
    jogo.salvar_tecla(PACOTE, "J", 0.9, 0.5, raiz=tmp_path)
    feito = jogo.montar(
        PACOTE, [{"tecla": "K", "fx": 0.9, "fy": 0.5, "substitui": "J"}], raiz=tmp_path,
    )
    assert feito["removidas"] == ["J"]
    assert [item["tecla"] for item in jogo.listar(tmp_path)[0]["teclas"]] == ["K"]


def test_montar_recusa_o_que_nao_presta_e_nao_grava_nada(tmp_path: Path):
    with pytest.raises(jogo.JogoError):
        jogo.montar(PACOTE, [], raiz=tmp_path)
    with pytest.raises(jogo.JogoError):
        jogo.montar(PACOTE, [{"tecla": "Escape", "fx": 0.5, "fy": 0.5}], raiz=tmp_path)
    with pytest.raises(jogo.JogoError) as erro:
        jogo.montar(
            PACOTE,
            [{"tecla": "J", "fx": 0.5, "fy": 0.5}, {"tecla": "KeyJ", "fx": 0.6, "fy": 0.5}],
            raiz=tmp_path,
        )
    assert "duas vezes" in str(erro.value)
    with pytest.raises(jogo.JogoError):
        jogo.montar(PACOTE, [{"tecla": "J", "fx": 1.5, "fy": 0.5}], raiz=tmp_path)
    with pytest.raises(jogo.JogoError):
        jogo.montar(PACOTE, [{"tecla": "W", "tipo": "analogico", "fx": 0.5, "fy": 0.5}], raiz=tmp_path)
    with pytest.raises(jogo.JogoError):
        jogo.montar("nao é pacote", [{"tecla": "J", "fx": 0.5, "fy": 0.5}], raiz=tmp_path)
    assert jogo.listar(tmp_path) == []


# O layout da luta do dono, como o `layout_do_jogo` leu da tela dele.
DETECCAO = {
    "analogico": {"fx": 0.18, "fy": 0.72, "raio": 0.11, "raio_fy": 0.22},
    "botoes": [
        {"fx": 0.87, "fy": 0.53, "raio": 0.048, "raio_fy": 0.09},
        {"fx": 0.80, "fy": 0.69, "raio": 0.041, "raio_fy": 0.089},
        {"fx": 0.90, "fy": 0.74, "raio": 0.045, "raio_fy": 0.094},
        {"fx": 0.83, "fy": 0.89, "raio": 0.044, "raio_fy": 0.091},
    ],
}
# E o que ele tinha ensinado à mão, do print de 08/12: W, S e D como pontos
# soltos em volta do analógico (não funcionavam) e as quatro teclas do numérico
# nos botões.
CHAVES_DO_DONO = {
    "W": {"fx": 0.22, "fy": 0.56, "tipo": "botao"},
    "S": {"fx": 0.22, "fy": 0.81, "tipo": "botao"},
    "D": {"fx": 0.29, "fy": 0.68, "tipo": "botao"},
    "NUMPAD_0": {"fx": 0.80, "fy": 0.82, "tipo": "botao"},
    "NUMPAD_1": {"fx": 0.86, "fy": 0.71, "tipo": "botao"},
    "NUMPAD_2": {"fx": 0.84, "fy": 0.53, "tipo": "botao"},
    "NUMPAD_3": {"fx": 0.78, "fy": 0.65, "tipo": "botao"},
}


def test_a_proposta_monta_o_analogico_e_guarda_as_teclas_do_dono():
    itens = jogo.montar_proposta(DETECCAO, CHAVES_DO_DONO)
    por_tecla = {item["tecla"]: item for item in itens}
    assert set(por_tecla) == {"W", "A", "S", "D", "NUMPAD_0", "NUMPAD_1", "NUMPAD_2", "NUMPAD_3"}
    for nome in ("W", "A", "S", "D"):
        assert por_tecla[nome]["tipo"] == "analogico"
        assert (por_tecla[nome]["fx"], por_tecla[nome]["fy"]) == (0.18, 0.72)
    # A direção fica a 80% do raio do anel, para o lado da tecla.
    assert por_tecla["W"]["destino"] == {"fx": 0.18, "fy": 0.544}
    assert por_tecla["S"]["destino"] == {"fx": 0.18, "fy": 0.896}
    assert por_tecla["A"]["destino"] == {"fx": 0.092, "fy": 0.72}
    assert por_tecla["D"]["destino"] == {"fx": 0.268, "fy": 0.72}
    # O que ele já tinha colocado continua onde estava.
    assert por_tecla["W"]["origem"] == "mantida"
    assert por_tecla["A"]["origem"] == "sugerida"
    for nome in ("NUMPAD_0", "NUMPAD_1", "NUMPAD_2", "NUMPAD_3"):
        assert por_tecla[nome]["origem"] == "mantida"
        assert por_tecla[nome]["tipo"] == "botao"
    assert por_tecla["NUMPAD_0"]["fy"] == 0.89


def test_a_proposta_sem_nada_salvo_sugere_j_k_l_i():
    itens = jogo.montar_proposta(DETECCAO, {})
    assert [item["tecla"] for item in itens if item["tipo"] == "analogico"] == ["W", "A", "S", "D"]
    assert [item["tecla"] for item in itens if item["tipo"] == "botao"] == ["J", "K", "L", "I"]
    assert all(item["origem"] == "sugerida" for item in itens)


def test_a_proposta_com_wasd_em_botoes_usa_as_setas():
    itens = jogo.montar_proposta(DETECCAO, {"W": {"fx": 0.87, "fy": 0.53, "tipo": "botao"}})
    assert [item["tecla"] for item in itens if item["tipo"] == "analogico"] == [
        "UP", "LEFT", "DOWN", "RIGHT",
    ]
    w = next(item for item in itens if item["tecla"] == "W")
    assert w["tipo"] == "botao" and w["origem"] == "mantida"


def test_a_proposta_sem_analogico():
    itens = jogo.montar_proposta({"analogico": None, "botoes": DETECCAO["botoes"]}, {})
    assert [item["tecla"] for item in itens] == ["J", "K", "L", "I"]


# O layout do print de 09/12: o anel do analógico é fino e transparente por
# cima do cenário, a leitura da tela não o vê, e o dono tinha ensinado as quatro
# direções como botões soltos nos lados do anel.
CHAVES_DO_DONO_SEM_ANEL = {
    "W": {"fx": 0.20, "fy": 0.56, "tipo": "botao"},
    "A": {"fx": 0.14, "fy": 0.70, "tipo": "botao"},
    "S": {"fx": 0.20, "fy": 0.86, "tipo": "botao"},
    "D": {"fx": 0.27, "fy": 0.69, "tipo": "botao"},
    "NUMPAD_0": {"fx": 0.80, "fy": 0.82, "tipo": "botao"},
}
SEM_ANEL = {
    "analogico": None,
    "botoes": [{"fx": 0.69, "fy": 0.83, "raio": 0.028, "raio_fy": 0.05}],
    "largura": 2400,
    "altura": 1080,
    "resposta": "Achei 1 botão na tela do jogo.",
}


def test_a_proposta_sem_anel_monta_o_direcional_com_as_teclas_do_dono():
    """0.105.0 — sem anel na foto, as quatro teclas do dono viram o analógico."""
    itens = jogo.montar_proposta(SEM_ANEL, CHAVES_DO_DONO_SEM_ANEL)
    por_tecla = {item["tecla"]: item for item in itens}
    assert set(por_tecla) == {"W", "A", "S", "D", "NUMPAD_4"}
    for nome in ("W", "A", "S", "D"):
        item = por_tecla[nome]
        assert item["tipo"] == "analogico" and item["origem"] == "mantida"
        # O centro é o meio das quatro; a direção é onde o dono já tocava.
        assert (item["fx"], item["fy"]) == (pytest.approx(0.2025, abs=1e-4), pytest.approx(0.7025, abs=1e-4))
        assert item["destino"] == {"fx": CHAVES_DO_DONO_SEM_ANEL[nome]["fx"], "fy": CHAVES_DO_DONO_SEM_ANEL[nome]["fy"]}
    assert por_tecla["NUMPAD_4"]["tipo"] == "botao" and por_tecla["NUMPAD_4"]["origem"] == "sugerida"


def test_a_proposta_sem_anel_aceita_as_setas():
    chaves = {
        "UP": {"fx": 0.20, "fy": 0.56, "tipo": "botao"},
        "LEFT": {"fx": 0.14, "fy": 0.70, "tipo": "botao"},
        "DOWN": {"fx": 0.20, "fy": 0.86, "tipo": "botao"},
        "RIGHT": {"fx": 0.27, "fy": 0.69, "tipo": "botao"},
    }
    itens = jogo.montar_proposta({"analogico": None, "botoes": []}, chaves)
    assert [item["tecla"] for item in itens] == ["UP", "LEFT", "DOWN", "RIGHT"]
    assert all(item["tipo"] == "analogico" for item in itens)


def test_a_proposta_sem_anel_so_monta_com_as_quatro_teclas_em_cruz():
    sem_d = {nome: ponto for nome, ponto in CHAVES_DO_DONO_SEM_ANEL.items() if nome != "D"}
    assert jogo.montar_proposta({"analogico": None, "botoes": []}, sem_d) == []
    # W abaixo de S não é um direcional.
    trocadas = dict(CHAVES_DO_DONO_SEM_ANEL)
    trocadas["W"], trocadas["S"] = trocadas["S"], trocadas["W"]
    assert jogo.montar_proposta({"analogico": None, "botoes": []}, trocadas) == []
    # Um "direcional" que não é redondo na tela (muito estreito) também não.
    estreito = {
        "W": {"fx": 0.50, "fy": 0.40, "tipo": "botao"},
        "S": {"fx": 0.50, "fy": 0.90, "tipo": "botao"},
        "A": {"fx": 0.47, "fy": 0.65, "tipo": "botao"},
        "D": {"fx": 0.53, "fy": 0.65, "tipo": "botao"},
    }
    assert jogo.montar_proposta({"analogico": None, "botoes": [], "largura": 2400, "altura": 1080}, estreito) == []
    # Uma tecla que já é analógico não é convertida de novo.
    ja_analogico = dict(CHAVES_DO_DONO_SEM_ANEL)
    ja_analogico["W"] = {"fx": 0.20, "fy": 0.70, "tipo": "analogico", "destino": {"fx": 0.20, "fy": 0.56}}
    assert jogo.montar_proposta({"analogico": None, "botoes": []}, ja_analogico) == []


def test_propor_layout_sem_anel_conta_que_usou_as_teclas_do_dono(sem_aparelho, tmp_path: Path, monkeypatch):
    monkeypatch.setattr(
        jogo, "capturar_tela",
        lambda **k: (tela_de_mentira(largura=2340, altura=1080), {"largura": 2340, "altura": 1080}),
    )
    monkeypatch.setattr(jogo.layout_do_jogo, "detectar", lambda _png: dict(SEM_ANEL, largura=2340, altura=1080))
    for nome, ponto in CHAVES_DO_DONO_SEM_ANEL.items():
        jogo.salvar_tecla(PACOTE, nome, ponto["fx"], ponto["fy"], raiz=tmp_path)
    proposta = jogo.propor_layout(rodar=_AdbFalso(janelas=[FOCO_JOGO + DEITADA]), raiz=tmp_path)
    assert "Não vi o anel do analógico" in proposta["resposta"]
    assert "W, A, S, D" in proposta["resposta"]
    assert [item["tecla"] for item in proposta["teclas"] if item["tipo"] == "analogico"] == ["W", "A", "S", "D"]
    # E o que o dono já tinha nos botões continua salvo: propor não grava nada.
    salvas = {jogo.carregar(tmp_path)["jogos"][PACOTE]["teclas"][nome]["tipo"] for nome in ("W", "A", "S", "D")}
    assert salvas == {"botao"}


def test_a_proposta_de_botao_novo_segue_o_numerico_do_dono():
    chaves = dict(CHAVES_DO_DONO)
    chaves["NUMPAD_4"] = {"fx": 0.5, "fy": 0.5, "tipo": "botao"}
    deteccao = {**DETECCAO, "botoes": [*DETECCAO["botoes"], {"fx": 0.68, "fy": 0.83, "raio": 0.03, "raio_fy": 0.06}]}
    itens = jogo.montar_proposta(deteccao, chaves)
    novo = next(item for item in itens if item["fx"] == 0.68)
    assert novo["tecla"] == "NUMPAD_5" and novo["origem"] == "sugerida"


def test_propor_layout_le_a_tela_e_nao_grava(sem_aparelho, tmp_path: Path, monkeypatch):
    monkeypatch.setattr(
        jogo, "capturar_tela",
        lambda **k: (tela_de_mentira(largura=2340, altura=1080), {"largura": 2340, "altura": 1080}),
    )
    adb = _AdbFalso(janelas=[FOCO_JOGO + DEITADA])
    proposta = jogo.propor_layout(rodar=adb, raiz=tmp_path)
    assert proposta["ok"] is True
    assert proposta["pacote"] == PACOTE
    assert proposta["tela"] == {"largura": 2340, "altura": 1080}
    assert proposta["analogico"]["fx"] == pytest.approx(0.2, abs=0.01)
    assert len(proposta["botoes"]) == 4
    assert [item["tecla"] for item in proposta["teclas"] if item["tipo"] == "analogico"] == [
        "W", "A", "S", "D",
    ]
    assert jogo.listar(tmp_path) == [], "propor não grava nada"


def test_propor_layout_recusa_a_barra_do_sistema(sem_aparelho, tmp_path: Path):
    adb = _AdbFalso(janelas=["  mCurrentFocus=Window{1 u0 com.android.systemui/com.android.systemui.ImageWallpaper}\n"])
    with pytest.raises(jogo.JogoError) as erro:
        jogo.propor_layout(rodar=adb, raiz=tmp_path)
    assert "barra do sistema" in str(erro.value)


def test_propor_layout_sem_app_aberto(sem_aparelho, tmp_path: Path):
    with pytest.raises(jogo.JogoError) as erro:
        jogo.propor_layout(rodar=_AdbFalso(janelas=["  mCurrentFocus=null\n"]), raiz=tmp_path)
    assert "nenhum app aberto" in str(erro.value)


def test_analogico_desce_no_centro_e_desliza_ate_a_direcao(sem_aparelho, tmp_path, par_de_soquetes):
    a, b = par_de_soquetes
    jogo.salvar_tecla(
        PACOTE, "W", 0.5, 0.5, tipo="analogico", destino={"fx": 0.5, "fy": 0.4}, raiz=tmp_path,
    )
    sessao = _sessao(tmp_path, a, plataforma="posix")
    sessao.ligar()
    try:
        feito = sessao.apertar(PACOTE, "W")
        assert feito == {
            "ok": True, "tecla": "W", "x": 540, "y": 1170, "destino": {"x": 540, "y": 936},
        }
        eventos = [_toque(b.recv(32)) for _ in range(4)]
        assert [evento[0] for evento in eventos] == [
            mapeamento.ACAO_DOWN, mapeamento.ACAO_MOVE, mapeamento.ACAO_MOVE, mapeamento.ACAO_MOVE,
        ]
        assert eventos[0][2:4] == (540, 1170), "desce no centro do analógico"
        assert eventos[-1][2:4] == (540, 936), "e vai até a direção"
        alturas = [evento[3] for evento in eventos[1:]]
        assert alturas == sorted(alturas, reverse=True) and len(set(alturas)) == 3, "em três passos"

        sessao.soltar(PACOTE, "W")
        soltou = _toque(b.recv(32))
        assert soltou[0] == mapeamento.ACAO_UP
        assert soltou[2:4] == (540, 936), "solta de onde o dedo estava"
        assert sessao.estado()["abaixadas"] == []
    finally:
        sessao.desligar()


def test_duas_direcoes_do_mesmo_analogico_viram_a_diagonal(sem_aparelho, tmp_path, par_de_soquetes):
    a, b = par_de_soquetes
    jogo.salvar_tecla(PACOTE, "W", 0.5, 0.5, tipo="analogico", destino={"fx": 0.5, "fy": 0.4}, raiz=tmp_path)
    jogo.salvar_tecla(PACOTE, "D", 0.5, 0.5, tipo="analogico", destino={"fx": 0.6, "fy": 0.5}, raiz=tmp_path)
    sessao = _sessao(tmp_path, a, plataforma="posix")
    sessao.ligar()
    try:
        sessao.apertar(PACOTE, "W")
        for _ in range(4):
            _toque(b.recv(32))
        sessao.apertar(PACOTE, "D")
        eventos = [_toque(b.recv(32)) for _ in range(5)]
        assert eventos[0][0] == mapeamento.ACAO_DOWN
        assert all(evento[0] == mapeamento.ACAO_MOVE for evento in eventos[1:])
        # W + D: para cima e para a direita, a 45°, no alcance da maior direção.
        diagonal = (705, 1005)
        assert eventos[1][2:4] == diagonal, "o W já na tela vai para a diagonal"
        assert eventos[-1][2:4] == diagonal

        sessao.soltar(PACOTE, "W")
        soltou = _toque(b.recv(32))
        assert soltou[0] == mapeamento.ACAO_UP and soltou[2:4] == diagonal
        voltou = _toque(b.recv(32))
        assert voltou[0] == mapeamento.ACAO_MOVE
        assert voltou[2:4] == (648, 1170), "o D que ficou volta para a direção dele"
    finally:
        sessao.desligar()


def test_o_teste_de_um_analogico_mostra_o_dedo_andando(sem_aparelho, tmp_path, par_de_soquetes):
    a, b = par_de_soquetes
    jogo.salvar_tecla(
        PACOTE, "W", 0.5, 0.5, tipo="analogico", destino={"fx": 0.5, "fy": 0.4}, raiz=tmp_path,
    )
    sessao = _sessao(tmp_path, a, plataforma="posix")
    sessao.ligar()
    try:
        feito = sessao.tocar(PACOTE, "W")
        assert feito["destino"] == {"x": 540, "y": 936}
        eventos = [_toque(b.recv(32)) for _ in range(5)]
        assert [evento[0] for evento in eventos] == [
            mapeamento.ACAO_DOWN, mapeamento.ACAO_MOVE, mapeamento.ACAO_MOVE,
            mapeamento.ACAO_MOVE, mapeamento.ACAO_UP,
        ]
    finally:
        sessao.desligar()


def test_analogicos_de_direcionais_diferentes_nao_se_misturam(sem_aparelho, tmp_path, par_de_soquetes):
    """Dois analógicos em lados opostos da tela (jogo de duas alavancas): cada
    um mexe só o seu."""
    a, b = par_de_soquetes
    jogo.salvar_tecla(PACOTE, "W", 0.2, 0.5, tipo="analogico", destino={"fx": 0.2, "fy": 0.4}, raiz=tmp_path)
    jogo.salvar_tecla(PACOTE, "UP", 0.8, 0.5, tipo="analogico", destino={"fx": 0.8, "fy": 0.4}, raiz=tmp_path)
    sessao = _sessao(tmp_path, a, plataforma="posix")
    sessao.ligar()
    try:
        sessao.apertar(PACOTE, "W")
        for _ in range(4):
            _toque(b.recv(32))
        sessao.apertar(PACOTE, "UP")
        eventos = [_toque(b.recv(32)) for _ in range(4)]
        assert eventos[0][2:4] == (864, 1170)
        assert eventos[-1][2:4] == (864, 936)
        assert all(evento[2] == 864 for evento in eventos[1:]), "o segundo analógico só mexe o dele"
        b.settimeout(0.2)
        with pytest.raises(socket.timeout):
            b.recv(32)  # o dedo do W, que já está onde devia, não recebe nada
    finally:
        sessao.desligar()


def test_a_skill_layout_propoe_e_montar_grava(sem_aparelho, monkeypatch, tmp_path):
    """0.105.0 — no chat: “vê o layout” propõe (sem gravar); “aplica o layout”
    grava o que o dono revisou."""
    monkeypatch.setattr(jogo.dados, "raiz", lambda: tmp_path)
    monkeypatch.setattr(celular, "_rodar", _AdbFalso(janelas=[FOCO_JOGO + DEITADA]))
    monkeypatch.setattr(
        jogo, "capturar_tela",
        lambda **k: (tela_de_mentira(largura=2340, altura=1080), {"largura": 2340, "altura": 1080}),
    )
    proposta = _executar(_registro(tmp_path), {"acao": "layout"})
    assert proposta["ok"] is True
    assert proposta["pacote"] == PACOTE
    assert "W, A, S, D" in proposta["mensagem"]
    assert "J, K, L, I" in proposta["mensagem"]
    assert "Nada foi gravado" in proposta["mensagem"]
    assert jogo.listar(tmp_path) == []

    # Em simulação, nem a foto da tela é tirada.
    simulado = _executar(_registro(tmp_path), {"acao": "layout"}, dry_run=True)
    assert simulado["simulacao"] is True

    # O dono muda uma tecla da proposta e aplica.
    teclas = [dict(item) for item in proposta["teclas"]]
    teclas[-1]["tecla"] = "NUMPAD_1"
    feito = _executar(_registro(tmp_path), {"acao": "montar", "pacote": PACOTE, "teclas": teclas})
    assert feito["ok"] is True and feito["salvas"] == len(teclas)
    assert "NUM 1" in feito["mensagem"], "a mensagem usa o rótulo da tela"
    salvas = {item["tecla"]: item for item in jogo.listar(tmp_path)[0]["teclas"]}
    assert set(salvas) == {"W", "A", "S", "D", "J", "K", "L", "NUMPAD_1"}
    assert salvas["W"]["tipo"] == "analogico"


def test_a_skill_montar_sem_teclas_recusa(sem_aparelho, monkeypatch, tmp_path):
    from server.skill_registry import SkillError

    monkeypatch.setattr(jogo.dados, "raiz", lambda: tmp_path)
    with pytest.raises(SkillError):
        _executar(_registro(tmp_path), {"acao": "montar", "pacote": PACOTE})
    assert jogo.listar(tmp_path) == []
