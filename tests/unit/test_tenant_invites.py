"""Tenant invites create / preview / accept / revoke."""

from __future__ import annotations

from uuid import uuid4

import pytest
from sqlalchemy import text


def test_invite_create_preview_accept_revoke():
    from app.db.config import create_runtime_engine
    from app.security.invites import (
        accept_invite,
        create_invite,
        list_invites,
        preview_invite,
        revoke_invite,
    )
    from app.security.tenancy import ensure_tenant

    try:
        engine = create_runtime_engine()
        with engine.connect() as conn:
            conn.execute(text("SELECT 1 FROM public.tenant_invites WHERE false"))
    except Exception as exc:  # noqa: BLE001
        pytest.skip(f"tenant_invites not available: {exc}")

    tid = f"tenant-inv-{uuid4().hex[:8]}"
    ensure_tenant(tid, name="Invite Test")
    inv = create_invite(tid, role="reviewer", email="x@example.com", created_by="admin")
    assert inv.token
    preview = preview_invite(inv.token)
    assert preview["tenant_id"] == tid
    assert preview["role"] == "reviewer"

    listed = list_invites(tid)
    assert any(i["invite_id"] == str(inv.invite_id) for i in listed)

    user = f"u{uuid4().hex[:8]}"
    accepted = accept_invite(inv.token, user, "password-twelve")
    assert accepted["username"] == user
    assert accepted["tenant_id"] == tid
    assert accepted["role"] == "reviewer"

    with pytest.raises(LookupError):
        preview_invite(inv.token)

    inv2 = create_invite(tid, role="viewer", created_by="admin")
    assert revoke_invite(tid, str(inv2.invite_id)) is True
    with pytest.raises(LookupError):
        preview_invite(inv2.token)


def test_accept_endpoint_validation():
    from fastapi.testclient import TestClient

    from app.main import app

    r = TestClient(app).post(
        "/api/v1/console/invites/accept",
        json={"token": "short", "username": "ab", "password": "tooshort"},
    )
    # pydantic 422 or app 400
    assert r.status_code in {400, 403, 404, 422}
