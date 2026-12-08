"""0.103.0 — o celular fora da mesma rede Wi-Fi.

O dono: *"conseguir manter a conexão mesmo sem estar na mesma rede"*.

O que este arquivo prende, e por quê:

1. **O túnel é do dono, o diagnóstico é do JARVIS.** Instalar o Tailscale
   precisa da conta dele e de permissão de administrador; a skill só diz se
   está instalado, se está conectado e qual é o próximo passo.

2. **O IP vem do túnel, a porta vem da tela do celular.** Pedir "IP e porta"
   seria pedir duas coisas quando uma basta: o IP do túnel sai do
   `tailscale status --json`.

3. **"connected to" não é estar conectado.** `conectar` só responde `ok`
   quando o `sem_fio.conectar` confirmou o aparelho como `device`.

4. **Nada aqui foi rodado no aparelho do dono.** Os dublês provam o caminho
   do código; a resposta leva `limites` justamente para não prometer o que
   só o teste no celular dele prova.
"""

from __future__ import annotations

import asyncio
import json
from pathlib import Path

import pytest

from server import fora_da_rede


class TailscaleFalso:
    """Dublê do executor: guarda o que foi pedido e devolve a saída combinada."""

    def __init__(self, saida: str = "", codigo: int = 0, erro: str = "", excecao: Exception | None = None):
        self.saida = saida
        self.codigo = codigo
        self.erro = erro
        self.excecao = excecao
        self.chamadas: list[list[str]] = []

    def __call__(self, argumentos: list[str]) -> tuple[int, str, str]:
        self.chamadas.append(list(argumentos))
        if self.excecao is not None:
            raise self.excecao
        return self.codigo, self.saida, self.erro


def _tunel(*, estado: str = "Running", pares: dict | None = None) -> str:
    return json.dumps(
        {
            "BackendState": estado,
            "Self": {
                "DNSName": "pc-do-dono.tail1234.ts.net.",
                "HostName": "PC-DO-DONO",
                "TailscaleIPs": ["100.101.102.104", "fd7a::1"],
            },
            "Peer": pares if pares is not None else {},
        }
    )


def _celular_online() -> dict:
    return {
        "HostName": "Galaxy-A34",
        "DNSName": "galaxy-a34.tail1234.ts.net.",
        "TailscaleIPs": ["100.101.102.103", "fd7a::2"],
        "Online": True,
        "OS": "android",
    }


def _notebook_offline() -> dict:
    return {
        "HostName": "NOTEBOOK",
        "TailscaleIPs": ["100.101.102.200"],
        "Online": False,
        "OS": "windows",
    }


def _com_celular() -> TailscaleFalso:
    return TailscaleFalso(_tunel(pares={"k1": _celular_online(), "k2": _notebook_offline()}))


# ---------------------------------------------------------------------------
# estado_do_tunel
# ---------------------------------------------------------------------------


def test_sem_tailscale_diz_que_nao_esta_instalado():
    estado = fora_da_rede.estado_do_tunel(rodar=TailscaleFalso(), caminho="")

    assert estado["instalado"] is False
    assert estado["conectado"] is False
    assert "não está instalado" in estado["motivo"]


def test_tailscale_conectado_lista_os_aparelhos_da_rede_do_tunel():
    executor = _com_celular()

    estado = fora_da_rede.estado_do_tunel(rodar=executor, caminho="tailscale.exe")

    assert executor.chamadas == [["tailscale.exe", "status", "--json"]]
    assert estado["instalado"] is True
    assert estado["conectado"] is True
    assert estado["ip_da_maquina"] == "100.101.102.104", "só o IPv4 serve para o adb"
    assert estado["nome"] == "pc-do-dono.tail1234.ts.net"
    assert estado["motivo"] == ""
    assert [a["nome"] for a in estado["aparelhos"]] == ["Galaxy-A34", "NOTEBOOK"], "online primeiro"
    assert estado["aparelhos"][0]["celular"] is True
    assert estado["aparelhos"][0]["ip"] == "100.101.102.103"
    assert estado["aparelhos"][1]["celular"] is False


