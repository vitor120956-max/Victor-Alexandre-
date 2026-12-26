"""Consent-based Google Workspace OAuth for the local JARVIS runtime.

The Desktop client is provisioned in the owner's Cloud project; browser sign-in
and data consent remain visible. JARVIS never exports cookies or Arena tokens.
The refresh token is written only to the local .env.
"""
from __future__ import annotations

import base64
import hashlib
import json
import os
import re
import secrets
import threading
import time
import urllib.parse
import urllib.request
import webbrowser
from http.server import BaseHTTPRequestHandler, HTTPServer
from typing import Any

from . import chaves

AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
TOKEN_URL = "https://oauth2.googleapis.com/token"
# The owner explicitly requested a broad Google Workspace connection. These
# scopes enable existing Drive, Gmail, Calendar, Docs, Sheets and Slides actions.
# Gmail's mail.google.com and full Drive/Calendar scopes grant destructive access.
SCOPES = (
    "https://www.googleapis.com/auth/drive",
    "https://mail.google.com/",
    "https://www.googleapis.com/auth/calendar",
    "https://www.googleapis.com/auth/documents",
    "https://www.googleapis.com/auth/spreadsheets",
    "https://www.googleapis.com/auth/presentations",
)
SCOPE = " ".join(SCOPES)
_lock = threading.RLock()
_cached_access = ""
_cached_until = 0.0


class GoogleOAuthError(RuntimeError):
    """Safe, user-facing OAuth setup/consent error (never includes token data)."""


def has_client_id() -> bool:
    return bool((os.getenv("JARVIS_GOOGLE_CLIENT_ID") or chaves.ler_valor("JARVIS_GOOGLE_CLIENT_ID")).strip())


def _client_id() -> str:
    value = (os.getenv("JARVIS_GOOGLE_CLIENT_ID") or chaves.ler_valor("JARVIS_GOOGLE_CLIENT_ID")).strip()
    if not value or "\n" in value or len(value) > 500:
        raise GoogleOAuthError(
            "Falta JARVIS_GOOGLE_CLIENT_ID. Execute `google.oauth_conectar` com o Project ID para o JARVIS criar o cliente Desktop, ou configure um ID já existente."
        )
    return value


def authorization_url(client_id: str, redirect_uri: str, state: str, verifier: str) -> str:
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode("ascii")).digest()).decode("ascii").rstrip("=")
    query = urllib.parse.urlencode({
        "client_id": client_id,
        "redirect_uri": redirect_uri,
        "response_type": "code",
        "scope": SCOPE,
        "access_type": "offline",
        "prompt": "consent",
        "include_granted_scopes": "true",
        "state": state,
        "code_challenge": challenge,
        "code_challenge_method": "S256",
    })
    return f"{AUTH_URL}?{query}"


def _post_form(url: str, form: dict[str, str]) -> dict[str, Any]:
    body = urllib.parse.urlencode(form).encode("ascii")
    request = urllib.request.Request(url, data=body, headers={"Content-Type": "application/x-www-form-urlencoded"}, method="POST")
    try:
        with urllib.request.urlopen(request, timeout=20) as response:
            data = json.loads(response.read().decode("utf-8"))
    except Exception as exc:
        raise GoogleOAuthError(f"A troca OAuth com o Google falhou ({type(exc).__name__}); nenhum token foi exibido.") from exc
    if not isinstance(data, dict) or data.get("error"):
        raise GoogleOAuthError("O Google não concluiu a autorização. Confira o cliente OAuth e a aprovação no navegador.")
    return data


