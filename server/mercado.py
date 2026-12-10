"""Mercado: cotação de verdade da B3 e do dólar, sem biblioteca e sem instalar.

## A pergunta que abriu esta camada

O dono mandou uma lista de repositórios de trading — Freqtrade, StockSharp,
Howtrader — e disse o que queria: *“quero o JARVIS fazendo isso por mim”*.
Antes de responder com uma lista de programas para instalar, vale medir uma
coisa: **o JARVIS consegue ver o preço de uma ação hoje, sozinho?**

Se não consegue, nada daquela lista funciona — todos eles dependem de cotação. Se
consegue, dá para começar pelo que presta e deixar o resto para quando houver
motivo.

## Por que sem biblioteca

`yfinance`, `pandas` e `numpy` somam centenas de megabytes e não rodam no PC de
3,7 GB sem tropeço — e o projeto é `stdlib + httpx` de propósito. A cotação que
importa chega por HTTP puro:

- **brapi.dev** — API brasileira, plano gratuito de 15 000 chamadas por mês. Os
  quatro tickers de teste (PETR4, MGLU3, VALE3, ITUB4) respondem **sem chave**;
  os outros pedem um token grátis em `brapi.dev/dashboard`.
- **AwesomeAPI** — câmbio (dólar, euro) sem chave nenhuma, e cripto.

Os dois são JSON por `GET`. Uma cotação são ~2 KB. É o tipo de coisa que um PC de
4 GB faz sem sentir.

## O que esta camada **não** faz, e diz isso na resposta

- **não** opera: não compra, não vende, não conecta em corretora, não guarda
  senha de corretora. Nenhum comando aqui tem efeito no mundo.
- **não** promete lucro, não gera "sinal", não faz backtest — backtest de
  verdade precisa de anos de história e de um motor como o do Freqtrade; fingir
  isso com quatro pontos de preço seria mentira com cara de número.
- **não** substitui o home broker: é leitura de preço, para decidir com
  informação em vez de com memória.

Os dados vêm com atraso (a brapi gratuita tem ~30 min) e a resposta **diz** o
atraso, para ninguém operar achando que está vendo o preço do segundo.

## A trava

`JARVIS_HOST_REDE=1`, a mesma de toda leitura de rede — e `httpx`, que já está no
`requirements.txt`. Nada novo para instalar.
"""
from __future__ import annotations

import os
from datetime import datetime, timezone
from typing import Any, Callable

from . import sistema

AMBIENTE_TOKEN = "BRAPI_TOKEN"

# Os quatro que a brapi libera sem chave. Serve para a skill funcionar no
# primeiro clique, antes de o dono criar conta em lugar nenhum.
TICKERS_SEM_CHAVE = ("PETR4", "MGLU3", "VALE3", "ITUB4")

URL_BRAPI = "https://brapi.dev/api/quote/{ticker}"
URL_CAMBIO = "https://economia.awesomeapi.com.br/json/last/{par}"

MOEDAS = {
    "dolar": "USD-BRL",
    "dólar": "USD-BRL",
    "usd": "USD-BRL",
    "euro": "EUR-BRL",
    "eur": "EUR-BRL",
    "bitcoin": "BTC-BRL",
    "btc": "BTC-BRL",
}

TEMPO_LIMITE = 12.0
AGENTE = "jarvis-mercado/1.0 (+local)"


class MercadoError(Exception):
    """Erro que vira frase para o dono, não stack trace."""


def _limpar_ticker(bruto: str) -> str:
    """`petr4`, `PETR4.SA`, `petr4 ` → `PETR4`.

    O dono vai digitar de tudo. O sufixo `.SA` é o do Yahoo e não existe na
    brapi: mandar assim devolveria 404 e a resposta pareceria "não achei essa
    ação", que é falso — a ação existe, o endereço é que estava errado.
    """
    texto = (bruto or "").strip().upper()
    for enfeite in (" ", ".SA", ".BVMF"):
        texto = texto.replace(enfeite, "")
    if not texto:
        raise MercadoError("Me diga o código da ação — por exemplo `PETR4`.")
    if not texto.replace("5", "5").isalnum():
        raise MercadoError(f"`{bruto}` não parece um código de ação.")
    if len(texto) > 12:
        raise MercadoError(f"`{bruto}` é comprido demais para um código de ação.")
    return texto


