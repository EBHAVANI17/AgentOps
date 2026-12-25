"""
Guard decisions: what an agent asked to do, what AgentOps decided, and what happened.

Default store is in-memory (unit tests, demos). When AGENTOPS_GUARD_DURABLE is on
(or auto and runtime DB credentials exist), decisions are also written to
public.guard_decisions under tenant RLS so restarts and multiple API servers share
history. Pending-run state in live_ops is still in-process (see HOSTED_VERSION_PLAN).
"""

from __future__ import annotations

import json
import logging
import os
import threading
import time
from collections import OrderedDict
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from typing import Any, Optional

ALLOW = "allow"
DENY = "deny"
PENDING = "pending"
EXPIRED = "expired"

MAX_DECISIONS = 2000
SHADOW_PREFIX = "shadow:"
SHADOW_SCAN_LIMIT = 5000

logger = logging.getLogger("agentops.guard.store")


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


@dataclass
class Decision:
    decision_id: str
    tenant_id: str
    key_label: str
    agent_id: str
    source: str
    action: str
    resource: str
    payload: str  # already scrubbed
    redacted: bool
    status: str
    reason: str
    trace_id: str
    created_at: str = field(default_factory=_now_iso)
    created_monotonic: float = field(default_factory=time.monotonic)
    decided_at: Optional[str] = None
    approval_id: Optional[str] = None
    required_quorum: int = 0
    approvers: list[str] = field(default_factory=list)
    rejected_by: Optional[str] = None
    blocked_by: Optional[str] = None
    violations: list[str] = field(default_factory=list)
    result: Optional[dict[str, Any]] = None
    # SHA-256 of the canonical arguments checked; action grants are bound to it.
    args_sha256: Optional[str] = None
    # The agent run (app/guard/runs.py) this check belonged to, if any.
    run_id: Optional[str] = None

    def public(self) -> dict[str, Any]:
        data = asdict(self)
        data.pop("created_monotonic", None)
        # Shadow tags are stored with the violations but reported apart: nothing enforced them.
        data["shadow"] = [v for v in self.violations if v.startswith(SHADOW_PREFIX)]
        data["violations"] = [v for v in self.violations if not v.startswith(SHADOW_PREFIX)]
        # Not returned: a digest of low-entropy arguments (an email) can be guessed back.
        data.pop("args_sha256", None)
        return data


def _parse_iso(value: Any) -> Optional[datetime]:
    if value is None:
        return None
    if isinstance(value, datetime):
        return value if value.tzinfo else value.replace(tzinfo=timezone.utc)
    text = str(value).strip()
    if not text:
        return None
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    try:
        dt = datetime.fromisoformat(text)
    except ValueError:
        return None
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def age_seconds(decision: Decision) -> float:
    """Wall-clock age so TTL still works after a process restart."""
    created = _parse_iso(decision.created_at)
    if created is not None:
        return max(0.0, (datetime.now(timezone.utc) - created).total_seconds())
    return max(0.0, time.monotonic() - decision.created_monotonic)


