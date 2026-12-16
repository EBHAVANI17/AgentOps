"""
AgentOps Platform — Monotonic Fencing Token Claim Engine.
Architecture Version: V3.4.10 (FROZEN) | SQL Contract Revision 1.10 (FROZEN)
Master Specification: AUDIT3-01 Monotonic Fencing Claim Protocol (ADR-10)

Implements atomic worker task claiming via PostgreSQL Common Table Expressions (CTE)
with FOR UPDATE SKIP LOCKED and atomic monotonic fencing generation (N -> N+1).
Prevents split-brain worker execution and zombie task overwrites.
"""

from datetime import datetime, timedelta, timezone
from typing import Any, Dict, Optional
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.orm import Session


CLAIM_TASK_CTE_SQL = """
WITH claimable AS (
    SELECT t.id, t.tenant_id, t.agent_id
    FROM public.tasks t
    WHERE t.task_execution_state = 'QUEUED'
      AND t.tenant_id = :tenant_id
    ORDER BY t.created_at ASC
    FOR UPDATE SKIP LOCKED
    LIMIT 1
),
advanced_token AS (
    INSERT INTO public.task_fencing_tokens (
        id, task_id, tenant_id, current_token, leased_to_worker, lease_expires_at, updated_at
    )
    SELECT
        gen_random_uuid(), c.id, c.tenant_id, 1, :worker_id, NOW() + make_interval(secs => :lease_seconds), NOW()
    FROM claimable c
    ON CONFLICT (task_id) DO UPDATE
    SET current_token = task_fencing_tokens.current_token + 1,
        leased_to_worker = EXCLUDED.leased_to_worker,
        lease_expires_at = EXCLUDED.lease_expires_at,
        updated_at = EXCLUDED.updated_at
    RETURNING task_id, current_token, leased_to_worker, lease_expires_at
)
UPDATE public.tasks t
SET task_execution_state = 'RUNNING',
    updated_at = NOW()
FROM advanced_token a
WHERE t.id = a.task_id
RETURNING t.id, t.tenant_id, t.agent_id, a.current_token, a.leased_to_worker, a.lease_expires_at;
"""


class FencingClaimEngine:
    """
    Manages atomic task claims with monotonic fencing leases.
    """

    def __init__(self, session: Session) -> None:
        self._session = session

    def claim_next_queued_task(
        self, tenant_id: str | UUID, worker_id: str, lease_duration_seconds: int = 30
    ) -> Optional[Dict[str, Any]]:
        """
        Atomically claim the next queued task for a tenant.
        Returns claimed task details with monotonic fencing token, or None if queue is empty.
        The lease lasts ``lease_duration_seconds`` (previously this argument was ignored
        and every lease was a fixed 30 seconds).
        """
        lease_seconds = int(lease_duration_seconds)
        if lease_seconds <= 0:
            raise ValueError("lease_duration_seconds must be a positive integer.")
        result = self._session.execute(
            text(CLAIM_TASK_CTE_SQL),
            {
                "tenant_id": str(tenant_id),
                "worker_id": worker_id,
                "lease_seconds": lease_seconds,
            },
        ).fetchone()

        if result is None:
            return None

        return {
            "task_id": result[0],
            "tenant_id": result[1],
            "agent_id": result[2],
            "fencing_token": result[3],
            "leased_to_worker": result[4],
            "lease_expires_at": result[5],
        }

    def validate_fencing_token(
        self, task_id: UUID, expected_token: int, worker_id: str
    ) -> bool:
        """
        Verify that worker's fencing token is still the active, non-expired lease.
        Rejects zombie workers if token was incremented or lease expired.
        """
        row = self._session.execute(
            text("""
                SELECT current_token, leased_to_worker, lease_expires_at
                FROM public.task_fencing_tokens
                WHERE task_id = :task_id
            """),
            {"task_id": str(task_id)},
        ).fetchone()

        if row is None:
            return False

        current_token, leased_worker, expires_at = row
        if current_token != expected_token:
            return False
        if leased_worker != worker_id:
            return False
        if expires_at < datetime.now(timezone.utc):
            return False

        return True
