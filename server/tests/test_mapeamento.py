"""0.102.0 — o primeiro tijolo do mapeamento de teclas: a conexão de toque.

O que este arquivo prova, e o que ele **não** prova.

**Prova:** que os 32 bytes do toque são os que o scrcpy 5.0.1 lê (conferido na
fonte, nas duas pontas); que a sessão sobe na ordem certa e limpa tudo o que
deixou no aparelho; que o túnel aponta para o socket que o servidor realmente
abre; que um dedo não fica preso quando a conexão cai; que a tela gira junto
com a coordenada; que a bolinha do toque é ligada e restaurada; e que o
relatório diz onde parou, em vez de um "não deu" sem pista.

**Não prova:** que o aparelho do dono recebe o toque. Não há aparelho aqui. É
por isso que existe o botão de teste na tela — o dono aperta, o JARVIS faz, e
o relatório volta.
"""

from __future__ import annotations

import asyncio
import os
import socket
import struct
import subprocess
from pathlib import Path

import pytest

from server import mapeamento


SERIAL = "192.168.15.22:38413"
JAR = "/data/local/tmp/scrcpy-server-jarvis-mapa.jar"
EM_PE = "  Display: mDisplayId=0\n    init=1080x2340 420dpi cur=1080x2340 app=1080x2340 rng=1080x1080-2340x2340\n"
DEITADA = "  Display: mDisplayId=0\n    init=1080x2340 420dpi cur=2340x1080 app=2340x1080 rng=1080x1080-2340x2340\n"


# ── 1. os 32 bytes ───────────────────────────────────────────────────────────

def test_a_mensagem_de_toque_tem_o_layout_da_fonte_do_scrcpy():
    """Byte a byte, como o `app/src/control_msg.c` escreve e o
    `ControlMessageReader.java` lê:

        tipo(1) ação(1) ponteiro(8) x(4) y(4) largura(2) altura(2)
        pressão(2) botão da ação(4) botões(4) = 32 bytes, big-endian
    """
    bytes_ = mapeamento.mensagem_de_toque(
        mapeamento.ACAO_DOWN, 100, 540, 1170, 1080, 2340
    )
    esperado = bytes.fromhex(
        "02"                # tipo = INJECT_TOUCH_EVENT
        "00"                # ação = ACTION_DOWN
        "0000000000000064"  # ponteiro 100
        "0000021c"          # x = 540
        "00000492"          # y = 1170
        "0438"              # largura = 1080
        "0924"              # altura = 2340
        "ffff"              # pressão 1,0 em ponto fixo de 16 bits
        "00000000"          # botão da ação
        "00000000"          # botões
    )
    assert len(bytes_) == 32
    assert bytes_ == esperado


def test_cada_acao_tem_o_seu_numero():
    for acao, numero in ((mapeamento.ACAO_DOWN, 0), (mapeamento.ACAO_UP, 1),
                         (mapeamento.ACAO_MOVE, 2), (mapeamento.ACAO_CANCEL, 3)):
        assert mapeamento.mensagem_de_toque(acao, 100, 0, 0, 10, 10)[1] == numero


def test_a_pressao_vai_de_zero_a_um_em_ponto_fixo():
    nada = mapeamento.mensagem_de_toque(mapeamento.ACAO_UP, 100, 0, 0, 10, 10, pressao=0.0)
    tudo = mapeamento.mensagem_de_toque(mapeamento.ACAO_DOWN, 100, 0, 0, 10, 10, pressao=1.0)
    meia = mapeamento.mensagem_de_toque(mapeamento.ACAO_DOWN, 100, 0, 0, 10, 10, pressao=0.5)
    assert struct.unpack(">H", nada[22:24])[0] == 0
    assert struct.unpack(">H", tudo[22:24])[0] == 0xFFFF
    assert struct.unpack(">H", meia[22:24])[0] == 0x8000


def test_ponto_fora_da_tela_e_recusado_antes_de_ir_ao_aparelho():
    """Com `video=false` o servidor usa a coordenada crua: um ponto fora da
    tela é um dedo tocando o nada — e o dono não veria erro nenhum."""
    with pytest.raises(mapeamento.MapeamentoError) as erro:
        mapeamento.mensagem_de_toque(mapeamento.ACAO_DOWN, 100, 1080, 10, 1080, 2340)
    assert "fora da tela" in str(erro.value)
    with pytest.raises(mapeamento.MapeamentoError):
        mapeamento.mensagem_de_toque(mapeamento.ACAO_DOWN, 100, 10, 2340, 1080, 2340)


def test_acao_desconhecida_nao_vira_lixo_na_conexao():
    with pytest.raises(mapeamento.MapeamentoError):
        mapeamento.mensagem_de_toque(9, 100, 0, 0, 10, 10)


# ── 2. a tela na rotação de agora ────────────────────────────────────────────

