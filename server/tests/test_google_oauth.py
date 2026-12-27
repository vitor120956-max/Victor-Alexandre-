from __future__ import annotations

import os
import time
from urllib.parse import parse_qs, urlsplit

from server import google_oauth
from server import google_cloud_oauth_setup
from server import chaves


def test_authorization_url_uses_pkce_and_broad_google_workspace_scopes():
    url = google_oauth.authorization_url("client-id", "http://127.0.0.1:1234/oauth2callback", "state-x", "verifier-x")
    params = parse_qs(urlsplit(url).query)
    import base64, hashlib
    expected = base64.urlsafe_b64encode(hashlib.sha256(b"verifier-x").digest()).decode().rstrip("=")
    assert params["state"] == ["state-x"]
    assert params["scope"] == [google_oauth.SCOPE]
    assert set(google_oauth.SCOPE.split()) == {
        "https://www.googleapis.com/auth/drive",
        "https://mail.google.com/",
        "https://www.googleapis.com/auth/calendar",
        "https://www.googleapis.com/auth/documents",
        "https://www.googleapis.com/auth/spreadsheets",
        "https://www.googleapis.com/auth/presentations",
    }
    assert params["code_challenge_method"] == ["S256"]
    assert params["code_challenge"] == [expected]
    assert params["access_type"] == ["offline"]
    assert params["prompt"] == ["consent"]


def test_configure_client_id_saves_public_id_to_local_env(tmp_path, monkeypatch):
    env_path = tmp_path / ".env"
    env_path.write_text("KEEP_ME=1\n", encoding="utf-8")
    monkeypatch.setattr(chaves, "ENV_CAMINHO", env_path)
    monkeypatch.delenv("JARVIS_GOOGLE_CLIENT_ID", raising=False)
    result = google_oauth.configure_client_id("123456789012-abcDEF.apps.googleusercontent.com")
    assert result["configured"] is True
    assert "JARVIS_GOOGLE_CLIENT_ID=123456789012-abcDEF.apps.googleusercontent.com" in env_path.read_text(encoding="utf-8")
    assert "KEEP_ME=1" in env_path.read_text(encoding="utf-8")
    monkeypatch.delenv("JARVIS_GOOGLE_CLIENT_ID", raising=False)


def test_configure_client_id_rejects_bad_id_and_refuses_client_swap_with_refresh(tmp_path, monkeypatch):
    import pytest
    env_path = tmp_path / ".env"
    env_path.write_text("JARVIS_GOOGLE_CLIENT_ID=123456789012-old.apps.googleusercontent.com\nJARVIS_GOOGLE_REFRESH_TOKEN=refresh-test\n", encoding="utf-8")
    monkeypatch.setattr(chaves, "ENV_CAMINHO", env_path)
    monkeypatch.delenv("JARVIS_GOOGLE_CLIENT_ID", raising=False)
    monkeypatch.delenv("JARVIS_GOOGLE_REFRESH_TOKEN", raising=False)
    with pytest.raises(google_oauth.GoogleOAuthError):
        google_oauth.configure_client_id("not-an-oauth-client-id")
    monkeypatch.setenv("JARVIS_GOOGLE_CLIENT_ID", "123456789012-old.apps.googleusercontent.com")
    monkeypatch.setenv("JARVIS_GOOGLE_REFRESH_TOKEN", "refresh-test")
    with pytest.raises(google_oauth.GoogleOAuthError, match="Revogue"):
        google_oauth.configure_client_id("123456789012-new.apps.googleusercontent.com")
    monkeypatch.delenv("JARVIS_GOOGLE_CLIENT_ID", raising=False)
    monkeypatch.delenv("JARVIS_GOOGLE_REFRESH_TOKEN", raising=False)


def test_cloud_project_id_is_validated_and_active_project_is_detected(monkeypatch):
    import pytest
    assert google_cloud_oauth_setup.validar_project_id("jarvis-project-123") == "jarvis-project-123"
    with pytest.raises(google_cloud_oauth_setup.GoogleCloudSetupError):
        google_cloud_oauth_setup.validar_project_id("wrong project")
    monkeypatch.setattr(google_cloud_oauth_setup.chrome_cdp, "alvos", lambda _port: [
        {"url": "https://console.cloud.google.com/auth/clients?project=jarvis-project-123"}
    ])
    assert google_cloud_oauth_setup._selected_project_id() == "jarvis-project-123"


