"""
Durable pending approvals (paused live/guard runs + quorum signatures).

When AGENTOPS_GUARD_DURABLE is on/auto, create/sign/reject/list hydrate from
public.pending_approvals under tenant RLS. Eval runtimes that use a private
pending dict stay memory-only.
"""

from __future__ import annotations

import json
import logging
import os
import threading
from datetime import datetime, timedelta, timezone
from typing import Any, Optional
from uuid import UUID

from app.approvals.quorum import ApprovalQuorumService, ApprovalQuorumStatus, QuorumApprovalRequest

logger = logging.getLogger("agentops.approvals.durable")


def durable_mode() -> str:
    mode = os.getenv("AGENTOPS_GUARD_DURABLE", "auto").strip().lower()
    if mode in {"off", "false", "0", "no", "memory"}:
        return "off"
    if mode in {"on", "true", "1", "yes", "postgres"}:
        return "on"
    return "auto"


def _auto_enabled() -> bool:
    return bool(os.getenv("AGENTOPS_DB_RUNTIME_PASSWORD", "").strip())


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


class PersistentPendingApprovalStore:
    def __init__(self, session_factory) -> None:
        self._session_factory = session_factory

    def upsert_pending(
        self,
        *,
        approval_id: str,
        tenant_id: str,
        run_id: str,
        agent_id: str,
        action: str,
        resource: str,
        tool_name: str,
        tool_version: str,
        risk_tier: str,
        args_digest: str,
        nonce: str,
        required_quorum: int,
        scrubbed_payload: str,
        snapshot: dict[str, Any],
        ttl_seconds: int,
        signatures: Optional[dict[str, str]] = None,
        status: str = "PENDING",
    ) -> None:
        import sqlalchemy as sa

        from app.db.session import tenant_session

        now = datetime.now(timezone.utc)
        params = {
            "id": approval_id,
            "t": tenant_id,
            "run": run_id,
            "agent": agent_id,
            "action": action,
            "resource": resource,
            "tool": tool_name,
            "ver": tool_version,
            "risk": risk_tier,
            "digest": args_digest,
            "nonce": nonce,
            "quorum": required_quorum,
            "status": status,
            "sigs": json.dumps(signatures or {}),
            "payload": scrubbed_payload,
            "snap": json.dumps(snapshot),
            "created": now,
            "expires": now + timedelta(seconds=ttl_seconds),
            "updated": now,
        }
        sql = sa.text(
            """
            INSERT INTO public.pending_approvals (
                approval_id, tenant_id, run_id, agent_id, action, resource,
                tool_name, tool_version, risk_tier, args_digest, nonce,
                required_quorum, status, signatures, scrubbed_payload, snapshot,
                created_at, expires_at, updated_at
            ) VALUES (
                :id, :t, :run, :agent, :action, :resource,
                :tool, :ver, :risk, :digest, :nonce,
                :quorum, :status, CAST(:sigs AS jsonb), :payload, CAST(:snap AS jsonb),
                :created, :expires, :updated
            )
            ON CONFLICT (approval_id) DO UPDATE SET
                signatures = EXCLUDED.signatures,
                status = EXCLUDED.status,
                scrubbed_payload = EXCLUDED.scrubbed_payload,
                snapshot = EXCLUDED.snapshot,
                updated_at = EXCLUDED.updated_at,
                expires_at = EXCLUDED.expires_at
            """
        )
        with tenant_session(tenant_id, session_factory=self._session_factory) as session:
            session.execute(sql, params)

    def get_by_id(self, approval_id: str) -> Optional[dict[str, Any]]:
        import sqlalchemy as sa

        session = self._session_factory()
        try:
            with session.begin():
                row = session.execute(
                    sa.text("SELECT * FROM public.fn_get_pending_approval(:id)"),
                    {"id": approval_id},
                ).mappings().one_or_none()
        finally:
            session.close()
        return dict(row) if row else None

    def list_pending(self, tenant_id: Optional[str] = None, limit: int = 200) -> list[dict[str, Any]]:
        import sqlalchemy as sa

        from app.db.session import tenant_session

        capped = max(1, min(limit, 500))
        if tenant_id is not None:
            with tenant_session(tenant_id, session_factory=self._session_factory) as session:
                rows = session.execute(
                    sa.text(
                        """
                        SELECT * FROM public.pending_approvals
                        WHERE tenant_id = :t AND status = 'PENDING' AND expires_at > now()
                        ORDER BY created_at ASC
                        LIMIT :lim
                        """
                    ),
                    {"t": tenant_id, "lim": capped},
                ).mappings().all()
            return [dict(r) for r in rows]

        # Console: merge known tenants (API keys). Owner policy is not used here.
        tenants: set[str] = set()
        try:
            from app.guard.api_keys import configured_keys

            tenants.update(k.tenant_id for k in configured_keys())
        except Exception:  # noqa: BLE001
            pass
        out: list[dict[str, Any]] = []
        for t in sorted(tenants):
            out.extend(self.list_pending(t, capped))
        out.sort(key=lambda r: str(r.get("created_at") or ""))
        return out[:capped]

    def add_signature(
        self, tenant_id: str, approval_id: str, approver_id: str, signature: str
    ) -> dict[str, Any]:
        """Atomically record a signature; approve when quorum is met. Raises ValueError/KeyError."""
        import sqlalchemy as sa

        from app.db.session import tenant_session

        with tenant_session(tenant_id, session_factory=self._session_factory) as session:
            row = session.execute(
                sa.text(
                    """
                    SELECT * FROM public.pending_approvals
                    WHERE approval_id = :id AND tenant_id = :t
                    FOR UPDATE
                    """
                ),
                {"id": approval_id, "t": tenant_id},
            ).mappings().one_or_none()
            if row is None:
                raise KeyError(f"Approval request '{approval_id}' not found.")
            if row["status"] != "PENDING":
                raise ValueError(f"Approval is no longer pending; current status: {row['status']}")
            if row["expires_at"] is not None and _parse_iso(row["expires_at"]) is not None:
                if _parse_iso(row["expires_at"]) <= datetime.now(timezone.utc):
                    session.execute(
                        sa.text(
                            """
                            UPDATE public.pending_approvals
                            SET status = 'EXPIRED', updated_at = now()
                            WHERE approval_id = :id AND tenant_id = :t
                            """
                        ),
                        {"id": approval_id, "t": tenant_id},
                    )
                    raise ValueError("Approval is no longer pending; current status: EXPIRED")

            sigs = row["signatures"]
            if isinstance(sigs, str):
                sigs = json.loads(sigs)
            sigs = dict(sigs or {})
            if approver_id in sigs:
                raise ValueError(
                    f"Approver '{approver_id}' has already submitted a signature for this request."
                )
            sigs[approver_id] = signature
            status = "PENDING"
            if len(sigs) >= int(row["required_quorum"]):
                status = "APPROVED"
            updated = session.execute(
                sa.text(
                    """
                    UPDATE public.pending_approvals
                    SET signatures = CAST(:sigs AS jsonb),
                        status = :status,
                        updated_at = now()
                    WHERE approval_id = :id AND tenant_id = :t AND status = 'PENDING'
                    RETURNING *
                    """
                ),
                {
                    "id": approval_id,
                    "t": tenant_id,
                    "sigs": json.dumps(sigs),
                    "status": status,
                },
            ).mappings().one_or_none()
            if updated is None:
                raise ValueError("Approval is no longer pending; current status: PENDING")
            return dict(updated)

    def reject(self, tenant_id: str, approval_id: str, approver_id: str) -> dict[str, Any]:
        import sqlalchemy as sa

        from app.db.session import tenant_session

        with tenant_session(tenant_id, session_factory=self._session_factory) as session:
            row = session.execute(
                sa.text(
                    """
                    UPDATE public.pending_approvals
                    SET status = 'REJECTED',
                        rejected_by = :who,
                        updated_at = now()
                    WHERE approval_id = :id AND tenant_id = :t AND status = 'PENDING'
                    RETURNING *
                    """
                ),
                {"id": approval_id, "t": tenant_id, "who": approver_id},
            ).mappings().one_or_none()
            if row is None:
                existing = session.execute(
                    sa.text(
                        "SELECT status FROM public.pending_approvals "
                        "WHERE approval_id = :id AND tenant_id = :t"
                    ),
                    {"id": approval_id, "t": tenant_id},
                ).mappings().one_or_none()
                if existing is None:
                    raise KeyError(f"Approval request '{approval_id}' not found.")
                raise ValueError(
                    f"Approval is no longer pending; current status: {existing['status']}"
                )
            return dict(row)

    def delete(self, tenant_id: str, approval_id: str) -> None:
        import sqlalchemy as sa

        from app.db.session import tenant_session

        with tenant_session(tenant_id, session_factory=self._session_factory) as session:
            session.execute(
                sa.text(
                    "DELETE FROM public.pending_approvals "
                    "WHERE approval_id = :id AND tenant_id = :t"
                ),
                {"id": approval_id, "t": tenant_id},
            )

    def purge_expired(self) -> int:
        """Best-effort cleanup across configured tenants."""
        import sqlalchemy as sa

        from app.db.session import tenant_session

        tenants: set[str] = set()
        try:
            from app.guard.api_keys import configured_keys

            tenants.update(k.tenant_id for k in configured_keys())
        except Exception:  # noqa: BLE001
            pass
        deleted = 0
        for t in tenants:
            try:
                with tenant_session(t, session_factory=self._session_factory) as session:
                    result = session.execute(
                        sa.text(
                            """
                            DELETE FROM public.pending_approvals
                            WHERE tenant_id = :t
                              AND (expires_at <= now() OR status IN ('APPROVED', 'REJECTED', 'EXPIRED'))
                            """
                        ),
                        {"t": t},
                    )
                    deleted += result.rowcount or 0
            except Exception:  # noqa: BLE001
                logger.warning("pending approval purge failed for tenant %s", t, exc_info=True)
        return deleted