class DecisionStore:
    def __init__(self, max_items: int = MAX_DECISIONS) -> None:
        self._items: "OrderedDict[str, Decision]" = OrderedDict()
        self._lock = threading.Lock()
        self._max = max_items

    def add(self, decision: Decision) -> None:
        with self._lock:
            self._items[decision.decision_id] = decision
            while len(self._items) > self._max:
                self._items.popitem(last=False)

    def get(self, decision_id: str, tenant_id: Optional[str] = None) -> Optional[Decision]:
        with self._lock:
            d = self._items.get(decision_id)
        if d is None:
            return None
        if tenant_id is not None and d.tenant_id != tenant_id:
            return None
        return d

    def update(self, decision_id: str, **changes: Any) -> Optional[Decision]:
        with self._lock:
            d = self._items.get(decision_id)
            if d is None:
                return None
            for k, v in changes.items():
                setattr(d, k, v)
            return d

    def save(self, decision: Decision) -> Decision:
        """Upsert a fully mutated decision object (write-through after in-place edits)."""
        with self._lock:
            self._items[decision.decision_id] = decision
            while len(self._items) > self._max:
                oldest_id, _ = next(iter(self._items.items()))
                if oldest_id != decision.decision_id:
                    self._items.popitem(last=False)
                else:
                    break
        return decision

    def set_result_once(self, decision_id: str, result: dict[str, Any]) -> tuple[Optional[Decision], bool]:
        """Store the outcome the agent reports. Returns (decision, stored); stored=False if already set."""
        with self._lock:
            d = self._items.get(decision_id)
            if d is None or d.result is not None:
                return d, False
            d.result = result
            return d, True

    def recent(self, tenant_id: Optional[str] = None, limit: int = 50) -> list[Decision]:
        with self._lock:
            items = list(reversed(self._items.values()))
        if tenant_id is not None:
            items = [d for d in items if d.tenant_id == tenant_id]
        return items[: max(1, min(limit, 500))]

    def shadow_window(
        self, tenant_id: str, since: datetime, limit: int = SHADOW_SCAN_LIMIT
    ) -> tuple[int, list[Decision]]:
        """(decisions since `since`, the newest `limit` of them that carry shadow tags)."""
        with self._lock:
            items = [d for d in reversed(self._items.values()) if d.tenant_id == tenant_id]
        in_window = [d for d in items if (_parse_iso(d.created_at) or since) >= since]
        shadowed = [d for d in in_window if any(v.startswith(SHADOW_PREFIX) for v in d.violations)]
        return len(in_window), shadowed[:limit]

    def clear(self) -> None:
        with self._lock:
            self._items.clear()


def _row_to_decision(row: Any) -> Decision:
    mapping = dict(row)
    created = mapping.get("created_at")
    created_iso = created.isoformat() if isinstance(created, datetime) else str(created or _now_iso())
    decided = mapping.get("decided_at")
    decided_iso = decided.isoformat() if isinstance(decided, datetime) else (str(decided) if decided else None)
    created_dt = _parse_iso(created_iso)
    if created_dt is not None:
        created_monotonic = time.monotonic() - max(
            0.0, (datetime.now(timezone.utc) - created_dt).total_seconds()
        )
    else:
        created_monotonic = time.monotonic()

    def _list(value: Any) -> list[str]:
        if value is None:
            return []
        if isinstance(value, list):
            return [str(v) for v in value]
        if isinstance(value, str):
            try:
                parsed = json.loads(value)
            except json.JSONDecodeError:
                return []
            return [str(v) for v in parsed] if isinstance(parsed, list) else []
        return []

    result = mapping.get("result")
    if isinstance(result, str):
        try:
            result = json.loads(result)
        except json.JSONDecodeError:
            result = None

    return Decision(
        decision_id=str(mapping["decision_id"]),
        tenant_id=str(mapping["tenant_id"]),
        key_label=str(mapping["key_label"]),
        agent_id=str(mapping["agent_id"]),
        source=str(mapping.get("source") or "api"),
        action=str(mapping["action"]),
        resource=str(mapping.get("resource") or ""),
        payload=str(mapping.get("payload") or ""),
        redacted=bool(mapping.get("redacted")),
        status=str(mapping["status"]),
        reason=str(mapping.get("reason") or ""),
        trace_id=str(mapping.get("trace_id") or ""),
        created_at=created_iso,
        created_monotonic=created_monotonic,
        decided_at=decided_iso,
        approval_id=mapping.get("approval_id"),
        required_quorum=int(mapping.get("required_quorum") or 0),
        approvers=_list(mapping.get("approvers")),
        rejected_by=mapping.get("rejected_by"),
        blocked_by=mapping.get("blocked_by"),
        violations=_list(mapping.get("violations")),
        result=result if isinstance(result, dict) else None,
        args_sha256=(str(mapping["args_sha256"]) if mapping.get("args_sha256") else None),
        run_id=(str(mapping["run_id"]) if mapping.get("run_id") else None),
    )


