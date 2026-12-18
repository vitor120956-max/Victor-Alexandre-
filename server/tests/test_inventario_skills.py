"""O inventário humano precisa espelhar as skills publicadas pela API."""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

from server.skill_registry import build_registry

ROOT = Path(__file__).resolve().parents[2]


def test_catalogo_tem_ids_unicos_schemas_e_metadados_validos(tmp_path: Path):
    skills = build_registry(tmp_path / "arquivos").list()
    ids = [skill["id"] for skill in skills]
    assert len(skills) >= 300, "mudança grande no catálogo: revise o inventário e este limite"
    assert len(ids) == len(set(ids)), "IDs de skill duplicados"
    for skill in skills:
        assert skill["id"].strip()
        assert skill["name"].strip()
        assert skill["description"].strip()
        assert skill["category"].strip()
        assert skill["inputSchema"]["type"] == "object"
        assert isinstance(skill["sideEffects"], bool)
        assert isinstance(skill["requiresConfirmation"], bool)
        assert isinstance(skill["dryRunSupported"], bool)
        if skill["requiresConfirmation"]:
            assert skill["sideEffects"], f"{skill['id']} exige confirmação sem efeito colateral declarado"


def test_inventario_gerado_nao_fica_desatualizado():
    processo = subprocess.run(
        [sys.executable, str(ROOT / "scripts/gerar-inventario-skills.py"), "--check"],
        cwd=ROOT,
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )
    assert processo.returncode == 0, processo.stdout + processo.stderr
