"""0.103.1 — o microfone falhou no celular: o JARVIS lê o áudio do aparelho.

O dono tocou no botão de voz do celular, a escuta terminou sem texto e ele
ficou sem saber por quê (*"acho q o áudio no celular ainda nao está
funcionando"*). A tela mede o microfone e manda o que achou para cá; esta rota
lê o `dumpsys audio` do aparelho ligado ao `adb` — **só leitura**, o mesmo
diagnóstico da skill `celular.audio`.

O que estes testes seguram:

1. com aparelho ligado, a resposta traz o resumo e os passos da leitura;
2. sem aparelho (ou com o `adb` falhando), responde `lido: False` e **não
   inventa** diagnóstico;
3. causa que o aparelho não explica (navegador, contexto inseguro, permissão,
4. rede) não chama o `adb` à toa;
4. página de fora não dispara a rota (CSRF);
5. a leitura nunca escreve no aparelho: o único comando é `dumpsys audio`;
6. duas falhas em sequência não viram dois `adb shell`;
7. (0.103.2) a linha `Current:` de cada fluxo — a tabela de volumes do Android
   12+ — **não** é estado de conexão: o print do dono mostrou a 0.103.1 dizendo
   "há um fone ativo" para um celular sem fone;
8. (0.103.2) a resposta traz as linhas da prova (`linhas`), para o dono ver com
   os próprios olhos o que a leitura usou.
"""
from __future__ import annotations

from typing import Any

import pytest
from fastapi.testclient import TestClient

from server import app as app_mod
from server import celular
from server.skill_registry import build_registry

# O `dumpsys audio` do Android 12 para a frente, como sai de um aparelho de
# verdade (nomes e volumes trocados): o modo vem dentro de `mAudioModeOwner:` e
# os aparelhos ligados ficam em `Connected devices:`.
DUMPSYS_COM_FONE = """Audio Manager State:
  mUseFixedVolume=false
Stream volumes (device: index)
- STREAM_VOICE_CALL (aliased to: STREAM_MUSIC):
Muted: false
Min: 0
Max: 100
streamVolume:25
Current: 2 (speaker): 25, 80 (bt_a2dp): 50, 40000000 (default): 25
Devices: speaker(2)
Volume Group: voice_call
Ringer mode:
- mode (internal) = NORMAL
- mode (external) = NORMAL
Audio routes:
mMainType=0x8
mBluetoothName=SRS-XB12
Other state:
mAudioModeOwner: AudioModeInfo: mMode=MODE_NORMAL, mPid=0, mUid=0
mBluetoothHeadsetDevice: null
mScoAudioState: SCO_STATE_INACTIVE
mDeviceInventory:
Connected devices:
[DeviceInfo: type:0x80 (bt_a2dp) name:SRS-XB12 addr:00:00:00:00:00:00 codec: 0]
"""

DUMPSYS_EM_CHAMADA = """Audio Manager State:
Stream volumes (device: index)
- STREAM_VOICE_CALL:
Current: 2 (speaker): 5, 40000000 (default): 5
Devices: speaker
Ringer mode:
- mode (internal) = NORMAL
Other state:
mAudioModeOwner: AudioModeInfo: mMode=MODE_IN_COMMUNICATION, mPid=4321, mUid=10123
mBluetoothName=null
mScoAudioState: SCO_STATE_INACTIVE
Connected devices:
"""

DUMPSYS_COM_USB = """Audio Manager State:
- STREAM_MUSIC:
Current: 2 (speaker): 7, 4000000 (usb_headset): 9, 40000000 (default): 5
Devices: speaker
Other state:
mAudioModeOwner: AudioModeInfo: mMode=MODE_NORMAL, mPid=0, mUid=0
mBluetoothName=null
Connected devices:
[DeviceInfo: type:0x80001000 (usb_device) name:USB-Audio - USB 2.0 PC Camera addr:card=20;device=0; codec: 0]
"""

