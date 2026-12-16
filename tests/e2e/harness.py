"""
Phase 3.5 Tier-2 Mock-Based E2E Harness.

Builds a faithful offline synthetic environment for the 23-step
**Automated Incident Remediation & Deployment Rollback** workflow
(Phase 3.1 REV_1_2 §"23-step" + Phase 3.5 E2E specification).

WHAT IS REAL (not mocked) — the harness wires together actual platform code:
- ``app.security.key_manager.KeyManager`` + ``PublicKeyEntry`` (Ed25519 keys, lifecycle)
- ``app.security.jwt.JwtVerifier`` (strict asymmetric verification, kid lookup, ownership)
- ``app.security.identity.AgentIdentity`` + authoritative permissions from registry
- ``app.tools.contracts.ToolContract`` + ``app.tools.registry.ToolRegistry``
- ``app.tools.executor.ToolExecutor`` (arg validation, authz, output validation, audit)
- ``app.security.authorization.AuthorizationPolicy`` + ``VerifiedApprovalGrant``
- ``app.tools.audit.AuditEvent`` + append-only audit ledger
- ``app.audit.wal.AuditWALBuffer`` (HMAC-SHA256 chained WAL, tamper detection)
- ``app.models.router.MultiModelRouter`` (domestic sovereignty routing)
- ``app.sandboxes.profiles.WorkloadTrustProfileManager`` (sandbox profile + pre-flight)
- ``app.agents.runtime.OSContainmentSupervisor`` (host containment pre-flight)
- ``app.agents.runtime.compute_params_hash`` / ``canonicalize_json`` (RFC 8785 JCS digests)
- ``agentops_client`` SDK (Ed25519 JWT issuance, CryptographicApprovalGrant sign/verify)
- ``app.orchestration.dag.WorkflowDAG`` + ``app.orchestration.saga.SagaCoordinator`` (wired where applicable)

WHAT IS MOCKED (Tier-2, explicitly honest) — because Phase 3.2 defers durable
persistence and no PostgreSQL/Redis/Celery is running offline, and SQL
Revision 1.10 is a frozen contract NOT applied by app migrations:
- ``MockApprovalOutbox`` stands in for ``public.approval_outbox`` +
  ``claim_approval_for_dispatch()``; it faithfully reproduces atomic claim
  semantics (lock + SKIP-LOCKED analog, lease expiry, monotonic
  assignment_generation, pending_claim/claimed/dispatched_complete) but is
  in-memory, not PostgreSQL.
- ``MockRedis`` stands in for the transient Redis ``agent_dispatch`` queue.
- ``MockCelery`` stands in for Celery worker wake-up.
- ``MockKubernetes`` stands in for the external Kubernetes API.
- ``MockSubprocessSandbox`` records sandbox isolation; the real handler runs
  in-process (``app.tools.executor`` notes OS process isolation is a future
  worker concern). Containment pre-flight itself is REAL.
- SSE streaming is replaced by an in-memory ordered event log.
- Persistent identity registry is an in-memory mirror of ``public.agents`` +
  ``public.agent_credentials`` (the SQL ``lookup_public_credential()`` path
  requires a live database).
- The Ed25519 CryptographicApprovalGrant is verified cryptographically HERE;
  app-side ``VerifiedApprovalGrant`` does not itself verify signatures.
"""

from __future__ import annotations

import threading
import time
from collections import deque
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from typing import Any
from uuid import uuid4

from pydantic import BaseModel, Field

from agentops_client import (
    CryptographicApprovalGrant,
    compute_tool_arguments_digest,
    generate_ed25519_keypair,
    issue_agent_jwt,
    sign_approval_grant,
    verify_approval_grant,
)
from app.agents.runtime import (
    OSContainmentSupervisor,
    canonicalize_json,
    compute_params_hash,
)
from app.audit.wal import AuditWALBuffer
from app.models.router import ModelProviderEndpoint, MultiModelRouter
from app.sandboxes.profiles import WorkloadTrustProfileManager
from app.security.authorization import AuthorizationPolicy, VerifiedApprovalGrant
from app.security.identity import AgentIdentity
from app.security.jwt import AuthenticationError, JwtVerifier
from app.security.key_manager import (
    AllowedAlgorithm,
    KeyManager,
    PublicKeyEntry,
)
from app.tools.audit import AuditEvent, AuditEventType
from app.tools.contracts import ToolContract, ToolRiskLevel
from app.tools.executor import ToolExecutor, ToolInvocationRequest
from app.tools.registry import ToolRegistry