def test_tailscale_instalado_mas_parado_nao_conta_como_conectado():
    estado = fora_da_rede.estado_do_tunel(rodar=TailscaleFalso(_tunel(estado="Stopped")), caminho="t")

    assert estado["instalado"] is True
    assert estado["conectado"] is False
    assert "Stopped" in estado["motivo"]


def test_tailscale_fora_do_ar_devolve_o_que_ele_respondeu():
    executor = TailscaleFalso(saida="", codigo=1, erro="failed to connect to local tailscaled")

    estado = fora_da_rede.estado_do_tunel(rodar=executor, caminho="t")

    assert estado["instalado"] is True
    assert estado["conectado"] is False
    assert "local tailscaled" in estado["motivo"]


def test_resposta_que_nao_e_json_nao_derruba_o_diagnostico():
    estado = fora_da_rede.estado_do_tunel(rodar=TailscaleFalso("Access denied"), caminho="t")

    assert estado["conectado"] is False
    assert "não é JSON" in estado["motivo"]


def test_excecao_do_executor_vira_motivo_e_nao_erro():
    estado = fora_da_rede.estado_do_tunel(rodar=TailscaleFalso(excecao=OSError("sem permissão")), caminho="t")

    assert estado["instalado"] is True
    assert estado["conectado"] is False
    assert "OSError" in estado["motivo"]


def test_json_com_forma_estranha_nao_derruba_o_diagnostico():
    estado = fora_da_rede.estado_do_tunel(rodar=TailscaleFalso("[1, 2, 3]"), caminho="t")

    assert estado["conectado"] is False
    assert "inesperado" in estado["motivo"]


# ---------------------------------------------------------------------------
# seriais_por_tunel
# ---------------------------------------------------------------------------


def test_serial_do_tunel_e_reconhecido_pela_faixa_100_64():
    seriais = ["100.101.102.103:39877", "192.168.15.22:38415", "adb-RXCW400ZV3F", "100.200.1.1:5555"]

    assert fora_da_rede.seriais_por_tunel(seriais) == ["100.101.102.103:39877"]


def test_lista_vazia_de_seriais_devolve_vazio():
    assert fora_da_rede.seriais_por_tunel([]) == []


# ---------------------------------------------------------------------------
# montar_passos
# ---------------------------------------------------------------------------


def _passos(tunel: dict, *, ligado: bool = False) -> str:
    return " ".join(fora_da_rede.montar_passos(tunel, ligado_por_tunel=ligado))


def test_sem_tunel_o_primeiro_passo_e_instalar_no_pc():
    passos = fora_da_rede.montar_passos(fora_da_rede.estado_do_tunel(caminho=""), ligado_por_tunel=False)

    assert "tailscale.com/download/windows" in passos[0]
    assert "permissão de administrador" in passos[0]
    assert "**Sim**" in passos[0], "o dono precisa saber onde clicar"
    assert any("Depuração sem fio" in p for p in passos)


def test_sem_tunel_o_passo_do_celular_tambem_aparece():
    """O dono instala nos dois em qualquer ordem: o passo do celular não espera o PC."""
    passos = fora_da_rede.montar_passos(fora_da_rede.estado_do_tunel(caminho=""), ligado_por_tunel=False)
    celular = next(p for p in passos if p.startswith("No celular: Play Store"))

    assert "OK/Permitir" in celular, "é ali que o Android pede a permissão de VPN"
    assert "uma vez" in celular
    assert "Sign in with Google" in celular and "mesma conta" in celular


def test_a_resposta_explica_como_deixar_o_tunel_sempre_ligado():
    resultado = fora_da_rede.diagnosticar(rodar=TailscaleFalso(), caminho="", seriais=[])
    permanente = " ".join(resultado["permanente"])

    assert "Run unattended" in permanente
    assert "Disable key expiry" in permanente
    assert "180 dias" in permanente
    assert "Sem restrições" in permanente
    assert "nunca entram em suspensão" in permanente
    assert "VPN sempre ativa" in permanente
    assert "Não ligue" in permanente and "Bloquear conexões sem VPN" in permanente