# Sem nenhum fone, mas com a lista do que o aparelho **suporta** — que não é
# estado de conexão e não pode virar "fone fantasma".
DUMPSYS_LIMPO_COM_DISPONIVEIS = """Audio Manager State:
- STREAM_MUSIC:
Current: 2 (speaker): 7, 40000000 (default): 5
Devices: speaker
Other state:
mAudioModeOwner: AudioModeInfo: mMode=MODE_NORMAL, mPid=0, mUid=0
mBluetoothName=null
mBluetoothHeadsetDevice: null
mScoAudioState: SCO_STATE_INACTIVE
Connected devices:
AudioPolicyManager:
- Available output devices:
Device 1: - tag name: Earpiece
- type: AUDIO_DEVICE_OUT_EARPIECE
Device 2: - tag name: Wired Headset
- type: AUDIO_DEVICE_OUT_WIRED_HEADSET
Device 3: - tag name: Bluetooth A2DP
- type: AUDIO_DEVICE_OUT_BLUETOOTH_A2DP
"""


@pytest.fixture()
def cliente(tmp_path):
    registry = build_registry(tmp_path / "files")
    aplicacao = app_mod.create_app(registry=registry, agente_root=tmp_path)
    with TestClient(aplicacao) as test_client:
        yield test_client


def _duble(leitura: dict[str, Any], chamadas: list[str] | None = None):
    def diagnostico(*_args: Any, **_kwargs: Any) -> dict[str, Any]:
        if chamadas is not None:
            chamadas.append("chamou")
        return leitura

    return diagnostico


def test_com_aparelho_ligado_a_resposta_traz_o_diagnostico(cliente: TestClient, monkeypatch):
    monkeypatch.setattr(
        celular,
        "diagnostico_de_audio_do_celular",
        _duble({
            "ok": True,
            "resumo": "O aparelho acha que há um fone/áudio externo ativo.",
            "passos": ["Tire o fone do conector."],
            "modo_de_chamada": False,
            "fone_conectado": True,
        }),
    )

    resposta = cliente.post(
        "/api/voz/falha",
        json={"codigo": "no-speech", "causa": "mudo", "nivel": 0.0, "pico": 0.0, "medido": True},
    )

    assert resposta.status_code == 200, resposta.text
    corpo = resposta.json()
    assert corpo["ok"] is True
    assert corpo["lido"] is True
    assert "fone" in corpo["resumo"]
    assert corpo["passos"] == ["Tire o fone do conector."]
    assert corpo["fone_conectado"] is True
    assert corpo["modo_de_chamada"] is False


def test_sem_aparelho_a_rota_nao_inventa_diagnostico(cliente: TestClient, monkeypatch):
    monkeypatch.setattr(
        celular,
        "diagnostico_de_audio_do_celular",
        _duble({"ok": False, "resumo": "Não consegui ler o áudio do aparelho.", "motivo": "sem adb"}),
    )

    corpo = cliente.post("/api/voz/falha", json={"codigo": "fim", "causa": "nao-ouvi"}).json()

    assert corpo["ok"] is True
    assert corpo["lido"] is False
    assert corpo["resumo"] == ""
    assert corpo["passos"] == []


def test_adb_que_estoura_nao_derruba_a_rota(cliente: TestClient, monkeypatch):
    def explode(*_args: Any, **_kwargs: Any) -> dict[str, Any]:
        raise RuntimeError("adb não encontrado")

    monkeypatch.setattr(celular, "diagnostico_de_audio_do_celular", explode)

    resposta = cliente.post("/api/voz/falha", json={"codigo": "audio-capture", "causa": "sem-audio"})

    assert resposta.status_code == 200
    assert resposta.json()["lido"] is False


@pytest.mark.parametrize("causa", ["sem-suporte", "inseguro", "sem-permissao", "sem-rede"])
def test_causa_que_o_aparelho_nao_explica_nao_chama_o_adb(cliente: TestClient, monkeypatch, causa: str):
    chamadas: list[str] = []
    monkeypatch.setattr(celular, "diagnostico_de_audio_do_celular", _duble({"ok": True, "resumo": "x"}, chamadas))

    corpo = cliente.post("/api/voz/falha", json={"codigo": "not-allowed", "causa": causa}).json()

    assert corpo["lido"] is False
    assert chamadas == []


