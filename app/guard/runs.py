"""
Agent runs: govern a whole run of an agent, not only its single actions.

An agent loop (ReAct, plan-and-execute, a supervisor with sub-agents) makes many guard
checks. Seen one at a time, each may look fine while the run as a whole goes wrong:
it loops on the same call, burns through tokens, wanders outside its task, or a
sub-agent does what its supervisor was never allowed to do. A run ties those checks
together (`run_id` on /api/v1/guard/check) and adds:

- Limits per run: steps, tokens, wall-clock time. A sub-agent's steps and tokens also
  count against every run above it, so delegation can't be used to escape a budget.
- Loop detection: the same call (action + resource + arguments) more than
  `max_repeats` times in one run is denied.
- Scope: `allowed_actions` patterns ("payments:refund", "crm:*", "k8s:"). A child run
  may only narrow its parent's scope, never widen it; checks must fit every ancestor.
- Plans: the agent submits its plan (actions, how many times each) and reviewers
  approve it once. Steps inside the approved plan then skip the per-action approval
  that risk or approval prefixes would ask for; anything outside it needs approval.
  Hard rules (deny prefixes, argument rules, personal data, prompt injection) still run.
  With `require_plan`, nothing runs until the plan is approved.
- Kill switch: stopping a run blocks it and every run delegated from it.

Every change is written to the tamper-evident audit chain (app/audit/chain.py).

Settings (defaults for runs that don't set their own):
  AGENTOPS_RUN_MAX_STEPS    (50)     AGENTOPS_RUN_MAX_TOKENS   (200000)
  AGENTOPS_RUN_MAX_SECONDS  (3600)   AGENTOPS_RUN_MAX_REPEATS  (3)
  AGENTOPS_RUN_PLAN_QUORUM  (2)      reviewers needed to approve a plan
  AGENTOPS_RUN_MAX_DEPTH    (4)      levels of delegation below the root run
"""

from __future__ import annotations

import copy
import hashlib
import json
import logging
import os
import re
import threading
import uuid
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from typing import Any, Callable, Iterator, Optional, Protocol

logger = logging.getLogger("agentops.guard.runs")

RUN_ID_RE = r"^[A-Za-z0-9][A-Za-z0-9_.:\-]{0,127}$"
PATTERN_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.:/\-]{0,118}[*]?$|^[*]$")
ACTIVE = "active"
STOPPED = "stopped"
COMPLETED = "completed"
FAILED = "failed"
ENDED = {STOPPED, COMPLETED, FAILED}
MAX_PLAN_STEPS = 50
MAX_SCOPE = 50
RECENT_DECISIONS = 50
MAX_FINGERPRINTS = 500


class RunError(Exception):
    def __init__(self, status_code: int, detail: str) -> None:
        super().__init__(detail)
        self.status_code = status_code
        self.detail = detail


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _iso(dt: datetime) -> str:
    return dt.isoformat()


def _parse(value: str) -> datetime:
    return datetime.fromisoformat(value)


def _env_int(name: str, default: int, lo: int, hi: int) -> int:
    try:
        value = int(os.getenv(name, str(default)).strip())
    except ValueError:
        return default
    return max(lo, min(hi, value))


def defaults() -> dict[str, int]:
    return {
        "max_steps": _env_int("AGENTOPS_RUN_MAX_STEPS", 50, 1, 100_000),
        "max_tokens": _env_int("AGENTOPS_RUN_MAX_TOKENS", 200_000, 1, 1_000_000_000),
        "max_seconds": _env_int("AGENTOPS_RUN_MAX_SECONDS", 3600, 1, 30 * 86400),
        "max_repeats": _env_int("AGENTOPS_RUN_MAX_REPEATS", 3, 1, 1000),
    }


def plan_quorum() -> int:
    return _env_int("AGENTOPS_RUN_PLAN_QUORUM", 2, 1, 5)


def max_depth() -> int:
    return _env_int("AGENTOPS_RUN_MAX_DEPTH", 4, 0, 10)


# ----------------------------------------------------------------------
# Action patterns
# ----------------------------------------------------------------------
def _prefix(pattern: str) -> Optional[str]:
    """Prefix for a prefix pattern ("crm:*", "crm:" or "*"), None for an exact action."""
    if pattern == "*":
        return ""
    if pattern.endswith("*"):
        return pattern[:-1]
    if pattern.endswith(":"):
        return pattern
    return None


