"""Mercado: cotação de verdade, sem biblioteca nova e sem arriscar dinheiro.

O dono mandou uma lista de repositórios de trading e disse *“quero o JARVIS
fazendo isso por mim”*, com o objetivo de ganhar dinheiro. Antes de responder
com uma lista de programas para instalar, esta camada respondeu a única pergunta
que decide as outras: **o JARVIS vê o preço de uma ação hoje, sozinho?**

Estes testes não tocam a rede: a função de transporte (`_pegar`) é injetada, e as
respostas são as da documentação da brapi e da AwesomeAPI.
"""
from __future__ import annotations

import pytest

from server import mercado


@pytest.fixture(autouse=True)
def _rede_ligada(monkeypatch):
    """A leitura de rede é travada por `JARVIS_HOST_REDE`, como no resto do app."""
    monkeypatch.setenv("JARVIS_HOST_REDE", "1")


@pytest.fixture(autouse=True)
def _sem_token(monkeypatch):
    monkeypatch.delenv("BRAPI_TOKEN", raising=False)


RESPOSTA_BRAPI = {
    "results": [
        {
            "symbol": "PETR4",
            "shortName": "PETR4",
            "longName": "Petroleo Brasileiro SA Pfd",
            "currency": "BRL",
            "regularMarketPrice": 36.65,
            "regularMarketDayHigh": 37.27,
            "regularMarketDayLow": 36.45,
            "regularMarketChange": -0.35,
            "regularMarketChangePercent": -0.95,
            "regularMarketTime": "2026-02-08T16:24:54.000Z",
            "regularMarketVolume": 27681100,
        }
    ]
}

RESPOSTA_CAMBIO = {
    "USDBRL": {
        "code": "USD",
        "codein": "BRL",
        "bid": "5.4312",
        "ask": "5.4318",
        "pctChange": "0.32",
        "create_date": "2026-10-23 14:31:00",
    }
}


def test_a_cotacao_vira_uma_frase_que_o_dono_le(monkeypatch):
    """A resposta é para ser lida, não um JSON: preço, seta, mínima/máxima e hora."""
    pedidos: list[str] = []

    def ler(url, headers=None):
        pedidos.append(url)
        return RESPOSTA_BRAPI

    dados = mercado.cotacao("PETR4", ler=ler)
    assert dados["ticker"] == "PETR4"
    assert dados["preco"] == 36.65
    assert "R$ 36,65" in dados["resposta"]
    assert "▼" in dados["resposta"], "a variação negativa tem de aparecer como queda"
    assert "-0,95%" in dados["resposta"] or "−0,95%" in dados["resposta"]
    assert pedidos and pedidos[0].endswith("/quote/PETR4")
    # Nunca, em nenhum caminho, o programa opera ou manda operar.
    assert dados["operou_algo"] is False


def test_a_resposta_diz_o_atraso_do_plano_gratis():
    """Sem isto o dono acha que está vendo o preço do segundo e decide errado.

    Num app que fala de dinheiro, o número solto é pior que a ausência dele: o
    `36,65` parece exato. O atraso de ~30 min vai junto com o preço, sempre.
    """
    dados = mercado.cotacao("PETR4", ler=lambda url, headers=None: RESPOSTA_BRAPI)
    assert "30" in dados["atraso"]
    assert "atraso" in dados["atraso"].lower()


def test_o_ticker_e_limpo_antes_de_virar_endereco():
    """`petr4`, `PETR4.SA` e `PETR4 ` são a mesma ação; o `.SA` é do Yahoo."""
    vistos: list[str] = []

    def ler(url, headers=None):
        vistos.append(url)
        return RESPOSTA_BRAPI

    for escrito in ("petr4", " PETR4 ", "PETR4.SA", "petr4.sa"):
        mercado.cotacao(escrito, ler=ler)
    assert all(url.endswith("/quote/PETR4") for url in vistos), vistos


def test_sem_token_o_erro_diz_quais_quatro_funcionam():
    """401 sem explicação vira "não achei a ação", que é falso.

    A brapi libera PETR4, MGLU3, VALE3 e ITUB4 sem chave. Quem tenta outro código
    e recebe "não encontrei" conclui que o app está quebrado — quando o que falta
    é uma chave grátis que leva 2 minutos para criar.
    """
    # Pelo caminho de verdade: o `_pegar` real é quem traduz o 401, então o
    # teste o exercita com um `httpx` falso que devolve 401.
    import httpx
    import pytest as _pytest

    class Resposta401:
        status_code = 401
        text = ""

    monkeypatch = _pytest.MonkeyPatch()
    monkeypatch.setattr(httpx, "get", lambda *a, **k: Resposta401())
    try:
        with pytest.raises(mercado.MercadoError) as erro:
            mercado.cotacao("WEGE3")
    finally:
        monkeypatch.undo()

    assert mercado.TICKERS_SEM_CHAVE == ("PETR4", "MGLU3", "VALE3", "ITUB4")
    texto = str(erro.value)
    # A frase tem de nomear os quatro: "pediu token" sem dizer quais funcionam
    # deixa o dono sem saber o que tentar.
    for ticker in mercado.TICKERS_SEM_CHAVE:
        assert ticker in texto, f"a mensagem não diz que {ticker} funciona sem chave"
    assert "BRAPI_TOKEN" in texto


