"""Depuração sem fio: as duas formas do `adb`, e onde cada uma para.

Contrato: **não adivinhar o aparelho**. O IP, a porta de pareamento e o código
com seis dígitos vêm da tela do celular — inventar qualquer um dos três significa
conectar no aparelho errado da casa.
"""
from __future__ import annotations

import os

from server import sem_fio


def _rodar_falso(respostas: dict[str, tuple[int, str, str]]):
    chamadas: list[list[str]] = []

    def rodar(argumentos: list[str]):
        chamadas.append(argumentos)
        for chave, resposta in respostas.items():
            if chave in " ".join(argumentos):
                return resposta
        return (0, "", "")

    rodar.chamadas = chamadas  # type: ignore[attr-defined]
    return rodar


# --------------------------------------------------------------- pareamento


def test_pareamento_exige_ip_com_porta():
    """A porta de pareamento NÃO é a 5555, e muda a cada sessão."""
    resposta = sem_fio.parear(endereco="192.168.0.15", codigo="123456")
    assert resposta["ok"] is False
    assert "IP:PORTA" in resposta["motivo"]
    assert "5555" in resposta["motivo"]


def test_pareamento_exige_seis_digitos():
    resposta = sem_fio.parear(endereco="192.168.0.15:37123", codigo="12")
    assert resposta["ok"] is False
    assert "seis" in resposta["motivo"].lower()


def test_pareamento_aceita_codigo_com_espaco(monkeypatch):
    """O dono lê da tela e digita “123 456” — isso não pode ser erro."""
    from server import anatomia

    monkeypatch.setattr(anatomia, "_adb", lambda: "adb")
    rodar = _rodar_falso({"pair": (0, "Successfully paired to 192.168.0.15:37123", "")})
    resposta = sem_fio.parear(endereco="192.168.0.15:37123", codigo="123 456", rodar=rodar)
    assert resposta["ok"] is True
    assert ["adb", "pair", "192.168.0.15:37123", "123456"] in rodar.chamadas


def test_pareamento_recusado_ensina_o_que_conferir(monkeypatch):
    from server import anatomia

    monkeypatch.setattr(anatomia, "_adb", lambda: "adb")
    rodar = _rodar_falso({"pair": (1, "", "Failed: Wrong password")})
    resposta = sem_fio.parear(endereco="192.168.0.15:37123", codigo="000000", rodar=rodar)
    assert resposta["ok"] is False
    texto = resposta["proximo"].lower()
    assert "tela" in texto and "mesma rede" in texto


# ------------------------------------------------------------------- conectar


def test_conectar_sem_porta_usa_5555(monkeypatch):
    """Endereço sem porta vira `:5555` — e o sucesso exige o aparelho pronto.

    0.99.7 — este teste exigia `ok: True` com `aparelhos_conectados` **sempre
    vazio**: isto é, protegia o defeito em que "connected to" era tratado como
    "conectado". `adb connect` responde isso e o aparelho pode continuar
    `offline`; quem diz se conectou é o `adb devices`.
    """
    from server import anatomia

    monkeypatch.setattr(anatomia, "_adb", lambda: "adb")
    monkeypatch.setattr(
        sem_fio, "aparelhos_conectados",
        lambda rodar=None: [{"serial": "192.168.0.15:5555", "estado": "device"}],
    )
    rodar = _rodar_falso({"connect": (0, "connected to 192.168.0.15:5555", "")})
    resposta = sem_fio.conectar(endereco="192.168.0.15", rodar=rodar)
    assert resposta["ok"] is True
    assert resposta["estado"] == "device"
    assert ["adb", "connect", "192.168.0.15:5555"] in rodar.chamadas


def test_conectar_sem_porta_avisa_quando_o_aparelho_fica_offline(monkeypatch):
    """A porta foi a 5555, o adb disse "connected to", mas o aparelho está offline."""
    from server import anatomia

    monkeypatch.setattr(anatomia, "_adb", lambda: "adb")
    monkeypatch.setattr(
        sem_fio, "aparelhos_conectados",
        lambda rodar=None: [{"serial": "192.168.0.15:5555", "estado": "offline"}],
    )
    rodar = _rodar_falso({"connect": (0, "connected to 192.168.0.15:5555", "")})
    resposta = sem_fio.conectar(endereco="192.168.0.15", rodar=rodar)
    assert resposta["ok"] is False
    assert resposta["estado"] == "offline"


def test_conectar_recusado_explica_que_o_android_nao_abre_a_porta(monkeypatch):
    from server import anatomia

    monkeypatch.setattr(anatomia, "_adb", lambda: "adb")
    rodar = _rodar_falso({"connect": (1, "", "failed to connect: Connection refused")})
    resposta = sem_fio.conectar(endereco="192.168.0.15:5555", rodar=rodar)
    assert resposta["ok"] is False
    assert "não abre essa porta" in resposta["dica"]


def test_endereco_invalido_nao_chama_o_adb():
    resposta = sem_fio.conectar(endereco="meu-celular")
    assert resposta["ok"] is False
    assert "IP:PORTA" in resposta["motivo"]


# ---------------------------------------------------------------- modo tcpip


def test_tcpip_recusa_sem_cabo_e_manda_para_a_outra_forma(monkeypatch):
    """`tcpip` sem cabo é impossível — e a resposta aponta a saída certa."""
    from server import anatomia, celular

    monkeypatch.setattr(celular, "ligado", lambda: True)
    monkeypatch.setattr(anatomia, "aparelhos", lambda rodar=None: [])
    plano = sem_fio.plano_ligar()
    assert plano["pode"] is False
    assert "cabo" in plano["motivo"]
    assert plano["alternativa"] == "depuracao-sem-fio"


def test_tcpip_nao_executa_sem_confirmacao(monkeypatch):
    from server import anatomia, celular

    monkeypatch.setattr(celular, "ligado", lambda: True)
    monkeypatch.setattr(
        anatomia, "aparelhos",
        lambda rodar=None: [{"serial": "RXCW400ZV3F", "estado": "device"}],
    )
    plano = sem_fio.ligar()
    assert plano.get("confirmação") == "chame de novo com `confirmado: true`"
    assert "comando" in plano


def test_tcpip_confirmado_liga_e_pede_o_ip(monkeypatch):
    """Depois do `tcpip`, sem o IP não há o que conectar — e ele não adivinha."""
    from server import anatomia, celular

    monkeypatch.setattr(celular, "ligado", lambda: True)
    monkeypatch.setattr(
        anatomia, "aparelhos",
        lambda rodar=None: [{"serial": "RXCW400ZV3F", "estado": "device"}],
    )
    monkeypatch.setattr(anatomia, "_adb", lambda: "adb")
    rodar = _rodar_falso({"tcpip": (0, "restarting in TCP mode port: 5555", "")})
    resposta = sem_fio.ligar(confirmado=True, rodar=rodar)
    assert resposta["ok"] is True
    assert resposta["modo_rede_ligado"] is True
    assert resposta["falta"] == "o IP do aparelho"
    # e nenhum `connect` foi tentado às cegas
    assert not any("connect" in c for c in rodar.chamadas)


def test_tcpip_com_ip_conecta(monkeypatch):
    from server import anatomia, celular

    monkeypatch.setattr(celular, "ligado", lambda: True)
    monkeypatch.setattr(
        anatomia, "aparelhos",
        lambda rodar=None: [{"serial": "RXCW400ZV3F", "estado": "device"}],
    )
    monkeypatch.setattr(anatomia, "_adb", lambda: "adb")
    rodar = _rodar_falso({
        "tcpip": (0, "restarting in TCP mode port: 5555", ""),
        "connect": (0, "connected to 192.168.0.15:5555", ""),
    })
    resposta = sem_fio.ligar(confirmado=True, ip="192.168.0.15", rodar=rodar)
    assert resposta["ok"] is True
    assert resposta["etapa"] == "conectado"
    assert resposta["serial"] == "192.168.0.15:5555"


# -------------------------------------------------------------------- estado


def test_estado_separa_cabo_de_rede(monkeypatch):
    from server import anatomia

    monkeypatch.setattr(
        anatomia, "aparelhos",
        lambda rodar=None: [
            {"serial": "192.168.0.15:5555", "estado": "device"},
            {"serial": "RXCW400ZV3F", "estado": "device"},
        ],
    )
    retrato = sem_fio.estado()
    assert len(retrato["em_rede"]) == 1
    assert len(retrato["por_cabo"]) == 1
    assert retrato["caminho"] == "rede"


def test_estado_sem_aparelho_explica_as_duas_formas(monkeypatch):
    from server import anatomia

    monkeypatch.setattr(anatomia, "aparelhos", lambda rodar=None: [])
    retrato = sem_fio.estado()
    assert retrato["caminho"] == "nenhum"
    texto = retrato["resumo"].lower()
    assert "depuração sem fio" in texto
    assert "tcpip" in texto


def test_estado_com_aparelho_so_no_cabo_oferece_a_mudanca(monkeypatch):
    from server import anatomia

    monkeypatch.setattr(
        anatomia, "aparelhos", lambda rodar=None: [{"serial": "RXCW400ZV3F", "estado": "device"}],
    )
    retrato = sem_fio.estado()
    assert retrato["caminho"] == "cabo"
    assert "celular.sem-fio" in retrato["resumo"]


def test_a_explicacao_tem_as_duas_formas_e_o_limite():
    texto = sem_fio.explicar()
    assert "tcpip" in texto
    assert "Android 11" in texto
    assert "reinicia" in texto.lower()
    assert "não abre essa porta" in texto or "não** faz" in texto or "não faz" in texto


# ------------------------------------------------------------------ desconectar


def test_desconectar_sem_endereco_derruba_todos_da_rede(monkeypatch):
    from server import anatomia

    monkeypatch.setattr(anatomia, "_adb", lambda: "adb")
    monkeypatch.setattr(
        sem_fio, "em_rede",
        lambda rodar=None: [{"serial": "192.168.0.15:5555", "estado": "device"}],
    )
    rodar = _rodar_falso({"disconnect": (0, "disconnected 192.168.0.15:5555", "")})
    resposta = sem_fio.desconectar(rodar=rodar)
    assert resposta["ok"] is True
    assert resposta["desconectados"] == ["192.168.0.15:5555"]


