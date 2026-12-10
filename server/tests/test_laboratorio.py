"""Laboratório de treino: medir o PC antes de prometer que ele aguenta.

O dono pediu (0.96.0): *"instalar e configurar na minha máquina, mas antes ele
verifica se o PC e os sistemas vão rodar; se não, a gente sobe um site fake para
fazer testes"*. A ordem dele é a certa e é o que este módulo garante: primeiro a
medida, depois o plano — e quando a máquina não aguenta, um laboratório web em vez
de uma VM que trava tudo.
"""
from __future__ import annotations

from pathlib import Path

import pytest

from server import laboratorio


# ---------------------------------------------------------------- requisitos
def test_sem_medicao_nao_ha_promessa():
    """Não mediu = não sabe. Responder "dá" sem medir é o erro que o dono teme."""
    avaliacao = laboratorio.avaliar(maquina=None)
    assert avaliacao["da"] is None
    assert "não med" in avaliacao["motivo"].lower() or "sem medida" in avaliacao["motivo"].lower()


def test_pc_fraco_nao_recebe_vm_pesada():
    """4 GB de RAM não roda Kali + Metasploitable + Windows ao mesmo tempo."""
    avaliacao = laboratorio.avaliar(
        maquina={"ram_gb": 4.0, "disco_livre_gb": 40.0, "nucleos": 2, "virtualizacao": True}
    )
    assert avaliacao["da"] is False
    assert avaliacao["alternativa"] == "web"
    assert "RAM" in " ".join(avaliacao["faltando"])


def test_pc_forte_recebe_o_laboratorio_de_vm():
    avaliacao = laboratorio.avaliar(
        maquina={"ram_gb": 16.0, "disco_livre_gb": 120.0, "nucleos": 8, "virtualizacao": True}
    )
    assert avaliacao["da"] is True
    assert avaliacao["alternativa"] == "vm"
    assert avaliacao["plano"], "diz que dá e não diz como?"


def test_sem_virtualizacao_no_bios_avisa_antes_de_baixar_iso():
    """Baixar 4 GB de Kali para descobrir depois que o VT-x está desligado é cruel."""
    avaliacao = laboratorio.avaliar(
        maquina={"ram_gb": 16.0, "disco_livre_gb": 120.0, "nucleos": 8, "virtualizacao": False}
    )
    assert avaliacao["da"] is False
    assert any("virtualiza" in passo.lower() or "bios" in passo.lower() for passo in avaliacao["faltando"])


def test_metasploitable_so_vale_na_rede_local():
    """Alvo de treino não pode ser exposto: o módulo recusa alvo fora da rede."""
    assert laboratorio.eh_alvo_de_treino("192.168.15.22") is True
    assert laboratorio.eh_alvo_de_treino("10.0.0.5") is True
    assert laboratorio.eh_alvo_de_treino("8.8.8.8") is False
    assert laboratorio.eh_alvo_de_treino("google.com") is False
