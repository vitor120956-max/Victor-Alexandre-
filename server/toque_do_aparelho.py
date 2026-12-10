"""0.104.0 — o toque do **dono** no aparelho: onde o dedo encostou, de verdade.

O dono escolheu: os botões do jogo são aprendidos **do próprio toque dele** no
celular ("Aprender do meu toque"). Para isso o JARVIS precisa saber onde o dedo
encostou — e isso não existe em nenhum lugar do projeto até aqui: o
`diagnostico_celular.ler_input_dumpsys` só lê o **nome** dos dispositivos de
entrada. Este módulo é a peça que faltava.

## De onde vem a posição

Do `adb shell dumpsys input`, que publica o estado do último toque de cada
dispositivo. O formato foi conferido na fonte do AOSP (`TouchInputMapper::dump`)
nas versões 14 e 16, e o módulo aceita os dois:

    Touch Input Mapper (mode - DIRECT):
      Raw Touch Axes:
        X: min=0, max=1079, flat=0, fuzz=0, resolution=0
        Y: min=0, max=2339, flat=0, fuzz=0, resolution=0
      Display:
        Viewport INTERNAL: displayId=local:…, orientation=1, logicalFrame=[0, 0, 2340, 1080], … deviceSize=[2340, 1080], …
        DisplayBounds: [0, 0, 1080, 2340]
      Last Raw Touch:
        When: 12345678901234
        Raw pointer data:
          1 pointers:
            [0]: id=7, x=500, y=1200, pressure=42, …
      Last Cooked Touch: pointerCount=1
        [0]: id=7, x=500.000, y=1200.000, dx=0.000, dy=0.000, pressure=0.165, …

No Android 14/15 o `Viewport` é `orientation=ROT_90, …, deviceWidth=2340,
deviceHeight=1080` e o `Last Raw Touch` vem numa linha só
(`Last Raw Touch: pointerCount=1`), sem o `When:`.

## Os dois espaços de coordenada (o erro que o dono não veria)

O `dumpsys input` publica o toque **cozido** no espaço da tela **natural** (em
pé): `x` de 0 a 1079 e `y` de 0 a 2339, com o aparelho deitado. Isso é de
propósito — o `InputReader` trabalha no espaço não girado e a rotação é aplicada
depois, por janela (`TouchInputMapper::computeInputTransforms`, passo 5:
*"Undo the display rotation to bring us back to the un-rotated display
coordinate space that InputReader uses"*).

Já o **toque que o JARVIS injeta** (o `SessaoDeToque`, do `mapeamento`) é
interpretado no espaço da tela **de agora**: com o aparelho deitado, `x` de 0 a
2339. É o mesmo espaço do `wm size`, do `screencap` e do clique do scrcpy.

Então um ponto lido no aparelho deitado **precisa** ser girado antes de virar
toque, senão o boneco recebe o golpe no lado errado da tela — e o dono não teria
como saber que o erro foi do JARVIS. A rotação sai do próprio despejo
(`orientation=` do `Viewport`); a conta é a mesma de `ui::Transform::set(ROT_90,
w, h)`, conferida na fonte:

    ROT_90   →  x' = largura − 1 − y     y' = x
    ROT_180  →  x' = largura − 1 − x     y' = altura − 1 − y
    ROT_270  →  x' = y                   y' = altura − 1 − x

(`ROT_90` é o giro de 90° **no sentido do relógio** da imagem: a borda de cima
da tela em pé vira a borda da direita da tela deitada — o mesmo que o
`sc_orientation_get_rotation` do scrcpy usa para desenhar.)

## O que este módulo **não** faz

Não injeta nada e não mexe no aparelho: só lê. E não há aparelho no sandbox —
o formato foi conferido na fonte, não na saída de um Samsung. Se o aparelho do
dono publicar um formato diferente, `capturar_toque` diz isso em vez de
inventar um ponto; e a tela do JARVIS tem o ajuste manual (clicar na imagem da
tela do celular) para o dono corrigir.
"""

from __future__ import annotations

