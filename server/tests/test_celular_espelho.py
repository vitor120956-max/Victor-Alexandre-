"""0.103.0 — o vigia do espelho: saber quando a conexão cai e trazer de volta.

O dono: *"tava rodando tudo muito bem mas do nada a taxa de quadros caiu e ficou
todo embaralhado"*. O print mostrava o celular "pareado, ainda não conectado"
com a janela do espelho ainda aberta — a conexão tinha caído e o JARVIS não
sabia, porque lia o console do scrcpy por 3 s e ia embora.

O que este arquivo prova: que o vigia distingue a queda da rede do fechamento
pelo dono, que só reabre no primeiro caso, que reabre mais leve quando a imagem
falhou, que desiste em vez de girar para sempre, e que o `celular.status`
contar tudo isso.

O que ele **não** prova: que o aparelho do dono volta a dar imagem. Não há
aparelho aqui — o vigia é testado com processo e adb de mentira.
"""

from __future__ import annotations

import asyncio
from pathlib import Path

import pytest

from server import celular


SERIAL = "192.168.15.22:43745"
OPCOES = {"gravar": False, "desligar_painel": False, "codec": "h265", "som": "celular",
          "modo": "auto", "teclado": "padrao"}


class ProcessoDoEspelho:
    """O scrcpy de mentira: tem console, `poll()` e `kill()`."""

    def __init__(self, linhas=(), *, vivo=False):
        self.linhas = list(linhas)
        self.vivo = vivo
        self.morto = False

    def poll(self):
        return None if self.vivo else 0

    def kill(self):
        self.vivo = False
        self.morto = True


class Relogio:
    """Anda 0,1 s por chamada: nenhum teste espera nada de verdade."""

    def __init__(self):
        self.t = 0.0

    def __call__(self):
        self.t += 0.1
        return self.t


def _registrar(processo, **k):
    return celular._registrar_espelho(
        processo, linhas=processo.linhas, serial=SERIAL,
        perfil=k.pop("perfil", "leve"), opcoes=k.pop("opcoes", OPCOES), **k,
    )


def _vigiar(geracao, *, medir, reabrir, limite=10.0, intervalo=0.5, relogio=None, dormir=None):
    return celular._vigiar_espelho(
        geracao, dormir=dormir or (lambda _s: None), relogio=relogio or Relogio(),
        medir=medir, reabrir=reabrir, limite=limite, intervalo=intervalo,
    )


def _com_aparelho():
    return {"aparelhos": [{"serial": SERIAL, "estado": "device"}]}


def _sem_aparelho():
    return {"aparelhos": []}


def _reabertura_que_deu_certo(chamadas):
    """Um `reabrir` que faz o que o `espelhar` faz: registra a geração nova."""

    def reabrir(**opcoes):
        chamadas.append(dict(opcoes))
        _registrar(ProcessoDoEspelho(["INFO: 30 fps\n"], vivo=True), automatico=True)
        return {"aberto": True}

    return reabrir


# ── 1. o que o console do scrcpy denuncia ────────────────────────────────────

def test_o_console_que_acusa_queda_e_lido_como_caido():
    geracao = _registrar(ProcessoDoEspelho(vivo=True))
    celular._absorver_linha(geracao, "WARN: Device disconnected")
    assert celular.estado_do_espelho()["saude"] == "caido"
    assert "Device disconnected" in celular.estado_do_espelho()["motivo"]


@pytest.mark.parametrize("linha", [
    "[h265] concealing 42 DC, 7 AC, 3 MV errors in P frame",
    "error while decoding MB 12 34, bytestream -7",
    "Invalid NAL unit size (-1 > 2148).",
    "Frame update failed",
])
def test_erro_de_imagem_e_lido_como_degradado(linha):
    geracao = _registrar(ProcessoDoEspelho(vivo=True))
    for _ in range(celular._VIGIA_RUINS_PARA_DEGRADAR):
        celular._absorver_linha(geracao, linha)
    estado = celular.estado_do_espelho()
    assert estado["saude"] == "degradado"
    assert estado["motivo"] == linha


def test_um_aviso_de_imagem_sozinho_nao_mata_um_espelho_que_funciona():
    """Tropeço de Wi-Fi é um aviso; "todo embaralhado" é uma fila deles."""
    geracao = _registrar(ProcessoDoEspelho(vivo=True))
    celular._absorver_linha(geracao, "[h265] concealing 1 DC, 0 AC, 0 MV errors in P frame")
    estado = celular.estado_do_espelho()
    assert estado["saude"] == "ok"
    assert "1 aviso(s) de imagem ruim" in estado["motivo"]


