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

from pathlib import Path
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


def test_o_teste_do_modo_chamada_le_o_modo_na_hora(cliente: TestClient, monkeypatch):
    """0.105.0 — a leitura do modo chamada é nova e não mexe no cache das outras.

    O cache de 15 s traria o modo de **antes** do teste; e o teste que vem
    depois leria o modo do teste anterior.
    """
    focos: list[str] = []

    def diagnostico(*_args: Any, **kwargs: Any) -> dict[str, Any]:
        focos.append(str(kwargs.get("foco") or ""))
        return {
            "ok": True,
            "resumo": "O áudio está em **modo de chamada**.",
            "passos": [],
            "modo_de_chamada": True,
            "fone_conectado": False,
        }

    monkeypatch.setattr(celular, "diagnostico_de_audio_do_celular", diagnostico)

    primeiro = cliente.post("/api/voz/falha", json={"causa": "mudo"}).json()
    chamada = cliente.post("/api/voz/falha", json={"causa": "chamada-de-teste"}).json()
    segunda = cliente.post("/api/voz/falha", json={"causa": "chamada-de-teste"}).json()
    depois = cliente.post("/api/voz/falha", json={"causa": "mudo"}).json()

    assert focos == ["microfone", "chamada", "chamada"]
    assert chamada["lido"] is True and chamada["modo_de_chamada"] is True
    assert segunda["lido"] is True
    assert primeiro["lido"] is True and depois["lido"] is True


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


def test_o_diagnostico_le_so_o_dumpsys():
    """A leitura do aparelho não pode escrever nada: só há `dumpsys`.

    0.105.0 — a leitura passou a ter dois `dumpsys` (o de áudio e o da
    privacidade dos sensores, que diz se o "Acesso ao microfone" do painel
    rápido está desligado). Continua sendo só leitura.
    """
    comandos: list[list[str]] = []

    def rodar(argumentos: list[str]) -> tuple[int, str, str]:
        comandos.append(list(argumentos))
        return (0, DUMPSYS_COM_FONE, "")

    leitura = celular.diagnostico_de_audio_do_celular("192.168.15.22:1", rodar=rodar)

    assert leitura["ok"] is True
    assert leitura["fone_conectado"] is True
    assert leitura["modo_de_chamada"] is False
    assert len(comandos) == 2
    assert comandos[0][-3:] == ["shell", "dumpsys", "audio"]
    assert comandos[1][-3:] == ["shell", "dumpsys", "sensor_privacy"]
    proibidos = {"put", "am", "reboot", "install", "uninstall", "push", "pull", "rm", "setprop"}
    for comando in comandos:
        assert not (set(comando) & proibidos)
        assert comando[-2] == "dumpsys"


def test_o_diagnostico_acusa_o_modo_de_chamada_preso():
    """O `Ringer mode: NORMAL` não é o modo de áudio: o que vale é o `mMode=`."""
    def rodar(_argumentos: list[str]) -> tuple[int, str, str]:
        return (0, DUMPSYS_EM_CHAMADA, "")

    leitura = celular.diagnostico_de_audio_do_celular("SERIAL", rodar=rodar)

    assert leitura["ok"] is True
    assert leitura["modo_de_chamada"] is True
    assert leitura["fone_conectado"] is False
    assert "modo de chamada" in leitura["resumo"]


def test_o_foco_da_chamada_le_o_modo_do_audio():
    """0.105.0 — o teste do modo chamada pergunta pelo modo, não pelo microfone."""
    def rodar(_argumentos: list[str]) -> tuple[int, str, str]:
        return (0, DUMPSYS_EM_CHAMADA, "")

    leitura = celular.diagnostico_de_audio_do_celular("SERIAL", rodar=rodar, foco="chamada")

    assert leitura["ok"] is True
    assert leitura["modo_de_chamada"] is True
    assert "modo de chamada" in leitura["resumo"]
    assert isinstance(leitura["linhas"], list)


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
    # 0.105.0 — o fone com microfone é a saída no aparelho cujo áudio só
    # funciona em chamada: o relatório não pode mandar tirar um fone que o
    # dono colocou de propósito.
    assert any("não** colocou fone" in passo for passo in leitura["passos"])
    assert any("de propósito" in passo for passo in leitura["passos"])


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
    leitura = celular.diagnostico_de_audio_do_celular(
        "SERIAL", rodar=_rodar_por_comando(DUMPSYS_DO_DONO)
    )

    assert leitura["linhas"] == celular.linhas_de_audio(DUMPSYS_DO_DONO)
    assert leitura["linhas"]
    assert all(not linha.startswith("Current:") for linha in leitura["linhas"])


