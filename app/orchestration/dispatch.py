"""
Crash-safe dispatch steps shared by TaskWorker and SandboxedSubprocessWorker.

A tool's side effect (a rollback, an API call) can never sit inside a database
transaction, so "approve, claim, run, complete" cannot be one transaction.
Instead every database step is fenced and the run is bracketed:

1. claim      claim_approval_for_dispatch() bumps assignment_generation and sets
              claimed_by + a lease (existing SQL function).
2. begin      in one transaction: lock the outbox row, check it is still ours
              (claimed_by + generation), mark the task RUNNING and write an
              "executing" checkpoint. A worker whose lease was taken over stops here.
3. run        the tool, outside any transaction.
4. complete   in one transaction, fenced the same way: outbox dispatched_complete,
              task COMPLETED, checkpoint, audit event, approval grant consumed.
              A worker that lost its lease while the tool ran writes nothing.

Recovery uses the "executing" checkpoint: when a row is claimed again and the
latest checkpoint shows an earlier generation started this execution without
finishing it, the tool may already have run. Idempotent tools run again; any
other tool is parked for reconciliation instead of being run twice. Failures
are released for retry until AGENTOPS_MAX_DISPATCH_ATTEMPTS, then dead-lettered.

Parking uses existing columns only: the row stays status='claimed' with
claimed_by set to a marker and a lease ending in year 9999 (not 'infinity', which
psycopg cannot load into a Python datetime), so no worker reclaims it.
"""

from __future__ import annotations

import logging
import os
from dataclasses import dataclass, field
from typing import Any, Mapping, Optional

import sqlalchemy as sa

from app.db.repository import AuditRepository
from app.db.session import set_tenant_context
from app.tools.audit import AuditEvent, AuditEventType

logger = logging.getLogger("agentops.dispatch")

PARKED_RECONCILIATION = "reconciliation-required"
PARKED_DEAD_LETTER = "dead-letter"

_FENCE = "outbox_id = :o AND status = 'claimed' AND claimed_by = :me AND assignment_generation = :gen"


class LeaseLostError(RuntimeError):
    """The claim was taken over (lease expired and another worker re-claimed it)."""


class DispatchItemFailed(RuntimeError):
    """One outbox item failed and its outcome is already recorded (retry, dead_letter,
    reconciliation_required or lease_lost). drain() logs it and moves on to the next item."""

    def __init__(self, message: str, *, outcome: str, task_id: str) -> None:
        super().__init__(message)
        self.outcome = outcome
        self.task_id = task_id


# Raised after the tool handler started: the side effect may have happened.
def tool_may_have_run(exc: BaseException) -> bool:
    from app.tools.executor import AuditPersistenceFailureAfterExecution, ToolExecutionFailed, ToolOutputValidationError

    return isinstance(exc, (ToolExecutionFailed, ToolOutputValidationError, AuditPersistenceFailureAfterExecution))


def drain_items(process_one, max_items: int, log: logging.Logger) -> int:
    """Process up to max_items; a failed item is counted and skipped, other errors propagate."""
    n = 0
    while n < max_items:
        try:
            if process_one() is None:
                break
        except DispatchItemFailed as exc:
            log.warning("Dispatch item for task %s failed (%s): %s", exc.task_id, exc.outcome, exc)
        n += 1
    return n


def max_attempts() -> int:
    try:
        return max(1, int(os.getenv("AGENTOPS_MAX_DISPATCH_ATTEMPTS", "3")))
    except ValueError:
        return 3


@dataclass(frozen=True)
class ClaimRef:
    outbox_id: str
    task_id: str
    tenant_id: str
    execution_id: str
    generation: int
    attempt_count: int
    worker_id: str
    approval_id: Optional[str]
    args: dict = field(default_factory=dict, compare=False)

    @classmethod
    def from_row(cls, row: Mapping[str, Any], worker_id: str) -> "ClaimRef":
        return cls(
            outbox_id=str(row["outbox_id"]), task_id=str(row["task_id"]), tenant_id=str(row["tenant_id"]),
            execution_id=str(row["execution_id"]), generation=int(row["assignment_generation"]),
            attempt_count=int(row.get("attempt_count") or 0), worker_id=worker_id,
            approval_id=str(row["approval_id"]) if row.get("approval_id") else None,
        )

    def params(self) -> dict[str, Any]:
        return {"o": self.outbox_id, "me": self.worker_id, "gen": self.generation}


