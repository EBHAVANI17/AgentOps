"""Billing plans + stub checkout."""

from __future__ import annotations

from uuid import uuid4

import pytest
from sqlalchemy import text


def test_plan_catalog():
    from app.billing.plans import get_plan, list_plans

    assert get_plan("pilot").monthly_decision_limit == 100_000
    assert any(p["code"] == "developer" for p in list_plans())


def test_stub_assign_plan_updates_tenant():
    from app.billing.service import assign_plan, get_billing_summary
    from app.security.tenancy import ensure_tenant

    try:
        from app.db.config import create_migrator_engine

        engine = create_migrator_engine()
        with engine.begin() as conn:
            conn.execute(text("SET LOCAL ROLE agentops_db_owner"))
            conn.execute(text("SELECT 1 FROM public.tenant_subscriptions WHERE false"))
    except Exception as exc:  # noqa: BLE001
        pytest.skip(f"tenant_subscriptions not available: {exc}")

    tid = f"tenant-bill-{uuid4().hex[:8]}"
    ensure_tenant(tid, name="Bill Test")
    summary = assign_plan(tid, "pilot", provider="stub")
    assert summary["plan"]["code"] == "pilot"
    assert summary["subscription"]["provider"] == "stub"
    again = get_billing_summary(tid)
    assert again["plan"]["monthly_decision_limit"] == 100_000


def test_checkout_refused_without_stripe_or_stub(monkeypatch):
    from app.billing.service import start_checkout

    monkeypatch.delenv("STRIPE_SECRET_KEY", raising=False)
    monkeypatch.delenv("AGENTOPS_BILLING_STUB", raising=False)
    with pytest.raises(RuntimeError, match="Billing is not set up"):
        start_checkout("tenant-x", "pilot", success_url="https://a/s", cancel_url="https://a/c")


def test_checkout_stub_without_stripe(monkeypatch):
    from app.billing.service import start_checkout

    monkeypatch.setenv("AGENTOPS_BILLING_STUB", "on")
    from app.security.tenancy import ensure_tenant

    try:
        from app.db.config import create_migrator_engine

        engine = create_migrator_engine()
        with engine.begin() as conn:
            conn.execute(text("SET LOCAL ROLE agentops_db_owner"))
            conn.execute(text("SELECT 1 FROM public.tenant_subscriptions WHERE false"))
    except Exception as exc:  # noqa: BLE001
        pytest.skip(f"tenant_subscriptions not available: {exc}")

    monkeypatch.delenv("STRIPE_SECRET_KEY", raising=False)
    tid = f"tenant-co-{uuid4().hex[:8]}"
    ensure_tenant(tid)
    out = start_checkout(
        tid,
        "pilot",
        success_url="http://127.0.0.1:8010/",
        cancel_url="http://127.0.0.1:8010/",
    )
    assert out["checkout"]["mode"] == "stub"
    assert out["plan"]["code"] == "pilot"
