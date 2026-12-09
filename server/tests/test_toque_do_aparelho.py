"""0.104.0 — o toque do dono no aparelho (`toque_do_aparelho`).

O que este arquivo prova, e o que ele **não** prova.

**Prova:** que o JARVIS sabe ler o último toque do `dumpsys input` nos dois
formatos que o AOSP publica (Android 14/15 e 16); que escolhe o touchscreen
certo entre vários dispositivos; que converte o ponto do espaço natural (em
pé) para o espaço da tela de agora (deitada) nos quatro giros, sem perder
nenhum pixel na ida e na volta; e que a captura só aceita um dedo **novo**,
pega o último ponto de um arrasto e desiste com uma mensagem útil em vez de
inventar um ponto.

**Não prova:** que o Samsung do dono publica esse formato. Não há aparelho no
sandbox: os despejos abaixo foram montados a partir da fonte do AOSP
(`TouchInputMapper::dump`), não copiados de um celular. É por isso que a tela
mostra a mira em cima da imagem da tela do celular: o dono confere com os
próprios olhos se o ponto caiu no botão.
"""

from __future__ import annotations

import pytest

from server import toque_do_aparelho as toque


# ── os despejos, montados como a fonte do AOSP os imprime ─────────────────────

def _dispositivo(
    *,
    versao: int = 16,
    nome: str = "sec_touchscreen",
    fontes: str = "0x5002 ( keyboard | touchscreen )",
    giro: int = 1,
    cozido: tuple[tuple[int, float, float], ...] = (),
    cru: tuple[tuple[int, int, int], ...] = (),
    quando: int = 12345678901234,
    com_viewport: bool = True,
    modo: str = "DIRECT",
    natural: tuple[int, int] = (1080, 2340),
) -> str:
    """Um bloco `Device N:` do `dumpsys input`, no formato da versão pedida."""
    largura, altura = (natural[0], natural[1]) if giro in (0, 2) else (natural[1], natural[0])
    linhas = [
        f"  Device 3: {nome}",
        "    Generation: 32",
        "    IsExternal: false",
        "    IsWaking: true",
        "    AssociatedDisplayPort: <none>",
        "    SysfsRootPath:     <none>",
        "    HasMic:     false",
        f"    Sources: {fontes}",
        "    KeyboardType: 0",
        "    ControllerNum: 0",
        "    Motion Ranges:",
        f"      X: source=0x00001002, min=0.000, max={natural[0] - 1}.000, flat=0.000, fuzz=0.000, resolution=0.000",
        f"      Y: source=0x00001002, min=0.000, max={natural[1] - 1}.000, flat=0.000, fuzz=0.000, resolution=0.000",
        f"    Touch Input Mapper (mode - {modo}):",
        "      Parameters:",
        "        DeviceType: TOUCH_SCREEN",
        "        AssociatedDisplay: isExternal=false, displayId='local:4619827259835644672'",
        "        OrientationAware: true",
        "        Orientation: ROTATION_0",
        "      Raw Touch Axes:",
        f"        X: min=0, max={natural[0] - 1}, flat=0, fuzz=0, resolution=0",
        f"        Y: min=0, max={natural[1] - 1}, flat=0, fuzz=0, resolution=0",
        "        Pressure: min=0, max=255, flat=0, fuzz=0, resolution=0",
        "        TouchMajor: min=0, max=255, flat=0, fuzz=0, resolution=0",
        "      Calibration:",
        "        touch.size.calibration: none",
        "      Affine Transformation:",
        "        Coefs[0]: 1.000000, 0.000000, 0.000000",
        "        Coefs[1]: 0.000000, 1.000000, 0.000000",
        "        Coefs[2]: 0.000000, 0.000000, 1.000000",
        "      Display:",
    ]
    if com_viewport:
        if versao >= 16:
            linhas.append(
                "        Viewport INTERNAL: displayId=local:4619827259835644672, "
                "uniqueId=local:4619827259835644672, port=<none>, "
                f"orientation={giro}, logicalFrame=[0, 0, {largura}, {altura}], "
                f"physicalFrame=[0, 0, {largura}, {altura}], "
                f"deviceSize=[{largura}, {altura}], isActive=[1]"
            )
        else:
            linhas.append(
                "        Viewport: displayId=local:4619827259835644672, "
                f"orientation=ROT_{giro * 90}, logicalFrame=[0, 0, {largura}, {altura}], "
                f"physicalFrame=[0, 0, {largura}, {altura}], "
                f"deviceWidth={largura}, deviceHeight={altura}"
            )
    linhas += [
        f"        DisplayBounds: [0, 0, {natural[0]}, {natural[1]}]",
        f"        PhysicalFrameInRotatedDisplay: [0, 0, {largura}, {altura}]",
        "      Translation and Scaling Factors:",
        "        RawToDisplay Transform: ROT_0 (IDENTITY)",
        "        RawRotation Transform: ROT_0 (IDENTITY)",
        "      Last Raw Button State: 0x00000000",
    ]
    if versao >= 16:
        linhas += [
            "      Last Raw Touch:",
            f"        When: {quando}",
            "        Read time: 12345678901234",
            "        Button state: 0x00000000",
            "        Raw pointer data:",
            f"          {len(cru)} pointers:",
        ]
        for indice, (identificador, x, y) in enumerate(cru):
            linhas.append(
                f"            [{indice}]: id={identificador}, x={x}, y={y}, pressure=42, "
                "touchMajor=8, touchMinor=8, toolMajor=0, toolMinor=0, orientation=0, "
                "tiltX=0, tiltY=0, distance=0, toolType=TOUCH, isHovering=false"
            )
        linhas.append(
            "          ID bits: hovering = 0x00000000, touching = 0x00000001, canceled = 0x00000000"
        )
    else:
        linhas.append(f"      Last Raw Touch: pointerCount={len(cru)}")
        for indice, (identificador, x, y) in enumerate(cru):
            linhas.append(
                f"        [{indice}]: id={identificador}, x={x}, y={y}, pressure=42, "
                "touchMajor=8, touchMinor=8, toolMajor=0, toolMinor=0, orientation=0, "
                "tiltX=0, tiltY=0, distance=0, toolType=1, isHovering=0"
            )
    linhas.append("      Last Cooked Button State: 0x00000000")
    linhas.append(f"      Last Cooked Touch: pointerCount={len(cozido)}")
    for indice, (identificador, x, y) in enumerate(cozido):
        linhas.append(
            f"        [{indice}]: id={identificador}, x={x:.3f}, y={y:.3f}, dx=0.000, dy=0.000, "
            "pressure=0.165, touchMajor=8.000, touchMinor=8.000, toolMajor=0.000, "
            "toolMinor=0.000, orientation=0.000, tilt=0.000, distance=0.000, "
            "toolType=TOUCH, isHovering=false"
        )
    return "\n".join(linhas) + "\n"


