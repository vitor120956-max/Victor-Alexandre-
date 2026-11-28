"""Quem está na sua rede — e quem não devia estar. Sem senha de roteador.

Pedido do dono (0.95.13): *“e se eu pegar o usuário e senha no roteador e passar,
até para o caso de eu pedir para que ele melhore minha internet ou verificar
dispositivos indesejáveis?”*

**A senha do roteador não é necessária para quase nada disso** — e é por isso que
este módulo existe sem ela. Tudo o que responde “tem alguém estranho na minha
rede?” está disponível de dentro do PC, com leitura só:

- a **tabela ARP** do sistema (`arp -a`) lista IP e MAC de quem conversou;
- o **prefixo do fabricante** (os 3 primeiros bytes do MAC) diz que tipo de
  aparelho é: Samsung, Apple, Intel, Xiaomi, impressora, câmera;
- o **nome do host** (quando o roteador publica no DNS local) diz o resto;
- e o cruzamento com os aparelhos **que você conhece** separa o esperado do resto.

O que **não** dá para fazer sem a senha, e é honesto dizer: mudar canal do Wi-Fi,
ver quem o roteador tem na lista de DHCP (inclui aparelho desligado agora), e
bloquear alguém. Para isso a senha serve — e aí a conversa é outra, tratada
abaixo.

## Sobre a senha do roteador

O JARVIS **não** guarda usuário e senha de roteador. Não é excesso de zelo: o
`.env` deste projeto é lido por todas as skills, fica em texto puro no disco e
vai junto no backup do pendrive. Uma senha de administração de rede ali é a
chave de tudo — quem lê o arquivo muda o DNS da sua casa e passa a ver todo o
tráfego.

O caminho que o projeto já usa para credencial é outro: o **token de uso único**,
que vale por minutos e para uma ação. Para o roteador dá para fazer o mesmo —
a senha vai numa chamada só, não é gravada, e o resultado é o retrato. Isso é
projeto para quando você pedir de verdade.
"""
from __future__ import annotations

import re
from typing import Any

from . import celular

# Prefixos de MAC (OUI) por tipo. Lista curta e assumidamente incompleta: serve
# para dizer "provavelmente é um celular Samsung", não para provar fabricante.
# Inventário completo são 30 mil entradas; aqui ficam as que aparecem em casa.
_FABRICANTES: dict[str, tuple[str, str]] = {
    "samsung": ("Samsung", "celular/TV"),
    "apple": ("Apple", "iPhone/Mac"),
    "intel": ("Intel", "PC/notebook"),
    "xiaomi": ("Xiaomi", "celular"),
    "motorola": ("Motorola", "celular"),
    "lg": ("LG", "TV/celular"),
    "sony": ("Sony", "console/TV"),
    "microsoft": ("Microsoft", "Xbox/PC"),
    "tp-link": ("TP-Link", "roteador/repetidor"),
    "espressif": ("Espressif", "lâmpada/tomada smart"),
    "tuya": ("Tuya", "lâmpada/tomada smart"),
    "amazon": ("Amazon", "Echo/Fire"),
    "google": ("Google", "Chromecast/Nest"),
    "raspberry": ("Raspberry Pi", "computador pequeno"),
    "broadcom": ("Broadcom", "placa de rede"),
}

# Faixas de OUI conhecidas (prefixo do MAC, sem separador, minúsculo).
# Curta de propósito: só o que muda a leitura em rede doméstica.
_OUIS: dict[str, str] = {
    "0012fb": "samsung", "001632": "samsung", "002119": "samsung", "0021d1": "samsung",
    "3423ba": "samsung", "38aa3c": "samsung", "503237": "samsung", "5c0a5b": "samsung",
    "781fdb": "samsung", "78abbb": "samsung", "8c7712": "samsung", "8c71f8": "samsung",
    "a02195": "samsung", "b479a7": "samsung", "c0bdd1": "samsung", "c819f7": "samsung",
    "d022be": "samsung", "d857ef": "samsung", "dc7144": "samsung", "e8508b": "samsung",
    "f409d8": "samsung", "f49f54": "samsung",
    "3c22fb": "apple", "a4c361": "apple", "f0766f": "apple", "dc2b2a": "apple",
    "001b63": "apple", "acbc32": "apple", "04d3cf": "apple",
    "3c7c3f": "intel", "8c1645": "intel", "a4bb6d": "intel", "e4a471": "intel",
    "64cc2e": "xiaomi", "78a183": "xiaomi", "f0b429": "xiaomi", "2c3ae8": "xiaomi",
    "f8a45f": "motorola", "c0e434": "motorola", "d43a2c": "motorola",
    "001e75": "lg", "c4366c": "lg", "a816b2": "lg", "10f96f": "lg",
    "0013a9": "sony", "fc0fe6": "sony", "78524c": "sony",
    "0017fa": "microsoft", "7c1e52": "microsoft", "c83f26": "microsoft",
    "50c7bf": "tp-link", "a42bb0": "tp-link", "b0be76": "tp-link",
    "24a160": "espressif", "3c6105": "espressif", "84f3eb": "espressif",
    "d8f15b": "espressif", "a020a6": "espressif",
    "00124b": "tuya", "68c63a": "tuya", "d4f547": "tuya",
    "f0272d": "amazon", "74c246": "amazon", "44650d": "amazon", "38f73d": "amazon",
    "f4f5d8": "google", "3c5ab4": "google", "a47733": "google", "f4f5e8": "google",
    "b827eb": "raspberry", "dc:a6:32": "raspberry", "e45f01": "raspberry",
    "001018": "broadcom", "b4b676": "broadcom",
}

