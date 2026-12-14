"""0.100.0 — o atraso entre o celular e o PC.

O dono, com a imagem já aparecendo: *"o celular responde rápido mas o PC demora
para mostrar a imagem"*.

O que estes testes prendem é a diferença entre **achar** e **saber**. O console
do PC dele diz, linha por linha, que não há aceleração de vídeo:

    INFO: D3D11VA not available: the renderer is not Direct3D 11
    INFO: Interop: software
    INFO: Video decoding: software

Sem aceleração, o PC decodifica e desenha cada quadro no processador. O aparelho
manda a tela inteira (o A34 dele é 1080×2340) a até 120 quadros por segundo; o
processador não acompanha, os quadros ficam na fila e a imagem chega atrasada.
A documentação do scrcpy é direta: "menos pixels = menos carga para a CPU e,
portanto, menos atraso".

O que o JARVIS faz com isso:

1. **Aprende** com o console: este PC decodifica por software.
2. **Abre no modo rápido** (1024 de lado maior, 30 qps, 4 Mbps) quando sabe
   disso — ou quando o dono pede.
3. **Não espera à toa**: quando o renderizador falha, o próximo abre assim que
   a falha está provada, e não 3 s depois.
"""

from __future__ import annotations

import subprocess
import sys
import time

import pytest


CONSOLE_COM_SOFTWARE = (
    "INFO: Renderer: direct3d\n"
    "INFO: D3D11VA not available: the renderer is not Direct3D 11\n"
    "INFO: Interop: software\n"
    "INFO: Video decoding: software\n"
)

