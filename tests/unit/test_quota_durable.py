"""Tenant quota manager: memory path + durable Postgres when migrated."""

from __future__ import annotations

from uuid import uuid4

import pytest

from app.models.quotas import QuotaExceededError, TenantQuotaManager


def test_memory_quota_consume_and_exceed():
    mgr = TenantQuotaManager(default_capacity=100, default_fill_rate=0.0, durable=False)
    assert mgr.consume_tokens("t1", 40) is True
    assert mgr.consume_tokens("t1", 60) is True
    with pytest.raises(QuotaExceededError):
        mgr.consume_tokens("t1", 1)


def test_durable_quota_roundtrip():
    from sqlalchemy import text

    from app.db.config import create_runtime_engine

    try:
        engine = create_runtime_engine()
        with engine.connect() as conn:
            conn.execute(text("SELECT 1 FROM public.tenant_quota_buckets WHERE false"))
    except Exception as exc:  # noqa: BLE001
        pytest.skip(f"tenant_quota_buckets / runtime DB not available: {exc}")

    tenant = f"tenant-q-{uuid4().hex[:8]}"
    a = TenantQuotaManager(default_capacity=50, default_fill_rate=0.0, durable=True)
    b = TenantQuotaManager(default_capacity=50, default_fill_rate=0.0, durable=True)
    assert a.consume_tokens(tenant, 30) is True
    # Second manager (simulating another process) sees the same remaining budget.
    with pytest.raises(QuotaExceededError):
        b.consume_tokens(tenant, 30)
    assert b.consume_tokens(tenant, 20) is True
