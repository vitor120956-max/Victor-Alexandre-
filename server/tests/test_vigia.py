"""O JARVIS que procura o dono — o vigia do servidor (0.99.8).

O dono pediu: *"me avise sozinho (te procura de manhã, me cutuca no prazo) e uma
tela de panorama"*. Até aqui, "aviso" era um `setInterval` **no navegador**: aba
fechada, nada acontece. Os testes abaixo medem o que passa a valer:

1. o aviso sai sem ninguém na frente da tela;
2. não repete — nem quando a API reinicia (o estado vai para o disco);
3. o "bom dia" sai uma vez por dia, e só dentro da janela;
4. a fila sobrevive até a tela abrir.
"""

from __future__ import annotations

import json
import tempfile
from datetime import datetime, timedelta
from pathlib import Path

import pytest

from server import agenda, vigia


def _raiz() -> Path:
    return Path(tempfile.mkdtemp())


def _compromisso(raiz: Path, titulo: str, quando: str, *, criado_em: datetime) -> None:
    agenda.adicionar(titulo=titulo, quando=quando, raiz=raiz, agora=criado_em)


def test_avisa_o_compromisso_que_esta_chegando():
    raiz = _raiz()
    criado = datetime(2026, 12, 3, 4, 0)
    agora = datetime(2026, 12, 3, 14, 0)
    _compromisso(raiz, "dentista", "03/12/2026 14h15", criado_em=criado)

    novos = vigia._um_passo(raiz=raiz, agora=agora)

    assert [a["tipo"] for a in novos] == ["lembrete"]
    assert novos[0]["titulo"] == "dentista"


def test_nao_repete_o_mesmo_aviso_na_rodada_seguinte():
    """Avisar duas vezes é o jeito mais rápido de ensinar alguém a ignorar."""
    raiz = _raiz()
    criado = datetime(2026, 12, 3, 4, 0)
    agora = datetime(2026, 12, 3, 14, 0)
    _compromisso(raiz, "dentista", "03/12/2026 14h15", criado_em=criado)

    primeiro = vigia._um_passo(raiz=raiz, agora=agora)
    segundo = vigia._um_passo(raiz=raiz, agora=agora + timedelta(minutes=2))

    assert len(primeiro) >= 1
    assert segundo == []


def test_nao_repete_mesmo_depois_de_reiniciar_a_api():
    """O estado vai para o disco: reiniciar não faz o aviso voltar.

    Sem isto, o dono levaria o mesmo aviso três vezes numa tarde — e um set em
    memória seria perdido a cada reinício.
    """
    raiz = _raiz()
    criado = datetime(2026, 12, 3, 4, 0)
    agora = datetime(2026, 12, 3, 14, 0)
    _compromisso(raiz, "dentista", "03/12/2026 14h15", criado_em=criado)

    vigia._um_passo(raiz=raiz, agora=agora)

    # "processo novo": nada em memória, só o disco
    estado = vigia.carregar_estado(raiz)
    assert estado["avisados"], "o que já foi avisado tem de estar no disco"
    novos = vigia.avisos_novos(
        raiz=raiz, agora=agora + timedelta(minutes=5), estado=vigia.carregar_estado(raiz)
    )["novos"]
    assert [a for a in novos if a["tipo"] == "lembrete"] == []


def test_avisa_o_atrasado():
    raiz = _raiz()
    criado = datetime(2026, 12, 3, 4, 0)
    agora = datetime(2026, 12, 3, 18, 0)
    _compromisso(raiz, "pagar conta", "03/12/2026 09h", criado_em=criado)

    novos = vigia._um_passo(raiz=raiz, agora=agora)

    assert any(a["tipo"] == "lembrete" and a["atrasado"] for a in novos)


def test_bom_dia_uma_vez_por_dia_na_janela():
    raiz = _raiz()
    manha = datetime(2026, 12, 3, 7, 5)

    primeiro = vigia._um_passo(raiz=raiz, agora=manha)
    assert any(a["tipo"] == "bom_dia" for a in primeiro)

    depois = vigia._um_passo(raiz=raiz, agora=manha + timedelta(hours=2))
    assert not any(a["tipo"] == "bom_dia" for a in depois)