def test_cloud_provision_creates_desktop_client_and_saves_id(tmp_path, monkeypatch):
    env_path = tmp_path / ".env"
    env_path.write_text("KEEP_ME=1\n", encoding="utf-8")
    monkeypatch.setattr(chaves, "ENV_CAMINHO", env_path)
    monkeypatch.delenv("JARVIS_GOOGLE_CLIENT_ID", raising=False)
    monkeypatch.delenv("JARVIS_GOOGLE_REFRESH_TOKEN", raising=False)

    class SessionFake:
        def __init__(self):
            self.route = ""
            self.created = False
        def chamar(self, method, params=None):
            if method == "Page.navigate":
                self.route = params["url"]
                return {}
            return {}
        def javascript(self, _expression, **_kwargs):
            if self.created:
                body = "Client ID 123456789012-abcDEF.apps.googleusercontent.com"
            elif "/auth/clients/create" in self.route:
                body = "Desktop app Name Create"
            else:
                body = "OAuth clients"
            return {"url": self.route, "text": body, "ready": "complete"}
        def fechar(self):
            pass

    session = SessionFake()
    monkeypatch.setattr(google_cloud_oauth_setup.chrome_cdp, "porta_aberta", lambda _port: True)
    monkeypatch.setattr(google_cloud_oauth_setup.chrome_cdp, "alvos", lambda _port: [{"url": "https://console.cloud.google.com/auth/clients?project=jarvis-project-123"}])
    monkeypatch.setattr(google_cloud_oauth_setup.chrome_cdp, "Sessao", lambda *_a, **_k: session)
    monkeypatch.setattr(google_cloud_oauth_setup, "_enable_api", lambda *_a, **_k: None)
    def fake_eval(_session, source, *args):
        if source == google_cloud_oauth_setup._JS_FILL:
            return True
        if source == google_cloud_oauth_setup._JS_CLICK and args == ("Desktop app",):
            return True
        if source == google_cloud_oauth_setup._JS_CLICK and args == ("Create",):
            session.created = True
            return True
        return False
    monkeypatch.setattr(google_cloud_oauth_setup, "_eval", fake_eval)

    result = google_cloud_oauth_setup.create_desktop_client("jarvis-project-123", timeout_seconds=60)
    assert result["created"] is True
    assert "JARVIS_GOOGLE_CLIENT_ID=123456789012-abcDEF.apps.googleusercontent.com" in env_path.read_text(encoding="utf-8")
    assert "KEEP_ME=1" in env_path.read_text(encoding="utf-8")
    monkeypatch.delenv("JARVIS_GOOGLE_CLIENT_ID", raising=False)


def test_save_refresh_token_persists_only_to_local_env_with_restricted_posix_mode(tmp_path, monkeypatch):
    env_path = tmp_path / ".env"
    env_path.write_text("KEEP_ME=1\n", encoding="utf-8")
    monkeypatch.setattr(chaves, "ENV_CAMINHO", env_path)
    google_oauth._save_refresh_token("client-id", "refresh-secret-test")
    saved = env_path.read_text(encoding="utf-8")
    assert "KEEP_ME=1" in saved
    assert "JARVIS_GOOGLE_CLIENT_ID=client-id" in saved
    assert "JARVIS_GOOGLE_REFRESH_TOKEN=refresh-secret-test" in saved
    if os.name == "posix":
        assert env_path.stat().st_mode & 0o777 == 0o600
    assert os.environ["JARVIS_GOOGLE_REFRESH_TOKEN"] == "refresh-secret-test"
    monkeypatch.delenv("JARVIS_GOOGLE_REFRESH_TOKEN", raising=False)
    monkeypatch.delenv("JARVIS_GOOGLE_CLIENT_ID", raising=False)