def configure_client_id(client_id: str) -> dict[str, Any]:
    """Persist a public Desktop client ID generated in the owner's Cloud project."""
    global _cached_access, _cached_until
    client_id = (client_id or "").strip()
    if not re.fullmatch(r"\d+-[A-Za-z0-9_-]+\.apps\.googleusercontent\.com", client_id):
        raise GoogleOAuthError("O Google Cloud não devolveu um Client ID OAuth Desktop reconhecível.")
    current = (os.getenv("JARVIS_GOOGLE_CLIENT_ID") or chaves.ler_valor("JARVIS_GOOGLE_CLIENT_ID")).strip()
    refresh = (os.getenv("JARVIS_GOOGLE_REFRESH_TOKEN") or chaves.ler_valor("JARVIS_GOOGLE_REFRESH_TOKEN")).strip()
    if refresh and current and current != client_id:
        raise GoogleOAuthError("Já existe uma autorização ligada a outro Client ID. Revogue-a com `google.oauth_desconectar` antes de trocar o cliente.")
    text = chaves.definir(chaves._texto_atual(), "JARVIS_GOOGLE_CLIENT_ID", client_id)
    path = chaves.gravar(text)
    try:
        os.chmod(path, 0o600)
    except OSError:
        pass
    os.environ["JARVIS_GOOGLE_CLIENT_ID"] = client_id
    with _lock:
        _cached_access = ""
        _cached_until = 0.0
    return {"configured": True, "client_id": client_id, "message": "Client ID OAuth salvo no .env local. Nenhuma autorização foi aprovada ainda."}


def _save_refresh_token(client_id: str, refresh_token: str) -> None:
    text = chaves._texto_atual()
    text = chaves.definir(text, "JARVIS_GOOGLE_CLIENT_ID", client_id)
    text = chaves.definir(text, "JARVIS_GOOGLE_REFRESH_TOKEN", refresh_token)
    path = chaves.gravar(text)
    try:
        os.chmod(path, 0o600)
    except OSError:
        pass  # Windows ACLs govern access; never print the credential or file contents.
    os.environ["JARVIS_GOOGLE_CLIENT_ID"] = client_id
    os.environ["JARVIS_GOOGLE_REFRESH_TOKEN"] = refresh_token