class AdbFalso:
    """Um `adb` de mentira que sabe o que a sessão de toque pergunta."""

    def __init__(self, *, giro="0", tamanho="Physical size: 1080x2340", janelas=EM_PE,
                 acordado=True, bolinha="0", jar_no_aparelho=True, falhar_push=False,
                 falhar_forward=False, falhar_bolinha=False, scrcpy="scrcpy 5.0.1",
                 estado_adb="device", tunel=True, logcat=""):
        # 0.103.3 — o que a evidência da conexão caída pergunta ao adb.
        self.estado_adb = estado_adb
        self.tunel = tunel
        self.logcat = logcat
        self.giro = giro
        self.tamanho = tamanho
        self.janelas = janelas
        self.acordado = acordado
        self.bolinha = bolinha
        self.jar_no_aparelho = jar_no_aparelho
        self.falhar_push = falhar_push
        self.falhar_forward = falhar_forward
        self.falhar_bolinha = falhar_bolinha
        self.scrcpy = scrcpy
        self.comandos: list[list[str]] = []

    def __call__(self, argumentos, timeout=45):
        self.comandos.append(list(argumentos))
        cauda = list(argumentos[3:]) if argumentos[1:2] == ["-s"] else list(argumentos)

        if argumentos[0].endswith(("scrcpy.exe", "scrcpy")) and "--version" in argumentos:
            return 0, self.scrcpy, ""
        if cauda[:2] == ["shell", "ls"]:
            if not self.jar_no_aparelho:
                return 1, "", "No such file or directory"
            return 0, f"-rw-r--r-- 1 shell shell 123456 2026-10-23 12:00 {JAR}", ""
        if cauda[:1] == ["push"]:
            if self.falhar_push:
                return 1, "", "adb: error: failed to copy"
            self.jar_no_aparelho = True
            return 0, "1 file pushed", ""
        if cauda[:1] == ["forward"]:
            if "--list" in cauda:
                lista = f"{SERIAL} tcp:51234 localabstract:scrcpy_2aac2880\n" if self.tunel else ""
                return 0, lista, ""
            if "--remove" in cauda:
                return 0, "", ""
            if self.falhar_forward:
                return 1, "", "adb: error: cannot bind"
            return 0, "51234\n", ""
        if cauda[:2] == ["shell", "wm"]:
            return 0, self.tamanho, ""
        if cauda[:3] == ["shell", "dumpsys", "window"]:
            return 0, self.janelas, ""
        if cauda[:3] == ["shell", "dumpsys", "power"]:
            estado = "Awake" if self.acordado else "Asleep"
            return 0, f"Power Manager State:\n  mDirty=0\n  mWakefulness={estado}\n", ""
        if cauda[:1] == ["get-state"]:
            return 0, self.estado_adb + "\n", ""
        if cauda[:1] == ["logcat"] or cauda[:2] == ["shell", "logcat"]:
            return 0, self.logcat, ""
        if cauda[:3] == ["shell", "settings", "get"]:
            if cauda[4] == "user_rotation":
                return 0, self.giro, ""
            if cauda[4] == "show_touches":
                return 0, self.bolinha, ""
        if cauda[:3] == ["shell", "settings", "put"] and cauda[4] == "show_touches":
            if self.falhar_bolinha:
                return 1, "", "Exception while writing settings"
            self.bolinha = cauda[5]
            return 0, "", ""
        return 0, "", ""


class ProcessoFalso:
    """O `adb shell` que roda o servidor de toque: PID na primeira linha."""

    def __init__(self, argumentos, saida="4321\n[server] INFO: Device: [samsung] SM-A346M (Android 16)\n", **k):
        self.args = argumentos
        self.stdout = iter(saida.splitlines(keepends=True))
        self.morto = False

    def poll(self):
        return None if not self.morto else 0

    def kill(self):
        self.morto = True


class _Relogio:
    """Um relógio que anda 0,1 s por chamada: os testes não esperam nada."""

    def __init__(self):
        self.t = 0.0

    def __call__(self):
        self.t += 0.1
        return self.t


@pytest.fixture
def par_de_soquetes():
    """Um par de sockets locais: um lado é o JARVIS, o outro é o "aparelho"."""
    a, b = socket.socketpair()
    yield a, b
    for s in (a, b):
        try:
            s.close()
        except OSError:
            pass


def _jar(tmp_path: Path) -> Path:
    jar = tmp_path / "scrcpy-server"
    jar.write_bytes(b"x" * 123456)
    return jar


def _sessao(jar: Path, a, adb=None, **k):
    return mapeamento.SessaoDeToque(
        SERIAL, adb="adb", versao="5.0.1", jar_local=jar, rodar=adb or AdbFalso(),
        abrir_processo=lambda argumentos, **kw: ProcessoFalso(argumentos),
        conectar=lambda endereco, timeout: a,
        dormir=lambda _s: None, relogio=_Relogio(), **k,
    )


@pytest.fixture
def sessao(tmp_path, par_de_soquetes):
    a, _b = par_de_soquetes
    return _sessao(_jar(tmp_path), a)


def _lido_do_aparelho(b: socket.socket, quantos: int) -> bytes:
    b.settimeout(1.0)
    return b.recv(quantos)


def _campos(b: socket.socket, quantas: int) -> list[tuple]:
    """As primeiras `quantas` mensagens de 32 bytes que o "aparelho" recebeu."""
    b.settimeout(1.0)
    lidos = b""
    while len(lidos) < quantas * 32:
        pedaco = b.recv(quantas * 32 - len(lidos))
        assert pedaco, f"o aparelho recebeu só {len(lidos)} bytes"
        lidos += pedaco
    return [struct.unpack(mapeamento.FORMATO_DO_TOQUE, lidos[i * 32:(i + 1) * 32]) for i in range(quantas)]