def matches(pattern: str, action: str) -> bool:
    pre = _prefix(pattern)
    return action == pattern if pre is None else action.startswith(pre)


def covers(outer: str, inner: str) -> bool:
    """Does every action `inner` can match also match `outer`?"""
    outer_pre, inner_pre = _prefix(outer), _prefix(inner)
    if outer_pre is None:
        return inner_pre is None and inner == outer
    if inner_pre is None:
        return inner.startswith(outer_pre)
    return inner_pre.startswith(outer_pre)


def _check_patterns(patterns: list[str], what: str) -> list[str]:
    out: list[str] = []
    for p in patterns:
        p = str(p).strip()
        if not PATTERN_RE.match(p):
            raise RunError(422, f"Invalid {what} pattern {p!r}: use an action, a prefix ending in ':' or '*', or '*'.")
        if p not in out:
            out.append(p)
    return out


# ----------------------------------------------------------------------
# Model
# ----------------------------------------------------------------------
@dataclass
class PlanStep:
    action: str
    resource: str = "*"
    max_times: int = 1
    used: int = 0
    note: str = ""


@dataclass
class Run:
    tenant_id: str
    run_id: str
    agent_id: str
    root_run_id: str
    parent_run_id: Optional[str] = None
    depth: int = 0
    goal: str = ""
    status: str = ACTIVE
    stop_reason: Optional[str] = None
    stopped_by: Optional[str] = None
    max_steps: int = 50
    max_tokens: int = 200_000
    max_seconds: int = 3600
    max_repeats: int = 3
    allowed_actions: list[str] = field(default_factory=list)
    require_plan: bool = False
    steps: int = 0
    tokens: int = 0
    denied_steps: int = 0
    repeats: dict[str, int] = field(default_factory=dict)
    plan: list[PlanStep] = field(default_factory=list)
    plan_status: str = "none"  # none | pending | approved | rejected
    plan_version: int = 0
    plan_digest: Optional[str] = None
    plan_quorum: int = 2
    plan_signatures: dict[str, str] = field(default_factory=dict)
    plan_rejected_by: Optional[str] = None
    plan_reject_reason: Optional[str] = None
    decisions: list[str] = field(default_factory=list)
    created_at: str = field(default_factory=lambda: _iso(_now()))
    updated_at: str = field(default_factory=lambda: _iso(_now()))
    ended_at: Optional[str] = None

    def state(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_state(cls, data: dict[str, Any]) -> "Run":
        data = dict(data)
        data["plan"] = [PlanStep(**s) for s in data.get("plan") or []]
        known = set(cls.__dataclass_fields__)
        return cls(**{k: v for k, v in data.items() if k in known})

    def elapsed_seconds(self) -> float:
        return max(0.0, (_now() - _parse(self.created_at)).total_seconds())

    def public(self) -> dict[str, Any]:
        data = self.state()
        data.pop("repeats", None)
        data.pop("plan_signatures", None)
        data["plan_approvers"] = sorted(self.plan_signatures)
        data["elapsed_seconds"] = round(self.elapsed_seconds(), 3)
        data["remaining"] = {
            "steps": max(0, self.max_steps - self.steps),
            "tokens": max(0, self.max_tokens - self.tokens),
            "seconds": max(0, int(self.max_seconds - self.elapsed_seconds())),
        }
        return data


def plan_digest(plan: list[PlanStep], version: int) -> str:
    from agentops_client.canonical import canonicalize_json_rfc8785

    body = {"v": version, "steps": [{"action": s.action, "resource": s.resource, "max_times": s.max_times} for s in plan]}
    return hashlib.sha256(canonicalize_json_rfc8785(body)).hexdigest()


def fingerprint(action: str, resource: str, args_digest: Optional[str], payload: str) -> str:
    text = "\n".join([action, resource, args_digest or "", payload or ""])
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:32]


# ----------------------------------------------------------------------
# Storage
# ----------------------------------------------------------------------
class Backend(Protocol):
    name: str

    def create(self, run: Run) -> None: ...

    def get(self, tenant_id: str, run_id: str) -> Optional[Run]: ...

    def mutate(self, tenant_id: str, run_id: str, fn: Callable[[list[Run]], Any]) -> Any:
        """Lock the run and its ancestors (run first, root last), call fn, save them."""

    def recent(self, tenant_id: str, limit: int) -> list[Run]: ...

    def children(self, tenant_id: str, run_id: str) -> list[Run]: ...


