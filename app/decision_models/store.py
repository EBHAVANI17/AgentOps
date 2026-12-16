"""Persist decision-model runs when AGENTOPS_GUARD_DURABLE is on/auto."""

from __future__ import annotations

import json
import logging
import os
import threading
from typing import Any, Optional

logger = logging.getLogger("agentops.decision_models.store")

_STORE_READY: Optional[bool] = None
_LOCK = threading.Lock()


def durable_mode() -> str:
    mode = os.getenv("AGENTOPS_GUARD_DURABLE", "auto").strip().lower()
    if mode in {"off", "false", "0", "no", "memory"}:
        return "off"
    if mode in {"on", "true", "1", "yes", "postgres"}:
        return "on"
    return "auto"


def _auto_enabled() -> bool:
    return bool(os.getenv("AGENTOPS_DB_RUNTIME_PASSWORD", "").strip())


def _enabled() -> bool:
    global _STORE_READY
    mode = durable_mode()
    if mode == "off":
        return False
    if mode == "auto" and not _auto_enabled():
        return False
    with _LOCK:
        if _STORE_READY is not None:
            return _STORE_READY
        try:
            from app.db.session import get_default_session_factory
            import sqlalchemy as sa

            session = get_default_session_factory()()
            try:
                with session.begin():
                    session.execute(
                        sa.text("SELECT 1 FROM public.decision_model_runs WHERE false")
                    )
            finally:
                session.close()
            _STORE_READY = True
            logger.info("decision model run durability enabled (postgres)")
        except Exception as exc:  # noqa: BLE001
            if mode == "on":
                logger.exception("decision model durable store failed to init")
                raise
            logger.warning("decision model durable store unavailable: %s", exc)
            _STORE_READY = False
        return bool(_STORE_READY)


def record_run(
    tenant_id: str,
    *,
    provider: str,
    latency_ms: float,
    state: Any,
    questions: list[dict[str, Any]],
    answers: list[dict[str, Any]],
    notes: dict[str, Any],
) -> Optional[str]:
    if not tenant_id or not _enabled():
        return None
    import sqlalchemy as sa

    from app.db.session import tenant_session

    try:
        with tenant_session(tenant_id) as session:
            row = session.execute(
                sa.text(
                    """
                    INSERT INTO public.decision_model_runs (
                        tenant_id, provider, latency_ms, state, questions, answers, notes
                    ) VALUES (
                        :t, :provider, :latency,
                        CAST(:state AS jsonb), CAST(:questions AS jsonb),
                        CAST(:answers AS jsonb), CAST(:notes AS jsonb)
                    )
                    RETURNING run_id
                    """
                ),
                {
                    "t": tenant_id,
                    "provider": provider[:32],
                    "latency": float(latency_ms),
                    "state": json.dumps(state, default=str),
                    "questions": json.dumps(questions, default=str),
                    "answers": json.dumps(answers, default=str),
                    "notes": json.dumps(notes or {}, default=str),
                },
            ).scalar()
        return str(row) if row else None
    except Exception:  # noqa: BLE001
        logger.exception("failed to persist decision model run for %s", tenant_id)
        return None