def test_refresh_access_token_from_local_refresh_token_without_exposing_it(tmp_path, monkeypatch):
    env_path = tmp_path / ".env"
    env_path.write_text("JARVIS_GOOGLE_REFRESH_TOKEN=refresh-test\nJARVIS_GOOGLE_CLIENT_ID=client-test\n", encoding="utf-8")
    monkeypatch.setattr(chaves, "ENV_CAMINHO", env_path)
    monkeypatch.delenv("JARVIS_GOOGLE_TOKEN", raising=False)
    monkeypatch.delenv("JARVIS_GOOGLE_REFRESH_TOKEN", raising=False)
    monkeypatch.setenv("JARVIS_GOOGLE_CLIENT_ID", "client-test")
    calls = []
    def fake_post(url, form):
        calls.append((url, form.copy()))
        return {"access_token": "access-test", "expires_in": 3600}
    monkeypatch.setattr(google_oauth, "_post_form", fake_post)
    monkeypatch.setattr(google_oauth, "_cached_access", "")
    monkeypatch.setattr(google_oauth, "_cached_until", 0.0)
    assert google_oauth.access_token() == "access-test"
    assert calls[0][1] == {"client_id": "client-test", "refresh_token": "refresh-test", "grant_type": "refresh_token"}
    assert google_oauth.access_token() == "access-test"
    assert len(calls) == 1
    monkeypatch.delenv("JARVIS_GOOGLE_CLIENT_ID", raising=False)
    monkeypatch.delenv("JARVIS_GOOGLE_TOKEN", raising=False)
    monkeypatch.delenv("JARVIS_GOOGLE_REFRESH_TOKEN", raising=False)
    monkeypatch.setattr(google_oauth, "_cached_access", "")
    monkeypatch.setattr(google_oauth, "_cached_until", 0.0)


def test_legacy_access_token_works_without_client_registration(monkeypatch):
    monkeypatch.delenv("JARVIS_GOOGLE_REFRESH_TOKEN", raising=False)
    monkeypatch.delenv("JARVIS_GOOGLE_CLIENT_ID", raising=False)
    monkeypatch.setenv("JARVIS_GOOGLE_TOKEN", "legacy-access")
    monkeypatch.setattr(google_oauth, "_cached_access", "")
    monkeypatch.setattr(google_oauth, "_cached_until", 0.0)
    assert google_oauth.access_token() == "legacy-access"
    monkeypatch.delenv("JARVIS_GOOGLE_TOKEN", raising=False)


def test_connect_loopback_pkce_callback_stores_refresh_without_returning_tokens(tmp_path, monkeypatch):
    import threading
    from urllib.parse import parse_qs, urlsplit

    env_path = tmp_path / ".env"
    env_path.write_text("", encoding="utf-8")
    monkeypatch.setattr(chaves, "ENV_CAMINHO", env_path)
    monkeypatch.setenv("JARVIS_GOOGLE_CLIENT_ID", "client-test")
    monkeypatch.delenv("JARVIS_GOOGLE_REFRESH_TOKEN", raising=False)
    monkeypatch.setattr(google_oauth, "_cached_access", "")
    monkeypatch.setattr(google_oauth, "_cached_until", 0.0)
    form_seen = []
    monkeypatch.setattr(google_oauth, "_post_form", lambda url, form: (form_seen.append((url, form.copy())) or {"access_token": "access-test", "refresh_token": "refresh-test", "expires_in": 3600}))

    def fake_browser(url, **_kwargs):
        params = parse_qs(urlsplit(url).query)
        redirect = params["redirect_uri"][0]
        state = params["state"][0]
        def send_callback():
            import urllib.request
            with urllib.request.urlopen(f"{redirect}?code=auth-code-test&state={state}", timeout=5):
                pass
        threading.Thread(target=send_callback, daemon=True).start()
        return True

    monkeypatch.setattr(google_oauth.webbrowser, "open", fake_browser)
    result = google_oauth.connect(timeout_seconds=30)
    assert result["connected"] is True
    assert "access-test" not in str(result) and "refresh-test" not in str(result)
    assert "JARVIS_GOOGLE_REFRESH_TOKEN=refresh-test" in env_path.read_text(encoding="utf-8")
    assert form_seen[0][1]["code"] == "auth-code-test"
    assert form_seen[0][1]["grant_type"] == "authorization_code"
    assert form_seen[0][1]["code_verifier"]
    assert urlsplit(form_seen[0][1]["redirect_uri"]).hostname == "127.0.0.1"
    monkeypatch.delenv("JARVIS_GOOGLE_CLIENT_ID", raising=False)
    monkeypatch.delenv("JARVIS_GOOGLE_REFRESH_TOKEN", raising=False)
    monkeypatch.delenv("JARVIS_GOOGLE_TOKEN", raising=False)


