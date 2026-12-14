"""0.101.0 — a tela na vertical ou na horizontal, e o teclado para jogar.

O dono: *"crie um menu para poder deixar a tela na vertical ou na horizontal e
tambem vou querer mapear o teclado no celular para poder jogar"*.

O que este arquivo prende, e por quê:

1. **A tela que gira é a do aparelho.** O `--orientation` do scrcpy só deita a
   imagem no PC — o conteúdo fica de lado e não serve para jogar. O que o dono
   pediu ("deixar a tela na vertical ou na horizontal") é o Android girando o
   visor, que é o que o atalho `Alt+R` do scrcpy faz. O menu faz o mesmo sem
   obrigar a decorar atalho.

2. **A prova é a leitura, não a saída do comando.** Um `adb shell` que devolve
   código 0 não prova que a tela girou. Por isso o `orientar` lê o estado do
   aparelho de volta e diz "confirmado" ou "não confirmou" — nunca "pronto".

3. **O teclado de jogos é o `uhid`, e só isso.** Ele faz o aparelho ver um
   teclado físico de verdade. Mapeamento de tecla → toque na tela o scrcpy não
   faz, e estes testes não fingem que faz.
"""

from __future__ import annotations

import asyncio
from pathlib import Path

import pytest


SERIAL = "192.168.15.22:38413"


class AdbFalso:
    """Um `adb` de mentira que guarda a rotação do aparelho como o Android faz.

    `moderno=False` imita Android anterior ao 12: `cmd window user-rotation`
    responde "Unknown command" e só o par de ajustes de sistema funciona.
    """

    def __init__(self, *, moderno: bool = True, auto: str = "1", giro: str = "0",
                 recusar: bool = False, aviso: bool = False, ignora: bool = False):
        self.moderno = moderno
        self.auto = auto
        self.giro = giro
        self.recusar = recusar
        self.aviso = aviso
        # `ignora`: o comando "passa" (código 0) e o aparelho não gira. É o caso
        # em que só a leitura de volta denuncia — e o motivo de ela existir.
        self.ignora = ignora
        self.comandos: list[list[str]] = []

    def __call__(self, argumentos, timeout=45):
        self.comandos.append(list(argumentos))
        cauda = list(argumentos[3:])  # depois de `adb -s SERIAL`
        if cauda[:3] == ["shell", "cmd", "window"]:
            if not self.moderno:
                return 1, "", "Unknown command: user-rotation"
            if self.recusar:
                return 1, "", "Error: permission denied"
            if not self.ignora:
                if cauda[-1] == "free":
                    self.auto = "1"
                else:
                    self.auto = "0"
                    self.giro = cauda[-1]
            return 0, "", ""
        if cauda[:3] == ["shell", "settings", "put"]:
            if self.recusar:
                return 1, "", "java.lang.SecurityException: WRITE_SETTINGS"
            if cauda[4] == "accelerometer_rotation":
                self.auto = cauda[5]
            else:
                self.giro = cauda[5]
            return 0, "", ""
        if cauda[:3] == ["shell", "settings", "get"]:
            valor = self.auto if cauda[4] == "accelerometer_rotation" else self.giro
            #Alguns aparelhos escrevem uma linha de aviso antes do valor.
            return 0, (f"Warning: something\n{valor}" if self.aviso else valor), ""
        return 0, "", ""


@pytest.fixture
def celular_com_aparelho(monkeypatch):
    monkeypatch.setenv("JARVIS_HOST_CELULAR", "1")
    from server import celular

    monkeypatch.setattr(celular, "ferramentas", lambda: {
        "adb": "adb", "scrcpy": r"D:\JARVIS\scrcpy\scrcpy.exe",
        "completo": True, "faltando": [], "ligado": True, "pasta": "D:\\JARVIS",
    })
    monkeypatch.setattr(celular, "estado", lambda **k: {"aparelhos": [
        {"serial": SERIAL, "estado": "device", "model": "SM_A346M"},
    ]})
    monkeypatch.setattr(celular, "_manter_acordado_no_wifi", lambda *a, **k: {"ok": True})
    monkeypatch.setattr(celular, "versao_do_scrcpy", lambda *a, **k: (5, 0, 1))
    monkeypatch.setattr(celular, "_ler_propriedades_do_aparelho", lambda *a, **k: {
        "ro.build.version.release": "16"
    })
    return celular


# ── 1. a tela do aparelho ────────────────────────────────────────────────────

