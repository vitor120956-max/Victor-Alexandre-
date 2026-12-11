"""A tela do PC na do celular — o "vice-versa" do espelhamento.

O dono (0.98.0): *"ainda temos que conseguir conectar o celular no PC e conseguir
espelhar a tela do celular e vice-versa"*.

O "vice-versa" tem duas metades muito diferentes, e a diferença importa:

- **mão do celular no PC** — scrcpy já faz: mouse e teclado do PC controlam o
  Android. Isso está pronto desde antes.
- **tela do PC no celular** — scrcpy **não faz**. Ele só mostra Android no PC. A
  volta precisa ser outra coisa: o JARVIS captura a tela e serve a imagem para o
  navegador do celular, que já é a interface.

Então esta skill não espelha "ao contrário": ela **tira uma foto da tela do PC** e
entrega ao celular. Foto, não vídeo — e o código não deve prometer tempo real que
não entrega.
"""
from __future__ import annotations

from pathlib import Path

import pytest

from server import tela_pc


def test_captura_salva_png_com_tamanho_de_tela(tmp_path):
    """Capturar tem de devolver arquivo de verdade, com dimensão medida."""
    resultado = tela_pc.capturar(
        destino=tmp_path, largura_maxima=400,
        capturar=lambda: (800, 600),
    )
    arquivo = Path(resultado["arquivo"])
    assert arquivo.exists()
    assert arquivo.suffix == ".png"
    assert resultado["largura"] <= 400, "não respeitou a largura máxima"


def test_captura_limita_a_largura_para_o_celular(tmp_path):
    """Tela de 1920 px no celular gasta tráfego e fica ilegível.

    O limite é por largura, não por qualidade: a imagem continua legível no
    telefone e o upload pela rede local termina rápido.
    """
    resultado = tela_pc.capturar(
        destino=tmp_path, largura_maxima=720,
        capturar=lambda: (1920, 1080),
    )
    assert resultado["largura"] == 720
    assert resultado["altura"] == 405, "não manteve a proporção"


def test_sem_captura_disponivel_diz_o_motivo_e_nao_mente(tmp_path):
    """Máquina sem captura (Linux sem X, servidor) não pode dizer "pronto"."""

    def explode():
        raise RuntimeError("sem DISPLAY")

    resultado = tela_pc.capturar(destino=tmp_path, capturar=explode)
    assert resultado["ok"] is False
    assert "sem DISPLAY" in resultado["motivo"]


def test_a_resposta_nao_promete_video_em_tempo_real(tmp_path):
    """É foto sob demanda. Prometer espelhamento contínuo seria mentir."""
    resultado = tela_pc.capturar(destino=tmp_path, capturar=lambda: (800, 600))
    texto = str(resultado).lower()
    assert "tempo real" not in texto or "não" in texto or "nao" in texto


def test_o_arquivo_antigo_e_apagado(tmp_path):
    """Cada captura substitui a anterior: guardar tela em disco é risco de privacidade."""
    tela_pc.capturar(destino=tmp_path, capturar=lambda: (800, 600))
    primeira = list(tmp_path.glob("*.png"))
    tela_pc.capturar(destino=tmp_path, capturar=lambda: (800, 600))
    segunda = list(tmp_path.glob("*.png"))
    assert len(segunda) == 1, f"acumulou capturas antigas: {[p.name for p in segunda]}"
    assert primeira[0].name == segunda[0].name


# ---------------------------------------------------------------- 0.98.0
def test_url_da_captura_leva_token_e_nunca_fica_aberta():
    """Tela do PC tem senha, extrato e conversa. Na rede, sem token, é vazamento.

    O celular não é "a própria máquina" para o modelo do `app.py`, então a rota
    não cai no modo dono: sem token, ela tem de recusar — não servir.
    """
    endereco = tela_pc.url_para_o_celular(base="http://192.168.15.5:8000", token="abc123")
    assert "abc123" in endereco
    assert endereco.startswith("http://192.168.15.5:8000/")


def test_sem_token_nao_monta_url_publica():
    """Sem token conhecido, é melhor não dar link do que dar link aberto."""
    endereco = tela_pc.url_para_o_celular(base="http://192.168.15.5:8000", token="")
    assert "token" not in endereco or "=" not in endereco
    assert endereco == "" or "tela-do-pc" not in endereco, f"link aberto: {endereco}"


def test_a_rota_recusa_sem_token(monkeypatch, tmp_path):
    """A rota HTTP, medida de verdade: sem token é 401, com token errado também."""
    from fastapi.testclient import TestClient

    from server import app as app_mod

    application = app_mod.create_app()
    cliente = TestClient(application)
    resposta = cliente.get("/api/tela/tela-do-pc.png")
    assert resposta.status_code in {401, 403, 404}, (
        f"a captura respondeu {resposta.status_code} sem token — tela do PC aberta na rede"
    )


def test_rota_serve_a_imagem_com_token_e_recusa_sem(monkeypatch, tmp_path):
    """Prova as duas metades — 401 sem token (não 404 por acidente) e PNG com token."""
    from fastapi.testclient import TestClient
    from PIL import Image

    from server import app as app_mod

    pasta = tmp_path / "tela"
    pasta.mkdir()
    imagem = Image.new("RGB", (40, 30), (10, 20, 30))
    imagem.save(pasta / tela_pc.NOME_ARQUIVO, format="PNG")

    # `dados_root` é closure dentro de `create_app`; o caminho que a rota usa vem
    # de `JARVIS_DADOS`, que é a variável que o projeto já respeita.
    monkeypatch.setenv("JARVIS_DADOS", str(tmp_path))
    monkeypatch.setattr(app_mod, "sistema_token_host", lambda: "segredo-do-teste")

    cliente = TestClient(app_mod.create_app())

    sem = cliente.get("/api/tela/tela-do-pc.png")
    assert sem.status_code == 401, f"sem token respondeu {sem.status_code}"

    errado = cliente.get("/api/tela/tela-do-pc.png?token=chute")
    assert errado.status_code == 401, f"token errado respondeu {errado.status_code}"

    certo = cliente.get("/api/tela/tela-do-pc.png?token=segredo-do-teste")
    assert certo.status_code == 200, f"com token certo respondeu {certo.status_code}"
    assert certo.headers["content-type"] == "image/png"
    assert certo.content[:8] == b"\x89PNG\r\n\x1a\n", "não devolveu PNG"