_STORE: Optional[PersistentPendingApprovalStore] = None
_INIT_LOCK = threading.Lock()
_INIT_ATTEMPTED = False


def get_pending_store() -> Optional[PersistentPendingApprovalStore]:
    global _STORE, _INIT_ATTEMPTED
    mode = durable_mode()
    if mode == "off":
        return None
    if mode == "auto" and not _auto_enabled():
        return None
    with _INIT_LOCK:
        if _STORE is not None:
            return _STORE
        if _INIT_ATTEMPTED and mode == "auto":
            return None
        _INIT_ATTEMPTED = True
        try:
            from app.db.session import get_default_session_factory
            import sqlalchemy as sa

            store = PersistentPendingApprovalStore(get_default_session_factory())
            session = store._session_factory()
            try:
                with session.begin():
                    session.execute(sa.text("SELECT 1 FROM public.pending_approvals WHERE false"))
            finally:
                session.close()
            _STORE = store
            logger.info("pending approval durability enabled (postgres)")
        except Exception as exc:  # noqa: BLE001
            if mode == "on":
                logger.exception("AGENTOPS_GUARD_DURABLE=on but pending store failed to init")
                raise
            logger.warning("pending approval durable store unavailable; memory only: %s", exc)
            _STORE = None
        return _STORE


