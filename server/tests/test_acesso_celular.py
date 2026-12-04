"""O celular como microfone do JARVIS.

O dono (0.97.0): *"meu PC não tem microfone nem áudio, então vou testar no meu
celular"*. Isso vira três requisitos que o código tem de cumprir — e nenhum deles
se resolve com app:

1. **O servidor precisa aceitar conexão da rede.** `iniciar.py` sobe em
   `127.0.0.1` por padrão: o celular **não alcança**, e nenhum APK muda isso.
2. **A tela precisa do endereço certo para digitar no celular.** "127.0.0.1" no
   celular aponta para o próprio celular — é o erro que faz a pessoa concluir que
   o JARVIS não funciona.
3. **O microfone do navegador exige contexto seguro** (HTTPS ou localhost). Em
   `http://192.168.x.x:8000` o Chrome **não entrega o microfone** — e isso tem de
   ser dito na tela, não descoberto por tentativa.
"""
from __future__ import annotations

from pathlib import Path

import pytest

from server import acesso_celular as acesso


def test_endereco_para_o_celular_nunca_e_localhost():
    """"127.0.0.1" digitado no celular aponta para o celular. Já vi esse erro."""
    endereco = acesso.endereco_na_rede(local="0.0.0.0", porta=8000, ip_da_maquina="192.168.15.5")
    assert endereco == "http://192.168.15.5:8000"
    assert "127.0.0.1" not in endereco
    assert "0.0.0.0" not in endereco


def test_servidor_so_local_avisa_que_o_celular_nao_alcanca():
    """Estar em 127.0.0.1 é a causa nº 1 de "não abre no celular"."""
    situacao = acesso.diagnosticar(local="127.0.0.1", porta=8000, ip_da_maquina="192.168.15.5")
    assert situacao["alcanca"] is False
    # regra do dono: nada manual. A instrução é o duplo clique no .bat, nunca
    # um comando para digitar no prompt.
    assert "iniciar-jarvis.bat" in situacao["o_que_fazer"]


def test_servidor_na_rede_alcanca_e_da_o_endereco():
    situacao = acesso.diagnosticar(local="0.0.0.0", porta=8000, ip_da_maquina="192.168.15.5")
    assert situacao["alcanca"] is True
    assert situacao["url"] == "http://192.168.15.5:8000"


def test_microfone_em_http_na_rede_nao_funciona_e_isso_tem_de_ser_dito():
    """Sem HTTPS, o Chrome entrega `navigator.mediaDevices` como `undefined`."""
    aviso = acesso.microfone_em_http("http://192.168.15.5:8000")
    assert aviso["funciona"] is False
    assert aviso["o_que_fazer"]
    assert "https" in str(aviso).lower() or "túnel" in str(aviso).lower()


def test_microfone_em_localhost_funciona():
    """`localhost` é contexto seguro por definição — é a exceção do navegador."""
    assert acesso.microfone_em_http("http://127.0.0.1:8000")["funciona"] is True
    assert acesso.microfone_em_http("http://localhost:8000")["funciona"] is True


def test_sem_ip_da_maquina_nao_inventa_endereco():
    """Não mediu a rede: diz que falta, em vez de chutar um IP."""
    situacao = acesso.diagnosticar(local="0.0.0.0", porta=8000, ip_da_maquina="")
    assert situacao["alcanca"] is None
    assert situacao["url"] == ""


def test_o_bat_sobe_na_rede_sem_o_dono_digitar_nada():
    """O `.bat` chamava `iniciar.py` sem `--host`: subia em 127.0.0.1 e o celular
    nunca alcançava. Era a causa nº 1 escondida atrás de um duplo clique."""
    raiz = Path(__file__).resolve().parents[2]
    # ler em bytes: `read_text` traduz CRLF e o `\r` some da comparação
    texto = (raiz / "iniciar-jarvis.bat").read_bytes().decode("utf-8", errors="replace")
    assert "iniciar.py --host 0.0.0.0" in texto
    nao_ascii = [b for b in (raiz / "iniciar-jarvis.bat").read_bytes() if b > 127]
    assert not nao_ascii, "byte não-ASCII quebra o cmd antigo do dono"


def test_link_local_nao_e_rede_privada_usavel():
    """`169.254.x.x` vem quando a rede não está configurada — não é alcançável.

    O `ipaddress` marca link-local como `is_private`. Aprovada, vira uma URL que o
    celular nunca abre, e o dono conclui que o JARVIS está quebrado.
    """
    situacao = acesso.diagnosticar(local="0.0.0.0", porta=8000, ip_da_maquina="169.254.0.21")
    assert situacao["alcanca"] is None, "aprovou um endereço que não existe na rede"
    assert situacao["url"] != "http://169.254.0.21:8000"