def tem_token() -> bool:
    """Há token da brapi configurado? Sem ele, só os quatro de teste respondem."""
    return bool((os.environ.get(AMBIENTE_TOKEN) or "").strip())


def _pegar(url: str, headers: dict[str, str] | None = None) -> dict[str, Any]:
    """`GET` que devolve JSON, com erro em português em vez de exceção do `httpx`."""
    try:
        import httpx  # noqa: PLC0415
    except ImportError as exc:  # pragma: no cover - httpx está no requirements
        raise MercadoError("Falta o `httpx` nesta instalação (`pip install httpx`).") from exc
    cabecalhos = {"User-Agent": AGENTE, "Accept": "application/json"}
    cabecalhos.update(headers or {})
    try:
        resposta = httpx.get(url, headers=cabecalhos, timeout=TEMPO_LIMITE, follow_redirects=True)
    except Exception as exc:  # noqa: BLE001 - rede cai por mil motivos
        # `ConnectError`, `ReadTimeout` e `SSLError` dizem o mesmo ao dono: não
        # chegou. O nome da classe só serve para quem lê o código — na resposta
        # ele assusta e não ajuda. A pista certa é o que conferir.
        motivo = "sem resposta"
        nome = type(exc).__name__.lower()
        if "timeout" in nome or "timed" in nome:
            motivo = "o serviço demorou demais para responder"
        elif "connect" in nome:
            motivo = "não cheguei ao serviço de cotação"
        elif "ssl" in nome or "certificate" in nome:
            motivo = "a conexão segura foi recusada"
        raise MercadoError(
            f"Não consegui a cotação: {motivo}. Confira se o PC está na internet "
            "e tente de novo."
        ) from exc
    if resposta.status_code == 401:
        raise MercadoError(
            "A brapi pediu token para este código. Só "
            + ", ".join(TICKERS_SEM_CHAVE)
            + " respondem sem chave. Crie a sua em brapi.dev/dashboard (é grátis, "
            "15 000 chamadas por mês) e coloque no `.env` como "
            f"`{AMBIENTE_TOKEN}=...`."
        )
    if resposta.status_code == 404:
        raise MercadoError("O código não existe na brapi. Confira a grafia (ex.: PETR4).")
    if resposta.status_code == 429:
        raise MercadoError(
            "A brapi recusou por limite de chamadas (o plano grátis permite 20 por "
            "minuto). Espere um minuto e tente de novo."
        )
    if resposta.status_code >= 400:
        raise MercadoError(f"O serviço de cotação respondeu {resposta.status_code}.")
    try:
        return resposta.json()
    except Exception as exc:  # noqa: BLE001
        raise MercadoError("O serviço respondeu algo que não é JSON.") from exc


def _exigir_rede() -> None:
    """Mesma trava do resto do projeto: leitura de rede é uma linha no `.env`."""
    if os.environ.get("JARVIS_HOST_REDE", "0") != "1":
        raise MercadoError(
            "Ler cotação é rede, e a rede está desligada. Acrescente "
            "`JARVIS_HOST_REDE=1` no `.env` (na pasta do JARVIS) e rode de novo — "
            "é uma linha do arquivo, não um comando."
        )


def _quando(bruto: str) -> str:
    """A hora do pregão em texto, no fuso do dono, sem inventar se não vier."""
    if not bruto:
        return ""
    try:
        momento = datetime.fromisoformat(bruto.replace("Z", "+00:00"))
    except ValueError:
        return bruto
    try:
        from datetime import timedelta  # noqa: PLC0415

        # Brasil é UTC-3 o ano todo (o horário de verão acabou em 2019). Escrever
        # o fuso à mão é mais honesto do que depender do fuso do PC de quem roda.
        momento = momento.astimezone(timezone.utc) - timedelta(hours=3)
    except Exception:  # noqa: BLE001
        pass
    return momento.strftime("%d/%m/%Y %H:%M")


def _atraso_da_brapi() -> str:
    """O plano grátis atrasa ~30 min. Dizer isso é o que evita operar no escuro."""
    return (
        "Pelo plano grátis da brapi, a cotação chega com **~30 minutos** de atraso. "
        "Serve para acompanhar e decidir com calma; **não** serve para operação "
        "de segundos."
    )