class PersistentDecisionStore:
    """Tenant-RLS backed store on public.guard_decisions."""

    def __init__(self, session_factory) -> None:
        self._session_factory = session_factory

    def upsert(self, decision: Decision) -> None:
        import sqlalchemy as sa

        from app.db.session import tenant_session

        decided = _parse_iso(decision.decided_at)
        created = _parse_iso(decision.created_at) or datetime.now(timezone.utc)
        params = {
            "id": decision.decision_id,
            "t": decision.tenant_id,
            "label": decision.key_label,
            "agent": decision.agent_id,
            "source": decision.source,
            "action": decision.action,
            "resource": decision.resource,
            "payload": decision.payload,
            "redacted": decision.redacted,
            "status": decision.status,
            "reason": decision.reason,
            "trace": decision.trace_id,
            "created": created,
            "decided": decided,
            "approval": decision.approval_id,
            "quorum": decision.required_quorum,
            "approvers": json.dumps(list(decision.approvers)),
            "rejected": decision.rejected_by,
            "blocked": decision.blocked_by,
            "violations": json.dumps(list(decision.violations)),
            "result": json.dumps(decision.result) if decision.result is not None else None,
            "args_sha256": decision.args_sha256,
            "run_id": decision.run_id,
        }
        sql = sa.text(
            """
            INSERT INTO public.guard_decisions (
                decision_id, tenant_id, key_label, agent_id, source, action, resource,
                payload, redacted, status, reason, trace_id, created_at, decided_at,
                approval_id, required_quorum, approvers, rejected_by, blocked_by,
                violations, result, args_sha256, run_id
            ) VALUES (
                :id, :t, :label, :agent, :source, :action, :resource,
                :payload, :redacted, :status, :reason, :trace, :created, :decided,
                :approval, :quorum, CAST(:approvers AS jsonb), :rejected, :blocked,
                CAST(:violations AS jsonb), CAST(:result AS jsonb), :args_sha256, :run_id
            )
            ON CONFLICT (decision_id) DO UPDATE SET
                key_label = EXCLUDED.key_label,
                agent_id = EXCLUDED.agent_id,
                source = EXCLUDED.source,
                action = EXCLUDED.action,
                resource = EXCLUDED.resource,
                payload = EXCLUDED.payload,
                redacted = EXCLUDED.redacted,
                status = EXCLUDED.status,
                reason = EXCLUDED.reason,
                trace_id = EXCLUDED.trace_id,
                decided_at = EXCLUDED.decided_at,
                approval_id = EXCLUDED.approval_id,
                required_quorum = EXCLUDED.required_quorum,
                approvers = EXCLUDED.approvers,
                rejected_by = EXCLUDED.rejected_by,
                blocked_by = EXCLUDED.blocked_by,
                violations = EXCLUDED.violations,
                result = COALESCE(public.guard_decisions.result, EXCLUDED.result),
                args_sha256 = COALESCE(public.guard_decisions.args_sha256, EXCLUDED.args_sha256),
                run_id = COALESCE(public.guard_decisions.run_id, EXCLUDED.run_id)
            """
        )
        with tenant_session(decision.tenant_id, session_factory=self._session_factory) as session:
            session.execute(sql, params)

    def get(self, tenant_id: str, decision_id: str) -> Optional[Decision]:
        import sqlalchemy as sa

        from app.db.session import tenant_session

        with tenant_session(tenant_id, session_factory=self._session_factory) as session:
            row = session.execute(
                sa.text(
                    "SELECT * FROM public.guard_decisions "
                    "WHERE decision_id = :id AND tenant_id = :t"
                ),
                {"id": decision_id, "t": tenant_id},
            ).mappings().one_or_none()
        return _row_to_decision(row) if row else None

    def get_by_id(self, decision_id: str) -> Optional[Decision]:
        import sqlalchemy as sa

        session = self._session_factory()
        try:
            with session.begin():
                row = session.execute(
                    sa.text("SELECT * FROM public.fn_get_guard_decision(:id)"),
                    {"id": decision_id},
                ).mappings().one_or_none()
        finally:
            session.close()
        return _row_to_decision(row) if row else None

    def set_result_once(
        self, tenant_id: str, decision_id: str, result: dict[str, Any]
    ) -> tuple[Optional[Decision], bool]:
        import sqlalchemy as sa

        from app.db.session import tenant_session

        with tenant_session(tenant_id, session_factory=self._session_factory) as session:
            row = session.execute(
                sa.text(
                    """
                    UPDATE public.guard_decisions
                    SET result = CAST(:result AS jsonb)
                    WHERE decision_id = :id AND tenant_id = :t AND result IS NULL
                    RETURNING *
                    """
                ),
                {"id": decision_id, "t": tenant_id, "result": json.dumps(result)},
            ).mappings().one_or_none()
            if row is not None:
                return _row_to_decision(row), True
            existing = session.execute(
                sa.text(
                    "SELECT * FROM public.guard_decisions "
                    "WHERE decision_id = :id AND tenant_id = :t"
                ),
                {"id": decision_id, "t": tenant_id},
            ).mappings().one_or_none()
        if existing is None:
            return None, False
        return _row_to_decision(existing), False

    def recent(self, tenant_id: str, limit: int = 50) -> list[Decision]:
        import sqlalchemy as sa

        from app.db.session import tenant_session

        capped = max(1, min(limit, 500))
        with tenant_session(tenant_id, session_factory=self._session_factory) as session:
            rows = session.execute(
                sa.text(
                    "SELECT * FROM public.guard_decisions "
                    "WHERE tenant_id = :t "
                    "ORDER BY created_at DESC "
                    "LIMIT :lim"
                ),
                {"t": tenant_id, "lim": capped},
            ).mappings().all()
        return [_row_to_decision(r) for r in rows]

    def shadow_window(
        self, tenant_id: str, since: datetime, limit: int = SHADOW_SCAN_LIMIT
    ) -> tuple[int, list[Decision]]:
        import sqlalchemy as sa

        from app.db.session import tenant_session

        with tenant_session(tenant_id, session_factory=self._session_factory) as session:
            total = session.execute(
                sa.text(
                    "SELECT count(*) FROM public.guard_decisions "
                    "WHERE tenant_id = :t AND created_at >= :since"
                ),
                {"t": tenant_id, "since": since},
            ).scalar_one()
            rows = session.execute(
                sa.text(
                    "SELECT * FROM public.guard_decisions "
                    "WHERE tenant_id = :t AND created_at >= :since "
                    "AND violations::text LIKE '%\"shadow:%' "
                    "ORDER BY created_at DESC LIMIT :lim"
                ),
                {"t": tenant_id, "since": since, "lim": max(1, min(limit, SHADOW_SCAN_LIMIT))},
            ).mappings().all()
        return int(total or 0), [_row_to_decision(r) for r in rows]


