"""Ajustes válidos para TODA a suíte de testes.

0.99.30 — o `celular.py` passou a **lembrar** qual renderizador desenhou neste
PC (`storage/celular.json`). Sem este arquivo, dois efeitos ruins apareceram de
uma vez:

1. a suíte escrevia no `storage/` verdadeiro de quem roda os testes — a pasta de
   dados do JARVIS sendo poluída por teste;
2. o teste A deixava `opengl` lembrado para o caminho `/tmp/.../scrcpy.exe` e o
   teste B, que monta o mesmo caminho, abria com `--render-driver` que ele não
   esperava — falha que só aparecia na suíte inteira, nunca rodando o arquivo
   sozinho. Foi assim que `test_a_skill_espelhar_manda_h265_de_verdade` quebrou.

A memória vai para um arquivo próprio por sessão de teste, e a memória em RAM é
limpa entre testes — um teste nunca herda o que o outro aprendeu.
"""

from __future__ import annotations

import os

import pytest


@pytest.fixture(autouse=True)
def _memoria_do_celular_isolada(tmp_path, monkeypatch):
    """Cada teste tem a sua própria memória de renderizador, descartável."""
    monkeypatch.setenv("JARVIS_CELULAR_MEMORIA", str(tmp_path / "celular.json"))
    try:
        from server import celular  # noqa: PLC0415

        monkeypatch.setattr(celular, "_RENDERIZADOR_BOM", {})
        # 0.100.0 — a memória de aceleração de vídeo também não pode vazar de um
        # teste para o outro: ela decide o modo do espelho.
        monkeypatch.setattr(celular, "_SEM_ACELERACAO", {})
    except Exception:  # noqa: BLE001 - módulo ausente não pode derrubar a suíte
        pass
    yield


@pytest.fixture(scope="session", autouse=True)
def _nao_escrever_no_storage_verdadeiro(tmp_path_factory):
    """Rede de segurança: mesmo que alguém esqueça o fixture acima."""
    os.environ.setdefault(
        "JARVIS_CELULAR_MEMORIA",
        str(tmp_path_factory.mktemp("memoria") / "celular.json"),
    )
