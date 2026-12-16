"""
Phase D — tenant-isolated memory + hybrid RAG retrieval.

MemoryStore: add/recall memories (REAL secret scrubbing; tenant RLS; embeddings).
RagRetriever: hybrid retrieval = pgvector cosine + PostgreSQL full-text lexical,
combined via Reciprocal Rank Fusion (RRF); optional re-rank; cite sources;
tenant-scoped; scrubbed. No raw secrets stored.

HONESTY NOTE: verified on `pgvector/pgvector:pg16`; pgvector `vector` extension
is required (not available in `postgres:17-alpine`). Default offline embedder
is deterministic hashing (no model); plug a real provider via `Embedder`.
Lexical uses `tsvector`/`ts_rank`. RRF + optional `rerank_fn`. Not claiming
parity with a dedicated vector DB (Qdrant/Weaviate) at scale. Tenant isolation
via app.db.session dual-GUC + RLS. Memory content is scrubbed before store.
"""

from __future__ import annotations

import json
from typing import Any, Callable, Optional

import sqlalchemy as sa

from app.db.session import set_tenant_context, tenant_session
from app.memory.embeddings import DeterministicHashEmbedder, Embedder
from app.observability.scrubber import SensitiveDataScrubber

__all__ = ["MemoryStore", "RagRetriever", "RagHit"]


def _vec_literal(vec: list[float]) -> str:
    return "[" + ",".join(f"{x:.6f}" for x in vec) + "]"


class MemoryStore:
    def __init__(self, session_factory, *, embedder: Embedder | None = None, tenant_id: str, agent_id: str | None = None) -> None:
        self._session_factory = session_factory
        self._embedder = embedder or DeterministicHashEmbedder()
        self._tenant_id = tenant_id
        self._agent_id = agent_id

    def add(self, content: str, *, memory_type: str = "EPISODIC", metadata: dict | None = None, agent_id: str | None = None) -> str:
        """Store a scrubbed, embedded memory. Returns id."""
        scrubbed = SensitiveDataScrubber.scrub_text(content or "")
        emb = self._embedder.embed(scrubbed)
        with tenant_session(self._tenant_id, session_factory=self._session_factory) as session:
            set_tenant_context(session, self._tenant_id)
            row = session.execute(
                sa.text(
                    "INSERT INTO public.memory_records (tenant_id, agent_id, memory_type, content, embedding, metadata) "
                    "VALUES (:t, :a, :mt, :c, CAST(:e AS vector), CAST(:m AS jsonb)) RETURNING id"
                ),
                {"t": self._tenant_id, "a": agent_id or self._agent_id, "mt": memory_type, "c": scrubbed, "e": _vec_literal(emb), "m": json.dumps(metadata or {})},
            ).scalar_one()
        return str(row)


class RagHit:
    def __init__(self, id: str, content: str, score: float, source: str, metadata: dict, created_at: Any) -> None:
        self.id = id
        self.content = content
        self.score = score
        self.source = source  # "vector" | "lexical" | "hybrid"
        self.metadata = metadata
        self.created_at = created_at

    def as_dict(self) -> dict[str, Any]:
        return {"id": self.id, "content": self.content, "score": self.score, "source": self.source, "metadata": self.metadata, "created_at": str(self.created_at)}


class RagRetriever:
    def __init__(self, session_factory, *, embedder: Embedder | None = None, tenant_id: str, rerank_fn: Optional[Callable[[str, list[RagHit]], list[RagHit]]] = None) -> None:
        self._session_factory = session_factory
        self._embedder = embedder or DeterministicHashEmbedder()
        self._tenant_id = tenant_id
        self._rerank_fn = rerank_fn

    def retrieve(self, query: str, *, k: int = 5, agent_id: str | None = None, rrf_k: int = 60, candidate_limit: int = 20) -> list[RagHit]:
        scrubbed_q = SensitiveDataScrubber.scrub_text(query or "")
        qemb = _vec_literal(self._embedder.embed(scrubbed_q))
        results: list[RagHit] = []
        with tenant_session(self._tenant_id, session_factory=self._session_factory) as session:
            set_tenant_context(session, self._tenant_id)
            agent_filter = " AND agent_id = :agent" if agent_id else ""
            params = {"t": self._tenant_id, "agent": agent_id, "k": candidate_limit}

            # --- pgvector cosine ---
            vector_rows = session.execute(
                sa.text(
                    "SELECT id, content, metadata, created_at, 1 - (embedding <=> CAST(:q AS vector)) AS score "
                    "FROM public.memory_records WHERE tenant_id = :t" + agent_filter + " AND embedding IS NOT NULL "
                    "ORDER BY embedding <=> CAST(:q AS vector) LIMIT :k"
                ),
                {**params, "q": qemb},
            ).mappings().all()

            # --- lexical full-text ---
            lexical_rows = session.execute(
                sa.text(
                    "SELECT id, content, metadata, created_at, ts_rank(to_tsvector('english', content), plainto_tsquery('english', :q)) AS score "
                    "FROM public.memory_records WHERE tenant_id = :t" + agent_filter + " AND to_tsvector('english', content) @@ plainto_tsquery('english', :q) "
                    "ORDER BY score DESC LIMIT :k"
                ),
                {**params, "q": scrubbed_q},
            ).mappings().all()

        # --- Reciprocal Rank Fusion ---
        def ranked(rows):
            return [(str(r["id"]), r) for r in rows]

        scores: dict[str, float] = {}
        by_id: dict[str, Any] = {}
        source: dict[str, str] = {}
        for rank, (rid, r) in enumerate(ranked(vector_rows), start=1):
            scores[rid] = scores.get(rid, 0.0) + 1.0 / (rrf_k + rank)
            by_id[rid] = r
            source[rid] = "vector"
        for rank, (rid, r) in enumerate(ranked(lexical_rows), start=1):
            scores[rid] = scores.get(rid, 0.0) + 1.0 / (rrf_k + rank)
            by_id[rid] = r
            source[rid] = "hybrid" if source.get(rid) == "vector" else "lexical"

        ordered = sorted(scores.items(), key=lambda kv: kv[1], reverse=True)[:k]
        for rid, sc in ordered:
            r = by_id[rid]
            results.append(RagHit(id=rid, content=r["content"], score=round(sc, 6), source=source.get(rid, "hybrid"), metadata=r["metadata"] or {}, created_at=r["created_at"]))

        if self._rerank_fn is not None:
            results = self._rerank_fn(scrubbed_q, results)[:k]
        return results