def _formatar_numero(valor: Any, casas: int = 2) -> str:
    try:
        numero = float(valor)
    except (TypeError, ValueError):
        return "—"
    # Formato brasileiro: 1.234,56. Sem `locale` (que varia por PC).
    inteiro, _, decimal = f"{numero:,.{casas}f}".partition(".")
    return inteiro.replace(",", ".") + ("," + decimal if decimal else "")


def cotacao(ticker: str, *_: Any, ler: Callable[..., dict[str, Any]] | None = None) -> dict[str, Any]:
    """Cotação de agora de uma ação da B3 — preço, variação, máxima e mínima."""
    _exigir_rede()
    codigo = _limpar_ticker(ticker)
    ler = ler or _pegar
    cabecalhos: dict[str, str] = {}
    token = (os.environ.get(AMBIENTE_TOKEN) or "").strip()
    if token:
        cabecalhos["Authorization"] = f"Bearer {token}"

    dados = ler(URL_BRAPI.format(ticker=codigo), cabecalhos)
    resultados = dados.get("results") or dados.get("stocks") or []
    if isinstance(resultados, dict):
        resultados = [resultados]
    if not resultados:
        sem_chave = "" if tem_token() else (
            " Sem token, só PETR4, MGLU3, VALE3 e ITUB4 respondem."
        )
        raise MercadoError(f"Não encontrei cotação para `{codigo}`.{sem_chave}")

    acao = resultados[0]
    # A brapi v1 põe os números na raiz; a v2 aninha em `data`.
    numeros = acao.get("data") if isinstance(acao.get("data"), dict) else acao
    preco = numeros.get("regularMarketPrice")
    if preco is None:
        raise MercadoError(f"A brapi respondeu sobre `{codigo}`, mas sem o preço de agora.")

    variacao = numeros.get("regularMarketChangePercent")
    try:
        variacao_num = float(variacao)
    except (TypeError, ValueError):
        variacao_num = None
    seta = ""
    if variacao_num is not None:
        seta = "▲" if variacao_num > 0 else ("▼" if variacao_num < 0 else "•")

    quando = _quando(str(numeros.get("regularMarketTime") or ""))
    nome = str(acao.get("longName") or acao.get("shortName") or codigo)
    moeda = str(numeros.get("currency") or acao.get("currency") or "BRL")
    simbolo = "R$" if moeda.upper() == "BRL" else moeda

    partes = [f"{simbolo} {_formatar_numero(preco)}"]
    if variacao_num is not None:
        partes.append(f"{seta} {_formatar_numero(variacao_num)}% no dia")
    if numeros.get("regularMarketDayLow") is not None and numeros.get("regularMarketDayHigh") is not None:
        partes.append(
            "mínima "
            + _formatar_numero(numeros["regularMarketDayLow"])
            + " / máxima "
            + _formatar_numero(numeros["regularMarketDayHigh"])
        )
    resposta = f"**{codigo}** ({nome}): " + ", ".join(partes) + "."
    if quando:
        resposta += f" Pregão de {quando} (horário de Brasília)."

    return {
        "ticker": codigo,
        "nome": nome,
        "preco": preco,
        "moeda": moeda,
        "variacao_percentual": variacao_num,
        "minima_do_dia": numeros.get("regularMarketDayLow"),
        "maxima_do_dia": numeros.get("regularMarketDayHigh"),
        "volume": numeros.get("regularMarketVolume"),
        "pregao": quando,
        "resposta": resposta,
        # O limite vai junto com o número: quem lê decide melhor sabendo que
        # está vendo o preço de meia hora atrás.
        "atraso": _atraso_da_brapi(),
        "operou_algo": False,
    }