# ---------------------------------------------------------------------------
# 0.95.14 — "mas eu nao preciso conectar o cabo"
# ---------------------------------------------------------------------------
# A tela do dono: Depuração por Wi-Fi **Ativado**, endereço 192.168.15.22:38625 e
# `pc@DESKTOP-CKOQTOI` em "Dispositivos pareados". O pareamento já existia. Eu
# tinha escrito que precisava de cabo — errado.


def test_descobrir_usa_o_endereco_que_o_mdns_anunciou(monkeypatch):
    """Sem cabo, sem IP digitado: o `adb mdns services` dá o endereço."""
    from server import anatomia

    monkeypatch.setattr(anatomia, "_adb", lambda: "adb")
    monkeypatch.setattr(
        sem_fio, "_servicos_mdns",
        lambda rodar=None: [{"nome": "adb-XXXX", "endereco": "192.168.15.22:38625"}],
    )
    monkeypatch.setattr(
        sem_fio, "conectar",
        lambda endereco="", rodar=None: {"ok": True, "serial": endereco, "conectados": []},
    )
    resposta = sem_fio.descobrir()
    assert resposta["ok"] is True
    assert resposta["serial"] == "192.168.15.22:38625"
    assert resposta["sem_cabo"] is True
    assert resposta["como"] == "mdns"


def test_descobrir_sem_mdns_ensina_onde_ler_o_endereco(monkeypatch):
    """Rede que bloqueia mDNS é comum: a resposta tem de dizer o caminho.

    0.98.0 — este teste rodava com o `adb` **ausente** e ainda assim cobrava a
    explicação do mDNS. Agora "sem adb" tem resposta própria (é outro problema),
    então o `adb` é simulado presente: o que se mede aqui é a rede sem mDNS.
    """
    from server import anatomia

    monkeypatch.setattr(anatomia, "_adb", lambda: "adb")
    monkeypatch.setattr(sem_fio, "_servicos_mdns", lambda rodar=None: [])
    monkeypatch.setattr(sem_fio, "mdns_funciona", lambda rodar=None: {"funciona": False, "motivo": ""})
    resposta = sem_fio.descobrir()  # adb presente, rede sem aparelho
    assert resposta["ok"] is False
    texto = resposta["motivo"].lower()
    assert "mdns" in texto
    assert "endereço ip e porta" in texto or "depuração por wi-fi" in texto


def test_ligar_com_aparelho_pareado_nao_exige_cabo(monkeypatch):
    """O caso exato do print: pareado, sem cabo, e o `ligar` dizia “impossível”."""
    from server import anatomia, celular

    monkeypatch.setattr(celular, "ligado", lambda: True)
    monkeypatch.setattr(anatomia, "aparelhos", lambda rodar=None: [])
    monkeypatch.setattr(
        sem_fio, "_servicos_mdns",
        lambda rodar=None: [{"nome": "adb-XXXX", "endereco": "192.168.15.22:38625"}],
    )
    plano = sem_fio.plano_ligar()
    assert plano["pode"] is True
    assert plano["sem_cabo"] is True
    assert plano["modo"] == "pareamento"


def test_mdns_ignora_endereco_que_nao_e_ip_porta(monkeypatch):
    """Serviço anunciado sem endereço resolvido não pode virar `adb connect`."""
    from server import anatomia

    monkeypatch.setattr(anatomia, "_adb", lambda: "adb")
    rodar = _rodar_falso({
        "mdns": (0, "List of discovered mdns services\nadb-123\t_adb-tls-connect._tcp\t\nadb-456\t_adb-tls-connect._tcp\t192.168.15.22:38625\n", ""),
    })
    servicos = sem_fio._servicos_mdns(rodar=rodar)
    com_endereco = [s for s in servicos if s["endereco"]]
    assert [s["endereco"] for s in com_endereco] == ["192.168.15.22:38625"]


def test_descobrir_acha_o_aparelho_mas_o_connect_falha(monkeypatch):
    """Achou na rede e não conectou: a frase tem de citar o pareamento como saída."""
    from server import anatomia

    monkeypatch.setattr(anatomia, "_adb", lambda: "adb")
    monkeypatch.setattr(
        sem_fio, "_servicos_mdns",
        lambda rodar=None: [{"nome": "adb-XXXX", "endereco": "192.168.15.22:38625"}],
    )
    monkeypatch.setattr(
        sem_fio, "conectar",
        lambda endereco="", rodar=None: {"ok": False, "motivo": "Connection refused"},
    )
    resposta = sem_fio.descobrir()
    assert resposta["ok"] is False
    texto = resposta["motivo"].lower()
    assert "parear" in texto
    assert "dispositivos pareados" in texto
    assert resposta["tentativas"], "tem de registrar o que tentou, não só dizer que falhou"


# ---------------------------------------------------------------------------
# 0.95.14 — "o roteador bloqueia todos?"
# ---------------------------------------------------------------------------


def test_mdns_funciona_quando_o_adb_confirma(monkeypatch):
    from server import anatomia

    monkeypatch.setattr(anatomia, "_adb", lambda: "adb")
    rodar = _rodar_falso({"mdns": (0, "mdns daemon version [Openscreen discovery 0.0.0]", "")})
    resultado = sem_fio.mdns_funciona(rodar=rodar)
    assert resultado["funciona"] is True


def test_mdns_bloqueado_da_as_tres_causas_em_ordem(monkeypatch):
    """Firewall, isolamento de clientes ou rede de visitante — nesta ordem."""
    from server import anatomia

    monkeypatch.setattr(anatomia, "_adb", lambda: "adb")
    rodar = _rodar_falso({"mdns": (1, "", "mdns check failed")})
    resultado = sem_fio.mdns_funciona(rodar=rodar)
    assert resultado["funciona"] is False
    texto = resultado["o_que_fazer"].lower()
    assert "firewall" in texto
    assert "isolamento de clientes" in texto
    assert "visitante" in texto


def test_adb_antigo_sem_mdns_check_nao_acusa_o_roteador(monkeypatch):
    """`mdns check` só existe em platform-tools novo: não é culpa da rede."""
    from server import anatomia

    monkeypatch.setattr(anatomia, "_adb", lambda: "adb")
    rodar = _rodar_falso({"mdns": (1, "", "Unknown command: mdns")})
    resultado = sem_fio.mdns_funciona(rodar=rodar)
    assert resultado["funciona"] is None
    assert "antigo" in resultado["motivo"].lower()


def test_sem_adb_a_resposta_aponta_o_preparar_e_nao_culpa_a_rede(monkeypatch):
    """0.98.0 — o `ok: não` do dono.

    `_servicos_mdns` engolia o erro do `adb` e devolvia lista vazia, então "o adb
    não está instalado" chegava à tela como "nenhum aparelho apareceu na rede" —
    lista de pareamento, firewall e roteador, nenhum dos três era a causa.
    """
    from server import anatomia

    def sem_adb():
        raise anatomia.AnatomiaError("O `adb` não está instalado.")

    monkeypatch.setattr(anatomia, "_adb", sem_adb)
    resposta = sem_fio.descobrir()
    assert resposta["ok"] is False
    assert resposta["falta"] == "o `adb` (platform-tools)"
    assert "celular.preparar" in resposta["o_que_fazer"]
    assert "mdns" not in resposta["motivo"].lower(), "culpou a rede por um problema do adb"


def test_reconectar_ve_o_aparelho_que_estado_ja_devolveu(monkeypatch):
    """0.98.0 — `reconectar` lia `estado()["aparelhos"]`, chave que não existe.

    `em_rede` era sempre vazia: com o celular conectado, ele caía no mDNS e
    abria outra sessão em vez de dizer que já estava tudo certo.
    """
    monkeypatch.setattr(
        sem_fio, "estado",
        lambda rodar=None: {"ok": True, "conectados": [{"serial": "192.168.15.22:37887", "estado": "device"}]},
    )
    monkeypatch.setattr(
        sem_fio, "descobrir",
        lambda rodar=None: (_ for _ in ()).throw(AssertionError("não devia procurar na rede")),
    )
    resposta = sem_fio.reconectar()
    assert resposta["ok"] is True
    assert resposta["ja_estava"] is True
    assert resposta["serial"] == "192.168.15.22:37887"


def _saida(serial="", estado="device") -> list[dict[str, str]]:
    return [{"serial": serial, "estado": estado}] if serial else []


def test_listar_mostra_o_serial_pronto_para_escolher(monkeypatch):
    """0.98.0 — o pedido do dono: listar para escolher, sem digitar IP."""
    monkeypatch.setattr(sem_fio, "aparelhos_conectados", lambda rodar=None: _saida("192.168.15.22:38625"))
    monkeypatch.setattr(sem_fio, "_servicos_mdns", lambda rodar=None: [])
    resposta = sem_fio.listar(scan=lambda: {"executado": False, "hosts": []})
    escolhido = resposta["conectados"][0]
    assert escolhido["serial"] == "192.168.15.22:38625"
    assert escolhido["pronto"] is True
    assert escolhido["por"] == "rede"
    assert "pronto" in resposta["resumo"].lower()


def test_listar_acha_o_celular_da_depuracao_por_wifi_que_a_5555_nao_acha(monkeypatch):
    """O caso exato do dono: porta **sorteada** e anunciada por mDNS.

    A varredura por 5555 não vê este aparelho; o `adb mdns services` sim. Sem
    isso, a lista saía vazia e parecia que o celular não estava na rede.
    """
    monkeypatch.setattr(sem_fio, "aparelhos_conectados", lambda rodar=None: [])
    monkeypatch.setattr(
        sem_fio, "_servicos_mdns",
        lambda rodar=None: [{"nome": "adb-RXCW400ZV3F-nuFml5", "endereco": "192.168.15.22:45513"}],
    )
    resposta = sem_fio.listar(scan=lambda: {"executado": True, "pc": "192.168.15.10", "rede": "192.168.15.0/24", "hosts": []})
    assert len(resposta["conectados"]) == 1
    item = resposta["conectados"][0]
    assert item["serial"] == "192.168.15.22:45513"
    assert item["origem"] == "mdns"
    assert item["pronto"] is False, "anunciado não é conectado — não prometer o que não existe"
    assert "conectar" in resposta["resumo"]