def test_bom_dia_nao_sai_de_noite():
    """Quem abre a tela às 23h não quer "bom dia"."""
    raiz = _raiz()
    noite = datetime(2026, 12, 3, 23, 0)

    novos = vigia._um_passo(raiz=raiz, agora=noite)

    assert not any(a["tipo"] == "bom_dia" for a in novos)


def test_bom_dia_nao_sai_depois_das_onze():
    """Quem liga o PC ao meio-dia não recebe o resumo da manhã como se fosse cedo."""
    raiz = _raiz()
    meio_dia = datetime(2026, 12, 3, 12, 30)

    novos = vigia._um_passo(raiz=raiz, agora=meio_dia)

    assert not any(a["tipo"] == "bom_dia" for a in novos)


def test_o_aviso_fica_na_fila_ate_a_tela_abrir():
    """Quem abre a tela à noite não perde o aviso da manhã."""
    raiz = _raiz()
    criado = datetime(2026, 12, 3, 4, 0)
    agora = datetime(2026, 12, 3, 14, 0)
    _compromisso(raiz, "dentista", "03/12/2026 14h10", criado_em=criado)

    vigia._um_passo(raiz=raiz, agora=agora)

    pendentes = vigia.avisos_pendentes(raiz=raiz)
    assert pendentes, "o aviso tem de esperar na fila"
    assert any("dentista" in str(a.get("titulo")) for a in pendentes)


def test_limpar_avisos_esvazia_a_fila():
    raiz = _raiz()
    criado = datetime(2026, 12, 3, 4, 0)
    agora = datetime(2026, 12, 3, 14, 0)
    _compromisso(raiz, "dentista", "03/12/2026 14h10", criado_em=criado)
    vigia._um_passo(raiz=raiz, agora=agora)

    vigia.limpar_avisos(raiz=raiz)

    assert vigia.avisos_pendentes(raiz=raiz) == []


def test_poda_esquece_aviso_velho():
    """Sem poda, o arquivo cresce para sempre — milhares de chaves num ano."""
    agora = datetime(2026, 12, 3, 12, 0)
    estado = {
        "avisados": {
            "velho|...": (agora - timedelta(days=30)).isoformat(timespec="seconds"),
            "novo|...": (agora - timedelta(hours=1)).isoformat(timespec="seconds"),
        },
        "bom_dia": "",
    }

    resultado = vigia.avisos_novos(raiz=_raiz(), agora=agora, estado=estado)

    avisados = resultado["estado"]["avisados"]
    assert "novo|..." in avisados
    assert "velho|..." not in avisados


def test_panorama_junta_atrasado_e_chegando():
    raiz = _raiz()
    criado = datetime(2026, 12, 3, 4, 0)
    agora = datetime(2026, 12, 3, 12, 0)
    _compromisso(raiz, "atrasado", "03/12/2026 09h", criado_em=criado)
    _compromisso(raiz, "chegando", "03/12/2026 12h15", criado_em=criado)

    panorama = vigia.leitura_do_dia(raiz=raiz, agora=agora)

    assert panorama["atrasados"] >= 1
    assert panorama["proximos"] >= 1
    assert "atrasada" in panorama["resumo"]


def test_estado_estragado_nao_derruba_o_vigia(tmp_path):
    """Arquivo corrompido vale como 'nada avisado' — nunca como exceção."""
    (tmp_path / "vigia.json").write_text("{isso não é json", encoding="utf-8")

    estado = vigia.carregar_estado(tmp_path)

    assert estado == {"avisados": {}, "bom_dia": ""}


def test_vigia_nao_derruba_nada_quando_um_aviso_falha():
    """O laço é daemon: um erro aqui não pode impedir a API de subir."""
    raiz = _raiz()
    criado = datetime(2026, 12, 3, 4, 0)
    agora = datetime(2026, 12, 3, 14, 0)
    _compromisso(raiz, "dentista", "03/12/2026 14h10", criado_em=criado)

    def explode(_aviso: dict) -> None:
        raise RuntimeError("a notificação falhou")

    # não levanta: o vigia engole o erro do entregador
    novos = vigia._um_passo(raiz=raiz, agora=agora, ao_avisar=explode)

    assert novos, "o aviso continua registrado mesmo com o entregador falhando"
