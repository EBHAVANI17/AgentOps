"""Data retention: remove old decisions, grants, finished runs and run history.

AGENTOPS_RETENTION_DAYS  keep this many days (30 to 3650). Unset or 0: keep everything.

With Postgres, every API server checks once an hour and one of them (a shared claim decides
which) runs public.fn_guard_retention_purge through the migrator connection. Waiting decisions
and active runs are never removed. The tamper-evident audit chain is kept: its rows can't be
deleted by design, and its bodies hold already-scrubbed data.

Memory mode (no database) already keeps only the latest few thousand decisions.
Run it by hand: python scripts/retention_purge.py --dry-run
"""

from __future__ import annotations

import asyncio
import logging
import os
from datetime import datetime, timezone
from typing import Any, Optional

logger = logging.getLogger("agentops.retention")

MIN_DAYS = 30
MAX_DAYS = 3650
INTERVAL_SECONDS = 3600

_last: dict[str, Any] = {}


def retention_days() -> int:
    raw = os.getenv("AGENTOPS_RETENTION_DAYS", "").strip()
    if not raw:
        return 0
    try:
        days = int(raw)
    except ValueError:
        logger.error("AGENTOPS_RETENTION_DAYS=%r is not a number; nothing is purged.", raw)
        return 0
    if days <= 0:
        return 0
    if days < MIN_DAYS or days > MAX_DAYS:
        clamped = min(max(days, MIN_DAYS), MAX_DAYS)
        logger.warning("AGENTOPS_RETENTION_DAYS=%s is outside %s-%s; using %s.", days, MIN_DAYS, MAX_DAYS, clamped)
        return clamped
    return days


def database_configured() -> bool:
    from app.guard.store import durable_mode

    if durable_mode() == "off":
        return False
    try:
        from app.db.config import build_migration_database_url

        build_migration_database_url()
        return True
    except Exception:  # noqa: BLE001
        return False


def purge(days: int, *, dry_run: bool = False) -> dict[str, Any]:
    """Runs the purge (or counts, with dry_run). Raises when the database can't be reached."""
    import sqlalchemy as sa

    from app.db.session import admin_session

    if days < MIN_DAYS or days > MAX_DAYS:
        raise ValueError(f"Retention must be between {MIN_DAYS} and {MAX_DAYS} days.")
    with admin_session() as session:
        row = session.execute(
            sa.text("SELECT * FROM public.fn_guard_retention_purge(:d, :dry)"), {"d": days, "dry": dry_run}
        ).mappings().one()
    counts = {k: int(row[k] or 0) for k in ("decisions", "grants", "runs", "run_history", "reset_tokens")}
    result = {"days": days, "dry_run": dry_run, "counts": counts,
              "ran_at": datetime.now(timezone.utc).isoformat()}
    if not dry_run:
        _last.clear()
        _last.update(result)
        if any(counts.values()):
            logger.info("retention purge (%s days): %s", days, counts)
    return result


def status() -> dict[str, Any]:
    days = retention_days()
    return {
        "days": days or None,
        "enabled": bool(days) and database_configured(),
        "last_run": dict(_last) or None,
        "kept_forever": ["audit chain (tamper-evident, already scrubbed)"],
    }


def run_once() -> Optional[dict[str, Any]]:
    """One scheduled pass. Only one server in a cluster does the work each hour."""
    from app import shared_state

    days = retention_days()
    if not days or not database_configured():
        return None
    if not shared_state.claim("retention-purge", INTERVAL_SECONDS - 60):
        return None
    try:
        return purge(days)
    except Exception as exc:  # noqa: BLE001
        logger.warning("retention purge failed: %s", type(exc).__name__)
        return None


def _maintenance() -> None:
    run_once()
    try:
        from app.notify import digest

        digest.run_once()
    except Exception as exc:  # noqa: BLE001
        logger.warning("weekly digest run failed: %s", type(exc).__name__)


async def scheduler() -> None:
    """Hourly maintenance (retention, weekly digest). Started from the app's lifespan."""
    await asyncio.sleep(60)  # let the server finish starting
    while True:
        await asyncio.to_thread(_maintenance)
        await asyncio.sleep(INTERVAL_SECONDS)