def _despejo(*, versao: int = 16, **k) -> str:
    return (
        "Input Reader State (Nums of device: 3):\n"
        + _dispositivo(versao=versao, **k)
        + "\nInput Dispatcher State:\n"
        "  Input Dispatcher State:\n"
        "    Dispatching: false\n"
    )


class _Relogio:
    """Um relógio que anda 0,3 s por chamada: os testes não esperam nada."""

    def __init__(self, passo: float = 0.3):
        self.t = 0.0
        self.passo = passo

    def __call__(self) -> float:
        self.t += self.passo
        return self.t


class _AdbEmSequencia:
    """Um `adb` de mentira que devolve um despejo diferente a cada leitura."""

    def __init__(self, despejos: list[str], *, erro: Exception | None = None):
        self.despejos = despejos
        self.erro = erro
        self.chamadas = 0

    def __call__(self, argumentos, timeout=45):
        self.chamadas += 1
        if self.erro is not None:
            raise self.erro
        assert argumentos[-2:] == ["dumpsys", "input"], argumentos
        indice = min(self.chamadas - 1, len(self.despejos) - 1)
        return 0, self.despejos[indice], ""


# ── 1. ler o despejo ─────────────────────────────────────────────────────────

def test_le_o_ultimo_toque_do_android_16():
    lido = toque.ler_ultimo_toque(_despejo(
        versao=16, giro=1, cozido=((7, 500.0, 1200.0),), cru=((7, 500, 1200),),
    ))
    assert lido["dispositivo"] == "sec_touchscreen"
    assert lido["giro"] == 90
    assert (lido["largura"], lido["altura"]) == (2340, 1080)
    assert lido["tela_natural"] == [1080, 2340]
    assert lido["cozido"] == [{"id": 7, "x": 500.0, "y": 1200.0}]
    assert lido["cru"] == [{"id": 7, "x": 500.0, "y": 1200.0}]
    assert lido["quando_ns"] == 12345678901234