def test_um_aviso_sozinho_nao_reabre_nem_mata_a_janela():
    processo = ProcessoDoEspelho(
        ["INFO: 30 fps", "[h265] concealing 1 DC, 0 AC, 0 MV errors in P frame"], vivo=True,
    )
    geracao = _registrar(processo)
    chamadas: list[dict] = []

    def dormir(_s):
        processo.vivo = False  # o dono fecha a janela um instante depois

    _vigiar(geracao, medir=_com_aparelho, reabrir=_reabertura_que_deu_certo(chamadas), dormir=dormir)

    assert chamadas == [], "um aviso só não pode derrubar a janela nem reabrir"
    assert not processo.morto, "a janela não foi morta pelo vigia"
    assert celular.estado_do_espelho()["saude"] == "fechado"


# ── 2. a queda da rede e o fechamento pelo dono ──────────────────────────────

def test_a_queda_de_rede_reabre_com_as_mesmas_opcoes():
    """O console acusou a queda: o espelho volta com o que o dono tinha pedido."""
    processo = ProcessoDoEspelho(["INFO: 30 fps", "WARN: Device disconnected"], vivo=False)
    geracao = _registrar(processo)
    chamadas: list[dict] = []

    _vigiar(geracao, medir=_sem_aparelho, reabrir=_reabertura_que_deu_certo(chamadas))

    assert len(chamadas) == 1
    assert chamadas[0]["perfil"] == "leve"
    assert chamadas[0]["codec"] == "h265"
    assert chamadas[0]["teclado"] == "padrao"
    assert chamadas[0]["modo"] == "auto"


def test_a_janela_fechada_pelo_dono_nao_e_reaberta():
    """Sem accuse de queda e com o celular ainda no adb: foi o dono que fechou."""
    processo = ProcessoDoEspelho(["INFO: 30 fps"], vivo=False)
    geracao = _registrar(processo)
    chamadas: list[dict] = []

    _vigiar(geracao, medir=_com_aparelho, reabrir=_reabertura_que_deu_certo(chamadas))

    assert chamadas == [], "reabrir o que o dono fechou é passar por cima dele"
    estado = celular.estado_do_espelho()
    assert estado["saude"] == "fechado"
    assert "fechada" in estado["motivo"]


def test_processo_morto_sem_aparelho_e_tratado_como_queda():
    """Morreu calado, e o celular sumiu do adb: é queda, mesmo sem accuse."""
    processo = ProcessoDoEspelho(["INFO: 30 fps"], vivo=False)
    geracao = _registrar(processo)
    chamadas: list[dict] = []

    _vigiar(geracao, medir=_sem_aparelho, reabrir=_reabertura_que_deu_certo(chamadas))

    assert len(chamadas) == 1


def test_a_reabertura_conta_nas_reaberturas():
    geracao = _registrar(ProcessoDoEspelho(["WARN: Device disconnected"]))
    chamadas: list[dict] = []

    _vigiar(geracao, medir=_sem_aparelho, reabrir=_reabertura_que_deu_certo(chamadas))

    estado = celular.estado_do_espelho()
    assert estado["reaberturas"] == 1
    assert estado["saude"] == "ok", "o espelho novo é o que vale"


def test_enquanto_tenta_o_estado_diz_recuperando():
    geracao = _registrar(ProcessoDoEspelho(["WARN: Device disconnected"]))
    vistos: list[str] = []

    def reabrir(**_opcoes):
        vistos.append(celular.estado_do_espelho()["saude"])
        raise celular.CelularError("O celular ainda não voltou.")

    _vigiar(geracao, medir=_sem_aparelho, reabrir=reabrir, limite=1.0, intervalo=0.5)

    assert vistos, "o vigia tem de tentar"
    assert all(saude == "recuperando" for saude in vistos), vistos


def test_linha_de_geracao_velha_nao_mexe_no_espelho_novo():
    antiga = _registrar(ProcessoDoEspelho(vivo=True))
    _registrar(ProcessoDoEspelho(vivo=True))
    celular._absorver_linha(antiga, "WARN: Device disconnected")
    celular._absorver_linha(antiga, "[h265] concealing 42 DC, 7 AC, 3 MV errors in P frame")
    estado = celular.estado_do_espelho()
    assert estado["saude"] == "ok"
    assert estado["motivo"] == ""


def test_o_estado_conta_os_quadros_pulados():
    geracao = _registrar(ProcessoDoEspelho(vivo=True))
    celular._absorver_linha(geracao, "INFO: 27 fps (+3 frames skipped)")
    estado = celular.estado_do_espelho()
    assert estado["qps"] == [27]
    assert estado["pulados"] == [3]