def test_as_linhas_do_audio_trazem_o_modo_e_o_mudo_do_microfone():
    """0.105.0 — a prova do que a conclusão diz: o modo e o microfone mudo."""
    despejo = DUMPSYS_DO_DONO.replace(
        "mBluetoothName=null\n",
        "mBluetoothName=null\nmic mute FromSwitch=false FromRestrictions=false FromApi=false from system=false\n",
    )
    linhas = celular.linhas_de_audio(despejo)

    assert "mMode=MODE_NORMAL" in linhas[0]
    assert linhas[1].startswith("mic mute") and "from system=false" in linhas[1]
    assert any(linha.startswith("Devices:") for linha in linhas)
    assert len(linhas) <= 4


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


# ---------------------------------------------------------------------------
# 0.105.0 — a voz do JARVIS no celular: o volume de mídia (por onde a fala
# sai), o modo de toque, o microfone mudo no sistema e o "Acesso ao microfone"
# do painel rápido (que faz todo app receber silêncio, sem erro nenhum).
# ---------------------------------------------------------------------------

# O `dumpsys audio` do Android 14, com os blocos de volume como o aparelho
# imprime (três espaços de recuo) e a linha `mic mute`.
DUMPSYS_COM_VOLUME = """Audio Manager State:
  mUseFixedVolume=false
Stream volumes (device: index)
- STREAM_VOICE_CALL (aliased to: STREAM_MUSIC):
   Muted: false
   Min: 0
   Max: 100
   streamVolume:3
   Current: 1 (earpiece): 5, 2 (speaker): 3, 40000000 (default): 3
   Devices: speaker(2)
   Volume Group: voice_call
- STREAM_MUSIC:
   Muted: false
   Min: 0
   Max: 15
   streamVolume:7
   Current: 2 (speaker): 7, 4 (headset): 7, 80 (bt_a2dp): 7, 40000000 (default): 5
   Devices: speaker(2)
   Volume Group: music

- mute affected streams = 0x6f
Ringer mode:
- mode (internal) = NORMAL
- mode (external) = NORMAL
- zen mode:ZEN_MODE_OFF
Other state:
  mic mute FromSwitch=false FromRestrictions=false FromApi=false from system=false
  mAudioModeOwner: AudioModeInfo: mMode=MODE_NORMAL, mPid=0, mUid=0
mBluetoothName=null
mBluetoothHeadsetDevice: null
mScoAudioState: SCO_STATE_INACTIVE
mDeviceInventory:
Connected devices:
"""

# O `dumpsys sensor_privacy` do Android 14: `sensor=1` é o microfone, `2` a
# câmera; `toggle_type=1` é o botão do painel rápido, `2` a chave física;
# `state_type=1` é a privacidade **ligada** (microfone bloqueado), `2` liberada.
PRIVACIDADE_COM_MICROFONE_BLOQUEADO = """SENSOR PRIVACY MANAGER STATE (dumpsys sensor_privacy)
{
  storage_implementation=com.android.server.sensorprivacy.SensorPrivacyStateControllerImpl
  users={
    user_id=0
    sensors={
      sensor=1
      toggles=[
        {
          toggle_type=1
          state_type=1
          last_change=1700000000000
        }
        {
          toggle_type=2
          state_type=2
          last_change=1700000000000
        }
      ]
    }
    sensors={
      sensor=2
      toggles={
        toggle_type=1
        state_type=2
        last_change=1700000000000
      }
    }
  }
}
"""

PRIVACIDADE_COM_MICROFONE_LIBERADO = PRIVACIDADE_COM_MICROFONE_BLOQUEADO.replace(
    "toggle_type=1\n          state_type=1",
    "toggle_type=1\n          state_type=2",
)


def _rodar_por_comando(audio: str, privacidade: str = "", codigo: int = 0):
    """Um `adb` de mentira: `dumpsys audio` e `dumpsys sensor_privacy`."""
    def rodar(argumentos: list[str]) -> tuple[int, str, str]:
        if argumentos[-1] == "audio":
            return (0, audio, "")
        if argumentos[-1] == "sensor_privacy":
            return (codigo, privacidade, "")
        return (0, "", "")

    return rodar


def test_volume_da_midia_usa_o_aparelho_do_fluxo():
    """`Current:` traz todos os aparelhos; o que vale é o do `Devices:`."""
    midia = celular._volume_da_midia(DUMPSYS_COM_VOLUME)

    assert midia["muda"] is False
    assert midia["volume"] == 7
    assert midia["max"] == 15