def test_a_tela_deitada_vem_do_gerenciador_de_janelas():
    """O `cur=` do `dumpsys window displays` já está na rotação de agora. É ele
    que vale — o `user_rotation` abaixo diz "0" e está errado."""
    tela = mapeamento.tela_atual(SERIAL, "adb", AdbFalso(giro="0", janelas=DEITADA))
    assert (tela["largura"], tela["altura"]) == (2340, 1080)
    assert tela["girada"] is True
    assert tela["fonte"] == "dumpsys window"


def test_a_tela_em_pe_vem_do_gerenciador_de_janelas():
    tela = mapeamento.tela_atual(SERIAL, "adb", AdbFalso(giro="3", janelas=EM_PE))
    assert (tela["largura"], tela["altura"]) == (1080, 2340)
    assert tela["girada"] is False


def test_sem_cur_o_giro_travado_e_o_fallback():
    """Se o despejo não trouxer o `cur=`, cai no que o dono travou em "Opções"."""
    tela = mapeamento.tela_atual(SERIAL, "adb", AdbFalso(giro="1", janelas="(sem cur)"))
    assert (tela["largura"], tela["altura"]) == (2340, 1080)
    assert tela["fonte"] == "user_rotation"
    tela = mapeamento.tela_atual(SERIAL, "adb", AdbFalso(giro="0", janelas="(sem cur)"))
    assert (tela["largura"], tela["altura"]) == (1080, 2340)


def test_cur_que_nao_e_a_tela_do_wm_size_e_ignorado():
    """Um `cur=` de outro lugar do despejo não pode virar o tamanho da tela."""
    tela = mapeamento.tela_atual(
        SERIAL, "adb", AdbFalso(giro="0", janelas="  cur=100x200\n")
    )
    assert (tela["largura"], tela["altura"]) == (1080, 2340)
    assert tela["fonte"] == "user_rotation"


def test_o_override_do_wm_size_vence_o_fisico():
    tamanho = "Physical size: 1080x2340\nOverride size: 720x1560\n"
    janelas = EM_PE.replace("1080x2340", "720x1560")
    tela = mapeamento.tela_atual(SERIAL, "adb", AdbFalso(tamanho=tamanho, janelas=janelas))
    assert (tela["largura"], tela["altura"]) == (720, 1560)


def test_wm_size_sem_tamanho_e_erro_que_diz_o_que_veio():
    with pytest.raises(mapeamento.MapeamentoError) as erro:
        mapeamento.tela_atual(SERIAL, "adb", AdbFalso(tamanho=""))
    assert "não devolveu o tamanho" in str(erro.value)


def test_tela_ligada_le_o_dumpsys_power():
    assert mapeamento.tela_ligada(SERIAL, "adb", AdbFalso(acordado=True)) is True
    assert mapeamento.tela_ligada(SERIAL, "adb", AdbFalso(acordado=False)) is False
    assert mapeamento.tela_ligada(SERIAL, "adb", AdbFalso()) is not None


# ── 3. a sessão ──────────────────────────────────────────────────────────────

def test_a_sessao_sobe_na_ordem_e_limpa_o_que_deixou(sessao):
    sessao.abrir()
    nomes = [p["nome"] for p in sessao.passos]
    assert nomes == [
        "servidor de toque no celular", "servidor de toque", "túnel adb", "conexão", "tela",
    ], nomes
    assert all(p["ok"] for p in sessao.passos), sessao.passos
    assert sessao.porta == 51234
    assert sessao.largura == 1080 and sessao.altura == 2340

    sessao.fechar()
    linhas = [" ".join(c) for c in sessao.executar.comandos]  # type: ignore[attr-defined]
    assert any("forward --remove tcp:51234" in l for l in linhas), linhas
    assert any(f"rm -f {JAR}" in l for l in linhas), linhas


def test_o_tunel_aponta_para_o_socket_que_o_servidor_abre(sessao):
    """O nome do socket vem da fonte do scrcpy 5.0.1, em
    `server/.../device/DesktopConnection.java`:

        private static final String SOCKET_NAME_PREFIX = "scrcpy";
        return SOCKET_NAME_PREFIX + String.format("_%08x", scid);

    Um `scpy_` (sem o "rc") faria o túnel apontar para um socket que não
    existe: o servidor ficaria esperando e o teste pararia em "não atendeu".
    Dublê nenhum pega isso — só a fonte, e este teste.
    """
    sessao.abrir()
    scid = f"{sessao.scid:08x}"
    tuneis = [c for c in sessao.executar.comandos if c[3:4] == ["forward"] and "--remove" not in c]
    assert len(tuneis) == 1, tuneis
    assert tuneis[0][-1] == f"localabstract:scrcpy_{scid}"
    assert f"scid={scid}" in sessao.processo.args[-1]