def test_a_resposta_diz_o_que_o_plano_gratuito_realmente_limita():
    """O dono viu "plano gratuito limitado a 1 hora" em algum lugar. Não existe."""
    resultado = fora_da_rede.diagnosticar(rodar=TailscaleFalso(), caminho="", seriais=[])
    plano = " ".join(resultado["sobre_o_plano"])

    assert "Free forever" in plano
    assert "Não existe limite de 1 hora" in plano
    assert "1.000 minutos" in plano and "efêmeros" in plano
    assert "Gmail" in plano, "domínio próprio cai em teste de 14 dias"


def test_conectar_tambem_explica_o_plano_e_a_permanencia(adb_falso):
    resultado = fora_da_rede.conectar(porta=39877, rodar=_com_celular(), caminho="t")

    assert resultado["ok"] is True
    assert resultado["permanente"] and resultado["sobre_o_plano"]


def test_tunel_conectado_sem_celular_pede_o_app_no_celular():
    tunel = fora_da_rede.estado_do_tunel(rodar=TailscaleFalso(_tunel()), caminho="t")

    passos = _passos(tunel)

    assert "Play Store" in passos
    assert "instale o Tailscale (tailscale.com)" not in passos


def test_celular_online_sem_adb_pede_so_a_porta():
    tunel = fora_da_rede.estado_do_tunel(rodar=_com_celular(), caminho="t")

    passos = _passos(tunel)

    assert "porta" in passos
    assert "Play Store" not in passos, "o celular já está no túnel: não pedir de novo"
    assert "conecta no celular fora da rede na porta" in passos


def test_celular_no_tunel_mas_desconectado_pede_abrir_o_app():
    pares = {"k1": {**_celular_online(), "Online": False}}
    tunel = fora_da_rede.estado_do_tunel(rodar=TailscaleFalso(_tunel(pares=pares)), caminho="t")

    passos = _passos(tunel)

    assert "desconectado" in passos
    assert "Galaxy-A34" in passos


def test_ja_ligado_pelo_tunel_nao_pede_porta_nem_instalacao():
    tunel = fora_da_rede.estado_do_tunel(rodar=_com_celular(), caminho="t")

    assert fora_da_rede.montar_passos(tunel, ligado_por_tunel=True) == []


# ---------------------------------------------------------------------------
# diagnosticar
# ---------------------------------------------------------------------------


def test_diagnostico_sem_tunel_explica_o_que_falta_e_nao_promete():
    resultado = fora_da_rede.diagnosticar(rodar=TailscaleFalso(), caminho="", seriais=[])

    assert resultado["ok"] is False
    assert "não está instalado" in resultado["resumo"]
    assert resultado["passos"], "sem túnel, há o que fazer"
    assert resultado["limites"], "o que não foi testado vai junto na resposta"
    assert any("não foi rodado no seu aparelho" in limite for limite in resultado["limites"])


def test_diagnostico_com_celular_online_diz_o_ip_e_pede_a_porta():
    resultado = fora_da_rede.diagnosticar(rodar=_com_celular(), caminho="t", seriais=[])

    assert resultado["ok"] is True
    assert "100.101.102.103" in resultado["resumo"]
    assert "porta" in resultado["resumo"]
    assert resultado["ligado_por_tunel"] is False


def test_diagnostico_reconhece_o_celular_ja_conectado_pelo_tunel():
    resultado = fora_da_rede.diagnosticar(
        rodar=_com_celular(), caminho="t", seriais=["100.101.102.103:39877", "192.168.15.22:38415"]
    )

    assert resultado["ligado_por_tunel"] is True
    assert resultado["seriais_por_tunel"] == ["100.101.102.103:39877"]
    assert resultado["passos"] == []
    assert "já está conectado pelo túnel" in resultado["resumo"]