def test_pagina_de_fora_nao_dispara_a_leitura(cliente: TestClient, monkeypatch):
    chamadas: list[str] = []
    monkeypatch.setattr(celular, "diagnostico_de_audio_do_celular", _duble({"ok": True, "resumo": "x"}, chamadas))

    resposta = cliente.post(
        "/api/voz/falha",
        json={"codigo": "fim", "causa": "mudo"},
        headers={"Origin": "https://fora.example"},
    )

    assert resposta.status_code == 403
    assert chamadas == []


def test_medida_fora_da_escala_e_recusada(cliente: TestClient):
    assert cliente.post("/api/voz/falha", json={"causa": "mudo", "pico": 5}).status_code == 422
    assert cliente.post("/api/voz/falha", json={"causa": "mudo", "nivel": -1}).status_code == 422
    assert cliente.post("/api/voz/falha", json={"causa": "m" * 200}).status_code == 422


def test_duas_falhas_em_sequencia_nao_viram_dois_adb_shell(cliente: TestClient, monkeypatch):
    chamadas: list[str] = []
    monkeypatch.setattr(
        celular,
        "diagnostico_de_audio_do_celular",
        _duble({"ok": True, "resumo": "O áudio está em modo de chamada.", "passos": []}, chamadas),
    )

    primeiro = cliente.post("/api/voz/falha", json={"causa": "mudo"}).json()
    segundo = cliente.post("/api/voz/falha", json={"causa": "mudo"}).json()

    assert primeiro["lido"] is True and segundo["lido"] is True
    assert segundo["resumo"] == primeiro["resumo"]
    assert chamadas == ["chamou"]


def test_o_diagnostico_le_so_o_dumpsys_audio():
    """A leitura do aparelho não pode escrever nada: o único comando é o `dumpsys`."""
    comandos: list[list[str]] = []

    def rodar(argumentos: list[str]) -> tuple[int, str, str]:
        comandos.append(list(argumentos))
        return (0, DUMPSYS_COM_FONE, "")

    leitura = celular.diagnostico_de_audio_do_celular("192.168.15.22:1", rodar=rodar)

    assert leitura["ok"] is True
    assert leitura["fone_conectado"] is True
    assert leitura["modo_de_chamada"] is False
    assert len(comandos) == 1
    assert comandos[0][-3:] == ["shell", "dumpsys", "audio"]
    proibidos = {"put", "am", "reboot", "install", "uninstall", "push", "pull", "rm", "setprop"}
    assert not (set(comandos[0]) & proibidos)


def test_o_diagnostico_acusa_o_modo_de_chamada_preso():
    """O `Ringer mode: NORMAL` não é o modo de áudio: o que vale é o `mMode=`."""
    def rodar(_argumentos: list[str]) -> tuple[int, str, str]:
        return (0, DUMPSYS_EM_CHAMADA, "")

    leitura = celular.diagnostico_de_audio_do_celular("SERIAL", rodar=rodar)

    assert leitura["ok"] is True
    assert leitura["modo_de_chamada"] is True
    assert leitura["fone_conectado"] is False
    assert "modo de chamada" in leitura["resumo"]


def test_o_formato_antigo_continua_valendo():
    """`mode:` e `Devices:` numa linha só, como a 0.99.16 esperava."""
    def rodar(_argumentos: list[str]) -> tuple[int, str, str]:
        return (0, "mode: NORMAL\n  Devices: speaker", "")

    leitura = celular.diagnostico_de_audio_do_celular("SERIAL", rodar=rodar)

    assert leitura["ok"] is True
    assert leitura["modo_de_chamada"] is False
    assert leitura["fone_conectado"] is False
    assert "normal" in leitura["resumo"].lower()


def test_usb_de_audio_conectado_conta_como_fone():
    def rodar(_argumentos: list[str]) -> tuple[int, str, str]:
        return (0, DUMPSYS_COM_USB, "")

    leitura = celular.diagnostico_de_audio_do_celular("SERIAL", rodar=rodar)

    assert leitura["fone_conectado"] is True
    assert "usb" in leitura["resumo"].lower()