# ------------------------------------------------------------------------------
# Constants matching the frozen Phase 3.5 E2E scenario
# ------------------------------------------------------------------------------
TENANT_ID = "tenant-prod"
ISSUER = "agentops-client"
AUDIENCE = "agentops-runtime"
SRE_KID = "key-sre-01"
OPERATOR_KID = "key-sre-operator-01"
SRE_AGENT_ID = "sre-client-01"
WORKER_AGENT_ID = "agentops-sre-remediator"
APPROVER_ID = "sre-operator-alice"
WORKER_ID = "worker-01"
DISPATCH_ID = "disp-01"
TOOL_CLASS = "class_c"

TOOL_GET_POD_STATUS = "kubernetes.get_pod_status"
TOOL_ROLLBACK = "kubernetes.rollback_deployment"
TOOL_VERSION = "1.0.0"

PAYMENT_API_SERVICE = "payment-api"
ROLLBACK_REVISION = 12

# risk tiers (app uses CRITICAL for tool risk; grant risk_tier matches pending)
RISK_LOW = "LOW"
RISK_CRITICAL = "CRITICAL"

ROLLBACK_ARGS = {"service": PAYMENT_API_SERVICE, "revision": ROLLBACK_REVISION}
DIAGNOSTIC_ARGS = {"service": PAYMENT_API_SERVICE}


# ------------------------------------------------------------------------------
# Tool argument schemas (real Pydantic validation via ToolExecutor)
# ------------------------------------------------------------------------------
class GetPodStatusArgs(BaseModel):
    service: str = Field(min_length=1, max_length=128)


class RollbackDeploymentArgs(BaseModel):
    service: str = Field(min_length=1, max_length=128)
    revision: int = Field(ge=1, le=10_000)


# ------------------------------------------------------------------------------
# Step recording
# ------------------------------------------------------------------------------
@dataclass
class StepRecord:
    step_number: int
    name: str
    passed: bool
    detail: dict[str, Any] = field(default_factory=dict)


@dataclass
class E2EState:
    """Mutable cross-step state for the 23-step journey."""

    # step 1
    sre_private_key_pem: str | None = None
    sre_public_key_pem: str | None = None
    operator_private_key_pem: str | None = None
    operator_public_key_pem: str | None = None
    client_jwt: str | None = None
    # step 2-6
    task_id: str | None = None
    execution_id: str | None = None
    approval_id: str | None = None
    dispatch_response: dict[str, Any] | None = None
    # step 7-9
    claimed_row: dict[str, Any] | None = None
    fencing_token: int | None = None
    # step 10-12
    routed_endpoint: dict[str, Any] | None = None
    diagnostic_proposal: dict[str, Any] | None = None
    diagnostic_result: dict[str, Any] | None = None
    # step 15-18
    remediation_proposal: dict[str, Any] | None = None
    tool_arguments_digest: str | None = None
    approval_required_event: dict[str, Any] | None = None
    # step 19-22
    grant: CryptographicApprovalGrant | None = None
    reclaimed_row: dict[str, Any] | None = None
    rollback_result: dict[str, Any] | None = None
    # step 23
    final_status: str | None = None


# ------------------------------------------------------------------------------
# In-memory persistent registry (mirror of public.agents + agent_credentials)
# ------------------------------------------------------------------------------
@dataclass
class RegisteredAgent:
    agent_id: str
    tenant_id: str
    issuer: str
    status: str
    subject_type: str
    baseline_permissions: frozenset[str]
    kid: str
    algorithm: str
    public_key_pem: str
    expires_at: datetime
    not_before: datetime
    revoked_at: datetime | None = None
    credential_status: str = "active"