def test_le_o_ultimo_toque_do_android_14():
    """No 14/15 o `Viewport` é `ROT_90, … deviceWidth=…, deviceHeight=…` e o
    `Last Raw Touch` vem numa linha só, sem o `When:`."""
    lido = toque.ler_ultimo_toque(_despejo(
        versao=14, giro=1, cozido=((3, 540.0, 1170.0),), cru=((3, 540, 1170),),
    ))
    assert lido["giro"] == 90
    assert (lido["largura"], lido["altura"]) == (2340, 1080)
    assert lido["cozido"] == [{"id": 3, "x": 540.0, "y": 1170.0}]
    assert lido["quando_ns"] is None


@pytest.mark.parametrize("giro,esperado", [(0, 0), (1, 90), (2, 180), (3, 270)])
def test_os_quatro_giros_do_viewport(giro, esperado):
    for versao in (14, 16):
        lido = toque.ler_ultimo_toque(_despejo(
            versao=versao, giro=giro, cozido=((1, 10.0, 20.0),),
        ))
        assert lido["giro"] == esperado, versao
        if esperado in (0, 180):
            assert (lido["largura"], lido["altura"]) == (1080, 2340)
        else:
            assert (lido["largura"], lido["altura"]) == (2340, 1080)


def test_escolhe_o_touchscreen_entre_varios_dispositivos():
    """Tecla de volume, sensor de toque lateral e o touchscreen de verdade."""
    texto = (
        "Input Reader State (Nums of device: 3):\n"
        + _dispositivo(nome="qpnp_pon", fontes="0x1 ( keyboard )", cozido=((0, 1.0, 1.0),))
        + _dispositivo(nome="grip_sensor", fontes="0x2 ( dpad )", cozido=((0, 2.0, 2.0),))
        + _dispositivo(nome="sec_touchscreen", cozido=((5, 300.0, 900.0),))
    )
    lido = toque.ler_ultimo_toque(texto)
    assert lido["dispositivo"] == "sec_touchscreen"
    assert lido["cozido"] == [{"id": 5, "x": 300.0, "y": 900.0}]


def test_dispositivo_sem_ultimo_toque_nao_entra():
    texto = "Input Reader State (Nums of device: 1):\n  Device 1: qpnp_pon\n    Sources: 0x1 ( keyboard )\n"
    assert toque.ler_dispositivos_de_toque(texto) == []
    assert toque.escolher_touchscreen([]) is None


def test_despejo_vazio_nao_inventa_ponto():
    with pytest.raises(toque.ToqueError) as erro:
        toque.ler_ultimo_toque("")
    assert "dumpsys input" in str(erro.value)


def test_sem_viewport_usa_o_plano_b_da_tela():
    """O despejo sem `Viewport` ainda serve se o `dumpsys window displays` diz
    o tamanho e o giro."""
    lido = toque.ler_ultimo_toque(
        _despejo(com_viewport=False, cozido=((2, 100.0, 200.0),)),
        tela={"largura": 2340, "altura": 1080, "giro": 90},
    )
    assert (lido["largura"], lido["altura"], lido["giro"]) == (2340, 1080, 90)


def test_sem_giro_nao_chuta_o_lado():
    """Sem o giro, o ponto cairia do lado errado — e o dono não veria erro."""
    with pytest.raises(toque.ToqueError) as erro:
        toque.ler_ultimo_toque(
            _despejo(com_viewport=False, cozido=((2, 100.0, 200.0),)),
            tela={"largura": 2340, "altura": 1080},
        )
    assert "girada" in str(erro.value)
    with pytest.raises(toque.ToqueError) as erro:
        toque.ler_ultimo_toque(_despejo(com_viewport=False))
    assert "tamanho da tela" in str(erro.value)


def test_tela_e_giro_do_dumpsys_window():
    em_pe = "  Display: mDisplayId=0\n    init=1080x2340 420dpi cur=1080x2340 app=1080x2340\n    mCurrentRotation=ROTATION_0\n"
    deitada = "  Display: mDisplayId=0\n    init=1080x2340 420dpi cur=2340x1080 app=2340x1080\n    mCurrentRotation=ROTATION_90\n"
    assert toque.tela_e_giro(em_pe) == {"largura": 1080, "altura": 2340, "giro": 0, "fonte": "dumpsys window"}
    assert toque.tela_e_giro(deitada)["giro"] == 90
    # Sem `mCurrentRotation`: o `SurfaceOrientation` e o `rotation` do DisplayInfo.
    assert toque.tela_e_giro("cur=2340x1080\n  SurfaceOrientation=3\n")["giro"] == 270
    assert toque.tela_e_giro('mBaseDisplayInfo=DisplayInfo{"Built-in Screen", real 1080 x 2340, rotation 1, density 420}\n')["giro"] == 90
    assert toque.tela_e_giro("") == {"largura": 0, "altura": 0, "giro": None, "fonte": "dumpsys window"}


