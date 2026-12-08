"""O celular fora da mesma rede Wi-Fi.

Pedido do dono (0.103.0): *"conseguir manter a conexão mesmo sem estar na mesma
rede"*.

O que atravessa a internet é um **túnel**. O `adb` fala com o celular por
`IP:porta`; na mesma rede o mDNS anuncia o aparelho e o JARVIS acha sozinho,
fora dela não há mDNS nem rota. O caminho mais simples é o Tailscale (WireGuard
com o mesmo efeito): instalado no PC e no celular, na mesma conta, os dois
ganham um IP fixo da faixa `100.64.0.0/10` que se alcança de qualquer rede —
Wi-Fi de casa, 4G, hotel.

O que este módulo faz e o que não faz:

- **faz:** diz se o túnel está instalado e conectado neste PC, lista os
  aparelhos da rede do túnel e monta só os passos que faltam; conecta o `adb`
  no IP do túnel quando o dono informa a porta da Depuração sem fio.
- **não faz:** instalar o túnel (precisa da conta do dono e de permissão de
  administrador) nem adivinhar a porta da Depuração sem fio — ela só aparece
  na tela do aparelho e muda quando a depuração é desligada.
- **não promete:** o `adb` por túnel com o celular em 4G não foi rodado no
  aparelho do dono. O caminho do código é testado com dublês; a resposta leva
  esse limite junto.

Por que a porta vem do dono e o IP não: o IP do túnel o próprio Tailscale
informa (`tailscale status --json`); a porta é sorteada pelo Android e não
aparece em lugar nenhum do PC. Pedir "IP e porta" seria pedir duas coisas
quando uma basta.
"""
from __future__ import annotations

import ipaddress
import json
import os
import shutil
from typing import Any, Callable

from . import sem_fio

VERSAO = "0.103.0"

# O Tailscale entrega IPs da faixa CGNAT 100.64.0.0/10. Por isso um serial
# `100.x.y.z:porta` no `adb devices` é "celular alcançado por túnel", e não
# "celular na mesma rede" — é assim que o diagnóstico sabe o que já está de pé.
_FAIXA_DO_TUNEL = ipaddress.ip_network("100.64.0.0/10")

_CAMINHOS_NO_WINDOWS = (
    r"C:\Program Files\Tailscale\tailscale.exe",
    r"C:\Program Files (x86)\Tailscale\tailscale.exe",
)

Rodar = Callable[[list[str]], tuple[int, str, str]]

LIMITES = (
    "O `adb` por túnel com o celular em 4G **não foi rodado no seu aparelho**: "
    "aqui só o caminho do código foi testado, com dublês.",
    "A porta da Depuração sem fio muda quando ela é desligada ou o celular "
    "reinicia; se o `adb` recusar, confira a porta na tela do celular.",
    "Com o celular em 4G a taxa de quadros do espelho depende do sinal; se "
    "ficar lento, o espelho tem um perfil leve.",
)


def _eh_ip_de_tunel(host: str) -> bool:
    try:
        return ipaddress.ip_address(str(host).strip()) in _FAIXA_DO_TUNEL
    except ValueError:
        return False


def _caminho_do_tunel() -> str:
    """Onde está o `tailscale`. No Windows ele nem sempre entra no PATH."""
    achado = shutil.which("tailscale")
    if achado:
        return achado
    for caminho in _CAMINHOS_NO_WINDOWS:
        if os.path.exists(caminho):
            return caminho
    return ""


def _vazio(instalado: bool, motivo: str) -> dict[str, Any]:
    return {
        "instalado": instalado,
        "conectado": False,
        "estado": "",
        "ip_da_maquina": "",
        "nome": "",
        "aparelhos": [],
        "motivo": motivo,
    }


def _ip4(lista: Any) -> str:
    for item in lista or []:
        texto = str(item)
        if ":" not in texto:
            return texto
    return ""