# ---------------------------------------------------------------------------
# conectar
# ---------------------------------------------------------------------------


@pytest.fixture
def adb_falso(monkeypatch):
    """Dublê do `sem_fio.conectar`: guarda o endereço e devolve o combinado."""
    chamadas: list[str] = []
    resposta = {"ok": True, "serial": "100.101.102.103:39877", "estado": "device"}

    def falso(*, endereco: str, rodar=None):  # noqa: ARG001
        chamadas.append(endereco)
        return dict(resposta)

    monkeypatch.setattr(fora_da_rede.sem_fio, "conectar", falso)
    return chamadas, resposta


def test_conectar_usa_o_ip_do_tunel_e_a_porta_que_o_dono_leu(adb_falso):
    chamadas, _ = adb_falso

    resultado = fora_da_rede.conectar(porta=39877, rodar=_com_celular(), caminho="t")

    assert chamadas == ["100.101.102.103:39877"]
    assert resultado["ok"] is True
    assert resultado["serial"] == "100.101.102.103:39877"
    assert resultado["aparelho"] == "Galaxy-A34"
    assert "Conectado pelo túnel" in resultado["resumo"]
    assert resultado["limites"]


def test_conectar_sem_porta_recusa_sem_chamar_o_adb(adb_falso):
    chamadas, _ = adb_falso

    resultado = fora_da_rede.conectar(porta=0, rodar=_com_celular(), caminho="t")

    assert resultado["ok"] is False
    assert "porta" in resultado["motivo"]
    assert chamadas == []


@pytest.mark.parametrize("porta", [0, -1, 70000, "abc"])
def test_conectar_com_porta_invalida_recusa(porta, adb_falso):
    chamadas, _ = adb_falso

    resultado = fora_da_rede.conectar(porta=porta, rodar=_com_celular(), caminho="t")

    assert resultado["ok"] is False
    assert chamadas == []


def test_conectar_sem_tunel_conectado_recusa_e_da_os_passos(adb_falso):
    chamadas, _ = adb_falso

    resultado = fora_da_rede.conectar(porta=39877, rodar=TailscaleFalso(), caminho="")

    assert resultado["ok"] is False
    assert resultado["passos"], "sem túnel, a resposta tem de dizer como criar"
    assert chamadas == []


def test_conectar_com_dois_celulares_pede_o_nome(adb_falso):
    chamadas, _ = adb_falso
    outro = {**_celular_online(), "HostName": "Moto-G", "TailscaleIPs": ["100.101.102.150"]}
    executor = TailscaleFalso(_tunel(pares={"k1": _celular_online(), "k3": outro}))

    sem_nome = fora_da_rede.conectar(porta=39877, rodar=executor, caminho="t")
    com_nome = fora_da_rede.conectar(porta=39877, nome="moto-g", rodar=executor, caminho="t")

    assert sem_nome["ok"] is False
    assert "Galaxy-A34" in sem_nome["motivo"] and "Moto-G" in sem_nome["motivo"]
    assert com_nome["ok"] is True
    assert chamadas == ["100.101.102.150:39877"]


def test_conectar_com_nome_que_nao_existe_lista_os_aparelhos(adb_falso):
    chamadas, _ = adb_falso

    resultado = fora_da_rede.conectar(porta=39877, nome="iPhone", rodar=_com_celular(), caminho="t")

    assert resultado["ok"] is False
    assert "Galaxy-A34" in resultado["motivo"]
    assert chamadas == []


def test_conectar_com_ip_fora_do_tunel_recusa(adb_falso):
    chamadas, _ = adb_falso

    resultado = fora_da_rede.conectar(porta=39877, ip="192.168.15.22", rodar=_com_celular(), caminho="t")

    assert resultado["ok"] is False
    assert "não está na rede do túnel" in resultado["motivo"]
    assert chamadas == []