class MemoryBackend:
    name = "memory"

    def __init__(self) -> None:
        self._runs: dict[tuple[str, str], Run] = {}
        self._lock = threading.RLock()

    def create(self, run: Run) -> None:
        with self._lock:
            key = (run.tenant_id, run.run_id)
            if key in self._runs:
                raise RunError(409, f"Run '{run.run_id}' already exists.")
            self._runs[key] = copy.deepcopy(run)

    def get(self, tenant_id: str, run_id: str) -> Optional[Run]:
        with self._lock:
            run = self._runs.get((tenant_id, run_id))
            return copy.deepcopy(run) if run else None

    def mutate(self, tenant_id: str, run_id: str, fn: Callable[[list[Run]], Any]) -> Any:
        with self._lock:
            chain = self._ancestry(tenant_id, run_id)
            working = copy.deepcopy(chain)
            result = fn(working)
            for run in working:
                run.updated_at = _iso(_now())
                self._runs[(tenant_id, run.run_id)] = run
            return result

    def _ancestry(self, tenant_id: str, run_id: str) -> list[Run]:
        chain: list[Run] = []
        current = self._runs.get((tenant_id, run_id))
        if current is None:
            raise RunError(404, "Run not found.")
        while current is not None and len(chain) <= 11:
            chain.append(current)
            current = self._runs.get((tenant_id, current.parent_run_id)) if current.parent_run_id else None
        return chain

    def recent(self, tenant_id: str, limit: int) -> list[Run]:
        with self._lock:
            runs = [r for (t, _), r in self._runs.items() if t == tenant_id]
        runs.sort(key=lambda r: r.created_at, reverse=True)
        return [copy.deepcopy(r) for r in runs[:limit]]

    def children(self, tenant_id: str, run_id: str) -> list[Run]:
        with self._lock:
            return [copy.deepcopy(r) for (t, _), r in self._runs.items() if t == tenant_id and r.parent_run_id == run_id]