def _checkpoint(session, ref: ClaimRef, snapshot: dict) -> None:
    from app.orchestration.worker import _checkpoint as write

    if snapshot.get("stage") != "completed" and ref.args:
        # Keep the pending call on every non-final checkpoint: workers resume from the latest one.
        snapshot = {**snapshot, "pending_tool_call": ref.args}
    write(session, ref.tenant_id, ref.task_id, snapshot)


def _set_task(session, ref: ClaimRef, state: str) -> None:
    session.execute(
        sa.text("UPDATE public.tasks SET task_execution_state=:s, updated_at=now() WHERE id=:t AND tenant_id=:tenant"),
        {"s": state, "t": ref.task_id, "tenant": ref.tenant_id},
    )


def _still_ours(session, ref: ClaimRef) -> bool:
    return session.execute(sa.text(f"SELECT 1 FROM public.approval_outbox WHERE {_FENCE} FOR UPDATE"), ref.params()).first() is not None


def unfinished_previous_attempt(session, ref: ClaimRef) -> bool:
    """True when an earlier claim of this execution started the tool and never completed."""
    snap = session.execute(
        sa.text("SELECT snapshot_state FROM public.task_checkpoints WHERE task_id=:t ORDER BY checkpoint_sequence DESC LIMIT 1"),
        {"t": ref.task_id},
    ).scalar_one_or_none()
    if not isinstance(snap, dict) or snap.get("stage") != "executing":
        return False
    return snap.get("execution_id") == ref.execution_id and int(snap.get("generation", -1)) < ref.generation


def begin_execution(session, ref: ClaimRef, tool_name: Optional[str]) -> None:
    """Fenced: mark RUNNING and record the execution bracket. Raises LeaseLostError."""
    set_tenant_context(session, ref.tenant_id)
    if not _still_ours(session, ref):
        raise LeaseLostError(f"outbox {ref.outbox_id} is no longer claimed by {ref.worker_id} (generation {ref.generation})")
    _set_task(session, ref, "RUNNING")
    _checkpoint(session, ref, {
        "stage": "executing", "execution_id": ref.execution_id, "generation": ref.generation,
        "worker": ref.worker_id, "tool_name": tool_name,
    })


def complete_execution(
    session, ref: ClaimRef, *, tool_name: Optional[str], tool_version: str, agent_id: str,
    output: Any, extra_checkpoint: Optional[dict] = None, audit_metadata: tuple = (),
) -> None:
    """Fenced: outbox, task, checkpoint, audit and grant consumption commit together. Raises LeaseLostError."""
    set_tenant_context(session, ref.tenant_id)
    done = session.execute(
        sa.text(
            "UPDATE public.approval_outbox SET status='dispatched_complete', claimed_by=NULL, claim_lease_expires_at=NULL, "
            f"updated_at=now() WHERE {_FENCE}"
        ),
        ref.params(),
    )
    if done.rowcount != 1:
        raise LeaseLostError(f"outbox {ref.outbox_id} was re-claimed before completion; result discarded")
    _set_task(session, ref, "COMPLETED")
    safe_output = output if isinstance(output, (dict, list, str, int, float, bool)) or output is None else str(output)
    _checkpoint(session, ref, {
        "stage": "completed", "execution_id": ref.execution_id, "generation": ref.generation,
        "tool_name": tool_name, "output": safe_output, **(extra_checkpoint or {}),
    })
    if ref.approval_id:
        session.execute(
            sa.text("UPDATE public.approval_grants SET consumed=true WHERE approval_id=:a AND tenant_id=:t"),
            {"a": ref.approval_id, "t": ref.tenant_id},
        )
    AuditRepository(session).record_event(AuditEvent(
        event_type=AuditEventType.EXECUTION_SUCCEEDED, execution_id=ref.execution_id, correlation_id=ref.task_id,
        tenant_id=ref.tenant_id, agent_id=agent_id, tool_name=tool_name or "agent_engine.step_turn",
        tool_version=tool_version, metadata=(("worker", ref.worker_id), ("generation", ref.generation), *audit_metadata),
    ))