def test_conectar_com_celular_desconectado_do_tunel_recusa(adb_falso):
    chamadas, _ = adb_falso
    pares = {"k1": {**_celular_online(), "Online": False}}
    executor = TailscaleFalso(_tunel(pares=pares))

    resultado = fora_da_rede.conectar(porta=39877, rodar=executor, caminho="t")

    assert resultado["ok"] is False
    assert "desconectado" in resultado["motivo"]
    assert chamadas == []


def test_conectar_sem_celular_no_tunel_pede_o_app(adb_falso):
    chamadas, _ = adb_falso

    resultado = fora_da_rede.conectar(porta=39877, rodar=TailscaleFalso(_tunel()), caminho="t")

    assert resultado["ok"] is False
    assert "Nenhum celular" in resultado["motivo"]
    assert chamadas == []


def test_quando_o_adb_recusa_a_resposta_traz_a_dica_e_nao_diz_conectado(adb_falso):
    chamadas, resposta = adb_falso
    resposta.update({"ok": False, "motivo": "failed to connect to 100.101.102.103:39877"})

    resultado = fora_da_rede.conectar(porta=39877, rodar=_com_celular(), caminho="t")

    assert chamadas == ["100.101.102.103:39877"]
    assert resultado["ok"] is False
    assert "failed to connect" in resultado["motivo"]
    assert "autorizar este PC" in resultado["dica"]
    assert "resumo" not in resultado


# ---------------------------------------------------------------------------
# a skill
# ---------------------------------------------------------------------------


def test_a_skill_existe_e_so_a_conexao_pede_confirmacao():
    from server import skill_registry

    registro = skill_registry.build_registry(Path(__file__).resolve().parents[2])
    skill = next(item for item in registro.list() if item["id"] == "celular.fora-da-rede")

    assert skill["acoesQueConfirmam"] == ["conectar"]
    assert skill["dryRunSupported"] is True
    assert "fora da rede" in skill["keywords"]
    assert "não foi rodado no aparelho do dono" in skill["description"]


def test_a_skill_em_dry_run_nao_chama_o_adb(monkeypatch):
    from server import skill_registry

    def nao_chamar(*_a, **_k):  # pragma: no cover - só prova que não foi chamado
        raise AssertionError("o dry-run não pode chamar o adb")

    monkeypatch.setattr(fora_da_rede.sem_fio, "conectar", nao_chamar)
    registro = skill_registry.build_registry(Path(__file__).resolve().parents[2])

    resultado = asyncio.run(registro.execute("celular.fora-da-rede", {"acao": "conectar", "porta": 39877}, dry_run=True))

    assert resultado["simulacao"] is True
    assert resultado["conectaria"] == "adb connect <IP do túnel>:39877"


def test_a_skill_diagnostica_lendo_o_tunel_e_o_adb(monkeypatch):
    from server import skill_registry

    monkeypatch.setattr(skill_registry.sem_fio_mod, "aparelhos_conectados", lambda **_k: [{"serial": "100.101.102.103:39877"}])
    monkeypatch.setattr(fora_da_rede, "_caminho_do_tunel", lambda: "tailscale.exe")
    monkeypatch.setattr(skill_registry.celular, "_rodar", lambda argumentos, timeout=20: (0, _tunel(pares={"k1": _celular_online()}), ""))
    registro = skill_registry.build_registry(Path(__file__).resolve().parents[2])

    resultado = asyncio.run(registro.execute("celular.fora-da-rede", {}, dry_run=False))

    assert resultado["ligado_por_tunel"] is True
    assert resultado["passos"] == []
    assert resultado["limites"]


# ---------------------------------------------------------------------------
# o roteamento: a skill tem de ser achada pelo que o dono diz — e não pode
# roubar o que é de `celular.sem-fio`
# ---------------------------------------------------------------------------


@pytest.fixture(scope="module")
def entradas_do_agente():
    from server import skill_registry
    from server.agente_local import indexar

    return indexar(skill_registry.build_registry(Path(__file__).resolve().parents[2]).list())