# ----------------------------------------------------------------------
# Tamper-evident audit chain (app/audit/chain.py)
# ----------------------------------------------------------------------
def _sha(text: Optional[str]) -> Optional[str]:
    import hashlib

    return hashlib.sha256(text.encode("utf-8")).hexdigest() if text else None


def _audit_state(d: Decision) -> tuple:
    return (d.status, tuple(d.approvers), d.rejected_by, d.blocked_by, d.approval_id, d.decided_at)


def audit_body(d: Decision) -> dict[str, Any]:
    """What the chain records about a decision. The scrubbed payload is recorded as a hash."""
    return {
        "decision_id": d.decision_id,
        "agent_id": d.agent_id,
        "key_label": d.key_label,
        "source": d.source,
        "action": d.action,
        "resource": d.resource,
        "status": d.status,
        "reason": (d.reason or "")[:500],
        "blocked_by": d.blocked_by,
        "violations": list(d.violations)[:20],
        "approval_id": d.approval_id,
        "required_quorum": d.required_quorum,
        "approvers": list(d.approvers),
        "rejected_by": d.rejected_by,
        "payload_sha256": _sha(d.payload),
        "args_sha256": d.args_sha256,
        "redacted": d.redacted,
        "trace_id": d.trace_id,
        "run_id": d.run_id,
        "created_at": d.created_at,
        "decided_at": d.decided_at,
    }


def durable_mode() -> str:
    mode = os.getenv("AGENTOPS_GUARD_DURABLE", "auto").strip().lower()
    if mode in {"off", "false", "0", "no", "memory"}:
        return "off"
    if mode in {"on", "true", "1", "yes", "postgres"}:
        return "on"
    return "auto"


def _auto_enabled() -> bool:
    return bool(os.getenv("AGENTOPS_DB_RUNTIME_PASSWORD", "").strip())