# ── 2. o espaço da tela de agora ──────────────────────────────────────────────

def test_giro_90_leva_o_ponto_em_pe_para_a_tela_deitada():
    """`ROT_90` gira a imagem 90° no sentido do relógio: a borda de cima da
    tela em pé vira a borda da direita da tela deitada."""
    largura, altura = 2340, 1080
    # canto de cima à esquerda, em pé → canto de cima à direita, deitado
    assert toque.para_logica(0, 0, 90, largura, altura) == (2339, 0)
    # canto de baixo à esquerda, em pé → canto de cima à esquerda, deitado
    assert toque.para_logica(0, 2339, 90, largura, altura) == (0, 0)
    # um botão no lado direito da tela deitada (x=2200, y=300) estava, em pé,
    # embaixo: x=300, y=2339-2200=139
    assert toque.para_logica(300, 139, 90, largura, altura) == (2200, 300)


def test_giro_270_espelha_o_lado():
    largura, altura = 2340, 1080
    # 270°: a borda de cima da tela em pé vira a borda da esquerda.
    assert toque.para_logica(0, 0, 270, largura, altura) == (0, 1079)
    assert toque.para_logica(0, 2339, 270, largura, altura) == (2339, 1079)


def test_giro_180_e_zero():
    assert toque.para_logica(10, 20, 180, 1080, 2340) == (1069, 2319)
    assert toque.para_logica(10, 20, 0, 1080, 2340) == (10, 20)


@pytest.mark.parametrize("giro,largura,altura", [
    (0, 1080, 2340), (90, 2340, 1080), (180, 1080, 2340), (270, 2340, 1080),
])
def test_ida_e_volta_nao_perdem_um_pixel(giro, largura, altura):
    """O caminho de volta existe para isto: se a ida perdesse um pixel, o
    toque cairia ao lado do botão."""
    for natural_x, natural_y in ((0, 0), (1079, 2339), (540, 1170), (13, 2299), (1078, 1)):
        logico = toque.para_logica(natural_x, natural_y, giro, largura, altura)
        assert toque.dentro_da_tela(*logico, largura, altura), (giro, natural_x, natural_y)
        assert toque.para_natural(*logico, giro, largura, altura) == (natural_x, natural_y)


# ── 3. capturar o toque do dono ───────────────────────────────────────────────

def _capturar(despejos: list[str], **k):
    adb = _AdbEmSequencia(despejos)
    return toque.capturar_toque(
        "192.168.15.22:39373", "adb", adb,
        dormir=lambda _s: None, relogio=_Relogio(), **k,
    ), adb


def test_captura_um_dedo_novo_e_devolve_o_ponto_da_tela_de_agora():
    parado = _despejo(cozido=((7, 500.0, 1200.0),), cru=((7, 500, 1200),))
    ponto, adb = _capturar([_despejo(), parado, parado, parado])
    assert ponto["ok"] is True
    # em pé: x=500, y=1200; deitado (giro 90): x = 2339 - 1200 = 1139, y = 500
    assert (ponto["x"], ponto["y"]) == (1139, 500)
    assert ponto["tela"] == {"largura": 2340, "altura": 1080, "giro": 90}
    assert ponto["dispositivo"] == "sec_touchscreen"
    assert ponto["natural"] == {"x": 500.0, "y": 1200.0}
    assert ponto["fx"] == pytest.approx(1139 / 2339, abs=1e-4)
    assert ponto["fy"] == pytest.approx(500 / 1079, abs=1e-4)
    assert adb.chamadas >= 3, "a base é lida antes de esperar o dedo"


def test_ignora_o_dedo_que_ja_estava_na_tela():
    """O dono segura o direcional e aperta um botão com o outro polegar: o
    ponto é o do botão, não o do direcional."""
    base = _despejo(cozido=((3, 100.0, 2000.0),))
    novo = _despejo(cozido=((3, 100.0, 2000.0), (7, 900.0, 400.0)))
    ponto, _ = _capturar([base, novo, novo, novo])
    assert ponto["natural"] == {"x": 900.0, "y": 400.0}


def test_o_mesmo_dedo_solto_e_apertado_de_novo_conta_como_novo():
    """Alguns drivers devolvem o mesmo `id` para o mesmo dedo. Se ele foi
    para outro lugar, é um toque novo."""
    base = _despejo(cozido=((3, 100.0, 2000.0),))
    novo = _despejo(cozido=((3, 900.0, 400.0),))
    ponto, _ = _capturar([base, novo, novo, novo])
    assert ponto["natural"] == {"x": 900.0, "y": 400.0}