def test_o_servidor_e_iniciado_so_com_controle_e_sem_mexer_no_aparelho(sessao):
    sessao.abrir()
    comando = sessao.processo.args[-1]  # o que vai para o shell do aparelho
    assert "com.genymobile.scrcpy.Server 5.0.1" in comando
    assert f"scid={sessao.scid:08x}" in comando
    assert "video=false" in comando and "audio=false" in comando and "control=true" in comando
    assert "tunnel_forward=true" in comando
    # `cleanup=false`: o servidor não pode apagar o jar do scrcpy principal nem
    # restaurar ajustes que não foi ele quem mudou.
    assert "cleanup=false" in comando
    # `power_on=false`: o teste não acorda a tela do dono.
    assert "power_on=false" in comando
    # `echo $$; exec` dá o PID remoto para o JARVIS poder encerrar.
    assert comando.startswith("echo $$; exec ")
    # O `CLASSPATH` é argumento do `env`, nunca o nome do comando do `exec`.
    assert f"exec env CLASSPATH={JAR} app_process" in comando


def test_o_comando_do_servidor_roda_num_shell_de_verdade(tmp_path):
    """O que o JARVIS manda ao `sh` do celular tem de funcionar num `sh` real.

    0.105.0 — o print do dono no Testar o toque da 0.104.0:
    `/system/bin/sh: CLASSPATH=/data/local/tmp/scrcpy-server-jarvis-mapa.jar:
    inaccessible or not found`. `exec CLASSPATH=… app_process …` faz o `exec`
    procurar um comando chamado `CLASSPATH=…` — nenhum servidor de toque sobe,
    nenhuma tecla funciona. Aqui o comando roda de verdade, com um `app_process`
    de mentira no `PATH`; e o conserto é provado junto com o defeito.
    """
    pasta = tmp_path / "bin"
    pasta.mkdir()
    falso = pasta / "app_process"
    falso.write_text(
        "#!/bin/sh\necho \"servidor no ar: CLASSPATH=$CLASSPATH\"\necho \"args: $*\"\n",
        encoding="utf-8",
    )
    falso.chmod(0o755)
    ambiente = {**os.environ, "PATH": f"{pasta}{os.pathsep}{os.environ.get('PATH', '')}"}
    sessao = _sessao(_jar(tmp_path), None)

    def rodar(comando: str) -> str:
        feito = subprocess.run(
            ["sh", "-c", comando], capture_output=True, text=True, timeout=30, env=ambiente
        )
        return feito.stdout + feito.stderr

    certo = rodar(sessao._comando_do_servidor())
    assert f"servidor no ar: CLASSPATH={JAR}" in certo
    assert "args: / com.genymobile.scrcpy.Server 5.0.1" in certo
    assert "not found" not in certo

    # O defeito da 0.104.0, com o mesmo `app_process` de mentira: não roda.
    quebrado = sessao._comando_do_servidor().replace("exec env CLASSPATH=", "exec CLASSPATH=")
    assert "servidor no ar" not in rodar(quebrado)


def test_o_tunel_que_aceita_e_fecha_nao_conta_como_conexao(tmp_path):
    """O `adb forward` aceita a conexão do PC mesmo sem servidor no aparelho.

    0.105.0 — sem esta prova, `abrir()` voltava com a conexão morta e a tela
    dizia "Controles ligados" sem nada funcionar (foi o que o dono viu).
    """
    tentativas = {"n": 0}

    def tunel(_endereco, _timeout):
        tentativas["n"] += 1
        lado_do_pc, lado_do_aparelho = socket.socketpair()
        lado_do_aparelho.close()  # o adb fecha logo depois: não há servidor lá
        return lado_do_pc

    s = mapeamento.SessaoDeToque(
        SERIAL, adb="adb", versao="5.0.1", jar_local=_jar(tmp_path), rodar=AdbFalso(),
        abrir_processo=lambda argumentos, **kw: ProcessoFalso(argumentos),
        conectar=tunel, dormir=lambda _s: None, relogio=_Relogio(),
    )
    with pytest.raises(mapeamento.MapeamentoError) as erro:
        s.abrir()
    assert "não atendeu" in str(erro.value)
    assert "o túnel do adb aceitou a conexão" in str(erro.value)
    assert tentativas["n"] > 1, "o JARVIS desistiu na primeira conexão morta"
    assert s.soquete is None


def test_o_jar_e_copiado_so_quando_falta(tmp_path, par_de_soquetes):
    a, _b = par_de_soquetes
    jar = _jar(tmp_path)

    adb = AdbFalso(jar_no_aparelho=False)
    _sessao(jar, a, adb=adb).abrir()
    assert any(c[3:4] == ["push"] for c in adb.comandos), "o jar não foi copiado"

    ja = AdbFalso(jar_no_aparelho=True)
    _sessao(jar, a, adb=ja).abrir()
    assert not any(c[3:4] == ["push"] for c in ja.comandos), "copiou de novo o que já estava lá"


def test_um_toque_desce_e_solta_com_o_mesmo_ponteiro(sessao, par_de_soquetes):
    _a, b = par_de_soquetes
    sessao.abrir()
    sessao.tocar(540, 1170)
    descer, soltar = _campos(b, 2)
    assert descer == (2, mapeamento.ACAO_DOWN, 100, 540, 1170, 1080, 2340, 0xFFFF, 0, 0)
    assert soltar == (2, mapeamento.ACAO_UP, 100, 540, 1170, 1080, 2340, 0xFFFF, 0, 0)