def _park(session, ref: ClaimRef, marker: str) -> bool:
    res = session.execute(
        sa.text(
            "UPDATE public.approval_outbox SET claimed_by=:marker, claim_lease_expires_at=TIMESTAMPTZ '9999-12-31 00:00:00+00', "
            f"updated_at=now() WHERE {_FENCE}"
        ),
        {**ref.params(), "marker": marker},
    )
    return res.rowcount == 1


def park_for_reconciliation(session, ref: ClaimRef, *, agent_id: str, tool_name: Optional[str], tool_version: str, reason: str) -> bool:
    """Stop automatic retries: the tool may already have run. A person or the reconciler decides."""
    set_tenant_context(session, ref.tenant_id)
    if not _park(session, ref, PARKED_RECONCILIATION):
        return False
    _set_task(session, ref, "AWAITING_RECONCILIATION")
    _checkpoint(session, ref, {"stage": "reconciliation_required", "execution_id": ref.execution_id, "generation": ref.generation, "reason": reason})
    AuditRepository(session).record_event(AuditEvent(
        event_type=AuditEventType.EXECUTION_FAILED, execution_id=ref.execution_id, correlation_id=ref.task_id,
        tenant_id=ref.tenant_id, agent_id=agent_id, tool_name=tool_name or "agent_engine.step_turn", tool_version=tool_version,
        metadata=(("worker", ref.worker_id), ("outcome", "reconciliation_required")),
    ))
    logger.warning("Parked outbox %s for reconciliation: %s", ref.outbox_id, reason)
    return True


def release_after_failure(session, ref: ClaimRef, error: str) -> str:
    """Fenced: retry later, or dead-letter after max attempts. Returns 'retry', 'dead_letter' or 'lease_lost'."""
    set_tenant_context(session, ref.tenant_id)
    if ref.attempt_count >= max_attempts():
        if not _park(session, ref, PARKED_DEAD_LETTER):
            return "lease_lost"
        _set_task(session, ref, "FAILED")
        _checkpoint(session, ref, {"stage": "dead_letter", "execution_id": ref.execution_id, "attempts": ref.attempt_count, "error": error[:200]})
        logger.error("Dead-lettered outbox %s after %s attempts (%s).", ref.outbox_id, ref.attempt_count, error[:200])
        return "dead_letter"
    res = session.execute(
        sa.text(f"UPDATE public.approval_outbox SET status='pending_claim', claimed_by=NULL, claim_lease_expires_at=NULL, updated_at=now() WHERE {_FENCE}"),
        ref.params(),
    )
    if res.rowcount != 1:
        return "lease_lost"
    _set_task(session, ref, "QUEUED")
    _checkpoint(session, ref, {"stage": "retry_scheduled", "execution_id": ref.execution_id, "attempts": ref.attempt_count, "error": error[:200]})
    return "retry"


# ----------------------------------------------------------------- operator resolution of parked items
RESOLUTIONS = ("done", "retry", "failed")


