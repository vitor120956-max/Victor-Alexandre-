"""Quem está na rede: o que dá para saber sem senha do roteador.

Contrato: **não acusar intruso por engano**. O erro clássico aqui é tratar MAC
aleatório (privacidade de Wi-Fi do iOS/Android) como invasor — o que faria o
dono trocar a senha da casa por causa do próprio celular.
"""
from __future__ import annotations

from server import casa


def test_reconhece_samsung_apple_e_raspberry_pelo_mac():
    assert casa.classificar({"mac": "8c:77:12:aa:bb:cc"})["fabricante"] == "Samsung"
    assert casa.classificar({"mac": "3c:22:fb:11:22:33"})["fabricante"] == "Apple"
    assert casa.classificar({"mac": "b8:27:eb:12:34:56"})["fabricante"] == "Raspberry Pi"


def test_fabricante_desconhecido_nao_e_inventado():
    """OUI fora da lista: melhor dizer que não sabe do que chutar."""
    dados = casa.classificar({"mac": "02:00:00:00:00:01"})
    assert dados["fabricante"] == ""
    assert dados["certeza"] == "baixa"


def test_nome_do_host_vence_o_mac():
    """“iPhone-de-Ana” diz mais do que o fabricante do chip."""
    dados = casa.classificar({"mac": "00:00:00:00:00:00", "nome": "iPhone-de-Ana"})
    assert dados["tipo"] == "iPhone"
    assert dados["certeza"] == "nome"


def test_mac_aleatorio_e_detectado():
    """MAC com o bit de local-admin ligado muda a cada rede — não identifica."""
    assert casa._mac_aleatorio("da:a1:19:00:11:22") is True
    assert casa._mac_aleatorio("8c:77:12:aa:bb:cc") is False


def test_aparelho_com_mac_aleatorio_nao_e_intruso():
    """O falso positivo caro: trocar a senha do Wi-Fi por causa do próprio celular."""
    retrato = {
        "executado": True,
        "rede": "192.168.15.0/24",
        "pc": "192.168.15.5",
        "hosts": [
            {"ip": "192.168.15.99", "mac": "da:a1:19:00:11:22", "nome": "", "portas": []},
        ],
    }
    original = casa.celular.rede
    try:
        casa.celular.rede = lambda **_: retrato  # type: ignore[assignment]
        avaliacao = casa.avaliar(conhecidos=["8c:77:12:aa:bb:cc"])
    finally:
        casa.celular.rede = original
    assert avaliacao["desconhecidos"] == []
    assert "privacidade" in avaliacao["dispositivos"][0]["situacao"]


def test_aparelho_fora_da_lista_e_sinalizado():
    retrato = {
        "executado": True,
        "rede": "192.168.15.0/24",
        "pc": "192.168.15.5",
        "hosts": [
            {"ip": "192.168.15.10", "mac": "3c:22:fb:11:22:33", "nome": "", "portas": []},
            {"ip": "192.168.15.50", "mac": "b8:27:eb:12:34:56", "nome": "raspberrypi", "portas": []},
        ],
    }
    original = casa.celular.rede
    try:
        casa.celular.rede = lambda **_: retrato  # type: ignore[assignment]
        avaliacao = casa.avaliar(conhecidos=["b8:27:eb:12:34:56"])
    finally:
        casa.celular.rede = original
    assert len(avaliacao["desconhecidos"]) == 1
    assert avaliacao["desconhecidos"][0]["ip"] == "192.168.15.10"
    assert "não bateram" in avaliacao["resumo"]


def test_sem_lista_de_conhecidos_nao_ha_acusacao():
    """Sem saber o que é seu, tudo vira “não classificado” — nunca “intruso”."""
    retrato = {
        "executado": True,
        "hosts": [{"ip": "192.168.15.10", "mac": "3c:22:fb:11:22:33", "nome": "", "portas": []}],
    }
    original = casa.celular.rede
    try:
        casa.celular.rede = lambda **_: retrato  # type: ignore[assignment]
        avaliacao = casa.avaliar()
    finally:
        casa.celular.rede = original
    assert avaliacao["desconhecidos"] == []
    assert avaliacao["dispositivos"][0]["situacao"] == "não classificado"


def test_a_senha_do_roteador_nao_fica_no_env():
    """A resposta ao pedido do dono, presa em teste: por que não guardamos."""
    sobre = casa.sobre_a_senha()
    assert sobre["sem_senha_da_para"]
    assert sobre["sem_senha_nao_da"]
    texto = sobre["por_que_nao_guardar"].lower()
    assert ".env" in texto
    assert "texto puro" in texto
    # e o caminho existe, para quem quiser de verdade
    assert "se você pedir" in sobre["caminho_se_quiser"].lower()


def test_sem_senha_da_para_ver_intruso_e_nao_da_para_bloquear():
    """A divisa do que a senha compra — sem prometer demais."""
    sobre = casa.sobre_a_senha()
    faz = " ".join(sobre["sem_senha_da_para"]).lower()
    nao_faz = " ".join(sobre["sem_senha_nao_da"]).lower()
    assert "quem está na rede" in faz
    assert "bloquear" in nao_faz
    assert "desligado" in nao_faz


def test_varredura_que_falha_nao_quebra_o_em_texto():
    avaliacao = {"executado": False, "motivo": "sem rede"}
    texto = casa.em_texto(avaliacao)
    assert "Não consegui ver a rede" in texto
    assert "sem rede" in texto