@pytest.mark.parametrize(
    ("modo", "esperado"),
    [("vertical", ["lock", "0"]), ("horizontal", ["lock", "1"]), ("auto", ["free"])],
)
def test_o_menu_gira_a_tela_do_aparelho_e_nao_so_a_imagem(celular_com_aparelho, modo, esperado):
    """O comando é o do Android (`cmd window user-rotation`), não o do scrcpy."""
    celular = celular_com_aparelho
    adb = AdbFalso()
    resultado = celular.orientar(modo, rodar=adb)

    escrito = [c for c in adb.comandos if c[3:6] == ["shell", "cmd", "window"]]
    assert len(escrito) == 1, adb.comandos
    assert escrito[0][6:] == ["user-rotation", *esperado], escrito[0]
    assert escrito[0][1:3] == ["-s", SERIAL], "tem de mirar no aparelho escolhido"
    # `--orientation` é a imagem deitada no PC: não pode entrar aqui.
    assert "--orientation" not in " ".join(escrito[0])
    assert resultado["confirmado"] is True
    assert resultado["modo"] == modo


def test_a_leitura_de_volta_e_a_prova(celular_com_aparelho):
    """Código 0 do adb não prova nada: o que prova é o aparelho responder."""
    celular = celular_com_aparelho
    resultado = celular.orientar("horizontal", rodar=AdbFalso())
    assert resultado["confirmado"] is True
    assert resultado["leitura"]["auto"] == "0"
    assert resultado["leitura"]["giro"] == "1"
    assert "confirmou" in resultado["resposta"]


def test_aparelho_que_recusa_nao_e_dado_como_pronto(celular_com_aparelho):
    """O aparelho recusou os dois caminhos: erro claro, e a tela fica como está."""
    celular = celular_com_aparelho
    with pytest.raises(celular.CelularError) as erro:
        celular.orientar("horizontal", rodar=AdbFalso(recusar=True))
    assert "continua como está" in str(erro.value)


def test_comando_que_passa_sem_girar_e_desmascarado_pela_leitura(celular_com_aparelho):
    """Código 0 não é prova. O comando "passou" e a tela não girou: o JARVIS
    diz que não confirmou, em vez de responder que está na horizontal."""
    celular = celular_com_aparelho
    resultado = celular.orientar("horizontal", rodar=AdbFalso(ignora=True))
    assert resultado["confirmado"] is False
    assert "não confirmou" in resultado["resposta"]
    assert "não é erro" in resultado["resposta"], (
        "app travado numa posição aparece deitado: o dono precisa saber que não é defeito"
    )


def test_android_antigo_cai_nos_ajustes_de_sistema(celular_com_aparelho):
    """`cmd window user-rotation` só existe do Android 12 em diante."""
    celular = celular_com_aparelho
    adb = AdbFalso(moderno=False)
    resultado = celular.orientar("horizontal", rodar=adb)

    postos = [c for c in adb.comandos if c[3:6] == ["shell", "settings", "put"]]
    assert [c[6:] for c in postos] == [
        ["system", "accelerometer_rotation", "0"],
        ["system", "user_rotation", "1"],
    ], postos
    assert resultado["confirmado"] is True


def test_aviso_antes_do_valor_nao_quebra_a_leitura(celular_com_aparelho):
    """O valor é o último token; ler a linha crua dava "desconhecida" sempre."""
    celular = celular_com_aparelho
    resultado = celular.orientar("vertical", rodar=AdbFalso(aviso=True))
    assert resultado["confirmado"] is True
    assert resultado["leitura"]["modo"] == "vertical"


def test_valor_nunca_definido_e_nao_saber(celular_com_aparelho):
    """`settings get` devolve `null` quando o valor nunca foi definido."""
    celular = celular_com_aparelho
    adb = AdbFalso()
    adb.auto = "null"
    assert celular._ler_giro_do_aparelho(SERIAL, "adb", adb)["modo"] == "desconhecida"


def test_giro_fora_do_menu_aparece_como_e(celular_com_aparelho):
    """270° é paisagem, mas para o outro lado: o menu não tem essa opção."""
    celular = celular_com_aparelho
    adb = AdbFalso(auto="0", giro="3")
    assert celular._ler_giro_do_aparelho(SERIAL, "adb", adb)["modo"] == "horizontal-270"


def test_orientacao_invalida_diz_as_tres(celular_com_aparelho):
    celular = celular_com_aparelho
    with pytest.raises(celular.CelularError) as erro:
        celular.orientar("deitada", rodar=AdbFalso())
    for opcao in ("auto", "vertical", "horizontal"):
        assert opcao in str(erro.value)