def test_o_que_o_aparelho_suporta_nao_vira_fone_fantasma():
    def rodar(_argumentos: list[str]) -> tuple[int, str, str]:
        return (0, DUMPSYS_LIMPO_COM_DISPONIVEIS, "")

    leitura = celular.diagnostico_de_audio_do_celular("SERIAL", rodar=rodar)

    assert leitura["fone_conectado"] is False
    assert leitura["modo_de_chamada"] is False
    assert "normal" in leitura["resumo"].lower()


def test_sem_linha_de_modo_nao_diz_que_esta_normal():
    """A 0.99.16 dizia "está normal" com o modo vazio — falso alívio."""
    def rodar(_argumentos: list[str]) -> tuple[int, str, str]:
        return (0, "Audio Manager State:\n  mUseFixedVolume=false\n", "")

    leitura = celular.diagnostico_de_audio_do_celular("SERIAL", rodar=rodar)

    assert leitura["ok"] is True
    assert leitura["modo_lido"] is False
    assert "não consegui ler" in leitura["resumo"].lower()
    assert "o áudio está normal" not in leitura["resumo"].lower()


def test_sem_aparelho_autorizado_o_diagnostico_diz_que_nao_leu():
    def rodar(_argumentos: list[str]) -> tuple[int, str, str]:
        return (0, "List of devices attached\n", "")

    leitura = celular.diagnostico_de_audio_do_celular("", rodar=rodar)

    assert leitura["ok"] is False
    assert "Não consegui ler" in leitura["resumo"]


# ---------------------------------------------------------------------------
# 0.103.2 — `Current:` é a tabela de volumes, não o que está plugado.
# ---------------------------------------------------------------------------

# O `dumpsys audio` do Galaxy A34 do dono, como o print do relatório da 0.103.1
# mostrou: a linha `Current:` de cada fluxo traz **todos** os aparelhos para os
# quais o fluxo guarda volume (earpiece, speaker, bt_sco, bt_sco_hs, bt_a2dp,
# ble_headset, speaker(2), bt_a2dp_hp, bt_a2dp_spk, remote_submix, headset,
# headphone, usb_headset, ble_broadcast) — plugados ou não. Nenhum fone.
DUMPSYS_DO_DONO = """Audio Manager State:
  mUseFixedVolume=false
Stream volumes (device: index)
- STREAM_VOICE_CALL (aliased to: STREAM_MUSIC):
Muted: false
Min: 0
Max: 100
streamVolume:3
Current: 1 (earpiece): 5, 2 (speaker): 3, 7 (bt_sco): 5, 16 (bt_sco_hs): 5, 80 (bt_a2dp): 5, 87 (ble_headset): 5, 107 (speaker(2)): 3, 108 (bt_a2dp_hp): 5, 109 (bt_a2dp_spk): 5, 10000000 (remote_submix): 5, 4 (headset): 5, 8 (headphone): 5, 67108864 (usb_headset): 5, 1073741824 (ble_broadcast): 5, 40000000 (default): 3
Devices: speaker(2)
Volume Group: voice_call
- STREAM_MUSIC:
Current: 2 (speaker): 7, 4 (headset): 7, 8 (headphone): 7, 80 (bt_a2dp): 7, 40000000 (default): 5
Devices: speaker(2)
Volume Group: music
Other state:
mAudioModeOwner: AudioModeInfo: mMode=MODE_NORMAL, mPid=0, mUid=0
mBluetoothName=null
mBluetoothHeadsetDevice: null
mScoAudioState: SCO_STATE_INACTIVE
mDeviceInventory:
Connected devices:
"""

# A mesma tabela de volumes, agora com um fone **de verdade** no inventário.
DUMPSYS_COM_FONE_E_TABELA = DUMPSYS_DO_DONO.replace(
    "Connected devices:\n",
    "Connected devices:\n[DeviceInfo: type:0x8 (wired_headset) name:Headset addr: codec: 0]\n",
)


