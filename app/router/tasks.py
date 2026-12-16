"""
Phase 3.5 production task gateway.

Real FastAPI routes (no mocks) backed by live PostgreSQL with RLS and the
additive `public.approval_outbox` + `public.claim_approval_for_dispatch`
(see migrations/versions/e2e5001_create_approval_outbox.py):

- POST /api/v1/tasks/dispatch   -> HTTP 202 + task_id; transactional outbox
                                   insert + audit in ONE transaction; SSE event
- GET  /api/v1/tasks/{task_id}  -> task status
- GET  /api/v1/tasks/{task_id}/stream -> real Server-Sent Events (SSE)
- POST /api/v1/tasks/{task_id}/approve -> verify Ed25519 CryptographicApprovalGrant

HONESTY NOTE: transient worker notification (Redis/Celery) and OS-sandboxed
worker execution are separate concerns; this module exposes the real gateway +
durable outbox + SSE. No Redis/Celery is assumed. SSE uses an in-process bus
(single-process); multi-worker would back it with Redis/Postgres NOTIFY.
"""

from __future__ import annotations

import asyncio
import json
import os
from datetime import datetime, timezone
from typing import Annotated, Any
from uuid import uuid4

import sqlalchemy as sa
from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from agentops_client import CryptographicApprovalGrant, verify_approval_grant
from agentops_client.approvals import ApprovalGrantVerificationError

from app.db.repository import AuditRepository
from app.db.session import get_default_session_factory, tenant_session, validate_tenant_id
from app.observability.events import EVENT_BUS
from app.security.approval_store import APPROVAL_GRANT_STORE, PersistentApprovalGrantStore
from app.security.authorization import VerifiedApprovalGrant
from app.security.dependencies import get_current_agent, require_permissions
from app.security.identity import AgentIdentity
from app.security.key_manager import PersistentKeyManager
from app.security.settings import trusted_issuer
from app.tools.audit import AuditEvent, AuditEventType

router = APIRouter(prefix="/api/v1", tags=["Tasks"])

TERMINAL_EVENTS = {"execution_completed", "execution_failed", "approval_required"}


# ---------------------------------------------------------------------------
# Request/response models
# ---------------------------------------------------------------------------
class DispatchRequest(BaseModel):
    prompt: str = Field(min_length=1, max_length=32768)
    agent_id: str = Field(min_length=1, max_length=128)
    parameters: dict[str, Any] = Field(default_factory=dict)
    idempotency_key: str | None = Field(default=None, max_length=256)


class DispatchResponse(BaseModel):
    task_id: str
    execution_id: str
    status: str


class TaskStatusResponse(BaseModel):
    task_id: str
    execution_id: str | None = None
    tenant_id: str
    agent_id: str | None = None
    status: str
    prompt: str | None = None
    created_at: datetime | None = None


# ---------------------------------------------------------------------------
# Dispatch
# ---------------------------------------------------------------------------
@router.post(
    "/tasks/dispatch",
    response_model=DispatchResponse,
    status_code=status.HTTP_202_ACCEPTED,
    summary="Dispatch an agent task (transactional outbox + durable audit)",
)
def dispatch_task(
    req: DispatchRequest,
    request: Request,
    identity: Annotated[AgentIdentity, Depends(require_permissions("tasks:dispatch"))],
) -> DispatchResponse:
    tenant_id = validate_tenant_id(identity.tenant_id)
    task_id = str(uuid4())
    execution_id = str(uuid4())
    outbox_id = str(uuid4())
    approval_id = str(uuid4())
    now = datetime.now(timezone.utc)

    factory = get_default_session_factory()

    # ONE transaction: durable task + outbox insert + audit insert + tenant GUCs.
    with tenant_session(tenant_id, session_factory=factory) as session:
        session.execute(
            sa.text(
                "INSERT INTO public.tasks (id, tenant_id, principal_id, agent_id, task_execution_state, prompt_payload, created_at, updated_at) "
                "VALUES (:id, :tenant_id, :principal_id, :agent_id, 'QUEUED', CAST(:payload AS jsonb), :created_at, :updated_at)"
            ),
            {
                "id": task_id,
                "tenant_id": tenant_id,
                "principal_id": _principal_uuid(identity.agent_id),
                "agent_id": req.agent_id,
                "payload": json.dumps({"prompt": req.prompt, "parameters": req.parameters}),
                "created_at": now,
                "updated_at": now,
            },
        )
        session.execute(
            sa.text(
                "INSERT INTO public.approval_outbox "
                "(outbox_id, approval_id, tenant_id, execution_id, task_id, principal_id, agent_id, status, payload_snapshot, tool_class, created_at, updated_at) "
                "VALUES (:outbox_id, :approval_id, :tenant_id, :execution_id, :task_id, :principal_id, :agent_id, 'pending_claim', CAST(:payload AS jsonb), 'class_c', :created_at, :updated_at)"
            ),
            {
                "outbox_id": outbox_id,
                "approval_id": approval_id,
                "tenant_id": tenant_id,
                "execution_id": execution_id,
                "task_id": task_id,
                "principal_id": identity.agent_id,
                "agent_id": req.agent_id,
                "payload": json.dumps({"prompt": req.prompt, "parameters": req.parameters, "alert": req.parameters}),
                "created_at": now,
                "updated_at": now,
            },
        )
        AuditRepository(session).record_event(
            AuditEvent(
                event_type=AuditEventType.EXECUTION_REQUESTED,
                occurred_at=now,
                execution_id=execution_id,
                correlation_id=task_id,
                tenant_id=tenant_id,
                agent_id=identity.agent_id,
                tool_name="agent_engine.submit_task",
                metadata=(("tenant", tenant_id),),
            )
        )
        # transient notification (PostgreSQL LISTEN/NOTIFY); durable outbox remains source of truth
        session.execute(
            sa.text("SELECT pg_notify('agent_dispatch', :payload)"),
            {"payload": json.dumps({"task_id": task_id, "tenant_id": tenant_id, "execution_id": execution_id})},
        )

    EVENT_BUS.publish(task_id, "task_accepted", {"task_id": task_id, "status": "QUEUED", "execution_id": execution_id})
    return DispatchResponse(task_id=task_id, execution_id=execution_id, status="QUEUED")


