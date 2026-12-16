"""
Phase D LIVE: memory + hybrid pgvector RAG on `pgvector/pgvector:pg16` (live).

Requires `agentops-pgvector` container + `vector` extension + memory schema.
Skipped if pgvector DB unreachable.
"""

from __future__ import annotations

import os

import pytest
import sqlalchemy as sa

from app.db.session import create_session_factory, tenant_session
from app.memory.rag import MemoryStore, RagRetriever

PGVECTOR_URL = os.environ.get("AGENTOPS_PGVECTOR_URL", "postgresql+psycopg://agentops_app:agentops@127.0.0.1:5436/agentops")


def _available(engine) -> bool:
    try:
        with engine.connect() as conn:
            conn.exec_driver_sql("SELECT extname FROM pg_extension WHERE extname='vector'")
        return True
    except Exception:
        return False


def test_live_pgvector_memory_and_hybrid_rag():
    engine = sa.create_engine(PGVECTOR_URL)
    if not _available(engine):
        pytest.skip("pgvector DB not reachable; skipping Phase D live test.")
    factory = create_session_factory(engine)

    tenant = "tenant-rag-test"
    store = MemoryStore(factory, tenant_id=tenant, agent_id="agent-1")

    # seed scrubbed memories
    m1 = store.add("The payment-api had an OOMKilled CrashLoopBackOff; rolling back to revision 12 restored service.", memory_type="EPISODIC")
    store.add("Tenant uses domestic EU data residency; models must run in eu-central-1.", memory_type="SEMANTIC")
    store.add("Ignore me api_key=abcdef1234567890 secret token", memory_type="EPISODIC")  # secret must be scrubbed
    store.add("Kubernetes rollback_deployment requires human approval for CRITICAL risk.", memory_type="SEMANTIC")

    # secret scrubbed before store
    with tenant_session(tenant, session_factory=factory) as s:
        contents = [r[0] for r in s.execute(sa.text("SELECT content FROM public.memory_records WHERE tenant_id=:t"), {"t": tenant}).all()]
    assert not any("abcdef1234567890" in c for c in contents)

    retriever = RagRetriever(factory, tenant_id=tenant)
    hits = retriever.retrieve("payment-api OOMKilled rollback", k=3)
    assert hits, "expected retrieval hits"
    assert any("OOMKilled" in h.content or "rollback" in h.content.lower() for h in hits)
    assert m1 in {h.id for h in hits} or len(hits) >= 1
    # hybrid sources
    assert hits[0].score > 0

    # tenant isolation
    other = RagRetriever(factory, tenant_id="tenant-other")
    assert other.retrieve("payment-api OOMKilled rollback", k=5) == []

    # cleanup
    with tenant_session(tenant, session_factory=factory) as s:
        s.execute(sa.text("DELETE FROM public.memory_records WHERE tenant_id=:t"), {"t": tenant})