def test_volume_zero_de_um_fone_que_nao_esta_ligado_nao_e_o_volume_atual():
    """O `0` do `bt_a2dp` na tabela não pode virar "mídia em zero"."""
    texto = DUMPSYS_COM_VOLUME.replace("80 (bt_a2dp): 7", "80 (bt_a2dp): 0")

    assert celular._volume_da_midia(texto)["volume"] == 7


def test_midia_muda_ou_em_zero_e_acusada():
    """A voz do JARVIS sai pelo volume de mídia: mudo ou zero é o motivo."""
    leitura = celular.diagnostico_de_audio_do_celular(
        "SERIAL", rodar=_rodar_por_comando(DUMPSYS_COM_VOLUME.replace("   Muted: false\n   Min: 0\n   Max: 15", "   Muted: true\n   Min: 0\n   Max: 15"))
    )

    assert leitura["ok"] is True
    assert leitura["midia_muda"] is True
    assert "volume de mídia" in leitura["resumo"].lower()
    assert any("Multimídia" in passo for passo in leitura["passos"])

    em_zero = celular.diagnostico_de_audio_do_celular(
        "SERIAL", rodar=_rodar_por_comando(DUMPSYS_COM_VOLUME.replace("2 (speaker): 7", "2 (speaker): 0"))
    )
    assert em_zero["midia_volume"] == 0
    assert "volume de mídia" in em_zero["resumo"].lower()


def test_midia_em_volume_normal_nao_e_acusada():
    leitura = celular.diagnostico_de_audio_do_celular(
        "SERIAL", rodar=_rodar_por_comando(DUMPSYS_COM_VOLUME)
    )

    assert leitura["midia_volume"] == 7
    assert "volume de mídia" not in leitura["resumo"].lower()


def test_sem_bloco_de_midia_a_leitura_nao_diz_que_esta_mudo():
    assert celular._volume_da_midia("Audio Manager State:\n  mUseFixedVolume=false\n") == {
        "muda": None,
        "volume": None,
        "max": None,
    }


def test_modo_silencioso_entra_nos_passos():
    leitura = celular.diagnostico_de_audio_do_celular(
        "SERIAL", rodar=_rodar_por_comando(DUMPSYS_COM_VOLUME.replace("= NORMAL", "= SILENT"))
    )

    assert leitura["ok"] is True
    assert any("silencioso" in passo.lower() for passo in leitura["passos"])


def test_microfone_mudo_no_sistema_e_acusado():
    leitura = celular.diagnostico_de_audio_do_celular(
        "SERIAL", rodar=_rodar_por_comando(DUMPSYS_COM_VOLUME.replace("from system=false", "from system=true"))
    )

    assert leitura["microfone_mudo"] is True
    assert "mudo no sistema" in leitura["resumo"].lower()


def test_acesso_ao_microfone_desligado_e_acusado():
    """O botão do painel rápido: todo app recebe silêncio, sem erro nenhum."""
    leitura = celular.diagnostico_de_audio_do_celular(
        "SERIAL",
        rodar=_rodar_por_comando(DUMPSYS_COM_VOLUME, PRIVACIDADE_COM_MICROFONE_BLOQUEADO),
    )

    assert leitura["ok"] is True
    assert leitura["microfone_bloqueado"] is True
    assert "acesso ao microfone está desligado" in leitura["resumo"].lower()
    assert any("painel rápido" in passo for passo in leitura["passos"])
    # A prova do `sensor_privacy` é o que o dono vê no relatório.
    assert any("state_type=1" in linha for linha in leitura["linhas"])
    assert len(leitura["linhas"]) <= 4


def test_acesso_ao_microfone_ligado_nao_e_acusado():
    leitura = celular.diagnostico_de_audio_do_celular(
        "SERIAL",
        rodar=_rodar_por_comando(DUMPSYS_COM_VOLUME, PRIVACIDADE_COM_MICROFONE_LIBERADO),
    )

    assert leitura["microfone_bloqueado"] is False
    assert "acesso ao microfone está desligado" not in leitura["resumo"].lower()
    assert not any("confira se" in passo and "Acesso ao microfone" in passo for passo in leitura["passos"])