import math
import re
import time
from typing import Any, Callable

# ── o despejo ────────────────────────────────────────────────────────────────
_RE_DISPOSITIVO = re.compile(r"^\s*Device (\d+):\s*(.+?)\s*$")
_RE_FONTES = re.compile(r"^\s*Sources:\s*(.+?)\s*$")
_RE_MODO = re.compile(r"Touch Input Mapper \(mode - (\w+)\)")
_RE_EIXO = re.compile(r"^\s*([XY]):\s*min=(-?\d+),\s*max=(-?\d+)")
_RE_LIMITES = re.compile(
    r"DisplayBounds:\s*\[\s*(-?\d+),\s*(-?\d+),\s*(-?\d+),\s*(-?\d+)\s*\]"
)
_RE_VIEWPORT = re.compile(
    r"Viewport[^\n]*\borientation=(?:ROT(?:ATION)?_)?(\d+)[^\n]*?\blogicalFrame="
    r"\[\s*(-?\d+),\s*(-?\d+),\s*(-?\d+),\s*(-?\d+)\s*\]"
)
_RE_TAMANHO_16 = re.compile(r"deviceSize=\[\s*(\d+),\s*(\d+)\s*\]")
_RE_TAMANHO_14 = re.compile(r"deviceWidth=(\d+),\s*deviceHeight=(\d+)")
_RE_PONTEIRO = re.compile(r"^\s*\[\d+\]:\s*id=(-?\d+),\s*x=(-?[\d.]+),\s*y=(-?[\d.]+)")
_RE_QUANDO = re.compile(r"^\s*When:\s*(\d+)\s*$")
_RE_CRU = re.compile(r"^\s*Last Raw Touch\b")
_RE_COZIDO = re.compile(r"^\s*Last Cooked Touch:\s*pointerCount=(\d+)")
_RE_ENTRE_PONTEIROS = re.compile(
    r"^\s*(?:Raw pointer data:|\d+ pointers:|Read time:|Button state:|ID bits:)"
)

# ── o `dumpsys window displays` (o plano B da rotação) ────────────────────────
_RE_CUR = re.compile(r"\bcur=(\d+)x(\d+)")
_RE_ROTACAO_ATUAL = re.compile(r"mCurrentRotation=ROTATION_(\d+)")
_RE_ORIENTACAO = re.compile(r"SurfaceOrientation=(\d+)")
_RE_ROTACAO_INFO = re.compile(r"\brotation (\d+)")

# De quanto em quanto tempo o JARVIS relê o aparelho enquanto espera o toque, e
# por quanto tempo o dedo precisa ficar parado para o ponto ser considerado.
INTERVALO_DA_LEITURA = 0.25
DEDO_PARADO = 0.7
TOLERANCIA_DO_PARADO = 15
"""Um dedo humano parado treme alguns pixels; 15 px não é um arrasto."""

LIMITE_DO_DEDO_MOVIDO = 40
"""Com o mesmo `id` do dedo que já estava na tela, só conta como toque novo se
saiu de perto do lugar onde estava — é o caso de soltar e apertar de novo."""


class ToqueError(RuntimeError):
    """Não deu para ler (ou capturar) o toque do dono no aparelho."""


def _inteiro(valor: float) -> int:
    return int(round(valor))


def _giro_em_graus(valor: str | int | None) -> int | None:
    """`0`, `90`, `180`, `270` — ou `None` quando o despejo não diz."""
    if valor is None:
        return None
    try:
        numero = int(valor)
    except (TypeError, ValueError):
        return None
    if numero in (0, 90, 180, 270):
        return numero
    return (numero % 4) * 90


def para_logica(x: float, y: float, giro: int, largura: int, altura: int) -> tuple[int, int]:
    """Um ponto da tela **natural** (em pé) no espaço da tela **de agora**.

    `largura`/`altura` são os da tela lógica de agora (deitada: 2340×1080).
    """
    if giro == 90:
        return _inteiro(largura - 1 - y), _inteiro(x)
    if giro == 180:
        return _inteiro(largura - 1 - x), _inteiro(altura - 1 - y)
    if giro == 270:
        return _inteiro(y), _inteiro(altura - 1 - x)
    return _inteiro(x), _inteiro(y)