def test_a_imagem_falhou_e_o_vigia_reabre_mais_leve():
    processo = ProcessoDoEspelho(
        ["INFO: 30 fps"] + ["[h265] concealing 1200 DC, 300 AC, 80 MV errors in P frame"] * 3,
        vivo=True,
    )
    geracao = _registrar(processo)
    chamadas: list[dict] = []

    _vigiar(geracao, medir=_com_aparelho, reabrir=_reabertura_que_deu_certo(chamadas))

    assert processo.morto, "a janela com a imagem quebrada ficou na frente do dono"
    assert len(chamadas) == 1
    assert chamadas[0]["perfil"] == "jogo"


def test_a_imagem_que_falha_de_novo_desiste_e_pede_print():
    """Duas vezes seguidas é o celular sem fôlego, não um tropeço: parar e avisar."""
    with celular._ESPELHO_TRAVA:
        celular._ESPELHO["degradados"] = celular._VIGIA_MAX_DEGRADADOS
    processo = ProcessoDoEspelho(["error while decoding MB 1 2"] * 3, vivo=True)
    geracao = _registrar(processo, automatico=True)
    chamadas: list[dict] = []

    _vigiar(geracao, medir=_com_aparelho, reabrir=_reabertura_que_deu_certo(chamadas))

    assert chamadas == [], "insistiu numa terceira vez"
    estado = celular.estado_do_espelho()
    assert estado["saude"] == "desistiu"
    assert "print" in estado["motivo"].lower()


def test_sem_o_celular_de_volta_o_vigia_desiste_no_prazo():
    geracao = _registrar(ProcessoDoEspelho(["WARN: Device disconnected"]))
    tentativas = {"n": 0}

    def reabrir(**_opcoes):
        tentativas["n"] += 1
        raise celular.CelularError("O celular não está conectado agora e eu tentei reconectar sozinho.")

    _vigiar(geracao, medir=_sem_aparelho, reabrir=reabrir, limite=2.0, intervalo=0.5)

    estado = celular.estado_do_espelho()
    assert estado["saude"] == "desistiu"
    assert "2 s" in estado["motivo"]
    assert 1 < tentativas["n"] < 40, tentativas


def test_quando_o_dono_abre_outro_espelho_o_vigia_antigo_nao_manda_mais():
    geracao = _registrar(ProcessoDoEspelho(["WARN: Device disconnected"]))
    chamadas: list[dict] = []

    def dormir(_s):
        # No meio da espera, o dono clica em Espelhar: geração nova.
        _registrar(ProcessoDoEspelho(["INFO: 30 fps\n"], vivo=True))

    _vigiar(geracao, medir=_sem_aparelho, reabrir=_reabertura_que_deu_certo(chamadas), dormir=dormir)

    assert chamadas == []
    assert celular.estado_do_espelho()["saude"] == "ok", "o espelho do dono ficou no lugar"


def test_o_estado_do_espelho_conta_o_que_esta_no_ar():
    geracao = _registrar(ProcessoDoEspelho(["INFO: 28 fps"], vivo=True))
    for linha in ("INFO: Renderer: direct3d", "INFO: 28 fps"):
        celular._absorver_linha(geracao, linha)
    estado = celular.estado_do_espelho()
    assert estado["aberto"] is True
    assert estado["saude"] == "ok"
    assert estado["serial"] == SERIAL
    assert estado["perfil"] == "leve"
    assert estado["qps"] == [28]
    assert estado["saida"] == ["INFO: 28 fps"], "o console é o do processo, não o que o teste leu"


def test_o_estado_do_espelho_de_processo_morto_nao_diz_aberto():
    _registrar(ProcessoDoEspelho(["INFO: 28 fps"], vivo=False))
    assert celular.estado_do_espelho()["aberto"] is False
    assert celular.estado_do_espelho()["saude"] == "fechado"


# ── 3. o espelhar que o vigia reabre ─────────────────────────────────────────

@pytest.fixture
def celular_com_aparelho(monkeypatch, tmp_path):
    monkeypatch.setenv("JARVIS_HOST_CELULAR", "1")
    monkeypatch.setattr(celular, "ferramentas", lambda: {
        "scrcpy": str(tmp_path / "scrcpy" / "scrcpy.exe"),
        "adb": "adb", "completo": True, "faltando": [], "ligado": True, "pasta": str(tmp_path),
    })
    monkeypatch.setattr(celular, "_manter_acordado_no_wifi", lambda *a, **k: {"ok": True})
    monkeypatch.setattr(celular, "versao_do_scrcpy", lambda *a, **k: (5, 0, 1))
    monkeypatch.setattr(celular, "_ler_propriedades_do_aparelho", lambda *a, **k: {
        "ro.build.version.release": "16",
    })
    monkeypatch.setattr(celular, "_rodar", lambda a, timeout=45: (0, "", ""))

    def abrir(argumentos, **k):
        return ProcessoDoEspelho(["INFO: Renderer: direct3d\n", "INFO: 30 fps\n"], vivo=True)

    monkeypatch.setattr(celular.subprocess, "Popen", abrir)
    return celular