def test_a_privacidade_numa_linha_so_e_lida():
    """0.105.0 — o aparelho pode entregar o bloco inteiro numa linha."""
    numa_linha = (
        "SENSOR PRIVACY MANAGER STATE (dumpsys sensor_privacy) { "
        "storage_implementation=com.android.server.sensorprivacy.SensorPrivacyStateControllerImpl users={ "
        "user_id=0 sensors={ sensor=1 toggles=[ { toggle_type=1 state_type=1 last_change=1700000000000 } "
        "{ toggle_type=2 state_type=2 last_change=1700000000000 } ] } sensors={ sensor=2 toggles={ "
        "toggle_type=1 state_type=2 last_change=1700000000000 } } } }"
    )

    estado, linhas = celular._privacidade_do_microfone(numa_linha)

    assert estado is True
    assert linhas == ["sensor=1 toggle_type=1 state_type=1", "sensor=1 toggle_type=2 state_type=2"]
    assert celular._privacidade_do_microfone(numa_linha.replace("toggle_type=1 state_type=1", "toggle_type=1 state_type=2"))[0] is False


def test_o_nome_do_estado_e_a_virgula_tambem_contam():
    """0.105.0 — `ENABLED` é o mesmo que `1`; a pontuação não entra no valor."""
    assert celular._privacidade_do_microfone("sensor=1 toggle_type=1 state_type=ENABLED")[0] is True
    assert celular._privacidade_do_microfone("sensor=1 toggle_type=1 state_type=DISABLED")[0] is False
    assert celular._privacidade_do_microfone("sensor=1, toggle_type=1, state_type=1,")[0] is True


def test_sem_o_bloco_do_microfone_a_prova_crua_vai_para_o_relatorio():
    """0.105.0 — o print do dono: o pedido de conferir o botão sem dizer por quê."""
    leitura = celular.diagnostico_de_audio_do_celular(
        "SERIAL", rodar=_rodar_por_comando(DUMPSYS_COM_VOLUME, "Can't find service: sensor_privacy\n")
    )

    assert leitura["microfone_bloqueado"] is None
    assert "Não consegui ler o botão" in leitura["resumo"]
    assert any(linha.startswith("sensor_privacy: Can't find service") for linha in leitura["linhas"])
    assert len(leitura["linhas"]) <= 4
    # E o que o aparelho respondeu não é accusado de estar desligado.
    assert "acesso ao microfone está desligado" not in leitura["resumo"].lower()


def test_o_dumpsys_da_privacidade_falhando_mostra_o_codigo():
    leitura = celular.diagnostico_de_audio_do_celular(
        "SERIAL", rodar=_rodar_por_comando(DUMPSYS_COM_VOLUME, "", codigo=1)
    )

    assert leitura["microfone_bloqueado"] is None
    assert "sensor_privacy: dumpsys falhou (código 1)" in leitura["linhas"]


def test_o_passo_do_botao_e_o_mesmo_da_tela():
    """O passo vem do servidor e da tela; `juntarPassos` só funde texto igual."""
    leitura = celular.diagnostico_de_audio_do_celular(
        "SERIAL", rodar=_rodar_por_comando(DUMPSYS_COM_VOLUME)
    )
    passo = next(item for item in leitura["passos"] if "Acesso ao microfone" in item)
    limpo = passo.replace("**", "")

    tela = Path(__file__).resolve().parents[2] / "src" / "lib" / "vozDiagnostico.ts"
    assert limpo in tela.read_text(encoding="utf-8")


def test_a_camera_bloqueada_nao_bloqueia_o_microfone():
    texto = PRIVACIDADE_COM_MICROFONE_LIBERADO.replace(
        "sensor=2\n      toggles={\n        toggle_type=1\n        state_type=2",
        "sensor=2\n      toggles={\n        toggle_type=1\n        state_type=1",
    )

    estado, linhas = celular._privacidade_do_microfone(texto)

    assert estado is False
    assert all("sensor=1" in linha for linha in linhas)


def test_perfil_de_trabalho_bloqueado_nao_decide_o_microfone_do_dono():
    texto = PRIVACIDADE_COM_MICROFONE_BLOQUEADO.replace("user_id=0", "user_id=10")

    assert celular._privacidade_do_microfone(texto) == (None, [])


def test_sem_sensor_privacy_a_leitura_manda_conferir_o_botao():
    """Sem ler, o certo é pedir para o dono conferir — não dizer que está tudo bem."""
    leitura = celular.diagnostico_de_audio_do_celular(
        "SERIAL", rodar=_rodar_por_comando(DUMPSYS_COM_VOLUME, "", codigo=1)
    )

    assert leitura["ok"] is True
    assert leitura["microfone_bloqueado"] is None
    assert "acesso ao microfone está desligado" not in leitura["resumo"].lower()
    assert any("Acesso ao microfone" in passo and "confira" in passo for passo in leitura["passos"])


