"""Tenants / console users / tenant-scoped console activity."""

from __future__ import annotations

from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app.guard.store import ALLOW, Decision, STORE
from app.main import app
from app.security.operator_auth import hash_password


def test_env_user_tenant_map_scopes_console(monkeypatch):
    monkeypatch.setenv("AGENTOPS_DASHBOARD_AUTH", "on")
    monkeypatch.setenv("AGENTOPS_GUARD_DURABLE", "off")
    pw = "a sufficiently long password"
    monkeypatch.setenv("AGENTOPS_DASHBOARD_USERS", f"scoped:{hash_password(pw)}")
    monkeypatch.setenv("AGENTOPS_DASHBOARD_USER_TENANTS", "scoped:tenant-alpha")
    monkeypatch.setenv("AGENTOPS_DASHBOARD_SESSION_SECRET", "x" * 48)
    STORE.clear()
    STORE.add(
        Decision("d-a", "tenant-alpha", "k", "a", "sdk", "x:y", "r", "", False, ALLOW, "ok", "t")
    )
    STORE.add(
        Decision("d-b", "tenant-beta", "k", "a", "sdk", "x:y", "r", "", False, ALLOW, "ok", "t")
    )

    c = TestClient(app)
    assert c.post("/api/v1/console/login", json={"username": "scoped", "password": pw}).status_code == 200
    me = c.get("/api/v1/console/me").json()
    assert me["tenant_id"] == "tenant-alpha" and me["role"] == "admin"
    activity = c.get("/api/v1/guard/console/activity").json()
    assert activity["tenant_id"] == "tenant-alpha"
    ids = {d["decision_id"] for d in activity["decisions"]}
    assert "d-a" in ids and "d-b" not in ids


def test_db_tenant_user_roundtrip():
    from sqlalchemy import text

    from app.db.config import create_runtime_engine
    from app.security.tenancy import lookup_operator, upsert_console_user

    try:
        engine = create_runtime_engine()
        with engine.connect() as conn:
            conn.execute(text("SELECT 1 FROM public.console_users WHERE false"))
    except Exception as exc:  # noqa: BLE001
        pytest.skip(f"tenancy tables / runtime DB not available: {exc}")

    tenant = f"tenant-step2-{uuid4().hex[:8]}"
    username = f"u{uuid4().hex[:8]}"
    hashed = hash_password("a sufficiently long password")
    op = upsert_console_user(username, hashed, tenant_id=tenant, role="reviewer", tenant_name="Step2 Co")
    assert op.tenant_id == tenant and op.role == "reviewer"
    found = lookup_operator(username)
    assert found is not None and found.tenant_id == tenant and found.password_hash == hashed
