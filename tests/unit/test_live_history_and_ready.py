"""Durable live run history + readiness probe."""

from __future__ import annotations

from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app.main import app


def test_health_liveness_ok():
    r = TestClient(app).get("/health")
    assert r.status_code == 200 and r.json()["status"] == "ok"


def test_health_ready_reports_database():
    r = TestClient(app).get("/health/ready")
    assert r.status_code in {200, 503}
    body = r.json()
    assert body["service"] == "agentops-runtime"
    assert "database" in body
    if r.status_code == 200:
        assert body["database"] == "ok"


def test_live_run_history_persist_roundtrip():
    from sqlalchemy import text

    from app.db.config import create_runtime_engine
    from app import live_ops_history

    try:
        engine = create_runtime_engine()
        with engine.connect() as conn:
            conn.execute(text("SELECT 1 FROM public.live_run_history WHERE false"))
    except Exception as exc:  # noqa: BLE001
        pytest.skip(f"live_run_history not available: {exc}")

    tenant = f"tenant-hist-{uuid4().hex[:8]}"
    run_id = f"run-{uuid4().hex[:8]}"
    payload = {
        "run_id": run_id,
        "tenant_id": tenant,
        "final_state": "COMPLETED",
        "timestamp_utc": "2026-12-14T12:00:00+00:00",
        "allowed": True,
        "steps": [],
    }
    live_ops_history.upsert_run(tenant, run_id, "COMPLETED", payload)
    rows = live_ops_history.list_runs(tenant, 10)
    assert any(r.get("run_id") == run_id for r in rows)