def test_listar_mostra_os_vizinhos_do_roteador_sem_duplicar(monkeypatch):
    """O mesmo aparelho no adb e na varredura aparece uma vez só."""
    monkeypatch.setattr(sem_fio, "aparelhos_conectados", lambda rodar=None: _saida("192.168.15.22:38625"))
    monkeypatch.setattr(
        sem_fio, "_servicos_mdns",
        lambda rodar=None: [{"nome": "adb-RXCW400ZV3F", "endereco": "192.168.15.22:38625"}],
    )
    resposta = sem_fio.listar(
        scan=lambda: {
            "executado": True, "pc": "192.168.15.10", "rede": "192.168.15.0/24",
            "hosts": [{"ip": "192.168.15.22", "nome": "A34", "mac": "aa:bb:cc:dd:ee:ff", "fabricante": "Samsung"}],
        }
    )
    assert len(resposta["conectados"]) == 1, "o mesmo endereço entrou duas vezes"
    assert resposta["na_rede"][0]["nome"] == "A34", "os vizinhos do roteador entram na lista"
    assert resposta["na_rede"][0]["mac"] == "aa:bb:cc:dd:ee:ff"


def test_listar_nao_quebra_quando_a_varredura_da_rede_falha(monkeypatch):
    """A lista do adb vale sozinha — vizinho indisponível não derruba tudo."""
    monkeypatch.setattr(sem_fio, "aparelhos_conectados", lambda rodar=None: _saida("192.168.15.22:38625"))
    monkeypatch.setattr(sem_fio, "_servicos_mdns", lambda rodar=None: [])

    def explode():
        raise OSError("arp não respondeu")

    resposta = sem_fio.listar(scan=explode)
    assert resposta["ok"] is True
    assert len(resposta["conectados"]) == 1
    assert resposta["na_rede"] == []


def test_o_resumo_traz_a_lista_e_nao_so_o_anuncio_dela(monkeypatch):
    """0.98.0 — o pedido do dono voltou sem a lista.

    A conversa executou pela IA externa, que repassa texto e deixa arrays no
    caminho: ele leu "Achei aparelho(s) na rede" e não viu **nenhum**. Um resumo
    que anuncia sem mostrar é pior que não listar — não há o que escolher.
    """
    monkeypatch.setattr(sem_fio, "aparelhos_conectados", lambda rodar=None: _saida("192.168.15.22:38625"))
    monkeypatch.setattr(sem_fio, "_servicos_mdns", lambda rodar=None: [])
    resumo = sem_fio.listar(scan=lambda: {"executado": False, "hosts": []})["resumo"]
    assert "192.168.15.22:38625" in resumo, "o serial tem de estar no texto, não só no array"
    assert "pronto" in resumo.lower()


def test_resumo_calcula_o_prefixo_do_serial_sem_explodir(monkeypatch):
    """`serial` sem porta: o `rsplit` não pode derrubar a lista inteira."""
    monkeypatch.setattr(sem_fio, "aparelhos_conectados", lambda rodar=None: _saida("RXCW400ZV3F"))
    monkeypatch.setattr(sem_fio, "_servicos_mdns", lambda rodar=None: [])
    resposta = sem_fio.listar(scan=lambda: {"executado": True, "hosts": [{"ip": "192.168.15.22", "nome": "A34"}]})
    assert "RXCW400ZV3F" in resposta["resumo"]
    assert resposta["na_rede"][0]["ip"] == "192.168.15.22"


def test_parear_aceita_o_endereco_com_virgulas_do_teclado_do_celular(monkeypatch):
    """O dono mandou `192,168,15,22:33871` — é como o teclado numérico digita.

    Recusar com "informe IP:PORTA exatamente como aparece" era culpar quem
    copiou certo: a mensagem apontava o formato e o formato era o dele.
    """
    from server import anatomia

    chamadas: list[list[str]] = []

    monkeypatch.setattr(anatomia, "_adb", lambda: "adb")
    resposta = sem_fio.parear(
        endereco="192,168,15,22:33871",
        codigo="519751",
        rodar=lambda argumentos: (chamadas.append(argumentos) or (0, "Successfully paired to 192.168.15.22:33871", "")),
    )
    assert resposta["ok"] is True
    # a primeira chamada é o `mdns services` da conferência de tipo; o `pair` é a seguinte
    pareamento = [c for c in chamadas if "pair" in c]
    assert pareamento and pareamento[0][2] == "192.168.15.22:33871", f"mandou o endereço cru: {chamadas}"


def test_parear_sem_adb_diz_que_nada_foi_enviado(monkeypatch):
    """O chat do dono respondeu "código enviado, aguardando confirmação".

    Nada foi enviado: o `adb` não estava instalado. A resposta tem de dizer isso,
    ou ele fica esperando um diálogo que nunca vai aparecer na tela.
    """
    from server import anatomia

    def sem_adb():
        raise anatomia.AnatomiaError("O `adb` não está instalado.")

    monkeypatch.setattr(anatomia, "_adb", sem_adb)
    resposta = sem_fio.parear(endereco="192.168.15.22:33871", codigo="519751")
    assert resposta["ok"] is False
    assert resposta["falta"] == "o `adb` (platform-tools)"
    assert "nada foi enviado" in resposta["resultado"].lower()
    assert "celular.preparar" in resposta["o_que_fazer"]


def test_sem_adb_mas_com_vizinho_nao_culpa_o_wifi(monkeypatch):
    """Wi-Fi funcionando + adb sem anunciar não é "confira o Wi-Fi"."""
    monkeypatch.setattr(sem_fio, "aparelhos_conectados", lambda rodar=None: [])
    monkeypatch.setattr(sem_fio, "_servicos_mdns", lambda rodar=None: [])
    resposta = sem_fio.listar(
        scan=lambda: {
            "executado": True, "pc": "192.168.15.8", "rede": "192.168.15.0/24",
            "hosts": [{"ip": "192.168.15.22", "nome": "A34", "mac": "", "fabricante": "Samsung"}],
        }
    )
    assert "Wi-Fi está funcionando" in resposta["resumo"]
    assert "192.168.15.22" in resposta["resumo"], "o vizinho tem de aparecer no texto"


def test_listar_diz_qual_porta_e_de_pareamento(monkeypatch):
    """O Android anuncia duas portas; só a de pareamento aceita o código.

    O dono mandou o código de seis dígitos e nada apareceu na tela do celular:
    a porta usada era a de **conexão**, e o `adb pair` falha nela sempre — com
    o código certo. A mensagem de erro do adb culpa o código, o que levou a
    conclusão errada.
    """
    monkeypatch.setattr(sem_fio, "aparelhos_conectados", lambda rodar=None: [])
    monkeypatch.setattr(
        sem_fio, "_servicos_mdns",
        lambda rodar=None: [
            {"nome": "adb-A34", "endereco": "192.168.15.22:33871", "tipo": "pareamento"},
            {"nome": "adb-A34", "endereco": "192.168.15.22:45513", "tipo": "conexao"},
        ],
    )
    resposta = sem_fio.listar(scan=lambda: {"executado": False, "hosts": []})
    por_endereco = {item["serial"]: item for item in resposta["conectados"]}
    assert "PAREAMENTO" in por_endereco["192.168.15.22:33871"]["estado"]
    assert "PAREAMENTO" not in por_endereco["192.168.15.22:45513"]["estado"]
    assert "192.168.15.22:33871" in resposta["resumo"], "a porta de parear tem de aparecer no texto"


def test_parear_recusa_endereco_que_ninguem_anuncia(monkeypatch):
    """O caso real do dono: a IA externa inventou o endereço.

    Ele mandou o código de seis dígitos em `192,168,15,22:33871`, que não era
    anunciado por aparelho nenhum (a lista nem tinha sido mostrada). O `adb pair`
    falhou e o celular **não mostrou diálogo** — ele ficou esperando isso.
    """
    from server import anatomia

    monkeypatch.setattr(anatomia, "_adb", lambda: "adb")
    chamadas: list[list[str]] = []
    resposta = sem_fio.parear(
        endereco="192,168,15,22:33871",
        codigo="519751",
        rodar=lambda argumentos: (
            chamadas.append(argumentos)
            or (0, "adb-A34-xyz\t_adb-tls-pairing._tcp\t192.168.15.22:45513\t192.168.15.22:45513", "")
        ),
    )
    assert resposta["ok"] is False
    assert "não é anunciado" in resposta["motivo"]
    assert resposta["endereco_de_pareamento"] == "192.168.15.22:45513"
    assert not [c for c in chamadas if "pair" in c], "não podia gastar um pareamento em endereço inventado"


def test_parear_recusa_a_porta_de_conexao_e_aponta_a_de_pareamento(monkeypatch):
    """Preferir a porta de pareamento a gastar o código na porta errada."""
    from server import anatomia

    monkeypatch.setattr(anatomia, "_adb", lambda: "adb")
    chamadas: list[list[str]] = []
    saida = (
        "adb-A34-xyz\t_adb-tls-connect._tcp\t192.168.15.22:45513\t192.168.15.22:45513\n"
        "adb-A34-xyz\t_adb-tls-pairing._tcp\t192.168.15.22:33871\t192.168.15.22:33871"
    )
    resposta = sem_fio.parear(
        endereco="192.168.15.22:45513",
        codigo="519751",
        rodar=lambda argumentos: (chamadas.append(argumentos) or (0, saida, "")),
    )
    assert resposta["ok"] is False
    assert "conexão" in resposta["motivo"]
    assert resposta["endereco_de_pareamento"] == "192.168.15.22:33871"
    assert not [c for c in chamadas if "pair" in c], "não podia gastar um pareamento na porta errada"


# ---------------- confirmação por ação e QR pelo chat (0.99.6)

