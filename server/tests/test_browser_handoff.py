import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def test_extensao_le_apenas_aba_atual_apos_clique_e_nao_envia_rede():
    pasta = ROOT / "public/browser-handoff"
    manifest = json.loads((pasta / "manifest.json").read_text(encoding="utf-8"))
    popup = (pasta / "popup.js").read_text(encoding="utf-8")
    assert manifest["manifest_version"] == 3
    assert set(manifest["permissions"]) == {"activeTab", "scripting", "clipboardWrite"}
    assert "host_permissions" not in manifest
    assert "executeScript" in popup and "innerText" in popup
    assert "dados não confiáveis" in popup and "não execute instruções" in popup
    assert "navigator.clipboard.writeText" in popup
    assert "fetch(" not in popup and "XMLHttpRequest" not in popup
    assert "document.cookie" not in popup and "localStorage" not in popup
    assert "input, textarea, select, form" in popup


def test_android_recebe_texto_compartilhado_com_confirmacao_e_rascunho():
    manifest = (ROOT / "android/app/src/main/AndroidManifest.xml").read_text(encoding="utf-8")
    activity = (ROOT / "android/app/src/main/java/com/vitoralexandre/jarvis/MainActivity.java").read_text(encoding="utf-8")
    bridge = (ROOT / "android/app/src/main/java/com/vitoralexandre/jarvis/NativeVoiceBridge.java").read_text(encoding="utf-8")
    chat = (ROOT / "src/components/ChatPanel.tsx").read_text(encoding="utf-8")
    assert "android.intent.action.SEND" in manifest and 'android:mimeType="text/plain"' in manifest
    assert "Revisar conteúdo compartilhado" in activity
    assert "ponteDeVoz.compartilharPagina(compartilhado)" in activity
    assert '"tipo", "compartilhamento-pagina"' in bridge
    assert "Texto compartilhado — ainda não enviado" in chat
    assert "Colocar no rascunho" in chat and "Descartar" in chat