def connect(timeout_seconds: int = 300) -> dict[str, Any]:
    """Open the official Google consent page and finish via a loopback callback."""
    global _cached_access, _cached_until
    if not 30 <= timeout_seconds <= 600:
        raise GoogleOAuthError("O prazo do fluxo OAuth precisa ficar entre 30 e 600 segundos.")
    client_id = _client_id()
    state = secrets.token_urlsafe(32)
    verifier = secrets.token_urlsafe(64)
    captured: dict[str, str] = {}

    class Callback(BaseHTTPRequestHandler):
        def do_GET(self) -> None:  # noqa: N802
            parsed = urllib.parse.urlsplit(self.path)
            query = urllib.parse.parse_qs(parsed.query)
            if parsed.path != "/oauth2callback" or not secrets.compare_digest((query.get("state") or [""])[0], state):
                body = b"Authorization response rejected. Return to JARVIS."
                self.send_response(400)
            elif query.get("error"):
                captured["error"] = "consent_denied"
                body = b"Google authorization was not completed. Return to JARVIS."
                self.send_response(400)
            else:
                captured["code"] = (query.get("code") or [""])[0]
                body = b"Google authorization received. You can return to JARVIS."
                self.send_response(200)
            self.send_header("Content-Type", "text/plain; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, _format: str, *_args: Any) -> None:
            return  # callback query can contain an authorization code; never log it.

    try:
        server = HTTPServer(("127.0.0.1", 0), Callback)
    except OSError as exc:
        raise GoogleOAuthError("Não consegui abrir o retorno local do OAuth em 127.0.0.1.") from exc
    server.timeout = 1
    redirect_uri = f"http://127.0.0.1:{server.server_port}/oauth2callback"
    url = authorization_url(client_id, redirect_uri, state, verifier)
    try:
        android_runtime = False
        try:
            from . import google_cloud_oauth_setup
            android_runtime = google_cloud_oauth_setup.em_termux() or google_cloud_oauth_setup.em_android_integrado()
            if android_runtime:
                opened = google_cloud_oauth_setup.abrir_url_android(url)
            else:
                opened = google_cloud_oauth_setup.open_in_controlled_chrome(url)
        except Exception:
            opened = False
        if not opened and not android_runtime:
            opened = webbrowser.open(url, new=1, autoraise=True)
        if not opened:
            if android_runtime:
                raise GoogleOAuthError("Não consegui abrir a página do Google no navegador Android. No JARVIS integrado, volte ao app e reinicie o servidor se ele estiver ativo; no Termux, confira `termux-open-url`.")
            raise GoogleOAuthError("Não consegui abrir o navegador padrão para o consentimento Google.")
        deadline = time.monotonic() + timeout_seconds
        while time.monotonic() < deadline and not captured:
            server.handle_request()
        if not captured:
            raise GoogleOAuthError("O consentimento Google expirou sem retorno ao JARVIS.")
        if captured.get("error") or not captured.get("code"):
            raise GoogleOAuthError("O consentimento foi cancelado ou a resposta não passou pela validação de estado.")
        token = _post_form(TOKEN_URL, {
            "client_id": client_id,
            "code": captured["code"],
            "code_verifier": verifier,
            "redirect_uri": redirect_uri,
            "grant_type": "authorization_code",
        })
        refresh = str(token.get("refresh_token") or "")
        access = str(token.get("access_token") or "")
        if not refresh or not access:
            raise GoogleOAuthError("O Google não devolveu um refresh token. Não alterei a configuração existente; tente autorizar novamente.")
        _save_refresh_token(client_id, refresh)
        with _lock:
            _cached_access = access
            _cached_until = time.monotonic() + max(60, int(token.get("expires_in", 3600)) - 60)
        return {"connected": True, "scope": SCOPE, "message": "Google Workspace conectado com os escopos aprovados; o refresh token ficou no .env local protegido."}
    finally:
        server.server_close()


def has_refresh_token() -> bool:
    return bool((os.getenv("JARVIS_GOOGLE_REFRESH_TOKEN") or chaves.ler_valor("JARVIS_GOOGLE_REFRESH_TOKEN")).strip())


def access_token(*, force_refresh: bool = False) -> str:
    """Return a live access token, refreshing it from the local refresh token."""
    global _cached_access, _cached_until
    with _lock:
        if not force_refresh and _cached_access and time.monotonic() < _cached_until:
            return _cached_access
        refresh = (os.getenv("JARVIS_GOOGLE_REFRESH_TOKEN") or chaves.ler_valor("JARVIS_GOOGLE_REFRESH_TOKEN")).strip()
        if not refresh:
            # Backward compatibility with a manually configured short-lived token.
            return (os.getenv("JARVIS_GOOGLE_TOKEN") or "").strip()
        client_id = _client_id()
        token = _post_form(TOKEN_URL, {"client_id": client_id, "refresh_token": refresh, "grant_type": "refresh_token"})
        access = str(token.get("access_token") or "")
        if not access:
            raise GoogleOAuthError("O Google não devolveu um access token ao renovar a sessão.")
        _cached_access = access
        _cached_until = time.monotonic() + max(60, int(token.get("expires_in", 3600)) - 60)
        os.environ["JARVIS_GOOGLE_TOKEN"] = access
        return access


def disconnect() -> dict[str, Any]:
    """Revoke the JARVIS refresh token at Google before removing local state."""
    global _cached_access, _cached_until
    refresh = (os.getenv("JARVIS_GOOGLE_REFRESH_TOKEN") or chaves.ler_valor("JARVIS_GOOGLE_REFRESH_TOKEN")).strip()
    if not refresh:
        return {"connected": False, "message": "Nenhum refresh token do JARVIS estava salvo."}
    request = urllib.request.Request(
        "https://oauth2.googleapis.com/revoke",
        data=urllib.parse.urlencode({"token": refresh}).encode("ascii"),
        headers={"Content-Type": "application/x-www-form-urlencoded"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=20):
            pass
    except Exception as exc:
        raise GoogleOAuthError(f"O Google não confirmou a revogação ({type(exc).__name__}); mantive a configuração local.") from exc
    text = chaves.definir(chaves._texto_atual(), "JARVIS_GOOGLE_REFRESH_TOKEN", "")
    path = chaves.gravar(text)
    try:
        os.chmod(path, 0o600)
    except OSError:
        pass
    os.environ.pop("JARVIS_GOOGLE_REFRESH_TOKEN", None)
    os.environ.pop("JARVIS_GOOGLE_TOKEN", None)
    with _lock:
        _cached_access = ""
        _cached_until = 0.0
    return {"connected": False, "message": "Acesso do JARVIS revogado no Google; refresh token apagado do .env local."}