def test_sem_celular_conectado_nao_ha_para_quem_girar(celular_com_aparelho, monkeypatch):
    celular = celular_com_aparelho
    monkeypatch.setattr(celular, "estado", lambda **k: {"aparelhos": []})
    with pytest.raises(celular.CelularError) as erro:
        celular.orientar("horizontal", rodar=AdbFalso())
    assert "conectado" in str(erro.value).lower()


def test_o_mesmo_aparelho_duas_vezes_prefere_o_ip(celular_com_aparelho, monkeypatch):
    """O menu tem de girar o aparelho que o espelho vai abrir."""
    celular = celular_com_aparelho
    monkeypatch.setattr(celular, "estado", lambda **k: {"aparelhos": [
        {"serial": "adb-RXCW400ZV3F-nuFml5._adb-tls-connect._tcp", "estado": "device", "model": "SM_A346M"},
        {"serial": SERIAL, "estado": "device", "model": "SM_A346M"},
    ]})
    resultado = celular.orientar("horizontal", rodar=AdbFalso())
    assert resultado["serial"] == SERIAL


# ── 2. o teclado ─────────────────────────────────────────────────────────────

def _espelhar(celular, monkeypatch, **kwargs):
    abertos: list[list[str]] = []

    class ProcessoFalso:
        def __init__(self, argumentos, saida):
            self.args = argumentos
            self.stdout = iter(saida.splitlines(keepends=True))
            self.morto = False

        def kill(self):
            self.morto = True

        def poll(self):
            return None if not self.morto else 0

    def abrir(argumentos, **k):
        abertos.append(list(argumentos))
        return ProcessoFalso(argumentos, "INFO: Renderer: direct3d\nINFO: Texture: 1080x2340\n")

    monkeypatch.setattr(celular.subprocess, "Popen", abrir)
    salvo = celular._rodar
    celular._rodar = lambda a, timeout=45: (0, "", "")
    try:
        resultado = celular.espelhar(rodar=celular._rodar, abrir=None, **kwargs)
    finally:
        celular._rodar = salvo
    return resultado, abertos


def test_o_teclado_de_jogos_usa_uhid(celular_com_aparelho, monkeypatch):
    """`uhid` é o que faz o aparelho ver um teclado físico — e funciona por Wi-Fi."""
    celular = celular_com_aparelho
    resultado, _ = _espelhar(celular, monkeypatch, teclado="jogos")
    assert "--keyboard=uhid" in resultado["comando"]
    assert resultado["teclado"] == "jogos"
    assert "Alt+K" in resultado["resposta"], (
        "na primeira vez o layout precisa ser conferido: sem isso as teclas saem trocadas"
    )


def test_o_teclado_padrao_nao_mexe_no_scrcpy(celular_com_aparelho, monkeypatch):
    celular = celular_com_aparelho
    resultado, _ = _espelhar(celular, monkeypatch, teclado="padrao")
    assert "--keyboard" not in resultado["comando"]
    assert resultado["teclado"] == "padrao"
    assert "Alt+K" not in resultado["resposta"]


def test_a_escolha_do_teclado_fica_lembrada(celular_com_aparelho, monkeypatch):
    """Escolher uma vez no menu vale para o próximo espelho — e para o chat."""
    celular = celular_com_aparelho
    primeiro, _ = _espelhar(celular, monkeypatch, teclado="jogos")
    assert primeiro["teclado"] == "jogos"

    monkeypatch.setattr(celular, "_SEM_ACELERACAO", {})
    segundo, _ = _espelhar(celular, monkeypatch)
    assert segundo["teclado"] == "jogos", "o teclado escolhido não ficou lembrado"
    assert "--keyboard=uhid" in segundo["comando"]

    terceiro, _ = _espelhar(celular, monkeypatch, teclado="padrao")
    assert "--keyboard" not in terceiro["comando"], "não dá para voltar ao padrão"


def test_teclado_invalido_diz_os_dois(celular_com_aparelho, monkeypatch):
    celular = celular_com_aparelho
    with pytest.raises(celular.CelularError) as erro:
        _espelhar(celular, monkeypatch, teclado="gamer")
    for opcao in ("padrao", "jogos"):
        assert opcao in str(erro.value)