def test_o_mesmo_dedo_parado_no_lugar_nao_conta():
    base = _despejo(cozido=((3, 100.0, 2000.0),))
    with pytest.raises(toque.ToqueError) as erro:
        _capturar([base, base, base], espera=3.0)
    assert "segure" in str(erro.value)


def test_pega_o_ultimo_ponto_do_arrasto():
    """No direcional o dono encosta no centro e arrasta: o que vale é onde o
    dedo parou, não onde ele encostou."""
    encostou = _despejo(cozido=((7, 500.0, 1900.0),))
    arrastou = _despejo(cozido=((7, 500.0, 2100.0),))
    ponto, _ = _capturar([_despejo(), encostou, arrastou, arrastou, arrastou])
    assert ponto["natural"] == {"x": 500.0, "y": 2100.0}


def test_o_arrasto_devolve_onde_encostou_e_onde_parou():
    """O analógico: o centro é onde o dedo encostou, a borda é onde parou.

    0.105.0 — o dono: "foi meio ruim para configurar o analógico". Um ponto só
    não chega: o analógico se aprende com o arrasto inteiro.
    """
    encostou = _despejo(cozido=((7, 500.0, 1900.0),))
    arrastou = _despejo(cozido=((7, 500.0, 2100.0),))
    ponto, _ = _capturar([_despejo(), encostou, arrastou, arrastou, arrastou])
    # deitado (giro 90): natural (500, 1900) → (2339 - 1900, 500) = (439, 500)
    assert (ponto["inicio"]["x"], ponto["inicio"]["y"]) == (439, 500)
    assert (ponto["x"], ponto["y"]) == (239, 500)
    assert ponto["inicio"]["fx"] == pytest.approx(439 / 2339, abs=1e-4)
    assert ponto["inicio"]["fy"] == pytest.approx(500 / 1079, abs=1e-4)
    assert ponto["arrasto"] == {"dx": -200, "dy": 0, "distancia": 200.0}


def test_um_toque_sem_arrasto_tem_inicio_igual_ao_ponto():
    parado = _despejo(cozido=((7, 500.0, 1200.0),))
    ponto, _ = _capturar([_despejo(), parado, parado, parado])
    assert ponto["inicio"]["x"] == ponto["x"] and ponto["inicio"]["y"] == ponto["y"]
    assert ponto["arrasto"]["distancia"] == 0.0


def test_soltar_o_dedo_encerra_a_captura():
    encostou = _despejo(cozido=((7, 500.0, 1900.0),))
    solto = _despejo()
    ponto, adb = _capturar([_despejo(), encostou, solto])
    assert ponto["natural"] == {"x": 500.0, "y": 1900.0}
    assert adb.chamadas == 3


def test_desiste_quando_nada_acontece():
    with pytest.raises(toque.ToqueError) as erro:
        _capturar([_despejo(), _despejo()], espera=2.0)
    assert "Não vi nenhum toque novo" in str(erro.value)


def test_avisa_quando_o_adb_falha():
    adb = _AdbEmSequencia([], erro=RuntimeError("adb: device offline"))
    with pytest.raises(toque.ToqueError) as erro:
        toque.capturar_toque("x", "adb", adb, dormir=lambda _s: None, relogio=_Relogio())
    assert "device offline" in str(erro.value)


def test_ponto_fora_da_tela_nao_vira_ponto():
    """Um ponto que não cabe na tela de agora é o sinal de que o espaço é
    outro; chutar seria tocar no lugar errado sem o dono saber."""
    longe = _despejo(cozido=((7, 5000.0, 9000.0),))
    with pytest.raises(toque.ToqueError) as erro:
        _capturar([_despejo(), longe, longe, longe])
    assert "não cabe na tela de agora" in str(erro.value)


def test_a_leitura_aceita_executar_sem_prazo():
    """Um `executar` que não recebe `timeout` (o do teste) também serve."""
    chamado: list[list[str]] = []

    def executar(argumentos):
        chamado.append(list(argumentos))
        # A primeira leitura é a base (sem dedo); as seguintes, com o dedo.
        com_dedo = len(chamado) > 1
        return 0, _despejo(cozido=((7, 500.0, 1200.0),) if com_dedo else ()), ""

    ponto = toque.capturar_toque(
        "x", "adb", executar, dormir=lambda _s: None, relogio=_Relogio(), espera=5.0,
    )
    assert (ponto["x"], ponto["y"]) == (1139, 500)
    assert chamado[0][-2:] == ["dumpsys", "input"]