def row_to_quorum(row: dict[str, Any]) -> QuorumApprovalRequest:
    sigs = row.get("signatures") or {}
    if isinstance(sigs, str):
        sigs = json.loads(sigs)
    status_raw = str(row.get("status") or "PENDING")
    try:
        status = ApprovalQuorumStatus(status_raw)
    except ValueError:
        status = ApprovalQuorumStatus.PENDING
    return QuorumApprovalRequest(
        approval_id=UUID(str(row["approval_id"])),
        tenant_id=str(row["tenant_id"]),
        tool_name=str(row["tool_name"]),
        tool_version=str(row.get("tool_version") or "1.0.0"),
        risk_tier=str(row.get("risk_tier") or "HIGH"),
        args_digest=str(row["args_digest"]),
        nonce=str(row["nonce"]),
        required_quorum=int(row.get("required_quorum") or 2),
        signatures={str(k): str(v) for k, v in dict(sigs).items()},
        status=status,
        rejected_by=row.get("rejected_by"),
    )


def hydrate_quorum_service(service: ApprovalQuorumService, row: dict[str, Any]) -> QuorumApprovalRequest:
    req = row_to_quorum(row)
    with service._lock:  # noqa: SLF001
        service._approvals[req.approval_id] = req
        if req.status in {ApprovalQuorumStatus.APPROVED, ApprovalQuorumStatus.REJECTED}:
            service._consumed_nonces.add(req.nonce)
    return req
