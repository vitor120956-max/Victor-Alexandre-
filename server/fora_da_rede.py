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

# 0.103.1 — o dono perguntou "para que serve, como aceitar e como ter permissão
# permanente", e depois viu "plano gratuito limitado a 1 hora" em algum lugar.
# A resposta do JARVIS passou a trazer o passo a passo e o que o plano gratuito
# realmente limita — para ele não precisar sair do JARVIS para saber.
#
# O que está aqui vem da página de preços e da documentação do Tailscale
# (consultadas em 12/2026), não de teste: o túnel não foi instalado neste PC.
PLANO_GRATUITO = (
    "O plano pessoal do Tailscale é gratuito e **sem limite de tempo**: na página de "
    "preços a própria Tailscale escreve “Free forever”.",
    "**Não existe limite de 1 hora.** Os “1.000 minutos por mês” do plano gratuito são "
    "só para recursos efêmeros (robôs de CI/CD e pods do Kubernetes, coisas de vida "
    "curta). PC e celular são aparelhos de usuário: ilimitados e gratuitos.",
    "Entre com **Gmail** (ou outra conta pessoal). E-mail de domínio próprio é tratado "
    "como uso comercial e começa um teste de 14 dias.",
)

PERMANENTE = (
    "No PC: botão direito no ícone do Tailscale → "
    "Preferences → **Run unattended** → Yes. E em login.tailscale.com → Machines → os "
    "três pontinhos do PC → **Disable key expiry** (a chave expira em 180 dias e "
    "pediria login de novo).",
    "No celular (o Samsung fecha apps em segundo plano): Ajustes → Aplicativos → "
    "Tailscale → Bateria → **Sem restrições**; Ajustes → "
    "Bateria → Limites de uso em segundo plano → **Apps que nunca entram em suspensão** "
    "→ + → Tailscale; Ajustes → Conexões → Mais configurações de conexão → VPN → "
    "engrenagem do Tailscale → ligue **VPN sempre ativa**. Não ligue “Bloquear conexões "
    "sem VPN”: se o Tailscale cair, o celular fica sem internet.",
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
            "No PC: baixe o instalador em tailscale.com/download/windows e abra. O Windows "
            "pergunta se pode fazer alterações: clique em **Sim** — é a permissão de "
            "administrador, e ele só pede nessa hora. Depois, botão direito no ícone do "
            "Tailscale perto do relógio → **Log in** → entre com sua conta Google (ou outra "
            "conta pessoal). O JARVIS não instala: quem clica Sim e quem entra na conta é você."
        )
    elif not tunel.get("conectado"):
        passos.append("No PC: abra o Tailscale e clique em Conectar — o túnel está instalado, mas desligado.")

    celulares = [a for a in tunel.get("aparelhos") or [] if a.get("celular")]
    # 0.103.1 — o passo do celular aparece mesmo com o PC ainda sem túnel: o dono
    # pode instalar nos dois em qualquer ordem, e a ordem não é o que importa.
    if not celulares:
        passos.append(
            "No celular: Play Store → procure **Tailscale** → instale e abra → Get Started. "
            "O Android pergunta se o Tailscale pode configurar uma VPN: toque em "
            "**OK/Permitir** (ele só pergunta uma vez). Toque em **Sign in with Google** — "
            "a **mesma conta** do PC."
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


def _mensagem(cabecalho: str, passos: list[str], *, conectado: bool) -> str:
    """O texto que vai para o chat.

    O `formatar_resultado` do agente mostra o texto longo de `mensagem` e
    ignora lista e dicionário: sem esta chave, o dono perguntava "celular fora
    da rede" e recebia só `ok: não` — os passos nunca chegavam na tela.
    """
    partes = [cabecalho]
    if passos:
        partes.append("O que falta:\n" + "\n".join(f"{indice}. {passo}" for indice, passo in enumerate(passos, 1)))
    if not conectado:
        partes.append("Para o túnel ficar sempre ligado:\n" + "\n".join(f"• {item}" for item in PERMANENTE))
        partes.append("Sobre o plano gratuito:\n" + "\n".join(f"• {item}" for item in PLANO_GRATUITO))
    partes.append("O que não foi testado:\n" + "\n".join(f"• {item}" for item in LIMITES))
    return "\n\n".join(partes)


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
    resumo = _resumo(tunel, ligado_por_tunel=bool(por_tunel), seriais=por_tunel)
    passos = montar_passos(tunel, ligado_por_tunel=bool(por_tunel))
    return {
        "ok": bool(tunel.get("conectado")),
        "resumo": resumo,
        "mensagem": _mensagem(resumo, passos, conectado=bool(por_tunel)),
        "tunel": tunel,
        "ligado_por_tunel": bool(por_tunel),
        "seriais_por_tunel": por_tunel,
        "passos": passos,
        "permanente": list(PERMANENTE),
        "sobre_o_plano": list(PLANO_GRATUITO),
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
    base = {
        "tunel": tunel,
        "permanente": list(PERMANENTE),
        "sobre_o_plano": list(PLANO_GRATUITO),
        "limites": list(LIMITES),
    }
    if not tunel.get("instalado") or not tunel.get("conectado"):
        motivo = tunel.get("motivo") or "O túnel não está conectado neste PC."
        passos = montar_passos(tunel, ligado_por_tunel=False)
        return {
            **base,
            "ok": False,
            "motivo": motivo,
            "passos": passos,
            "mensagem": _mensagem(motivo, passos, conectado=False),
        }
    try:
        numero = int(porta)
    except (TypeError, ValueError):
        numero = 0
    if not 1 <= numero <= 65535:
        motivo = "Me falta a porta da Depuração sem fio do celular (um número de 1 a 65535)."
        passos = montar_passos(tunel, ligado_por_tunel=False)
        return {
            **base,
            "ok": False,
            "motivo": motivo,
            "passos": passos,
            "mensagem": _mensagem(motivo, passos, conectado=False),
        }
    alvo, problema = _escolher_aparelho(tunel, nome=nome, ip=ip)
    if alvo is None:
        passos = montar_passos(tunel, ligado_por_tunel=False)
        return {
            **base,
            "ok": False,
            "motivo": problema,
            "passos": passos,
            "mensagem": _mensagem(problema, passos, conectado=False),
        }
    if not alvo.get("online"):
        motivo = f"O aparelho “{alvo.get('nome') or '?'}” está na rede do túnel, mas o Tailscale dele está desconectado."
        passos = montar_passos(tunel, ligado_por_tunel=False)
        return {
            **base,
            "ok": False,
            "motivo": motivo,
            "passos": passos,
            "mensagem": _mensagem(motivo, passos, conectado=False),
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
    motivo = str(resultado.get("motivo") or "O adb não confirmou a conexão.")
    dica = (
        "Confirme na tela do celular se apareceu um pedido para autorizar este PC e "
        "se a Depuração sem fio continua ligada. A porta muda quando ela é "
        "desligada ou o celular reinicia."
    )
    return {
        **base,
        "ok": False,
        "endereco": endereco,
        "motivo": motivo,
        "dica": dica,
        "mensagem": _mensagem(f"{motivo}\n\n{dica}", [], conectado=False),
    }
    return {}