def test_disconnect_revokes_and_removes_refresh_token(tmp_path, monkeypatch):
    env_path = tmp_path / ".env"
    env_path.write_text("JARVIS_GOOGLE_CLIENT_ID=client-test\nJARVIS_GOOGLE_REFRESH_TOKEN=refresh-test\n", encoding="utf-8")
    monkeypatch.setattr(chaves, "ENV_CAMINHO", env_path)
    monkeypatch.setenv("JARVIS_GOOGLE_REFRESH_TOKEN", "refresh-test")
    monkeypatch.setenv("JARVIS_GOOGLE_TOKEN", "access-test")
    class Response:
        def __enter__(self): return self
        def __exit__(self, *_args): return None
    seen = []
    monkeypatch.setattr(google_oauth.urllib.request, "urlopen", lambda request, timeout: (seen.append(request.full_url) or Response()))
    result = google_oauth.disconnect()
    assert result["connected"] is False
    assert seen == ["https://oauth2.googleapis.com/revoke"]
    assert "JARVIS_GOOGLE_REFRESH_TOKEN=" in env_path.read_text(encoding="utf-8")
    assert "JARVIS_GOOGLE_CLIENT_ID=client-test" in env_path.read_text(encoding="utf-8")
    assert not os.environ.get("JARVIS_GOOGLE_REFRESH_TOKEN")
    assert not os.environ.get("JARVIS_GOOGLE_TOKEN")


def test_termux_uses_android_url_bridge_for_oauth_callback(tmp_path, monkeypatch):
    import threading

    env_path = tmp_path / ".env"
    env_path.write_text("", encoding="utf-8")
    monkeypatch.setattr(chaves, "ENV_CAMINHO", env_path)
    monkeypatch.setenv("JARVIS_GOOGLE_CLIENT_ID", "123456789012-abcDEF.apps.googleusercontent.com")
    monkeypatch.setenv("JARVIS_TERMUX", "1")
    monkeypatch.delenv("JARVIS_GOOGLE_REFRESH_TOKEN", raising=False)
    monkeypatch.setattr(google_oauth, "_cached_access", "")
    monkeypatch.setattr(google_oauth, "_cached_until", 0.0)
    opened = []

    def open_android(url):
        opened.append(url)
        params = parse_qs(urlsplit(url).query)
        redirect = params["redirect_uri"][0]
        state = params["state"][0]
        def send_callback():
            import urllib.request
            with urllib.request.urlopen(f"{redirect}?code=android-auth-code&state={state}", timeout=5):
                pass
        threading.Thread(target=send_callback, daemon=True).start()
        return True

    monkeypatch.setattr(google_cloud_oauth_setup, "termux_open_url", open_android)
    monkeypatch.setattr(google_cloud_oauth_setup, "open_in_controlled_chrome", lambda _url: False)
    monkeypatch.setattr(google_oauth.webbrowser, "open", lambda *_a, **_k: (_ for _ in ()).throw(AssertionError("Termux must not call desktop webbrowser")))
    monkeypatch.setattr(google_oauth, "_post_form", lambda _url, form: {"access_token": "android-access", "refresh_token": "android-refresh", "expires_in": 3600})

    result = google_oauth.connect(timeout_seconds=30)
    assert result["connected"] is True
    assert opened and urlsplit(opened[0]).hostname == "accounts.google.com"
    assert "JARVIS_GOOGLE_REFRESH_TOKEN=android-refresh" in env_path.read_text(encoding="utf-8")
    monkeypatch.delenv("JARVIS_GOOGLE_CLIENT_ID", raising=False)
    monkeypatch.delenv("JARVIS_GOOGLE_REFRESH_TOKEN", raising=False)
    monkeypatch.delenv("JARVIS_TERMUX", raising=False)


def test_termux_client_creation_opens_console_and_reports_ui_handoff(monkeypatch):
    monkeypatch.setenv("JARVIS_TERMUX", "1")
    opened = []
    monkeypatch.setattr(google_cloud_oauth_setup, "termux_open_url", lambda url: (opened.append(url) or True))
    import pytest
    with pytest.raises(google_cloud_oauth_setup.GoogleCloudSetupError, match="Termux não automatiza"):
        google_cloud_oauth_setup.create_desktop_client("jarvis-project-123")
    assert opened and urlsplit(opened[0]).hostname == "console.cloud.google.com"
    monkeypatch.delenv("JARVIS_TERMUX", raising=False)