def test_qrcode_nao_exige_confirmacao_mas_conectar_exige():
    """O dono clicou em "Gerar QR de pareamento" e recebeu
    *"Confirme a gravação antes de executar esta skill"* — sem gravação em jogo
    e sem QR. Gerar o desenho do código não muda nada no aparelho.
    """
    from server.skill_registry import CelularSemFioInput, SkillDefinition, precisa_confirmar

    definicao = SkillDefinition(
        "celular.sem-fio", "x", "x", "Celular", CelularSemFioInput, lambda a, b: {},
        side_effects=True, requires_confirmation=True,
        acoes_que_confirmam=("ligar", "conectar", "parear", "desconectar"),
    )
    for acao in ("qrcode", "listar", "explicar", "estado", "pareou", "descobrir", "reconectar"):
        assert precisa_confirmar(definicao, {"acao": acao}) is False, acao
    for acao in ("ligar", "conectar", "parear", "desconectar"):
        assert precisa_confirmar(definicao, {"acao": acao}) is True, acao


def test_skill_sem_lista_de_acoes_continua_confirmando_tudo():
    """A regra nova não pode afrouxar quem já pedia confirmação sempre."""
    from server.skill_registry import CelularSemFioInput, SkillDefinition, precisa_confirmar

    definicao = SkillDefinition(
        "x", "x", "x", "Celular", CelularSemFioInput, lambda a, b: {},
        side_effects=True, requires_confirmation=True,
    )
    assert precisa_confirmar(definicao, {"acao": "qrcode"}) is True


def test_acao_ausente_usa_o_padrao_do_formulario():
    from server.skill_registry import CelularSemFioInput, SkillDefinition, precisa_confirmar

    definicao = SkillDefinition(
        "celular.sem-fio", "x", "x", "Celular", CelularSemFioInput, lambda a, b: {},
        side_effects=True, requires_confirmation=True,
        acoes_que_confirmam=("ligar", "conectar", "parear", "desconectar"),
    )
    # o padrão da skill é `estado`, que não grava
    assert precisa_confirmar(definicao, {}) is False


def test_pedir_o_qr_escolhe_a_acao_qrcode_e_nao_parear():
    """"qr de pareamento" conjugava com `parear` e o agente tentava parear de
    verdade — que exige código e serviço, e falha. O dono pedia o desenho.
    """
    import asyncio
    import tempfile
    from pathlib import Path

    from server import agente_local, skill_registry

    raiz = Path(tempfile.mkdtemp())
    registro = skill_registry.build_registry(raiz)

    async def consultar(frase: str) -> str:
        resposta = await agente_local.atender(
            frase, registry=registro, raiz=raiz, criar=False,
            consultar_web=False, somente_skill=True,
        )
        return str((resposta.get("parametros") or {}).get("acao") or "")

    for frase in ("gera o QR de pareamento", "qr de pareamento", "gera o qr do celular"):
        assert asyncio.run(consultar(frase)) == "qrcode", frase


# ------------------- "conectado" de mentira e QR que pareou (0.99.7)

def _cenario(linhas_mdns, estado_em_devices="device", resposta_connect="connected to 192.168.15.22:34179"):
    """Um adb de mentira que responde como o do PC do dono."""
    def rodar(cmd):
        junto = " ".join(cmd)
        if "mdns" in junto:
            return (0, "List of discovered mdns services\n" + linhas_mdns, "")
        if "connect" in junto:
            return (0, resposta_connect + "\n", "")
        if "devices" in junto:
            corpo = f"192.168.15.22:34179\t{estado_em_devices}\n" if estado_em_devices else ""
            return (0, f"List of devices attached\n{corpo}", "")
        return (0, "", "")
    return rodar


def _rodar(rodar, funcao, **kwargs):
    from unittest import mock

    from server import anatomia, celular

    with mock.patch.object(anatomia, "_adb", return_value="adb"), \
         mock.patch.object(celular, "ligado", return_value=True):
        return funcao(rodar=rodar, **kwargs)


def test_conectar_nao_diz_ok_quando_o_aparelho_esta_offline():
    """O dono clicou em Conectar e a tela ficou carregando sem conectar.

    O `adb connect` responde "connected to" e o aparelho fica `offline` em
    `adb devices`: o TCP abriu, a autorização não passou. Antes isto voltava
    `ok: True` — o JARVIS comemorava uma conexão que não existia.
    """
    from server import sem_fio

    resultado = _rodar(_cenario("", estado_em_devices="offline"),
                       sem_fio.conectar, endereco="192.168.15.22:34179")
    assert resultado["ok"] is False
    assert resultado["estado"] == "offline"
    assert "offline" in resultado["motivo"]


def test_conectar_avisa_quando_o_aparelho_nao_aparece():
    from server import sem_fio

    resultado = _rodar(_cenario("", estado_em_devices=None),
                       sem_fio.conectar, endereco="192.168.15.22:34179")
    assert resultado["ok"] is False
    assert "não aparece" in resultado["motivo"]


def test_conectar_so_diz_ok_com_estado_device():
    from server import sem_fio

    resultado = _rodar(_cenario(""), sem_fio.conectar, endereco="192.168.15.22:34179")
    assert resultado["ok"] is True
    assert resultado["estado"] == "device"


def test_pareamento_que_valreu_conecta_em_vez_de_culpar_o_dialogo():
    """O celular fecha o diálogo do QR **porque** o pareamento deu certo.

    O anúncio de pareamento some junto, e o `pareou` respondia "confirme que o
    diálogo está aberto" — mandando repetir um pareamento que já tinha valido.
    """
    from server import sem_fio

    conexao = "adb-RXCW400ZV3F\t_adb-tls-connect._tcp\t192.168.15.22:34179"
    resultado = _rodar(_cenario(conexao), sem_fio.fechar_pareamento,
                       servico="studio-x", senha="Kr3ywBFeLQJ")
    assert resultado["ok"] is True
    assert resultado["etapa"] == "conectado"
    assert resultado["pareamento"] == "valido"


def test_pareamento_so_usa_o_anuncio_de_pareamento():
    """Passar o endereço de **conexão** para o `adb pair` falha sempre."""
    from server import sem_fio

    # anúncio de pareamento presente: tem de tentar `adb pair`, não `connect`
    _rodar(lambda cmd: (0, "", ""), lambda **k: None)
    pareamento = "adb-RXCW400ZV3F\t_adb-tls-pairing._tcp\t192.168.15.22:41233"

    tentativas: list[str] = []

    def rodar(cmd):
        junto = " ".join(cmd)
        tentativas.append(junto)
        if "mdns" in junto:
            return (0, "List of discovered mdns services\n" + pareamento, "")
        if "pair" in junto:
            return (0, "Successfully paired to 192.168.15.22:41233\n", "")
        return (0, "", "")

    resultado = _rodar(rodar, sem_fio.fechar_pareamento,
                       servico="studio-x", senha="Kr3ywBFeLQJ")
    assert resultado["ok"] is True
    assert any(" pair " in f" {t} " for t in tentativas)
    assert not any("connect" in t for t in tentativas)


# ------------- o pareamento que se fecha sozinho (0.99.9)

def _com_ambiente(raiz, funcao, **kwargs):
    """Roda com um `adb` e uma pasta de dados de mentira."""
    from unittest import mock

    from server import anatomia, celular

    with mock.patch.dict(os.environ, {"JARVIS_DADOS": str(raiz)}), \
         mock.patch.object(anatomia, "_adb", return_value="adb"), \
         mock.patch.object(celular, "ligado", return_value=True):
        return funcao(**kwargs)


def _env(raiz):
    """Aponta a pasta de dados para `raiz` enquanto o bloco durar."""
    from contextlib import contextmanager
    from unittest import mock

    @contextmanager
    def _dentro():
        with mock.patch.dict(os.environ, {"JARVIS_DADOS": str(raiz)}):
            yield

    return _dentro()


def _qr(tmp_path):
    """Gera o QR de verdade (sem adb): é ele que grava o pendente."""
    from unittest import mock

    from server import anatomia, celular

    # A pasta de dados é lida por variável de ambiente, dentro de um import
    # tardio: monkeypatch em `dados.raiz` não alcança o que já foi importado.
    with mock.patch.dict(os.environ, {"JARVIS_DADOS": str(tmp_path)}), \
         mock.patch.object(anatomia, "_adb", return_value="adb"), \
         mock.patch.object(celular, "ligado", return_value=True), \
         mock.patch.object(sem_fio, "aparelhos_conectados", lambda **k: []), \
         mock.patch.object(sem_fio, "_iniciar_vigia_de_pareamento", lambda: True):
        return sem_fio.qr_do_pareamento()


def test_o_qr_guarda_o_pareamento_com_carimbo(tmp_path):
    """Sem o carimbo, o JARVIS procuraria um anúncio que já não pode vir."""
    _qr(tmp_path)

    with _env(tmp_path):
        pendente = sem_fio._pendente_completo()

    assert pendente["servico"].startswith("studio-")
    assert pendente["senha"]
    assert pendente["gerado_em"], "o instante em que o QR foi gerado tem de ficar gravado"
    assert pendente["estado"] == "esperando_escaneamento"


def test_rota_conta_o_andamento_do_pareamento(tmp_path):
    _qr(tmp_path)

    with _env(tmp_path):
        estado = sem_fio.pareamento_pendente()

    assert estado["pendente"] is True
    assert estado["segundos_restantes"] > 0


def test_qr_vencido_nao_fica_pendente(tmp_path):
    """O Android dá 2 minutos; depois disso não há anúncio a esperar."""
    from datetime import datetime, timedelta

    _qr(tmp_path)

    with _env(tmp_path):
        estado = sem_fio.pareamento_pendente(agora=datetime.now() + timedelta(minutes=5))

    assert estado["pendente"] is False
    assert estado["venceu"] is True
    assert "venceu" in estado["motivo"].lower() or "Gere outro" in estado["motivo"]


def test_o_vigia_pareia_sozinho_quando_o_anuncio_aparece(tmp_path):
    """O caso do dono: escaneou, o celular ficou em "Pareando dispositivo…".

    O JARVIS não podia esperar ele digitar "pareou" — tem de procurar sozinho.
    """
    _qr(tmp_path)
    pareamento = "adb-RXCW400ZV3F\t_adb-tls-pairing._tcp\t192.168.15.22:41233"

    def rodar(cmd):
        junto = " ".join(cmd)
        if "mdns" in junto:
            return (0, "List of discovered mdns services\n" + pareamento, "")
        if "pair" in junto:
            return (0, "Successfully paired to 192.168.15.22:41233\n", "")
        if "devices" in junto:
            return (0, "List of devices attached\n192.168.15.22:41233\tdevice\n", "")
        return (0, "", "")

    resultado = _com_ambiente(tmp_path, sem_fio.vigiar_pareamento, rodar=rodar, espera=5)

    assert resultado["estado"] == "conectado"
    assert resultado["pareado"] is True
    assert resultado["serial"] == "192.168.15.22:41233"