def _principal_uuid(value: str):
    """Map agent id to a deterministic UUIDv5 principal id (public.tasks is Phase 4)."""
    import uuid as _uuid

    try:
        return str(_uuid.UUID(value))
    except (ValueError, AttributeError):
        return str(_uuid.uuid5(_uuid.NAMESPACE_URL, f"agentops-principal:{value}"))


# ---------------------------------------------------------------------------
# Task status
# ---------------------------------------------------------------------------
@router.get("/tasks/{task_id}", response_model=TaskStatusResponse, summary="Get task status")
def get_task(
    task_id: str,
    identity: Annotated[AgentIdentity, Depends(require_permissions("tasks:status"))],
) -> TaskStatusResponse:
    tenant_id = validate_tenant_id(identity.tenant_id)
    factory = get_default_session_factory()
    with tenant_session(tenant_id, session_factory=factory) as session:
        row = session.execute(
            sa.text(
                "SELECT task_id, tenant_id, agent_id, status, payload_snapshot, created_at "
                "FROM public.approval_outbox WHERE task_id = :task_id"
            ),
            {"task_id": task_id},
        ).mappings().one_or_none()
    if row is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="task not found")
    payload = row["payload_snapshot"] or {}
    return TaskStatusResponse(
        task_id=str(row["task_id"]),
        tenant_id=row["tenant_id"],
        agent_id=row["agent_id"],
        status=row["status"],
        prompt=payload.get("prompt") if isinstance(payload, dict) else None,
        created_at=row["created_at"],
    )


# ---------------------------------------------------------------------------
# SSE stream
# ---------------------------------------------------------------------------
@router.get("/tasks/{task_id}/stream", summary="Server-Sent Events task stream")
async def stream_task(
    task_id: str,
    request: Request,
    identity: Annotated[AgentIdentity, Depends(require_permissions("tasks:status"))],
) -> StreamingResponse:
    # The event bus is keyed only by task_id, so confirm (under tenant RLS) that
    # the task belongs to the caller's tenant before subscribing. Otherwise an
    # agent from another tenant could follow this task's events.
    tenant_id = validate_tenant_id(identity.tenant_id)
    factory = get_default_session_factory()

    def _task_visible() -> bool:
        with tenant_session(tenant_id, session_factory=factory) as session:
            return session.execute(
                sa.text("SELECT 1 FROM public.approval_outbox WHERE task_id = :task_id AND tenant_id = :tenant_id LIMIT 1"),
                {"task_id": task_id, "tenant_id": tenant_id},
            ).first() is not None

    if not await asyncio.to_thread(_task_visible):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="task not found")

    EVENT_BUS.bind_loop(asyncio.get_running_loop())
    queue = EVENT_BUS.subscribe(task_id)
    replay = EVENT_BUS.history(task_id)

    replayed = {m["id"] for m in replay if m.get("id")}

    async def event_generator():
        try:
            # replay buffered events first
            for msg in replay:
                yield _sse(msg["event"], msg["data"])
            # live events
            while True:
                if await request.is_disconnected():
                    break
                try:
                    msg = await asyncio.wait_for(queue.get(), timeout=15.0)
                except asyncio.TimeoutError:
                    yield ": keep-alive\n\n"
                    continue
                if msg.get("id") in replayed:
                    continue  # published between subscribe() and history(): already sent
                yield _sse(msg["event"], msg["data"])
                if msg["event"] in TERMINAL_EVENTS:
                    break
        finally:
            EVENT_BUS.unsubscribe(task_id, queue)

    return StreamingResponse(event_generator(), media_type="text/event-stream")