def test_arrastar_desce_desliza_e_solta(sessao, par_de_soquetes):
    _a, b = par_de_soquetes
    sessao.abrir()
    sessao.arrastar(100, 540, 1170, 720, 1170, passos=10, duracao=0.5)
    campos = _campos(b, 12)
    assert [c[1] for c in campos] == (
        [mapeamento.ACAO_DOWN] + [mapeamento.ACAO_MOVE] * 10 + [mapeamento.ACAO_UP]
    )
    assert [c[3] for c in campos] == [540, 558, 576, 594, 612, 630, 648, 666, 684, 702, 720, 720]
    assert all(c[4] == 1170 for c in campos)
    assert not sessao.abaixados


def test_dois_dedos_ao_mesmo_tempo(sessao, par_de_soquetes):
    """Jogar pede dois dedos: o direcional e o botão de tiro, juntos."""
    _a, b = par_de_soquetes
    sessao.abrir()
    sessao.descer(100, 200, 1700)
    sessao.descer(101, 900, 1700)
    sessao.mover(100, 260, 1650)
    sessao.soltar(101, 900, 1700)
    sessao.soltar(100, 260, 1650)

    campos = _campos(b, 5)
    assert [(c[1], c[2]) for c in campos] == [
        (mapeamento.ACAO_DOWN, 100), (mapeamento.ACAO_DOWN, 101),
        (mapeamento.ACAO_MOVE, 100), (mapeamento.ACAO_UP, 101), (mapeamento.ACAO_UP, 100),
    ]
    assert not sessao.abaixados


def test_nao_se_move_um_dedo_que_nao_esta_na_tela(sessao):
    sessao.abrir()
    with pytest.raises(mapeamento.MapeamentoError) as erro:
        sessao.mover(102, 10, 10)
    assert "não está na tela" in str(erro.value)


def test_ponteiro_fora_da_faixa_do_jarvis_e_recusado(sessao):
    sessao.abrir()
    with pytest.raises(mapeamento.MapeamentoError):
        sessao.descer(-1, 10, 10)  # -1 é o mouse do scrcpy
    with pytest.raises(mapeamento.MapeamentoError):
        sessao.descer(200, 10, 10)


def test_dedo_abaixado_e_solto_antes_de_fechar(sessao, par_de_soquetes):
    """Um dedo que fica abaixado quando a conexão cai fica **preso** na tela:
    o jogo continua andando sozinho. O soltar vem antes de fechar."""
    _a, b = par_de_soquetes
    sessao.abrir()
    sessao.descer(100, 200, 1700)
    sessao.descer(101, 900, 1700)
    sessao.fechar()

    lidos = b""
    b.settimeout(1.0)
    try:
        while True:
            pedaco = b.recv(4096)
            if not pedaco:
                break
            lidos += pedaco
    except (socket.timeout, OSError):
        pass
    soltas = [
        struct.unpack(mapeamento.FORMATO_DO_TOQUE, lidos[i:i + 32])[2]
        for i in range(0, len(lidos) - 31, 32)
        if lidos[i + 1] == mapeamento.ACAO_UP
    ]
    assert soltas == [100, 101], soltas


def test_a_bolinha_e_ligada_e_depois_restaurada(tmp_path, par_de_soquetes):
    a, _b = par_de_soquetes
    adb = AdbFalso(bolinha="0")
    s = _sessao(_jar(tmp_path), a, adb=adb, mostrar_toque=True)
    s.abrir()
    assert [p["nome"] for p in s.passos][-2:] == ["bolinha de toque", "tela"]
    assert adb.bolinha == "1"
    assert s.passos[-2]["detalhe"] == "ligada"

    s.fechar()
    assert adb.bolinha == "0", "a bolinha ficou ligada no aparelho do dono"


def test_a_bolinha_que_ja_estava_ligada_nao_e_desligada(tmp_path, par_de_soquetes):
    """Se o dono já usa "mostrar toques", não é o JARVIS que vai desligar."""
    a, _b = par_de_soquetes
    adb = AdbFalso(bolinha="1")
    s = _sessao(_jar(tmp_path), a, adb=adb, mostrar_toque=True)
    s.abrir()
    assert s.passos[-2]["detalhe"] == "já estava ligada"
    s.fechar()
    assert adb.bolinha == "1"


def test_a_bolinha_que_nao_liga_para_o_teste(tmp_path, par_de_soquetes):
    a, _b = par_de_soquetes
    adb = AdbFalso(bolinha="0", falhar_bolinha=True)
    s = _sessao(_jar(tmp_path), a, adb=adb, mostrar_toque=True)
    with pytest.raises(mapeamento.MapeamentoError) as erro:
        s.abrir()
    assert erro.value.passos[-1]["nome"] == "bolinha de toque"
    assert erro.value.passos[-1]["ok"] is False
    assert "sem você ver nada" in str(erro.value)
    s.fechar()
    assert adb.bolinha == "0"


