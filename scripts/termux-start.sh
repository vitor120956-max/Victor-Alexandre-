#!/usr/bin/env bash
# Inicia o backend JARVIS local para o APK Android via Termux/proot.
# Deve ser executado na raiz do clone, depois da instalação das dependências.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

if ! command -v python3 >/dev/null 2>&1; then
  echo "Python 3 não foi encontrado. Consulte docs/ANDROID-TERMUX.md." >&2
  exit 1
fi
if [[ ! -f "$ROOT/iniciar.py" || ! -d "$ROOT/server" ]]; then
  echo "Esta pasta não parece ser a raiz do repositório JARVIS." >&2
  exit 1
fi
if [[ ! -x "$ROOT/.venv/bin/python" ]]; then
  echo "Ambiente .venv ausente. Crie-o e instale requirements.txt conforme docs/ANDROID-TERMUX.md." >&2
  exit 1
fi

# O launcher de produção exige o segredo desta instalação em toda a API e
# não permite completar silenciosamente o token de host só por ser loopback.
export JARVIS_REQUIRE_INSTALL_TOKEN=1
export JARVIS_HOST_EXIGIR_TOKEN_LOCAL=1
export JARVIS_TERMUX=1
export JARVIS_TERMUX_OPEN_URL="${JARVIS_TERMUX_OPEN_URL:-/data/data/com.termux/files/usr/bin/termux-open-url}"
exec "$ROOT/.venv/bin/python" "$ROOT/iniciar.py" --host 127.0.0.1 --porta 8001