def para_natural(x: float, y: float, giro: int, largura: int, altura: int) -> tuple[int, int]:
    """O caminho de volta: um ponto da tela de agora no espaço natural.

    Só existe para os testes provarem que a ida e a volta se fecham — e para
    conferir um ponto learned contra o que o aparelho publicou.
    """
    if giro == 90:
        return _inteiro(y), _inteiro(largura - 1 - x)
    if giro == 180:
        return _inteiro(largura - 1 - x), _inteiro(altura - 1 - y)
    if giro == 270:
        return _inteiro(altura - 1 - y), _inteiro(x)
    return _inteiro(x), _inteiro(y)


def dentro_da_tela(x: int, y: int, largura: int, altura: int, folga: int = 0) -> bool:
    return -folga <= x < largura + folga and -folga <= y < altura + folga


def tela_e_giro(texto: str) -> dict[str, Any]:
    """A tela lógica de agora e o giro, do `dumpsys window displays`.

    O `cur=` é o tamanho que o gerenciador de janelas está usando agora, já na
    rotação de agora (é a mesma fonte do `mapeamento.tela_atual`). O giro sai do
    `mCurrentRotation`; se o aparelho não publicar essa linha, do
    `SurfaceOrientation` ou do `rotation` do `DisplayInfo`.
    """
    texto = texto or ""
    atual = _RE_CUR.search(texto)
    giro: int | None = None
    for expressao in (_RE_ROTACAO_ATUAL, _RE_ORIENTACAO, _RE_ROTACAO_INFO):
        achado = expressao.search(texto)
        if achado:
            giro = _giro_em_graus(achado.group(1))
            break
    return {
        "largura": int(atual.group(1)) if atual else 0,
        "altura": int(atual.group(2)) if atual else 0,
        "giro": giro,
        "fonte": "dumpsys window",
    }


def _ponteiros_depois(linhas: list[str], indice: int) -> tuple[list[dict[str, float]], int | None]:
    """Os ponteiros publicados logo depois de um cabeçalho de último toque."""
    ponteiros: list[dict[str, float]] = []
    quando: int | None = None
    for linha in linhas[indice + 1: indice + 25]:
        achado = _RE_PONTEIRO.match(linha)
        if achado:
            ponteiros.append({
                "id": int(achado.group(1)),
                "x": float(achado.group(2)),
                "y": float(achado.group(3)),
            })
            continue
        achado = _RE_QUANDO.match(linha)
        if achado:
            quando = int(achado.group(1))
            continue
        if not linha.strip() or _RE_ENTRE_PONTEIROS.match(linha):
            continue
        break
    return ponteiros, quando


def _novo_dispositivo() -> dict[str, Any]:
    return {
        "id": -1,
        "nome": "",
        "fontes": "",
        "modo": "",
        "eixos": {},
        "tela_natural": [0, 0],
        "giro": None,
        "tela_logica": [0, 0],
        "cru": [],
        "quando_ns": None,
        "cozido": [],
        "tem_cozido": False,
    }