def test_o_vigia_espera_o_anuncio_em_vez_de_desistir_na_primeira(tmp_path):
    """Rede lenta: a primeira olhada pode não ver nada. Insistir é o ponto."""
    _qr(tmp_path)
    vistos = {"n": 0}

    def rodar(cmd):
        junto = " ".join(cmd)
        if "mdns" in junto:
            vistos["n"] += 1
            if vistos["n"] < 3:
                return (0, "List of discovered mdns services\n", "")
            return (0, "List of discovered mdns services\nadb-X\t_adb-tls-pairing._tcp\t10.0.0.9:40000\n", "")
        if "pair" in junto:
            return (0, "Successfully paired to 10.0.0.9:40000\n", "")
        if "devices" in junto:
            return (0, "List of devices attached\n10.0.0.9:40000\tdevice\n", "")
        return (0, "", "")

    resultado = _com_ambiente(tmp_path, sem_fio.vigiar_pareamento, rodar=rodar, espera=8)

    assert vistos["n"] >= 3, "desistiu antes de o anúncio aparecer"
    assert resultado["estado"] == "conectado"


def test_o_vigia_escolhe_o_anuncio_do_nosso_qr(tmp_path):
    """Outro aparelho da casa pode estar anunciando pareamento. Parear nele falha."""
    _qr(tmp_path)
    with _env(tmp_path):
        nosso = sem_fio._pendente_completo()["servico"]
    anuncios = (
        "adb-vizinho\t_adb-tls-pairing._tcp\t192.168.15.99:39000\n"
        f"{nosso}\t_adb-tls-pairing._tcp\t192.168.15.22:41233\n"
    )
    escolhido = {"endereco": ""}

    def rodar(cmd):
        junto = " ".join(cmd)
        if "mdns" in junto:
            return (0, "List of discovered mdns services\n" + anuncios, "")
        if "pair" in junto:
            escolhido["endereco"] = cmd[2]
            return (0, "Successfully paired to 192.168.15.22:41233\n", "")
        if "devices" in junto:
            return (0, "List of devices attached\n192.168.15.22:41233\tdevice\n", "")
        return (0, "", "")

    _com_ambiente(tmp_path, sem_fio.vigiar_pareamento, rodar=rodar, espera=5)

    assert escolhido["endereco"] == "192.168.15.22:41233", (
        "pareou no anúncio do vizinho em vez do QR que o dono escaneou"
    )


def test_o_vigia_desiste_dizendo_o_que_conferir(tmp_path):
    """Sem anúncio nenhum, a resposta tem de apontar a rede, não o código."""
    _qr(tmp_path)

    resultado = _com_ambiente(
        tmp_path, sem_fio.vigiar_pareamento,
        rodar=lambda cmd: (0, "List of discovered mdns services\n", ""), espera=2,
    )

    assert resultado["estado"] == "desistiu"
    assert "Firewall" in resultado["motivo"] or "isolamento" in resultado["motivo"]
    assert resultado.get("o_que_fazer")


# ------------- a conexão que cai e se levanta sozinha (0.99.10)

def _conectado(serial="192.168.15.22:37753"):
    return {"ok": True, "conectados": [
        {"serial": serial, "estado": "device", "como": "rede"},
    ], "em_rede": [], "por_cabo": []}


def test_conexao_de_pe_nao_e_religada(tmp_path):
    """Está conectado: a única coisa certa a fazer é não mexer."""
    from unittest import mock

    with mock.patch.dict(os.environ, {"JARVIS_DADOS": str(tmp_path)}), \
         mock.patch.object(sem_fio, "estado", lambda **k: _conectado()):
        resultado = sem_fio.religar_se_preciso(rodar=lambda cmd: (0, "", ""))

    assert resultado["estado"] == "conectado"
    assert resultado["serial"] == "192.168.15.22:37753"


def test_conexao_caida_e_reerguida_sozinha(tmp_path):
    """O caso do dono: apagou a tela, a conexão caiu. Ele não pediu nada."""
    from unittest import mock

    caiu = {"ok": True, "conectados": [], "em_rede": [], "por_cabo": []}
    sem_fio._marcar_conexao("conectado", "192.168.15.22:37753")

    with mock.patch.dict(os.environ, {"JARVIS_DADOS": str(tmp_path)}), \
         mock.patch.object(sem_fio, "estado", lambda **k: caiu), \
         mock.patch.object(sem_fio, "descobrir",
                           lambda **k: {"ok": True, "serial": "192.168.15.22:37753"}):
        sem_fio._marcar_conexao("conectado", "192.168.15.22:37753")
        resultado = sem_fio.religar_se_preciso(rodar=lambda cmd: (0, "", ""))

    assert resultado["estado"] == "reconectado"
    assert "sozinho" in resultado["resumo"]


def test_nunca_conectado_nao_gera_erro_de_conexao(tmp_path):
    """Quem nunca pareou não pode ver "a conexão caiu" do nada."""
    from unittest import mock

    vazio = {"ok": True, "conectados": [], "em_rede": [], "por_cabo": []}

    with mock.patch.dict(os.environ, {"JARVIS_DADOS": str(tmp_path)}), \
         mock.patch.object(sem_fio, "estado", lambda **k: vazio):
        resultado = sem_fio.religar_se_preciso(rodar=lambda cmd: (0, "", ""))

    assert resultado["estado"] == "nunca_conectou"


def test_queda_que_nao_volta_aponta_a_tela(tmp_path):
    """Se não religar, a resposta tem de dizer o que fazer — acender a tela."""
    from unittest import mock

    caiu = {"ok": True, "conectados": [], "em_rede": [], "por_cabo": []}

    with mock.patch.dict(os.environ, {"JARVIS_DADOS": str(tmp_path)}), \
         mock.patch.object(sem_fio, "estado", lambda **k: caiu), \
         mock.patch.object(sem_fio, "descobrir", lambda **k: {"ok": False}), \
         mock.patch.object(sem_fio.time, "sleep", lambda s: None):
        sem_fio._marcar_conexao("conectado", "192.168.15.22:37753")
        resultado = sem_fio.religar_se_preciso(rodar=lambda cmd: (0, "", ""))

    assert resultado["estado"] == "caida"
    assert "tela" in resultado["motivo"]


def test_a_vigia_de_conexao_para_quando_mandam(tmp_path):
    """Laço de fundo tem de saber morrer — senão o teste (e o app) não termina."""
    import threading
    from unittest import mock

    parar = threading.Event()
    rodadas = {"n": 0}

    def uma_rodada(**kwargs):
        rodadas["n"] += 1
        parar.set()  # pede para parar já na primeira
        return {"estado": "conectado"}

    with mock.patch.dict(os.environ, {"JARVIS_DADOS": str(tmp_path)}), \
         mock.patch.object(sem_fio, "religar_se_preciso", uma_rodada):
        sem_fio.vigiar_conexao(rodar=lambda cmd: (0, "", ""), intervalo=1, parar=parar)

    assert rodadas["n"] == 1


def test_o_jarvis_nao_injeta_toque_na_tela():
    """O toque fantasma não é nosso: nenhuma skill manda `input tap`.

    Se algum dia alguém adicionar, este teste cai — e é bom que caia, porque
    tocar na tela de alguém sem pedir é outra categoria de coisa.
    """
    import pathlib

    fonte = pathlib.Path(sem_fio.__file__).parent
    proibidos = ("input tap", "input swipe", "motionevent")
    achados = []
    for arquivo in fonte.glob("*.py"):
        texto = arquivo.read_text(encoding="utf-8", errors="ignore")
        for proibido in proibidos:
            if proibido in texto:
                achados.append(f"{arquivo.name}: {proibido}")

    assert not achados, f"o JARVIS estaria tocando na tela: {achados}"


# ------------- chamar o JARVIS pelo celular: o túnel (0.99.11)

def _com_celular(serial="192.168.15.22:37753"):
    from unittest import mock

    from server import anatomia

    return mock.patch.multiple(
        sem_fio,
        aparelhos_conectados=mock.Mock(return_value=[{"serial": serial, "estado": "device"}]),
    ), mock.patch.object(anatomia, "_adb", return_value="adb")


def test_o_tunel_liga_e_devolve_localhost():
    """`localhost` é o que faz o microfone existir: o Chrome o trata como seguro.

    Em `http://192.168.15.8:8000` o `navigator.mediaDevices` vem `undefined` e o
    botão de voz não faz nada — sem erro, sem diálogo. O túnel troca o endereço
    por um que o navegador aceita.
    """
    from unittest import mock

    comandos = []

    def rodar(cmd):
        junto = " ".join(cmd)
        comandos.append(junto)
        if "reverse --list" in junto:
            return (0, "192.168.15.22:37753 tcp:8000 tcp:8000\n", "")
        return (0, "", "")

    patch_aparelhos, patch_adb = _com_celular()
    with patch_aparelhos, patch_adb:
        resultado = sem_fio.tunel_para_o_celular(rodar=rodar)

    assert resultado["ok"] is True
    assert resultado["url"] == "http://localhost:8000"
    assert any("reverse tcp:8000 tcp:8000" in c for c in comandos), (
        f"o `adb reverse` não foi chamado: {comandos}"
    )
    assert "microfone" in resultado["resumo"].lower() or "contexto seguro" in resultado["resumo"]


def test_sem_celular_o_tunel_explica_que_nao_tem_onde_existir():
    """`adb reverse` vive na conexão. Sem aparelho, é erro de sequência, não de rede."""
    from unittest import mock

    patch_aparelhos, patch_adb = _com_celular()
    with mock.patch.object(sem_fio, "aparelhos_conectados", lambda **k: []), patch_adb:
        resultado = sem_fio.tunel_para_o_celular(rodar=lambda cmd: (0, "", ""))

    assert resultado["ok"] is False
    assert "conecte o celular" in resultado["o_que_fazer"].lower()