def test_google_urls_android_allowlist_rejects_non_google_and_custom_ports():
    permitted = "https://accounts.google.com/o/oauth2/v2/auth?client_id=public"
    assert google_cloud_oauth_setup._url_google_permitida(permitted)
    assert google_cloud_oauth_setup._url_google_permitida("https://console.cloud.google.com/auth/clients")
    assert not google_cloud_oauth_setup._url_google_permitida("https://evil.example/collect")
    assert not google_cloud_oauth_setup._url_google_permitida("https://accounts.google.com:444/path")
    assert not google_cloud_oauth_setup._url_google_permitida("https://user@accounts.google.com/path")
    assert not google_cloud_oauth_setup._url_google_permitida("http://accounts.google.com/path")


def test_android_integrado_bridge_calls_main_activity_only_for_allowlisted_urls(monkeypatch):
    import sys
    import types

    calls = []
    class FakeActivity:
        @staticmethod
        def abrirUrlGoogle(url):
            calls.append(url)
            return True

    fake_java = types.ModuleType("java")
    fake_java.jclass = lambda name: (calls.append(name) or FakeActivity)
    monkeypatch.setitem(sys.modules, "java", fake_java)
    assert google_cloud_oauth_setup.android_integrado_open_url("https://accounts.google.com/auth")
    assert calls == ["com.vitoralexandre.jarvis.MainActivity", "https://accounts.google.com/auth"]
    assert not google_cloud_oauth_setup.android_integrado_open_url("https://evil.example/steal")


def test_android_integrado_cria_projeto_e_recebe_id_gerado_pelo_google(monkeypatch):
    import sys
    import types

    calls = []
    class FakeAccessibility:
        @staticmethod
        def iniciarCriacaoProjetoGoogle(name):
            calls.append(("start", name))
            return True

        @staticmethod
        def estadoCriacaoProjetoGoogle():
            return '{"status":"complete","message":"created","project_id":"jarvis-workspace-123","diagnostics":"stage=COMPLETE;outcome=CONFIRMED;elapsed_ms=120;counts=poll_ticks:2;trace=URL_OPEN:ACCEPTED@10x1|ACCESSIBILITY_FIELD:UNIQUE@100x1"}'

        @staticmethod
        def registrarResultadoAberturaGoogle(opened):
            calls.append(("open_result", opened))

        @staticmethod
        def cancelarCriacaoProjetoGoogle():
            calls.append(("cancel",))

    class FakeActivity:
        @staticmethod
        def abrirUrlGoogle(url):
            calls.append(("open", url))
            return True

    fake_java = types.ModuleType("java")
    fake_java.jclass = lambda name: FakeAccessibility if name.endswith("JarvisAccessibilityService") else FakeActivity
    monkeypatch.setitem(sys.modules, "java", fake_java)

    project_id = google_cloud_oauth_setup.android_integrado_criar_projeto("JARVIS Workspace", timeout_seconds=60)
    assert project_id == "jarvis-workspace-123"
    assert ("start", "JARVIS Workspace") in calls
    assert ("open", "https://console.cloud.google.com/projectcreate") in calls
    assert ("open_result", True) in calls
    assert ("cancel",) in calls


def test_android_diagnostic_is_allowlisted_and_appended_to_failure_report():
    safe_state = {
        "diagnostics": "stage=OCR_MATCH;outcome=NOT_MATCHED;elapsed_ms=2100;counts=ocr_labels:1,ocr_values:0;trace=CREATE_FORM:DETECTED@200x1|OCR_MATCH:NOT_MATCHED@2100x1"
    }
    reported = google_cloud_oauth_setup._com_diagnostico_local("Campo não confirmado; parei sem preencher.", safe_state)
    assert "stage=OCR_MATCH" in reported
    assert "senhas, códigos MFA, tokens e cookies não são registrados" in reported

    unsafe_state = {"diagnostics": "field_text=Nome do projeto"}
    assert google_cloud_oauth_setup._com_diagnostico_local("Falha segura.", unsafe_state) == "Falha segura."


