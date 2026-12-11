"""Testes do QR de pareamento (0.98.2).

O dono pediu: *"não tem como o JARVIS gerar o QR code para mim ler e fazer o
pareamento?"*. Um QR errado não avisa que está errado: o celular simplesmente
não lê, ou lê outra coisa. Por isso aqui não se confere "saiu uma matriz" — o
formato que importa é **lido de volta**, e a matriz é comparada com a da
biblioteca de referência quando ela está disponível.
"""

from __future__ import annotations

import re

import pytest

from server import qr, sem_fio


def test_o_texto_usa_o_formato_do_android_studio():
    texto = qr.texto_do_pareamento(servico="studio-jarvis-a1", senha="abc123")
    assert texto == "WIFI:T:ADB;S:studio-jarvis-a1;P:abc123;;"
    assert texto.startswith("WIFI:T:ADB;")
    assert texto.endswith(";;")


def test_servico_e_senha_sao_sorteados_e_mudam_a_cada_sessao():
    """A senha viaja no QR: fixa seria a mesma para sempre."""
    um = qr.novo_pareamento()
    outro = qr.novo_pareamento()
    assert um["texto"] and outro["texto"]
    assert um["servico"] != outro["servico"]
    assert um["senha"] != outro["senha"]
    assert um["servico"] in um["texto"] and um["senha"] in um["texto"]


def test_sem_servico_ou_senha_nao_monta_texto_vazio():
    assert qr.texto_do_pareamento(servico="", senha="x") == ""
    assert qr.texto_do_pareamento(servico="studio-x", senha="") == ""


def test_caractere_separador_e_recusado_em_vez_de_quebrar_o_parser():
    """`;` no nome viraria outro campo e o celular leria outra coisa."""
    with pytest.raises(ValueError):
        qr.texto_do_pareamento(servico="studio;x", senha="abc")
    with pytest.raises(ValueError):
        qr.texto_do_pareamento(servico="studio:x", senha="abc")


def test_matriz_tem_as_dimensoes_e_os_olhos_no_lugar():
    grade = qr.matriz("WIFI:T:ADB;S:studio-jarvis-a1;P:abc123;;")
    lado = len(grade)
    assert lado in (21, 25, 29, 33, 37), f"lado inesperado: {lado}"
    assert all(len(linha) == lado for linha in grade)
    # olho superior esquerdo: borda escura e centro escuro
    for deslocamento in range(7):
        assert grade[0][deslocamento] is True
        assert grade[6][deslocamento] is True
        assert grade[deslocamento][0] is True
    assert grade[3][3] is True
    assert grade[1][1] is False, "o anel entre borda e centro é claro"


def test_matriz_igual_a_da_biblioteca_de_referencia():
    """A prova real do encoder: mesma matriz que a `qrcode` para o mesmo texto.

    Escrever QR de memória dá errado de um jeito silencioso — foram nove
    tentativas até bater. Este teste existe para que a próxima mudança não
    reintroduza um módulo fora do lugar sem ninguém notar.
    """
    qrcode = pytest.importorskip("qrcode")
    from qrcode.constants import ERROR_CORRECT_L

    casos = ["WIFI:T:ADB;S:studio-jarvis-a1;P:abc123;;", "OI", "A" * 40]
    for texto in casos:
        versao = qr._versao_para(len(texto.encode()))
        esperado = qrcode.QRCode(
            version=versao, error_correction=ERROR_CORRECT_L, box_size=1, border=0, mask_pattern=0
        )
        esperado.add_data(qrcode.util.QRData(texto.encode(), mode=qrcode.util.MODE_8BIT_BYTE))
        esperado.make(fit=False)
        referencia = [[bool(valor) for valor in linha] for linha in esperado.get_matrix()]
        assert qr.matriz(texto) == referencia, f"matriz diferente da referência para {texto[:20]!r}"


def test_o_png_volta_lido_como_o_texto_original():
    """Fecha o ciclo: gera, escreve e **decodifica** — o que o celular vê.

    Usa o OpenCV quando ele está disponível; sem ele, o teste é pulado em vez de
    fingir que passou. Um QR que não decodifica é um QR inútil.
    """
    cv2 = pytest.importorskip("cv2")
    numpy = pytest.importorskip("numpy")
    from io import BytesIO

    from PIL import Image

    texto = qr.novo_pareamento()["texto"]
    imagem = numpy.array(Image.open(BytesIO(qr.png(texto, escala=8, margem=4))).convert("L"))
    lido, _pontos, _ = cv2.QRCodeDetector().detectAndDecode(imagem)
    assert lido == texto, f"decodificou {lido!r} em vez de {texto!r}"