def test_a_tela_girada_troca_largura_e_altura(tmp_path, par_de_soquetes):
    """Com `video=false` a coordenada é crua: com o aparelho deitado, a tela
    lógica é 2340×1080, e mirar no 1080×2340 tocaria fora."""
    a, _b = par_de_soquetes
    s = _sessao(_jar(tmp_path), a, adb=AdbFalso(janelas=DEITADA))
    s.abrir()
    assert (s.largura, s.altura) == (2340, 1080)
    assert s.ponto(0.5, 0.5) == (1170, 540)


def test_o_ponto_em_fracao_vale_em_qualquer_resolucao(sessao):
    sessao.abrir()
    assert sessao.ponto(0.0, 0.0) == (0, 0)
    assert sessao.ponto(1.0, 1.0) == (1079, 2339), "o canto nunca passa da tela"
    assert sessao.ponto(0.5, 0.25) == (540, 585)


# ── 4. o que o relatório diz quando para ─────────────────────────────────────

def test_conexao_viva_e_conexao_fechada(sessao, par_de_soquetes):
    _a, b = par_de_soquetes
    sessao.abrir()
    assert sessao.vivo() is True
    b.close()  # o "aparelho" fechou: é o que o servidor faz quando não gosta da mensagem
    assert sessao.vivo() is False


def test_o_tunel_que_nao_abre_para_no_passo_certo(tmp_path, par_de_soquetes):
    a, _b = par_de_soquetes
    s = _sessao(_jar(tmp_path), a, adb=AdbFalso(falhar_forward=True))
    with pytest.raises(mapeamento.MapeamentoError) as erro:
        s.abrir()
    assert [p["nome"] for p in erro.value.passos] == [
        "servidor de toque no celular", "servidor de toque", "túnel adb",
    ]
    assert erro.value.passos[-1]["ok"] is False
    assert "cannot bind" in erro.value.passos[-1]["detalhe"]


def test_push_que_falha_para_no_primeiro_passo(tmp_path, par_de_soquetes):
    a, _b = par_de_soquetes
    s = _sessao(_jar(tmp_path), a, adb=AdbFalso(jar_no_aparelho=False, falhar_push=True))
    with pytest.raises(mapeamento.MapeamentoError) as erro:
        s.abrir()
    assert erro.value.passos[-1]["nome"] == "servidor de toque no celular"
    assert "failed to copy" in erro.value.passos[-1]["detalhe"]


def test_jar_que_nao_existe_ao_lado_do_scrcpy(tmp_path, par_de_soquetes):
    a, _b = par_de_soquetes
    s = _sessao(tmp_path / "scrcpy-server", a)
    with pytest.raises(mapeamento.MapeamentoError) as erro:
        s.abrir()
    assert "ao lado do scrcpy" in str(erro.value)


def test_servidor_que_morre_antes_de_conectar_diz_o_que_ele_falou(tmp_path, par_de_soquetes):
    a, _b = par_de_soquetes

    class Morto(ProcessoFalso):
        def __init__(self, argumentos, **k):
            super().__init__(argumentos, saida="4321\n[server] ERROR: java.lang.SecurityException\n", **k)
            self.morto = True

    s = mapeamento.SessaoDeToque(
        SERIAL, adb="adb", versao="5.0.1", jar_local=_jar(tmp_path), rodar=AdbFalso(),
        abrir_processo=lambda argumentos, **kw: Morto(argumentos),
        conectar=lambda endereco, timeout: a, dormir=lambda _s: None, relogio=_Relogio(),
    )
    with pytest.raises(mapeamento.MapeamentoError) as erro:
        s.abrir()
    assert "SecurityException" in str(erro.value)


# ── 4. a conexão que cai no meio do envio (0.103.3) ──────────────────────────
#
# O relatório da 0.102.0 no aparelho do dono: "[WinError 10053] Uma conexão
# estabelecida foi anulada pelo software no computador host" — e o console do
# servidor não chegava ao relatório. Sem isso a causa ficava entre três coisas
# que só o aparelho separa: o servidor de toque morreu, o túnel do adb sumiu
# (outro adb reiniciou o servidor do PC) ou o aparelho desconectou.

def test_a_conexao_que_cai_no_envio_mede_o_que_ficou_de_pe(tmp_path, par_de_soquetes):
    a, b = par_de_soquetes
    adb = AdbFalso(
        tunel=False,
        logcat="01-01 00:00:00.000  1234  1234 E scrcpy  : Control protocol error\n"
               "01-01 00:00:00.001  1234  1234 I chatty  : uid=2000 identical 3 lines\n",
    )
    s = _sessao(_jar(tmp_path), a, adb=adb)
    s.abrir()
    b.close()  # o adb fecha a conexão: o próximo envio falha

    with pytest.raises(mapeamento.MapeamentoError) as erro:
        s.arrastar(mapeamento.PRIMEIRO_PONTEIRO, 540, 1170, 720, 1170)

    texto = str(erro.value)
    assert texto.startswith("A conexão de toque caiu no meio do envio:")
    assert "O que eu medi logo depois:" in texto
    assert "servidor de toque no celular: continua rodando" in texto
    assert "adb: device" in texto
    assert "túnel adb: sumiu" in texto
    assert "Control protocol error" in texto
    assert "chatty" not in texto, "o logcat entra filtrado: só o que fala do scrcpy"
    assert "console do servidor:" in texto
    assert erro.value.log == "\n".join(texto.split("\n")[2:])


