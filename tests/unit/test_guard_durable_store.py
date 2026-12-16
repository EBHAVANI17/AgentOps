"""Durable guard decisions: memory API stays stable; Postgres path when migrated."""

from __future__ import annotations

from uuid import uuid4

import pytest

from app.guard.store import ALLOW, DENY, Decision, DecisionStore, GuardDecisionStore, PersistentDecisionStore


def test_memory_store_api_unchanged():
    store = DecisionStore(max_items=3)
    for i in range(5):
        store.add(Decision(f"d{i}", "t", "k", "a", "sdk", "x:y", "r", "", False, ALLOW, "", "tr"))
    assert [d.decision_id for d in store.recent()] == ["d4", "d3", "d2"]


def test_guard_store_save_and_get_roundtrip_memory(monkeypatch):
    monkeypatch.setenv("AGENTOPS_GUARD_DURABLE", "off")
    store = GuardDecisionStore()
    d = Decision("d-mem", "tenant-x", "bot", "agent-1", "sdk", "data:read", "r", "p", False, ALLOW, "ok", "tr")
    store.add(d)
    d.reason = "updated"
    store.save(d)
    got = store.get("d-mem", tenant_id="tenant-x")
    assert got is not None and got.reason == "updated"
    assert store.get("d-mem", tenant_id="other") is None


def test_persistent_decision_store_roundtrip():
    from sqlalchemy import text

    from app.db.config import create_runtime_engine
    from app.db.session import get_default_session_factory

    try:
        engine = create_runtime_engine()
        with engine.connect() as conn:
            conn.execute(text("SELECT 1 FROM public.guard_decisions WHERE false"))
    except Exception as exc:  # noqa: BLE001
        pytest.skip(f"guard_decisions table / runtime DB not available: {exc}")

    tenant = f"tenant-durable-{uuid4().hex[:8]}"
    store = PersistentDecisionStore(get_default_session_factory())
    decision_id = f"dec-{uuid4().hex}"
    d = Decision(
        decision_id,
        tenant,
        "bot",
        "agent-1",
        "sdk",
        "data:analyze",
        "dataset://q",
        "scrubbed",
        False,
        DENY,
        "blocked",
        "trace-1",
        violations=["policy"],
    )
    store.upsert(d)
    got = store.get(tenant, decision_id)
    assert got is not None
    assert got.status == DENY and got.violations == ["policy"]
    stored, ok = store.set_result_once(tenant, decision_id, {"status": "failed", "output": "x"})
    # deny decisions can still store a result at the DB layer; API rejects non-allow.
    assert ok and stored is not None and stored.result["status"] == "failed"
    stored2, ok2 = store.set_result_once(tenant, decision_id, {"status": "succeeded"})
    assert not ok2 and stored2 is not None
    recent = store.recent(tenant, 10)
    assert any(r.decision_id == decision_id for r in recent)
    by_id = store.get_by_id(decision_id)
    assert by_id is not None and by_id.tenant_id == tenant