class InMemoryAgentRegistry:
    """Authoritative in-memory agent registry (Tier-2 stand-in for SQL RLS registry)."""

    def __init__(self) -> None:
        self._agents: dict[tuple[str, str], RegisteredAgent] = {}
        self._lock = threading.RLock()

    def register(self, agent: RegisteredAgent) -> None:
        with self._lock:
            self._agents[(agent.tenant_id, agent.agent_id)] = agent

    def resolve(self, tenant_id: str, agent_id: str, kid: str, issuer: str) -> AgentIdentity:
        """Mirror app.security.identity_resolver.IdentityResolver fail-closed checks."""
        with self._lock:
            agent = self._agents.get((tenant_id, agent_id))
        if agent is None:
            raise AuthenticationError(f"Agent '{agent_id}' not registered in tenant '{tenant_id}'.")
        if agent.issuer != issuer:
            raise AuthenticationError("Issuer mismatch.")
        if agent.status != "active":
            raise AuthenticationError(f"Agent not active: {agent.status}.")
        if agent.kid != kid:
            raise AuthenticationError("Credential kid not registered for agent.")
        if agent.credential_status != "active" or agent.revoked_at is not None:
            raise AuthenticationError("Credential revoked.")
        now = datetime.now(timezone.utc)
        if agent.expires_at <= now or agent.not_before > now:
            raise AuthenticationError("Credential not valid.")
        return AgentIdentity(
            agent_id=agent.agent_id,
            tenant_id=agent.tenant_id,
            issuer=agent.issuer,
            subject_type=agent.subject_type,  # type: ignore[arg-type]
            permissions=agent.baseline_permissions,
        )


# ------------------------------------------------------------------------------
# Mock infrastructure (Tier-2; honest stand-ins, not production)
# ------------------------------------------------------------------------------
class MockRedis:
    """Transient in-memory queue standing in for Redis `agent_dispatch`."""

    def __init__(self) -> None:
        self.queue: deque[dict[str, Any]] = deque()
        self.published: list[dict[str, Any]] = []
        self._lock = threading.Lock()

    def notify(self, topic: str, payload: dict[str, Any]) -> None:
        with self._lock:
            msg = {"topic": topic, "payload": payload, "ts": time.time()}
            self.queue.append(msg)
            self.published.append(msg)

    def drain(self, topic: str) -> list[dict[str, Any]]:
        with self._lock:
            out = [m for m in self.queue if m["topic"] == topic]
            self.queue = deque(m for m in self.queue if m["topic"] != topic)
            return out


class MockCelery:
    """In-process worker wake-up standing in for Celery."""

    def __init__(self) -> None:
        self.wakeups: list[dict[str, Any]] = []

    def wakeup(self, queue: str, payload: dict[str, Any]) -> None:
        self.wakeups.append({"queue": queue, "payload": payload})


@dataclass
class ApprovalOutboxRow:
    """Faithful in-memory analog of public.approval_outbox (SQL Rev 1.10 subset)."""

    outbox_id: str
    approval_id: str
    tenant_id: str
    execution_id: str
    task_id: str
    tool_name: str
    tool_version: str
    risk_tier: str
    tool_arguments_digest: str
    payload_snapshot: dict[str, Any]
    status: str = "pending_claim"  # pending_claim|claimed|dispatched_complete
    claim_lease_expires_at: float | None = None
    claimed_by: str | None = None
    assignment_generation: int = 0
    attempt_count: int = 0
    created_at: float = field(default_factory=time.time)