def cambio(moeda: str, *_: Any, ler: Callable[..., dict[str, Any]] | None = None) -> dict[str, Any]:
    """Dólar, euro ou bitcoin em reais — sem chave e sem cadastro."""
    _exigir_rede()
    chave = (moeda or "").strip().lower()
    par = MOEDAS.get(chave)
    if not par:
        raise MercadoError(
            "Eu sei o dólar, o euro e o bitcoin. Peça assim: `quanto está o dólar`."
        )
    ler = ler or _pegar
    dados = ler(URL_CAMBIO.format(par=par))
    item = dados.get(par.replace("-", "")) or dados.get(par)
    if not isinstance(item, dict):
        # A AwesomeAPI devolve a chave sem o hífen (USDBRL). Cobrir as duas.
        candidatos = [v for v in dados.values() if isinstance(v, dict)]
        item = candidatos[0] if candidatos else None
    if not isinstance(item, dict):
        raise MercadoError("O serviço de câmbio respondeu sem o valor.")

    valor = item.get("bid") or item.get("ask")
    variacao = item.get("pctChange")
    rotulo = {"USD-BRL": "Dólar", "EUR-BRL": "Euro", "BTC-BRL": "Bitcoin"}[par]
    resposta = f"**{rotulo}**: R$ {_formatar_numero(valor)}"
    try:
        variacao_num = float(variacao)
    except (TypeError, ValueError):
        variacao_num = None
    if variacao_num is not None:
        seta = "▲" if variacao_num > 0 else ("▼" if variacao_num < 0 else "•")
        resposta += f" ({seta} {_formatar_numero(variacao_num)}% no dia)"
    resposta += "."
    quando = _quando(str(item.get("create_date") or ""))
    if quando:
        resposta += f" Atualizado em {quando} (horário de Brasília)."

    return {
        "moeda": rotulo,
        "par": par,
        "valor_em_reais": valor,
        "variacao_percentual": variacao_num,
        "atualizado": quando,
        "resposta": resposta,
        "fonte": "AwesomeAPI (Banco Central)",
        "operou_algo": False,
    }


def carteira(tickers: list[str], *_: Any, ler: Callable[..., dict[str, Any]] | None = None) -> dict[str, Any]:
    """Vários papéis de uma vez, com o resumo de quem subiu e quem caiu."""
    _exigir_rede()
    if not tickers:
        raise MercadoError("Me diga quais ações acompanhar (ex.: PETR4, VALE3).")
    if len(tickers) > 12:
        raise MercadoError(
            "São muitos de uma vez — o plano grátis da brapi faz 20 chamadas por "
            "minuto. Mande até 12."
        )
    linhas: list[dict[str, Any]] = []
    falhas: list[dict[str, str]] = []
    for bruto in tickers:
        try:
            linhas.append(cotacao(bruto, ler=ler))
        except MercadoError as exc:
            falhas.append({"ticker": str(bruto), "motivo": str(exc)})
    if not linhas:
        motivos = "; ".join(f"{f['ticker']}: {f['motivo']}" for f in falhas)
        raise MercadoError(f"Não consegui cotação de nenhum: {motivos}")

    subiram = [l["ticker"] for l in linhas if (l.get("variacao_percentual") or 0) > 0]
    cairam = [l["ticker"] for l in linhas if (l.get("variacao_percentual") or 0) < 0]
    resposta = " | ".join(l["resposta"].split(".")[0] for l in linhas) + "."
    resumo = []
    if subiram:
        resumo.append("subiu: " + ", ".join(subiram))
    if cairam:
        resumo.append("caiu: " + ", ".join(cairam))
    if resumo:
        resposta += " Hoje " + "; ".join(resumo) + "."
    if falhas:
        resposta += " Não consegui: " + ", ".join(f["ticker"] for f in falhas) + "."

    return {
        "cotacoes": linhas,
        "falhas": falhas,
        "subiram": subiram,
        "cairam": cairam,
        "resposta": resposta,
        "atraso": _atraso_da_brapi(),
        "operou_algo": False,
    }


def sem_token() -> dict[str, Any]:
    """O que dá para fazer **hoje**, sem criar conta em lugar nenhum."""
    return {
        "tem_token": tem_token(),
        "tickers_sem_chave": list(TICKERS_SEM_CHAVE),
        "como_ter_mais": (
            "Crie a chave grátis em brapi.dev/dashboard e acrescente "
            f"`{AMBIENTE_TOKEN}=...` no `.env`. São 15 000 chamadas por mês."
        ),
        "cambio": "Dólar, euro e bitcoin funcionam sem chave nenhuma.",
    }