def test_com_token_o_pedido_leva_o_cabecalho(monkeypatch):
    monkeypatch.setenv("BRAPI_TOKEN", "abc123")
    vistos: list[dict[str, str]] = []

    def ler(url, headers=None):
        vistos.append(dict(headers or {}))
        return RESPOSTA_BRAPI

    mercado.cotacao("WEGE3", ler=ler)
    assert vistos[0].get("Authorization") == "Bearer abc123"


def test_o_cambio_funciona_sem_chave_nenhuma():
    dados = mercado.cambio(
        "dólar", ler=lambda url, headers=None: RESPOSTA_CAMBIO
    )
    assert "5,43" in dados["resposta"]
    assert "Dólar" in dados["resposta"]
    assert dados["operou_algo"] is False


def test_moeda_desconhecida_diz_o_que_existe():
    with pytest.raises(mercado.MercadoError) as erro:
        mercado.cambio("iene", ler=lambda url, headers=None: {})
    assert "dólar" in str(erro.value).lower()


def test_rede_desligada_nao_vira_excecao_de_rede(monkeypatch):
    """A trava é uma linha do `.env`, e a frase tem de dizer isso."""
    monkeypatch.delenv("JARVIS_HOST_REDE", raising=False)
    with pytest.raises(mercado.MercadoError) as erro:
        mercado.cotacao("PETR4", ler=lambda url, headers=None: RESPOSTA_BRAPI)
    assert "JARVIS_HOST_REDE" in str(erro.value)
    assert ".env" in str(erro.value)


def test_a_carteira_separa_quem_subiu_e_quem_caiu():
    """Numa lista de 3 papéis, o resumo responde o que o dono quer saber primeiro."""
    def ler(url, headers=None):
        if "VALE3" in url:
            return {"results": [{"symbol": "VALE3", "regularMarketPrice": 61.2,
                                 "regularMarketChangePercent": 1.4, "currency": "BRL"}]}
        if "MGLU3" in url:
            return {"results": [{"symbol": "MGLU3", "regularMarketPrice": 8.1,
                                 "regularMarketChangePercent": -2.6, "currency": "BRL"}]}
        return RESPOSTA_BRAPI

    dados = mercado.carteira(["PETR4", "VALE3", "MGLU3"], ler=ler)
    assert dados["subiram"] == ["VALE3"]
    assert dados["cairam"] == ["PETR4", "MGLU3"]
    assert "subiu: VALE3" in dados["resposta"]
    assert dados["operou_algo"] is False


def test_um_papel_que_falha_nao_derruba_os_outros():
    """Falha parcial é informação, não erro total: o resto da carteira aparece."""
    def ler(url, headers=None):
        if "XXXX" in url:
            raise mercado.MercadoError("O código não existe na brapi.")
        return RESPOSTA_BRAPI

    dados = mercado.carteira(["PETR4", "XXXX"], ler=ler)
    assert len(dados["cotacoes"]) == 1
    assert dados["falhas"][0]["ticker"] == "XXXX"
    assert "Não consegui: XXXX" in dados["resposta"]


def test_muitos_papeis_de_uma_vez_e_recusado_com_o_motivo():
    """20 chamadas por minuto no plano grátis: 13 papéis já estouram o limite."""
    with pytest.raises(mercado.MercadoError) as erro:
        mercado.carteira([f"AAAA{i}" for i in range(13)], ler=lambda *a, **k: {})
    assert "12" in str(erro.value)


def test_erro_de_rede_vira_frase_e_nao_stack_trace(monkeypatch):
    """PC sem internet tem de dizer isso, não `ConnectError`."""
    import httpx

    def explodir(*_a, **_k):
        raise httpx.ConnectError("sem rota")

    monkeypatch.setattr(httpx, "get", explodir)
    with pytest.raises(mercado.MercadoError) as erro:
        mercado.cotacao("PETR4", ler=None)
    texto = str(erro.value)
    assert "internet" in texto.lower() or "cotação" in texto.lower()
    assert "ConnectError" not in texto, "nome de exceção não é explicação para o dono"
