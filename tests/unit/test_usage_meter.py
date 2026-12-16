"""Usage metering + soft plan limits."""

from __future__ import annotations

from datetime import date
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.usage import meter


@pytest.fixture(autouse=True)
def _clear_usage_memory():
    meter.clear_memory()
    yield
    meter.clear_memory()


def test_memory_record_and_month_summary(monkeypatch):
    monkeypatch.setenv("AGENTOPS_GUARD_DURABLE", "off")
    monkeypatch.setenv("AGENTOPS_DEFAULT_MONTHLY_DECISIONS", "10")
    tenant = f"tenant-usage-{uuid4().hex[:8]}"
    for _ in range(8):
        meter.record_decision(tenant, "allow")
    summary = meter.month_summary(tenant)
    assert summary.decisions == 8
    assert summary.allow == 8
    assert summary.state == "warn"
    assert summary.recording_allowed is True


def test_soft_limit_over_pauses_recording(monkeypatch):
    monkeypatch.setenv("AGENTOPS_GUARD_DURABLE", "off")
    monkeypatch.setenv("AGENTOPS_DEFAULT_MONTHLY_DECISIONS", "10")
    tenant = f"tenant-over-{uuid4().hex[:8]}"
    for _ in range(12):
        meter.record_decision(tenant, "deny")
    summary = meter.month_summary(tenant)
    assert summary.state == "over"
    assert summary.recording_allowed is False
    assert meter.recording_allowed(tenant) is False


def test_console_usage_unscoped():
    r = TestClient(app).get("/api/v1/guard/console/usage")
    # Auth middleware may 401 when dashboard auth is on without a cookie.
    assert r.status_code in {200, 401}
    if r.status_code == 200:
        body = r.json()
        assert body.get("tenant_id") is None
        assert "monthly_limit_default" in body


def test_usage_daily_persist_roundtrip(monkeypatch):
    from sqlalchemy import text

    from app.db.config import create_runtime_engine

    monkeypatch.delenv("AGENTOPS_GUARD_DURABLE", raising=False)
    try:
        engine = create_runtime_engine()
        with engine.connect() as conn:
            conn.execute(text("SELECT 1 FROM public.usage_daily_counters WHERE false"))
    except Exception as exc:  # noqa: BLE001
        pytest.skip(f"usage_daily_counters not available: {exc}")

    # Force re-probe after migration.
    meter._STORE_READY = None  # noqa: SLF001
    tenant = f"tenant-usage-db-{uuid4().hex[:8]}"
    meter.record_decision(tenant, "pending")
    meter.record_decision(tenant, "allow")
    summary = meter.month_summary(tenant, day=date.today())
    assert summary.decisions >= 2
    assert summary.pending >= 1
    assert summary.allow >= 1