def ler_dispositivos_de_toque(texto: str) -> list[dict[str, Any]]:
    """Cada dispositivo do `dumpsys input` que publica último toque.

    Devolve uma lista de dicionários com o que interessa para o aprendizado:
    nome, se é touchscreen, eixos crus, tamanho natural, giro e tela lógica do
    `Viewport`, e os ponteiros do último toque cru e cozido. Dispositivo sem
    `Last Cooked Touch` não entra: sem ele não há posição para ler.
    """
    linhas = (texto or "").splitlines()
    dispositivos: list[dict[str, Any]] = []
    atual: dict[str, Any] | None = None
    em_eixos = False

    def fechar() -> None:
        if atual is not None and atual["tem_cozido"]:
            dispositivos.append(atual)

    for indice, linha in enumerate(linhas):
        cabecalho = _RE_DISPOSITIVO.match(linha)
        if cabecalho:
            fechar()
            atual = _novo_dispositivo()
            atual["id"] = int(cabecalho.group(1))
            atual["nome"] = cabecalho.group(2).strip()
            em_eixos = False
            continue
        if atual is None:
            continue

        achado = _RE_FONTES.match(linha)
        if achado:
            atual["fontes"] = achado.group(1).strip()
            continue
        achado = _RE_MODO.search(linha)
        if achado:
            atual["modo"] = achado.group(1).strip().upper()
            continue
        if "Raw Touch Axes:" in linha:
            em_eixos = True
            continue
        if em_eixos:
            achado = _RE_EIXO.match(linha)
            if achado:
                atual["eixos"][achado.group(1).lower()] = [int(achado.group(2)), int(achado.group(3))]
                continue
            if linha.strip():
                em_eixos = False
        achado = _RE_LIMITES.search(linha)
        if achado:
            atual["tela_natural"] = [
                int(achado.group(3)) - int(achado.group(1)),
                int(achado.group(4)) - int(achado.group(2)),
            ]
            continue
        achado = _RE_VIEWPORT.search(linha)
        if achado:
            atual["giro"] = _giro_em_graus(achado.group(1))
            atual["tela_logica"] = [
                int(achado.group(4)) - int(achado.group(2)),
                int(achado.group(5)) - int(achado.group(3)),
            ]
            continue
        if "Viewport" in linha and "orientation=" in linha:
            # Sem `logicalFrame` na linha: o tamanho sai do `deviceSize` (16) ou
            # do `deviceWidth`/`deviceHeight` (14/15).
            giro = re.search(r"orientation=(?:ROT(?:ATION)?_)?(\d+)", linha)
            if giro and atual["giro"] is None:
                atual["giro"] = _giro_em_graus(giro.group(1))
            tamanho = _RE_TAMANHO_16.search(linha) or _RE_TAMANHO_14.search(linha)
            if tamanho and not any(atual["tela_logica"]):
                atual["tela_logica"] = [int(tamanho.group(1)), int(tamanho.group(2))]
            continue
        if _RE_CRU.match(linha):
            atual["cru"], atual["quando_ns"] = _ponteiros_depois(linhas, indice)
            continue
        achado = _RE_COZIDO.match(linha)
        if achado:
            atual["tem_cozido"] = True
            atual["cozido"], _ = _ponteiros_depois(linhas, indice)
            continue
    fechar()
    return dispositivos


def escolher_touchscreen(dispositivos: list[dict[str, Any]]) -> dict[str, Any] | None:
    """O touchscreen de verdade entre os dispositivos do despejo.

    Um celular costuma publicar vários dispositivos de entrada (teclas de
    volume, sensor de proximidade, caneta). O que recebe o dedo do dono é o
    que se diz `touchscreen`, opera em modo `DIRECT` e tem a maior área.
    """
    if not dispositivos:
        return None

    def peso(item: dict[str, Any]) -> tuple[int, int]:
        pontos = 0
        if "touchscreen" in str(item.get("fontes", "")).lower():
            pontos += 4
        if item.get("modo") == "DIRECT":
            pontos += 2
        if "touch" in str(item.get("nome", "")).lower():
            pontos += 1
        largura, altura = item.get("tela_natural") or [0, 0]
        return pontos, int(largura) * int(altura)

    return max(dispositivos, key=peso)


def _tela_logica_do_dispositivo(
    dispositivo: dict[str, Any], tela: dict[str, Any] | None
) -> tuple[int, int, int | None]:
    """Largura, altura e giro da tela de agora — do despejo, ou do plano B."""
    largura, altura = (int(v) for v in (dispositivo.get("tela_logica") or [0, 0]))
    giro = dispositivo.get("giro")
    if largura > 0 and altura > 0:
        return largura, altura, giro
    if tela:
        return int(tela.get("largura") or 0), int(tela.get("altura") or 0), giro or tela.get("giro")
    return 0, 0, giro


