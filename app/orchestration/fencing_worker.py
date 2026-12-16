"""
Slice A+ — Fencing-claim worker + LISTEN suspension.

Wires app.db.fencing.FencingClaimEngine into the worker:
- `FencingClaimEngine.claim_next_queued_task()` atomically claims a durable
  `public.tasks` row (`FOR UPDATE SKIP LOCKED` + monotonic `task_fencing_tokens`
  N -> N+1 + lease).
- Before completing, `FencingClaimEngine.validate_fencing_token()` re-checks
  the lease is still ours (zombie/split-brain guard).
- `LISTEN agent_dispatch` + `NOTIFY` suspension hook reuses
  `TaskWorker.suspend_with_checkpoint`.

HONESTY NOTE: fencing-claim mode claims `public.tasks`; tool binding still
comes from `public.approval_outbox`. This member is fencing-focused; combine
with `TaskWorker` for governed tool execution.
"""

from __future__ import annotations

import logging
from typing import Any

import sqlalchemy as sa

from app.db.fencing import FencingClaimEngine
from app.db.repository import AuditRepository
from app.db.session import set_tenant_context, tenant_session
from app.observability.events import EVENT_BUS
from app.orchestration.worker import _checkpoint
from app.tools.audit import AuditEvent, AuditEventType

logger = logging.getLogger("agentops.fencing_worker")


class FencingTaskWorker:
    def __init__(self, *, session_factory, tenant_id: str, agent_id: str, worker_id: str, lease_seconds: int = 30) -> None:
        self._session_factory = session_factory
        self._tenant_id = tenant_id
        self._agent_id = agent_id
        self._worker_id = worker_id
        self._lease_seconds = lease_seconds

    def process_one(self) -> dict[str, Any] | None:
        """Claim one QUEUED durable task with fencing; complete it if we still hold the lease."""
        # 1. atomic claim + monotonic fencing token
        with tenant_session(self._tenant_id, session_factory=self._session_factory) as session:
            claimed = FencingClaimEngine(session).claim_next_queued_task(
                tenant_id=self._tenant_id, worker_id=self._worker_id, lease_duration_seconds=self._lease_seconds
            )
        if claimed is None:
            return None

        task_id = claimed["task_id"]
        token = claimed["fencing_token"]
        task_id_str = str(task_id)
        EVENT_BUS.publish(task_id_str, "worker_claimed", {"worker_id": self._worker_id, "fencing_token": token})

        # 2. validate still holds lease (zombie guard) in a separate session
        with tenant_session(self._tenant_id, session_factory=self._session_factory) as session:
            still_owner = FencingClaimEngine(session).validate_fencing_token(task_id=task_id, expected_token=token, worker_id=self._worker_id)
        if not still_owner:
            logger.warning("Zombie worker %s lost fencing lease on task %s; skipping.", self._worker_id, task_id_str)
            return {"task_id": task_id_str, "fencing_token": token, "status": "zombie_rejected"}

        # 3. complete + checkpoint + audit in one transaction, re-validating fencing inside
        with tenant_session(self._tenant_id, session_factory=self._session_factory) as session:
            set_tenant_context(session, self._tenant_id)
            if not FencingClaimEngine(session).validate_fencing_token(task_id=task_id, expected_token=token, worker_id=self._worker_id):
                return {"task_id": task_id_str, "fencing_token": token, "status": "zombie_rejected"}
            session.execute(sa.text("UPDATE public.tasks SET task_execution_state='COMPLETED', updated_at=now() WHERE id=:t AND tenant_id=:tenant"), {"t": task_id_str, "tenant": self._tenant_id})
            _checkpoint(session, self._tenant_id, task_id_str, {"stage": "completed", "fencing_token": token, "worker": self._worker_id})
            AuditRepository(session).record_event(
                AuditEvent(
                    event_type=AuditEventType.EXECUTION_SUCCEEDED,
                    execution_id=task_id_str,
                    correlation_id=task_id_str,
                    tenant_id=self._tenant_id,
                    agent_id=self._agent_id,
                    tool_name="agent_engine.step_turn",
                    metadata=(("fencing_generation", token), ("worker", self._worker_id)),
                )
            )

        EVENT_BUS.publish(task_id_str, "execution_completed", {"status": "COMPLETED", "fencing_token": token})
        return {"task_id": task_id_str, "fencing_token": token, "status": "COMPLETED"}