@pytest.mark.parametrize("frase", [
    "celular fora da rede",
    "conecta no celular fora da rede na porta 39877",
    "o celular ta no 4g",
    "como fica o celular fora da mesma rede",
    "o celular esta longe do pc",
])
def test_o_pedido_do_dono_chega_na_skill(frase, entradas_do_agente):
    from server.agente_local import pesquisar

    assert pesquisar(frase, entradas_do_agente)[0]["entrada"].skill_id == "celular.fora-da-rede"


@pytest.mark.parametrize("frase", [
    "conecta o celular no wifi",
    'celular.sem-fio acao: "conectar"',
    "liga o sem fio",
    "descobre o celular na rede?",
    "desconecta o celular do wifi",
])
def test_a_skill_nao_rouba_o_pedido_de_sem_fio(frase, entradas_do_agente):
    """Com "conecta" e "sem" nas palavras-chave, as duas empatavam em 1.00 e a
    vez era do id — `celular.fora-da-rede` vem antes de `celular.sem-fio`."""
    from server.agente_local import pesquisar

    assert pesquisar(frase, entradas_do_agente)[0]["entrada"].skill_id == "celular.sem-fio"


def test_a_mensagem_do_chat_traz_os_passos_e_o_plano():
    """O formatador genérico ignora lista e dicionário: sem `mensagem`, o dono
    perguntava "celular fora da rede" e recebia só `ok: não`."""
    from server.agente_local import formatar_resultado

    resultado = fora_da_rede.diagnosticar(rodar=TailscaleFalso(), caminho="", seriais=[])
    texto = formatar_resultado(resultado)

    assert "tailscale.com/download/windows" in texto
    assert "Play Store" in texto
    assert "Run unattended" in texto
    assert "Free forever" in texto
    assert "Não existe limite de 1 hora" in texto
    assert "não foi rodado no seu aparelho" in texto
    assert "ok:" not in texto, "a resposta é o texto, não a lista de campos"


def test_o_chat_mostra_os_passos_quando_o_dono_pergunta(tmp_path, monkeypatch):
    """De ponta a ponta: a frase do dono → a skill → o texto que aparece na tela."""
    from server import skill_registry
    from server.agente_local import atender

    monkeypatch.setattr(skill_registry.sem_fio_mod, "aparelhos_conectados", lambda **_k: [])
    monkeypatch.setattr(skill_registry.celular, "_rodar", lambda argumentos, timeout=20: (1, "", "nao instalado"))
    monkeypatch.setattr(fora_da_rede, "_caminho_do_tunel", lambda: "")
    registro = skill_registry.build_registry(Path(__file__).resolve().parents[2])

    resposta = asyncio.run(
        atender("celular fora da rede", registry=registro, raiz=tmp_path, consultar_web=False, criar=False)
    )
    texto = resposta["resposta"]

    assert resposta["acao"] == "executado", resposta
    assert (resposta.get("skill") or {}).get("id") == "celular.fora-da-rede"
    assert "tailscale.com/download/windows" in texto
    assert "**Sim**" in texto
    assert "Free forever" in texto


def test_conectar_pelo_chat_ainda_pede_o_sim(tmp_path, monkeypatch):
    """A regra nova só libera o que lê: `conectar` roda `adb connect` e continua
    esperando o "sim, pode"."""
    from server import skill_registry
    from server.agente_local import atender

    monkeypatch.setattr(skill_registry.sem_fio_mod, "aparelhos_conectados", lambda **_k: [])
    monkeypatch.setattr(skill_registry.celular, "_rodar", lambda argumentos, timeout=20: (1, "", "nao instalado"))
    monkeypatch.setattr(fora_da_rede, "_caminho_do_tunel", lambda: "")
    registro = skill_registry.build_registry(Path(__file__).resolve().parents[2])

    resposta = asyncio.run(
        atender(
            "conecta no celular fora da rede na porta 41234",
            registry=registro, raiz=tmp_path, consultar_web=False, criar=False,
        )
    )

    assert resposta["acao"] == "confirmar", resposta
    assert resposta["parametros"] == {"acao": "conectar", "porta": 41234}
    assert "sim, pode" in resposta["resposta"]