class PostgresBackend:
    name = "postgres"

    def __init__(self, session_factory: Any) -> None:
        self._session_factory = session_factory

    def _session(self, tenant_id: str):
        from app.db.session import tenant_session

        return tenant_session(tenant_id, session_factory=self._session_factory)

    @staticmethod
    def _row(row: Any) -> Run:
        state = row["state"]
        if isinstance(state, str):
            state = json.loads(state)
        return Run.from_state(state)

    def _params(self, run: Run) -> dict[str, Any]:
        return {
            "t": run.tenant_id,
            "id": run.run_id,
            "parent": run.parent_run_id,
            "root": run.root_run_id,
            "depth": run.depth,
            "agent": run.agent_id,
            "status": run.status,
            "state": json.dumps(run.state()),
        }

    def create(self, run: Run) -> None:
        import sqlalchemy as sa

        with self._session(run.tenant_id) as s:
            inserted = s.execute(
                sa.text(
                    """
                    INSERT INTO public.agent_runs
                        (tenant_id, run_id, parent_run_id, root_run_id, depth, agent_id, status, state)
                    VALUES (:t, :id, :parent, :root, :depth, :agent, :status, CAST(:state AS jsonb))
                    ON CONFLICT (tenant_id, run_id) DO NOTHING
                    RETURNING run_id
                    """
                ),
                self._params(run),
            ).first()
        if inserted is None:
            raise RunError(409, f"Run '{run.run_id}' already exists.")

    def get(self, tenant_id: str, run_id: str) -> Optional[Run]:
        import sqlalchemy as sa

        with self._session(tenant_id) as s:
            row = s.execute(
                sa.text("SELECT state FROM public.agent_runs WHERE tenant_id = :t AND run_id = :id"),
                {"t": tenant_id, "id": run_id},
            ).mappings().one_or_none()
        return self._row(row) if row else None

    def mutate(self, tenant_id: str, run_id: str, fn: Callable[[list[Run]], Any]) -> Any:
        import sqlalchemy as sa

        with self._session(tenant_id) as s:
            ids: list[str] = []
            current: Optional[str] = run_id
            while current and len(ids) <= 11:
                row = s.execute(
                    sa.text("SELECT parent_run_id FROM public.agent_runs WHERE tenant_id = :t AND run_id = :id"),
                    {"t": tenant_id, "id": current},
                ).first()
                if row is None:
                    if not ids:
                        raise RunError(404, "Run not found.")
                    break
                ids.append(current)
                current = row[0]
            # Lock root first so concurrent checks in one tree lock in the same order.
            rows = s.execute(
                sa.text(
                    "SELECT run_id, state FROM public.agent_runs "
                    "WHERE tenant_id = :t AND run_id = ANY(:ids) ORDER BY depth FOR UPDATE"
                ),
                {"t": tenant_id, "ids": ids},
            ).mappings().all()
            by_id = {r["run_id"]: self._row(r) for r in rows}
            chain = [by_id[i] for i in ids if i in by_id]
            result = fn(chain)
            for run in chain:
                run.updated_at = _iso(_now())
                s.execute(
                    sa.text(
                        "UPDATE public.agent_runs SET status = :status, state = CAST(:state AS jsonb), "
                        "updated_at = now() WHERE tenant_id = :t AND run_id = :id"
                    ),
                    self._params(run),
                )
            return result

    def recent(self, tenant_id: str, limit: int) -> list[Run]:
        import sqlalchemy as sa

        with self._session(tenant_id) as s:
            rows = s.execute(
                sa.text(
                    "SELECT state FROM public.agent_runs WHERE tenant_id = :t "
                    "ORDER BY created_at DESC LIMIT :lim"
                ),
                {"t": tenant_id, "lim": limit},
            ).mappings().all()
        return [self._row(r) for r in rows]

    def children(self, tenant_id: str, run_id: str) -> list[Run]:
        import sqlalchemy as sa

        with self._session(tenant_id) as s:
            rows = s.execute(
                sa.text(
                    "SELECT state FROM public.agent_runs WHERE tenant_id = :t AND parent_run_id = :id "
                    "ORDER BY created_at LIMIT 200"
                ),
                {"t": tenant_id, "id": run_id},
            ).mappings().all()
        return [self._row(r) for r in rows]


_MEMORY = MemoryBackend()
_BACKEND: Optional[Backend] = None
_BACKEND_FOR: Optional[tuple] = None
_FORCED = False
_LOCK = threading.Lock()


def _setting() -> tuple:
    from app.audit.chain import durable_mode

    return (durable_mode(), bool(os.getenv("AGENTOPS_DB_RUNTIME_PASSWORD", "").strip()))


def _probe() -> Backend:
    mode, has_db = _setting()
    if mode == "off" or (mode == "auto" and not has_db):
        return _MEMORY
    try:
        import sqlalchemy as sa

        from app.db.session import get_default_session_factory

        factory = get_default_session_factory()
        session = factory()
        try:
            with session.begin():
                session.execute(sa.text("SELECT 1 FROM public.agent_runs WHERE false"))
        finally:
            session.close()
        logger.info("agent runs in postgres")
        return PostgresBackend(factory)
    except Exception as exc:  # noqa: BLE001
        if mode == "on":
            logger.exception("AGENTOPS_GUARD_DURABLE=on but agent_runs is not available")
            raise
        logger.warning("agent runs unavailable in postgres; using this process's memory: %s", exc)
        return _MEMORY


def backend() -> Backend:
    global _BACKEND, _BACKEND_FOR
    with _LOCK:
        if _FORCED and _BACKEND is not None:
            return _BACKEND
        setting = _setting()
        if _BACKEND is None or _BACKEND_FOR != setting:
            _BACKEND = _probe()
            _BACKEND_FOR = setting
        return _BACKEND


def use_backend(new: Optional[Backend]) -> None:
    """Tests: force a backend (None = choose again, with fresh memory)."""
    global _BACKEND, _BACKEND_FOR, _FORCED, _MEMORY
    with _LOCK:
        if new is None:
            _MEMORY = MemoryBackend()
        _BACKEND = new
        _BACKEND_FOR = None
        _FORCED = new is not None


def _chain(tenant_id: str, event: str, run: Run, data: dict[str, Any]) -> None:
    from app.audit import chain

    chain.append(tenant_id, event, run.run_id, {"run_id": run.run_id, "root_run_id": run.root_run_id, **data})


