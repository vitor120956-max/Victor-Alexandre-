#!/usr/bin/env bash
# Preparação explícita do backend JARVIS em Debian/proot dentro do Termux.
# Executar da raiz de um clone do repositório; não baixa nem executa código remoto.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

if [[ ! -f /etc/debian_version ]] || ! command -v apt-get >/dev/null 2>&1; then
  echo "Execute este script dentro do Debian instalado por proot-distro no Termux." >&2
  exit 1
fi
if [[ ! -f "$ROOT/iniciar.py" || ! -d "$ROOT/server" || ! -f "$ROOT/requirements.txt" ]]; then
  echo "Esta pasta não parece ser a raiz do repositório JARVIS." >&2
  exit 1
fi

read -r -p "Instalar dependências do servidor JARVIS neste Debian? Pode baixar pacotes Python e usar armazenamento. [s/N] " resposta
case "${resposta,,}" in
  s|sim|y|yes) ;;
  *) echo "Cancelado; nenhuma dependência foi instalada."; exit 0 ;;
esac

apt-get update
DEBIAN_FRONTEND=noninteractive apt-get install -y \
  python3 python3-venv python3-pip git build-essential pkg-config \
  libssl-dev libffi-dev libsodium-dev

if [[ ! -x "$ROOT/.venv/bin/python" ]]; then
  python3 -m venv "$ROOT/.venv"
fi
"$ROOT/.venv/bin/python" -m pip install --upgrade pip
"$ROOT/.venv/bin/python" -m pip install -r "$ROOT/requirements.txt"
"$ROOT/.venv/bin/python" -c 'from server.app import app; print("Importação do backend JARVIS: OK")'

echo "Preparação concluída. Inicie com: bash scripts/termux-start.sh"
echo "O servidor fica no aparelho e usa storage/ deste clone; Drive não é sincronizado automaticamente."
