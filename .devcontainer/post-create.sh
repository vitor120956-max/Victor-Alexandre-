#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")/.."

printf '\n== JARVIS development toolchain ==\n'
node --version
npm --version
java -version
javac -version
python3.11 --version
sdkmanager --list_installed

printf '\n== Installing JavaScript dependencies ==\n'
npm ci

printf '\n== Installing Python development dependencies ==\n'
python3.11 -m venv .venv
.venv/bin/python -m pip install --upgrade pip
.venv/bin/python -m pip install -r requirements-dev.txt

printf '\nToolchain ready. Build Android with: cd android && ./gradlew --no-daemon assembleDebug\n'