# ----------------------------------------------------------------------
# Lifecycle
# ----------------------------------------------------------------------
def create(
    tenant_id: str,
    agent_id: str,
    *,
    run_id: Optional[str] = None,
    parent_run_id: Optional[str] = None,
    goal: str = "",
    limits: Optional[dict[str, Optional[int]]] = None,
    allowed_actions: Optional[list[str]] = None,
    require_plan: bool = False,
) -> Run:
    run_id = run_id or f"run-{uuid.uuid4().hex}"
    if not re.match(RUN_ID_RE, run_id):
        raise RunError(422, "Invalid run_id.")
    base = defaults()
    requested = {k: v for k, v in (limits or {}).items() if v is not None and k in base}
    chosen = {**base, **requested}
    scope = _check_patterns(list(allowed_actions or []), "allowed_actions")[:MAX_SCOPE]
    parent: Optional[Run] = None
    if parent_run_id:
        parent = backend().get(tenant_id, parent_run_id)
        if parent is None:
            raise RunError(404, "Parent run not found.")
        if parent.status in ENDED:
            raise RunError(409, f"Parent run is {parent.status}; it can't delegate.")
        if parent.depth + 1 > max_depth():
            raise RunError(409, f"Delegation is limited to {max_depth()} levels.")
        # Narrow, never widen: inherit the parent's scope, and any narrower scope must fit in it.
        if parent.allowed_actions:
            if not scope:
                scope = list(parent.allowed_actions)
            outside = [p for p in scope if not any(covers(q, p) for q in parent.allowed_actions)]
            if outside:
                raise RunError(403, f"A sub-agent can't be given more than its parent run may do: {', '.join(outside)}.")
        # Never more budget than the parent has left.
        chosen["max_steps"] = min(chosen["max_steps"], max(0, parent.max_steps - parent.steps))
        chosen["max_tokens"] = min(chosen["max_tokens"], max(0, parent.max_tokens - parent.tokens))
        chosen["max_seconds"] = min(chosen["max_seconds"], max(0, int(parent.max_seconds - parent.elapsed_seconds())))
        chosen["max_repeats"] = min(chosen["max_repeats"], parent.max_repeats)
        if chosen["max_steps"] < 1 or chosen["max_seconds"] < 1:
            raise RunError(409, "The parent run has no budget left to delegate.")
        require_plan = require_plan or parent.require_plan
    from app.observability.scrubber import SensitiveDataScrubber

    run = Run(
        tenant_id=tenant_id,
        run_id=run_id,
        agent_id=agent_id,
        root_run_id=parent.root_run_id if parent else run_id,
        parent_run_id=parent.run_id if parent else None,
        depth=parent.depth + 1 if parent else 0,
        goal=SensitiveDataScrubber.scrub_text(goal or "")[:500],
        allowed_actions=scope,
        require_plan=require_plan,
        plan_quorum=plan_quorum(),
        **chosen,
    )
    backend().create(run)
    from app.audit import chain

    _chain(
        tenant_id,
        chain.RUN_CREATED,
        run,
        {
            "agent_id": agent_id,
            "parent_run_id": run.parent_run_id,
            "depth": run.depth,
            "limits": {k: getattr(run, k) for k in base},
            "allowed_actions": scope,
            "require_plan": run.require_plan,
        },
    )
    return run


def get(tenant_id: str, run_id: str) -> Run:
    run = backend().get(tenant_id, run_id)
    if run is None:
        raise RunError(404, "Run not found.")
    return run


def tree(tenant_id: str, run_id: str, depth: int = 0) -> dict[str, Any]:
    run = get(tenant_id, run_id)
    out = run.public()
    if depth < max_depth():
        out["children"] = [tree(tenant_id, c.run_id, depth + 1) for c in backend().children(tenant_id, run_id)]
    return out


def recent(tenant_id: str, limit: int = 50) -> list[Run]:
    return backend().recent(tenant_id, max(1, min(limit, 200)))


