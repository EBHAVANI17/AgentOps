"""Durable live pipeline run history (public.live_run_history)."""

from __future__ import annotations

import json
import logging
import os
import threading
from typing import Any, Optional

logger = logging.getLogger("agentops.live_ops.history")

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
                    session.execute(sa.text("SELECT 1 FROM public.live_run_history WHERE false"))
            finally:
                session.close()
            _STORE_READY = True
            logger.info("live run history durability enabled (postgres)")
        except Exception as exc:  # noqa: BLE001
            if mode == "on":
                logger.exception("live run history durable store failed to init")
                raise
            logger.warning("live run history durable store unavailable: %s", exc)
            _STORE_READY = False
        return bool(_STORE_READY)


def upsert_run(tenant_id: str, run_id: str, final_state: str, payload: dict[str, Any]) -> None:
    if not _enabled():
        return
    try:
        from app.usage.meter import recording_allowed

        if not recording_allowed(tenant_id):
            logger.info(
                "skipping durable live run history for %s (tenant %s over plan grace)",
                run_id,
                tenant_id,
            )
            return
    except Exception:  # noqa: BLE001
        pass
    import sqlalchemy as sa

    from app.db.session import tenant_session

    body = dict(payload)
    body.setdefault("tenant_id", tenant_id)
    try:
        with tenant_session(tenant_id) as session:
            session.execute(
                sa.text(
                    """
                    INSERT INTO public.live_run_history (run_id, tenant_id, final_state, payload, created_at, updated_at)
                    VALUES (:id, :t, :state, CAST(:payload AS jsonb), now(), now())
                    ON CONFLICT (run_id) DO UPDATE SET
                        final_state = EXCLUDED.final_state,
                        payload = EXCLUDED.payload,
                        updated_at = now()
                    """
                ),
                {
                    "id": run_id,
                    "t": tenant_id,
                    "state": final_state or "",
                    "payload": json.dumps(body),
                },
            )
    except Exception:  # noqa: BLE001 — never break the live pipeline
        logger.exception("failed to persist live run %s", run_id)


def list_runs(tenant_id: Optional[str], limit: int = 50) -> list[dict[str, Any]]:
    if not _enabled():
        return []
    import sqlalchemy as sa

    from app.db.session import tenant_session
    from app.guard.api_keys import configured_keys

    capped = max(1, min(limit, 200))
    tenants: list[str]
    if tenant_id:
        tenants = [tenant_id]
    else:
        tenants = sorted({k.tenant_id for k in configured_keys()})
    out: list[dict[str, Any]] = []
    for t in tenants:
        try:
            with tenant_session(t) as session:
                rows = session.execute(
                    sa.text(
                        """
                        SELECT payload FROM public.live_run_history
                        WHERE tenant_id = :t
                        ORDER BY updated_at DESC
                        LIMIT :lim
                        """
                    ),
                    {"t": t, "lim": capped},
                ).mappings().all()
            for row in rows:
                payload = row["payload"]
                if isinstance(payload, str):
                    payload = json.loads(payload)
                if isinstance(payload, dict):
                    out.append(payload)
        except Exception:  # noqa: BLE001
            logger.debug("list live runs failed for %s", t, exc_info=True)
    out.sort(key=lambda r: str(r.get("timestamp_utc") or ""), reverse=True)
    return out[:capped]