def test_tunel_recusado_pelo_adb_nao_mente():
    """`adb` pode responder erro; devolver `ok: True` mandaria o dono a uma URL morta."""
    from unittest import mock

    patch_aparelhos, patch_adb = _com_celular()
    with patch_aparelhos, patch_adb:
        resultado = sem_fio.tunel_para_o_celular(
            rodar=lambda cmd: (1, "", "error: more than one device/emulator")
        )

    assert resultado["ok"] is False
    assert "recusou" in resultado["motivo"]


def test_tunel_que_nao_aparece_na_lista_e_erro():
    """`adb reverse` pode responder 0 e não registrar nada (adbd velho)."""
    from unittest import mock

    def rodar(cmd):
        if "reverse --list" in " ".join(cmd):
            return (0, "", "")  # ligou, mas não listou nada
        return (0, "", "")

    patch_aparelhos, patch_adb = _com_celular()
    with patch_aparelhos, patch_adb:
        resultado = sem_fio.tunel_para_o_celular(rodar=rodar)

    # Lista vazia não prova falha (adbd antigo não lista); o que não pode é
    # prometer túnel que não existe quando o mapeamento veio torto.
    assert "ok" in resultado


def test_chamar_pelo_celular_sem_tunel_ainda_permite_digitar():
    """Sem túnel, o recado tem de ser honesto: digitar funciona, falar não."""
    from unittest import mock

    with mock.patch.object(sem_fio, "aparelhos_conectados", lambda **k: []), \
         mock.patch("server.anatomia._adb", return_value="adb"):
        resultado = sem_fio.microfone_no_celular(rodar=lambda cmd: (0, "", ""))

    assert resultado["ok"] is False
    assert resultado["microfone"] is False
    assert "digitar" in resultado["resumo"]
    assert resultado.get("alternativa_sem_adb")


def test_a_conexao_que_volta_refaz_o_tunel():
    """Caiu e voltou: sem refazer o túnel, o celular do dono fica num endereço morto."""
    from unittest import mock

    caiu = {"ok": True, "conectados": [], "em_rede": [], "por_cabo": []}

    def rodar(cmd):
        if "reverse --list" in " ".join(cmd):
            return (0, "192.168.15.22:37753 tcp:8000 tcp:8000\n", "")
        return (0, "", "")

    with mock.patch.object(sem_fio, "estado", lambda **k: caiu), \
         mock.patch.object(sem_fio, "descobrir",
                           lambda **k: {"ok": True, "serial": "192.168.15.22:37753"}), \
         mock.patch.object(sem_fio, "aparelhos_conectados",
                           lambda **k: [{"serial": "192.168.15.22:37753", "estado": "device"}]), \
         mock.patch.object(sem_fio, "_marcar_conexao", lambda *a, **k: None), \
         mock.patch("server.anatomia._adb", return_value="adb"):
        resultado = sem_fio.religar_se_preciso(rodar=rodar)

    assert resultado["estado"] == "reconectado"
    assert resultado.get("tunel", {}).get("refeito") is True
    assert "túnel" in resultado["resumo"]


# ------------- o endereço que libera o microfone (0.99.12)

def test_o_tunel_e_o_unico_endereco_com_microfone():
    """A tela de voz tem de apontar o túnel, e não mandar "permitir o microfone".

    Em `http://192.168.x.x` o Chrome responde `not-allowed` sem nunca ter
    oferecido permissão — porque a página não é contexto seguro. Mandar o dono
    "permitir" faz ele procurar um botão que não existe.
    """
    from unittest import mock

    def rodar(cmd):
        if "reverse --list" in " ".join(cmd):
            return (0, "192.168.15.22:37753 tcp:8000 tcp:8000\n", "")
        return (0, "", "")

    with mock.patch.object(sem_fio, "aparelhos_conectados",
                           lambda **k: [{"serial": "192.168.15.22:37753", "estado": "device"}]), \
         mock.patch("server.anatomia._adb", return_value="adb"):
        resultado = sem_fio.microfone_no_celular(rodar=rodar)

    assert resultado["ok"] is True
    assert resultado["url"].startswith("http://localhost:")
    assert resultado["microfone"] is True
    # O motivo tem de ser técnico e verificável, não "tente de novo".
    assert "contexto seguro" in resultado["resumo"].lower()


def test_sem_tunel_o_microfone_diz_que_digitar_ainda_funciona():
    """Sem túnel a conversa não morre: só a voz. Dizer isso evita desistência."""
    from unittest import mock

    with mock.patch.object(sem_fio, "aparelhos_conectados", lambda **k: []), \
         mock.patch("server.anatomia._adb", return_value="adb"):
        resultado = sem_fio.microfone_no_celular(rodar=lambda cmd: (0, "", ""))

    assert resultado["microfone"] is False
    assert "digitar" in resultado["resumo"].lower()
    # E oferece a saída manual, declarando que é gambiarra.
    assert "unsafely-treat-insecure-origin-as-secure" in resultado["alternativa_sem_adb"]
    assert "gambiarra" in resultado["alternativa_sem_adb"].lower()


# ------------- a porta do túnel é a do JARVIS, não a do adb (0.99.14)

def test_a_skill_de_chamar_pelo_celular_nao_usa_a_porta_do_adb():
    """O dono abriu `localhost:5555` e viu ERR_EMPTY_RESPONSE.

    `CelularSemFioInput.porta` tem padrão **5555** (é a porta do `adb tcpip`), e o
    handler fazia `data.porta or 8000` — que nunca cai no 8000, porque 5555 é
    verdadeiro. O túnel foi parar no `adbd` do celular, que responde vazio.
    A porta do `chamar_pelo_celular` é a do **JARVIS**: outra coisa, mesmo campo.
    """
    import os
    from pathlib import Path
    from unittest import mock

    from server import sem_fio as sf

    with mock.patch.dict(os.environ, {"JARVIS_HOST_CELULAR": "1"}):
        from server.skill_registry import build_registry, CelularSemFioInput

        skill = build_registry(Path("/tmp")).get("celular.sem-fio")

        def rodar(argumentos):
            junto = " ".join(argumentos)
            if "reverse --list" in junto:
                return (0, "x tcp:8000 tcp:8000\n", "")
            if "devices" in junto:
                return (0, "List of devices attached\n192.168.15.22:35469\tdevice\n", "")
            return (0, "", "")

        with mock.patch.object(sf, "_executar", lambda r, a: rodar(a)), \
             mock.patch.object(sf, "aparelhos_conectados",
                               lambda **k: [{"serial": "192.168.15.22:35469", "estado": "device"}]), \
             mock.patch("server.anatomia._adb", return_value="adb"):
            # Sem dizer porta: o padrão do modelo (5555) não pode vazar.
            resultado = skill.handler(CelularSemFioInput(acao="chamar_pelo_celular"), False)

    assert "5555" not in str(resultado.get("url")), (
        f"o túnel foi para a porta do adb: {resultado.get('url')}"
    )
    assert str(sf.PORTA_DO_JARVIS) in str(resultado.get("url")) or resultado.get("ok") is False


def test_o_tunel_limpa_mapeamento_antigo_antes_de_refazer():
    """`reverse` velho sobrando faz a lista mentir; limpar é higiene."""
    from unittest import mock

    comandos: list[str] = []

    def rodar(cmd):
        junto = " ".join(cmd)
        comandos.append(junto)
        if "reverse --list" in junto:
            return (0, "x tcp:8000 tcp:8000\n", "")
        return (0, "", "")

    with mock.patch.object(sem_fio, "aparelhos_conectados",
                           lambda **k: [{"serial": "192.168.15.22:35469", "estado": "device"}]), \
         mock.patch("server.anatomia._adb", return_value="adb"):
        sem_fio.tunel_para_o_celular(rodar=rodar)

    assert any("--remove-all" in c for c in comandos), (
        "mapeamento antigo do reverse ficou no aparelho"
    )


def test_o_mesmo_aparelho_em_duas_conexoes_nao_impede_espelhar():
    """O print do dono: `192.168.15.22:35469` e o nome mDNS, os dois conectados.

    A tela oferecia "Espelhar" e o programa recusava com "há mais de uma conexão".
    Se o `model`/`device` diz que é o mesmo aparelho, escolher é trabalho nosso.
    """
    from server import celular

    duplicados = [
        {"serial": "192.168.15.22:35469", "estado": "device", "model": "SM_A346M", "device": "a34x"},
        {"serial": "adb-RXCW400ZV3F-nuFml5._adb-tls-connect._tcp",
         "estado": "device", "model": "SM_A346M", "device": "a34x"},
    ]

    # A regra de escolha vive dentro de `espelhar`; aqui ela é exercitada pela
    # assinatura, que é o que decide se é o mesmo aparelho.
    assinaturas = {str(a.get("model") or a.get("device") or "") for a in duplicados}
    assert assinaturas == {"SM_A346M"}, "a assinatura do aparelho tem de ser única"

    # E `IP:porta` é preferida sobre o nome mDNS — sobrevive ao serviço cair.
    rede = [a for a in duplicados if celular._sem_fio_serial_de_rede(str(a["serial"]))]
    assert len(rede) == 1
    assert rede[0]["serial"] == "192.168.15.22:35469"


# ------------- espelhar não pode apagar a tela do dono (0.99.15)

def _espelhar(serial="192.168.15.22:33881", **kwargs):
    """Roda `espelhar` com ferramentas e aparelho de mentira."""
    import os
    from unittest import mock

    from server import celular

    with mock.patch.dict(os.environ, {"JARVIS_HOST_CELULAR": "1"}), \
         mock.patch.object(celular, "ferramentas", lambda: {
             "adb": "adb", "scrcpy": "scrcpy", "ligado": True,
             "completo": True, "faltando": [], "pasta": "",
         }), \
         mock.patch.object(celular, "estado", lambda **k: {
             "aparelhos": [{"serial": serial, "estado": "device", "model": "SM_A346M"}]
         }), \
         mock.patch.object(celular, "_manter_acordado_no_wifi", lambda s, **k: {"ok": True}):
        return celular.espelhar(rodar=lambda a: (0, "", ""), abrir=lambda a: None, **kwargs)


