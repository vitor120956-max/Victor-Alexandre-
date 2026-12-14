"""O professor: trilhas por objetivo, exercício em vez de leitura.

O dono pediu (0.96.0): *"o diferencial é ele ensinar e eu fazer, como um jogo
interativo, para mais fácil o aprendizado"*. Então a unidade não é "aula", é
**missão**: uma pergunta que ele responde e recebe retorno imediato — e o erro
vira o que ele precisa estudar, não uma nota.
"""
from __future__ import annotations

from pathlib import Path

import pytest

from server import professor


# ---------------------------------------------------------------- trilhas
def test_as_trilhas_que_o_dono_pediu_existem():
    ids = {t["id"] for t in professor.trilhas()}
    for esperado in {"programacao", "seguranca", "concurso", "certificacao"}:
        assert esperado in ids, f"trilha {esperado} não existe"


def test_trilha_de_concurso_tem_os_concursos_que_ele_nomeou():
    texto = str(professor.trilha("concurso"))
    for alvo in ("PC", "CBM", "guarda"):
        assert alvo.lower() in texto.lower(), f"trilha de concurso não fala em {alvo}"


def test_trilha_de_seguranca_tem_a_tecnologo():
    """Ele pediu o tecnólogo em Segurança da Informação, não só 'hacking'."""
    texto = str(professor.trilha("seguranca")).lower()
    assert "tecnologo" in texto or "tecnólogo" in texto
    assert "kali" in texto or "laborat" in texto, "segurança sem laboratório é teoria"


def test_trilha_tem_ordem_e_nao_e_lista_solta():
    """Ordem importa: variável antes de função, `git init` antes de `git branch`."""
    trilha = professor.trilha("programacao")
    passos = trilha["passos"]
    assert len(passos) >= 5
    assert all("ordem" in p for p in passos), "passo sem ordem explícita"
    ordens = [p["ordem"] for p in passos]
    assert ordens == sorted(ordens), "os passos não estão em ordem"


# ---------------------------------------------------------------- o jogo
def test_missao_tem_pergunta_retorno_e_erro_explicado():
    missao = professor.missao("programacao", 1)
    assert missao["pergunta"]
    assert missao["resposta"]
    assert missao["se_errar"], "erro sem explicação é só 'errado'"
    assert missao["xp"] > 0


def test_acertar_da_xp_e_erro_nao_pune():
    """Jogo que pune o erro ensina a não tentar. Aqui errar dá o que estudar."""
    acerto = professor.corrigir("programacao", 1, "certo", acertou=True)
    erro = professor.corrigir("programacao", 1, "errado", acertou=False)
    assert acerto["xp_ganho"] > 0
    assert erro["xp_ganho"] == 0
    assert erro["estudar"], "errou e não recebeu o que revisar"
    assert acerto["nivel"] >= erro["nivel"]


def test_progresso_conta_o_que_foi_feito_e_nao_elogia():
    """O projeto mede; não dá parabéns. Progresso é número, não festa."""
    progresso = professor.progresso("programacao", feitas=[1, 2], erradas=[2])
    assert progresso["feitas"] == 2
    assert progresso["acertos"] == 1
    assert 0 <= progresso["aproveitamento"] <= 1
    assert "parab" not in str(progresso).lower()


def test_trilha_inexistente_falha_com_nome_das_que_existem():
    with pytest.raises(professor.ProfessorError) as erro:
        professor.trilha("astrologia")
    assert "programacao" in str(erro.value), "não disse o que existe em vez de só recusar"
