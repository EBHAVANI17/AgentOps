"""
In-memory hand-off of app-level approvals (single-process).

Production `POST /api/v1/tasks/{id}/approve` verifies the Ed25519
CryptographicApprovalGrant (`agentops_client`) + field/digest match, then
constructs an app `app.security.authorization.VerifiedApprovalGrant` and
stores it here keyed by `approval_id`. `TaskWorker` picks it up to pass to
the real `ToolExecutor`.

HONESTY NOTE: single-process, in-memory. The Ed25519 slip itself is verified
cryptographically at the gateway; app `VerifiedApprovalGrant` re-checks fields
+ single-use in `AuthorizationPolicy`. A multi-worker deployment would persist
this (or carry the verified slip on the durable outbox row); the durable
`public.approval_outbox` already stores tool binding + digest. Nothing here
makes app `AuthorizationPolicy` verify Ed25519 (it doesn't).
"""

from __future__ import annotations

import threading
from typing import Optional

from app.security.authorization import VerifiedApprovalGrant


class ApprovalGrantStore:
    def __init__(self) -> None:
        self._grants: dict[str, VerifiedApprovalGrant] = {}
        self._lock = threading.RLock()

    def put(self, grant: VerifiedApprovalGrant) -> None:
        with self._lock:
            self._grants[grant.approval_id] = grant

    def get(self, approval_id: str) -> Optional[VerifiedApprovalGrant]:
        with self._lock:
            return self._grants.get(approval_id)

    def take(self, approval_id: str) -> Optional[VerifiedApprovalGrant]:
        """Pop (single-use hand-off)."""
        with self._lock:
            return self._grants.pop(approval_id, None)


APPROVAL_GRANT_STORE = ApprovalGrantStore()


class PersistentApprovalGrantStore:
    """
    Durable hand-off in `public.approval_grants` (multi-worker safe).

    Stores app-level VerifiedApprovalGrant (fields; Ed25519 already verified
    upstream). Tenant RLS. `take`/single-use is still enforced by app
    AuthorizationPolicy at tool time. NOT a substitute for `approval_outbox`.
    """

    def __init__(self, session_factory) -> None:
        self._session_factory = session_factory

    def put(self, grant: VerifiedApprovalGrant) -> None:
        from app.db.session import tenant_session

        with tenant_session(grant.tenant_id, session_factory=self._session_factory) as session:
            self.put_in_session(session, grant)

    @staticmethod
    def put_in_session(session, grant: VerifiedApprovalGrant) -> None:
        """Write the grant inside the caller's transaction (POST /approve commits it with the outbox release)."""
        import sqlalchemy as sa

        from app.db.session import set_tenant_context

        set_tenant_context(session, grant.tenant_id)
        session.execute(
            sa.text(
                "INSERT INTO public.approval_grants (approval_id, tenant_id, agent_id, tool_name, tool_version, execution_id, approved_by, expires_at) "
                "VALUES (:id,:t,:a,:tool,:ver,:exec,:by,:exp) "
                "ON CONFLICT (approval_id) DO UPDATE SET expires_at=EXCLUDED.expires_at, consumed=false"
            ),
            {
                "id": grant.approval_id, "t": grant.tenant_id, "a": grant.agent_id, "tool": grant.tool_name,
                "ver": grant.tool_version, "exec": grant.execution_id, "by": grant.approved_by, "exp": grant.expires_at,
            },
        )

    def get(self, tenant_id: str, approval_id: str) -> Optional[VerifiedApprovalGrant]:
        import sqlalchemy as sa

        from app.db.session import set_tenant_context, tenant_session

        with tenant_session(tenant_id, session_factory=self._session_factory) as session:
            set_tenant_context(session, tenant_id)
            row = session.execute(sa.text("SELECT * FROM public.approval_grants WHERE approval_id=:id AND tenant_id=:t"), {"id": approval_id, "t": tenant_id}).mappings().one_or_none()
        if row is None or row["consumed"]:
            return None
        return _row_to_grant(row)

    def take(self, tenant_id: str, approval_id: str) -> Optional[VerifiedApprovalGrant]:
        """Mark consumed + return (single-use hand-off)."""
        import sqlalchemy as sa

        from app.db.session import set_tenant_context, tenant_session

        with tenant_session(tenant_id, session_factory=self._session_factory) as session:
            set_tenant_context(session, tenant_id)
            row = session.execute(sa.text("UPDATE public.approval_grants SET consumed=true WHERE approval_id=:id AND tenant_id=:t AND consumed=false RETURNING *"), {"id": approval_id, "t": tenant_id}).mappings().one_or_none()
        return _row_to_grant(row) if row else None


def _row_to_grant(row) -> VerifiedApprovalGrant:
    return VerifiedApprovalGrant(
        approval_id=row["approval_id"], tenant_id=row["tenant_id"], agent_id=row["agent_id"], tool_name=row["tool_name"],
        tool_version=row["tool_version"], execution_id=row["execution_id"], approved_by=row["approved_by"], expires_at=row["expires_at"],
    )
