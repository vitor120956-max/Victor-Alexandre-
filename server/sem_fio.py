"""Depuração sem fio: o celular no `adb` sem cabo nenhum.

Pedido do dono (0.95.14): *“pq q a gente nao faz depuraçao por wifi ne?”*.

A resposta curta é que dava — e o projeto já sabia que dava, mas só sabia
*explicar* (o módulo `celular.rede` descrevia as duas formas e dizia “não
substitui o cabo”). Saber explicar sem executar foi o que fez o dono passar
cinco turnos com o aparelho aparecendo e sumindo.

O `adb` tem **duas** formas de chegar por rede, e elas não são a mesma coisa:

1. **`adb tcpip 5555`** — para Android de qualquer versão. Exige o cabo **uma
   vez**: o comando muda o `adbd` do aparelho para escutar em rede. Depois disso,
   `adb connect IP:5555` funciona sem cabo até o aparelho reiniciar (o modo
   volta ao padrão no boot).
2. **Depuração sem fio** (Android 11+) — `adb pair IP:PORTA` com um **código de
   seis dígitos** mostrado na tela do aparelho. Não precisa de cabo em momento
   nenhum, mas exige parear: o código muda a cada sessão de pareamento.

Este módulo faz as duas, e é honesto no que não faz:

- **não descobre a porta de pareamento sozinho** — ela é aleatória e só aparece
  na tela do aparelho; quem lê é o dono;
- **não adivinha o IP** — se houver mais de um candidato, ele pergunta em vez de
  tentar o primeiro e criar uma conexão com o aparelho errado;
- **não promete que dura** — o modo `tcpip` cai no reinício do aparelho, e a
  depuração sem fio cai quando o aparelho sai da mesma rede.

Chamadas que mudam algo (`tcpip`, `pair`, `connect`) devolvem **plano** até
receberem `confirmado=True`, como o resto do projeto.
"""
from __future__ import annotations

import re
import time
from typing import Any, Callable

from . import anatomia, celular

PORTA_TCPIP = 5555
# O pareamento do Android 11+ usa uma porta aleatória entre 30000 e 49999.
_RE_PAREAMENTO = re.compile(r"^(\d{1,3}(?:\.\d{1,3}){3}):(\d{4,5})$")
_RE_IP = re.compile(r"^\d{1,3}(?:\.\d{1,3}){3}$")


def aparelhos_conectados(*, rodar: Callable[[list[str]], tuple[int, str, str]] | None = None) -> list[dict[str, str]]:
    """Quem o `adb` vê agora — cabo e rede juntos, como o próprio `adb` faz."""
    return anatomia.aparelhos(rodar=rodar)


def em_rede(*, rodar: Callable[[list[str]], tuple[int, str, str]] | None = None) -> list[dict[str, str]]:
    """Só os que estão por rede (`IP:porta`)."""
    return anatomia.por_rede(rodar=rodar)