CONSOLE_COM_ACELERACAO = (
    "INFO: Renderer: direct3d11\n"
    "INFO: Video decoding: d3d11va\n"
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


@pytest.fixture
def pc_do_dono(monkeypatch, tmp_path):
    """O PC do dono, do jeito que ele é: sem aceleração de vídeo, por Wi-Fi."""
    monkeypatch.setenv("JARVIS_HOST_CELULAR", "1")
    from server import celular

    monkeypatch.setattr(celular, "ferramentas", lambda: {
        "scrcpy": str(tmp_path / "scrcpy" / "scrcpy.exe"),
        "adb": "adb", "completo": True, "faltando": [], "ligado": True,
        "pasta": str(tmp_path),
    })
    monkeypatch.setattr(celular, "estado", lambda **k: {"aparelhos": [
        {"serial": "192.168.15.22:38413", "estado": "device", "model": "SM_A346M"},
    ]})
    monkeypatch.setattr(celular, "_manter_acordado_no_wifi", lambda *a, **k: {"ok": True})
    monkeypatch.setattr(celular, "versao_do_scrcpy", lambda *a, **k: (5, 0, 1))
    monkeypatch.setattr(celular, "_ler_propriedades_do_aparelho", lambda *a, **k: {
        "ro.build.version.release": "16"
    })
    return celular


def _espelhar_no_pc_do_dono(celular, monkeypatch, saida=CONSOLE_COM_SOFTWARE, **kwargs):
    abertos: list[list[str]] = []

    def abrir(argumentos, **k):
        abertos.append(list(argumentos))
        return ProcessoFalso(argumentos, saida)

    monkeypatch.setattr(celular.subprocess, "Popen", abrir)
    salvo = celular._rodar
    celular._rodar = lambda a, timeout=45: (0, "", "")
    try:
        resultado = celular.espelhar(rodar=celular._rodar, abrir=None, **kwargs)
    finally:
        celular._rodar = salvo
    return resultado, abertos


# ── 1. saber, não achar ──────────────────────────────────────────────────────

def test_o_console_do_dono_e_reconhecido_como_decodificacao_por_software():
    from server import celular

    assert celular._saida_indica_decodificacao_por_software(CONSOLE_COM_SOFTWARE) is True
    assert celular._saida_indica_decodificacao_por_software(CONSOLE_COM_ACELERACAO) is False
    assert celular._saida_indica_decodificacao_por_software("") is False


def test_silencio_nao_prova_que_ha_aceleracao():
    """Ausência de "software" não é prova de aceleração — é falta de informação.

    Gravar `False` por silêncio faria o JARVIS abrir a tela inteira num PC que
    ele ainda não conhece, que é exatamente o atraso que o dono reclamou.
    """
    from server import celular

    celular._aprender_do_console("scrcpy.exe", "INFO: Renderer: direct3d\nINFO: Texture: 1080x2340\n")
    assert celular._ler_sem_aceleracao("scrcpy.exe") is None, (
        "aprendeu 'tem aceleração' sem nenhuma prova"
    )

    celular._aprender_do_console("scrcpy.exe", CONSOLE_COM_ACELERACAO)
    assert celular._ler_sem_aceleracao("scrcpy.exe") is False

    celular._aprender_do_console("scrcpy.exe", CONSOLE_COM_SOFTWARE)
    assert celular._ler_sem_aceleracao("scrcpy.exe") is True


def test_a_memoria_sobrevive_ao_fechar_do_programa(monkeypatch, tmp_path):
    """O que se aprendeu tem de valer no próximo clique — e no próximo dia."""
    from server import celular

    monkeypatch.setenv("JARVIS_CELULAR_MEMORIA", str(tmp_path / "celular.json"))
    celular._lembrar_sem_aceleracao(r"D:\JARVIS\scrcpy.exe", True)
    # Zera a memória em RAM: é o mesmo que abrir o JARVIS de novo.
    monkeypatch.setattr(celular, "_SEM_ACELERACAO", {})
    assert celular._ler_sem_aceleracao(r"D:\JARVIS\scrcpy.exe") is True


def test_arquivo_de_memoria_corrompido_e_nao_saber_e_nao_quebrar(monkeypatch, tmp_path):
    from server import celular

    arquivo = tmp_path / "celular.json"
    arquivo.write_text("{isto não é json", encoding="utf-8")
    monkeypatch.setenv("JARVIS_CELULAR_MEMORIA", str(arquivo))
    assert celular._ler_sem_aceleracao("scrcpy.exe") is None


# ── 2. a decisão ─────────────────────────────────────────────────────────────

@pytest.mark.parametrize(
    ("modo", "memoria", "evidencia", "esperado"),
    [
        # o que o dono pediu manda
        ("rapido", 16.0, False, "leve"),
        ("qualidade", 3.7, True, "normal"),
        # o que este PC já mostrou
        ("auto", 16.0, True, "leve"),
        ("auto", 3.7, False, "normal"),
        # a pista da memória, só para o primeiro espelhamento
        ("auto", 3.7, None, "leve"),
        ("auto", 4.0, None, "leve"),
        ("auto", 4.6, None, "normal"),
        ("auto", 16.0, None, "normal"),
    ],
)
def test_a_decisao_do_modo(monkeypatch, modo, memoria, evidencia, esperado):
    from server import celular

    monkeypatch.setattr(celular, "_ler_sem_aceleracao", lambda *_a: evidencia)
    decisao = celular._decidir_modo_do_espelho(modo, "scrcpy.exe", memoria_total=memoria)
    assert decisao["modo"] == esperado, decisao


def test_modo_invalido_diz_os_tres(monkeypatch):
    from server import celular

    with pytest.raises(celular.CelularError) as erro:
        celular._decidir_modo_do_espelho("turbo", "scrcpy.exe", memoria_total=16.0)
    for opcao in ("auto", "rapido", "qualidade"):
        assert opcao in str(erro.value)


def test_quando_o_modo_leve_foi_escolhido_a_resposta_explica_e_oferece_a_saida(pc_do_dono, monkeypatch):
    celular = pc_do_dono
    resultado, _ = _espelhar_no_pc_do_dono(celular, monkeypatch, memoria_total=3.7)

    assert resultado["modo"] == "leve"
    assert resultado["motivo_do_modo"], "ligou o modo rápido sem dizer por quê"
    assert "modo rápido" in resultado["resposta"]
    assert "qualidade total" in resultado["resposta"], (
        "o dono precisa saber como pedir a tela inteira"
    )


def test_a_resposta_menciona_o_cabo_quando_esta_por_wifi(pc_do_dono, monkeypatch):
    celular = pc_do_dono
    resultado, _ = _espelhar_no_pc_do_dono(celular, monkeypatch, memoria_total=3.7)
    assert "Wi-Fi" in resultado["resposta"] and "USB" in resultado["resposta"]


# ── 3. os argumentos ─────────────────────────────────────────────────────────

def test_o_modo_rapido_usa_os_tres_ajustes(pc_do_dono, monkeypatch):
    celular = pc_do_dono
    resultado, abertos = _espelhar_no_pc_do_dono(celular, monkeypatch, memoria_total=3.7)
    comando = resultado["comando"]
    assert "--max-size=1024" in comando, comando
    assert "--max-fps=30" in comando, comando
    assert "--video-bit-rate=4M" in comando, comando
    # O que já funcionava não pode sumir por causa do ajuste novo.
    assert "--video-codec h265" in comando, comando
    assert "--no-audio" in comando, comando
    assert len(abertos) == 1, "não é para reabrir a janela por causa do modo"


def test_o_modo_normal_nao_mexe_na_resolucao(pc_do_dono, monkeypatch):
    celular = pc_do_dono
    resultado, _ = _espelhar_no_pc_do_dono(celular, monkeypatch, memoria_total=16.0)
    assert resultado["modo"] == "normal"
    assert "max-size" not in resultado["comando"]
    assert "max-fps" not in resultado["comando"]
    assert "modo rápido" not in resultado["resposta"]


def test_pedir_qualidade_total_vence_o_pc_fraco(pc_do_dono, monkeypatch):
    celular = pc_do_dono
    resultado, _ = _espelhar_no_pc_do_dono(
        celular, monkeypatch, memoria_total=3.7, modo="qualidade"
    )
    assert resultado["modo"] == "normal"
    assert "max-size" not in resultado["comando"]


def test_o_que_o_console_revelou_faz_o_proximo_clique_abrir_no_modo_certo(pc_do_dono, monkeypatch):
    """O primeiro espelhamento aprende; o segundo já acerta — sem o dono pedir.

    É a mesma ideia da memória do renderizador: descobrir uma vez, acertar
    depois. Aqui a "descoberta" é que este PC decodifica por software.
    """
    celular = pc_do_dono
    primeiro, _ = _espelhar_no_pc_do_dono(celular, monkeypatch, memoria_total=16.0)
    assert primeiro["modo"] == "normal", "com 16 GB e nada aprendido, a tela inteira é o certo"
    assert celular._ler_sem_aceleracao(primeiro["comando"].split()[0]) is True, (
        "o console disse 'Video decoding: software' e o JARVIS não guardou"
    )

    # Segundo clique: a memória em RAM some (é o mesmo que reabrir o programa) e
    # a leitura de RAM falha de propósito — só a memória aprendida pode decidir.
    monkeypatch.setattr(celular, "_SEM_ACELERACAO", {})
    monkeypatch.setattr(celular, "_memoria_total_do_pc", lambda: None)
    segundo, _ = _espelhar_no_pc_do_dono(celular, monkeypatch)
    assert segundo["modo"] == "leve"
    assert "--max-size=1024" in segundo["comando"]


def test_a_skill_repassa_o_modo_pedido(monkeypatch):
    """O caminho real: "espelha em qualidade total" → skill → `espelhar(modo=...)`."""
    from pathlib import Path

    from server import celular, skill_registry

    vistos = {}
    monkeypatch.setattr(celular, "espelhar", lambda **k: vistos.update(k) or {"comando": "x"})
    monkeypatch.setattr(celular, "_exigir_ligado", lambda: None)
    registro = skill_registry.build_registry(Path(__file__).resolve().parents[2])

    import asyncio

    asyncio.run(registro.execute("celular.espelhar", {"modo": "qualidade"}, dry_run=False))
    assert vistos.get("modo") == "qualidade"


# ── 4. não esperar à toa ─────────────────────────────────────────────────────

def _scrcpy_de_verdade(tmp_path, corpo: str):
    """Um executável de mentira que imprime no console e fica vivo."""
    script = tmp_path / "scrcpy_falso.py"
    script.write_text(
        "import sys, time\n" + corpo + "\ntime.sleep(20)\n", encoding="utf-8"
    )
    return subprocess.Popen(
        [sys.executable, str(script)],
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, bufsize=1,
    )


def test_falha_provada_nao_custa_mais_tres_segundos(tmp_path):
    """O que o dono via: janela preta 3 s, depois a boa. A falha provada não
    precisa do prazo inteiro — o próximo renderizador é a resposta."""
    from server import celular

    processo = _scrcpy_de_verdade(tmp_path, (
        "print('INFO: Renderer: direct3d', flush=True)\n"
        "print('INFO: Texture: 1080x2340', flush=True)\n"
        "time.sleep(0.2)\n"
        "for _ in range(5):\n"
        "    print('ERROR: Frame update failed', flush=True)\n"
        "    time.sleep(0.05)\n"
    ))
    inicio = time.monotonic()
    try:
        saida, _ = celular._ler_a_saida(processo)
    finally:
        processo.kill()
    decorrido = time.monotonic() - inicio
    assert celular._saida_indica_quadro_falho(saida) is True
    assert decorrido < 2.0, f"esperou {decorrido:.1f}s com a falha já provada"


def test_sucesso_espera_o_prazo_inteiro(tmp_path):
    """`Renderer:` e `Texture:` saem **antes** de o primeiro quadro ser desenhado.

    Sair cedo ao ver essas linhas declararia "desenhou" numa janela que ia
    ficar preta — o defeito que a 0.99.30 corrigiu. No sucesso, espera-se.
    """
    from server import celular

    processo = _scrcpy_de_verdade(tmp_path, (
        "print('INFO: Renderer: direct3d', flush=True)\n"
        "print('INFO: Texture: 1080x2340', flush=True)\n"
    ))
    inicio = time.monotonic()
    try:
        saida, _ = celular._ler_a_saida(processo)
    finally:
        processo.kill()
    decorrido = time.monotonic() - inicio
    assert celular._saida_indica_quadro_falho(saida) is False
    assert decorrido >= 2.8, (
        f"devolveu em {decorrido:.1f}s: cedo demais para saber se a janela desenhou"
    )


def test_uma_falha_so_nao_basta_para_desistir(tmp_path):
    """A regra de 2× da 0.99.30 continua valendo: uma marca isolada é ruído."""
    from server import celular

    processo = _scrcpy_de_verdade(tmp_path, (
        "print('INFO: Renderer: direct3d', flush=True)\n"
        "print('ERROR: Frame update failed', flush=True)\n"
    ))
    try:
        saida, _ = celular._ler_a_saida(processo)
    finally:
        processo.kill()
    assert celular._saida_indica_quadro_falho(saida) is False
