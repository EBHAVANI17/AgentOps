"""DB API keys + per-tenant guard policy (production step 3)."""

from __future__ import annotations

from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app.guard.api_keys import authenticate_any, create_db_key, hash_key
from app.guard.policy_store import get_tenant_policy, upsert_tenant_policy
from app.main import app
from app.security.operator_auth import hash_password


def _require_db():
    try:
        from sqlalchemy import text

        from app.db.config import create_runtime_engine

        engine = create_runtime_engine()
        with engine.connect() as conn:
            conn.execute(text("SELECT 1 FROM public.agent_api_keys WHERE false"))
            conn.execute(text("SELECT 1 FROM public.tenant_guard_policies WHERE false"))
    except Exception as exc:  # noqa: BLE001
        pytest.skip(f"e2e5009 tables not available: {exc}")


def test_db_api_key_authenticate_and_revoke():
    from app.guard.api_keys import revoke_db_key
    from app.security.tenancy import ensure_tenant

    _require_db()
    tenant = f"tenant-keys-{uuid4().hex[:8]}"
    ensure_tenant(tenant)
    plaintext, meta = create_db_key(tenant_id=tenant, label=f"bot-{uuid4().hex[:6]}", roles=("agent",))
    found = authenticate_any(plaintext)
    assert found is not None and found.tenant_id == tenant and found.source == "db"
    assert found.key_hash == hash_key(plaintext)
    assert revoke_db_key(tenant, meta.label) is True
    assert authenticate_any(plaintext) is None


def test_tenant_policy_overrides_env(monkeypatch):
    monkeypatch.setenv("AGENTOPS_GUARD_DENY", "env-deny:")
    monkeypatch.setenv("AGENTOPS_GUARD_REQUIRE_APPROVAL", "critical:")
    _require_db()
    tenant = f"tenant-pol-{uuid4().hex[:8]}"
    from app.security.tenancy import ensure_tenant

    ensure_tenant(tenant)
    upsert_tenant_policy(
        tenant,
        deny_prefixes=["custom-deny:"],
        approval_required_prefixes=["high:"],
        allowed_regions=["ap-south-1"],
        updated_by="test",
    )
    policy = get_tenant_policy(tenant)
    assert policy.source == "db"
    assert policy.deny_prefixes == ("custom-deny:",)
    assert policy.approval_required_prefixes == ("high:",)
    assert policy.allowed_regions == ("ap-south-1",)


def test_console_create_key_and_policy(monkeypatch):
    from app.security.tenancy import upsert_console_user

    _require_db()
    monkeypatch.setenv("AGENTOPS_DASHBOARD_AUTH", "on")
    monkeypatch.setenv("AGENTOPS_DASHBOARD_SESSION_SECRET", "x" * 48)
    monkeypatch.setenv("AGENTOPS_DASHBOARD_USERS", "")
    monkeypatch.setenv("AGENTOPS_GUARD_DURABLE", "off")

    tenant = f"tenant-c3-{uuid4().hex[:8]}"
    username = f"adm{uuid4().hex[:6]}"
    pw = "a sufficiently long password"
    upsert_console_user(username, hash_password(pw), tenant_id=tenant, role="admin")

    c = TestClient(app)
    assert c.post("/api/v1/console/login", json={"username": username, "password": pw}).status_code == 200
    created = c.post("/api/v1/guard/console/keys", json={"label": "support-bot", "roles": ["agent"]})
    assert created.status_code == 200, created.text
    body = created.json()
    assert body["api_key"].startswith("aops_") and body["tenant_id"] == tenant
    assert authenticate_any(body["api_key"]) is not None

    put = c.put(
        "/api/v1/guard/console/policy",
        json={
            "deny_prefixes": ["blocked:"],
            "approval_required_prefixes": ["critical:"],
            "allowed_regions": ["eu-central-1"],
        },
    )
    assert put.status_code == 200 and put.json()["source"] == "db"
    got = c.get("/api/v1/guard/console/policy").json()
    assert got["deny_prefixes"] == ["blocked:"]


def test_db_key_works_without_env_keys(monkeypatch):
    """Regression: the runtime role can't count keys across tenants (RLS), so a server with
    only console-created keys used to answer 503 "No API keys are configured" to everyone."""
    from app.guard.api_keys import any_active_db_key
    from app.security.tenancy import ensure_tenant

    _require_db()
    if any_active_db_key() is None:
        pytest.skip("e2e5017 not available")
    monkeypatch.setenv("AGENTOPS_API_KEYS", "")
    monkeypatch.setenv("AGENTOPS_GUARD_DURABLE", "off")
    tenant = f"tenant-only-db-{uuid4().hex[:8]}"
    ensure_tenant(tenant)
    plaintext, _ = create_db_key(tenant_id=tenant, label=f"bot-{uuid4().hex[:6]}", roles=("agent",))
    assert any_active_db_key() is True
    c = TestClient(app)
    ok = c.post("/api/v1/guard/check", json={"agent_id": "a", "action": "data:analyze"},
                headers={"Authorization": f"Bearer {plaintext}"})
    assert ok.status_code == 200, ok.text
    bad = c.post("/api/v1/guard/check", json={"agent_id": "a", "action": "data:analyze"},
                 headers={"Authorization": "Bearer aops_wrong"})
    assert bad.status_code == 401
