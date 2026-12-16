"""Password reset + public status."""

from __future__ import annotations

from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from app.main import app


def test_status_json_and_page():
    c = TestClient(app)
    r = c.get("/api/v1/status")
    assert r.status_code in {200, 503}
    body = r.json()
    assert body["service"] == "agentops-runtime"
    assert "checks" in body
    page = c.get("/status")
    assert page.status_code in {200, 503}
    assert "AgentOps status" in page.text


def test_password_reset_roundtrip(monkeypatch):
    from app.security.password_reset import confirm_reset, request_reset
    from app.security.tenancy import ensure_tenant, upsert_console_user
    from app.security.operator_auth import hash_password, authenticate

    try:
        from app.db.config import create_migrator_engine

        engine = create_migrator_engine()
        with engine.begin() as conn:
            conn.execute(text("SET LOCAL ROLE agentops_db_owner"))
            conn.execute(text("SELECT 1 FROM public.password_reset_tokens WHERE false"))
    except Exception as exc:  # noqa: BLE001
        pytest.skip(f"password_reset_tokens not available: {exc}")

    monkeypatch.setenv("AGENTOPS_PASSWORD_RESET_RETURN_TOKEN", "on")
    tid = f"tenant-pw-{uuid4().hex[:8]}"
    user = f"pw{uuid4().hex[:8]}"
    ensure_tenant(tid)
    upsert_console_user(user, hash_password("old-password-12"), tenant_id=tid, role="admin")

    issued = request_reset(user)
    assert issued.get("ok") is True
    token = issued.get("token")
    assert token

    confirm_reset(token, "new-password-99")
    ok = authenticate(user, "new-password-99", "127.0.0.1")
    assert ok.username == user
    bad = authenticate(user, "old-password-12", "127.0.0.1")
    assert bad.username is None
