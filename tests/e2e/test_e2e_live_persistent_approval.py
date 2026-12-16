"""NEXT LIVE: PersistentApprovalGrantStore on real PostgreSQL (multi-worker safe)."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from uuid import uuid4

import pytest
import sqlalchemy as sa

from app.db.config import create_runtime_engine
from app.db.session import create_session_factory, tenant_session
from app.security.approval_store import PersistentApprovalGrantStore
from app.security.authorization import VerifiedApprovalGrant


def _db_available(engine) -> bool:
    try:
        with engine.connect() as conn:
            conn.exec_driver_sql("SELECT 1")
        return True
    except Exception:
        return False


def test_live_persistent_approval_grant_store():
    engine = create_runtime_engine()
    if not _db_available(engine):
        pytest.skip("Live PostgreSQL not reachable.")
    factory = create_session_factory(engine)

    tenant = f"tenant-pg-{uuid4().hex[:8]}"
    aid = str(uuid4())
    grant = VerifiedApprovalGrant(
        approval_id=aid, tenant_id=tenant, agent_id="w-1", tool_name="kubernetes.rollback_deployment",
        tool_version="1.0.0", execution_id="exec-1", approved_by="operator", expires_at=datetime.now(timezone.utc) + timedelta(minutes=5),
    )

    store = PersistentApprovalGrantStore(factory)
    store.put(grant)

    # a DIFFERENT store instance (different "worker/process") sees it (persistent)
    other = PersistentApprovalGrantStore(factory)
    got = other.get(tenant, aid)
    assert got is not None and got.tool_name == "kubernetes.rollback_deployment" and got.approved_by == "operator"

    # tenant isolation
    assert other.get("tenant-other", aid) is None

    # single-use take
    taken = other.take(tenant, aid)
    assert taken is not None
    assert other.get(tenant, aid) is None  # consumed
    assert other.take(tenant, aid) is None
    # no DELETE grant for agentops_runtime (append/update only); unique tenant per test