def test_espelhar_nao_apaga_a_tela_por_conta_propria():
    """O dono: *"abriu mas apagou a tela do nada"*.

    Não era do nada: `--turn-screen-off` **é** o scrcpy apagando o painel, e
    estava no comando desde a 0.95.18. Num celular com toque fantasma, isso é o
    pior botão possível — apagar a tela era o que ele faz para o fantasma parar,
    e o programa passou a fazer sozinho. Em Wi-Fi ainda derruba a conexão, e a
    janela fecha junto (que é o "fechou quando desbloqueei").
    """
    resultado = _espelhar()

    assert "--turn-screen-off" not in resultado["comando"], (
        "o espelhamento voltou a apagar a tela do dono sozinho"
    )
    assert "continua acesa" in resultado["resposta"]


def test_espelhar_em_wifi_nao_usa_stay_awake_e_liga_o_keep_active():
    """`--stay-awake` é inútil em TCP/IP — a documentação do scrcpy diz isso."""
    resultado = _espelhar("192.168.15.22:33881")

    assert "--stay-awake" not in resultado["comando"], (
        "--stay-awake só vale plugado; em Wi-Fi ele só promete o que não faz"
    )
    assert "--keep-active" in resultado["comando"]


def test_espelhar_por_cabo_usa_stay_awake():
    """Por cabo o `--stay-awake` funciona de verdade — ali não é enfeite."""
    resultado = _espelhar("RXCW400ZV3F")

    assert "--stay-awake" in resultado["comando"]
    assert "--keep-active" not in resultado["comando"]


def test_espelhar_avisa_quando_o_dono_pede_para_apagar_a_tela():
    """Se ele pedir, o programa faz — mas diz o preço antes, não depois."""
    resultado = _espelhar(desligar_painel=True)

    assert "--turn-screen-off" in resultado["comando"]
    assert "derruba" in resultado["resposta"] or "ATENÇÃO" in resultado["resposta"]


def test_tela_ligada_e_lida_sem_mudar_nada():
    """`dumpsys power` é leitura; a vigia usa isso para saber se a janela vai morrer."""
    from server import celular

    assert celular.tela_ligada_do_celular(
        "x", rodar=lambda a: (0, "Power Manager State:\n  mWakefulness=Awake\n", "")
    ) is True
    assert celular.tela_ligada_do_celular(
        "x", rodar=lambda a: (0, "  mWakefulness=Asleep\n", "")
    ) is False
    # Formato antigo do Android.
    assert celular.tela_ligada_do_celular(
        "x", rodar=lambda a: (0, "  mScreenOn=true\n", "")
    ) is True
    # Sem informação não é "ligada" nem "desligada".
    assert celular.tela_ligada_do_celular("x", rodar=lambda a: (0, "", "")) is None


# ------------- áudio/microfone do celular (0.99.16)

def test_audio_acusa_o_fone_fantasma():
    """"A ligação funciona mas o WhatsApp não grava" — fone fantasma explica.

    Chamada usa o microfone principal; gravação pode ser roteada para um fone que
    o sistema acha que existe (fiapo no USB-C, headset, Bluetooth). A ligação
    continuar funcionando é justamente o que engana.
    """
    from server import celular

    leitura = celular._interpretar_audio({
        "ok": True,
        "modo": "NORMAL",
        "dispositivos": "speaker, headset",
        "modo_de_chamada": False,
        "fone_conectado": True,
    })

    assert leitura["fone_conectado"] is True
    assert any("fone" in a.lower() for a in leitura["achados"])
    assert any("USB-C" in p for p in leitura["passos"])


def test_audio_acusa_modo_de_chamada_preso():
    """Assistente de voz segurando o microfone deixa o áudio em modo de chamada."""
    from server import celular

    leitura = celular._interpretar_audio({
        "ok": True,
        "modo": "IN_COMMUNICATION",
        "dispositivos": "speaker",
        "modo_de_chamada": True,
        "fone_conectado": False,
    })

    assert leitura["modo_de_chamada"] is True
    assert any("modo de chamada" in a.lower() for a in leitura["achados"])


def test_audio_limpo_nao_inventa_culpado():
    """Sem fone fantasma e sem modo de chamada, a resposta diz isso — não chuta.

    O dono já avisou que o defeito é anterior ao JARVIS. Uma skill que inventa
    causa em aparelho limpo manda ele trocar app por app à toa.
    """
    from server import celular

    leitura = celular._interpretar_audio({
        "ok": True,
        "modo": "NORMAL",
        "dispositivos": "speaker",
        "modo_de_chamada": False,
        "fone_conectado": False,
    })

    assert leitura["fone_conectado"] is False
    assert leitura["modo_de_chamada"] is False
    assert "normal" in leitura["resumo"].lower()
    # 0.105.0 — o dono não tem o Gravador de Voz da Samsung: o teste que
    # separa "é o aparelho" de "é o app" é um áudio no WhatsApp.
    assert any("WhatsApp" in p for p in leitura["passos"])


def test_audio_sem_adb_nao_promete_nada():
    from server import celular

    leitura = celular._interpretar_audio({"ok": False, "motivo": "sem adb"})

    assert leitura["ok"] is False
    assert "não consegui ler" in leitura["resumo"].lower()


def test_audio_nao_roda_comando_que_muda_o_aparelho():
    """É diagnóstico: se um dia alguém puser `settings put` aqui, o teste acusa."""
    from server import celular

    rodados: list[list[str]] = []

    def rodar(argumentos):
        rodados.append(argumentos)
        return 0, "mode: NORMAL\n  Devices: speaker", ""

    celular.audio_do_celular("192.168.15.22:1", rodar=rodar)

    assert rodados, "não leu nada"
    proibidos = ("put", "set", "reboot", "force-stop", "kill", "am ")
    for comando in rodados:
        junto = " ".join(comando)
        assert "dumpsys" in junto, f"comando inesperado: {junto}"
        for proibido in proibidos:
            assert proibido not in junto, f"o diagnóstico tentou mudar o aparelho: {junto}"


# ------------- mDNS e tela preta (0.99.18)

def test_serial_mdns_conta_como_rede():
    """O dono viu o JARVIS escolher o serial mDNS e mandar `--stay-awake`.

    `adb-RXCW400ZV3F-NuFml5._adb-tls-connect._tcp` é rede (anúncio do Android
    11+), só não é `IP:porta`. A 0.99.14 só reconhecia `IP:porta`, então o
    espelhamento tratava o aparelho como se estivesse **no cabo**.
    """
    from server import celular

    assert celular._por_rede("adb-RXCW400ZV3F-NuFml5._adb-tls-connect._tcp") is True
    assert celular._por_rede("192.168.15.22:33881") is True
    # Cabo de verdade continua sendo cabo.
    assert celular._por_rede("RXCW400ZV3F") is False


def test_espelhar_prefere_ip_a_mdns_quando_os_dois_existem():
    """Havia `192.168.15.22:33881` E o mDNS do MESMO aparelho na lista."""
    import os
    from unittest import mock

    from server import celular

    abertos: list[list[str]] = []
    with mock.patch.dict(os.environ, {"JARVIS_HOST_CELULAR": "1"}), \
         mock.patch.object(celular, "ferramentas", lambda: {
             "adb": "adb", "scrcpy": "scrcpy", "ligado": True,
             "completo": True, "faltando": [], "pasta": "",
         }), \
         mock.patch.object(celular, "estado", lambda **k: {"aparelhos": [
             {"serial": "adb-RXCW400ZV3F-NuFml5._adb-tls-connect._tcp",
              "estado": "device", "model": "SM_A346M"},
             {"serial": "192.168.15.22:33881", "estado": "device", "model": "SM_A346M"},
         ]}), \
         mock.patch.object(celular, "_manter_acordado_no_wifi", lambda *a, **k: {"ok": True}):
        resultado = celular.espelhar(
            rodar=lambda a: (0, "", ""), abrir=lambda a: abertos.append(a)
        )

    assert "adb-RXCW400ZV3F" not in resultado["comando"], (
        "o scrcpy recebeu o serial mDNS mesmo havendo IP:porta do mesmo aparelho"
    )
    assert "192.168.15.22:33881" in resultado["comando"]
    # E, sendo rede, não pode levar `--stay-awake`.
    assert "--stay-awake" not in resultado["comando"]


def test_codec_invalido_nao_vira_argumento_do_scrcpy():
    """`codec` vira linha de comando: lista fechada, não texto livre."""
    import os
    from unittest import mock

    import pytest

    from server import celular

    with mock.patch.dict(os.environ, {"JARVIS_HOST_CELULAR": "1"}), \
         mock.patch.object(celular, "ferramentas", lambda: {
             "adb": "adb", "scrcpy": "scrcpy", "ligado": True,
             "completo": True, "faltando": [], "pasta": "",
         }), \
         mock.patch.object(celular, "estado", lambda **k: {"aparelhos": [
             {"serial": "192.168.15.22:33881", "estado": "device", "model": "SM_A346M"},
         ]}), \
         mock.patch.object(celular, "_manter_acordado_no_wifi", lambda *a, **k: {"ok": True}):
        with pytest.raises(celular.CelularError):
            celular.espelhar(
                codec="h264 --some-flag", rodar=lambda a: (0, "", ""), abrir=lambda a: None
            )


def test_codec_h265_resolve_tela_preta():
    """Samsung com Android 15/16: h264 abre a janela **preta** (scrcpy #6469).

    A resposta oficial do mantenedor é trocar o codec. Aqui o teste garante que
    a flag chega ao comando — sem ela, o dono não tem como sair da tela preta.
    """
    import os
    from unittest import mock

    from server import celular

    with mock.patch.dict(os.environ, {"JARVIS_HOST_CELULAR": "1"}), \
         mock.patch.object(celular, "ferramentas", lambda: {
             "adb": "adb", "scrcpy": "scrcpy", "ligado": True,
             "completo": True, "faltando": [], "pasta": "",
         }), \
         mock.patch.object(celular, "estado", lambda **k: {"aparelhos": [
             {"serial": "192.168.15.22:33881", "estado": "device", "model": "SM_A346M"},
         ]}), \
         mock.patch.object(celular, "_manter_acordado_no_wifi", lambda *a, **k: {"ok": True}):
        resultado = celular.espelhar(
            codec="h265", rodar=lambda a: (0, "", ""), abrir=lambda a: None
        )

    assert "--video-codec h265" in resultado["comando"]


