"""Launch hardening: HTTP rate limit + tenant export/wipe."""

from __future__ import annotations

from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from starlette.applications import Starlette
from starlette.responses import PlainTextResponse
from starlette.routing import Route

from app.security.rate_limit import RateLimitMiddleware


def test_rate_limit_middleware_trips():
    async def ok(_request):
        return PlainTextResponse("ok")

    app = Starlette(routes=[Route("/ping", ok)])
    app.add_middleware(RateLimitMiddleware, limit=3, window=60.0)
    client = TestClient(app)
    codes = [client.get("/ping").status_code for _ in range(5)]
    assert codes[:3] == [200, 200, 200]
    assert 429 in codes[3:]
    assert client.get("/ping").headers.get("retry-after")


def test_health_exempt_from_app_rate_limit(monkeypatch):
    monkeypatch.setenv("AGENTOPS_HTTP_RATE_LIMIT", "2")
    # Import after env so middleware reads limit at construction — main already built.
    # Hit /health many times on the real app; must stay 200.
    from app.main import app

    client = TestClient(app)
    for _ in range(8):
        r = client.get("/health")
        assert r.status_code == 200


def test_tenant_export_wipe_roundtrip():
    from sqlalchemy import text

    from app.db.config import create_runtime_engine
    from app.security import tenant_data
    from app.security.tenancy import ensure_tenant, upsert_console_user
    from app.security.operator_auth import hash_password

    try:
        engine = create_runtime_engine()
        with engine.connect() as conn:
            conn.execute(text("SELECT 1 FROM public.tenants WHERE false"))
    except Exception as exc:  # noqa: BLE001
        pytest.skip(f"tenants table not available: {exc}")

    tid = f"tenant-wipe-{uuid4().hex[:8]}"
    user = f"u{uuid4().hex[:8]}"
    ensure_tenant(tid, name="Wipe Test")
    upsert_console_user(user, hash_password("pw-test-1234"), tenant_id=tid, role="admin")

    package = tenant_data.export_tenant(tid, decision_limit=10)
    assert package["tenant"]["tenant_id"] == tid
    assert any(m["username"] == user for m in package["memberships"])
    assert "password" not in str(package).lower() or "password_hashes" in package["notes"]

    soft = tenant_data.soft_delete_tenant(tid)
    assert soft["status"] == "deleted"

    with pytest.raises(ValueError):
        tenant_data.wipe_tenant(tid, confirm="wrong")

    wiped = tenant_data.wipe_tenant(tid, confirm=tid)
    assert wiped["status"] == "wiped"
    assert wiped["deleted_rows"].get("tenant_memberships", 0) >= 1