def submit_plan(tenant_id: str, run_id: str, agent_id: str, steps: list[dict[str, Any]]) -> Run:
    if not steps:
        raise RunError(422, "A plan needs at least one step.")
    if len(steps) > MAX_PLAN_STEPS:
        raise RunError(422, f"A plan has at most {MAX_PLAN_STEPS} steps.")
    plan: list[PlanStep] = []
    for raw in steps:
        action = _check_patterns([str(raw.get("action", ""))], "plan action")[0]
        resource = str(raw.get("resource") or "*").strip()[:200] or "*"
        times = int(raw.get("max_times") or 1)
        if not 1 <= times <= 1000:
            raise RunError(422, "max_times must be between 1 and 1000.")
        plan.append(PlanStep(action=action, resource=resource, max_times=times, note=str(raw.get("note") or "")[:200]))

    def apply(chain_runs: list[Run]) -> Run:
        run = chain_runs[0]
        if run.agent_id != agent_id:
            raise RunError(403, "Only the run's own agent can submit its plan.")
        if run.status in ENDED:
            raise RunError(409, f"Run is {run.status}.")
        for step in plan:
            for anc in chain_runs:
                if anc.allowed_actions and not any(covers(q, step.action) for q in anc.allowed_actions):
                    raise RunError(403, f"Plan step {step.action!r} is outside what run {anc.run_id!r} may do.")
        run.plan = plan
        run.plan_version += 1
        run.plan_digest = plan_digest(plan, run.plan_version)
        run.plan_status = "pending"
        run.plan_signatures = {}
        run.plan_rejected_by = None
        run.plan_reject_reason = None
        return copy.deepcopy(run)

    run = backend().mutate(tenant_id, run_id, apply)
    from app.audit import chain

    _chain(
        tenant_id,
        chain.RUN_PLAN_SUBMITTED,
        run,
        {"plan_version": run.plan_version, "plan_digest": run.plan_digest, "steps": [asdict(s) for s in run.plan]},
    )
    _notify_plan(run)
    return run


def _notify_plan(run: Run, changed: bool = False) -> None:
    try:
        from app.integrations import slack

        (slack.notify_plan_changed if changed else slack.notify_plan_pending)(run)
    except Exception:  # noqa: BLE001 — notifications never break the run
        logger.debug("plan notification skipped", exc_info=True)


class _PlanRequest:
    """The plan, shaped like an approval request so approval signatures can bind to it."""

    def __init__(self, run: Run) -> None:
        self.approval_id = f"plan:{run.run_id}:v{run.plan_version}"
        self.tenant_id = run.tenant_id
        self.tool_name = "run.plan"
        self.tool_version = str(run.plan_version)
        self.risk_tier = "PLAN"
        self.args_digest = run.plan_digest or ""
        self.nonce = f"{run.run_id}:v{run.plan_version}"


def plan_signing_payload(tenant_id: str, run_id: str, approver_id: str) -> dict[str, Any]:
    from app.approvals import signatures

    run = get(tenant_id, run_id)
    if run.plan_status != "pending":
        raise RunError(409, f"No plan is waiting for approval (plan is '{run.plan_status}').")
    claims = signatures.claims_for(_PlanRequest(run), approver_id)
    return {"claims": claims, "signing_text": signatures.signing_text(claims), "plan": [asdict(s) for s in run.plan]}


def _check_version(run: Run, expected_version: Optional[int]) -> None:
    if expected_version is not None and run.plan_version != expected_version:
        raise RunError(409, f"The plan changed (now version {run.plan_version}); review the new one.")


def approve_plan(
    tenant_id: str,
    run_id: str,
    approver_id: str,
    *,
    channel: str = "console",
    signature: Optional[str] = None,
    expected_version: Optional[int] = None,
) -> Run:
    from app.approvals import signatures

    approver = approver_id.strip().casefold()
    holder: dict[str, Any] = {}

    def apply(chain_runs: list[Run]) -> Run:
        run = chain_runs[0]
        _check_version(run, expected_version)
        if run.plan_status != "pending":
            raise RunError(409, f"No plan is waiting for approval (plan is '{run.plan_status}').")
        if run.status in ENDED:
            raise RunError(409, f"Run is {run.status}.")
        if approver == run.agent_id.strip().casefold() or any(
            approver == a.agent_id.strip().casefold() for a in chain_runs
        ):
            raise RunError(400, "An agent in this run can't approve its own plan.")
        if approver in run.plan_signatures:
            raise RunError(400, f"Reviewer '{approver}' already approved this plan.")
        try:
            claims, record = signatures.attest(_PlanRequest(run), approver, channel, signature)
        except signatures.SignatureError as exc:
            raise RunError(exc.status_code, exc.detail) from exc
        run.plan_signatures[approver] = record
        holder.update(claims=claims, record=record)
        if len(run.plan_signatures) >= run.plan_quorum:
            run.plan_status = "approved"
        return copy.deepcopy(run)

    run = backend().mutate(tenant_id, run_id, apply)
    from app.audit import chain

    _chain(
        tenant_id,
        chain.APPROVAL_SIGNED,
        run,
        {"claims": holder["claims"], "record": json.loads(holder["record"]), "plan_version": run.plan_version},
    )
    if run.plan_status == "approved":
        _chain(
            tenant_id,
            chain.RUN_PLAN_APPROVED,
            run,
            {"plan_version": run.plan_version, "plan_digest": run.plan_digest, "approvers": sorted(run.plan_signatures)},
        )
    _notify_plan(run, changed=True)
    return run