class MockApprovalOutbox:
    """
    In-memory mock of public.approval_outbox + claim_approval_for_dispatch().

    Atomic claim via a re-entrant lock + `FOR UPDATE SKIP LOCKED` analog;
    expired leases are reclaimable; assignment_generation is monotonic.
    """

    def __init__(self) -> None:
        self.rows: dict[str, ApprovalOutboxRow] = {}
        self._lock = threading.RLock()

    def insert_pending_claim(self, row: ApprovalOutboxRow) -> ApprovalOutboxRow:
        with self._lock:
            self.rows[row.outbox_id] = row
            return row

    def get(self, outbox_id: str) -> ApprovalOutboxRow | None:
        with self._lock:
            return self.rows.get(outbox_id)

    def claim_approval_for_dispatch(
        self, dispatch_id: str, lease_seconds: int = 60, tool_class: str = TOOL_CLASS
    ) -> ApprovalOutboxRow | None:
        """Atomic claim; returns claimed row or None. Mirrors SKIP LOCKED semantics."""
        with self._lock:
            now = time.time()
            candidates = [
                r for r in self.rows.values()
                if r.status == "pending_claim"
                or (r.status == "claimed" and r.claim_lease_expires_at is not None and r.claim_lease_expires_at < now)
            ]
            candidates.sort(key=lambda r: r.created_at)
            if not candidates:
                return None
            row = candidates[0]
            row.status = "claimed"
            row.claimed_by = dispatch_id
            row.claim_lease_expires_at = now + lease_seconds
            row.assignment_generation += 1
            row.attempt_count += 1
            return row

    def mark_pending_claim_released(self, outbox_id: str) -> None:
        with self._lock:
            row = self.rows[outbox_id]
            row.status = "pending_claim"
            row.claimed_by = None
            row.claim_lease_expires_at = None

    def mark_dispatched_complete(self, outbox_id: str) -> None:
        with self._lock:
            row = self.rows[outbox_id]
            row.status = "dispatched_complete"
            row.claimed_by = None
            row.claim_lease_expires_at = None


class MockKubernetes:
    """In-memory mock Kubernetes API."""

    def __init__(self) -> None:
        self.services: dict[str, dict[str, Any]] = {
            PAYMENT_API_SERVICE: {"phase": "CrashLoopBackOff", "reason": "OOMKilled", "current_revision": 13}
        }
        self.rollbacks: list[dict[str, Any]] = []

    def get_pod_status(self, service: str) -> dict[str, Any]:
        svc = self.services.get(service)
        if svc is None:
            return {"service": service, "phase": "Unknown", "reason": "NotFound"}
        return {"service": service, **svc}

    def rollback_deployment(self, service: str, revision: int) -> dict[str, Any]:
        svc = self.services.setdefault(service, {"phase": "Running", "reason": None, "current_revision": revision})
        svc["phase"] = "Running"
        svc["reason"] = None
        svc["current_revision"] = revision
        record = {"service": service, "revision": revision, "status": "rolled_back", "ts": time.time()}
        self.rollbacks.append(record)
        return {"service": service, "revision": revision, "status": "rolled_back", "phase": "Running"}


class MockSubprocessSandbox:
    """
    Stand-in for OS-level subprocess sandbox isolation.

    Real containment pre-flight (`OSContainmentSupervisor.validate_host_containment`)
    and sandbox profile selection (`WorkloadTrustProfileManager`) are REAL; the
    handler itself is invoked in-process by the real `ToolExecutor`.
    """

    def __init__(self) -> None:
        self.invocations: list[dict[str, Any]] = []

    def prepare(self) -> dict[str, Any]:
        supported, description = OSContainmentSupervisor.validate_host_containment()
        config = WorkloadTrustProfileManager.evaluate_profile(requested_gpu=False, is_user_code=True)
        return {
            "containment_supported": supported,
            "containment_description": description,
            "sandbox_profile": config.profile.value,
            "network_enabled": config.network_enabled,
            "read_only_root": config.read_only_root,
            "memory_limit_mb": config.memory_limit_mb,
        }

    def record(self, tool_name: str, args: dict[str, Any]) -> None:
        self.invocations.append({"tool_name": tool_name, "args": args})


class WALAuditSink:
    """Append-only audit sink: real AuditEvent validation + HMAC-chained WAL."""

    def __init__(self, tenant_id: str, hmac_key: bytes | str = b"agentops-e2e-audit-key") -> None:
        self.tenant_id = tenant_id
        self.events: list[AuditEvent] = []
        self.wal = AuditWALBuffer(hmac_key=hmac_key)
        self._lock = threading.RLock()

    def append(self, event: AuditEvent) -> None:
        if not isinstance(event, AuditEvent):
            raise TypeError("Only AuditEvent instances can be recorded.")
        with self._lock:
            self.events.append(event)
            self.wal.append(
                tenant_id=event.tenant_id,
                event_type=event.event_type.value,
                payload={
                    "execution_id": event.execution_id,
                    "correlation_id": event.correlation_id,
                    "agent_id": event.agent_id,
                    "tool_name": event.tool_name,
                    "tool_version": event.tool_version,
                    "duration_ms": event.duration_ms,
                    "error_code": event.error_code,
                    "metadata": dict(event.metadata),
                },
            )

    def list_events(self) -> tuple[AuditEvent, ...]:
        with self._lock:
            return tuple(self.events)

    def verify_integrity(self) -> bool:
        return self.wal.verify_integrity()


