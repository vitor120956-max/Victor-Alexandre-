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
        "teclas": [{"tecla": "J", "rotulo": "J", "codigos": ["KeyJ"], "fx": 0.9, "fy": 0.5}],
        "tecla": "J",
        "ponto": {"fx": 0.9, "fy": 0.5},
    }
    # A lista da tela não tem o "recado" de quem salvou: só o jogo e as teclas.
    assert jogo.listar(tmp_path) == [
        {
            "pacote": PACOTE,
            "nome": "Luta 3D",
            "teclas": [{"tecla": "J", "rotulo": "J", "codigos": ["KeyJ"], "fx": 0.9, "fy": 0.5}],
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
        "tecla": "K", "rotulo": "K", "codigos": ["KeyK"], "fx": 0.75, "fy": 0.25,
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
    assert jogo._PONTO_PENDENTE == {"pacote": PACOTE, "fx": aprendido["ponto"]["fx"], "fy": aprendido["ponto"]["fy"]}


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
        assert sessao.estado()["abaixadas"] == ["J"]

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
    for acao in ("aprender", "salvar", "esquecer", "ligar", "desligar", "tocar"):
        assert precisa_confirmar(definicao, {"acao": acao}) is True
    for acao in ("reconhecer", "listar", "explicar"):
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