def _sse(event: str, data: dict[str, Any]) -> str:
    return f"event: {event}\ndata: {json.dumps(data, separators=(',', ':'))}\n\n"


# ---------------------------------------------------------------------------
# Approval submission
# ---------------------------------------------------------------------------
def _app_grant_from(payload) -> VerifiedApprovalGrant:
    """App-level grant for the worker. Ed25519 was verified by the caller;
    AuthorizationPolicy re-checks fields + single-use at tool time."""
    from datetime import datetime as _dt

    return VerifiedApprovalGrant(
        approval_id=payload.approval_id,
        tenant_id=payload.tenant_id,
        agent_id=payload.agent_id,
        tool_name=payload.tool_name,
        tool_version=payload.tool_version,
        execution_id=payload.execution_id,
        approved_by=payload.approved_by,
        sanitized_params_hash=payload.tool_arguments_digest,
        expires_at=_dt.fromtimestamp(payload.expires_at_epoch, tz=timezone.utc),
    )


@router.post("/tasks/{task_id}/approve", summary="Submit signed CryptographicApprovalGrant")
def approve_task(
    task_id: str,
    body: dict[str, Any],
    identity: Annotated[AgentIdentity, Depends(require_permissions("approvals:submit"))],
) -> dict[str, Any]:
    tenant_id = validate_tenant_id(identity.tenant_id)
    try:
        grant = CryptographicApprovalGrant.from_dict(body)
    except Exception as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Malformed approval grant.") from exc

    factory = get_default_session_factory()

    # operator key from persistent registry (kid), trusted issuer
    pkm = PersistentKeyManager(session_factory=factory, trusted_issuer=trusted_issuer(), retired_grace_period_seconds=300)
    try:
        key_entry = pkm.verify_key_validity(grant.kid)
    except Exception as exc:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Unknown or invalid approval key.") from exc

    # locate suspended outbox row for this task
    with tenant_session(tenant_id, session_factory=factory) as session:
        row = session.execute(
            sa.text("SELECT * FROM public.approval_outbox WHERE task_id = :task_id AND tenant_id = :tenant_id"),
            {"task_id": task_id, "tenant_id": tenant_id},
        ).mappings().one_or_none()
        if row is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="no suspended approval for task")

        try:
            payload = verify_approval_grant(
                grant,
                operator_public_key_pem=key_entry.public_key_pem,
                expected_tenant_id=tenant_id,
                expected_execution_id=row["execution_id"],
                expected_task_id=task_id,
                expected_agent_id=row["agent_id"],
                expected_tool_name=row["tool_name"],
                expected_tool_version=row["tool_version"],
                expected_risk_tier=row["risk_tier"],
                expected_tool_arguments_digest=row["tool_arguments_digest"],
            )
        except ApprovalGrantVerificationError as exc:
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail=f"approval rejected: {exc}") from exc

        # match approval_id + release back to pending_claim for re-claim
        if payload.approval_id != str(row["approval_id"]):
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="approval_id mismatch")

        # The durable grant and the release commit together: a worker can never claim
        # the released task before its grant exists, and a crash leaves neither behind.
        app_grant = _app_grant_from(payload)
        PersistentApprovalGrantStore.put_in_session(session, app_grant)
        session.execute(
            sa.text(
                "UPDATE public.approval_outbox SET status='pending_claim', claimed_by=NULL, claim_lease_expires_at=NULL, updated_at=now() "
                "WHERE outbox_id = :outbox_id"
            ),
            {"outbox_id": row["outbox_id"]},
        )

    # In-process fast path after the commit; workers fall back to the durable grant.
    APPROVAL_GRANT_STORE.put(app_grant)

    EVENT_BUS.publish(task_id, "approval_required", {"approval_id": payload.approval_id, "task_id": task_id, "approved": True})
    return {"approval_id": payload.approval_id, "status": "approval_staged", "task_id": task_id}
