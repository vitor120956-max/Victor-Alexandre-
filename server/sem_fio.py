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

import json
import os
import re
import threading
import time
from datetime import datetime
from typing import Any, Callable

from . import anatomia, celular

PORTA_TCPIP = 5555
# O pareamento do Android 11+ usa uma porta aleatória entre 30000 e 49999.
_RE_PAREAMENTO = re.compile(r"^(\d{1,3}(?:\.\d{1,3}){3}):(\d{4,5})$")


def _limpar_endereco(endereco: str) -> str:
    """`192,168,15,22:33871` → `192.168.15.22:33871`.

    0.98.0 — o dono mandou o endereço com **vírgulas**, que é como a tela do
    celular mostra o IP e como o teclado numérico do Android digita. Recusar com
    "informe IP:PORTA exatamente como aparece" era culpar quem copiou certo: a
    mensagem de erro apontava o formato e o formato era o que ele tinha.
    Só a parte do IP é limpa — a porta nunca tem vírgula.
    """
    limpo = (endereco or "").strip()
    if not limpo:
        return ""
    host, separador, porta = limpo.rpartition(":")
    if not separador:
        return limpo.replace(",", ".")
    return f"{host.replace(',', '.')}:{porta}"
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
        de_pareamento = servico.get("tipo") == "pareamento"
        itens.append(
            {
                "serial": endereco,
                "nome": str(servico.get("nome") or "").strip() or endereco,
                "estado": (
                    "porta de PAREAMENTO (use `parear` com o código da tela)"
                    if de_pareamento
                    else "pareado, ainda não conectado"
                ),
                "por": "rede",
                "pronto": False,
                "origem": "mdns",
                "tipo": str(servico.get("tipo") or "conexao"),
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

    # 0.98.0 — a lista precisa vir DENTRO do `resumo`.
    #
    # O dono pediu "lista os aparelhos da rede" e a tela mostrou só `ok`, `pc`,
    # `rede`, `resumo` e `como_escolher` — a lista em si não apareceu. O motivo:
    # a conversa executou pela IA externa, que recebe o resultado e repassa texto;
    # arrays (`conectados`, `na_rede`) ficam no caminho e o dono lê um resumo que
    # diz "achei aparelhos" e não mostra nenhum. Um resumo que anuncia sem mostrar
    # é pior que não listar: ele não tem o que escolher.
    linhas: list[str] = []
    if itens:
        linhas.append(f"{len(itens)} aparelho(s) de adb encontrado(s):")
        for item in itens[:12]:
            nome = item["nome"] if item["nome"] != item["serial"] else ""
            marca = f" {nome}" if nome else ""
            estado = "pronto" if item["pronto"] else item["estado"]
            por = "cabo" if item["por"] == "cabo" else "Wi-Fi"
            linhas.append(f"• {item['serial']}{marca} — {por}, {estado}")
    vistos_ips = {item["serial"].rsplit(":", 1)[0] for item in itens}
    vizinhos = [host for host in na_rede if str(host.get("ip")) not in vistos_ips]
    if not itens:
        # 0.98.0 — a diferença que muda o próximo passo: o celular pode estar
        # **na rede** (responde ao roteador) e mesmo assim o `adb` não enxergar
        # (a depuração sem fio não anunciou). Dizer só "nenhum aparelho" mandava
        # o dono conferir o Wi-Fi, que era justamente a parte que estava certa.
        if vizinhos:
            linhas.append(
                "Nenhum aparelho de **adb** apareceu, mas este PC enxerga o roteador: "
                "o Wi-Fi está funcionando. Se um dos de baixo é o celular, o que falta "
                "é a **Depuração sem fio** anunciar na rede (ligue e desligue ela no "
                "aparelho; ela para de anunciar quando o Wi-Fi dorme ou o aparelho reinicia)."
            )
        else:
            linhas.append(
                "Nenhum aparelho de adb apareceu e nenhum vizinho respondeu. Confira no "
                "celular: Depuração sem fio ligada, e o celular no **mesmo Wi-Fi** deste "
                "PC (rede de visitante isola os aparelhos e o mDNS não atravessa)."
            )
    if vizinhos:
        linhas.append(f"No roteador também aparecem {len(vizinhos)} (pode ser TV, impressora, este PC):")
        for host in vizinhos[:8]:
            nome = str(host.get("nome") or "")
            marca = f" [{host['fabricante']}]" if host.get("fabricante") else ""
            linhas.append(f"• {host.get('ip')}{f' — {nome}' if nome else ''}{marca}")
    prontos = [item for item in itens if item["pronto"]]
    if prontos:
        linhas.append(
            f"Prontos para usar agora: {', '.join(item['serial'] for item in prontos[:3])}."
        )
    elif itens:
        linhas.append("Nenhum conectado ainda: escolha um serial e a ação `conectar` fecha a ligação.")
    resumo = "\n".join(linhas)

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


def qr_do_pareamento(*, rodar: Callable[[list[str]], tuple[int, str, str]] | None = None) -> dict[str, Any]:
    """Gera o QR de pareamento — sem digitar IP, sem digitar código.

    0.98.2 — pedido do dono: *"não tem como o JARVIS gerar o QR code para mim ler
    e fazer o pareamento?"*. Tem, e é o caminho que o Android desenhou: o PC
    inventa serviço e senha, o celular escaneia e **se anuncia** por mDNS, e o
    `adb pair` fecha com o endereço que veio do próprio aparelho.

    Isto resolve o defeito que atrapalhou a 0.98.0: nada de endereço inventado —
    o do pareamento vem do anúncio do celular, e é o único que abre diálogo.
    """
    from . import qr as qr_mod  # noqa: PLC0415

    pareamento = qr_mod.novo_pareamento()
    if not pareamento.get("texto"):
        return {"ok": False, "motivo": "Não foi possível montar o texto do QR."}

    # Quem já está conectado não precisa de QR: o QR é para a primeira vez.
    try:
        atuais = aparelhos_conectados(rodar=rodar)
    except Exception:  # noqa: BLE001 - lista de conveniência
        atuais = []
    prontos = [a for a in atuais if a.get("estado") == "device"]
    if prontos:
        return {
            "ok": True,
            "ja_conectado": True,
            "serial": str(prontos[0].get("serial", "")),
            "resumo": (
                f"O celular já está conectado ({prontos[0].get('serial')}) — não precisa de QR. "
                "O QR serve para a primeira vez ou depois que a depuração sem fio cai."
            ),
            "qrcode": "",
        }

    # O dono não deve decorar serviço e senha para dizer "pareou?": o pareamento
    # em andamento fica guardado com os dois. É de sessão (mode 0600), não de
    # histórico — a senha morre quando o diálogo do celular fecha.
    try:
        _guardar_pendente(pareamento)
    except Exception:  # noqa: BLE001 - não guardar não impede o QR de funcionar
        pass

    return {
        "ok": True,
        "servico": pareamento["servico"],
        "senha": pareamento["senha"],
        "texto": pareamento["texto"],
        "qrcode": qr_mod.png(pareamento["texto"]),
        "validade": pareamento["validade"],
        "passos": (
            "No celular: Ajustes → Opções do desenvolvedor → Depuração sem fio → "
            "“Parear dispositivo com QR code” → escaneie este código."
        ),
        "aviso": qr_mod.aviso_do_qr(),
        "depois": (
            "Escaneie e não faça mais nada: eu fico procurando o anúncio do celular e fecho "
            "o pareamento sozinho. Se a tela do celular ficar em “Pareando dispositivo…”, "
            "ela desiste em ~1 minuto — se isso acontecer, o problema é de rede, não do código."
        ),
        "vigia_iniciado": _iniciar_vigia_de_pareamento(),
    }


def _iniciar_vigia_de_pareamento() -> bool:
    """Começa a procurar o anúncio **sem o dono pedir** (0.99.9).

    O defeito que isto conserta: ele escaneou o QR, o celular ficou em "Pareando
    dispositivo..." e o JARVIS só ia olhar a rede se ele digitasse "pareou". Um
    assistente não espera ser avisado de algo que ele mesmo pode medir.

    Uma thread só, e só uma: dois QRs seguidos não podem gerar dois laços
    procurando ao mesmo tempo.
    """
    global _VIGIA_DE_PAREAMENTO
    with _TRAVA_DO_VIGIA:
        if _VIGIA_DE_PAREAMENTO is not None and _VIGIA_DE_PAREAMENTO.is_alive():
            return False
        _VIGIA_DE_PAREAMENTO = threading.Thread(
            target=vigiar_pareamento, daemon=True, name="jarvis-pareamento"
        )
        _VIGIA_DE_PAREAMENTO.start()
        return True


# O laço que procura o pareamento sozinho. Um só, sempre.
_TRAVA_DO_VIGIA = threading.Lock()
_VIGIA_DE_PAREAMENTO: "threading.Thread | None" = None
_VIGIA_DE_CONEXAO: "threading.Thread | None" = None


def _arquivo_pendente() -> Path:
    from . import dados  # noqa: PLC0415

    return dados.raiz() / "celular" / "pareamento-em-andamento.json"


def pendente() -> dict[str, str]:
    """O pareamento que está esperando o escaneamento, se houver."""
    try:
        dados = json.loads(_arquivo_pendente().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    servico = str(dados.get("servico") or "").strip()
    senha = str(dados.get("senha") or "").strip()
    return {"servico": servico, "senha": senha} if servico and senha else {}


def _anuncio_de_conexao(
    *, rodar: Callable[[list[str]], tuple[int, str, str]] | None = None
) -> str:
    """O endereço que o celular anuncia para **conectar** (`_adb-tls-connect`).

    Distinto do de pareamento: são dois serviços mDNS, com portas sorteadas e
    diferentes. Depois de pareado, é por aqui que a ligação fecha sem ninguém
    digitar IP.
    """
    for anuncio in _servicos_mdns(rodar=rodar):
        if anuncio.get("tipo") == "conexao" and anuncio.get("endereco"):
            return str(anuncio["endereco"])
    return ""


def fechar_pareamento(
    *,
    servico: str,
    senha: str,
    rodar: Callable[[list[str]], tuple[int, str, str]] | None = None,
    tentativas: int = 1,
) -> dict[str, Any]:
    """Depois do escaneamento: acha o anúncio do celular e roda `adb pair`.

    O celular anuncia `_adb-tls-pairing._tcp` com o **nome do serviço** que estava
    no QR. Procurar por esse nome é o que garante que se está pareando com o
    aparelho certo — e não com o vizinho da rede que também tem depuração ligada.
    """
    anuncios = _servicos_mdns(rodar=rodar)
    if not anuncios:
        # 0.99.7 — o anúncio de **pareamento** some quando o pareamento dá certo:
        # ele existe só enquanto o diálogo do QR está na tela, e o celular fecha
        # esse diálogo ao concluir. Culpar o diálogo aqui mandava o dono repetir
        # um pareamento que já tinha valido.
        ligados = aparelhos_conectados(rodar=rodar)
        if ligados:
            return {
                "ok": True,
                "etapa": "pareado",
                "conectados": ligados,
                "motivo": "O celular já aparece conectado: o pareamento valeu.",
            }
        # Sem anúncio de pareamento, a porta de conexão pode estar anunciada: o
        # pareamento concluiu e só falta fechar a ligação.
        anuncio_conexao = _anuncio_de_conexao(rodar=rodar)
        if anuncio_conexao:
            ligacao = conectar(endereco=anuncio_conexao, rodar=rodar)
            if ligacao.get("ok"):
                return {**ligacao, "etapa": "conectado", "pareamento": "valido"}
            return {
                **ligacao,
                "etapa": "pareado_sem_conexao",
                "motivo": (
                    "O pareamento valeu (o celular já anuncia a porta de conexão), mas a "
                    f"ligação não fechou: {ligacao.get('motivo', '')}"
                ),
            }
        return {
            "ok": False,
            "etapa": "procurando",
            "motivo": (
                "O celular não está anunciando nem a porta de pareamento nem a de conexão. "
                "No celular, confirme que a **Depuração sem fio** continua ligada e que ele "
                "está no mesmo Wi-Fi deste PC (ela para de anunciar quando o Wi-Fi dorme)."
            ),
            "o_que_fazer": (
                "Ligue e desligue a Depuração sem fio no aparelho, e diga `pareou` de novo. "
                "Se ainda não aparecer, gere um QR novo e escaneie."
            ),
        }
    # 0.99.7 — só o anúncio de **pareamento** serve aqui. O de conexão também
    # aparece (o celular anuncia os dois), e passar o endereço de conexão para o
    # `adb pair` falha **sempre**, mesmo com a senha certa — o Android usa portas
    # diferentes para cada coisa. Antes o `alvo` era o primeiro anúncio que
    # aparecesse, fosse qual fosse.
    de_pareamento = [a for a in anuncios if a.get("tipo") == "pareamento" and a.get("endereco")]
    if not de_pareamento:
        # Só há anúncio de conexão: o pareamento já valeu e só falta a ligação.
        anuncio_conexao = _anuncio_de_conexao(rodar=rodar)
        if anuncio_conexao:
            ligacao = conectar(endereco=anuncio_conexao, rodar=rodar)
            if ligacao.get("ok"):
                return {**ligacao, "etapa": "conectado", "pareamento": "valido"}
            return {
                **ligacao,
                "etapa": "pareado_sem_conexao",
                "motivo": (
                    "O pareamento valeu (o celular anuncia a porta de conexão), mas a "
                    f"ligação não fechou: {ligacao.get('motivo', '')}"
                ),
            }
    # O anúncio carrega o nome do serviço: é assim que se sabe que é o *nosso* QR.
    meus = [a for a in de_pareamento if servico and servico in str(a.get("nome", ""))]
    alvo = (meus or de_pareamento or [None])[0]
    if not alvo or not alvo.get("endereco"):
        return {
            "ok": False,
            "etapa": "procurando",
            "motivo": (
                "Vi anúncio de depuração, mas não o do QR que gerei. Pode ser outro "
                "aparelho da casa: gere um QR novo e escaneie de novo."
            ),
            "anuncios": anuncios,
        }
    return parear(endereco=str(alvo["endereco"]), codigo=senha, rodar=rodar)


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
        # 0.98.0 — o tipo do serviço decide para que serve o endereço, e ele era
        # descartado. O Android anuncia **duas portas diferentes**: uma para
        # conectar (`_adb-tls-connect`) e outra para parear
        # (`_adb-tls-pairing`), que só abre enquanto o diálogo do código está na
        # tela. Usar a de conectar no `adb pair` falha sempre com o código certo.
        # O tipo é lido do nome **antes** de cortar: cortando primeiro, a marca
        # desaparece e todo anúncio virava "conexao" — inclusive o de pareamento,
        # que é justamente o que decide se o código de seis dígitos vale.
        # A marca fica na coluna do **tipo de serviço**, não na do nome: procurar
        # só em `nome` dava "conexao" para todo anúncio.
        tipo = "pareamento" if "_adb-tls-pairing." in limpo else "conexao"
        for marca in ("_adb-tls-connect.", "_adb-tls-pairing.", "_adb._tcp."):
            if marca in nome:
                nome = nome.split(marca)[0].strip() or nome
                break
        if endereco and not _RE_ENDERECO_QUALQUER.match(endereco):
            endereco = ""  # não é IP:porta: não dá para conectar com isso
        achados.append({"nome": nome, "endereco": endereco, "tipo": tipo})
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
    alvo = _limpar_endereco(endereco)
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
    # Duas origens, dois formatos de senha:
    # **código da tela** — seis dígitos, que o dono lê no celular;
    # **senha do QR**   — alfanumérica, que o celular recebeu pelo QR e nunca
    #                     aparece na tela. Exigir seis dígitos dela recusava um
    #                     pareamento que estava certo (o QR é o caminho novo).
    bruta = (codigo or "").strip()
    so_digitos = re.sub(r"\D", "", bruta)
    senha = bruta if len(bruta) > 6 and re.fullmatch(r"[A-Za-z0-9._-]{6,40}", bruta) else so_digitos
    if len(senha) != 6 and len(senha) < 8:
        return {
            "ok": False,
            "motivo": (
                "A senha veio vazia ou fora dos dois formatos: o **código da tela** tem "
                "seis dígitos, e a **senha do QR** tem 8 ou mais caracteres. Confira e repita."
            ),
        }
    try:
        adb = anatomia._adb()  # noqa: SLF001
    except Exception as exc:  # noqa: BLE001 - a frase do módulo já é a boa
        # 0.98.0 — aqui a resposta é a única coisa que o dono vê. Sem `falta` e
        # `o_que_fazer`, o chat dele respondeu "código enviado, aguardando
        # confirmação" para um pareamento que **nunca rodou** (o `adb` não estava
        # instalado): ele ficou esperando um diálogo que não ia aparecer na tela.
        return {
            "ok": False,
            "falta": "o `adb` (platform-tools)",
            "motivo": str(exc),
            "resultado": "nada foi enviado ao celular: o `adb` não está instalado, "
                         "então nenhum pareamento foi tentado",
            "o_que_fazer": "Peça `celular.preparar` e depois `parear` de novo com um código novo.",
        }
    # O endereço de pareamento não é o de conexão: se o alvo é uma porta que o
    # aparelho anunciou para **conectar**, o `adb pair` falha mesmo com o código
    # certo — e a mensagem de erro do adb culpa o código. Avisar antes evita a
    # conclusão errada.
    anuncios = _servicos_mdns(rodar=rodar)
    tipos = {item["endereco"]: item.get("tipo") for item in anuncios if item.get("endereco")}
    # Dois casos caem aqui, e os dois gastam um pareamento sem motivo:
    # (a) o alvo é a porta de **conexão**; (b) o alvo **não é anunciado por
    # ninguém** — o que aconteceu de verdade foi a IA externa inventar um
    # endereço a partir da minha mensagem e o dono mandar o código nele. Sem
    # anunciar, não há aparelho escutando ali: `adb pair` falha e o Android não
    # mostra diálogo nenhum, que é exatamente o que ele viu.
    anunciado = alvo in tipos
    if tipos and (tipos.get(alvo) == "conexao" or not anunciado):
        de_pareamento = [e for e, tipo in tipos.items() if tipo == "pareamento"]
        motivo = (
            f"`{alvo}` é a porta de **conexão** do aparelho, não a de pareamento. "
            "O Android anuncia as duas separadas e o código de seis dígitos só vale "
            "na de pareamento."
            if anunciado else
            f"`{alvo}` **não é anunciado por nenhum aparelho** na rede. O endereço tem "
            "de vir do que o celular mostra embaixo do código, ou da lista que o "
            "`listar` devolve — endereço inventado não abre pareamento nenhum: o "
            "`adb` falha e o celular não mostra diálogo."
        )
        return {
            "ok": False,
            "motivo": motivo,
            "endereco_de_pareamento": de_pareamento[0] if de_pareamento else "",
            "o_que_fazer": (
                f"Use `{de_pareamento[0]}` com o código da tela." if de_pareamento else
                "Abra no celular “Parear dispositivo com código” e leia o `IP:PORTA` que "
                "aparece embaixo do código — é esse que vai no `parear`."
            ),
        }
    executor = rodar or (lambda argumentos: anatomia._rodar(argumentos))  # noqa: SLF001
    codigo_saida, saida, erro = executor([adb, "pair", alvo, senha])
    texto = ((saida or "") + (erro or "")).strip()
    deu_certo = "successfully paired" in texto.lower()
    if deu_certo:
        # Pareou: a senha do QR já cumpriu o papel dela e não fica no disco.
        try:
            _arquivo_pendente().unlink(missing_ok=True)
        except OSError:
            pass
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
    alvo = _limpar_endereco(endereco)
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
    # 0.99.7 — "connected to" **não** é estar conectado.
    #
    # O dono clicou em Conectar e a tela ficou em "carregando" sem conectar. O
    # `adb connect` responde `connected to IP:PORTA` e o aparelho aparece como
    # `offline` em `adb devices`: o TCP abriu, a autenticação não passou (é o que
    # acontece quando o pareamento não foi feito ou a chave expirou). Responder
    # `ok: True` ali fazia o JARVIS comemorar uma conexão que não existe.
    ligados = aparelhos_conectados(rodar=rodar)
    meu = next((a for a in ligados if str(a.get("serial")) == alvo), None)

    if meu is not None and str(meu.get("estado")) == "device":
        return {"ok": True, "serial": alvo, "estado": "device", "conectados": ligados}

    if meu is not None:
        # Conhecido, mas não pronto: `offline`/`unauthorized`.
        estado = str(meu.get("estado") or "offline")
        return {
            "ok": False,
            "serial": alvo,
            "estado": estado,
            "conectados": ligados,
            "motivo": (
                f"O `adb` aceitou o endereço, mas o aparelho respondeu **{estado}**: "
                "a ligação de rede abriu e a autorização não passou."
            ),
            "dica": (
                "Rode `pareou` de novo com um QR novo (a chave do pareamento expira) e "
                "confirme na tela do celular que ele pediu para autorizar este PC."
                if estado in ("offline", "unauthorized")
                else "Veja no celular se a Depuração sem fio continua ligada."
            ),
        }

    return {
        "ok": False,
        "serial": alvo,
        "conectados": ligados,
        "motivo": (
            "O `adb` respondeu “connected to”, mas o aparelho **não aparece** na lista de "
            "conectados. Isso acontece quando o pareamento não foi feito por inteiro: o "
            "endereço de conexão é anunciado antes de a autorização existir."
        ),
        "dica": (
            "Faça o caminho completo: gere o QR, escaneie em “Parear dispositivo com QR "
            "code”, diga `pareou` — e só então conecte."
        ),
    }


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


# ---------------------------------------------------------------------------
# O pareamento que se fecha sozinho (0.99.9)
# ---------------------------------------------------------------------------
#
# O dono escaneou o QR e o celular ficou **"Pareando dispositivo..."** para
# sempre, enquanto o JARVIS só olhava a rede quando ele digitava "pareou".
# A documentação do AOSP descreve o fluxo: depois do escaneamento, **o celular**
# anuncia `_adb-tls-pairing._tcp` com o nome que veio no QR; o PC então roda
# `adb pair`. Se a tela do celular fica em "Pareando...", o anúncio ou não saiu
# ou não chegou — e sem ninguém olhando o JARVIS não tinha como saber.
#
# Aqui está quem olha: enquanto houver um QR pendente e válido, o servidor
# procura o anúncio a cada segundo, fecha o pareamento assim que ele aparecer e
# conclui a conexão. O dono não digita mais nada.

# Quanto tempo um QR gerado continua valendo. O Android dá 120 s; dar o mesmo
# prazo aqui evita procurar um anúncio que já não pode vir.
VALIDADE_DO_QR_SEGUNDOS = 120

# Quanto tempo o vigia insiste depois do escaneamento antes de desistir e dizer
# o que conferir. Curto o bastante para o dono saber rápido, longo o bastante
# para uma rede lenta.
ESPERA_DO_PAREAMENTO_SEGUNDOS = 90


def _guardar_pendente(pareamento: dict[str, Any]) -> None:
    """(já existia) — agora também grava o instante em que o QR foi gerado."""
    caminho = _arquivo_pendente()
    caminho.parent.mkdir(parents=True, exist_ok=True)
    caminho.write_text(
        json.dumps(
            {
                "servico": pareamento["servico"],
                "senha": pareamento["senha"],
                "gerado_em": datetime.now().isoformat(timespec="seconds"),
                "estado": "esperando_escaneamento",
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    try:
        os.chmod(caminho, 0o600)  # a senha do pareamento está no arquivo
    except OSError:
        pass


def _pendente_completo() -> dict[str, Any]:
    """O QR pendente com o instante e o estado — o que o vigia precisa saber."""
    try:
        dados = json.loads(_arquivo_pendente().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    if not isinstance(dados, dict):
        return {}
    servico = str(dados.get("servico") or "").strip()
    senha = str(dados.get("senha") or "").strip()
    return {
        "servico": servico,
        "senha": senha,
        "gerado_em": str(dados.get("gerado_em") or ""),
        "estado": str(dados.get("estado") or ""),
    } if servico and senha else {}


def _marcar_pendente(estado: str) -> None:
    atual = _pendente_completo()
    if not atual:
        return
    try:
        _arquivo_pendente().write_text(
            json.dumps({**atual, "estado": estado}, ensure_ascii=False), encoding="utf-8"
        )
    except OSError:
        pass


def _qr_ainda_vale(*, agora: datetime | None = None) -> bool:
    pendente = _pendente_completo()
    if not pendente or not pendente.get("gerado_em"):
        return True  # sem carimbo (QR de versão antiga): não reprova por isso
    try:
        gerado = datetime.fromisoformat(pendente["gerado_em"])
    except ValueError:
        return True
    momento = agora or datetime.now()
    return (momento - gerado).total_seconds() <= VALIDADE_DO_QR_SEGUNDOS


def pareamento_pendente(*, agora: datetime | None = None) -> dict[str, Any]:
    """Há um QR esperando? Responde o bastante para a tela mostrar um relógio."""
    pendente = _pendente_completo()
    if not pendente:
        return {"pendente": False}
    if not _qr_ainda_vale(agora=agora):
        return {
            "pendente": False,
            "venceu": True,
            "motivo": "O QR venceu (o Android dá 2 minutos). Gere outro e escaneie de novo.",
        }
    restam = VALIDADE_DO_QR_SEGUNDOS
    if pendente.get("gerado_em"):
        try:
            gerado = datetime.fromisoformat(pendente["gerado_em"])
            restam = max(0, VALIDADE_DO_QR_SEGUNDOS - int(((agora or datetime.now()) - gerado).total_seconds()))
        except ValueError:
            pass
    return {
        "pendente": True,
        "estado": pendente.get("estado") or "esperando_escaneamento",
        "segundos_restantes": restam,
        "servico": pendente.get("servico"),
    }


def fechar_pareamento_sozinho(
    *,
    rodar: Callable[[list[str]], tuple[int, str, str]] | None = None,
    agora: datetime | None = None,
) -> dict[str, Any]:
    """Uma olhada: o anúncio apareceu? Se sim, pareia e conecta — tudo de uma vez.

    Devolve sempre um dicionário com `estado`, para o laço saber se continua,
    se desiste ou se terminou. Nunca levanta: quem chama é uma thread de fundo.
    """
    pendente = _pendente_completo()
    if not pendente:
        return {"estado": "sem_qr"}
    if not _qr_ainda_vale(agora=agora):
        return {"estado": "venceu", "motivo": "O QR venceu. Gere outro."}

    try:
        anuncios = _servicos_mdns(rodar=rodar)
    except Exception:  # noqa: BLE001 - a thread não pode morrer por um adb travado
        return {"estado": "procurando", "motivo": "o adb não respondeu nesta rodada"}

    de_pareamento = [a for a in anuncios if a.get("tipo") == "pareamento" and a.get("endereco")]
    if not de_pareamento:
        _marcar_pendente("procurando_anuncio")
        return {
            "estado": "procurando",
            "anuncios": anuncios,
            "motivo": (
                "O celular ainda não anunciou a porta de pareamento. Enquanto a tela dele diz "
                "“Pareando dispositivo…”, ele está tentando — se passar de um minuto, veja a "
                "rede: é preciso que este PC e o celular estejam no mesmo Wi-Fi e que o "
                "Firewall do Windows deixe o `adb` receber mDNS (rede **privada**)."
            ),
        }

    # O nome do serviço é a identidade do nosso QR: parear no anúncio errado
    # falha com "protocol fault" e a culpa parece do código.
    nosso = [a for a in de_pareamento if pendente["servico"] in str(a.get("nome", ""))]
    alvo = (nosso or de_pareamento)[0]
    resultado = parear(
        endereco=str(alvo["endereco"]), codigo=pendente["senha"], rodar=rodar
    )
    if not resultado.get("ok"):
        _marcar_pendente("falhou")
        return {"estado": "falhou", **resultado}

    # Pareou. Agora a conexão: o `adb` costuma fechar sozinho; se não, é o
    # anúncio de conexão que diz o endereço.
    ligados = aparelhos_conectados(rodar=rodar)
    prontos = [a for a in ligados if a.get("estado") == "device"]
    if prontos:
        _marcar_pendente("conectado")
        return {
            "estado": "conectado",
            "pareado": True,
            "serial": str(prontos[0].get("serial")),
            "conectados": ligados,
            "resumo": f"Pareado e conectado: {prontos[0].get('serial')}.",
        }

    anuncio_conexao = _anuncio_de_conexao(rodar=rodar)
    if anuncio_conexao:
        ligacao = conectar(endereco=anuncio_conexao, rodar=rodar)
        if ligacao.get("ok"):
            _marcar_pendente("conectado")
            return {
                "estado": "conectado",
                "pareado": True,
                **ligacao,
                "resumo": f"Pareado e conectado em {anuncio_conexao}.",
            }
        _marcar_pendente("pareado_sem_conexao")
        return {"estado": "pareado_sem_conexao", "pareado": True, **ligacao}

    _marcar_pendente("pareado_sem_conexao")
    return {
        "estado": "pareado_sem_conexao",
        "pareado": True,
        "motivo": (
            "O pareamento valeu, mas o celular ainda não anunciou a porta de conexão. "
            "Isso costuma resolver em segundos: abra a Depuração sem fio na tela do celular."
        ),
    }


def vigiar_pareamento(
    *,
    rodar: Callable[[list[str]], tuple[int, str, str]] | None = None,
    espera: int = ESPERA_DO_PAREAMENTO_SEGUNDOS,
) -> dict[str, Any]:
    """Fica procurando até parear, vencer ou passar do tempo. Bloqueante.

    Chamada por uma thread com `daemon=True`: o pareamento acontece **sozinho**,
    sem o dono dizer "pareou". Era o que faltava quando a tela do celular ficou
    em "Pareando dispositivo..." e nada mais aconteceu.
    """
    inicio = datetime.now()
    while True:
        resultado = fechar_pareamento_sozinho(rodar=rodar)
        if resultado.get("estado") in ("conectado", "pareado_sem_conexao", "falhou", "venceu", "sem_qr"):
            if resultado.get("estado") == "conectado":
                try:
                    _arquivo_pendente().unlink(missing_ok=True)
                except OSError:
                    pass
            return resultado
        if (datetime.now() - inicio).total_seconds() >= espera:
            _marcar_pendente("desistiu")
            return {
                "estado": "desistiu",
                "motivo": (
                    f"Procurei por {espera} segundos e o celular não anunciou a porta de "
                    "pareamento. Gere um QR novo e escaneie; se repetir, o problema é de "
                    "rede — o Firewall do Windows (rede privada) ou o isolamento de clientes "
                    "do roteador."
                ),
                "o_que_fazer": "Rode `celular.sem-fio` com `acao: \"explicar\"` para o passo a passo da rede.",
            }
        time.sleep(1)


# ---------------------------------------------------------------------------
# A conexão que cai e se levanta sozinha (0.99.10)
# ---------------------------------------------------------------------------
#
# O dono conectou (0.99.9 funcionou: `192.168.15.22:37753` e o mDNS, os dois
# CONECTADO). Aí apagou a tela e a conexão caiu. Não é defeito do JARVIS: o
# `adbd` do Android encerra a sessão sem fio quando a tela apaga, e o `DURACAO`
# já dizia isso. O que **era** defeito: reconectar dependia de ele pedir
# ("reconecta o celular") ou de abrir o espelhamento. Ninguém devia descobrir
# que caiu só quando precisa.
#
# Aqui a mesma ideia do pareamento: se está conectado, alguém olha; se caiu,
# alguém levanta — e o dono fica sabendo.

# De quanto em quanto tempo olhar. Trinta segundos é curto o bastante para o
# dono não perceber a queda e longo o bastante para não gastar `adb` à toa.
INTERVALO_DA_VIGIA_DE_CONEXAO = 30

# Quantas tentativas de religar antes de esperar a próxima rodada. A tela do
# celular pode estar apagada e o Android recusar; insistir demais só polui.
TENTATIVAS_DE_RELIGAR = 2


def _marcar_conexao(estado_da_conexao: str, serial: str = "") -> None:
    """Guarda o retrato da conexão, para a tela não precisar adivinhar."""
    from . import dados  # noqa: PLC0415

    caminho = dados.raiz() / "celular" / "conexao.json"
    try:
        caminho.parent.mkdir(parents=True, exist_ok=True)
        caminho.write_text(
            json.dumps(
                {
                    "estado": estado_da_conexao,
                    "serial": serial,
                    "quando": datetime.now().isoformat(timespec="seconds"),
                },
                ensure_ascii=False,
            ),
            encoding="utf-8",
        )
    except OSError:
        pass


def conexao_guardada() -> dict[str, Any]:
    """O último retrato conhecido da conexão (o que a tela mostra)."""
    from . import dados  # noqa: PLC0415

    try:
        dados_lidos = json.loads(
            (dados.raiz() / "celular" / "conexao.json").read_text(encoding="utf-8")
        )
    except (OSError, ValueError):
        return {}
    return dados_lidos if isinstance(dados_lidos, dict) else {}


def religar_se_preciso(
    *, rodar: Callable[[list[str]], tuple[int, str, str]] | None = None
) -> dict[str, Any]:
    """Uma rodada: está conectado? Se caiu, tenta levantar de novo.

    Nunca levanta — quem chama é laço de fundo e o `adb` pode travar.
    """
    try:
        atual = estado(rodar=rodar)
    except Exception as exc:  # noqa: BLE001 - laço de fundo não morre por sonda
        return {"estado": "sem_resposta", "motivo": str(exc)}

    em_rede = [
        a for a in (atual.get("conectados") or [])
        if _serial_de_rede(str(a.get("serial", ""))) and a.get("estado") == "device"
    ]
    if em_rede:
        serial = str(em_rede[0].get("serial"))
        _marcar_conexao("conectado", serial)
        return {"estado": "conectado", "serial": serial}

    # Não está. Vale tentar? Só se ele já esteve conectado alguma vez — senão a
    # vigia ficaria tentando religar um aparelho que nunca foi pareado, e o dono
    # veria erro de conexão sem nunca ter pedido nada.
    guardada = conexao_guardada()
    if not guardada.get("serial") and guardada.get("estado") != "conectado":
        return {"estado": "nunca_conectou", "motivo": "Nada a religar: nunca esteve conectado."}

    for tentativa in range(TENTATIVAS_DE_RELIGAR):
        try:
            descoberto = descobrir(rodar=rodar)
        except Exception:  # noqa: BLE001
            descoberto = {}
        if descoberto.get("ok"):
            serial = str(descoberto.get("serial") or "")
            _marcar_conexao("reconectado", serial)
            # 0.99.11 — o túnel do celular morre junto com a conexão. Se o dono
            # estava falando com o JARVIS pelo aparelho, o endereço `localhost`
            # dele parou de funcionar no mesmo instante. Refazer aqui é o que
            # transforma "religou a conexão" em "voltou a dar para usar".
            tunel = {}
            try:
                tunel = tunel_para_o_celular(rodar=rodar)
            except Exception:  # noqa: BLE001 - túnel é bônus, não pode impedir a conexão
                tunel = {}
            resposta = {
                "estado": "reconectado",
                "serial": serial,
                "tentativas": tentativa + 1,
                "resumo": "A conexão tinha caído; eu reliaguei sozinho.",
            }
            if tunel.get("ok"):
                resposta["tunel"] = {"url": tunel.get("url"), "refeito": True}
                resposta["resumo"] += (
                    f" O túnel do celular também foi refeito: {tunel.get('url')} continua abrindo."
                )
            return resposta
        if tentativa < TENTATIVAS_DE_RELIGAR - 1:
            time.sleep(2)

    _marcar_conexao("caida", str(guardada.get("serial") or ""))
    return {
        "estado": "caida",
        "tentativas": TENTATIVAS_DE_RELIGAR,
        "motivo": (
            "A conexão caiu e não voltou. Quase sempre é a tela do celular apagada: "
            "acenda a tela e eu tento de novo na próxima rodada. Se persistir, confira "
            "se a Depuração sem fio continua ativa."
        ),
    }


def vigiar_conexao(
    *,
    rodar: Callable[[list[str]], tuple[int, str, str]] | None = None,
    intervalo: int = INTERVALO_DA_VIGIA_DE_CONEXAO,
    parar: "threading.Event | None" = None,
) -> None:
    """O laço: olha de tempos em tempos e, se caiu, levanta. Roda para sempre."""
    while True:
        if parar is not None and parar.is_set():
            return
        try:
            religar_se_preciso(rodar=rodar)
        except Exception:  # noqa: BLE001 - o laço não pode morrer
            pass
        if parar is not None:
            if parar.wait(intervalo):
                return
        else:
            time.sleep(intervalo)


def _garantir_vigia_de_conexao() -> bool:
    """Sobe o laço da conexão — um só, sempre."""
    global _VIGIA_DE_CONEXAO
    with _TRAVA_DO_VIGIA:
        if _VIGIA_DE_CONEXAO is not None and _VIGIA_DE_CONEXAO.is_alive():
            return False
        _VIGIA_DE_CONEXAO = threading.Thread(
            target=vigiar_conexao, daemon=True, name="jarvis-conexao"
        )
        _VIGIA_DE_CONEXAO.start()
        return True


# ---------------------------------------------------------------------------
# O túnel que faz o celular tratar o JARVIS como "localhost" (0.99.11)
# ---------------------------------------------------------------------------
#
# Pedido do dono: "bora chamar o JARVIS pelo celular". O chat já responde a
# qualquer aparelho da casa (o `_mesma_origem` aceita; o token só é exigido para
# gravar/instalar). O bloqueio real é **a voz**, e ele é do navegador, não nosso:
#
#   Em `http://192.168.15.8:8000` o Chrome entrega `navigator.mediaDevices`
#   como `undefined` — sem "permissão negada", sem diálogo, sem nada. Contexto
#   inseguro. O microfone só existe em HTTPS ou em `localhost`.
#
# A saída não exige certificado nem comprar nada: `adb reverse` faz o
# `localhost` **do celular** apontar para a porta do PC. O Chrome do aparelho lê
# `http://localhost:8000`, considera contexto seguro (a especificação trata
# localhost como seguro) e libera o microfone. O tráfego passa pelo `adb`, que
# já está pareado — nada de porta aberta no roteador.
#
# Sem isto o dono teria três caminhos ruins: comprar certificado, configurar
# Tailscale, ou descobrir no meio do teste que o botão de voz não faz nada.

# A porta que o JARVIS usa. É a mesma que o `iniciar.py` sobe.
PORTA_DO_JARVIS = 8000


def _executar(rodar: Callable[[list[str]], tuple[int, str, str]] | None, argumentos: list[str]):
    """Roda uma linha do `adb` — de verdade ou pelo executor de mentira."""
    if rodar is not None:
        return rodar(argumentos)
    return anatomia._rodar(argumentos)  # noqa: SLF001


def _valores_do_reverse(saida: str) -> dict[str, str]:
    """Lê o `adb reverse --list`: `host-15 tcp:8000 tcp:8000` → mapa."""
    mapa: dict[str, str] = {}
    for linha in (saida or "").splitlines():
        limpo = linha.strip()
        if not limpo or "list" in limpo.lower():
            continue
        # Formato: "<serial> tcp:<device_port> tcp:<host_port>"
        pedacos = limpo.split()
        portas = [p for p in pedacos if p.startswith("tcp:")]
        if len(portas) >= 2:
            mapa[portas[0]] = portas[1]
    return mapa


def tunel_para_o_celular(
    *,
    rodar: Callable[[list[str]], tuple[int, str, str]] | None = None,
    porta: int = PORTA_DO_JARVIS,
) -> dict[str, Any]:
    """Liga o `adb reverse` — o celular passa a alcançar o JARVIS em `localhost`.

    Devolve o endereço para digitar no aparelho e, quando não dá, o motivo em
    uma frase que aponta o próximo passo (não "tente de novo").
    """
    try:
        adb = anatomia._adb()  # noqa: SLF001
    except Exception as exc:  # noqa: BLE001 - sem adb não há túnel
        return {
            "ok": False,
            "motivo": f"O `adb` não está disponível ({exc}).",
            "o_que_fazer": "Instale as ferramentas de plataforma do Android e tente de novo.",
        }

    # Só faz sentido com aparelho conectado: o túnel mora na conexão dele.
    atuais = aparelhos_conectados(rodar=rodar)
    prontos = [a for a in atuais if a.get("estado") == "device"]
    if not prontos:
        return {
            "ok": False,
            "motivo": (
                "Nenhum celular conectado ao `adb` agora. O túnel vive na conexão — "
                "sem ela, `adb reverse` não tem onde existir."
            ),
            "o_que_fazer": "Conecte o celular primeiro (Conectar, ou o QR) e rode de novo.",
            "aparelhos": atuais,
        }
    serial = str(prontos[0].get("serial") or "").strip()

    argumentos = [adb]
    if serial:
        argumentos += ["-s", serial]
    argumentos += ["reverse", f"tcp:{porta}", f"tcp:{porta}"]
    codigo, saida, erro = _executar(rodar, argumentos)

    url = f"http://localhost:{porta}"
    if codigo != 0:
        return {
            "ok": False,
            "serial": serial,
            "motivo": (
                f"O `adb` recusou o túnel: {(erro or saida or '').strip()[:160] or 'sem mensagem'}"
            ),
            "o_que_fazer": (
                "Confira se o aparelho continua em `device` (tela acesa, Depuração sem fio "
                "ativa). O túnel cai quando a conexão cai."
            ),
        }

    # Confirma que o mapeamento existe de fato: `adb reverse` pode responder 0
    # e não registrar nada (acontece com `adbd` velho).
    # 0.99.14 — um `reverse` antigo sobrando (de outra porta do JARVIS, ou do
    # 5555 por engano de versao anterior) fica no aparelho e confunde: a lista
    # mostra mapeamentos que ninguém pediu. Limpar os nossos antes de reclamar
    # que é o mesmo.
    limpar = [adb] + (["-s", serial] if serial else []) + ["reverse", "--remove-all"]
    try:
        _executar(rodar, limpar)
    except Exception:  # noqa: BLE001 - limpar é higiene, não requisito
        pass
    refazer = [adb] + (["-s", serial] if serial else []) + [
        "reverse", f"tcp:{porta}", f"tcp:{porta}"
    ]
    _c, _s, _e = _executar(rodar, refazer)

    conferir = [adb] + (["-s", serial] if serial else []) + ["reverse", "--list"]
    _c2, lista, _e2 = _executar(rodar, conferir)
    mapa = _valores_do_reverse(lista)
    if mapa and f"tcp:{porta}" not in mapa:
        return {
            "ok": False,
            "serial": serial,
            "motivo": "O `adb` disse ok, mas o mapeamento não apareceu na lista.",
            "o_que_fazer": "Rode de novo; se persistir, atualize as ferramentas de plataforma.",
        }

    return {
        "ok": True,
        "serial": serial,
        "url": url,
        "porta": porta,
        "mapeamento": mapa,
        "resumo": (
            f"Túnel ligado. No celular, abra {url} — o navegador trata `localhost` como "
            "contexto seguro, então **o microfone funciona** sem HTTPS nem certificado, "
            "e o tráfego passa pelo próprio `adb` (nada aberto no roteador)."
        ),
        "aviso": (
            "O túnel morre quando a conexão cai (inclusive quando a tela apaga). "
            "A vigia da conexão religa o aparelho, mas o túnel precisa ser refeito: "
            "rode isto de novo — ou peça \"chamar o jarvis pelo celular\"."
        ),
    }


def microfone_no_celular(
    *,
    rodar: Callable[[list[str]], tuple[int, str, str]] | None = None,
    porta: int = PORTA_DO_JARVIS,
) -> dict[str, Any]:
    """Responde a pergunta do dono: *como falo com o JARVIS pelo celular?*

    Duas coisas diferentes, e confundi-las custa uma tarde:

    - **Digitar** no celular: já funciona por `http://IP_DO_PC:8000` (o chat não
      pede token; só gravar/instalar pede).
    - **Falar** (microfone): só em contexto seguro. O caminho curto é o túnel.
    """
    tunel = tunel_para_o_celular(rodar=rodar, porta=porta)
    if tunel.get("ok"):
        return {
            "ok": True,
            "modo": "tunel",
            "url": tunel["url"],
            "microfone": True,
            "resumo": tunel["resumo"],
            "aviso": tunel["aviso"],
            "passos": [
                f"No PC: túnel ligado (porta {porta}).",
                f"No celular: abra {tunel['url']} no Chrome.",
                "Aceite o microfone quando o navegador pedir — e adicione à tela inicial.",
                "Se a conexão cair, peça de novo: \"chamar o jarvis pelo celular\".",
            ],
        }

    try:
        from . import acesso_celular  # noqa: PLC0415

        ip = acesso_celular.ip_da_maquina()
    except Exception:  # noqa: BLE001
        ip = ""
    return {
        "ok": False,
        "modo": "rede",
        "url": f"http://{ip}:{porta}" if ip else "",
        "microfone": False,
        "resumo": (
            "Sem túnel, o celular alcança o JARVIS pelo endereço de rede e você pode "
            "**digitar** normalmente. Só o microfone não funciona: em `http://` numa rede "
            "o Chrome não entrega o microfone, e não é permissão — `navigator.mediaDevices` "
            "vem `undefined`."
        ),
        "motivo": tunel.get("motivo"),
        "o_que_fazer": tunel.get("o_que_fazer") or "Conecte o celular e rode de novo.",
        "alternativa_sem_adb": (
            "Se não quiser depender do `adb`, no Chrome do celular abra "
            "`chrome://flags/#unsafely-treat-insecure-origin-as-secure`, adicione o "
            f"endereço `{f'http://{ip}:{porta}' if ip else 'http://IP_DO_PC:8000'}` e reinicie "
            "o navegador. É gambiarra e o Chrome avisa isso; o túnel é o caminho limpo."
        ),
    }