def estado_do_tunel(*, rodar: Rodar | None = None, caminho: str | None = None) -> dict[str, Any]:
    """`tailscale status --json` lido com calma. Nunca levanta: devolve o motivo.

    `caminho` existe para o teste dizer onde está o executável sem depender do
    PATH da máquina que roda a suíte.
    """
    executavel = caminho if caminho is not None else _caminho_do_tunel()
    if not executavel:
        return _vazio(False, "O Tailscale não está instalado neste PC.")
    if rodar is None:
        from . import celular as _celular  # noqa: PLC0415 - import local evita ciclo

        def executor(argumentos: list[str]) -> tuple[int, str, str]:
            return _celular._rodar(argumentos, timeout=20)  # noqa: SLF001
    else:
        executor = rodar
    try:
        codigo, saida, erro = executor([executavel, "status", "--json"])
    except Exception as exc:  # noqa: BLE001 - diagnóstico não pode derrubar o pedido
        return _vazio(True, f"Não consegui falar com o Tailscale: {type(exc).__name__}: {exc}")
    if codigo != 0 or not (saida or "").strip():
        detalhe = ((erro or "") + (saida or "")).strip()
        return _vazio(True, detalhe[:300] or "O Tailscale não respondeu.")
    try:
        dados = json.loads(saida)
    except ValueError:
        return _vazio(True, "O Tailscale respondeu algo que não é JSON.")
    if not isinstance(dados, dict):
        return _vazio(True, "O Tailscale respondeu um JSON inesperado.")

    proprio = dados.get("Self") if isinstance(dados.get("Self"), dict) else {}
    estado = str(dados.get("BackendState") or "")
    aparelhos: list[dict[str, Any]] = []
    pares = dados.get("Peer") if isinstance(dados.get("Peer"), dict) else {}
    for par in pares.values():
        if not isinstance(par, dict):
            continue
        sistema = str(par.get("OS") or "")
        aparelhos.append(
            {
                "nome": str(par.get("HostName") or par.get("DNSName") or "").rstrip("."),
                "ip": _ip4(par.get("TailscaleIPs")),
                "online": bool(par.get("Online")),
                "sistema": sistema,
                "celular": sistema.lower() == "android",
            }
        )
    aparelhos.sort(key=lambda a: (not a["online"], a["nome"].lower()))
    conectado = estado == "Running"
    return {
        "instalado": True,
        "conectado": conectado,
        "estado": estado,
        "ip_da_maquina": _ip4(proprio.get("TailscaleIPs")),
        "nome": str(proprio.get("DNSName") or proprio.get("HostName") or "").rstrip("."),
        "aparelhos": aparelhos,
        "motivo": "" if conectado else f"O Tailscale está instalado, mas o estado dele é “{estado or 'desconhecido'}”.",
    }


def seriais_por_tunel(seriais: list[str] | tuple[str, ...]) -> list[str]:
    """Quais seriais do `adb devices` são IPs do túnel (`100.64.0.0/10`)."""
    achados = []
    for serial in seriais or []:
        texto = str(serial)
        host, _, _porta = texto.rpartition(":")
        if _eh_ip_de_tunel(host or texto):
            achados.append(texto)
    return achados


def montar_passos(tunel: dict[str, Any], *, ligado_por_tunel: bool) -> list[str]:
    """Só o que falta — na ordem em que o dono consegue fazer."""
    passos: list[str] = []
    if not tunel.get("instalado"):
        passos.append(
            "No PC: instale o Tailscale (tailscale.com) e entre na sua conta. É ele que "
            "cria o túnel; o JARVIS não instala porque precisa da sua conta e de "
            "permissão de administrador."
        )
    elif not tunel.get("conectado"):
        passos.append("No PC: abra o Tailscale e clique em Conectar — o túnel está instalado, mas desligado.")

    celulares = [a for a in tunel.get("aparelhos") or [] if a.get("celular")]
    if tunel.get("conectado") and not celulares:
        passos.append(
            "No celular: instale o Tailscale (Play Store), entre na **mesma conta** do "
            "PC e deixe o app conectado."
        )
    for celular in celulares:
        if not celular.get("online"):
            passos.append(
                f"No celular: o Tailscale está na rede do túnel como “{celular.get('nome') or '?'}”, "
                "mas está desconectado. Abra o app e conecte."
            )

    if not ligado_por_tunel:
        passos.append(
            "No celular: Ajustes → Opções do desenvolvedor → Depuração sem fio. A tela "
            "mostra um **Endereço IP e porta**; a porta é o que me falta (o IP do túnel "
            "eu já tenho)."
        )
        passos.append(
            "Depois me diga: “conecta no celular fora da rede na porta NNNNN” — eu rodo "
            "o `adb` por dentro do túnel e só respondo conectado quando o aparelho "
            "aparecer como `device`."
        )
    return passos


def _resumo(tunel: dict[str, Any], *, ligado_por_tunel: bool, seriais: list[str]) -> str:
    if not tunel.get("instalado"):
        return (
            "O túnel (Tailscale) ainda não está instalado neste PC. Fora da mesma rede é "
            "ele que faz o celular e o PC se enxergarem."
        )
    if not tunel.get("conectado"):
        return "O Tailscale está instalado neste PC, mas não está conectado."
    ip = tunel.get("ip_da_maquina") or "?"
    if ligado_por_tunel:
        return f"O celular já está conectado pelo túnel ({', '.join(seriais)}). O espelho funciona por aí."
    celulares = [a for a in tunel.get("aparelhos") or [] if a.get("celular")]
    if not celulares:
        return f"O túnel está conectado neste PC (IP {ip}), mas nenhum celular entrou nele ainda."
    online = [a for a in celulares if a.get("online")]
    if not online:
        return f"O túnel está conectado neste PC (IP {ip}), mas o celular está desconectado dele."
    alvo = online[0]
    return (
        f"O túnel está de pé e o celular “{alvo.get('nome') or '?'}” está online nele "
        f"(IP {alvo.get('ip') or '?'}). Falta o `adb`: me diga a porta da Depuração sem fio."
    )


