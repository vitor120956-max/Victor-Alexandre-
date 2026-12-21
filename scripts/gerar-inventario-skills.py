#!/usr/bin/env python3
"""Gera docs/INVENTARIO-SKILLS.md diretamente do catálogo ativo do backend."""
from __future__ import annotations

import argparse
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from server.skill_registry import build_registry  # noqa: E402


def gerar() -> str:
    skills = build_registry(ROOT / "files").list()
    por_categoria: dict[str, list[dict]] = defaultdict(list)
    for skill in skills:
        por_categoria[skill["category"]].append(skill)

    side_effects = sum(bool(s["sideEffects"]) for s in skills)
    confirmations = sum(bool(s["requiresConfirmation"]) for s in skills)
    dry_run = sum(bool(s["dryRunSupported"]) for s in skills)
    linhas = [
        "# Inventário do catálogo de skills do JARVIS",
        "",
        f"> Gerado do registro ativo em `server/skill_registry.py` — {len(skills)} skills. Atualize com `python scripts/gerar-inventario-skills.py`; confira sem gravar com `python scripts/gerar-inventario-skills.py --check`.",
        ">",
        "> Este inventário descreve capacidades declaradas, não garante que integrações externas, permissões do sistema ou hardware estejam disponíveis. `sideEffects`, `requiresConfirmation` e `dryRunSupported` são metadados do catálogo; leia a confirmação e o escopo antes de qualquer ação. Skills que não declaram efeitos colaterais ainda podem consultar rede, SO ou arquivos. Não execute todas indiscriminadamente.",
        "",
        "## Resumo",
        "",
        f"- Categorias: **{len(por_categoria)}**.",
        f"- Com efeitos colaterais declarados: **{side_effects}**.",
        f"- Exigem confirmação declarada: **{confirmations}**.",
        f"- Suportam modo de simulação (`dry_run`): **{dry_run}**.",
        "- A cobertura automatizada exercita contratos e fluxos selecionados; não significa que cada uma das skills foi executada contra serviços reais, dispositivos ou dados do usuário.",
        "",
        "## Catálogo",
        "",
    ]
    for categoria in sorted(por_categoria, key=str.casefold):
        grupo = sorted(por_categoria[categoria], key=lambda s: (s["name"].casefold(), s["id"]))
        linhas += [f"### {categoria} ({len(grupo)})", "", "| ID | Skill | Descrição | Efeitos | Confirmação | Simulação |", "|---|---|---|---|---|---|"]
        for s in grupo:
            descricao = " ".join(str(s["description"]).replace("|", "\\|").split())
            nome = str(s["name"]).replace("|", "\\|")
            linhas.append(
                f"| `{s['id']}` | {nome} | {descricao} | "
                f"{'Sim' if s['sideEffects'] else 'Não declarados'} | "
                f"{'Sim' if s['requiresConfirmation'] else 'Não'} | "
                f"{'Sim' if s['dryRunSupported'] else 'Não'} |"
            )
        linhas.append("")
    return "\n".join(linhas).rstrip() + "\n"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="falha se o documento estiver desatualizado")
    args = parser.parse_args()
    destino = ROOT / "docs" / "INVENTARIO-SKILLS.md"
    atual = gerar()
    if args.check:
        if not destino.is_file() or destino.read_text(encoding="utf-8") != atual:
            print(f"{destino.relative_to(ROOT)} desatualizado; rode python scripts/gerar-inventario-skills.py", file=sys.stderr)
            return 1
        print(f"Inventário atualizado: {destino.relative_to(ROOT)}")
        return 0
    destino.write_text(atual, encoding="utf-8")
    print(f"Inventário escrito: {destino.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
