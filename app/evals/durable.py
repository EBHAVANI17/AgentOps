"""Postgres persistence for the eval store (scope tenant_id='__evals__').

Uses AGENTOPS_GUARD_DURABLE (same switch as guard/history) so one env controls
multi-instance durability. JSON file remains the offline/demo path.
"""

from __future__ import annotations

import json
import logging
import os
import threading
from typing import Any, Optional

logger = logging.getLogger("agentops.evals.durable")

EVAL_SCOPE_TENANT = "__evals__"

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


def reset_ready_flag() -> None:
    """Test helper."""
    global _STORE_READY
    with _LOCK:
        _STORE_READY = None


def enabled() -> bool:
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
                    session.execute(sa.text("SELECT 1 FROM public.eval_examples WHERE false"))
            finally:
                session.close()
            _STORE_READY = True
            logger.info("eval store durability enabled (postgres)")
        except Exception as exc:  # noqa: BLE001
            if mode == "on":
                logger.exception("eval durable store failed to init")
                raise
            logger.warning("eval durable store unavailable: %s", exc)
            _STORE_READY = False
        return bool(_STORE_READY)


def load_snapshot() -> Optional[dict[str, Any]]:
    """Return {dataset_version, dataset, configs, experiments} or None."""
    if not enabled():
        return None
    import sqlalchemy as sa

    from app.db.session import tenant_session

    try:
        with tenant_session(EVAL_SCOPE_TENANT) as session:
            version_row = session.execute(
                sa.text(
                    """
                    SELECT meta_value FROM public.eval_meta
                    WHERE tenant_id = :t AND meta_key = 'dataset_version'
                    """
                ),
                {"t": EVAL_SCOPE_TENANT},
            ).scalar_one_or_none()
            examples = session.execute(
                sa.text(
                    """
                    SELECT payload FROM public.eval_examples
                    WHERE tenant_id = :t ORDER BY example_id
                    """
                ),
                {"t": EVAL_SCOPE_TENANT},
            ).scalars().all()
            configs = session.execute(
                sa.text(
                    """
                    SELECT payload FROM public.eval_configs
                    WHERE tenant_id = :t ORDER BY config_name
                    """
                ),
                {"t": EVAL_SCOPE_TENANT},
            ).scalars().all()
            experiments = session.execute(
                sa.text(
                    """
                    SELECT payload FROM public.eval_experiments
                    WHERE tenant_id = :t ORDER BY number
                    """
                ),
                {"t": EVAL_SCOPE_TENANT},
            ).scalars().all()

        if version_row is None and not examples and not configs and not experiments:
            return None

        version = 1
        if version_row is not None:
            if isinstance(version_row, dict):
                version = int(version_row.get("value", 1))
            else:
                try:
                    version = int(version_row)
                except (TypeError, ValueError):
                    version = 1

        def _as_dict(row: Any) -> dict[str, Any]:
            if isinstance(row, dict):
                return row
            if isinstance(row, str):
                return json.loads(row)
            return dict(row)

        return {
            "dataset_version": version,
            "dataset": [_as_dict(r) for r in examples],
            "configs": [_as_dict(r) for r in configs],
            "experiments": [_as_dict(r) for r in experiments],
        }
    except Exception:  # noqa: BLE001
        logger.exception("failed to load durable eval store")
        return None


def save_snapshot(snapshot: dict[str, Any]) -> None:
    """Replace the durable eval snapshot for the operator scope."""
    if not enabled():
        return
    import sqlalchemy as sa

    from app.db.session import tenant_session

    dataset = list(snapshot.get("dataset") or [])
    configs = list(snapshot.get("configs") or [])
    experiments = list(snapshot.get("experiments") or [])
    version = int(snapshot.get("dataset_version") or 1)

    try:
        with tenant_session(EVAL_SCOPE_TENANT) as session:
            session.execute(
                sa.text("DELETE FROM public.eval_examples WHERE tenant_id = :t"),
                {"t": EVAL_SCOPE_TENANT},
            )
            session.execute(
                sa.text("DELETE FROM public.eval_configs WHERE tenant_id = :t"),
                {"t": EVAL_SCOPE_TENANT},
            )
            session.execute(
                sa.text("DELETE FROM public.eval_experiments WHERE tenant_id = :t"),
                {"t": EVAL_SCOPE_TENANT},
            )
            session.execute(
                sa.text(
                    """
                    INSERT INTO public.eval_meta (tenant_id, meta_key, meta_value, updated_at)
                    VALUES (:t, 'dataset_version', CAST(:v AS jsonb), now())
                    ON CONFLICT (tenant_id, meta_key) DO UPDATE SET
                        meta_value = EXCLUDED.meta_value,
                        updated_at = now()
                    """
                ),
                {"t": EVAL_SCOPE_TENANT, "v": json.dumps({"value": version})},
            )
            for ex in dataset:
                eid = str(ex.get("id") or "")
                if not eid:
                    continue
                session.execute(
                    sa.text(
                        """
                        INSERT INTO public.eval_examples (tenant_id, example_id, payload, updated_at)
                        VALUES (:t, :id, CAST(:payload AS jsonb), now())
                        """
                    ),
                    {"t": EVAL_SCOPE_TENANT, "id": eid, "payload": json.dumps(ex)},
                )
            for cfg in configs:
                name = str(cfg.get("name") or "")
                if not name:
                    continue
                session.execute(
                    sa.text(
                        """
                        INSERT INTO public.eval_configs (tenant_id, config_name, payload, updated_at)
                        VALUES (:t, :name, CAST(:payload AS jsonb), now())
                        """
                    ),
                    {"t": EVAL_SCOPE_TENANT, "name": name, "payload": json.dumps(cfg)},
                )
            for exp in experiments:
                eid = str(exp.get("id") or "")
                number = int(exp.get("number") or 0)
                if not eid:
                    continue
                session.execute(
                    sa.text(
                        """
                        INSERT INTO public.eval_experiments
                            (tenant_id, experiment_id, number, payload, created_at)
                        VALUES (:t, :id, :n, CAST(:payload AS jsonb), now())
                        """
                    ),
                    {
                        "t": EVAL_SCOPE_TENANT,
                        "id": eid,
                        "n": number,
                        "payload": json.dumps(exp),
                    },
                )
    except Exception:  # noqa: BLE001 — never fail the eval API on durable write
        logger.exception("failed to persist durable eval store")