def test_android_integrado_inclui_diagnostico_nativo_na_falha_final(monkeypatch):
    import sys
    import types
    import pytest

    class FakeAccessibility:
        @staticmethod
        def iniciarCriacaoProjetoGoogle(_name):
            return True

        @staticmethod
        def registrarResultadoAberturaGoogle(_opened):
            pass

        @staticmethod
        def estadoCriacaoProjetoGoogle():
            return '{"status":"error","message":"Campo não localizado; parei sem digitar nem clicar.","diagnostics":"stage=OCR_MATCH;outcome=NOT_MATCHED;elapsed_ms=2100;counts=ocr_labels:1,ocr_values:0;trace=CREATE_FORM:DETECTED@200x1|OCR_MATCH:NOT_MATCHED@2100x1"}'

        @staticmethod
        def cancelarCriacaoProjetoGoogle():
            return True

    fake_java = types.ModuleType("java")
    fake_java.jclass = lambda _name: FakeAccessibility
    monkeypatch.setitem(sys.modules, "java", fake_java)
    monkeypatch.setattr(google_cloud_oauth_setup, "android_integrado_open_url", lambda _url: True)

    with pytest.raises(google_cloud_oauth_setup.GoogleCloudSetupError) as error:
        google_cloud_oauth_setup.android_integrado_criar_projeto("JARVIS Workspace", timeout_seconds=60)
    assert "stage=OCR_MATCH" in str(error.value)
    assert "ocr_labels:1,ocr_values:0" in str(error.value)
    assert "senhas, códigos MFA, tokens e cookies não são registrados" in str(error.value)


def test_diagnostico_local_classifica_falha_de_localizacao_do_campo():
    estado = {
        "diagnostics": "stage=ERROR;outcome=FAILED;elapsed_ms=2100;counts=accessibility_labels:0;trace=CREATE_FORM:DETECTED@200x1|ACCESSIBILITY_FIELD:NONE@900x3|OCR_MATCH:NOT_MATCHED@2100x1|ERROR:FAILED@2100x1"
    }
    assert "Acessibilidade e OCR não encontraram" in google_cloud_oauth_setup._analisar_diagnostico_local(estado)


def test_diagnostico_de_conclusao_inclui_texto_aprovado_e_localizacao_do_arquivo():
    estado = {
        "diagnostics": "stage=ERROR;outcome=FAILED;elapsed_ms=2100;counts=ocr_labels:1;trace=CREATE_FORM:DETECTED@200x1|OCR_MATCH:NOT_MATCHED@2100x1|ERROR:FAILED@2100x1",
        "diagnostics_file": "/data/user/0/app/files/google-project-diagnostics.json",
        "screen_text": "Google Cloud Console\\nNew Project\\nProject name",
        "project_name_value": "JARVIS Workspace",
        "resource_ids": ["com.google:id/project-name"],
    }
    resposta = google_cloud_oauth_setup._com_diagnostico_local("Parei sem clicar.", estado)
    assert "/api/google-cloud/diagnostico/relatorio" in resposta
    assert "Google Cloud Console" not in resposta
    assert "JARVIS Workspace" not in resposta
    assert "com.google:id/project-name" not in resposta
    assert "limpeza programada para 24 h" in resposta
    assert "não são registrados" in resposta


def test_relatorio_local_retorna_memoria_temporaria_se_servico_cair(monkeypatch):
    import sys
    import types

    monkeypatch.setenv("JARVIS_ANDROID_APP", "1")
    google_cloud_oauth_setup._DIAGNOSTICO_MEMORIA.clear()
    google_cloud_oauth_setup._DIAGNOSTICO_MEMORIA_EXPIRA_EM = 0.0
    class FakeAccessibility:
        response = '{"status":"error","diagnostics":"stage=ERROR;outcome=FAILED","screen_text":"texto Cloud local","project_name_value":"Projeto Demo","resource_ids":["com.google:id/project-name"]}'

        @classmethod
        def estadoCriacaoProjetoGoogle(cls):
            return cls.response

    fake_java = types.ModuleType("java")
    fake_java.jclass = lambda _name: FakeAccessibility
    monkeypatch.setitem(sys.modules, "java", fake_java)
    initial = google_cloud_oauth_setup.android_integrado_relatorio_local()
    assert initial["screen_text"] == "texto Cloud local"

    FakeAccessibility.response = '{"status":"unavailable","message":"serviço desconectado"}'
    disconnected = google_cloud_oauth_setup.android_integrado_relatorio_local()
    assert disconnected["project_name_value"] == "Projeto Demo"
    assert disconnected["resource_ids"] == ["com.google:id/project-name"]

    google_cloud_oauth_setup._DIAGNOSTICO_MEMORIA_EXPIRA_EM = time.time() - 1
    expired = google_cloud_oauth_setup.android_integrado_relatorio_local()
    assert expired["status"] == "unavailable"
    assert expired["screen_text"] == ""
    assert google_cloud_oauth_setup._DIAGNOSTICO_MEMORIA == {}


