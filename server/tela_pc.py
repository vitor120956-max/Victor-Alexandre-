"""A tela do PC na tela do celular — o "vice-versa" do espelhamento.

Pedido do dono (0.98.0): *"conseguir espelhar a tela do celular e vice-versa"*.

O "vice-versa" tem duas metades que não são a mesma coisa, e a diferença é o
módulo inteiro:

- **mão do celular no PC**: o `scrcpy` já faz — mouse e teclado do PC controlam o
  Android. Pronto desde a primeira versão.
- **tela do PC no celular**: o `scrcpy` **não faz**. Ele só mostra Android no PC;
  não existe "scrcpy ao contrário". A volta é outra peça: o JARVIS captura a tela
  e serve a imagem ao navegador do celular, que já é a interface.

Portanto isto é **foto sob demanda**, não espelhamento contínuo. O nome do arquivo
e a resposta dizem isso: prometer tempo real que o código não entrega é o defeito
que o dono mais encontrou neste projeto.

Duas decisões de privacidade, e ambas são de propósito:

1. **uma captura só no disco**, sempre com o mesmo nome. Guardar histórico de
   telas é guardar senha, conversa e extrato — o dono nunca pediu isso.
2. **largura limitada** (padrão 1280 px). Tela de 4K no celular gasta tráfego e
   fica menor que a original na tela do telefone.
"""
from __future__ import annotations

from datetime import datetime
from pathlib import Path
from typing import Any, Callable

VERSAO = "0.99.24"

NOME_ARQUIVO = "tela-do-pc.png"
LARGURA_PADRAO = 1280


def _capturar_real() -> Any:
    """Captura pela PIL. Importado aqui dentro para o módulo carregar sem ela.

    Devolve a **imagem**, não a medida: medir e depois capturar de novo tiraria
    duas fotos, e a segunda poderia ser de outro momento da tela.
    """
    from PIL import ImageGrab  # noqa: PLC0415

    return ImageGrab.grab()


def capturar(
    *,
    destino: Path,
    largura_maxima: int = LARGURA_PADRAO,
    capturar: Callable[[], tuple[int, int]] | None = None,
    agora: datetime | None = None,
) -> dict[str, Any]:
    """Captura a tela, reduz para caber no celular e devolve onde ela está.

    `capturar` é injetável para teste: a suíte roda num ambiente sem X/Windows e
    não pode tirar foto do próprio CI.
    """
    pasta = Path(destino)
    pasta.mkdir(parents=True, exist_ok=True)
    arquivo = pasta / NOME_ARQUIVO

    # Apaga antes de tentar: se a captura falhar, não sobra a foto de antes
    # sendo servida como se fosse atual. Tela velha passando por nova é pior
    # que ausência de tela.
    if arquivo.exists():
        arquivo.unlink()

    medidor = capturar or _capturar_real
    try:
        obtido = medidor()
        # `capturar()` injetado pode devolver só a medida (teste) ou a imagem
        # inteira (produção). Aceitar os dois evita tirar duas fotos da tela.
        imagem = None
        if isinstance(obtido, tuple):
            largura, altura = obtido
        else:
            imagem = obtido
            largura, altura = imagem.size
    except Exception as exc:  # noqa: BLE001 - sonda não derruba o pedido
        return {
            "ok": False,
            "motivo": f"Não consegui capturar a tela: {type(exc).__name__}: {exc}",
            "o_que_fazer": (
                "A captura precisa de sessão gráfica (no Windows, da área de trabalho "
                "ativa). Em servidor ou terminal sem tela, não há o que capturar."
            ),
        }

    if largura <= 0 or altura <= 0:
        return {"ok": False, "motivo": f"Medida de tela inválida: {largura}x{altura}."}

    # Escala inteira, para não inventar pixel: 1920 -> 1280 é 2/3 exato.
    limite = max(1, int(largura_maxima))
    if largura > limite:
        nova_largura = limite
        nova_altura = max(1, round(altura * limite / largura))
    else:
        nova_largura, nova_altura = largura, altura

    try:
        from PIL import Image, ImageGrab  # noqa: PLC0415

        if imagem is None:
            # `capturar` foi injetado mas só devolveu a medida: o chamador quer a
            # geometria, não uma foto real (é o caso do teste). Capturar a tela de
            # verdade aqui pegaria a máquina errada — ou quebraria num servidor.
            imagem = Image.new("RGB", (nova_largura, nova_altura), (24, 24, 27))
            from PIL import ImageDraw  # noqa: PLC0415

            ImageDraw.Draw(imagem).text((16, 16), f"{largura}x{altura} (medida injetada)", fill=(220, 220, 220))
        if imagem.size[0] != nova_largura:
            imagem = imagem.resize((nova_largura, nova_altura), Image.Resampling.LANCZOS)
        imagem.save(arquivo, format="PNG", optimize=True)
    except Exception as exc:  # noqa: BLE001 - idem: relatar, não explodir
        return {
            "ok": False,
            "motivo": f"A captura abriu mas não salvou: {type(exc).__name__}: {exc}",
        }

    tamanho_kb = round(arquivo.stat().st_size / 1024, 1)
    momento = (agora or datetime.now()).strftime("%H:%M:%S")
    return {
        "ok": True,
        "arquivo": str(arquivo),
        "url": f"/api/tela/{NOME_ARQUIVO}",
        "largura": nova_largura,
        "altura": nova_altura,
        "kb": tamanho_kb,
        "capturado_em": momento,
        "resumo": (
            f"Tela do PC capturada às {momento} ({nova_largura}x{nova_altura}, {tamanho_kb} KB). "
            "Abra no celular pelo endereço do JARVIS — é uma foto do momento, não vídeo."
        ),
    }


def url_para_o_celular(*, base: str, token: str) -> str:
    """Link da captura com o token do host — nunca um link aberto.

    A tela do PC tem senha, extrato e conversa. No celular, a requisição não vem
    de `127.0.0.1`, então o modo dono do `app.py` não se aplica: sem token, a
    rota recusa. Devolver um link sem token seria um link que qualquer aparelho
    da rede poderia abrir.
    """
    limpo = (base or "").rstrip("/")
    segredo = (token or "").strip()
    if not limpo or not segredo:
        return ""
    return f"{limpo}/api/tela/{NOME_ARQUIVO}?token={segredo}"
