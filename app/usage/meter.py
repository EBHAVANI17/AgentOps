"""Per-tenant daily decision counters and soft plan limits.

Memory is always updated for demos/tests. When AGENTOPS_GUARD_DURABLE is on/auto
and Postgres is available, counters also land in public.usage_daily_counters.
"""

from __future__ import annotations

import logging
import os
import threading
from calendar import monthrange
from dataclasses import dataclass
from datetime import date, datetime, timezone
from typing import Any, Optional

logger = logging.getLogger("agentops.usage")

_LOCK = threading.Lock()
# tenant_id -> (usage_day ISO, decision, allow, deny, pending)
_MEMORY: dict[str, dict[str, int]] = {}
_STORE_READY: Optional[bool] = None
_STORE_LOCK = threading.Lock()


def durable_mode() -> str:
    mode = os.getenv("AGENTOPS_GUARD_DURABLE", "auto").strip().lower()
    if mode in {"off", "false", "0", "no", "memory"}:
        return "off"
    if mode in {"on", "true", "1", "yes", "postgres"}:
        return "on"
    return "auto"


def _auto_enabled() -> bool:
    return bool(os.getenv("AGENTOPS_DB_RUNTIME_PASSWORD", "").strip())


def default_monthly_limit() -> int:
    raw = os.getenv("AGENTOPS_DEFAULT_MONTHLY_DECISIONS", "10000").strip()
    try:
        return max(0, int(raw))
    except ValueError:
        return 10_000


def _today_utc() -> date:
    return datetime.now(timezone.utc).date()


def _month_bounds(day: date) -> tuple[date, date]:
    start = day.replace(day=1)
    end = day.replace(day=monthrange(day.year, day.month)[1])
    return start, end


def _enabled() -> bool:
    global _STORE_READY
    mode = durable_mode()
    if mode == "off":
        return False
    if mode == "auto" and not _auto_enabled():
        return False
    with _STORE_LOCK:
        if _STORE_READY is not None:
            return _STORE_READY
        try:
            from app.db.session import get_default_session_factory
            import sqlalchemy as sa

            session = get_default_session_factory()()
            try:
                with session.begin():
                    session.execute(
                        sa.text("SELECT 1 FROM public.usage_daily_counters WHERE false")
                    )
            finally:
                session.close()
            _STORE_READY = True
            logger.info("usage metering durability enabled (postgres)")
        except Exception as exc:  # noqa: BLE001
            if mode == "on":
                logger.exception("usage metering durable store failed to init")
                raise
            logger.warning("usage metering durable store unavailable: %s", exc)
            _STORE_READY = False
        return bool(_STORE_READY)


def _status_bucket(status: str) -> str:
    s = (status or "").strip().lower()
    if s == "allow":
        return "allow_count"
    if s == "deny":
        return "deny_count"
    if s == "pending":
        return "pending_count"
    return "deny_count"  # expired / unknown count toward deny for metering


def _bump_memory(tenant_id: str, day: date, status: str) -> None:
    key = f"{tenant_id}|{day.isoformat()}"
    bucket = _status_bucket(status)
    with _LOCK:
        row = _MEMORY.setdefault(
            key,
            {
                "decision_count": 0,
                "allow_count": 0,
                "deny_count": 0,
                "pending_count": 0,
            },
        )
        row["decision_count"] += 1
        row[bucket] = int(row.get(bucket, 0)) + 1


def record_decision(tenant_id: str, status: str) -> None:
    """Increment today's counter for a newly created guard decision."""
    if not tenant_id:
        return
    day = _today_utc()
    _bump_memory(tenant_id, day, status)
    if not _enabled():
        return
    import sqlalchemy as sa

    from app.db.session import tenant_session

    bucket = _status_bucket(status)
    # Dynamic column is constrained to known names above.
    sql = sa.text(
        f"""
        INSERT INTO public.usage_daily_counters (
            tenant_id, usage_day, decision_count, allow_count, deny_count, pending_count, updated_at
        ) VALUES (
            :t, :day, 1,
            CASE WHEN :bucket = 'allow_count' THEN 1 ELSE 0 END,
            CASE WHEN :bucket = 'deny_count' THEN 1 ELSE 0 END,
            CASE WHEN :bucket = 'pending_count' THEN 1 ELSE 0 END,
            now()
        )
        ON CONFLICT (tenant_id, usage_day) DO UPDATE SET
            decision_count = public.usage_daily_counters.decision_count + 1,
            allow_count = public.usage_daily_counters.allow_count
                + CASE WHEN :bucket = 'allow_count' THEN 1 ELSE 0 END,
            deny_count = public.usage_daily_counters.deny_count
                + CASE WHEN :bucket = 'deny_count' THEN 1 ELSE 0 END,
            pending_count = public.usage_daily_counters.pending_count
                + CASE WHEN :bucket = 'pending_count' THEN 1 ELSE 0 END,
            updated_at = now()
        """
    )
    try:
        with tenant_session(tenant_id) as session:
            session.execute(sql, {"t": tenant_id, "day": day, "bucket": bucket})
    except Exception:  # noqa: BLE001 — never fail the guard path on meter write
        logger.exception("failed to persist usage counter for tenant %s", tenant_id)


