"""Depuração sem fio: as duas formas do `adb`, e onde cada uma para.

Contrato: **não adivinhar o aparelho**. O IP, a porta de pareamento e o código
com seis dígitos vêm da tela do celular — inventar qualquer um dos três significa
conectar no aparelho errado da casa.
"""
from __future__ import annotations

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
    from server import anatomia

    monkeypatch.setattr(anatomia, "_adb", lambda: "adb")
    monkeypatch.setattr(sem_fio, "aparelhos_conectados", lambda rodar=None: [])
    rodar = _rodar_falso({"connect": (0, "connected to 192.168.0.15:5555", "")})
    resposta = sem_fio.conectar(endereco="192.168.0.15", rodar=rodar)
    assert resposta["ok"] is True
    assert ["adb", "connect", "192.168.0.15:5555"] in rodar.chamadas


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