def reject_plan(
    tenant_id: str, run_id: str, approver_id: str, reason: str = "", *, expected_version: Optional[int] = None
) -> Run:
    from app.observability.scrubber import SensitiveDataScrubber

    approver = approver_id.strip().casefold()
    reason = SensitiveDataScrubber.scrub_text(reason.strip())[:500] or "No reason given."

    def apply(chain_runs: list[Run]) -> Run:
        run = chain_runs[0]
        _check_version(run, expected_version)
        if run.plan_status not in {"pending", "approved"}:
            raise RunError(409, f"There is no plan to reject (plan is '{run.plan_status}').")
        run.plan_status = "rejected"
        run.plan_rejected_by = approver
        run.plan_reject_reason = reason
        return copy.deepcopy(run)

    run = backend().mutate(tenant_id, run_id, apply)
    from app.audit import chain

    _chain(tenant_id, chain.RUN_PLAN_REJECTED, run, {"plan_version": run.plan_version, "rejected_by": approver, "reason": reason})
    _notify_plan(run, changed=True)
    return run


def stop(tenant_id: str, run_id: str, by: str, reason: str = "") -> Run:
    """Kill switch. Runs delegated from this one are blocked too (checks look at ancestors)."""
    from app.observability.scrubber import SensitiveDataScrubber

    reason = SensitiveDataScrubber.scrub_text(reason.strip())[:500] or "Stopped by an operator."

    def apply(chain_runs: list[Run]) -> Run:
        run = chain_runs[0]
        if run.status in ENDED:
            raise RunError(409, f"Run is already {run.status}.")
        run.status = STOPPED
        run.stop_reason = reason
        run.stopped_by = by
        run.ended_at = _iso(_now())
        return copy.deepcopy(run)

    run = backend().mutate(tenant_id, run_id, apply)
    from app.audit import chain

    _chain(tenant_id, chain.RUN_STOPPED, run, {"stopped_by": by, "reason": reason})
    return run


def finish(tenant_id: str, run_id: str, agent_id: str, outcome: str) -> Run:
    if outcome not in {COMPLETED, FAILED}:
        raise RunError(422, "status must be 'completed' or 'failed'.")

    def apply(chain_runs: list[Run]) -> Run:
        run = chain_runs[0]
        if run.agent_id != agent_id:
            raise RunError(403, "Only the run's own agent can finish it.")
        if run.status in ENDED:
            raise RunError(409, f"Run is already {run.status}.")
        run.status = outcome
        run.ended_at = _iso(_now())
        return copy.deepcopy(run)

    run = backend().mutate(tenant_id, run_id, apply)
    from app.audit import chain

    _chain(
        tenant_id,
        chain.RUN_FINISHED,
        run,
        {"status": outcome, "steps": run.steps, "tokens": run.tokens, "denied_steps": run.denied_steps},
    )
    return run


# ----------------------------------------------------------------------
# The check
# ----------------------------------------------------------------------
@dataclass
class RunOutcome:
    run_id: str
    deny: bool = False
    reason: str = ""
    violation: Optional[str] = None
    plan_covered: bool = False
    plan_approvers: list[str] = field(default_factory=list)
    plan_step: Optional[int] = None
    require_approval: bool = False
    approval_reason: str = ""
    run: Optional[dict[str, Any]] = None