def _memory_month_total(tenant_id: str, start: date, end: date) -> dict[str, int]:
    totals = {
        "decision_count": 0,
        "allow_count": 0,
        "deny_count": 0,
        "pending_count": 0,
    }
    with _LOCK:
        for key, row in _MEMORY.items():
            tid, day_s = key.split("|", 1)
            if tid != tenant_id:
                continue
            day = date.fromisoformat(day_s)
            if start <= day <= end:
                for k in totals:
                    totals[k] += int(row.get(k, 0))
    return totals


def _db_month_total(tenant_id: str, start: date, end: date) -> Optional[dict[str, int]]:
    if not _enabled():
        return None
    import sqlalchemy as sa

    from app.db.session import tenant_session

    try:
        with tenant_session(tenant_id) as session:
            row = session.execute(
                sa.text(
                    """
                    SELECT
                        COALESCE(SUM(decision_count), 0) AS decision_count,
                        COALESCE(SUM(allow_count), 0) AS allow_count,
                        COALESCE(SUM(deny_count), 0) AS deny_count,
                        COALESCE(SUM(pending_count), 0) AS pending_count
                    FROM public.usage_daily_counters
                    WHERE tenant_id = :t AND usage_day >= :start AND usage_day <= :end
                    """
                ),
                {"t": tenant_id, "start": start, "end": end},
            ).mappings().one()
        return {k: int(row[k]) for k in ("decision_count", "allow_count", "deny_count", "pending_count")}
    except Exception:  # noqa: BLE001
        logger.exception("failed to read usage counters for tenant %s", tenant_id)
        return None


def _plan_for_tenant(tenant_id: str) -> tuple[str, int]:
    """Return (plan_code, monthly_limit)."""
    limit = default_monthly_limit()
    plan = "developer"
    if not _enabled():
        return plan, limit
    import sqlalchemy as sa

    from app.db.session import get_default_session_factory

    try:
        session = get_default_session_factory()()
        try:
            with session.begin():
                row = session.execute(
                    sa.text(
                        """
                        SELECT plan_code, monthly_decision_limit
                        FROM public.tenants WHERE tenant_id = :t
                        """
                    ),
                    {"t": tenant_id},
                ).mappings().one_or_none()
        finally:
            session.close()
        if row is not None:
            plan = str(row.get("plan_code") or plan)
            if row.get("monthly_decision_limit") is not None:
                limit = max(0, int(row["monthly_decision_limit"]))
    except Exception:  # noqa: BLE001
        logger.debug("tenant plan lookup skipped for %s", tenant_id, exc_info=True)
    return plan, limit


@dataclass(frozen=True)
class MonthSummary:
    tenant_id: str
    period_start: str
    period_end: str
    decisions: int
    allow: int
    deny: int
    pending: int
    plan_code: str
    monthly_limit: int
    used_pct: float
    state: str  # ok | warn | grace | over
    recording_allowed: bool

    def public(self) -> dict[str, Any]:
        return {
            "tenant_id": self.tenant_id,
            "period_start": self.period_start,
            "period_end": self.period_end,
            "decisions": self.decisions,
            "allow": self.allow,
            "deny": self.deny,
            "pending": self.pending,
            "plan_code": self.plan_code,
            "monthly_limit": self.monthly_limit,
            "used_pct": self.used_pct,
            "state": self.state,
            "recording_allowed": self.recording_allowed,
        }


def _state_for(used: int, limit: int) -> tuple[str, bool]:
    """Soft limit: warn ≥80%, grace ≤110%, over after → pause history recording."""
    if limit <= 0:
        return "ok", True
    pct = used / limit
    if pct < 0.8:
        return "ok", True
    if pct < 1.0:
        return "warn", True
    if pct <= 1.1:
        return "grace", True
    return "over", False


def month_summary(tenant_id: str, *, day: Optional[date] = None) -> MonthSummary:
    day = day or _today_utc()
    start, end = _month_bounds(day)
    mem = _memory_month_total(tenant_id, start, end)
    db = _db_month_total(tenant_id, start, end)
    # Prefer the larger of memory vs DB so same-process writes aren't under-counted
    # before a concurrent read, and DB wins after restart.
    if db is None:
        totals = mem
    else:
        totals = {
            k: max(int(mem.get(k, 0)), int(db.get(k, 0)))
            for k in ("decision_count", "allow_count", "deny_count", "pending_count")
        }
    plan, limit = _plan_for_tenant(tenant_id)
    used = int(totals["decision_count"])
    state, allowed = _state_for(used, limit)
    pct = round((used / limit) * 100.0, 1) if limit > 0 else 0.0
    return MonthSummary(
        tenant_id=tenant_id,
        period_start=start.isoformat(),
        period_end=end.isoformat(),
        decisions=used,
        allow=int(totals["allow_count"]),
        deny=int(totals["deny_count"]),
        pending=int(totals["pending_count"]),
        plan_code=plan,
        monthly_limit=limit,
        used_pct=pct,
        state=state,
        recording_allowed=allowed,
    )


def recording_allowed(tenant_id: str) -> bool:
    """False when over the soft grace band — callers may skip durable history writes."""
    if not tenant_id:
        return True
    return month_summary(tenant_id).recording_allowed


def clear_memory() -> None:
    with _LOCK:
        _MEMORY.clear()
