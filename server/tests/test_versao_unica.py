"""package.json é a única fonte canônica da versão do JARVIS."""
from __future__ import annotations

import json
from pathlib import Path

from server import atualizacao

ROOT = Path(__file__).resolve().parents[2]


def test_backend_lockfile_e_interface_embutida_usam_versao_do_package():
    pacote = json.loads((ROOT / "package.json").read_text(encoding="utf-8"))
    lock = json.loads((ROOT / "package-lock.json").read_text(encoding="utf-8"))
    interface = json.loads((ROOT / "web-dist" / "versao.json").read_text(encoding="utf-8"))

    assert atualizacao.VERSAO == pacote["version"]
    assert lock["version"] == pacote["version"]
    assert lock["packages"][""]["version"] == pacote["version"]
    assert interface["versao"] == pacote["version"]


def test_gradle_deriva_nome_e_codigo_android_do_package_json():
    gradle = (ROOT / "android" / "app" / "build.gradle").read_text(encoding="utf-8")
    assert "new groovy.json.JsonSlurper().parse(new File(jarvisRepositoryRoot, 'package.json'))" in gradle
    assert "versionCode jarvisVersionCode" in gradle
    assert "versionName jarvisVersion" in gradle
    assert "versionNameSuffix '-auto-update'" in gradle
    assert "def jarvisVersionCode = jarvisVersionParts[0] * 1000000 + jarvisVersionParts[1] * 1000 + jarvisVersionParts[2]" in gradle
    assert "versionCode 19" not in gradle
    assert "versionName '0.105.23-auto-update'" not in gradle