def evaluate(
    tenant_id: str,
    run_id: str,
    *,
    agent_id: str,
    action: str,
    resource: str,
    tokens: int,
    fp: str,
) -> RunOutcome:
    """Check one guard request against its run and ancestors, and count it.

    A request that passes the run checks counts as a step (steps and tokens on the run and
    every ancestor; the call's fingerprint on the run). A denied one is only counted as denied.
    """

    def apply(chain_runs: list[Run]) -> RunOutcome:
        run = chain_runs[0]
        out = RunOutcome(run_id=run.run_id)

        def deny(tag: str, reason: str) -> RunOutcome:
            out.deny, out.violation, out.reason = True, f"run:{tag}", reason
            run.denied_steps += 1
            out.run = run.public()
            return out

        if run.agent_id != agent_id:
            return deny("wrong_agent", f"Run '{run.run_id}' belongs to agent '{run.agent_id}', not '{agent_id}'.")
        for anc in chain_runs:
            if anc.status in ENDED:
                who = "This run" if anc is run else f"Parent run '{anc.run_id}'"
                detail = f": {anc.stop_reason}" if anc.stop_reason else "."
                return deny(anc.status, f"{who} is {anc.status}{detail}")
        for anc in chain_runs:
            label = "this run" if anc is run else f"parent run '{anc.run_id}'"
            if anc.steps + 1 > anc.max_steps:
                return deny("max_steps", f"Step limit reached for {label} ({anc.max_steps} steps).")
            if anc.tokens + tokens > anc.max_tokens:
                return deny("max_tokens", f"Token budget exceeded for {label} ({anc.tokens} + {tokens} > {anc.max_tokens}).")
            if anc.elapsed_seconds() > anc.max_seconds:
                return deny("max_seconds", f"Time limit reached for {label} ({anc.max_seconds} s).")
            if anc.allowed_actions and not any(matches(p, action) for p in anc.allowed_actions):
                return deny("scope", f"'{action}' is outside what {label} may do ({', '.join(anc.allowed_actions)}).")
        if run.repeats.get(fp, 0) + 1 > run.max_repeats:
            return deny(
                "loop",
                f"Loop detected: this exact call was already made {run.repeats[fp]} times in this run "
                f"(limit {run.max_repeats}).",
            )
        if run.require_plan and run.plan_status != "approved":
            state = {"none": "no plan was submitted", "pending": "the plan is waiting for approval",
                     "rejected": "the plan was rejected"}.get(run.plan_status, run.plan_status)
            return deny("plan_required", f"This run needs an approved plan before it acts; {state}.")

        if run.plan_status == "approved":
            for i, step in enumerate(run.plan):
                if step.used < step.max_times and matches(step.action, action) and (
                    step.resource == "*" or _resource_match(step.resource, resource)
                ):
                    step.used += 1
                    out.plan_covered = True
                    out.plan_step = i
                    out.plan_approvers = sorted(run.plan_signatures)
                    break
            if not out.plan_covered:
                out.require_approval = True
                out.approval_reason = "Not part of the approved plan (or its uses are spent): a reviewer must approve it."

        for anc in chain_runs:
            anc.steps += 1
            anc.tokens += tokens
        run.repeats[fp] = run.repeats.get(fp, 0) + 1
        if len(run.repeats) > MAX_FINGERPRINTS:
            for key in list(run.repeats)[: len(run.repeats) - MAX_FINGERPRINTS]:
                run.repeats.pop(key, None)
        out.run = run.public()
        return out

    return backend().mutate(tenant_id, run_id, apply)


def _resource_match(pattern: str, resource: str) -> bool:
    if pattern.endswith("*"):
        return resource.startswith(pattern[:-1])
    return resource == pattern


def record_decision(tenant_id: str, run_id: str, decision_id: str) -> None:
    def apply(chain_runs: list[Run]) -> None:
        run = chain_runs[0]
        run.decisions = [*run.decisions, decision_id][-RECENT_DECISIONS:]

    try:
        backend().mutate(tenant_id, run_id, apply)
    except Exception:  # noqa: BLE001 — bookkeeping only
        logger.warning("could not link decision %s to run %s", decision_id, run_id, exc_info=True)


def iter_tree(tenant_id: str, run_id: str) -> Iterator[Run]:
    yield get(tenant_id, run_id)
    for child in backend().children(tenant_id, run_id):
        yield from iter_tree(tenant_id, child.run_id)