def test_o_png_tem_quiet_zone_e_e_preto_e_branco():
    """Sem a margem clara em volta, a câmera não acha o código."""
    from io import BytesIO

    from PIL import Image

    imagem = Image.open(BytesIO(qr.png("OI", escala=4, margem=4))).convert("L")
    largura, altura = imagem.size
    assert largura == altura
    cores = set(imagem.getdata())
    assert cores <= {0, 255}, "o QR tem de ser preto e branco puro para o leitor"
    # a borda superior esquerda está na quiet zone: branca
    assert imagem.getpixel((0, 0)) == 255


def test_o_aviso_do_esquema_wifi_viaja_com_o_qr():
    """O QR começa com `WIFI:`, e a câmera do celular lê isso como "entrar na rede".

    A câmera do sistema derruba o Wi-Fi atual e salva uma rede falsa com o nome
    do serviço. O aviso tem de ser impossível de separar do QR.
    """
    aviso = qr.aviso_do_qr()
    texto = aviso.lower()
    assert "depuração sem fio" in texto
    assert "câmera" in texto
    assert "wi-fi" in texto and ("derruba" in texto or "rede falsa" in texto)


def test_qr_do_pareamento_devolve_imagem_e_passos(monkeypatch):
    from server import anatomia

    monkeypatch.setattr(anatomia, "_adb", lambda: "adb")
    resultado = sem_fio.qr_do_pareamento(rodar=lambda argumentos: (0, "", ""))
    assert resultado["ok"] is True
    assert resultado["texto"].startswith("WIFI:T:ADB;")
    assert resultado["qrcode"][:8] == b"\x89PNG\r\n\x1a\n"
    assert "QR code" in resultado["passos"]
    assert resultado["aviso"], "o aviso tem de vir junto"


def test_com_celular_ja_conectado_o_qr_diz_que_nao_precisa(monkeypatch):
    """Gerar um QR quando já está conectado gasta uma senha sem motivo."""
    monkeypatch.setattr(
        sem_fio, "aparelhos_conectados",
        lambda rodar=None: [{"serial": "192.168.15.22:45513", "estado": "device"}],
    )
    resultado = sem_fio.qr_do_pareamento(rodar=lambda argumentos: (0, "", ""))
    assert resultado["ja_conectado"] is True
    assert resultado["qrcode"] == ""
    assert "192.168.15.22:45513" in resultado["resumo"]


def test_fechar_pareamento_acha_o_anuncio_pelo_nome_do_servico(monkeypatch):
    """Parear com o anúncio **do nosso QR**, não com o vizinho da rede."""
    from server import anatomia

    monkeypatch.setattr(anatomia, "_adb", lambda: "adb")
    pareamento = qr.novo_pareamento()
    saida = (
        f"outro-aparelho\t_adb-tls-pairing._tcp\t192.168.15.99:11111\t192.168.15.99:11111\n"
        f"{pareamento['servico']}\t_adb-tls-pairing._tcp\t192.168.15.22:33871\t192.168.15.22:33871"
    )
    chamadas: list[list[str]] = []

    def rodar(argumentos: list[str]) -> tuple[int, str, str]:
        chamadas.append(argumentos)
        if "pair" in argumentos:
            return 0, "Successfully paired to 192.168.15.22:33871", ""
        return 0, saida, ""

    resultado = sem_fio.fechar_pareamento(
        servico=pareamento["servico"],
        senha=pareamento["senha"],
        rodar=rodar,
    )
    assert resultado["ok"] is True
    pareamentos = [c for c in chamadas if "pair" in c]
    assert pareamentos, "não tentou parear"
    assert pareamentos[0][2] == "192.168.15.22:33871", "pareou com o aparelho errado"
    assert pareamentos[0][3] == pareamento["senha"], "a senha do QR tem de ir no pair"