# Nomes de host que não deixam dúvida. Minúsculo, por trecho.
_PISTAS_DE_NOME: tuple[tuple[str, str], ...] = (
    ("android", "celular Android"),
    ("galaxy", "celular Samsung"),
    ("iphone", "iPhone"),
    ("ipad", "iPad"),
    ("desktop-", "PC Windows"),
    ("laptop-", "notebook Windows"),
    ("raspberrypi", "Raspberry Pi"),
    ("chromecast", "Chromecast"),
    ("echo", "Amazon Echo"),
    ("firetv", "Fire TV"),
    ("printer", "impressora"),
    ("impressora", "impressora"),
    ("cam", "câmera"),
    ("camera", "câmera"),
    ("tv", "TV"),
    ("roku", "Roku"),
    ("playstation", "PlayStation"),
    ("xbox", "Xbox"),
    ("switch", "Nintendo Switch"),
)


def _mac_limpo(mac: str) -> str:
    return re.sub(r"[^0-9a-f]", "", (mac or "").lower())


def _fabricante(mac: str) -> tuple[str, str]:
    """(fabricante, tipo) pelo OUI — vazio quando não sei. Não inventa."""
    chave = _mac_limpo(mac)[:6]
    if not chave:
        return "", ""
    nome = _OUIS.get(chave)
    if not nome:
        return "", ""
    rotulo, tipo = _FABRICANTES.get(nome, (nome.title(), "dispositivo"))
    return rotulo, tipo


def _tipo_pelo_nome(nome: str) -> str:
    baixo = (nome or "").lower()
    for pista, tipo in _PISTAS_DE_NOME:
        if pista in baixo:
            return tipo
    return ""


def classificar(dispositivo: dict[str, Any]) -> dict[str, Any]:
    """O que dá para dizer deste aparelho **sem** senha do roteador."""
    fabricante, tipo_fabricante = _fabricante(dispositivo.get("mac", ""))
    tipo = _tipo_pelo_nome(dispositivo.get("nome", "")) or tipo_fabricante
    incerto = not fabricante and not tipo
    return {
        **dispositivo,
        "fabricante": fabricante,
        "tipo": tipo,
        "certeza": "baixa" if incerto else ("nome" if _tipo_pelo_nome(dispositivo.get("nome", "")) else "mac"),
    }


def _mac_valido(mac: str) -> bool:
    limpo = _mac_limpo(mac)
    if len(limpo) != 12:
        return False
    # MAC aleatório (privacidade do iOS/Android) tem o segundo bit do primeiro
    # octeto ligado. Ele muda a cada rede — não serve para reconhecer o aparelho
    # amanhã, e é importante dizer isso em vez de tratá-lo como intruso.
    return limpo not in {"000000000000", "ffffffffffff"}


def _mac_aleatorio(mac: str) -> bool:
    limpo = _mac_limpo(mac)
    if len(limpo) != 12:
        return False
    try:
        primeiro = int(limpo[:2], 16)
    except ValueError:
        return False
    return bool(primeiro & 0b10)


