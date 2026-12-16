"""Public sign-up (tenant + admin)."""

from __future__ import annotations

from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from app.main import app


def test_signup_disabled_by_default(monkeypatch):
    monkeypatch.setenv("AGENTOPS_PUBLIC_SIGNUP", "off")
    c = TestClient(app)
    assert c.get("/api/v1/console/signup/enabled").json()["enabled"] is False
    r = c.post(
        "/api/v1/console/signup",
        json={
            "company_name": "Acme",
            "username": "adminx",
            "password": "password-twelve",
        },
    )
    assert r.status_code == 404
    assert c.get("/signup").status_code == 404


def test_signup_creates_tenant_and_admin(monkeypatch):
    try:
        from app.db.config import create_migrator_engine

        engine = create_migrator_engine()
        with engine.begin() as conn:
            conn.execute(text("SET LOCAL ROLE agentops_db_owner"))
            conn.execute(text("SELECT 1 FROM public.tenants WHERE false"))
    except Exception as exc:  # noqa: BLE001
        pytest.skip(f"tenants not available: {exc}")

    monkeypatch.setenv("AGENTOPS_PUBLIC_SIGNUP", "on")
    company = f"Co {uuid4().hex[:6]}"
    user = f"su{uuid4().hex[:8]}"
    tid = f"tenant-su-{uuid4().hex[:8]}"
    c = TestClient(app)
    assert c.get("/api/v1/console/signup/enabled").json()["enabled"] is True
    r = c.post(
        "/api/v1/console/signup",
        json={
            "company_name": company,
            "username": user,
            "password": "password-twelve",
            "tenant_id": tid,
        },
    )
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["tenant_id"] == tid
    assert body["username"] == user
    assert body["role"] == "admin"
    # Duplicate username rejected
    r2 = c.post(
        "/api/v1/console/signup",
        json={
            "company_name": company + "2",
            "username": user,
            "password": "password-twelve",
            "tenant_id": f"{tid}-2",
        },
    )
    assert r2.status_code == 400