# ------------------------------------------------------------------------------
# E2E Harness
# ------------------------------------------------------------------------------
class E2EHarness:
    """Wires real AgentOps components + mock infra for the 23-step E2E."""

    def __init__(self) -> None:
        self.tenant_id = TENANT_ID
        self.issuer = ISSUER
        self.audience = AUDIENCE
        self.state = E2EState()
        self.records: list[StepRecord] = []

        # --- real crypto identity layer ---
        self.key_manager = KeyManager()
        self.jwt_verifier = JwtVerifier(
            key_manager=self.key_manager,
            expected_issuer=ISSUER,
            expected_audience=AUDIENCE,
        )
        self.registry = InMemoryAgentRegistry()

        # --- real tool layer ---
        self.tool_registry = ToolRegistry()
        self.authorization_policy = AuthorizationPolicy()
        self.audit_sink = WALAuditSink(tenant_id=TENANT_ID)
        self.tool_executor = ToolExecutor(
            registry=self.tool_registry,
            authorization_policy=self.authorization_policy,
            audit_sink=self.audit_sink,
        )
        self._register_tools()

        # --- real model routing ---
        self.model_router = MultiModelRouter()
        self.model_router.register_endpoint(
            ModelProviderEndpoint(
                provider_id="mistral-eu-primary",
                model_id="mistral-large-eu",
                residency_region="eu-central-1",
                is_healthy=True,
                priority=1,
            )
        )
        self.model_router.register_endpoint(
            ModelProviderEndpoint(
                provider_id="mistral-us-primary",
                model_id="mistral-large-us",
                residency_region="us-east-1",
                is_healthy=True,
                priority=1,
            )
        )
        self.tenant_residency_region = "eu-central-1"

        # --- mock infra (honest Tier-2) ---
        self.redis = MockRedis()
        self.celery = MockCelery()
        self.outbox = MockApprovalOutbox()
        self.kubernetes = MockKubernetes()
        self.sandbox = MockSubprocessSandbox()
        self.sse_events: dict[str, list[dict[str, Any]]] = {}
        self.tasks: dict[str, dict[str, Any]] = {}
        self._consumed_grant_nonces: set[str] = set()
        self._lock = threading.RLock()

        self._register_agents()

    # ------------------------------------------------------------------
    # Setup
    # ------------------------------------------------------------------
    def _register_tools(self) -> None:
        self.tool_registry.register(
            ToolContract(
                name=TOOL_GET_POD_STATUS,
                version=TOOL_VERSION,
                description="Read pod status for a service (read-only diagnostic).",
                args_schema=GetPodStatusArgs,
                risk_level=ToolRiskLevel.LOW,
                required_permissions=frozenset({"kubernetes:read"}),
                requires_approval=False,
                idempotent=True,
            ),
            handler=lambda args: self.kubernetes.get_pod_status(args.service),
        )
        self.tool_registry.register(
            ToolContract(
                name=TOOL_ROLLBACK,
                version=TOOL_VERSION,
                description="Roll back a deployment to a previous revision (high-risk mutating).",
                args_schema=RollbackDeploymentArgs,
                risk_level=ToolRiskLevel.CRITICAL,
                required_permissions=frozenset({"kubernetes:rollback"}),
                requires_approval=True,
                idempotent=False,
            ),
            handler=lambda args: self.kubernetes.rollback_deployment(args.service, args.revision),
        )

    def _register_agents(self) -> None:
        now = datetime.now(timezone.utc)
        expiry = now + timedelta(days=365)

        sre_kp = generate_ed25519_keypair()
        op_kp = generate_ed25519_keypair()
        self.state.sre_private_key_pem = sre_kp.private_key_pem
        self.state.sre_public_key_pem = sre_kp.public_key_pem
        self.state.operator_private_key_pem = op_kp.private_key_pem
        self.state.operator_public_key_pem = op_kp.public_key_pem

        # SRE client key (step 1; iss="agentops-client", kid="key-sre-01")
        self.key_manager.register_key(
            PublicKeyEntry.create(
                kid=SRE_KID,
                algorithm=AllowedAlgorithm.EDDSA,
                public_key_material=sre_kp.public_key_pem,
                issuer=ISSUER,
                tenant_id=TENANT_ID,
                agent_id=SRE_AGENT_ID,
                expires_at=expiry,
            )
        )
        # Operator approval key (step 19) — separate identity; NOT used for JWT.
        self.key_manager.register_key(
            PublicKeyEntry.create(
                kid=OPERATOR_KID,
                algorithm=AllowedAlgorithm.EDDSA,
                public_key_material=op_kp.public_key_pem,
                issuer=ISSUER,
                tenant_id=TENANT_ID,
                agent_id=APPROVER_ID,
                expires_at=expiry,
            )
        )

        # in-memory registry entries (mirror public.agents + credentials)
        self.registry.register(
            RegisteredAgent(
                agent_id=SRE_AGENT_ID,
                tenant_id=TENANT_ID,
                issuer=ISSUER,
                status="active",
                subject_type="service",
                baseline_permissions=frozenset({"tasks:dispatch", "tasks:status", "approvals:submit"}),
                kid=SRE_KID,
                algorithm="EdDSA",
                public_key_pem=sre_kp.public_key_pem,
                expires_at=expiry,
                not_before=now - timedelta(minutes=1),
            )
        )
        self.worker_identity = AgentIdentity(
            agent_id=WORKER_AGENT_ID,
            tenant_id=TENANT_ID,
            issuer=ISSUER,
            subject_type="service",
            permissions=frozenset(
                {"kubernetes:read", "kubernetes:rollback", "tools:execute", "audit:read"}
            ),
        )

    # ------------------------------------------------------------------
    # Recording
    # ------------------------------------------------------------------
    def record(self, step_number: int, name: str, passed: bool = True, **detail: Any) -> StepRecord:
        rec = StepRecord(step_number=step_number, name=name, passed=passed, detail=detail)
        self.records.append(rec)
        return rec

    # ------------------------------------------------------------------
    # In-memory transport for the SDK
    # ------------------------------------------------------------------
    def transport_handler(self, method: str, path: str, json_body: Any, headers: dict[str, str]):
        from agentops_client import TransportResponse

        if method == "GET" and path == "/health":
            return TransportResponse(200, {"status": "ok", "service": "agentops-runtime"})
        if method == "GET" and path == "/api/v1/auth/me":
            identity = self.verify_request(headers)
            return TransportResponse(200, {
                "agent_id": identity.agent_id,
                "tenant_id": identity.tenant_id,
                "issuer": identity.issuer,
                "subject_type": identity.subject_type,
                "permissions": sorted(identity.permissions),
            })
        if method == "POST" and path == "/api/v1/tasks/dispatch":
            status, body = self.gateway_dispatch(json_body or {}, headers)
            return TransportResponse(status, body)
        if method == "GET" and path.startswith("/api/v1/tasks/") and path.endswith("/stream"):
            self.verify_request(headers)
            task_id = path.split("/")[4]
            return TransportResponse(200, {"task_id": task_id, "events": self.sse_events.get(task_id, [])})
        if method == "GET" and path.startswith("/api/v1/tasks/"):
            self.verify_request(headers)
            task_id = path.split("/")[4]
            task = self.tasks.get(task_id)
            if task is None:
                return TransportResponse(404, {"detail": "task not found"})
            return TransportResponse(200, task)
        if method == "POST" and path.startswith("/api/v1/tasks/") and path.endswith("/approve"):
            task_id = path.split("/")[4]
            status, body = self.gateway_approve(task_id, json_body or {}, headers)
            return TransportResponse(status, body)
        return TransportResponse(404, {"detail": f"No mock route {method} {path}"})

    # ------------------------------------------------------------------
    # Gateway verification (step 3) — REAL JwtVerifier + registry
    # ------------------------------------------------------------------
    def verify_request(self, headers: dict[str, str]) -> AgentIdentity:
        auth = headers.get("Authorization") or headers.get("authorization") or ""
        scheme, _, token = auth.partition(" ")
        if scheme.lower() != "bearer" or not token.strip():
            raise AuthenticationError("Missing or empty Bearer token.")
        verified = self.jwt_verifier.verify_token(token.strip())
        return self.registry.resolve(
            tenant_id=verified.tenant_id,
            agent_id=verified.agent_id,
            kid=verified.key_id,
            issuer=verified.issuer,
        )

    # ------------------------------------------------------------------
    # SSE (step 9/14/18/23) — in-memory ordered event log
    # ------------------------------------------------------------------
    def emit_sse(self, task_id: str, event: str, data: dict[str, Any]) -> None:
        self.sse_events.setdefault(task_id, []).append({"event": event, "data": data})

    # ------------------------------------------------------------------
    # Audit (step 13/17/23) — append-only + HMAC chain
    # ------------------------------------------------------------------
    def emit_audit(
        self,
        event_type: AuditEventType,
        *,
        execution_id: str,
        correlation_id: str,
        agent_id: str,
        tool_name: str,
        tool_version: str | None = None,
        error_code: str | None = None,
        metadata: tuple[tuple[str, Any], ...] = (),
    ) -> None:
        self.audit_sink.append(
            AuditEvent(
                event_type=event_type,
                execution_id=execution_id,
                correlation_id=correlation_id,
                tenant_id=self.tenant_id,
                agent_id=agent_id,
                tool_name=tool_name if len(tool_name) >= 3 else f"op:{tool_name}",
                tool_version=tool_version,
                error_code=error_code,
                metadata=tuple(metadata),  # type: ignore[arg-type]
            )
        )

    # ------------------------------------------------------------------
    # Gateway dispatch (steps 2-5) 
    # ------------------------------------------------------------------
    def gateway_dispatch(self, body: dict[str, Any], headers: dict[str, str]) -> tuple[int, dict[str, Any]]:
        identity = self.verify_request(headers)  # step 3 (REAL)
        tenant_id = identity.tenant_id
        if tenant_id != self.tenant_id:
            raise AuthenticationError("Cross-tenant dispatch forbidden.")

        task_id = str(uuid4())
        execution_id = str(uuid4())
        alert = body.get("parameters", {})

        self.tasks[task_id] = {
            "task_id": task_id,
            "execution_id": execution_id,
            "tenant_id": tenant_id,
            "agent_id": body.get("agent_id", WORKER_AGENT_ID),
            "prompt": body.get("prompt"),
            "status": "QUEUED",
            "parameters": alert,
        }

        self.state.task_id = task_id
        self.state.execution_id = execution_id

        # step 4: outbox creation (mock SQL Rev 1.10 analog) — ONE row.
        # `status='pending_claim'`, payload snapshot = alert data; high-risk
        # approval fields are attached at suspension (step 17) on the SAME row.
        outbox_id = str(uuid4())
        self.state.approval_id = str(uuid4())  # approval id assigned; used at suspension
        self.outbox_id = outbox_id
        self.outbox.insert_pending_claim(
            ApprovalOutboxRow(
                outbox_id=outbox_id,
                approval_id=self.state.approval_id,
                tenant_id=tenant_id,
                execution_id=execution_id,
                task_id=task_id,
                tool_name=TOOL_GET_POD_STATUS,
                tool_version=TOOL_VERSION,
                risk_tier=RISK_LOW,
                tool_arguments_digest=compute_params_hash(DIAGNOSTIC_ARGS),
                payload_snapshot={"alert": alert, "prompt": body.get("prompt")},
            )
        )

        # step 5: transient Redis notification + Celery wake-up
        notify_payload = {"task_id": task_id, "tenant_id": tenant_id, "outbox_id": outbox_id}
        self.redis.notify("agent_dispatch", notify_payload)
        self.celery.wakeup("agent_dispatch", notify_payload)

        self.emit_audit(
            AuditEventType.EXECUTION_REQUESTED,
            execution_id=execution_id,
            correlation_id=task_id,
            agent_id=identity.agent_id,
            tool_name="agent_engine.submit_task",
            metadata=(("tenant", tenant_id),),
        )

        # step 6: HTTP 202 + task_id; client connects to stream
        self.emit_sse(task_id, "task_accepted", {"task_id": task_id, "status": "QUEUED"})
        return 202, {"task_id": task_id, "execution_id": execution_id, "status": "QUEUED"}

    # ------------------------------------------------------------------
    # Suspension & checkpointing (step 17) — release claim, back to pending_claim
    # ------------------------------------------------------------------
    def suspend_for_approval(
        self,
        *,
        outbox_id: str,
        execution_id: str,
        task_id: str,
        checkpoint: dict[str, Any],
        tool_arguments: dict[str, Any],
    ) -> ApprovalOutboxRow:
        """Worker checkpoints, attaches high-risk tool binding, releases claim lease."""
        with self._lock:
            row = self.outbox.rows[outbox_id]
            digest = compute_params_hash(tool_arguments)
            self.state.tool_arguments_digest = digest
            row.tool_name = TOOL_ROLLBACK
            row.tool_version = TOOL_VERSION
            row.risk_tier = RISK_CRITICAL
            row.tool_arguments_digest = digest
            row.payload_snapshot = {**row.payload_snapshot, "checkpoint": checkpoint, "pending_tool_call": tool_arguments}
        self.outbox.mark_pending_claim_released(outbox_id)
        # record execution_denied in audit log
        self.emit_audit(
            AuditEventType.EXECUTION_DENIED,
            execution_id=execution_id,
            correlation_id=task_id,
            agent_id=WORKER_AGENT_ID,
            tool_name=TOOL_ROLLBACK,
            tool_version=TOOL_VERSION,
            error_code="APPROVAL_REQUIRED",
            metadata=(("risk_tier", RISK_CRITICAL), ("args_digest", digest)),
        )
        return self.outbox.rows[outbox_id]

    # ------------------------------------------------------------------
    # Approval submission (step 20)
    # ------------------------------------------------------------------
    def gateway_approve(self, task_id: str, body: dict[str, Any], headers: dict[str, str]) -> tuple[int, dict[str, Any]]:
        identity = self.verify_request(headers)
        grant = CryptographicApprovalGrant.from_dict(body)

        # verify operator Ed25519 signature + field binding + digest (REAL)
        operator_public = self.state.operator_public_key_pem
        assert operator_public is not None
        row = self.outbox.rows.get(getattr(self, "outbox_id", ""))
        task = self.tasks.get(task_id)
        expected_execution_id = task["execution_id"] if task else None
        payload = verify_approval_grant(
            grant,
            operator_public_key_pem=operator_public,
            expected_tenant_id=self.tenant_id,
            expected_execution_id=expected_execution_id,
            expected_task_id=task_id,
            expected_agent_id=WORKER_AGENT_ID,
            expected_tool_name=TOOL_ROLLBACK,
            expected_tool_version=TOOL_VERSION,
            expected_risk_tier=RISK_CRITICAL,
            expected_tool_arguments_digest=row.tool_arguments_digest if row else None,
        )
        self.state.grant = grant

        # match approval_id against the suspended outbox row
        if row is not None and payload.approval_id != row.approval_id:
            raise AuthenticationError("Approval approval_id mismatch.")

        return 202, {"approval_id": payload.approval_id, "status": "approval_staged", "task_id": task_id}

    # ------------------------------------------------------------------
    # Tool execution helper (steps 12 & 22) — REAL ToolExecutor
    # ------------------------------------------------------------------
    def execute_tool(
        self,
        tool_name: str,
        args: dict[str, Any],
        *,
        execution_id: str,
        correlation_id: str,
        approval: VerifiedApprovalGrant | None = None,
    ):
        return self.tool_executor.execute(
            ToolInvocationRequest(
                tool_name=tool_name,
                tool_version=TOOL_VERSION,
                execution_id=execution_id,
                correlation_id=correlation_id,
                arguments=args,
                identity=self.worker_identity,
                approval=approval,
            )
        )

    # ------------------------------------------------------------------
    # SDK client factory
    # ------------------------------------------------------------------
    def make_client(self):
        from agentops_client import AgentOpsClient, InMemoryTransport

        assert self.state.sre_private_key_pem is not None
        return AgentOpsClient(
            InMemoryTransport(self.transport_handler),
            private_key_pem=self.state.sre_private_key_pem,
            kid=SRE_KID,
            tenant_id=self.tenant_id,
            agent_id=SRE_AGENT_ID,
            issuer=self.issuer,
            audience=self.audience,
        )