def avaliar(
    *,
    conhecidos: list[str] | None = None,
    varrer: bool = True,
    rodar=None,
) -> dict[str, Any]:
    """Quem está na rede, o que é cada um, e quem não estava na lista.

    `conhecidos` é a lista de MACs (ou IPs) que o dono reconhece — o celular
    dele, o PC, a TV. Quem estiver na rede e **não** estiver ali é sinalizado,
    com a ressalva de que MAC aleatório muda e aparelho novo em casa é normal.

    Tudo o que esta função faz é **ler**: `arp -a` e, opcionalmente, a varredura
    que já existe em `celular.rede`. Nenhum pacote de dados, nenhum login.
    """
    if not varrer:
        return {"executado": False, "motivo": "Varredura desligada por pedido."}
    retrato = celular.rede(rodar=rodar)
    if not retrato.get("executado"):
        return {
            "executado": False,
            "motivo": retrato.get("motivo") or "Não consegui ler a rede.",
            "sobre_roteador": sobre_a_senha(),
        }
    dispositivos = []
    for host in retrato.get("hosts", []):
        item = {
            "ip": host.get("ip", ""),
            "mac": host.get("mac", ""),
            "nome": host.get("nome", ""),
            "portas": host.get("portas", []),
        }
        item = classificar(item)
        item["mac_aleatorio"] = _mac_aleatorio(item["mac"])
        dispositivos.append(item)

    chaves_conhecidas = {_mac_limpo(c) for c in (conhecidos or []) if c}
    ips_conhecidos = {c for c in (conhecidos or []) if c and "." in c}
    for item in dispositivos:
        if not chaves_conhecidas and not ips_conhecidos:
            item["situacao"] = "não classificado"
        elif _mac_limpo(item["mac"]) in chaves_conhecidas or item["ip"] in ips_conhecidos:
            item["situacao"] = "conhecido"
        elif item["mac_aleatorio"]:
            # Não é intruso: é o celular de alguém com privacidade de Wi-Fi, que
            # troca o MAC a cada rede. Acusar aqui seria o falso positivo clássico.
            item["situacao"] = "mac aleatório (privacidade do aparelho)"
        else:
            item["situacao"] = "**desconhecido**"

    desconhecidos = [d for d in dispositivos if d["situacao"] == "**desconhecido**"]
    return {
        "executado": True,
        "rede": retrato.get("rede", ""),
        "pc": retrato.get("pc", ""),
        "dispositivos": dispositivos,
        "desconhecidos": desconhecidos,
        "resumo": _resumo(dispositivos, desconhecidos),
        "sobre_roteador": sobre_a_senha(),
    }


def _resumo(dispositivos: list[dict[str, Any]], desconhecidos: list[dict[str, Any]]) -> str:
    if not dispositivos:
        return "Nenhum dispositivo respondeu na rede local."
    partes = [f"{len(dispositivos)} dispositivo(s) na rede."]
    if desconhecidos:
        partes.append(
            f"{len(desconhecidos)} não bateram com a sua lista — confira antes de "
            "tratar como intruso: celular com MAC aleatório e aparelho novo aparecem assim."
        )
    else:
        partes.append("Nenhum fora da sua lista." if desconhecidos is not None else "")
    return " ".join(p for p in partes if p)


def sobre_a_senha() -> dict[str, Any]:
    """Por que a senha do roteador não entra no `.env`, e o que daria para fazer."""
    return {
        "sem_senha_da_para": [
            "ver quem está na rede agora, com IP, MAC e tipo de aparelho;",
            "reconhecer Samsung, Apple, PC, TV, câmera e lâmpada smart pelo MAC;",
            "comparar com uma lista de aparelhos seus e apontar os que sobram;",
            "medir a qualidade da sua conexão (velocidade, latência, perda) — skill própria.",
        ],
        "sem_senha_nao_da": [
            "ver aparelho que está **desligado** agora (só a lista de DHCP do roteador tem);",
            "mudar canal do Wi-Fi ou a senha;",
            "bloquear um aparelho;",
            "ver o nome que o roteador deu a cada um, quando ele não publica no DNS local.",
        ],
        "por_que_nao_guardar": (
            "O `.env` é lido por todas as skills, fica em texto puro e vai no backup. "
            "Uma senha de administração do roteador ali dá a quem lê o arquivo o poder "
            "de mudar o DNS da casa e ver todo o tráfego. O projeto já tem o padrão "
            "certo para credencial: token de uso único, que vale minutos e para uma ação."
        ),
        "caminho_se_quiser": (
            "Se você pedir, dá para fazer: a senha vai numa chamada só, não é gravada, "
            "e o JARVIS devolve o retrato do roteador. Isso é um projeto à parte, com "
            "a decisão sobre qual roteador e qual login."
        ),
    }


def em_texto(avaliacao: dict[str, Any]) -> str:
    if not avaliacao.get("executado"):
        return f"Não consegui ver a rede: {avaliacao.get('motivo', '')}"
    linhas = [avaliacao["resumo"], ""]
    for item in avaliacao["dispositivos"]:
        tipo = f" — {item['tipo']}" if item.get("tipo") else ""
        nome = f" ({item['nome']})" if item.get("nome") else ""
        linhas.append(
            f"  {item['ip']:15} {item['mac'] or '(sem mac)'} {item['situacao']}{tipo}{nome}"
        )
    if avaliacao.get("desconhecidos"):
        linhas.append("")
        linhas.append("O que fazer com um desconhecido:")
        linhas.append("  1. veja o tipo — impressora e lâmpada smart costumam ser delas mesmas;")
        linhas.append("  2. se o MAC é aleatório, é celular de alguém com privacidade ligada;")
        linhas.append("  3. com a senha do roteador você bloqueia; sem ela, trocar a senha do Wi-Fi")
        linhas.append("     derruba todos e você reconecta os seus um por um.")
    return "\n".join(linhas)