def ler_ultimo_toque(texto: str, *, tela: dict[str, Any] | None = None) -> dict[str, Any]:
    """O último toque do touchscreen, já no espaço da tela de agora.

    `tela` é o plano B para quando o despejo não publica o `Viewport` (o
    `dumpsys window displays` lido por `tela_e_giro`). Levanta `ToqueError`
    quando não há o que ler — nunca devolve um ponto inventado.
    """
    dispositivo = escolher_touchscreen(ler_dispositivos_de_toque(texto))
    if dispositivo is None:
        raise ToqueError(
            "Não achei o touchscreen no `dumpsys input` deste aparelho. O formato "
            "que eu conheço é o do AOSP (Android 14 a 16); se o seu publicar "
            "diferente, me mande a saída de `adb shell dumpsys input`."
        )
    largura, altura, giro = _tela_logica_do_dispositivo(dispositivo, tela)
    if largura <= 0 or altura <= 0:
        raise ToqueError(
            "Não consegui saber o tamanho da tela de agora nem pelo `dumpsys input` "
            "nem pelo `dumpsys window displays`."
        )
    if giro is None:
        raise ToqueError(
            "Não consegui saber para que lado a tela está girada, e sem isso o ponto "
            "do toque cairia no lado errado. Me mande a saída de `adb shell dumpsys input`."
        )
    return {
        "dispositivo": str(dispositivo["nome"]),
        "largura": largura,
        "altura": altura,
        "giro": int(giro),
        "tela_natural": list(dispositivo.get("tela_natural") or [0, 0]),
        "cozido": [dict(p) for p in dispositivo.get("cozido") or []],
        "cru": [dict(p) for p in dispositivo.get("cru") or []],
        "quando_ns": dispositivo.get("quando_ns"),
    }


def _distancia(a: dict[str, float], b: dict[str, float]) -> float:
    return abs(float(a["x"]) - float(b["x"])) + abs(float(a["y"]) - float(b["y"]))


def _novo_dedo(
    atual: dict[str, Any], base: dict[str, Any]
) -> dict[str, float] | None:
    """O ponteiro que apareceu depois da leitura de base — ou `None`."""
    ids_da_base = {int(p["id"]) for p in base["cozido"]}
    novos = [p for p in atual["cozido"] if int(p["id"]) not in ids_da_base]
    if novos:
        return novos[0]
    if not ids_da_base:
        return None
    # Mesmo `id` de um dedo que já estava na tela: só é um toque novo se foi
    # para outro lugar (soltou e apertou de novo com o mesmo dedo).
    antes = {int(p["id"]): p for p in base["cozido"]}
    for ponteiro in atual["cozido"]:
        velho = antes.get(int(ponteiro["id"]))
        if velho is not None and _distancia(ponteiro, velho) > LIMITE_DO_DEDO_MOVIDO:
            return ponteiro
    return None