def test_trocar_de_renderizador_nao_perde_o_teclado(celular_com_aparelho, monkeypatch):
    """A reabertura com outro renderizador não pode derrubar o `--keyboard`."""
    celular = celular_com_aparelho
    saidas = [
        "INFO: Renderer: direct3d\nERROR: Frame update failed\nERROR: Frame update failed\n",
        "INFO: Renderer: opengl\nINFO: Texture: 1080x2340\n",
    ]
    abertos: list[list[str]] = []

    class ProcessoFalso:
        def __init__(self, argumentos, saida):
            self.args = argumentos
            self.stdout = iter(saida.splitlines(keepends=True))
            self.morto = False

        def kill(self):
            self.morto = True

        def poll(self):
            return None if not self.morto else 0

    def abrir(argumentos, **k):
        abertos.append(list(argumentos))
        return ProcessoFalso(argumentos, saidas[min(len(abertos) - 1, len(saidas) - 1)])

    monkeypatch.setattr(celular.subprocess, "Popen", abrir)
    salvo = celular._rodar
    celular._rodar = lambda a, timeout=45: (0, "", "")
    try:
        resultado = celular.espelhar(rodar=celular._rodar, abrir=None, teclado="jogos")
    finally:
        celular._rodar = salvo

    assert resultado["renderizador"] == "opengl"
    assert "--keyboard=uhid" in resultado["comando"], resultado["comando"]


def test_o_espelho_nao_promete_mapeamento_de_teclas(celular_com_aparelho, monkeypatch):
    """O que o JARVIS **não** faz precisa estar escrito, não só ausente.

    Mapear tecla → toque na tela é outra ferramenta (o scrcpy não tem). Uma
    resposta que deixasse isso no ar faria o dono achar que o menu faz.
    """
    celular = celular_com_aparelho
    resultado, _ = _espelhar(celular, monkeypatch, teclado="jogos")
    assert "mape" not in resultado["resposta"].lower()


# ── 3. as skills ─────────────────────────────────────────────────────────────

def test_a_skill_de_orientacao_existe_e_repassa_o_modo(monkeypatch):
    from server import celular, skill_registry

    vistos = {}
    monkeypatch.setattr(celular, "orientar", lambda modo, **k: vistos.update(modo=modo) or {"ok": True})
    registro = skill_registry.build_registry(Path(__file__).resolve().parents[2])
    asyncio.run(registro.execute("celular.orientacao", {"modo": "horizontal"}, dry_run=False))
    assert vistos["modo"] == "horizontal"


def test_a_simulacao_da_orientacao_nao_toca_no_aparelho(monkeypatch):
    from server import celular, skill_registry

    def nao_chamar(*a, **k):
        raise AssertionError("dry-run não pode girar a tela do aparelho")

    monkeypatch.setattr(celular, "orientar", nao_chamar)
    registro = skill_registry.build_registry(Path(__file__).resolve().parents[2])
    resultado = asyncio.run(registro.execute("celular.orientacao", {"modo": "vertical"}, dry_run=True))
    assert resultado["giraria"] == "vertical"


def test_a_skill_de_espelhar_repassa_o_teclado(monkeypatch):
    from server import celular, skill_registry

    vistos = {}
    monkeypatch.setattr(celular, "_exigir_ligado", lambda: None)
    monkeypatch.setattr(celular, "espelhar", lambda **k: vistos.update(k) or {"comando": "x"})
    registro = skill_registry.build_registry(Path(__file__).resolve().parents[2])
    asyncio.run(registro.execute("celular.espelhar", {"teclado": "jogos"}, dry_run=False))
    assert vistos.get("teclado") == "jogos"

    vistos.clear()
    asyncio.run(registro.execute("celular.espelhar", {}, dry_run=False))
    assert vistos.get("teclado") is None, (
        "sem pedir nada, o teclado é o que ficou lembrado — não o padrão"
    )


def test_o_status_traz_as_opcoes_para_o_menu(celular_com_aparelho, monkeypatch):
    celular = celular_com_aparelho
    monkeypatch.setattr(celular, "resumo", lambda medido: {"ok": True})
    monkeypatch.setattr(celular, "medir_versao_do_scrcpy", lambda: (5, 0, 1))
    monkeypatch.setattr(celular, "_rodar", AdbFalso())
    celular._lembrar_teclado("jogos")

    from server import skill_registry

    registro = skill_registry.build_registry(Path(__file__).resolve().parents[2])
    dados = asyncio.run(registro.execute("celular.status", {}, dry_run=False))
    assert dados["opcoes"]["teclado"] == "jogos"
    assert dados["opcoes"]["orientacao"] == "auto", "o aparelho está em rotação automática"