def test_a_evidencia_diz_quando_o_servidor_de_toque_morreu(tmp_path, par_de_soquetes):
    a, b = par_de_soquetes
    s = _sessao(_jar(tmp_path), a, adb=AdbFalso())
    s.abrir()
    b.close()
    s.processo.morto = True  # o `app_process` do servidor caiu

    with pytest.raises(mapeamento.MapeamentoError) as erro:
        s.descer(mapeamento.PRIMEIRO_PONTEIRO, 540, 1170)

    texto = str(erro.value)
    assert "servidor de toque no celular: morreu (código de saída 0)" in texto
    assert "túnel adb: continua aberto" in texto
    assert "logcat do aparelho: (nada sobre o scrcpy)" in texto


def test_a_evidencia_nao_derruba_o_relatorio_quando_o_adb_falha(tmp_path, par_de_soquetes):
    a, b = par_de_soquetes

    class AdbQuebrado(AdbFalso):
        def __call__(self, argumentos, timeout=45):
            cauda = argumentos[3:]
            if cauda[:1] == ["get-state"] or cauda[:2] == ["forward", "--list"] or cauda[:1] == ["logcat"]:
                raise RuntimeError("adb: device offline")
            return super().__call__(argumentos, timeout)

    s = _sessao(_jar(tmp_path), a, adb=AdbQuebrado())
    s.abrir()
    b.close()
    with pytest.raises(mapeamento.MapeamentoError) as erro:
        s.descer(mapeamento.PRIMEIRO_PONTEIRO, 540, 1170)

    texto = str(erro.value)
    assert "adb: não respondeu" in texto
    assert "túnel adb: não consegui conferir" in texto
    assert "logcat: não consegui ler" in texto


# ── 5. o teste de ponta a ponta ──────────────────────────────────────────────

def _preparar(monkeypatch, tmp_path):
    monkeypatch.setenv("JARVIS_HOST_CELULAR", "1")
    from server import celular

    _jar(tmp_path)
    monkeypatch.setattr(celular, "ferramentas", lambda: {
        "adb": "adb", "scrcpy": str(tmp_path / "scrcpy.exe"),
        "completo": True, "faltando": [], "ligado": True, "pasta": str(tmp_path),
    })
    monkeypatch.setattr(celular, "estado", lambda **k: {"aparelhos": [
        {"serial": SERIAL, "estado": "device", "model": "SM_A346M"},
    ]})
    monkeypatch.setattr(celular, "extra_do_windows", lambda: {})


class AdbQueFechaNoMeio(AdbFalso):
    """O `adb` de mentira que fecha a conexão depois de ela ter sido aceita.

    0.105.0 — com a prova de vida na conexão, um par já fechado na hora de
    conectar é um túnel sem servidor (e tem teste próprio). Aqui o que se quer é
    o outro caso: a conexão estava de pé e o servidor a fechou antes do toque.
    """

    def __init__(self, fechar, **k):
        super().__init__(**k)
        self._fechar = fechar

    def __call__(self, argumentos, timeout=45):
        cauda = argumentos[3:]
        if cauda[:3] == ["shell", "settings", "get"]:
            self._fechar()  # o passo depois da conexão: a bolinha de toque
        return super().__call__(argumentos, timeout)


def _testar(a, adb, **k):
    k.setdefault("conectar", lambda endereco, timeout: a)
    return mapeamento.testar(
        rodar=adb,
        abrir_processo=lambda argumentos, **kw: ProcessoFalso(argumentos),
        dormir=lambda _s: None,
        relogio=_Relogio(),
        **k,
    )


def test_o_teste_de_ponta_a_ponta_passa_e_relata_cada_passo(monkeypatch, tmp_path, par_de_soquetes):
    _preparar(monkeypatch, tmp_path)
    a, b = par_de_soquetes
    adb = AdbFalso()

    relatorio = _testar(a, adb)
    assert relatorio["ok"] is True, relatorio
    assert [p["nome"] for p in relatorio["passos"]] == [
        "tela do celular ligada", "servidor de toque no celular", "servidor de toque",
        "túnel adb", "conexão", "bolinha de toque", "tela", "toque de teste",
    ], relatorio["passos"]
    assert all(p["ok"] for p in relatorio["passos"])
    assert relatorio["tela"] == {"largura": 1080, "altura": 2340}
    assert (relatorio["toque"]["x"], relatorio["toque"]["y"]) == (540, 1170)
    assert relatorio["toque"]["x_final"] == 720
    assert relatorio["versao_scrcpy"] == "5.0.1"

    # o arrasto chegou ao "aparelho": descer, 10 movimentos, soltar
    campos = _campos(b, 12)
    assert campos[0][1] == mapeamento.ACAO_DOWN and campos[-1][1] == mapeamento.ACAO_UP
    assert campos[-1][3] == 720

    assert "passou" in relatorio["resposta"]
    assert "ainda não faz" in relatorio["resposta"], (
        "o dono não pode achar que o mapeamento está pronto"
    )
    assert adb.bolinha == "0", "a bolinha ficou ligada no aparelho do dono"


