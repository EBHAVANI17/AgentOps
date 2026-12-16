"""
Phase 3.5 production worker loop (durable, atomic).

Drains `public.approval_outbox` via `public.claim_approval_for_dispatch()`,
executes the registered tool through the REAL `app.tools.executor.ToolExecutor`
(governed authorization + arg/output validation + durable audit), marks the
outbox `dispatched_complete`, writes `execution_succeeded`, and emits
`execution_completed` on the SSE bus.

HONESTY NOTE: this is a single-process, in-process worker (no external Celery
worker fleet, no OS-level sandbox process isolation here; see Phase 3.2
deferrals). Atomicity + no-double-claim come from PostgreSQL `FOR UPDATE
SKIP LOCKED`. The transient notification is PostgreSQL `NOTIFY agent_dispatch`
(see `app.router.tasks`); the durable outbox remains the source of truth, so a
worker can also simply poll `claim_approval_for_dispatch`.
"""

from __future__ import annotations

import logging
from typing import Any

import sqlalchemy as sa

from app.db.repository import AuditRepository
from app.db.session import set_tenant_context, tenant_session
from app.observability.events import EVENT_BUS
from app.security.identity import AgentIdentity
from app.tools.audit import AuditEvent, AuditEventType
from app.tools.executor import ToolExecutor, ToolInvocationRequest

logger = logging.getLogger("agentops.worker")


def _checkpoint(session, tenant_id: str, task_id: str, snapshot: dict) -> None:
    """Append a monotonic multi-turn checkpoint to public.task_checkpoints."""
    import json as _json

    next_seq = session.execute(
        sa.text("SELECT COALESCE(MAX(checkpoint_sequence), 0) + 1 FROM public.task_checkpoints WHERE task_id = :t"),
        {"t": task_id},
    ).scalar_one()
    session.execute(
        sa.text(
            "INSERT INTO public.task_checkpoints (task_id, tenant_id, checkpoint_sequence, snapshot_state, created_at) "
            "VALUES (:t, :tenant, :seq, CAST(:snap AS jsonb), now())"
        ),
        {"t": task_id, "tenant": tenant_id, "seq": next_seq, "snap": _json.dumps(snapshot)},
    )


CLAIM_SQL = sa.text("SELECT * FROM public.claim_approval_for_dispatch(:dispatch_id, :lease_seconds, :tool_class)")


