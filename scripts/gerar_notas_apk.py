#!/usr/bin/env python3
"""Gera um mapa de implementação por linha para o APK desta execução."""
from __future__ import annotations

import argparse
import json
import re
import subprocess
from pathlib import Path

HUNK = re.compile(r"^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@", re.MULTILINE)
LINE_ADDRESSABLE = {".java", ".kt", ".ts", ".tsx", ".js", ".jsx", ".py", ".xml", ".gradle", ".kts", ".json", ".yml", ".yaml", ".md", ".css", ".html", ".sh"}
GENERATED_PREFIXES = ("web-dist/assets/", "dist/", "build/")


def git(*args: str) -> str:
    return subprocess.check_output(["git", *args], text=True, stderr=subprocess.DEVNULL).strip()


def safe_markdown(text: str) -> str:
    return text.replace("|", "\\|").replace("\n", " ")


def line_changes(base: str, head: str, path: str) -> list[str]:
    patch = git("diff", "--no-ext-diff", "--unified=0", base, head, "--", path)
    result: list[str] = []
    for match in HUNK.finditer(patch):
        old_start, old_count, new_start, new_count = match.groups()
        old_count = old_count or "1"
        new_count = new_count or "1"
        old_line, new_line = int(old_start), int(new_start)
        old_end = old_line + max(int(old_count) - 1, 0)
        new_end = new_line + max(int(new_count) - 1, 0)
        if int(new_count):
            result.append(f"`{new_start}`" if new_start == str(new_end) else f"`{new_start}–{new_end}`")
        else:
            result.append(f"remoção na linha `{old_start}`" if old_start == str(old_end) else f"remoção nas linhas `{old_start}–{old_end}`")
    return result


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--base", required=True, help="SHA da última build APK bem-sucedida")
    parser.add_argument("--head", required=True, help="SHA incluído no APK atual")
    parser.add_argument("--run-url", default="")
    parser.add_argument("--output", required=True)
    args = parser.parse_args()

    package = json.loads(Path("package.json").read_text(encoding="utf-8"))
    commit_lines = git("log", "--format=%h%x09%s", f"{args.base}..{args.head}").splitlines()
    changed = git("diff", "--name-status", args.base, args.head, "--", "android", "src", "server", "skills", "docs", "scripts", ".github/workflows", "package.json").splitlines()
    generated = [line.split("\t")[-1] for line in git("diff", "--name-only", args.base, args.head, "--", "web-dist").splitlines()]

    out = [
        f"# Implementação do APK — JARVIS {package.get('version', 'versão não encontrada')}",
        "",
        f"- **Commit do APK:** `{args.head}`",
        f"- **Comparado com a última build APK aprovada:** `{args.base}`",
    ]
    if args.run_url:
        out.append(f"- **Run:** {args.run_url}")
    out += ["", "## Implementações incluídas", ""]
    if commit_lines:
        out.extend(f"- `{safe_markdown(line.split(chr(9), 1)[0])}` — {safe_markdown(line.split(chr(9), 1)[1])}" for line in commit_lines)
    else:
        out.append("- Nenhum commit novo no intervalo comparado; esta execução refez o APK do mesmo código.")

    out += ["", "## Arquivos e linhas alteradas", "", "Os números abaixo são linhas **no código deste APK**; o diff cobre o intervalo desde a última build APK aprovada.", ""]
    source_entries = []
    for entry in changed:
        parts = entry.split("\t")
        status, path = parts[0], parts[-1]
        if path.startswith(GENERATED_PREFIXES):
            continue
        suffix = Path(path).suffix.lower()
        locations = line_changes(args.base, args.head, path) if suffix in LINE_ADDRESSABLE else []
        detail = ", ".join(locations) if locations else ("arquivo binário/sem linhas" if suffix not in LINE_ADDRESSABLE else "sem hunk de linha disponível")
        source_entries.append(f"- `{safe_markdown(path)}` — {status}; linhas atuais: {detail}.")
    out.extend(source_entries or ["- Nenhum arquivo de código-fonte mudou desde a build APK anterior."])

    if generated:
        out += ["", "## Interface embutida", "", f"O build regenerou {len(generated)} arquivo(s) em `web-dist/`. Esses arquivos são bundles gerados e variam por hash; para linhas estáveis, consulte as fontes `src/` listadas acima."]
    out += ["", "## Nota de leitura", "", "Este mapa registra o que entrou no pacote e onde está no código. Build aprovado confirma compilação e empacotamento; não comprova funcionamento de microfone, transcrição ou hardware sem teste no aparelho.", ""]

    target = Path(args.output)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text("\n".join(out), encoding="utf-8")


if __name__ == "__main__":
    main()