def test_fechar_pareamento_sem_anuncio_explica_o_que_falta(monkeypatch):
    """Sem anúncio nenhum, a resposta diz o que conferir — sem culpar o diálogo.

    0.99.7 — antes esta mensagem mandava conferir se o diálogo do QR estava
    aberto. Mas o celular **fecha** esse diálogo quando o pareamento dá certo, e
    o anúncio de pareamento some junto: culpar o diálogo mandava repetir um
    pareamento que já tinha valido. A mensagem agora fala da Depuração sem fio e
    do Wi-Fi, que é o que de fato costuma faltar.
    """
    resultado = sem_fio.fechar_pareamento(
        servico="studio-jarvis-x", senha="abc123", rodar=lambda argumentos: (0, "", "")
    )
    assert resultado["ok"] is False
    assert "Depuração sem fio" in resultado["motivo"]
    assert resultado.get("o_que_fazer")


def test_rota_do_qr_recusa_sem_token_e_serve_png_com_ele(monkeypatch, tmp_path):
    """O QR carrega a senha: sem token, qualquer aparelho da rede a leria."""
    from fastapi.testclient import TestClient

    from server import app as app_mod

    pasta = tmp_path / "celular"
    pasta.mkdir()
    (pasta / "qr-pareamento.png").write_bytes(qr.png("WIFI:T:ADB;S:studio-x;P:abc123;;", escala=4))

    monkeypatch.setenv("JARVIS_DADOS", str(tmp_path))
    monkeypatch.setattr(app_mod, "sistema_token_host", lambda: "segredo-do-teste")
    cliente = TestClient(app_mod.create_app())

    assert cliente.get("/api/celular/qr.png").status_code == 401
    assert cliente.get("/api/celular/qr.png?token=chute").status_code == 401
    certo = cliente.get("/api/celular/qr.png?token=segredo-do-teste")
    assert certo.status_code == 200
    assert certo.headers["content-type"] == "image/png"
    assert certo.content[:8] == b"\x89PNG\r\n\x1a\n"


def test_o_pareamento_fica_guardado_para_o_pareou_nao_pedir_nada(monkeypatch, tmp_path):
    """"pareou?" não deve exigir serviço e senha do dono: ele já escaneou."""
    from server import anatomia

    monkeypatch.setenv("JARVIS_DADOS", str(tmp_path))
    monkeypatch.setattr(anatomia, "_adb", lambda: "adb")
    assert sem_fio.pendente() == {}, "começa sem nada pendente"

    gerado = sem_fio.qr_do_pareamento(rodar=lambda argumentos: (0, "", ""))
    guardado = sem_fio.pendente()
    assert guardado["servico"] == gerado["servico"]
    assert guardado["senha"] == gerado["senha"]

    arquivo = tmp_path / "celular" / "pareamento-em-andamento.json"
    assert oct(arquivo.stat().st_mode)[-3:] == "600", "a senha não pode ficar legível para outros usuários"


def test_quando_pareia_a_senha_sai_do_disco(monkeypatch, tmp_path):
    from server import anatomia

    monkeypatch.setenv("JARVIS_DADOS", str(tmp_path))
    monkeypatch.setattr(anatomia, "_adb", lambda: "adb")
    pareamento = qr.novo_pareamento()
    sem_fio._guardar_pendente(pareamento)
    assert sem_fio.pendente(), "guardou"

    saida = f"{pareamento['servico']}\t_adb-tls-pairing._tcp\t192.168.15.22:33871\t192.168.15.22:33871"

    def rodar(argumentos: list[str]) -> tuple[int, str, str]:
        if "pair" in argumentos:
            return 0, "Successfully paired to 192.168.15.22:33871", ""
        return 0, saida, ""

    resultado = sem_fio.fechar_pareamento(servico=pareamento["servico"], senha=pareamento["senha"], rodar=rodar)
    assert resultado["ok"] is True
    assert sem_fio.pendente() == {}, "a senha ficou no disco depois de parear"


def test_o_qr_avisa_quando_o_celular_ja_esta_conectado(monkeypatch, tmp_path):
    """Gerar QR com o celular já pareado só gasta uma senha."""
    from server import anatomia

    monkeypatch.setenv("JARVIS_DADOS", str(tmp_path))
    monkeypatch.setattr(anatomia, "_adb", lambda: "adb")
    monkeypatch.setattr(
        sem_fio, "aparelhos_conectados",
        lambda rodar=None: [{"serial": "192.168.15.22:45513", "estado": "device"}],
    )
    resultado = sem_fio.qr_do_pareamento(rodar=lambda argumentos: (0, "", ""))
    assert resultado["ja_conectado"] is True
    assert sem_fio.pendente() == {}, "não devia guardar senha para um pareamento que não vai acontecer"