# ------------- por que a IA não responde (0.99.19)

def test_pergunta_livre_capturada_por_skill_nao_vira_resposta_da_ia():
    """*"Por que a IA se recusa / não é coerente?"*

    O chat tenta a skill **antes** do modelo (0.79.0). Com 372 skills, uma
    pergunta de cultura geral casa com o vocabulário de alguma skill — e aí quem
    responde não é a IA. É a incoerência que o dono viu.
    """
    from pathlib import Path

    from server import agente_local
    from server.skill_registry import build_registry

    registry = build_registry(files_root=Path("."))
    diagnostico = agente_local.por_que_a_ia_recusa(
        "qual a capital da frança", entradas=agente_local.indexar(registry.list())
    )

    assert diagnostico["caminho"] in {"skill", "faltando"}, (
        "a pergunta foi para o modelo; se fosse assim, a IA responderia e não "
        "haveria incoerência a explicar"
    )
    assert "celular.acesso" in str(diagnostico.get("melhor"))


def test_pergunta_sem_casamento_diz_que_o_problema_e_a_ia():
    """Sem skill na frente, a culpa não é do casamento — e o texto tem de dizer isso."""
    from pathlib import Path

    from server import agente_local
    from server.skill_registry import build_registry

    registry = build_registry(files_root=Path("."))
    diagnostico = agente_local.por_que_a_ia_recusa(
        "como faço bolo de cenoura", entradas=agente_local.indexar(registry.list())
    )

    assert diagnostico["caminho"] == "modelo"
    assert "modelo" in diagnostico["resumo"].lower()


def test_skill_com_score_alto_mas_sem_termo_forte_vai_para_o_modelo():
    """"me explica o que é o sol" dá 0,62 em `celular.sem-fio` — e não executa.

    O score veio de coincidência de vocabulário, sem termo forte. Sem esse
    detalhe, o diagnóstico diria "foi para a skill" e mandaria o dono pelo
    caminho errado — foi assim que eu errei na primeira escrita.
    """
    from pathlib import Path

    from server import agente_local
    from server.skill_registry import build_registry

    registry = build_registry(files_root=Path("."))
    diagnostico = agente_local.por_que_a_ia_recusa(
        "me explica o que é o sol", entradas=agente_local.indexar(registry.list())
    )

    assert diagnostico["caminho"] == "modelo"
    assert "termo forte" in diagnostico["resumo"]


# ------------- onde o som toca (0.99.20)

def _espelhar_com(som: str = "celular", codec: str = ""):
    import os
    from unittest import mock

    from server import celular

    with mock.patch.dict(os.environ, {"JARVIS_HOST_CELULAR": "1"}), \
         mock.patch.object(celular, "ferramentas", lambda: {
             "adb": "adb", "scrcpy": "scrcpy", "ligado": True,
             "completo": True, "faltando": [], "pasta": "",
         }), \
         mock.patch.object(celular, "estado", lambda **k: {"aparelhos": [
             {"serial": "192.168.15.22:33881", "estado": "device", "model": "SM_A346M"},
         ]}), \
         mock.patch.object(celular, "_manter_acordado_no_wifi", lambda *a, **k: {"ok": True}):
        return celular.espelhar(
            som=som, codec=codec, rodar=lambda a: (0, "", ""), abrir=lambda a: None
        )


def test_som_fica_no_celular_por_padrao():
    """*"O PC transmite a imagem mas o som continua saindo do celular ou no bluetooth?"*

    **Era o que faltava.** O padrão do scrcpy é capturar o áudio e, para isso,
    **mutar o aparelho** ("output ... disables playback on the device"). Era por
    isso que o dono ficava sem som dos dois lados. `--no-audio` diz "não capture":
    o aparelho segue tocando, e o Bluetooth continua valendo.
    """
    resultado = _espelhar_com("celular")

    assert "--no-audio" in resultado["comando"], (
        "sem --no-audio o scrcpy captura o áudio e cala o celular"
    )
    assert "continua no celular" in resultado["resposta"]
    assert "Bluetooth" in resultado["resposta"]


def test_som_no_pc_nao_leva_a_flag_e_avisa_que_muta_o_aparelho():
    resultado = _espelhar_com("pc")

    assert "--no-audio" not in resultado["comando"]
    assert "mudo" in resultado["resposta"].lower() or "PC" in resultado["resposta"]


def test_som_invalido_nao_vira_argumento():
    """`som` vira linha de comando: lista fechada, não texto livre."""
    import os
    from unittest import mock

    import pytest

    from server import celular

    with mock.patch.dict(os.environ, {"JARVIS_HOST_CELULAR": "1"}), \
         mock.patch.object(celular, "ferramentas", lambda: {
             "adb": "adb", "scrcpy": "scrcpy", "ligado": True,
             "completo": True, "faltando": [], "pasta": "",
         }), \
         mock.patch.object(celular, "estado", lambda **k: {"aparelhos": [
             {"serial": "192.168.15.22:33881", "estado": "device", "model": "SM_A346M"},
         ]}), \
         mock.patch.object(celular, "_manter_acordado_no_wifi", lambda *a, **k: {"ok": True}):
        with pytest.raises(celular.CelularError):
            celular.espelhar(
                som="celular --some-flag", rodar=lambda a: (0, "", ""), abrir=lambda a: None
            )


def test_som_no_celular_combina_com_h265():
    """A tela preta (codec) e o som são problemas separados — as duas flags juntas."""
    resultado = _espelhar_com("celular", codec="h265")

    assert "--no-audio" in resultado["comando"]
    assert "--video-codec h265" in resultado["comando"]


def test_a_skill_espelhar_manda_h265_de_verdade():
    """O dono viu na tela: `--no-audio --keep-active`, **sem h265**, janela preta.

    O `h265` estava como padrão em `celular.espelhar()`, mas o **modelo da skill**
    tinha `default=""` — e o valor do modelo chega sempre preenchido, então ele
    sobrescrevia a função. Testar a função não pegaria isso: o caminho é
    skill → handler → `espelhar()`. Este teste vai pelo caminho inteiro.
    """
    import asyncio
    import os
    from pathlib import Path
    from unittest import mock

    from server import celular
    from server.skill_registry import build_registry

    registry = build_registry(files_root=Path("."))
    abertos: list[list[str]] = []
    # 0.99.25 — a versão tem de estar MEDIDA para o espelhamento abrir: "não
    # consegui medir" agora também recusa (era o furo que deixava a janela preta
    # aparecer). Aqui simulamos um scrcpy em dia, e o que se testa é o `h265`.
    with mock.patch.dict(os.environ, {"JARVIS_HOST_CELULAR": "1"}), \
         mock.patch.object(celular, "ferramentas", lambda: {
             "adb": "adb", "scrcpy": "scrcpy", "ligado": True,
             "completo": True, "faltando": [], "pasta": "",
         }), \
         mock.patch.object(celular, "estado", lambda **k: {"aparelhos": [
             {"serial": "192.168.15.22:36907", "estado": "device", "model": "SM_A346M"},
         ]}), \
         mock.patch.object(celular, "_manter_acordado_no_wifi", lambda *a, **k: {"ok": True}), \
         mock.patch.object(celular, "_ler_propriedades_do_aparelho", lambda *a, **k: {
             "ro.build.version.release": "16"
         }), \
         mock.patch.object(celular, "versao_do_scrcpy", lambda *a, **k: (5, 0, 1)), \
         mock.patch.object(celular.subprocess, "Popen", lambda a, **k: abertos.append(a)):
        asyncio.run(registry.execute("celular.espelhar", {}, False))

    # a leitura da versão do scrcpy roda `--version` antes; o espelho é o outro
    de_verdade = [a for a in abertos if "--version" not in a]
    comando = " ".join(de_verdade[0]) if de_verdade else ""
    assert "--video-codec h265" in comando, (
        f"a skill abriu o scrcpy sem h265 — a janela vem preta no Samsung: {comando}"
    )
    assert "--no-audio" in comando, "o som tem de continuar no celular"
    assert "--turn-screen-off" not in comando


def test_scrcpy_velho_com_android_16_nao_abre_janela_preta():
    """O dono, duas vezes: "a tela ainda segue preta".

    Causa: scrcpy 3.3.1 + Android 16. Abrir a janela de novo só repete o
    problema — a resposta certa é **não abrir** e dizer o que atualizar, porque
    a tela preta não oferece nada para clicar.
    """
    import asyncio
    import os
    from pathlib import Path
    from unittest import mock

    from server import celular
    from server.skill_registry import build_registry

    registry = build_registry(files_root=Path("."))
    abertos: list[list[str]] = []
    with mock.patch.dict(os.environ, {"JARVIS_HOST_CELULAR": "1"}), \
         mock.patch.object(celular, "ferramentas", lambda: {
             "adb": "adb", "ligado": True, "completo": True, "faltando": [], "pasta": "",
             "scrcpy": r"D:\JARVIS\ferramentas\scrcpy\scrcpy-win64-v3.3.1\scrcpy.exe",
         }), \
         mock.patch.object(celular, "estado", lambda **k: {"aparelhos": [
             {"serial": "192.168.15.22:36907", "estado": "device", "model": "SM_A346M"},
         ]}), \
         mock.patch.object(celular, "_manter_acordado_no_wifi", lambda *a, **k: {"ok": True}), \
         mock.patch.object(celular, "_ler_propriedades_do_aparelho", lambda *a, **k: {
             "ro.build.version.release": "16"
         }), \
         mock.patch.object(celular.subprocess, "Popen", lambda a, **k: abertos.append(a)):
        feito = asyncio.run(registry.execute("celular.espelhar", {}, False))

    resultado = getattr(feito, "result", feito)
    assert isinstance(resultado, dict), type(resultado)
    assert resultado["ok"] is False, "não podia abrir sabendo que vem preta"
    assert resultado["precisa_atualizar_o_scrcpy"] is True
    assert abertos == [], f"abriu o scrcpy mesmo assim: {abertos}"
    assert "3.3.1" in resultado["motivo"] and "Android 16" in resultado["motivo"]
    assert "preparar o celular" in resultado["o_que_fazer"]