def diagnosticar(
    *,
    rodar: Rodar | None = None,
    seriais: list[str] | tuple[str, ...] = (),
    caminho: str | None = None,
) -> dict[str, Any]:
    """Retrato do túnel + o que falta, sem tocar em nada."""
    tunel = estado_do_tunel(rodar=rodar, caminho=caminho)
    por_tunel = seriais_por_tunel(seriais)
    return {
        "ok": bool(tunel.get("conectado")),
        "resumo": _resumo(tunel, ligado_por_tunel=bool(por_tunel), seriais=por_tunel),
        "tunel": tunel,
        "ligado_por_tunel": bool(por_tunel),
        "seriais_por_tunel": por_tunel,
        "passos": montar_passos(tunel, ligado_por_tunel=bool(por_tunel)),
        "limites": list(LIMITES),
    }


def _escolher_aparelho(tunel: dict[str, Any], *, nome: str, ip: str) -> tuple[dict[str, Any] | None, str]:
    aparelhos = [a for a in tunel.get("aparelhos") or [] if a.get("ip")]
    if ip:
        alvo = next((a for a in aparelhos if a["ip"] == ip.strip()), None)
        if alvo is None:
            return None, f"O IP {ip} não está na rede do túnel. Os IPs que eu vejo: " + ", ".join(a["ip"] for a in aparelhos) + "."
        return alvo, ""
    if nome:
        alvo = next((a for a in aparelhos if a["nome"].lower() == nome.strip().lower()), None)
        if alvo is None:
            return None, f"Não achei “{nome}” na rede do túnel. Os aparelhos: " + ", ".join(a["nome"] for a in aparelhos) + "."
        return alvo, ""
    celulares = [a for a in aparelhos if a.get("celular")]
    if len(celulares) == 1:
        return celulares[0], ""
    if not celulares:
        return None, "Nenhum celular (Android) está na rede do túnel. Instale o Tailscale no celular e entre na mesma conta."
    return None, "Há mais de um celular na rede do túnel: " + ", ".join(a["nome"] for a in celulares) + ". Me diga qual."


def conectar(
    *,
    porta: int,
    nome: str = "",
    ip: str = "",
    rodar: Rodar | None = None,
    caminho: str | None = None,
) -> dict[str, Any]:
    """`adb connect <IP do túnel>:<porta>` — só responde `ok` com o aparelho `device`."""
    tunel = estado_do_tunel(rodar=rodar, caminho=caminho)
    base = {"tunel": tunel, "limites": list(LIMITES)}
    if not tunel.get("instalado") or not tunel.get("conectado"):
        return {
            **base,
            "ok": False,
            "motivo": tunel.get("motivo") or "O túnel não está conectado neste PC.",
            "passos": montar_passos(tunel, ligado_por_tunel=False),
        }
    try:
        numero = int(porta)
    except (TypeError, ValueError):
        numero = 0
    if not 1 <= numero <= 65535:
        return {
            **base,
            "ok": False,
            "motivo": "Me falta a porta da Depuração sem fio do celular (um número de 1 a 65535).",
            "passos": montar_passos(tunel, ligado_por_tunel=False),
        }
    alvo, problema = _escolher_aparelho(tunel, nome=nome, ip=ip)
    if alvo is None:
        return {**base, "ok": False, "motivo": problema, "passos": montar_passos(tunel, ligado_por_tunel=False)}
    if not alvo.get("online"):
        return {
            **base,
            "ok": False,
            "motivo": f"O aparelho “{alvo.get('nome') or '?'}” está na rede do túnel, mas o Tailscale dele está desconectado.",
            "passos": montar_passos(tunel, ligado_por_tunel=False),
        }
    endereco = f"{alvo['ip']}:{numero}"
    resultado = sem_fio.conectar(endereco=endereco, rodar=rodar)
    if resultado.get("ok"):
        return {
            **base,
            "ok": True,
            "serial": resultado.get("serial", endereco),
            "endereco": endereco,
            "aparelho": alvo.get("nome") or "",
            "resumo": (
                f"Conectado pelo túnel: {endereco}. O espelho e as skills do celular "
                "funcionam por aí, sem o celular estar no mesmo Wi-Fi."
            ),
        }
    return {
        **base,
        "ok": False,
        "endereco": endereco,
        "motivo": str(resultado.get("motivo") or "O adb não confirmou a conexão."),
        "dica": (
            "Confirme na tela do celular se apareceu um pedido para autorizar este PC e "
            "se a Depuração sem fio continua ligada. A porta muda quando ela é "
            "desligada ou o celular reinicia."
        ),
    }
