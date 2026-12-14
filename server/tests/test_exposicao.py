"""Minha exposição: OSINT apontado para o próprio dono.

O dono escolheu (0.96.0), entre as opções de X-OSINT: *"checar se meu e-mail/CPF/
senha apareceram em vazamentos, quais perfis meus estão públicos, o que o meu
domínio expõe — **alvo sou eu**"*.

Essa escolha define o desenho, e não é detalhe: o módulo **não consulta serviço
externo**. Site de "veja se seu e-mail vazou" recebe o e-mail que você digitou —
consultar um deles é entregar o dado a um terceiro desconhecido. Aqui:

- o que dá para medir localmente é medido (perfil público do GitHub, exposição de
  porta, metadado no arquivo do projeto);
- o que exigiria um terceiro **não é feito**: vira um passo para o dono fazer no
  site oficial, com o que olhar escrito;
- CPF e senha **nunca** entram em busca na web — nem em campo, nem em URL.
"""
from __future__ import annotations

import pytest

from server import exposicao


def test_email_nao_vira_consulta_externa():
    """Consultar "seu e-mail vazou" num site é entregar o e-mail ao site."""
    dica = exposicao.como_checar_email("victor@exemplo.com")
    assert "não envio" in dica["aviso"].lower() or "nao envio" in dica["aviso"].lower()
    assert dica["onde"] == "haveibeenpwned.com"
    assert dica["passos"], "mandou olhar e não disse o que olhar"


def test_aviso_de_email_nao_repete_o_email_na_url():
    """URL com o e-mail dentro vaza por log, histórico e proxy — não montar isso."""
    dica = exposicao.como_checar_email("victor@exemplo.com")
    for chave, valor in dica.items():
        if isinstance(valor, str):
            assert "victor@exemplo.com" not in valor or chave == "alvo", (
                f"o e-mail aparece em `{chave}`"
            )


def test_cpf_nunca_entra_em_busca():
    """CPF é dado sensível: não sai da máquina em nenhuma hipótese."""
    with pytest.raises(exposicao.ExposicaoError) as erro:
        exposicao.consultar("123.456.789-00")
    assert "cpf" in str(erro.value).lower()


def test_senha_nunca_entra_em_busca():
    with pytest.raises(exposicao.ExposicaoError) as erro:
        exposicao.consultar("minha-senha-secreta")
    assert "senha" in str(erro.value).lower()


def test_perfis_publicos_lista_o_que_olhar():
    perfis = exposicao.perfis_para_revisar()
    assert any("github" in p["nome"].lower() for p in perfis)
    assert all(p.get("o_que_olhar") for p in perfis), "perfil sem o que conferir é lista solta"


def test_relatorio_diz_o_que_foi_medido_e_o_que_nao_foi():
    """Não mediu, não afirma. É a mesma regra do laboratório."""
    relatorio = exposicao.relatorio(alvos={})
    assert relatorio["medido"] == []
    assert relatorio["nao_medido"], "sem alvo, ainda há o que o dono pode checar"
    assert "conclu" not in str(relatorio).lower()