def capturar_toque(
    serial: str,
    adb: str,
    executar: Callable[..., tuple[int, str, str]],
    *,
    tela: dict[str, Any] | None = None,
    dormir: Callable[[float], None] = time.sleep,
    relogio: Callable[[], float] = time.monotonic,
    espera: float = 25.0,
    intervalo: float = INTERVALO_DA_LEITURA,
    parado: float = DEDO_PARADO,
    prazo_da_leitura: int = 8,
) -> dict[str, Any]:
    """Espera um toque **novo** do dono e devolve onde o dedo encostou.

    O aparelho é lido várias vezes até aparecer um dedo que não estava na leitura
    de base. O ponto é o **último** lugar onde esse dedo esteve: num botão, é
    onde ele apertou; no direcional, é onde ele parou depois de arrastar. A
    leitura acaba quando o dedo solta ou fica parado por `parado` segundos.
    `inicio` é onde o dedo encostou e `arrasto` é o caminho até o ponto — é o
    que o analógico precisa (centro e borda).

    Como o `dumpsys input` só publica o toque **enquanto o dedo está na tela**
    (depois de soltar, `pointerCount=0`), um toque rápido demais pode passar
    entre duas leituras — a mensagem de erro diz isso ao dono.
    """
    argumentos = [adb, "-s", serial, "shell", "dumpsys", "input"]

    def ler() -> dict[str, Any]:
        try:
            _codigo, saida, _erro = executar(argumentos, timeout=prazo_da_leitura)
        except TypeError:
            _codigo, saida, _erro = executar(argumentos)
        except Exception as exc:  # noqa: BLE001 - o `adb` pode não existir, demorar ou falhar
            raise ToqueError(f"Não consegui ler o toque no aparelho: {exc}") from exc
        return ler_ultimo_toque(saida or "", tela=tela)

    base = ler()
    inicio = relogio()
    leituras = 1
    visto: dict[str, float] | None = None
    encostou: dict[str, float] | None = None
    visto_com: dict[str, Any] = base
    parado_desde = inicio
    while relogio() - inicio < espera:
        dormir(intervalo)
        atual = ler()
        leituras += 1
        dedo = _novo_dedo(atual, base)
        if dedo is None:
            if visto is not None:
                break  # soltou: o último ponto visto é o ponto
            continue
        agora = relogio()
        if visto is None or _distancia(dedo, visto) > TOLERANCIA_DO_PARADO:
            # Apareceu, ou se mexeu: o ponto é este e o relógio do parado zera.
            if encostou is None:
                # A primeira leitura em que o dedo aparece — para o analógico,
                # é o centro; o `visto` final é a borda.
                encostou = dict(dedo)
            parado_desde = agora
            visto = dict(dedo)
            visto_com = atual
        elif agora - parado_desde >= parado:
            break
    if visto is None:
        raise ToqueError(
            f"Não vi nenhum toque novo em {espera:.0f} s. Toque no botão do jogo e "
            "**segure por um segundo** (o aparelho só me conta o toque enquanto o "
            "dedo está na tela), depois tente de novo."
        )

    largura, altura, giro = int(visto_com["largura"]), int(visto_com["altura"]), int(visto_com["giro"])
    x, y = para_logica(visto["x"], visto["y"], giro, largura, altura)
    if not dentro_da_tela(x, y, largura, altura, folga=2):
        raise ToqueError(
            f"O toque apareceu em ({visto['x']:.0f}, {visto['y']:.0f}) no espaço da tela "
            f"em pé, e isso não cabe na tela de agora ({largura}×{altura}, giro {giro}°). "
            "Não vou chutar um ponto: me mande a saída de `adb shell dumpsys input`."
        )
    x = min(max(x, 0), largura - 1)
    y = min(max(y, 0), altura - 1)
    # Onde o dedo **encostou** (a primeira leitura em que ele aparece), no mesmo
    # espaço da tela de agora. Num botão é o próprio ponto; no analógico é o
    # centro, e o `arrasto` diz até onde ele foi.
    if encostou is None:
        encostou = visto
    ix, iy = para_logica(encostou["x"], encostou["y"], giro, largura, altura)
    ix = min(max(ix, 0), largura - 1)
    iy = min(max(iy, 0), altura - 1)
    return {
        "ok": True,
        "x": x,
        "y": y,
        "fx": round(x / max(1, largura - 1), 4),
        "fy": round(y / max(1, altura - 1), 4),
        "inicio": {
            "x": ix,
            "y": iy,
            "fx": round(ix / max(1, largura - 1), 4),
            "fy": round(iy / max(1, altura - 1), 4),
        },
        "arrasto": {
            "dx": x - ix,
            "dy": y - iy,
            "distancia": round(math.hypot(x - ix, y - iy), 1),
        },
        "tela": {"largura": largura, "altura": altura, "giro": giro},
        "dispositivo": str(visto_com["dispositivo"]),
        "natural": {"x": float(visto["x"]), "y": float(visto["y"])},
        "leituras": leituras,
        "esperou_s": round(relogio() - inicio, 2),
    }
