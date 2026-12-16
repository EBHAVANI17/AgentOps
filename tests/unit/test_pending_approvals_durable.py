"""Durable pending approvals: serialize/hydrate and Postgres roundtrip when migrated."""

from __future__ import annotations

from uuid import uuid4

import pytest

from app.agents.runtime import CorrelationContext
from app.live_ops import (
    LiveRunRequest,
    StepTrace,
    _deserialize_pending,
    _serialize_pending,
)
from app.tools.audit import InMemoryAuditSink


def test_pending_snapshot_roundtrip_memory():
    req = LiveRunRequest(
        agent_id="bot",
        tenant_id="tenant-x",
        roles=["agent"],
        action="critical:restart",
        resource="svc://pay",
        payload="x",
        require_approval=True,
    )
    pending = {
        "req": req,
        "run_id": "run-1",
        "run_start": 100.0,
        "created_monotonic": 50.0,
        "created_at_iso": "2026-12-14T00:00:00+00:00",
        "ctx": CorrelationContext(tenant_id="tenant-x", principal_id="bot", trace_id="tr"),
        "audit_sink": InMemoryAuditSink(),
        "steps": [
            StepTrace(
                step_number=1,
                name="gate",
                component="ApprovalQuorumService",
                status="AWAITING_APPROVAL",
                duration_ms=1.0,
                input_summary={},
                output_summary={},
                explanation="wait",
            )
        ],
        "scrubbed_payload": "x",
    }
    snap = _serialize_pending(pending)
    restored = _deserialize_pending(snap, created_at=snap["created_at"])
    assert restored["run_id"] == "run-1"
    assert restored["req"].action == "critical:restart"
    assert restored["steps"][0].status == "AWAITING_APPROVAL"
    assert restored["scrubbed_payload"] == "x"


def test_persistent_pending_store_roundtrip():
    from sqlalchemy import text

    from app.approvals.durable import PersistentPendingApprovalStore, row_to_quorum
    from app.db.config import create_runtime_engine
    from app.db.session import get_default_session_factory

    try:
        engine = create_runtime_engine()
        with engine.connect() as conn:
            conn.execute(text("SELECT 1 FROM public.pending_approvals WHERE false"))
    except Exception as exc:  # noqa: BLE001
        pytest.skip(f"pending_approvals table / runtime DB not available: {exc}")

    tenant = f"tenant-pend-{uuid4().hex[:8]}"
    approval_id = str(uuid4())
    store = PersistentPendingApprovalStore(get_default_session_factory())
    store.upsert_pending(
        approval_id=approval_id,
        tenant_id=tenant,
        run_id="run-abc",
        agent_id="bot",
        action="critical:restart",
        resource="svc://pay",
        tool_name="critical:restart",
        tool_version="1.0.0",
        risk_tier="HIGH",
        args_digest="a" * 64,
        nonce=f"nonce-{uuid4().hex[:12]}",
        required_quorum=2,
        scrubbed_payload="safe",
        snapshot={
            "req": {
                "agent_id": "bot",
                "tenant_id": tenant,
                "roles": ["agent"],
                "action": "critical:restart",
                "resource": "svc://pay",
                "payload": "safe",
                "require_approval": True,
            },
            "run_id": "run-abc",
            "created_at": "2026-12-14T00:00:00+00:00",
            "elapsed_ms": 10,
            "ctx": {"tenant_id": tenant, "principal_id": "bot", "trace_id": "tr"},
            "steps": [],
            "scrubbed_payload": "safe",
            "audit_events": [],
        },
        ttl_seconds=900,
    )
    row = store.get_by_id(approval_id)
    assert row is not None and row["status"] == "PENDING"
    q = row_to_quorum(row)
    assert q.required_quorum == 2 and q.tenant_id == tenant

    row1 = store.add_signature(tenant, approval_id, "alice", "sig-a")
    assert row1["status"] == "PENDING"
    row2 = store.add_signature(tenant, approval_id, "bob", "sig-b")
    assert row2["status"] == "APPROVED"
    store.delete(tenant, approval_id)
    assert store.get_by_id(approval_id) is None