def test_o_diagnostico_do_dono_troca_o_gravador_pelo_whatsapp():
    """O dono não tem o Gravador de Voz da Samsung; o WhatsApp ele tem."""
    leitura = celular.diagnostico_de_audio_do_celular(
        "SERIAL", rodar=_rodar_por_comando(DUMPSYS_COM_VOLUME)
    )

    assert any("WhatsApp" in passo for passo in leitura["passos"])
    assert not any("Gravador de Voz" in passo for passo in leitura["passos"])


def test_o_relatorio_da_fala_fala_do_volume_de_midia():
    """A voz que não sai não pode receber a conclusão do microfone."""
    leitura = celular.diagnostico_de_audio_do_celular(
        "SERIAL", rodar=_rodar_por_comando(DUMPSYS_COM_VOLUME), foco="voz"
    )

    assert leitura["ok"] is True
    assert "volume de mídia" in leitura["resumo"].lower()
    assert "não está mudo" in leitura["resumo"]
    assert "microfone de gravação" not in leitura["resumo"].lower()
    assert all(linha.startswith("STREAM_MUSIC") for linha in leitura["linhas"])
    assert any("Current:" in linha for linha in leitura["linhas"])


def test_o_relatorio_da_fala_acusa_a_midia_muda():
    leitura = celular.diagnostico_de_audio_do_celular(
        "SERIAL",
        rodar=_rodar_por_comando(DUMPSYS_COM_VOLUME.replace("2 (speaker): 7", "2 (speaker): 0")),
        foco="voz",
    )

    assert "mudo ou em zero" in leitura["resumo"]
    assert any("Multimídia" in passo for passo in leitura["passos"])


def test_o_relatorio_da_fala_diz_quando_nao_leu_o_volume():
    leitura = celular.diagnostico_de_audio_do_celular(
        "SERIAL", rodar=_rodar_por_comando("Audio Manager State:\n  mUseFixedVolume=false\n"), foco="voz"
    )

    assert leitura["ok"] is True
    assert "não consegui ler o volume" in leitura["resumo"].lower()


def test_o_relatorio_do_microfone_nao_fala_do_volume_de_midia():
    """No relatório do microfone, o volume de mídia é ruído."""
    leitura = celular.diagnostico_de_audio_do_celular(
        "SERIAL",
        rodar=_rodar_por_comando(DUMPSYS_COM_VOLUME.replace("2 (speaker): 7", "2 (speaker): 0")),
        foco="microfone",
    )

    assert leitura["ok"] is True
    assert "volume de mídia" not in leitura["resumo"].lower()
    assert not any("Multimídia" in passo for passo in leitura["passos"])


def test_a_voz_muda_chama_a_leitura_do_aparelho(cliente: TestClient, monkeypatch):
    """A fala que não sai também quer saber do volume de mídia do aparelho."""
    focos: list[str] = []

    def diagnostico(*_args: Any, **kwargs: Any) -> dict[str, Any]:
        focos.append(str(kwargs.get("foco")))
        return {"ok": True, "resumo": "O volume de mídia está mudo.", "passos": []}

    monkeypatch.setattr(celular, "diagnostico_de_audio_do_celular", diagnostico)

    corpo = cliente.post("/api/voz/falha", json={"codigo": "nao-iniciou", "causa": "voz-muda"}).json()

    assert corpo["lido"] is True
    assert focos == ["voz"]


def test_o_cache_nao_mistura_a_fala_com_o_microfone(cliente: TestClient, monkeypatch):
    """Duas falhas em 15 s, uma de cada tipo, são duas leituras."""
    focos: list[str] = []

    def diagnostico(*_args: Any, **kwargs: Any) -> dict[str, Any]:
        foco = str(kwargs.get("foco"))
        focos.append(foco)
        return {"ok": True, "resumo": f"resumo de {foco}", "passos": []}

    monkeypatch.setattr(celular, "diagnostico_de_audio_do_celular", diagnostico)

    microfone = cliente.post("/api/voz/falha", json={"causa": "mudo"}).json()
    fala = cliente.post("/api/voz/falha", json={"causa": "voz-muda"}).json()

    assert focos == ["microfone", "voz"]
    assert microfone["resumo"] == "resumo de microfone"
    assert fala["resumo"] == "resumo de voz"


def test_navegador_sem_voz_nao_chama_o_adb(cliente: TestClient, monkeypatch):
    chamadas: list[str] = []
    monkeypatch.setattr(
        celular,
        "diagnostico_de_audio_do_celular",
        _duble({"ok": True, "resumo": "x"}, chamadas),
    )

    corpo = cliente.post("/api/voz/falha", json={"codigo": "sem-suporte", "causa": "voz-sem-suporte"}).json()

    assert corpo["lido"] is False
    assert chamadas == []
