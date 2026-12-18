"""Segredo local por instalação para proteger as rotas do backend móvel.

O segredo fica em arquivo privado do usuário/UID da instalação. A autenticação
é habilitada explicitamente pelos launchers de produção (Termux e APK); ambiente
de desenvolvimento/testes permanece sem a trava, salvo opt-in.
"""
from __future__ import annotations

import os
import secrets
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parent.parent
ENV_EXIGIR = "JARVIS_REQUIRE_INSTALL_TOKEN"
ENV_ARQUIVO = "JARVIS_INSTALL_TOKEN_FILE"
COOKIE = "jarvis_install"


def exigido() -> bool:
    return os.environ.get(ENV_EXIGIR, "0").strip() == "1"


def caminho_token() -> Path:
    configurado = os.environ.get(ENV_ARQUIVO, "").strip()
    return Path(configurado).expanduser() if configurado else PROJECT_ROOT / "storage" / "installation-token.txt"


def token_instalacao() -> str:
    """Lê ou cria um segredo aleatório persistente, nunca retornado por API."""
    caminho = caminho_token()
    try:
        caminho.parent.mkdir(parents=True, exist_ok=True)
        if caminho.exists():
            valor = caminho.read_text(encoding="ascii").strip()
            if len(valor) >= 40:
                return valor
        valor = secrets.token_urlsafe(32)
        temporario = caminho.with_name(caminho.name + ".tmp")
        temporario.write_text(valor + "\n", encoding="ascii")
        try:
            temporario.chmod(0o600)
        except OSError:
            pass
        os.replace(temporario, caminho)
        try:
            caminho.chmod(0o600)
        except OSError:
            pass
        return valor
    except OSError as exc:
        raise RuntimeError("Não foi possível preparar o segredo desta instalação.") from exc


def autenticado(request: object, esperado: str | None = None) -> bool:
    """Aceita cookie HttpOnly ou Bearer; não confia em IP nem em campos JSON."""
    if not exigido():
        return True
    if esperado is None:
        esperado = token_instalacao()
    headers = getattr(request, "headers", {})
    cookies = getattr(request, "cookies", {})
    authorization = str(headers.get("authorization", ""))
    bearer = authorization[7:].strip() if authorization.lower().startswith("bearer ") else ""
    candidato = bearer or str(headers.get("x-jarvis-installation-token", "")) or str(cookies.get(COOKIE, ""))
    try:
        return bool(candidato) and secrets.compare_digest(candidato.encode("utf-8"), esperado.encode("utf-8"))
    except (AttributeError, UnicodeError):
        return False