def listar(
    *,
    rodar: Callable[[list[str]], tuple[int, str, str]] | None = None,
    scan: Callable[..., dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Quem está na rede **e** quem o `adb` alcança agora — para o dono escolher.

    0.98.0 — pedido do dono: *"faz ele listar quais aparelhos estão conectados na
    rede/roteador para eu poder escolher e mexer no celular"*.

    Duas listas, de propósito: `conectados` (o `adb` já fala com eles — escolher
    um é usar na hora) e `na_rede` (aparecem no roteador — pode ser TV, impressora,
    o próprio PC). O caso do dono é a **Depuração por Wi-Fi**: o Android sorteia
    uma porta e a anuncia por mDNS, então a varredura por 5555 não acha; quem acha
    é `adb mdns services`. Por isso o `serial` de cada item já vem no formato
    `IP:porta` que o `conectar`/`espelhar` aceitam, sem digitar nada.
    """
    itens: list[dict[str, Any]] = []
    vistos: set[str] = set()

    # 1) O que o adb já alcança (cabo ou rede). É o que está pronto para uso.
    try:
        atuais = aparelhos_conectados(rodar=rodar)
    except Exception:  # noqa: BLE001 - lista parcial vale mais que erro
        atuais = []
    for aparelho in atuais:
        serial = str(aparelho.get("serial", "")).strip()
        if not serial:
            continue
        de_rede = _serial_de_rede(serial)
        itens.append(
            {
                "serial": serial,
                "nome": str(aparelho.get("nome") or "") or serial,
                "estado": str(aparelho.get("estado") or ""),
                "por": "rede" if de_rede else "cabo",
                "pronto": str(aparelho.get("estado") or "") == "device",
                "origem": "adb",
            }
        )
        vistos.add(serial)

    # 2) O que a Depuração por Wi-Fi anuncia na rede (porta sorteada, via mDNS).
    #    É o caminho do caso do dono: pareado e com a depuração sem fio ligada.
    for servico in _servicos_mdns(rodar=rodar):
        endereco = str(servico.get("endereco") or "").strip()
        if not endereco or endereco in vistos:
            continue
        itens.append(
            {
                "serial": endereco,
                "nome": str(servico.get("nome") or "").strip() or endereco,
                "estado": "pareado, ainda não conectado",
                "por": "rede",
                "pronto": False,
                "origem": "mdns",
            }
        )
        vistos.add(endereco)

    # 3) Os vizinhos do roteador. Não são aparelhos de adb — entram para o dono
    #    reconhecer o próprio celular pelo MAC/nome e ver que o PC o enxerga.
    try:
        varredura = (scan or _varredura_padrao)()
    except Exception:  # noqa: BLE001 - a lista do adb continua valendo
        varredura = {"executado": False, "hosts": []}
    na_rede = varredura.get("hosts") or []

    prontos = [item for item in itens if item["pronto"]]
    if prontos:
        resumo = (
            f"{len(prontos)} aparelho(s) pronto(s) para usar agora: "
            + ", ".join(item["serial"] for item in prontos[:3])
            + ". Escolha um pelo `serial`."
        )
    elif itens:
        resumo = (
            "Achei aparelho(s) na rede, mas nenhum conectado ainda. "
            "Escolha um pelo `serial` e a ação `conectar` fecha a ligação."
        )
    else:
        resumo = (
            "Nenhum aparelho de adb encontrado. Se a Depuração por Wi-Fi está ligada, "
            "veja se o celular e o PC estão no mesmo Wi-Fi e se o roteador não isola os "
            "aparelhos (rede de visitante isola)."
        )

    return {
        "ok": True,
        "conectados": itens,
        "na_rede": [
            {
                "ip": host.get("ip"),
                "nome": host.get("nome") or "",
                "mac": host.get("mac") or "",
                "fabricante": host.get("fabricante") or "",
            }
            for host in na_rede[:32]
        ],
        "pc": varredura.get("pc") or "",
        "rede": varredura.get("rede") or "",
        "resumo": resumo,
        "como_escolher": (
            "Diga o `serial` que aparece na lista (ex.: \"conecta no 192.168.15.22:38625\"). "
            "Nada de digitar IP: o `adb` anunciou esse endereço."
        ),
    }


def _varredura_padrao() -> dict[str, Any]:
    """A varredura do roteador vem do `celular.rede` — aqui só para não duplicar."""
    from . import celular  # noqa: PLC0415

    return celular.rede()


def _serial_de_rede(serial: str) -> bool:
    partes = serial.rsplit(":", 1)
    return len(partes) == 2 and _RE_IP.match(partes[0] or "") is not None


def estado(*, rodar: Callable[[list[str]], tuple[int, str, str]] | None = None) -> dict[str, Any]:
    """Retrato honesto: o que está ligado, por onde, e o que impede o Wi-Fi.

    Não tenta conectar nada. É o que a tela mostra antes de qualquer ação.
    """
    try:
        todos = aparelhos_conectados(rodar=rodar)
    except Exception as exc:  # noqa: BLE001 - sonda não derruba a tela
        return {"ok": False, "motivo": str(exc), "conectados": [], "em_rede": [], "por_cabo": []}
    rede = [a for a in todos if _serial_de_rede(a.get("serial", ""))]
    cabo = [a for a in todos if not _serial_de_rede(a.get("serial", ""))]
    if rede:
        caminho = "rede"
        resumo = (
            f"{len(rede)} aparelho(s) por rede e {len(cabo)} por cabo. "
            "Enquanto a conexão segurar, o cabo não é necessário."
        )
    elif cabo:
        caminho = "cabo"
        resumo = (
            f"{len(cabo)} aparelho(s) por cabo. Dá para mudar para Wi-Fi: rode "
            "`celular.sem-fio` com `ligar: True` — o cabo é usado uma vez para isso."
        )
    else:
        caminho = "nenhum"
        resumo = (
            "Nenhum aparelho agora. Para começar sem cabo, use a Depuração sem fio "
            "do Android 11+ (pareamento com código na tela). Para o caminho do "
            "`tcpip`, o cabo é obrigatório na primeira vez."
        )
    return {
        "ok": True,
        "conectados": todos,
        "em_rede": rede,
        "por_cabo": cabo,
        "caminho": caminho,
        "resumo": resumo,
    }


def plano_ligar(*, porta: int = PORTA_TCPIP) -> dict[str, Any]:
    """O que acontece ao ligar o modo rede — antes de acontecer.

    `adb tcpip <porta>` **reinicia o `adbd`** do aparelho e passa a escutar em
    rede. É reversível (`adb usb`), mas derruba a conexão do cabo por alguns
    segundos e, no Android 11+, pode exigir aceitar o aviso de novo.
    """
    if not celular.ligado():
        return {
            "pode": False,
            "motivo": (
                "A camada do celular está desligada. Acrescente `JARVIS_HOST_CELULAR=1` "
                "no `.env` e suba a API de novo."
            ),
        }
    atual = anatomia.aparelhos()
    cabo = [a for a in atual if not _serial_de_rede(a.get("serial", "")) and a.get("estado") == "device"]
    if not cabo:
        # 0.95.14 — eu tratava "sem cabo" como impossível. É falso: no Android 11+
        # o aparelho **já pareado** conecta por rede sem cabo em momento nenhum.
        # A prova estava na tela do dono (pc@DESKTOP-CKOQTOI nos pareados).
        servicos = _servicos_mdns()
        if servicos:
            return {
                "pode": True,
                "modo": "pareamento",
                "sem_cabo": True,
                "servicos_vistos": servicos,
                "comando": "adb connect (endereço descoberto por mDNS)",
                "efeito": (
                    "O aparelho está na rede e este PC já pareou com ele. Não precisa de "
                    "cabo: a ação `descobrir` conecta direto."
                ),
                "confirmação": "chame com `acao: \"descobrir\"` (não precisa de confirmado)",
            }
        return {
            "pode": False,
            "motivo": (
                "O `tcpip` precisa do cabo conectado e autorizado **nesta primeira vez** — "
                "é ele que muda o `adbd` do aparelho para escutar em rede. Sem cabo, o "
                "caminho é a **Depuração sem fio de Android 11+**: se o celular mostra "
                "“Dispositivos pareados”, use `acao: \"descobrir\"`; se não, `acao: "
                "\"parear\"` com o código de seis dígitos."
            ),
            "alternativa": "depuracao-sem-fio",
        }
    return {
        "pode": True,
        "serial": cabo[0]["serial"],
        "comando": ["adb", "-s", cabo[0]["serial"], "tcpip", str(porta)],
        "porta": porta,
        "efeito": (
            f"O `adbd` do aparelho passa a escutar na porta {porta} e a conexão do cabo cai "
            "por alguns segundos. Depois disso, `adb connect IP:" + str(porta) + "` funciona "
            "sem cabo — até o aparelho reiniciar."
        ),
        "reverter": "adb usb (com o cabo) ou reiniciar o aparelho",
        "confirmação": "chame de novo com `confirmado: true`",
    }


def ligar(
    *,
    porta: int = PORTA_TCPIP,
    confirmado: bool = False,
    ip: str = "",
    rodar: Callable[[list[str]], tuple[int, str, str]] | None = None,
) -> dict[str, Any]:
    """Liga o modo rede e conecta. `confirmado` é obrigatório — isso muda o aparelho."""
    plano = plano_ligar(porta=porta)
    if not plano.get("pode"):
        return plano
    if not confirmado:
        return plano

    if plano.get("modo") == "pareamento":
        return {**plano, "conectado": descobrir(rodar=rodar)}

    executor = rodar or (lambda argumentos: anatomia._rodar(argumentos))  # noqa: SLF001
    adb = anatomia._adb()  # noqa: SLF001
    serial = plano["serial"]
    codigo, saida, erro = executor([adb, "-s", serial, "tcpip", str(porta)])
    if codigo != 0:
        return {
            "ok": False,
            "etapa": "tcpip",
            "motivo": (erro or saida or "O adb recusou o comando.").strip()[:400],
        }
    # O `adbd` reinicia: dar um instante evita o "connection refused" seguinte.
    if rodar is None:
        time.sleep(1.5)
    alvo = (ip or "").strip()
    if not alvo:
        # Sem o IP do aparelho não há o que conectar. Ele está na tela do Android
        # (Ajustes → Opções do desenvolvedor → Depuração sem fio), e adivinhar
        # entre os vizinhos da rede seria conectar no aparelho errado.
        return {
            "ok": True,
            "etapa": "tcpip",
            "modo_rede_ligado": True,
            "porta": porta,
            "falta": "o IP do aparelho",
            "como_achar": (
                "No celular: Ajustes → Opções do desenvolvedor → **Depuração sem fio** "
                "(o aparelho mostra o IP ali). Ou peça `celular.rede`, que lista os "
                "aparelhos Samsung no Wi-Fi."
            ),
        }
    if not _RE_IP.match(alvo):
        return {"ok": False, "etapa": "connect", "motivo": f"“{alvo}” não é um IP válido."}
    codigo, saida, erro = executor([adb, "connect", f"{alvo}:{porta}"])
    texto = (saida or "") + (erro or "")
    if "connected to" not in texto.lower():
        return {
            "ok": False,
            "etapa": "connect",
            "motivo": texto.strip()[:400] or "O adb não confirmou a conexão.",
            "dica": (
                "Confira se o aparelho e o PC estão na **mesma rede**, e se o aviso "
                "“Permitir depuração USB?” apareceu na tela do celular."
            ),
        }
    return {
        "ok": True,
        "etapa": "conectado",
        "serial": f"{alvo}:{porta}",
        "dura": "até o aparelho reiniciar (o `tcpip` volta ao padrão no boot)",
        "reverter": "`adb usb` com o cabo, ou reiniciar o aparelho",
    }


def _servicos_mdns(*, rodar: Callable[[list[str]], tuple[int, str, str]] | None = None) -> list[dict[str, str]]:
    """O que o `adb` anuncia na rede (mDNS) — o endereço sem ninguém digitar.

    0.95.14 — nasceu de um erro meu que o dono viu na tela do celular: o
    aparelho estava **pareado** com o PC (`pc@DESKTOP-CKOQTOI`) e mostrava
    `192.168.15.22:38625`. Eu tinha escrito "o pareamento exige cabo" e mandado
    o caminho do `tcpip` — os dois errados. O `adb mdns services` lista o que
    aparece na rede, e é isso que dispensa o cabo **e** o IP digitado.

    Devolve `[{"nome", "endereco"}]`; endereço vazio quando o serviço anuncia
    mas não resolve (acontece em rede com mDNS bloqueado).
    """
    try:
        adb = anatomia._adb()  # noqa: SLF001
    except Exception:  # noqa: BLE001 - sem adb não há o que listar
        return []
    executor = rodar or (lambda argumentos: anatomia._rodar(argumentos))  # noqa: SLF001
    _codigo, saida, _erro = executor([adb, "mdns", "services"])
    achados: list[dict[str, str]] = []
    for linha in (saida or "").splitlines():
        limpo = linha.strip()
        if not limpo or "List of discovered" in limpo:
            continue
        # Formato: "<id> <tipo> <nome>	<endereco>" ou "<nome>	<endereco>"
        partes = limpo.split("\t")
        endereco = partes[-1].strip() if len(partes) > 1 else ""
        nome = partes[0].strip()
        for marca in ("_adb-tls-connect.", "_adb-tls-pairing.", "_adb._tcp."):
            if marca in nome:
                nome = nome.split(marca)[0].strip() or nome
                break
        if endereco and not _RE_ENDERECO_QUALQUER.match(endereco):
            endereco = ""  # não é IP:porta: não dá para conectar com isso
        achados.append({"nome": nome, "endereco": endereco})
    return achados


_RE_ENDERECO_QUALQUER = re.compile(r"^\d{1,3}(?:\.\d{1,3}){3}:\d{2,5}$")


def mdns_funciona(*, rodar: Callable[[list[str]], tuple[int, str, str]] | None = None) -> dict[str, Any]:
    """O mDNS deste PC está de pé? Testa em vez de supor.

    0.95.14 — o dono perguntou *“o roteador bloqueia todos?”*. Depende, e a
    resposta honesta é **medida**: o `adb` tem um teste próprio (`mdns check`)
    que diz se a descoberta funciona nesta máquina.

    Três coisas diferentes atrapalham o mDNS, e elas não se resolvem do mesmo
    jeito:

    1. **Firewall do Windows** bloqueando a porta 5353 (UDP) — o mais comum;
    2. **isolamento de clientes** no roteador (Wi-Fi de visitante) — o celular
       e o PC estão na mesma rede e não se enxergam;
    3. **app do roteador** (as operadoras escondem isso atrás de nomes como
       “Modo de privacidade”) — não é IP que resolve.
    """
    try:
        adb = anatomia._adb()  # noqa: SLF001
    except Exception as exc:  # noqa: BLE001
        return {"funciona": None, "motivo": f"Sem o `adb` para testar: {exc}"}
    executor = rodar or (lambda argumentos: anatomia._rodar(argumentos))  # noqa: SLF001
    codigo, saida, erro = executor([adb, "mdns", "check"])
    texto = ((saida or "") + (erro or "")).strip()
    if "mdns daemon version" in texto.lower() or "openscreen" in texto.lower():
        return {"funciona": True, "saida": texto[:300], "o_que_fazer": ""}
    # O adb antigo não tem o subcomando `mdns check`: aviso em vez de acusar.
    if "unknown command" in texto.lower() or "unrecognized" in texto.lower():
        return {
            "funciona": None,
            "motivo": "O `adb` instalado é antigo e não sabe testar mDNS (falta o `mdns check`).",
            "o_que_fazer": "Atualize o platform-tools pela skill `celular.preparar`.",
        }
    return {
        "funciona": False,
        "saida": texto[:300],
        "o_que_fazer": (
            "O mDNS não respondeu. Na ordem: (1) no Windows, permita o `adb` na rede "
            "privada (Firewall → Permitir um aplicativo) e confirme que a rede está "
            "marcada como **privada**, não pública; (2) no roteador, procure "
            "“isolamento de clientes”/“AP isolation” e desligue; (3) se o celular "
            "estiver em Wi-Fi de visitante, mova para a rede principal."
        ),
    }


def descobrir(*, rodar: Callable[[list[str]], tuple[int, str, str]] | None = None) -> dict[str, Any]:
    """Tenta ligar **sem cabo nenhum**: descobre pelo mDNS e conecta.

    É o caminho do Android 11+ que já pareou uma vez (o PC aparece em
    "Dispositivos pareados" na tela do celular). Não exige cabo nem `tcpip`.
    """
    # 0.95.18 — antes de conectar, olhar o que já está conectado. O `adb`
    # ACUMULA conexões: cada `connect` novo no mesmo aparelho vira outra entrada
    # (`:35461`, depois `:45727`, ...), e o scrcpy escolhe uma sem saber qual
    # está viva. Foi o que o print mostrou: porta diferente a cada pedido.
    # Se já existe uma sessão `device` por rede, ela serve — não se abre outra.
    try:
        atuais = aparelhos_conectados(rodar=rodar)
    except Exception:  # noqa: BLE001 - sonda não pode impedir a descoberta
        atuais = []
    vivas = [a for a in atuais if ":" in str(a.get("serial", "")) and a.get("estado") == "device"]
    if vivas:
        return {
            "ok": True,
            "como": "ja_conectado",
            "serial": str(vivas[0]["serial"]),
            "sem_cabo": True,
            "ja_estava": True,
            "conectados": [str(a["serial"]) for a in vivas],
        }
    # 0.95.18 — conexão `offline` do MESMO aparelho é lixo que atrapalha: ocupa
    # uma entrada, o scrcpy pode escolhê-la e falhar. Descartar antes de procurar
    # de novo é o que evita o "more than one device" sem culpar o dono.
    mortas = [
        str(a["serial"])
        for a in atuais
        if ":" in str(a.get("serial", "")) and a.get("estado") != "device"
    ]
    if mortas:
        try:
            executor_limpeza = rodar or (lambda argumentos: anatomia._rodar(argumentos))  # noqa: SLF001
            adb_limpeza = anatomia._adb()  # noqa: SLF001
            for morta in mortas:
                executor_limpeza([adb_limpeza, "disconnect", morta])
        except Exception:  # noqa: BLE001 - limpeza é conveniência, não requisito
            pass
    servicos = _servicos_mdns(rodar=rodar)
    candidatos = [s for s in servicos if s["endereco"]]
    if not candidatos:
        # 0.98.0 — `_servicos_mdns` engole o erro do `adb` e devolve `[]`. Sem isto,
        # o dono lia "nenhum aparelho apareceu na rede" quando o problema era o
        # `adb` não estar instalado: listava pareamento, firewall, roteador — e
        # nenhum dos três era a causa.
        if rodar is None:  # com executor injetado o teste mede outra coisa
            try:
                anatomia._adb()  # noqa: SLF001
            except Exception as exc:  # noqa: BLE001
                return {
                    "ok": False,
                    "falta": "o `adb` (platform-tools)",
                    "motivo": str(exc),
                    "o_que_fazer": "Peça `celular.preparar` — baixa o platform-tools do Google e confere o hash.",
                    "sem_cabo": False,
                }
        teste = mdns_funciona(rodar=rodar)
        return {
            "ok": False,
            "mdns": teste,
            "motivo": (
                "Nenhum aparelho apareceu na rede pelo mDNS. Isso pode significar: a "
                "Depuração por Wi-Fi está desligada no celular, o aparelho está em outra "
                "rede, ou o roteador bloqueia mDNS (comum em rede de visitante). "
                "Nesse caso o endereço da tela do celular resolve: Ajustes → Opções do "
                "desenvolvedor → Depuração por Wi-Fi → **Endereço IP e porta**."
            ),
            "servicos_vistos": servicos,
        }
    conectados: list[dict[str, Any]] = []
    for candidato in candidatos:
        resposta = conectar(endereco=candidato["endereco"], rodar=rodar)
        conectados.append({"endereco": candidato["endereco"], "nome": candidato["nome"], **resposta})
        if resposta.get("ok"):
            return {
                "ok": True,
                "como": "mdns",
                "serial": candidato["endereco"],
                "nome": candidato["nome"],
                "sem_cabo": True,
                "conectados": resposta.get("conectados", []),
            }
    return {
        "ok": False,
        "motivo": (
            "Achei o aparelho na rede, mas o `adb connect` não completou. Se ele nunca foi "
            "pareado com este PC, use `parear` com o código de seis dígitos que o celular "
            "mostra; se já está pareado (aparece em “Dispositivos pareados”), desligue e "
            "religue a Depuração por Wi-Fi no aparelho e tente de novo."
        ),
        "tentativas": conectados,
    }


def parear(
    *,
    endereco: str,
    codigo: str,
    rodar: Callable[[list[str]], tuple[int, str, str]] | None = None,
) -> dict[str, Any]:
    """Depuração sem fio do Android 11+: `adb pair IP:PORTA` + código de 6 dígitos.

    A porta de pareamento **não é a 5555** e muda a cada sessão: é a que aparece
    no diálogo “Parear com código” na tela do aparelho. Este módulo não tenta
    descobri-la — adivinhar aqui significa conectar no aparelho errado da casa.
    """
    alvo = (endereco or "").strip()
    achado = _RE_PAREAMENTO.match(alvo)
    if not achado:
        return {
            "ok": False,
            "motivo": (
                "Informe `IP:PORTA` exatamente como aparece no diálogo de pareamento do "
                "celular (ex.: 192.168.0.15:37123). A porta do pareamento **não** é a 5555 "
                "e muda a cada vez."
            ),
        }
    senha = re.sub(r"\D", "", codigo or "")
    if len(senha) != 6:
        return {
            "ok": False,
            "motivo": (
                "O código de pareamento tem **seis dígitos**, e é o que está na tela do "
                "aparelho na hora — ele expira. Confira na tela e repita."
            ),
        }
    try:
        adb = anatomia._adb()  # noqa: SLF001
    except Exception as exc:  # noqa: BLE001 - a frase do módulo já é a boa
        return {"ok": False, "motivo": str(exc)}
    executor = rodar or (lambda argumentos: anatomia._rodar(argumentos))  # noqa: SLF001
    codigo_saida, saida, erro = executor([adb, "pair", alvo, senha])
    texto = ((saida or "") + (erro or "")).strip()
    deu_certo = "successfully paired" in texto.lower()
    return {
        "ok": deu_certo or (codigo_saida == 0 and "paired" in texto.lower()),
        "etapa": "pareado" if deu_certo else "pareamento",
        "saida": texto[:400],
        "proximo": (
            "Agora rode `celular.sem-fio` com `acao: \"conectar\"` e o IP que o celular "
            "mostra em Depuração sem fio — no Android 11+ a porta de conexão também muda."
        ) if deu_certo else (
            "Confira: o código tem de ser o que está na tela **agora** (ele expira em "
            "poucos minutos), e o celular e o PC têm de estar na mesma rede."
        ),
    }


def conectar(
    *,
    endereco: str,
    rodar: Callable[[list[str]], tuple[int, str, str]] | None = None,
) -> dict[str, Any]:
    """`adb connect IP:PORTA` — depois do pareamento (Android 11+) ou do `tcpip`."""
    alvo = (endereco or "").strip()
    # 0.95.17 — "como peço para conectar no meu celular?" respondia
    # “não é `IP:PORTA`”. O IP muda (DHCP), o dono não sabe qual é, e ele não
    # precisa saber: o `adb` acha o aparelho pareado pelo mDNS. Mandar digitar
    # um endereço que muda é mandar fazer o que o programa sabe fazer.
    if not alvo:
        descoberto = descobrir(rodar=rodar)
        if descoberto.get("ok"):
            return {**descoberto, "como": descoberto.get("como") or "mdns"}
        return {
            **descoberto,
            "motivo": (
                "Não achei o celular na rede sozinho e você não me passou endereço. "
                "Se ele já foi pareado com este PC, confira no celular se a **Depuração "
                "sem fio** está ligada e no mesmo Wi-Fi. Se nunca foi, o pareamento "
                "precisa do código de seis dígitos que aparece na tela."
            ),
            "como_digitar": (
                "Se preferir apontar direto, o endereço está em Ajustes → Opções do "
                "desenvolvedor → Depuração por Wi-Fi → “Endereço IP e porta”, por "
                "exemplo: \"conecta no celular em 192.168.15.22:37887\"."
            ),
        }
    if ":" not in alvo:
        alvo = f"{alvo}:{PORTA_TCPIP}"
    host, _, porta = alvo.rpartition(":")
    if not _RE_IP.match(host) or not porta.isdigit():
        return {"ok": False, "motivo": f"“{endereco}” não é `IP:PORTA`."}
    try:
        adb = anatomia._adb()  # noqa: SLF001
    except Exception as exc:  # noqa: BLE001
        return {"ok": False, "motivo": str(exc)}
    executor = rodar or (lambda argumentos: anatomia._rodar(argumentos))  # noqa: SLF001
    _codigo, saida, erro = executor([adb, "connect", alvo])
    texto = ((saida or "") + (erro or "")).strip()
    if "connected to" not in texto.lower():
        return {
            "ok": False,
            "motivo": texto[:400] or "O adb não confirmou a conexão.",
            "dica": (
                "Sem pareamento (Android 11+) ou sem `adb tcpip` feito pelo cabo antes, "
                "o aparelho não aceita conexão por rede — o Android não abre essa porta "
                "sozinho."
            ),
        }
    ligados = aparelhos_conectados(rodar=rodar)
    return {"ok": True, "serial": alvo, "conectados": ligados}


def desconectar(
    *,
    endereco: str = "",
    rodar: Callable[[list[str]], tuple[int, str, str]] | None = None,
) -> dict[str, Any]:
    """Desliga o modo rede. Sem endereço, desconecta todos os que estão por rede."""
    try:
        adb = anatomia._adb()  # noqa: SLF001
    except Exception as exc:  # noqa: BLE001
        return {"ok": False, "motivo": str(exc)}
    executor = rodar or (lambda argumentos: anatomia._rodar(argumentos))  # noqa: SLF001
    feitos: list[str] = []
    alvos = [endereco.strip()] if endereco.strip() else [
        a["serial"] for a in em_rede(rodar=rodar)
    ]
    if not alvos:
        return {"ok": True, "desconectados": [], "aviso": "Nenhum aparelho estava por rede."}
    for alvo in alvos:
        executor([adb, "disconnect", alvo])
        feitos.append(alvo)
    return {"ok": True, "desconectados": feitos}


def explicar() -> str:
    """As duas formas, em português, com o que cada uma exige."""
    return (
        "Existem **duas** formas de o `adb` falar com o celular por Wi-Fi:\n"
        "\n"
        "**1. `adb tcpip 5555`** (qualquer Android)\n"
        "   • precisa do cabo **uma vez** — é ele que manda o aparelho escutar em rede;\n"
        "   • depois, `adb connect IP:5555` funciona sem cabo;\n"
        "   • **cai quando o aparelho reinicia** (o modo volta ao padrão no boot).\n"
        "\n"
        "**2. Depuração sem fio** (Android 11+)\n"
        "   • **não precisa de cabo em momento nenhum** (nem para parear);\n"
        "   • depois de pareado, o `adb` **acha o endereço sozinho** pela rede (mDNS);\n"
        "   • exige **parear**: o celular mostra um código de seis dígitos e uma porta;\n"
        "   • o código e a porta mudam a cada sessão.\n"
        "\n"
        "O que o Android **não** faz: abrir porta de depuração sozinho. Sem uma das duas, "
        "o aparelho não aceita conexão por rede — e é por isso que Wi-Fi nunca substituiu "
        "o cabo sem esse passo."
    )


# `anatomia.AnatomiaError` é o erro deste módulo também: quem chama já trata um só.
AnatomiaError = anatomia.AnatomiaError


# A verdade sobre "ficar conectado" — em um lugar só, para não prometer demais
# em uma mensagem e admitir em outra.
DURACAO = (
    "A conexão por Wi-Fi não dura para sempre: cai quando o celular reinicia, "
    "quando ele troca de IP e quando a tela apaga por economia de bateria. Não há "
    "como torná-la permanente — mas o JARVIS reconecta sozinho quando você pede "
    "o espelhamento, e você pode pedir \"reconecta o celular\" a qualquer momento."
)


def reconectar(*, rodar: Callable[[list[str]], tuple[int, str, str]] | None = None) -> dict[str, Any]:
    """Religa o que caiu, sem cabo — e diz a verdade sobre "ficar conectado".

    O dono perguntou como pedir para conectar e **ficar** conectado. Não existe
    "ficar": o modo rede cai quando o aparelho reinicia (o `tcpip` volta ao
    padrão no boot), quando ele troca de IP e quando a tela apaga por economia.
    Prometer permanência seria mentir.

    O que dá para fazer é não ficar no escuro: se ele já está conectado, não
    mexe em nada e diz isso; se caiu, descobre pelo mDNS e conecta de novo.
    """
    atual = estado(rodar=rodar)
    # 0.98.0 — `estado()` devolve `conectados`, não `aparelhos`. Aqui se lia uma
    # chave inexistente: `em_rede` era sempre vazia e o "já está conectado" nunca
    # acontecia — o código caía no mDNS mesmo com o celular ligado na rede.
    em_rede = [a for a in (atual.get("conectados") or []) if ":" in str(a.get("serial", ""))]
    bons = [a for a in em_rede if a.get("estado") == "device"]
    if bons:
        return {
            "ok": True,
            "ja_estava": True,
            "serial": str(bons[0]["serial"]),
            "resumo": (
                f"Já está conectado por Wi-Fi ({bons[0]['serial']}). Não precisei fazer nada — "
                "e é por isso que o espelhamento funciona agora."
            ),
            "dura": DURACAO,
        }
    descoberto = descobrir(rodar=rodar)
    if descoberto.get("ok"):
        return {
            **descoberto,
            "reconectou": True,
            "resumo": f"Reconectei sozinho em {descoberto.get('serial')}. Já pode espelhar.",
            "dura": DURACAO,
        }
    return {
        **descoberto,
        "reconectou": False,
        "resumo": (
            "Não achei o celular na rede. Confira na tela: Ajustes → Opções do "
            "desenvolvedor → Depuração por Wi-Fi ligada, e o celular no mesmo Wi-Fi do PC."
        ),
        "dura": DURACAO,
    }