def test_o_espelhar_pede_os_quadros_por_segundo(celular_com_aparelho, monkeypatch):
    monkeypatch.setattr(celular, "estado", lambda **k: _com_aparelho())
    abertos: list[list[str]] = []
    monkeypatch.setattr(celular.subprocess, "Popen", lambda a, **k: abertos.append(list(a)) or ProcessoDoEspelho(vivo=True))
    resultado = celular.espelhar(rodar=celular._rodar, abrir=None)
    assert "--print-fps" in abertos[0]
    assert resultado["aberto"] is True


def test_o_perfil_jogo_e_mais_leve_que_o_leve(celular_com_aparelho, monkeypatch):
    monkeypatch.setattr(celular, "estado", lambda **k: _com_aparelho())
    abertos: list[list[str]] = []
    monkeypatch.setattr(celular.subprocess, "Popen", lambda a, **k: abertos.append(list(a)) or ProcessoDoEspelho(vivo=True))
    resultado = celular.espelhar(rodar=celular._rodar, abrir=None, perfil="jogo")
    comando = " ".join(abertos[0])
    assert "--max-size=720" in comando
    assert "--max-fps=20" in comando
    assert "--video-bit-rate=3M" in comando
    assert resultado["perfil"] == "jogo"


def test_perfil_desconhecido_e_recusado(celular_com_aparelho, monkeypatch):
    monkeypatch.setattr(celular, "estado", lambda **k: _com_aparelho())
    with pytest.raises(celular.CelularError) as erro:
        celular.espelhar(rodar=celular._rodar, abrir=None, perfil="ultra")
    assert "Perfil de imagem inválido" in str(erro.value)


def test_o_aparelho_offline_tambem_tenta_reconectar(celular_com_aparelho, monkeypatch):
    """Antes, só a lista vazia tentava: o `offline` ia para um scrcpy sem `-s`,
    que abre e morre sem dizer nada ao dono."""
    from server import sem_fio

    estados = [
        {"aparelhos": [{"serial": SERIAL, "estado": "offline"}]},
        {"aparelhos": [{"serial": SERIAL, "estado": "device"}]},
    ]
    monkeypatch.setattr(celular, "estado", lambda **k: estados.pop(0))
    chamadas = {"n": 0}

    def descobrir(**k):
        chamadas["n"] += 1
        return {"ok": True, "serial": SERIAL, "sem_cabo": True}

    monkeypatch.setattr(sem_fio, "descobrir", descobrir)
    resultado = celular.espelhar(rodar=celular._rodar, abrir=None)
    assert chamadas["n"] == 1
    assert resultado["reconectou"] is True
    assert resultado["aberto"] is True


def test_o_aparelho_que_nao_volta_diz_o_estado_em_que_ficou(celular_com_aparelho, monkeypatch):
    from server import sem_fio

    monkeypatch.setattr(celular, "estado", lambda **k: {
        "aparelhos": [{"serial": SERIAL, "estado": "offline"}],
    })
    monkeypatch.setattr(sem_fio, "descobrir", lambda **k: {"ok": False, "motivo": "connection refused"})
    with pytest.raises(celular.CelularError) as erro:
        celular.espelhar(rodar=celular._rodar, abrir=None)
    assert "offline" in str(erro.value)
    assert "connection refused" in str(erro.value)


# ── 4. o que a tela vê ───────────────────────────────────────────────────────

def test_o_status_traz_o_espelho(celular_com_aparelho, monkeypatch):
    monkeypatch.setattr(celular, "resumo", lambda medido: {"ok": True})
    monkeypatch.setattr(celular, "medir_versao_do_scrcpy", lambda: (5, 0, 1))
    monkeypatch.setattr(celular, "estado", lambda **k: _com_aparelho())
    geracao = _registrar(ProcessoDoEspelho(["INFO: 27 fps"], vivo=True))
    celular._absorver_linha(geracao, "INFO: 27 fps")

    from server import skill_registry

    registro = skill_registry.build_registry(Path(__file__).resolve().parents[2])
    dados = asyncio.run(registro.execute("celular.status", {}, dry_run=False))
    assert dados["espelho"]["aberto"] is True
    assert dados["espelho"]["saude"] == "ok"
    assert dados["espelho"]["qps"] == [27]