def list_parked(session, tenant_id: str) -> list[dict]:
    """Items waiting for a person: reconciliation-required and dead-letter rows of one tenant."""
    set_tenant_context(session, tenant_id)
    rows = session.execute(
        sa.text(
            "SELECT o.outbox_id, o.task_id, o.tool_name, o.claimed_by AS parked_as, o.attempt_count, o.updated_at, "
            "(SELECT c.snapshot_state FROM public.task_checkpoints c WHERE c.task_id::text = o.task_id::text "
            " ORDER BY c.checkpoint_sequence DESC LIMIT 1) AS last_checkpoint "
            "FROM public.approval_outbox o WHERE o.status = 'claimed' AND o.claimed_by IN (:r, :d) ORDER BY o.updated_at"
        ),
        {"r": PARKED_RECONCILIATION, "d": PARKED_DEAD_LETTER},
    ).mappings().all()
    out = []
    for r in rows:
        cp = r["last_checkpoint"] if isinstance(r["last_checkpoint"], dict) else {}
        out.append({
            "outbox_id": str(r["outbox_id"]), "task_id": r["task_id"], "tool_name": r["tool_name"], "parked_as": r["parked_as"],
            "attempts": r["attempt_count"], "since": r["updated_at"], "reason": cp.get("reason") or cp.get("error"),
        })
    return out


def resolve_parked(session, tenant_id: str, outbox_id: str, resolution: str, *, resolved_by: str, note: str = "") -> None:
    """
    A person's decision on a parked item, after checking the downstream system:
      done    the side effect happened: mark the task COMPLETED, no rerun.
      retry   it did not happen: queue it again with a fresh attempt count.
      failed  give up: task FAILED, row stays parked as dead-letter.
    """
    if resolution not in RESOLUTIONS:
        raise ValueError(f"resolution must be one of {RESOLUTIONS}")
    set_tenant_context(session, tenant_id)
    row = session.execute(
        sa.text("SELECT outbox_id, task_id, execution_id FROM public.approval_outbox "
                "WHERE outbox_id=:o AND status='claimed' AND claimed_by IN (:r, :d) FOR UPDATE"),
        {"o": outbox_id, "r": PARKED_RECONCILIATION, "d": PARKED_DEAD_LETTER},
    ).mappings().one_or_none()
    if row is None:
        raise KeyError(f"no parked item {outbox_id} for tenant {tenant_id}")
    ref = ClaimRef(outbox_id=str(row["outbox_id"]), task_id=row["task_id"], tenant_id=tenant_id, execution_id=row["execution_id"],
                   generation=0, attempt_count=0, worker_id=resolved_by, approval_id=None)
    if resolution == "done":
        session.execute(sa.text("UPDATE public.approval_outbox SET status='dispatched_complete', claimed_by=NULL, claim_lease_expires_at=NULL, updated_at=now() WHERE outbox_id=:o"), {"o": outbox_id})
        _set_task(session, ref, "COMPLETED")
    elif resolution == "retry":
        session.execute(sa.text("UPDATE public.approval_outbox SET status='pending_claim', claimed_by=NULL, claim_lease_expires_at=NULL, attempt_count=0, updated_at=now() WHERE outbox_id=:o"), {"o": outbox_id})
        _set_task(session, ref, "QUEUED")
    else:
        session.execute(sa.text("UPDATE public.approval_outbox SET claimed_by=:d, updated_at=now() WHERE outbox_id=:o"), {"o": outbox_id, "d": PARKED_DEAD_LETTER})
        _set_task(session, ref, "FAILED")
    # A resolution checkpoint ends the "executing" bracket, so a retry is not parked again.
    from app.orchestration.worker import _checkpoint as write

    latest = session.execute(
        sa.text("SELECT snapshot_state FROM public.task_checkpoints WHERE task_id=:t ORDER BY checkpoint_sequence DESC LIMIT 1"),
        {"t": ref.task_id},
    ).scalar_one_or_none()
    pending = latest.get("pending_tool_call") if isinstance(latest, dict) else None
    snap = {"stage": f"resolved_{resolution}", "execution_id": ref.execution_id, "resolved_by": resolved_by, "note": note[:500]}
    if pending and resolution == "retry":
        snap["pending_tool_call"] = pending
    write(session, tenant_id, ref.task_id, snap)
    logger.info("Parked outbox %s resolved as %s by %s.", outbox_id, resolution, resolved_by)