class GuardDecisionStore:
    """
    Write-through memory + optional Postgres.

    Memory keeps same-process latency and unit tests working without a database.
    When durable mode is active, every mutation is also persisted under RLS.
    """

    def __init__(self, max_items: int = MAX_DECISIONS) -> None:
        self._memory = DecisionStore(max_items=max_items)
        self._persistent: Optional[PersistentDecisionStore] = None
        self._init_lock = threading.Lock()
        self._init_attempted = False
        # Last state written to the audit chain per decision, so a save logs only changes.
        self._audited: "OrderedDict[str, tuple]" = OrderedDict()
        self._audited_lock = threading.Lock()

    def _note_state(self, d: Decision) -> Optional[tuple]:
        """Remember d's state; returns the previous one (None if unknown)."""
        state = _audit_state(d)
        with self._audited_lock:
            prev = self._audited.pop(d.decision_id, None)
            self._audited[d.decision_id] = state
            while len(self._audited) > 10_000:
                self._audited.popitem(last=False)
        return prev

    def _chain(self, event_type: str, d: Decision, extra: Optional[dict[str, Any]] = None) -> None:
        from app.audit import chain

        body = audit_body(d)
        if extra:
            body.update(extra)
        chain.append(d.tenant_id, event_type, d.decision_id, body)

    def _ensure_persistent(self) -> Optional[PersistentDecisionStore]:
        mode = durable_mode()
        if mode == "off":
            return None
        if mode == "auto" and not _auto_enabled():
            return None
        with self._init_lock:
            if self._persistent is not None:
                return self._persistent
            if self._init_attempted and mode == "auto":
                return None
            self._init_attempted = True
            try:
                from app.db.session import get_default_session_factory

                store = PersistentDecisionStore(get_default_session_factory())
                # Probe: table/function must exist.
                session = store._session_factory()
                try:
                    with session.begin():
                        import sqlalchemy as sa

                        session.execute(sa.text("SELECT 1 FROM public.guard_decisions WHERE false"))
                finally:
                    session.close()
                self._persistent = store
                logger.info("guard decision durability enabled (postgres)")
            except Exception as exc:  # noqa: BLE001 — fall back honestly for demos/tests
                if mode == "on":
                    logger.exception("AGENTOPS_GUARD_DURABLE=on but Postgres store failed to init")
                    raise
                logger.warning("guard durable store unavailable; using memory only: %s", exc)
                self._persistent = None
            return self._persistent

    def add(self, decision: Decision) -> None:
        self._memory.add(decision)
        persistent = self._ensure_persistent()
        if persistent is not None:
            persistent.upsert(decision)
        from app.audit import chain

        self._note_state(decision)
        self._chain(chain.DECISION_CREATED, decision)
        try:
            from app.usage.meter import month_summary, record_decision

            record_decision(decision.tenant_id, decision.status)
            try:
                from app.notify.alerts import maybe_alert_deny_burst, maybe_alert_usage

                maybe_alert_deny_burst(decision.tenant_id, status=decision.status)
                maybe_alert_usage(month_summary(decision.tenant_id))
            except Exception:  # noqa: BLE001 — alerts must not break the guard path
                logger.debug("usage/deny alert skipped", exc_info=True)
        except Exception:  # noqa: BLE001 — metering must not break the guard path
            logger.exception("usage meter record_decision failed")

    def get(self, decision_id: str, tenant_id: Optional[str] = None) -> Optional[Decision]:
        persistent = self._ensure_persistent()
        if persistent is None:
            return self._memory.get(decision_id, tenant_id=tenant_id)
        # The database is the source of truth: another API server may have resolved this
        # decision (an approval signed there) since this process cached it.
        try:
            if tenant_id is not None:
                fresh = persistent.get(tenant_id, decision_id)
            else:
                fresh = persistent.get_by_id(decision_id)
        except Exception:  # noqa: BLE001 — fall back to this process's copy
            logger.warning("guard decision read failed; using cached copy", exc_info=True)
            return self._memory.get(decision_id, tenant_id=tenant_id)
        if fresh is None:
            return self._memory.get(decision_id, tenant_id=tenant_id)
        self._memory.save(fresh)
        # Changes made on another server were logged there.
        self._note_state(fresh)
        return fresh

    def update(self, decision_id: str, **changes: Any) -> Optional[Decision]:
        if self._ensure_persistent() is not None:
            # Start from the database copy so a stale cache can't overwrite another server's write.
            self.get(decision_id)
        d = self._memory.update(decision_id, **changes)
        if d is None:
            # Load from DB into memory, then apply.
            loaded = self.get(decision_id)
            if loaded is None:
                return None
            self._memory.add(loaded)
            d = self._memory.update(decision_id, **changes)
        if d is not None:
            self.save(d)
        return d

    def save(self, decision: Decision) -> Decision:
        self._memory.save(decision)
        persistent = self._ensure_persistent()
        if persistent is not None:
            persistent.upsert(decision)
        prev = self._note_state(decision)
        if prev != _audit_state(decision):
            from app.audit import chain

            self._chain(chain.DECISION_UPDATED, decision)
        return decision

    def set_result_once(
        self, decision_id: str, result: dict[str, Any], tenant_id: Optional[str] = None
    ) -> tuple[Optional[Decision], bool]:
        d = self._memory.get(decision_id, tenant_id=tenant_id)
        if d is not None and d.result is not None:
            return d, False
        persistent = self._ensure_persistent()
        if persistent is not None:
            tid = tenant_id or (d.tenant_id if d is not None else None)
            if tid is None:
                loaded = persistent.get_by_id(decision_id)
                tid = loaded.tenant_id if loaded else None
            if tid is None:
                return d, False
            stored_decision, stored = persistent.set_result_once(tid, decision_id, result)
            if stored_decision is not None:
                self._memory.save(stored_decision)
            self._chain_result(stored_decision, stored, result)
            return stored_decision, stored
        stored_decision, stored = self._memory.set_result_once(decision_id, result)
        self._chain_result(stored_decision, stored, result)
        return stored_decision, stored

    def _chain_result(self, d: Optional[Decision], stored: bool, result: dict[str, Any]) -> None:
        if d is None or not stored:
            return
        from app.audit import chain

        chain.append(
            d.tenant_id,
            chain.DECISION_RESULT,
            d.decision_id,
            {
                "decision_id": d.decision_id,
                "status": result.get("status"),
                "duration_ms": result.get("duration_ms"),
                "reported_at": result.get("reported_at"),
                "output_sha256": _sha(result.get("output")),
                "error_sha256": _sha(result.get("error")),
            },
        )

    def recent(self, tenant_id: Optional[str] = None, limit: int = 50) -> list[Decision]:
        capped = max(1, min(limit, 500))
        persistent = self._ensure_persistent()
        if persistent is None:
            return self._memory.recent(tenant_id, capped)

        if tenant_id is not None:
            db_items = persistent.recent(tenant_id, capped)
            # DB is the source of truth (another server may have resolved a decision);
            # memory only adds decisions the DB doesn't have.
            by_id = {mem.decision_id: mem for mem in self._memory.recent(tenant_id, capped)}
            by_id.update({d.decision_id: d for d in db_items})
            items = sorted(by_id.values(), key=lambda d: d.created_at, reverse=True)
            return items[:capped]

        # Console: merge every tenant we know about from API keys + memory.
        tenants: set[str] = {d.tenant_id for d in self._memory.recent(None, 500)}
        try:
            from app.guard.api_keys import configured_keys

            tenants.update(k.tenant_id for k in configured_keys())
        except Exception:  # noqa: BLE001
            pass
        by_id: dict[str, Decision] = {mem.decision_id: mem for mem in self._memory.recent(None, capped)}
        for t in sorted(tenants):
            for d in persistent.recent(t, capped):
                by_id[d.decision_id] = d
        items = sorted(by_id.values(), key=lambda d: d.created_at, reverse=True)
        return items[:capped]

    def shadow_window(
        self, tenant_id: str, since: datetime, limit: int = SHADOW_SCAN_LIMIT
    ) -> tuple[int, list[Decision]]:
        persistent = self._ensure_persistent()
        if persistent is None:
            return self._memory.shadow_window(tenant_id, since, limit)
        return persistent.shadow_window(tenant_id, since, limit)

    def clear(self) -> None:
        self._memory.clear()
        with self._audited_lock:
            self._audited.clear()


STORE = GuardDecisionStore()