def test_status_live_nao_expoe_texto_de_tela_ao_endpoint_de_narracao(monkeypatch):
    import sys
    import types

    monkeypatch.setenv("JARVIS_ANDROID_APP", "1")
    class FakeAccessibility:
        @staticmethod
        def estadoCriacaoProjetoGoogle():
            return '{"status":"filling_project_name","message":"Aguardando campo","diagnostics":"stage=OCR_MATCH;outcome=NOT_MATCHED;elapsed_ms=500;counts=ocr_labels:0;trace=OCR_MATCH:NOT_MATCHED@500x1","screen_text":"privado visible"}'

    fake_java = types.ModuleType("java")
    fake_java.jclass = lambda _name: FakeAccessibility
    monkeypatch.setitem(sys.modules, "java", fake_java)
    snapshot = google_cloud_oauth_setup.android_integrado_diagnostico_atual()
    assert snapshot["active"] is True
    assert snapshot["stage"] == "OCR_MATCH"
    assert "privado visible" not in str(snapshot)


def test_android_integrado_cancelar_provisionamento_sinaliza_servico(monkeypatch):
    import sys
    import types

    monkeypatch.setenv("JARVIS_ANDROID_APP", "1")
    calls = []

    class FakeAccessibility:
        @staticmethod
        def cancelarCriacaoProjetoGoogle():
            calls.append("cancel")
            return True

    fake_java = types.ModuleType("java")
    fake_java.jclass = lambda name: FakeAccessibility
    monkeypatch.setitem(sys.modules, "java", fake_java)

    assert google_cloud_oauth_setup.cancelar_criacao_projeto_android() == {
        "cancelled": True,
        "reason": "cancel_requested",
    }
    assert calls == ["cancel"]


def test_cancelamento_google_android_fora_do_apk_e_noop(monkeypatch):
    monkeypatch.delenv("JARVIS_ANDROID_APP", raising=False)
    assert google_cloud_oauth_setup.cancelar_criacao_projeto_android() == {
        "cancelled": False,
        "reason": "not_android_integrated",
    }


