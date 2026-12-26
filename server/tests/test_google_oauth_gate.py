from __future__ import annotations

import asyncio

import pytest

from server import google_oauth, skill_registry


def _registry(tmp_path):
    return skill_registry.build_registry(tmp_path)


def test_apk_oauth_connect_needs_skill_confirmation_but_not_global_action_flag(tmp_path, monkeypatch):
    """The embedded APK has no editable .env; its confirmed OAuth skill is the scoped gate."""
    monkeypatch.setenv("JARVIS_ANDROID_APP", "1")
    monkeypatch.delenv("JARVIS_ACOES", raising=False)
    monkeypatch.setattr(skill_registry.acoes_mod, "ligado", lambda: False)
    monkeypatch.setattr(google_oauth, "has_client_id", lambda: True)
    monkeypatch.setattr(google_oauth, "connect", lambda: {"connected": True})

    result = asyncio.run(_registry(tmp_path).execute("google.oauth_conectar", {"confirmed": True}))

    assert result == {"connected": True}


def test_apk_oauth_connect_without_confirmation_only_returns_preview(tmp_path, monkeypatch):
    monkeypatch.setenv("JARVIS_ANDROID_APP", "1")
    monkeypatch.delenv("JARVIS_ACOES", raising=False)
    monkeypatch.setattr(skill_registry.acoes_mod, "ligado", lambda: False)
    monkeypatch.setattr(
        google_oauth,
        "connect",
        lambda: pytest.fail("OAuth não pode iniciar sem confirmação da skill"),
    )

    result = asyncio.run(_registry(tmp_path).execute("google.oauth_conectar", {}))

    assert result["executado"] is False
    assert "confirmacao" in result


def test_pc_oauth_connect_still_requires_global_action_flag(tmp_path, monkeypatch):
    monkeypatch.delenv("JARVIS_ANDROID_APP", raising=False)
    monkeypatch.delenv("JARVIS_ACOES", raising=False)
    monkeypatch.setattr(skill_registry.acoes_mod, "ligado", lambda: False)

    with pytest.raises(skill_registry.SkillError, match="JARVIS_ACOES=1"):
        asyncio.run(_registry(tmp_path).execute("google.oauth_conectar", {"confirmed": True}))


def test_apk_oauth_disconnect_is_available_after_explicit_confirmation(tmp_path, monkeypatch):
    monkeypatch.setenv("JARVIS_ANDROID_APP", "1")
    monkeypatch.delenv("JARVIS_ACOES", raising=False)
    monkeypatch.setattr(skill_registry.acoes_mod, "ligado", lambda: False)
    monkeypatch.setattr(google_oauth, "disconnect", lambda: {"revoked": True})

    result = asyncio.run(_registry(tmp_path).execute("google.oauth_desconectar", {"confirmed": True}))

    assert result == {"revoked": True}