class TaskWorker:
    def __init__(
        self,
        *,
        executor: ToolExecutor,
        session_factory,
        identity: AgentIdentity,
        dispatch_id: str = "worker-01",
        lease_seconds: int = 60,
        tool_class: str = "class_c",
    ) -> None:
        self._executor = executor
        self._session_factory = session_factory
        self._identity = identity
        self._dispatch_id = dispatch_id
        self._lease_seconds = lease_seconds
        self._tool_class = tool_class

    def process_one(self, approval=None) -> dict[str, Any] | None:
        """Claim and process at most one outbox item. Returns a summary, or None when idle.

        Crash-safe (see app/orchestration/dispatch.py): the run is bracketed by a
        fenced "executing" checkpoint and a fenced completion, so a worker that lost
        its lease writes nothing, and a re-claimed item whose earlier attempt may
        have run a non-idempotent tool is parked for reconciliation, not re-run.

        `approval`: optional app.security.authorization.VerifiedApprovalGrant for
        high-risk tools; otherwise the grant staged by POST /approve is used.
        Raises DispatchItemFailed when the item failed (outcome already recorded).
        """
        from dataclasses import replace

        from app.orchestration import dispatch

        # Claim in its own committed transaction so the lease is visible.
        with tenant_session(self._identity.tenant_id, session_factory=self._session_factory) as session:
            row = session.execute(
                CLAIM_SQL,
                {"dispatch_id": self._dispatch_id, "lease_seconds": self._lease_seconds, "tool_class": self._tool_class},
            ).mappings().one_or_none()

        if row is None:
            return None

        row = dict(row)
        tenant_id = row["tenant_id"]
        task_id = row["task_id"]
        execution_id = row["execution_id"]
        outbox_id = row["outbox_id"]
        tool_name = row.get("tool_name")
        tool_version = row.get("tool_version") or "1.0.0"

        snapshot = row.get("payload_snapshot") or {}
        pending_call = snapshot.get("pending_tool_call") if isinstance(snapshot, dict) else None
        args = pending_call or (snapshot.get("parameters") if isinstance(snapshot, dict) else None) or {}
        if not args:
            # Resume the pending call from the latest durable checkpoint (multi-turn resume).
            args = self._pending_from_checkpoint(tenant_id, task_id)
        ref = replace(dispatch.ClaimRef.from_row(row, self._dispatch_id), args=args if isinstance(args, dict) else {})
        contract = self._executor.contract_for(tool_name, tool_version) if tool_name else None
        rerun_safe = contract is None or contract.idempotent
        summary = {"task_id": task_id, "execution_id": execution_id, "outbox_id": str(outbox_id), "tool_name": tool_name}

        EVENT_BUS.publish(task_id, "worker_claimed", {"worker_id": self._dispatch_id, "assignment_generation": row["assignment_generation"]})

        # An earlier claim started this execution and never finished: the tool may already have run.
        with tenant_session(tenant_id, session_factory=self._session_factory) as session:
            set_tenant_context(session, tenant_id)
            unfinished = dispatch.unfinished_previous_attempt(session, ref)
        if unfinished and not rerun_safe:
            with tenant_session(tenant_id, session_factory=self._session_factory) as session:
                parked = dispatch.park_for_reconciliation(
                    session, ref, agent_id=self._identity.agent_id, tool_name=tool_name, tool_version=tool_version,
                    reason="previous attempt started a non-idempotent tool and did not finish",
                )
            status_ = "reconciliation_required" if parked else "lease_lost"
            EVENT_BUS.publish(task_id, status_, {"execution_id": execution_id})
            return {**summary, "status": status_, "output": None}

        if approval is None and ref.approval_id:
            from app.security.approval_store import APPROVAL_GRANT_STORE, PersistentApprovalGrantStore

            # Read, not consume: the grant is consumed in the completion transaction.
            approval = APPROVAL_GRANT_STORE.get(ref.approval_id) or PersistentApprovalGrantStore(self._session_factory).get(tenant_id, ref.approval_id)

        try:
            with tenant_session(tenant_id, session_factory=self._session_factory) as session:
                dispatch.begin_execution(session, ref, tool_name)
        except dispatch.LeaseLostError as exc:
            logger.warning("%s", exc)
            EVENT_BUS.publish(task_id, "lease_lost", {"worker_id": self._dispatch_id})
            return {**summary, "status": "lease_lost", "output": None}

        output = None
        if tool_name:
            try:
                result = self._executor.execute(
                    ToolInvocationRequest(
                        tool_name=tool_name,
                        tool_version=tool_version,
                        execution_id=execution_id,
                        correlation_id=task_id,
                        arguments=ref.args,
                        identity=self._identity,
                        approval=approval,
                    )
                )
            except Exception as exc:
                with tenant_session(tenant_id, session_factory=self._session_factory) as session:
                    if dispatch.tool_may_have_run(exc) and not rerun_safe:
                        parked = dispatch.park_for_reconciliation(
                            session, ref, agent_id=self._identity.agent_id, tool_name=tool_name, tool_version=tool_version,
                            reason=f"tool failed after it started ({type(exc).__name__})",
                        )
                        outcome = "reconciliation_required" if parked else "lease_lost"
                    else:
                        outcome = dispatch.release_after_failure(session, ref, type(exc).__name__)
                EVENT_BUS.publish(task_id, "execution_failed", {"outcome": outcome, "error_type": type(exc).__name__})
                raise dispatch.DispatchItemFailed(f"{type(exc).__name__}: {exc}", outcome=outcome, task_id=task_id) from exc
            output = result.output

        try:
            with tenant_session(tenant_id, session_factory=self._session_factory) as session:
                dispatch.complete_execution(
                    session, ref, tool_name=tool_name, tool_version=tool_version, agent_id=self._identity.agent_id, output=output,
                )
        except dispatch.LeaseLostError as exc:
            logger.error("%s", exc)
            EVENT_BUS.publish(task_id, "lease_lost", {"worker_id": self._dispatch_id})
            return {**summary, "status": "lease_lost", "output": output}

        EVENT_BUS.publish(task_id, "execution_completed", {"status": "COMPLETED", "execution_id": execution_id})
        return {**summary, "status": "dispatched_complete", "output": output}

    def _pending_from_checkpoint(self, tenant_id: str, task_id: str) -> dict:
        """Latest checkpoint snapshot `pending_tool_call` (public.task_checkpoints)."""
        try:
            with tenant_session(tenant_id, session_factory=self._session_factory) as session:
                cp = session.execute(
                    sa.text("SELECT snapshot_state FROM public.task_checkpoints WHERE task_id=:t ORDER BY checkpoint_sequence DESC LIMIT 1"),
                    {"t": task_id},
                ).scalar_one_or_none()
            if isinstance(cp, dict):
                call = cp.get("pending_tool_call")
                if isinstance(call, dict):
                    return call
        except Exception:
            logger.warning("Checkpoint read failed (task_id=%s); no pending tool call recovered.", task_id, exc_info=True)
        return {}

    def suspend_with_checkpoint(self, *, tenant_id: str, task_id: str, snapshot: dict) -> None:
        """Mark task AWAITING_APPROVAL + append multi-turn checkpoint (step 17)."""
        with tenant_session(tenant_id, session_factory=self._session_factory) as session:
            set_tenant_context(session, tenant_id)
            session.execute(sa.text("UPDATE public.tasks SET task_execution_state='AWAITING_APPROVAL', updated_at=now() WHERE id=:t AND tenant_id=:tenant"), {"t": task_id, "tenant": tenant_id})
            # release/claimable approval_outbox row for production /approve
            session.execute(sa.text("UPDATE public.approval_outbox SET status='pending_claim', claimed_by=NULL, claim_lease_expires_at=NULL, updated_at=now() WHERE task_id=:t AND tenant_id=:tenant AND status='claimed'"), {"t": task_id, "tenant": tenant_id})
            _checkpoint(session, tenant_id, task_id, snapshot)
            import json as _json

            session.execute(sa.text("SELECT pg_notify('agent_dispatch', :payload)"), {"payload": _json.dumps({"task_id": task_id, "tenant_id": tenant_id, "event": "approval_required"})})

    def load_checkpoints(self, *, tenant_id: str, task_id: str) -> list[dict]:
        """Load ordered checkpoints for a task."""
        with tenant_session(tenant_id, session_factory=self._session_factory) as session:
            rows = session.execute(sa.text("SELECT checkpoint_sequence, snapshot_state, created_at FROM public.task_checkpoints WHERE task_id=:t ORDER BY checkpoint_sequence ASC"), {"t": task_id}).mappings().all()
            return [dict(r) for r in rows]

    def drain(self, max_items: int = 100) -> int:
        """Process up to `max_items`; a failed item is logged and skipped. Returns items handled."""
        from app.orchestration.dispatch import drain_items

        return drain_items(self.process_one, max_items, logger)
