#!/usr/bin/env bash
# Atualiza o clone do GitHub sem sobrescrever alterações locais e sincroniza pip.
# Executar da raiz de um clone limpo, dentro do Debian/proot do Termux.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

if [[ ! -d "$ROOT/.git" || ! -f "$ROOT/requirements.txt" ]]; then
  echo "Clone Git do JARVIS não encontrado; consulte docs/ANDROID-TERMUX.md." >&2
  exit 1
fi
if [[ -n "$(git status --porcelain)" ]]; then
  echo "Há alterações locais. Não vou sobrescrevê-las; revise ou salve-as antes do pull." >&2
  exit 1
fi
if [[ ! -x "$ROOT/.venv/bin/python" ]]; then
  echo "Ambiente .venv ausente; execute bash scripts/termux-install.sh primeiro." >&2
  exit 1
fi

# Fast-forward-only: nunca cria merge nem descarta commits locais.
git pull --ff-only
"$ROOT/.venv/bin/python" -m pip install -r "$ROOT/requirements.txt"
"$ROOT/.venv/bin/python" -c 'from server.app import app; print("Importação do backend JARVIS: OK")'
echo "Atualizado. Se o servidor estava rodando, pare-o com Ctrl+C e inicie novamente com scripts/termux-start.sh."