def test_o_teste_que_nao_passa_nao_inventa_sucesso(monkeypatch, tmp_path, par_de_soquetes):
    _preparar(monkeypatch, tmp_path)
    a, b = par_de_soquetes

    # O servidor não gostou da mensagem e fechou — depois de a conexão passar.
    relatorio = _testar(a, AdbQueFechaNoMeio(b.close))
    assert relatorio["ok"] is False
    assert relatorio["passos"][-1]["nome"] == "toque de teste"
    assert relatorio["passos"][-1]["ok"] is False
    assert "caiu" in relatorio["resposta"], relatorio["resposta"]
    assert "Me mande esta tela" in relatorio["resposta"], (
        "sem isso o dono não tem como me passar o que houve"
    )


def test_o_relatorio_de_falha_traz_o_que_foi_medido(monkeypatch, tmp_path, par_de_soquetes):
    """A resposta é uma linha; o que o JARVIS mediu vai no `log` — e a tela mostra."""
    _preparar(monkeypatch, tmp_path)
    a, b = par_de_soquetes

    relatorio = _testar(a, AdbQueFechaNoMeio(b.close, tunel=False))

    assert relatorio["ok"] is False
    assert relatorio["resposta"].endswith("Me mande esta tela — com ela eu sei onde parar."), relatorio["resposta"]
    assert "O que eu medi" not in relatorio["resposta"], "a resposta não pode terminar no meio"
    assert "túnel adb: sumiu" in relatorio["log"]
    assert "servidor de toque no celular:" in relatorio["log"]


def test_tela_apagada_para_antes_de_subir_o_servidor(monkeypatch, tmp_path, par_de_soquetes):
    """Com a tela apagada o toque entra, mas o dono não veria nada — e um
    "passou" que ele não viu não vale."""
    _preparar(monkeypatch, tmp_path)
    a, _b = par_de_soquetes
    adb = AdbFalso(acordado=False)

    relatorio = _testar(a, adb)
    assert relatorio["ok"] is False
    assert [p["nome"] for p in relatorio["passos"]] == ["tela do celular ligada"]
    assert "apagada" in relatorio["erro"]
    assert "Ligue a tela" in relatorio["resposta"]
    assert "Me mande esta tela" not in relatorio["resposta"], (
        "a tela apagada o dono resolve sozinho: pedir print só gasta uma ida e volta"
    )
    assert not any(c[3:4] == ["forward"] for c in adb.comandos), "subiu servidor à toa"


def test_versao_de_scrcpy_nao_conferida_e_recusada_com_o_motivo(monkeypatch, tmp_path, par_de_soquetes):
    _preparar(monkeypatch, tmp_path)
    a, _b = par_de_soquetes
    relatorio = _testar(a, AdbFalso(scrcpy="scrcpy 6.0.0"))
    assert relatorio["ok"] is False
    assert "6.0.0" in relatorio["erro"]
    assert "5.0.1" in relatorio["erro"], "a recusa tem de dizer qual versão foi conferida"
    assert relatorio["passos"] == []


def test_sem_celular_conectado_o_teste_diz_isso(monkeypatch, tmp_path, par_de_soquetes):
    _preparar(monkeypatch, tmp_path)
    from server import celular
    monkeypatch.setattr(celular, "estado", lambda **k: {"aparelhos": []})
    a, _b = par_de_soquetes
    relatorio = _testar(a, AdbFalso())
    assert relatorio["ok"] is False
    assert "conectado" in relatorio["erro"].lower()


def test_a_explicacao_nao_promete_o_que_nao_existe():
    texto = mapeamento.explicar()
    junto = " ".join(str(v) for v in texto.values()).lower()
    assert "não faz" in junto
    assert "o_que_falta" in texto and texto["o_que_falta"]
    assert "toque" in junto


# ── 6. a skill ───────────────────────────────────────────────────────────────

def test_a_skill_explicar_nao_toca_em_nada(monkeypatch):
    from server import skill_registry

    def nao_chamar(*a, **k):
        raise AssertionError("explicar não pode abrir conexão")

    monkeypatch.setattr(mapeamento, "testar", nao_chamar)
    registro = skill_registry.build_registry(Path(__file__).resolve().parents[2])
    dados = asyncio.run(registro.execute("celular.mapeamento", {"acao": "explicar"}, dry_run=False))
    assert "scrcpy" in dados["resposta"]


def test_a_skill_testar_em_simulacao_nao_toca_no_aparelho(monkeypatch):
    from server import skill_registry

    def nao_chamar(*a, **k):
        raise AssertionError("dry-run não pode tocar no aparelho")

    monkeypatch.setattr(mapeamento, "testar", nao_chamar)
    registro = skill_registry.build_registry(Path(__file__).resolve().parents[2])
    dados = asyncio.run(registro.execute("celular.mapeamento", {"acao": "testar"}, dry_run=True))
    assert dados["tocaria"]


def test_a_skill_recusa_acao_desconhecida():
    from server import skill_registry

    registro = skill_registry.build_registry(Path(__file__).resolve().parents[2])
    with pytest.raises(Exception):
        asyncio.run(registro.execute("celular.mapeamento", {"acao": "jogar"}, dry_run=True))