def test_rota_diagnostico_google_cloud_e_local_e_nao_expoe_conteudo_da_tela(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient
    from server import app as app_mod
    from server.skill_registry import build_registry

    monkeypatch.setenv("JARVIS_ANDROID_APP", "1")
    monkeypatch.setattr(google_cloud_oauth_setup, "android_integrado_diagnostico_atual", lambda: {
        "active": True, "status": "filling_project_name", "stage": "OCR_MATCH",
        "outcome": "NOT_MATCHED", "message": "Aguardando", "diagnostics": "stage=OCR_MATCH;outcome=NOT_MATCHED",
    })
    monkeypatch.setattr(google_cloud_oauth_setup, "android_integrado_relatorio_local", lambda: {
        "available": True, "screen_text": "Cloud page text", "project_name_value": "JARVIS Workspace",
    })
    app = app_mod.create_app(registry=build_registry(tmp_path / "files"), agente_root=tmp_path / "data")
    client = TestClient(app)
    resposta = client.get("/api/google-cloud/diagnostico", headers={"origin": "http://testserver"})
    assert resposta.status_code == 200
    assert resposta.json()["stage"] == "OCR_MATCH"
    assert "screen_text" not in resposta.json()
    relatorio = client.get("/api/google-cloud/diagnostico/relatorio", headers={"origin": "http://testserver"})
    assert relatorio.status_code == 200
    assert "no-store" in relatorio.headers["cache-control"]
    assert relatorio.json()["screen_text"] == "Cloud page text"
    negada = client.get("/api/google-cloud/diagnostico/relatorio", headers={"origin": "https://evil.example"})
    assert negada.status_code == 403


def test_rota_cancelar_agente_chama_cancelamento_da_ponte(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient
    from server import app as app_mod
    from server.skill_registry import build_registry

    monkeypatch.delenv("JARVIS_REQUIRE_INSTALL_TOKEN", raising=False)
    monkeypatch.setattr(google_cloud_oauth_setup, "cancelar_criacao_projeto_android", lambda: {
        "cancelled": True, "reason": "cancel_requested",
    })
    app = app_mod.create_app(registry=build_registry(tmp_path / "files"), agente_root=tmp_path / "data")
    resposta = TestClient(app).post("/api/agente/cancelar", headers={"origin": "http://testserver"}, json={})
    assert resposta.status_code == 200
    assert resposta.json() == {"ok": True, "result": {"cancelled": True, "reason": "cancel_requested"}}


def test_android_integrado_nao_cria_projeto_sem_acessibilidade(monkeypatch):
    import sys
    import types
    import pytest

    class FakeAccessibility:
        @staticmethod
        def iniciarCriacaoProjetoGoogle(_name):
            return False

    fake_java = types.ModuleType("java")
    fake_java.jclass = lambda _name: FakeAccessibility
    monkeypatch.setitem(sys.modules, "java", fake_java)

    with pytest.raises(google_cloud_oauth_setup.GoogleCloudSetupError, match="Ative o Serviço de Acessibilidade"):
        google_cloud_oauth_setup.android_integrado_criar_projeto("JARVIS Workspace", timeout_seconds=60)


def test_android_integrado_uses_native_bridge_for_oauth_callback(tmp_path, monkeypatch):
    import threading

    env_path = tmp_path / ".env"
    env_path.write_text("", encoding="utf-8")
    monkeypatch.setattr(chaves, "ENV_CAMINHO", env_path)
    monkeypatch.setenv("JARVIS_GOOGLE_CLIENT_ID", "123456789012-abcDEF.apps.googleusercontent.com")
    monkeypatch.setenv("JARVIS_ANDROID_APP", "1")
    monkeypatch.delenv("JARVIS_TERMUX", raising=False)
    monkeypatch.delenv("JARVIS_GOOGLE_REFRESH_TOKEN", raising=False)
    monkeypatch.setattr(google_oauth, "_cached_access", "")
    monkeypatch.setattr(google_oauth, "_cached_until", 0.0)
    opened = []

    def open_android(url):
        opened.append(url)
        params = parse_qs(urlsplit(url).query)
        redirect = params["redirect_uri"][0]
        state = params["state"][0]

        def send_callback():
            import urllib.request
            with urllib.request.urlopen(f"{redirect}?code=apk-auth-code&state={state}", timeout=5):
                pass

        threading.Thread(target=send_callback, daemon=True).start()
        return True

    monkeypatch.setattr(google_cloud_oauth_setup, "android_integrado_open_url", open_android)
    monkeypatch.setattr(google_cloud_oauth_setup, "open_in_controlled_chrome", lambda _url: (_ for _ in ()).throw(AssertionError("APK must not use desktop CDP")))
    monkeypatch.setattr(google_oauth.webbrowser, "open", lambda *_a, **_k: (_ for _ in ()).throw(AssertionError("APK must use Android native bridge")))
    monkeypatch.setattr(google_oauth, "_post_form", lambda _url, form: {"access_token": "apk-access", "refresh_token": "apk-refresh", "expires_in": 3600})

    result = google_oauth.connect(timeout_seconds=30)
    assert result["connected"] is True
    assert opened and urlsplit(opened[0]).hostname == "accounts.google.com"
    assert "JARVIS_GOOGLE_REFRESH_TOKEN=apk-refresh" in env_path.read_text(encoding="utf-8")
    monkeypatch.delenv("JARVIS_ANDROID_APP", raising=False)
    monkeypatch.delenv("JARVIS_GOOGLE_CLIENT_ID", raising=False)
    monkeypatch.delenv("JARVIS_GOOGLE_REFRESH_TOKEN", raising=False)


def test_android_integrado_client_setup_hands_console_to_user(monkeypatch):
    import pytest
    monkeypatch.setenv("JARVIS_ANDROID_APP", "1")
    monkeypatch.delenv("JARVIS_TERMUX", raising=False)
    opened = []
    monkeypatch.setattr(google_cloud_oauth_setup, "android_integrado_open_url", lambda url: (opened.append(url) or True))
    with pytest.raises(google_cloud_oauth_setup.GoogleCloudSetupError, match="servidor embutido do APK não automatiza"):
        google_cloud_oauth_setup.create_desktop_client("jarvis-project-123")
    assert opened and urlsplit(opened[0]).hostname == "console.cloud.google.com"
    monkeypatch.delenv("JARVIS_ANDROID_APP", raising=False)