def test_a_tabela_de_volumes_nao_vira_fone():
    """O caso do print do dono: `Current:` cheio de fone, celular sem fone."""
    def rodar(_argumentos: list[str]) -> tuple[int, str, str]:
        return (0, DUMPSYS_DO_DONO, "")

    leitura = celular.diagnostico_de_audio_do_celular("SERIAL", rodar=rodar)

    assert leitura["ok"] is True
    assert leitura["fone_conectado"] is False
    assert leitura["modo_de_chamada"] is False
    assert leitura["modo_lido"] is True
    # A 0.103.1 dizia "o aparelho acha que há um fone/áudio externo ativo".
    assert "fone/áudio externo" not in leitura["resumo"].lower()
    assert "não há fone fantasma" in leitura["resumo"].lower()


def test_a_tabela_de_volumes_nao_esconde_o_fone_de_verdade():
    def rodar(_argumentos: list[str]) -> tuple[int, str, str]:
        return (0, DUMPSYS_COM_FONE_E_TABELA, "")

    leitura = celular.diagnostico_de_audio_do_celular("SERIAL", rodar=rodar)

    assert leitura["fone_conectado"] is True
    assert "fone" in leitura["resumo"].lower()


def test_o_aparelho_do_fluxo_continua_valendo():
    """`Devices: headset` é o aparelho do fluxo — e ele manda."""
    def rodar(_argumentos: list[str]) -> tuple[int, str, str]:
        return (0, DUMPSYS_DO_DONO.replace("Devices: speaker(2)", "Devices: headset(4)"), "")

    leitura = celular.diagnostico_de_audio_do_celular("SERIAL", rodar=rodar)

    assert leitura["fone_conectado"] is True


def test_linhas_de_audio_traz_a_prova_sem_a_tabela_de_volumes():
    linhas = celular.linhas_de_audio(DUMPSYS_DO_DONO)

    assert 1 <= len(linhas) <= 4
    assert all(not linha.startswith("Current:") for linha in linhas)
    assert any(linha.startswith("Devices:") for linha in linhas)
    assert any("mMode=" in linha for linha in linhas)
    assert all(len(linha) <= 110 for linha in linhas)


def test_linhas_de_audio_respeita_o_limite_e_nao_repete():
    linhas = celular.linhas_de_audio(DUMPSYS_DO_DONO, limite=2)

    assert len(linhas) == 2
    assert len(set(linhas)) == len(linhas)
    assert celular.linhas_de_audio("") == []


def test_o_diagnostico_devolve_as_linhas_da_leitura():
    def rodar(_argumentos: list[str]) -> tuple[int, str, str]:
        return (0, DUMPSYS_DO_DONO, "")

    leitura = celular.diagnostico_de_audio_do_celular("SERIAL", rodar=rodar)

    assert leitura["linhas"] == celular.linhas_de_audio(DUMPSYS_DO_DONO)
    assert leitura["linhas"]
    assert all(not linha.startswith("Current:") for linha in leitura["linhas"])


def test_a_rota_devolve_as_linhas_da_prova(cliente: TestClient, monkeypatch):
    monkeypatch.setattr(
        celular,
        "diagnostico_de_audio_do_celular",
        _duble({
            "ok": True,
            "resumo": "Do lado do sistema, o áudio está normal.",
            "passos": ["Grave 5 segundos no Gravador de Voz."],
            "linhas": ["Devices: speaker(2)", "mMode=MODE_NORMAL", "a", "b", "c"],
            "modo_de_chamada": False,
            "fone_conectado": False,
        }),
    )

    corpo = cliente.post(
        "/api/voz/falha",
        json={"codigo": "no-speech", "causa": "mudo", "nivel": 0.0, "pico": 0.01, "medido": True},
    ).json()

    assert corpo["lido"] is True
    assert corpo["linhas"] == ["Devices: speaker(2)", "mMode=MODE_NORMAL", "a", "b"]


def test_sem_leitura_a_rota_nao_inventa_linhas(cliente: TestClient, monkeypatch):
    monkeypatch.setattr(
        celular,
        "diagnostico_de_audio_do_celular",
        _duble({"ok": False, "resumo": "Não consegui ler o áudio do aparelho.", "motivo": "sem adb"}),
    )

    corpo = cliente.post("/api/voz/falha", json={"codigo": "fim", "causa": "nao-ouvi"}).json()

    assert corpo["lido"] is False
    assert corpo["linhas"] == []
