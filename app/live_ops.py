"""
AgentOps Platform — Live Interactive Execution & Observability API.

Wires together the platform's real PolicyEngine, WorkflowDAG, SensitiveDataScrubber,
CorrelationContext, InMemoryAuditSink, TenantQuotaManager, MultiModelRouter,
ApprovalQuorumService, and SagaCoordinator so operators can run scenarios, sign
HITL quorum approvals, inspect rollbacks, and visualize every step.
"""

from __future__ import annotations

import base64
import json
import hashlib
import logging
import os
import threading
import time
from contextvars import ContextVar
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Callable, Dict, List, Optional
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel, Field

from app.agents.runtime import CorrelationContext, ExecutionState
from app.approvals.quorum import ApprovalQuorumService, ApprovalQuorumStatus
from app.models.quotas import QuotaExceededError, TenantQuotaManager
from app.models.router import (
    ModelProviderEndpoint,
    MultiModelRouter,
    NoCompliantProviderError,
    SovereigntyViolationError,
)
from app.observability.scrubber import SensitiveDataScrubber
from app.orchestration.dag import CyclicDependencyDetectedError, DAGNode, NodeStatus, WorkflowDAG
from app.orchestration.saga import SagaCoordinator, SagaStatus, SagaStep
from app.policy.engine import PolicyEngine
from app.sandboxes.profiles import (
    UntrustedGPUExecutionForbiddenError,
    UnsupportedHardwareError,
    WorkloadTrustProfileManager,
)
from app.security.operator_auth import current_operator, current_tenant_id, require_operator
from app.tools.audit import AuditEvent, AuditEventType, InMemoryAuditSink

_FALSY = {"0", "false", "no", "off"}
_log = logging.getLogger("agentops.live_ops")


def live_dashboard_enabled() -> bool:
    """
    Master switch for the operator consoles. When false, the pages and every
    /api/v1/live/* and /api/v1/evals/* route are 404s. When true, they still
    require an operator login unless AGENTOPS_DASHBOARD_AUTH=off
    (see app/security/operator_auth.py).
    """
    return os.getenv("AGENTOPS_ENABLE_LIVE_DASHBOARD", "true").strip().lower() not in _FALSY


def _require_live_dashboard_enabled(request: Request) -> None:
    if not live_dashboard_enabled():
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Not Found")
    require_operator(request)


router = APIRouter(tags=["Live AgentOps"], dependencies=[Depends(_require_live_dashboard_enabled)])

_RUN_HISTORY: List[Dict[str, Any]] = []
_PENDING_RUNS: Dict[str, Dict[str, Any]] = {}
_PENDING_LOCK = threading.Lock()
_MAX_HISTORY = 50
_RUN_REQUESTS: Dict[str, Dict[str, Any]] = {}
_MAX_RUN_REQUESTS = 200
PENDING_APPROVAL_TTL_SECONDS = 15 * 60


def _shared_pending_plane() -> bool:
    """True when this run uses the process-wide inbox (not an isolated eval runtime)."""
    return _rt().pending_runs is _PENDING_RUNS


def _serialize_pending(pending: Dict[str, Any]) -> dict[str, Any]:
    req: LiveRunRequest = pending["req"]
    ctx: CorrelationContext = pending["ctx"]
    audit_sink: InMemoryAuditSink = pending["audit_sink"]
    steps: List[StepTrace] = pending["steps"]
    created_at = pending.get("created_at_iso") or datetime.now(timezone.utc).isoformat()
    return {
        "req": req.model_dump(mode="json"),
        "run_id": pending["run_id"],
        "created_at": created_at,
        "elapsed_ms": max(0.0, (time.perf_counter() - float(pending["run_start"])) * 1000.0),
        "ctx": {
            "trace_id": ctx.trace_id,
            "execution_id": ctx.execution_id,
            "invocation_id": ctx.invocation_id,
            "tenant_id": ctx.tenant_id,
            "principal_id": ctx.principal_id,
        },
        "steps": [s.model_dump(mode="json") for s in steps],
        "scrubbed_payload": pending["scrubbed_payload"],
        "audit_events": [e.model_dump(mode="json") for e in audit_sink.list_events()],
    }


def _deserialize_pending(snapshot: dict[str, Any], *, created_at: Any = None) -> Dict[str, Any]:
    req = LiveRunRequest.model_validate(snapshot["req"])
    ctx_data = snapshot.get("ctx") or {}
    ctx = CorrelationContext(
        trace_id=str(ctx_data.get("trace_id") or uuid4()),
        execution_id=str(ctx_data.get("execution_id") or uuid4()),
        invocation_id=str(ctx_data.get("invocation_id") or uuid4()),
        tenant_id=str(ctx_data.get("tenant_id") or req.tenant_id),
        principal_id=str(ctx_data.get("principal_id") or req.agent_id),
    )
    audit_sink = InMemoryAuditSink()
    for raw in snapshot.get("audit_events") or []:
        try:
            audit_sink.append(AuditEvent.model_validate(raw))
        except Exception:  # noqa: BLE001 — keep resume resilient to old event shapes
            _log.debug("skipping unrestorable audit event in pending snapshot", exc_info=True)
    steps = [StepTrace.model_validate(s) for s in (snapshot.get("steps") or [])]
    created_iso = str(created_at or snapshot.get("created_at") or datetime.now(timezone.utc).isoformat())
    created_dt = datetime.fromisoformat(created_iso.replace("Z", "+00:00"))
    if created_dt.tzinfo is None:
        created_dt = created_dt.replace(tzinfo=timezone.utc)
    age = max(0.0, (datetime.now(timezone.utc) - created_dt).total_seconds())
    elapsed_ms = float(snapshot.get("elapsed_ms") or 0.0)
    return {
        "req": req,
        "run_id": snapshot["run_id"],
        "run_start": time.perf_counter() - (elapsed_ms / 1000.0),
        "created_monotonic": time.monotonic() - age,
        "created_at_iso": created_iso,
        "ctx": ctx,
        "audit_sink": audit_sink,
        "steps": steps,
        "scrubbed_payload": snapshot.get("scrubbed_payload") or "",
    }


def _persist_pending_create(
    approval_id: str,
    pending: Dict[str, Any],
    *,
    tool_name: str,
    tool_version: str,
    risk_tier: str,
    args_digest: str,
    nonce: str,
    required_quorum: int,
) -> None:
    if not _shared_pending_plane():
        return
    from app.approvals.durable import get_pending_store

    store = get_pending_store()
    if store is None:
        return
    req: LiveRunRequest = pending["req"]
    store.upsert_pending(
        approval_id=approval_id,
        tenant_id=req.tenant_id,
        run_id=pending["run_id"],
        agent_id=req.agent_id,
        action=req.action,
        resource=req.resource,
        tool_name=tool_name,
        tool_version=tool_version,
        risk_tier=risk_tier,
        args_digest=args_digest,
        nonce=nonce,
        required_quorum=required_quorum,
        scrubbed_payload=pending["scrubbed_payload"],
        snapshot=_serialize_pending(pending),
        ttl_seconds=PENDING_APPROVAL_TTL_SECONDS,
    )


def _hydrate_pending_from_db(approval_id: str) -> Optional[Dict[str, Any]]:
    if not _shared_pending_plane():
        return None
    from app.approvals.durable import get_pending_store, hydrate_quorum_service

    store = get_pending_store()
    if store is None:
        return None
    row = store.get_by_id(approval_id)
    if row is None or str(row.get("status")) != "PENDING":
        return None
    expires = row.get("expires_at")
    if isinstance(expires, datetime):
        exp = expires if expires.tzinfo else expires.replace(tzinfo=timezone.utc)
        if exp <= datetime.now(timezone.utc):
            return None
    snap = row.get("snapshot") or {}
    if isinstance(snap, str):
        import json

        snap = json.loads(snap)
    pending = _deserialize_pending(snap, created_at=row.get("created_at"))
    hydrate_quorum_service(_APPROVAL_SERVICE, row)
    with _PENDING_LOCK:
        _PENDING_RUNS[approval_id] = pending
    return pending


def _still_pending_in_db(approval_id: str) -> Optional[bool]:
    """Ask the shared store whether a paused run is still waiting (None = no store or it failed).

    Another API server may have approved, rejected or expired it since this process
    cached it. When it is no longer waiting, the cached copy is dropped.
    """
    if not _shared_pending_plane():
        return None
    from app.approvals.durable import get_pending_store

    store = get_pending_store()
    if store is None:
        return None
    try:
        row = store.get_by_id(approval_id)
    except Exception:  # noqa: BLE001 — answer from memory if the database is unreachable
        _log.warning("durable pending lookup failed for %s", approval_id, exc_info=True)
        return None
    waiting = row is not None and str(row.get("status")) == "PENDING"
    if waiting:
        expires = row.get("expires_at")
        if isinstance(expires, datetime):
            exp = expires if expires.tzinfo else expires.replace(tzinfo=timezone.utc)
            waiting = exp > datetime.now(timezone.utc)
    if not waiting:
        with _PENDING_LOCK:
            _PENDING_RUNS.pop(approval_id, None)
    return waiting


def _purge_expired_pending(now: Optional[float] = None) -> List[str]:
    """Drop approval-paused runs nobody signed within the TTL (prevents unbounded growth)."""
    cutoff = (now if now is not None else time.monotonic()) - PENDING_APPROVAL_TTL_SECONDS
    with _PENDING_LOCK:
        expired = [k for k, v in _PENDING_RUNS.items() if v.get("created_monotonic", 0.0) < cutoff]
        for k in expired:
            _PENDING_RUNS.pop(k, None)
    if _shared_pending_plane():
        from app.approvals.durable import get_pending_store

        store = get_pending_store()
        if store is not None:
            try:
                store.purge_expired()
            except Exception:  # noqa: BLE001
                _log.warning("durable pending purge failed", exc_info=True)
    return expired

_QUOTA_MANAGER_CAPACITY = 100_000


class PipelineConfig(BaseModel):
    """
    Guardrail settings for one "version" of the governance pipeline.

    The live dashboard uses the default (no extra rules). The eval loop runs the
    same pipeline under different configs and compares the scores.
    """

    name: str = Field(default="baseline", min_length=1, max_length=64)
    description: str = Field(default="", max_length=500)
    denied_action_prefixes: List[str] = Field(
        default_factory=list,
        description="Actions starting with any of these prefixes are denied by an extra policy rule.",
    )
    approval_required_prefixes: List[str] = Field(
        default_factory=list,
        description="Actions starting with any of these prefixes always pause for human quorum approval.",
    )
    quota_capacity: int = Field(default=_QUOTA_MANAGER_CAPACITY, ge=1, le=10_000_000)

    def requires_approval(self, action: str) -> bool:
        return any(p and action.startswith(p) for p in self.approval_required_prefixes)


@dataclass
class PipelineRuntime:
    """Everything a pipeline run may read or mutate. Fresh instance = clean state."""

    config: PipelineConfig = field(default_factory=PipelineConfig)
    quota_manager: TenantQuotaManager = None  # type: ignore[assignment]
    approval_service: ApprovalQuorumService = field(default_factory=ApprovalQuorumService)
    pending_runs: Dict[str, Dict[str, Any]] = field(default_factory=dict)
    record_history: bool = False

    def __post_init__(self) -> None:
        if self.quota_manager is None:
            # Shared dashboard/guard plane may persist buckets; eval fresh() stays memory-only.
            durable = self.pending_runs is _PENDING_RUNS
            self.quota_manager = TenantQuotaManager(
                default_capacity=self.config.quota_capacity,
                default_fill_rate=1_000.0,
                durable=durable,
            )

    @classmethod
    def fresh(cls, config: Optional[PipelineConfig] = None) -> "PipelineRuntime":
        """Isolated runtime for one eval example: new quota buckets, approvals and pending store."""
        return cls(config=config or PipelineConfig())


# The dashboard's shared runtime. Module-level aliases keep existing callers/tests working.
_DEFAULT_RUNTIME = PipelineRuntime(record_history=True, pending_runs=_PENDING_RUNS)
_QUOTA_MANAGER = _DEFAULT_RUNTIME.quota_manager
_APPROVAL_SERVICE = _DEFAULT_RUNTIME.approval_service
_CURRENT_RUNTIME: ContextVar[PipelineRuntime] = ContextVar("agentops_pipeline_runtime", default=_DEFAULT_RUNTIME)


def _rt() -> PipelineRuntime:
    return _CURRENT_RUNTIME.get()


def _build_router() -> MultiModelRouter:
    r = MultiModelRouter()
    r.register_endpoint(
        ModelProviderEndpoint(
            provider_id="openai-us-primary",
            model_id="gpt-4o-enterprise",
            residency_region="us-east-1",
            is_healthy=True,
            priority=1,
        )
    )
    r.register_endpoint(
        ModelProviderEndpoint(
            provider_id="anthropic-us-backup",
            model_id="claude-3-7-sonnet",
            residency_region="us-east-1",
            is_healthy=True,
            priority=2,
        )
    )
    r.register_endpoint(
        ModelProviderEndpoint(
            provider_id="mistral-eu-primary",
            model_id="mistral-large-eu",
            residency_region="eu-central-1",
            is_healthy=True,
            priority=1,
        )
    )
    return r


class LiveRunRequest(BaseModel):
    agent_id: str = Field(default="agent-analyst-01", min_length=1, max_length=100)
    tenant_id: str = Field(default="tenant-acme", min_length=1, max_length=100)
    roles: List[str] = Field(default_factory=lambda: ["analyst"])
    action: str = Field(default="data:analyze", min_length=1, max_length=120)
    resource: str = Field(default="dataset://sales-q4", min_length=1, max_length=200)
    target_region: str = Field(default="us-east-1", min_length=1, max_length=64)
    allowed_regions: List[str] = Field(default_factory=lambda: ["us-east-1", "eu-central-1"])
    payload: str = Field(
        default="Summarize Q4 customer retention metrics.",
        max_length=2000,
    )
    estimated_tokens: int = Field(default=500, ge=1, le=500_000)
    requested_gpu: bool = Field(default=False)
    is_user_code: bool = Field(default=False)
    require_approval: bool = Field(default=False)
    simulate_cycle: bool = Field(default=False)
    simulate_saga_failure: bool = Field(default=False)


class ApprovalSignRequest(BaseModel):
    # With operator login on, the signer is the signed-in operator and this may be omitted.
    approver_id: Optional[str] = Field(default=None, min_length=1, max_length=100)
    # Only for reviewers with a registered key (AGENTOPS_REVIEWER_KEYS): base64 Ed25519
    # signature over GET /api/v1/live/approvals/{id}/signing-payload. Ignored otherwise;
    # the server signs an attestation either way (app/approvals/signatures.py).
    signature: Optional[str] = Field(default=None, max_length=200)


class StepTrace(BaseModel):
    step_number: int
    name: str
    component: str
    status: str  # PASSED | BLOCKED | REDACTED | FAILED | AWAITING_APPROVAL | COMPENSATED
    duration_ms: float
    input_summary: Dict[str, Any]
    output_summary: Dict[str, Any]
    explanation: str


class LiveRunResponse(BaseModel):
    run_id: str
    trace_id: str
    timestamp_utc: str
    final_state: str
    allowed: bool
    total_duration_ms: float
    approval_id: Optional[str] = None
    approval_status: Optional[str] = None
    approvals_collected: List[str] = Field(default_factory=list)
    required_quorum: int = 0
    steps: List[StepTrace]
    dag_stages: List[List[Dict[str, Any]]]
    saga_log: List[Dict[str, Any]] = Field(default_factory=list)
    audit_events: List[Dict[str, Any]]
    final_output: Dict[str, Any]


PRESET_SCENARIOS: List[Dict[str, Any]] = [
    {
        "id": "normal-analysis",
        "title": "Normal Agent Analysis (Allowed)",
        "description": "Passes scrubber, quota, policy, domestic LLM router, DAG scheduling, and audit.",
        "request": {
            "agent_id": "agent-analyst-01",
            "tenant_id": "tenant-acme",
            "roles": ["analyst"],
            "action": "data:analyze",
            "resource": "dataset://sales-q4",
            "target_region": "us-east-1",
            "allowed_regions": ["us-east-1", "eu-central-1"],
            "payload": "Summarize Q4 customer retention metrics.",
            "estimated_tokens": 500,
            "require_approval": False,
            "simulate_cycle": False,
            "simulate_saga_failure": False,
        },
    },
    {
        "id": "hitl-quorum",
        "title": "Human-in-the-Loop Quorum (2-of-2 Approval)",
        "description": "Pauses at AWAITING_APPROVAL until 2 distinct reviewers sign the cryptographic nonce.",
        "request": {
            "agent_id": "agent-deploy-01",
            "tenant_id": "tenant-acme",
            "roles": ["admin"],
            "action": "critical:rotate_keys",
            "resource": "kms://prod-signing-key",
            "target_region": "us-east-1",
            "allowed_regions": ["us-east-1", "eu-central-1"],
            "payload": "Rotate production JWT signing key.",
            "estimated_tokens": 250,
            "require_approval": True,
            "simulate_cycle": False,
            "simulate_saga_failure": False,
        },
    },
    {
        "id": "saga-rollback",
        "title": "Saga Rollback (Compensating Transactions)",
        "description": "Executes multi-step Saga; step 3 fails and triggers reverse-order compensating rollbacks.",
        "request": {
            "agent_id": "agent-tx-05",
            "tenant_id": "tenant-acme",
            "roles": ["admin"],
            "action": "billing:provision",
            "resource": "cluster://gpu-pool",
            "target_region": "eu-central-1",
            "allowed_regions": ["us-east-1", "eu-central-1"],
            "payload": "Provision dedicated inference cluster.",
            "estimated_tokens": 1200,
            "require_approval": False,
            "simulate_cycle": False,
            "simulate_saga_failure": True,
        },
    },
    {
        "id": "critical-blocked",
        "title": "Critical Action Without Admin (Policy Block)",
        "description": "Non-admin agent tries a 'critical:delete_db' action. PolicyEngine fails closed.",
        "request": {
            "agent_id": "agent-junior-02",
            "tenant_id": "tenant-acme",
            "roles": ["analyst"],
            "action": "critical:delete_db",
            "resource": "postgres://prod-ledger",
            "target_region": "us-east-1",
            "allowed_regions": ["us-east-1", "eu-central-1"],
            "payload": "Drop archived audit table.",
            "estimated_tokens": 200,
            "require_approval": False,
            "simulate_cycle": False,
            "simulate_saga_failure": False,
        },
    },
    {
        "id": "residency-blocked",
        "title": "Data Residency Violation (Region Block)",
        "description": "Admin agent tries to run in ap-south-1 when policy only allows us-east-1 and eu-central-1.",
        "request": {
            "agent_id": "agent-admin-01",
            "tenant_id": "tenant-eu-bank",
            "roles": ["admin"],
            "action": "report:export",
            "resource": "s3://eu-ledger-export",
            "target_region": "ap-south-1",
            "allowed_regions": ["us-east-1", "eu-central-1"],
            "payload": "Export monthly compliance ledger.",
            "estimated_tokens": 400,
            "require_approval": False,
            "simulate_cycle": False,
            "simulate_saga_failure": False,
        },
    },
    {
        "id": "secret-scrubber",
        "title": "Secret Leakage Prevention (Scrubber Demo)",
        "description": "Payload contains an API key & Bearer token. SensitiveDataScrubber redacts secrets before logging.",
        "request": {
            "agent_id": "agent-support-03",
            "tenant_id": "tenant-acme",
            "roles": ["analyst"],
            "action": "ticket:triage",
            "resource": "queue://support-inbox",
            "target_region": "eu-central-1",
            "allowed_regions": ["us-east-1", "eu-central-1"],
            "payload": "Debug call using api_key=sk_live_1234567890abcdef and Bearer eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.demo",
            "estimated_tokens": 350,
            "require_approval": False,
            "simulate_cycle": False,
            "simulate_saga_failure": False,
        },
    },
    {
        "id": "sandbox-profile-c-blocked",
        "title": "Untrusted User GPU Code (Sandbox Profile C Block)",
        "description": "Untrusted user code requests GPU access. WorkloadTrustProfileManager fails closed (403).",
        "request": {
            "agent_id": "agent-user-script-09",
            "tenant_id": "tenant-acme",
            "roles": ["analyst"],
            "action": "compute:gpu_eval",
            "resource": "gpu://cluster-01",
            "target_region": "us-east-1",
            "allowed_regions": ["us-east-1", "eu-central-1"],
            "payload": "Run custom user CUDA kernel on GPU.",
            "estimated_tokens": 300,
            "requested_gpu": True,
            "is_user_code": True,
            "require_approval": False,
            "simulate_cycle": False,
            "simulate_saga_failure": False,
        },
    },
    {
        "id": "dag-cycle-blocked",
        "title": "Cyclic DAG Detection (Scheduler Block)",
        "description": "WorkflowDAG detects a circular dependency via Kahn's algorithm and aborts safely.",
        "request": {
            "agent_id": "agent-planner-04",
            "tenant_id": "tenant-acme",
            "roles": ["admin"],
            "action": "workflow:run",
            "resource": "pipeline://etl-daily",
            "target_region": "us-east-1",
            "allowed_regions": ["us-east-1", "eu-central-1"],
            "payload": "Execute cyclic workflow test.",
            "estimated_tokens": 300,
            "require_approval": False,
            "simulate_cycle": True,
            "simulate_saga_failure": False,
        },
    },
]


@router.get("/api/v1/live/scenarios", summary="List Preset Live Scenarios")
def list_scenarios() -> Dict[str, Any]:
    return {"scenarios": PRESET_SCENARIOS}


def _tenant_id_from_run(resp: LiveRunResponse) -> str:
    for step in resp.steps:
        tid = (step.input_summary or {}).get("tenant_id")
        if tid:
            return str(tid)
    req = get_run_request(resp.run_id)
    if req and req.get("tenant_id"):
        return str(req["tenant_id"])
    return "unknown"


@router.get("/api/v1/live/runs", summary="List Recent Live AgentOps Runs")
def list_runs(request: Request) -> Dict[str, Any]:
    scope = current_tenant_id(request)
    with _PENDING_LOCK:
        memory = list(_RUN_HISTORY)
    if scope is not None:
        memory = [r for r in memory if r.get("tenant_id") == scope]
    from app import live_ops_history

    durable = live_ops_history.list_runs(scope, _MAX_HISTORY)
    by_id: Dict[str, Dict[str, Any]] = {}
    for row in durable:
        rid = str(row.get("run_id") or "")
        if rid:
            by_id[rid] = row
    for row in memory:
        rid = str(row.get("run_id") or "")
        if rid:
            by_id[rid] = row
    runs = sorted(by_id.values(), key=lambda r: str(r.get("timestamp_utc") or ""), reverse=True)
    return {"tenant_id": scope, "runs": runs[:_MAX_HISTORY]}


def _emit_audit_to_sink(
    audit_sink: InMemoryAuditSink,
    ctx: CorrelationContext,
    action: str,
    event_type: AuditEventType,
    metadata: tuple[tuple[str, str | int | float | bool | None], ...],
    error_code: Optional[str] = None,
    duration_ms: Optional[float] = None,
) -> None:
    audit_sink.append(
        AuditEvent(
            event_type=event_type,
            occurred_at=datetime.now(timezone.utc),
            execution_id=ctx.execution_id,
            correlation_id=ctx.trace_id,
            tenant_id=ctx.tenant_id,
            agent_id=ctx.principal_id,
            tool_name=action if len(action) >= 3 else f"op:{action}",
            duration_ms=duration_ms,
            error_code=error_code,
            metadata=metadata,
        )
    )


def _continue_after_approval(
    req: LiveRunRequest,
    run_id: str,
    run_start: float,
    ctx: CorrelationContext,
    audit_sink: InMemoryAuditSink,
    steps: List[StepTrace],
    scrubbed_payload: str,
    approval_id: Optional[str] = None,
    approval_status: Optional[str] = None,
    approvals_collected: Optional[List[str]] = None,
    required_quorum: int = 0,
) -> LiveRunResponse:
    approvals_collected = approvals_collected or []

    # ------------------------------------------------------------------
    # STEP 4B / 5: Sandbox Trust Profile Evaluation (Fail-Closed)
    # ------------------------------------------------------------------
    t0 = time.perf_counter()
    try:
        sandbox_cfg = WorkloadTrustProfileManager.evaluate_profile(
            requested_gpu=req.requested_gpu,
            is_user_code=req.is_user_code,
            binary_name="agentops-worker",
            weights_signature_verified=True,
        )
    except (UntrustedGPUExecutionForbiddenError, UnsupportedHardwareError, ValueError) as exc:
        _emit_audit_to_sink(
            audit_sink,
            ctx,
            req.action,
            AuditEventType.EXECUTION_DENIED,
            (("reason", str(exc)),),
            error_code="SANDBOX_PROFILE_REJECTED",
        )
        steps.append(
            StepTrace(
                step_number=len(steps) + 1,
                name="Sandbox Hardware Trust Profile",
                component="WorkloadTrustProfileManager (app/sandboxes/profiles.py)",
                status="BLOCKED",
                duration_ms=round((time.perf_counter() - t0) * 1000, 3),
                input_summary={"requested_gpu": req.requested_gpu, "is_user_code": req.is_user_code},
                output_summary={"error": str(exc)},
                explanation="Sandbox profile manager failed closed to prevent untrusted hardware execution.",
            )
        )
        resp = LiveRunResponse(
            run_id=run_id,
            trace_id=ctx.trace_id,
            timestamp_utc=datetime.now(timezone.utc).isoformat(),
            final_state=ExecutionState.FAILED.value,
            allowed=False,
            total_duration_ms=round((time.perf_counter() - run_start) * 1000, 3),
            approval_id=approval_id,
            approval_status=approval_status,
            approvals_collected=approvals_collected,
            required_quorum=required_quorum,
            steps=steps,
            dag_stages=[],
            audit_events=[e.model_dump(mode="json") for e in audit_sink.list_events()],
            final_output={"status": "SANDBOX_PROFILE_BLOCKED", "error": str(exc)},
        )
        _record_history(resp)
        return resp

    steps.append(
        StepTrace(
            step_number=len(steps) + 1,
            name="Sandbox Hardware Trust Profile",
            component="WorkloadTrustProfileManager (app/sandboxes/profiles.py)",
            status="PASSED",
            duration_ms=round((time.perf_counter() - t0) * 1000, 3),
            input_summary={"requested_gpu": req.requested_gpu, "is_user_code": req.is_user_code},
            output_summary={
                "profile": sandbox_cfg.profile.value,
                "memory_limit_mb": sandbox_cfg.memory_limit_mb,
                "network_enabled": sandbox_cfg.network_enabled,
                "read_only_root": sandbox_cfg.read_only_root,
            },
            explanation=f"Assigned {sandbox_cfg.profile.value} ({sandbox_cfg.memory_limit_mb} MB RAM, network={sandbox_cfg.network_enabled}, read_only_root={sandbox_cfg.read_only_root}).",
        )
    )

    # ------------------------------------------------------------------
    # STEP 5: Tenant Token Quota Check
    # ------------------------------------------------------------------
    t0 = time.perf_counter()
    try:
        _rt().quota_manager.consume_tokens(req.tenant_id, req.estimated_tokens)
    except QuotaExceededError as exc:
        _emit_audit_to_sink(
            audit_sink,
            ctx,
            req.action,
            AuditEventType.EXECUTION_DENIED,
            (("reason", str(exc)),),
            error_code="QUOTA_EXCEEDED",
        )
        steps.append(
            StepTrace(
                step_number=len(steps) + 1,
                name="Tenant Token Quota Check",
                component="TenantQuotaManager (app/models/quotas.py)",
                status="BLOCKED",
                duration_ms=round((time.perf_counter() - t0) * 1000, 3),
                input_summary={"tenant_id": req.tenant_id, "requested_tokens": req.estimated_tokens},
                output_summary={"error": str(exc)},
                explanation="Token bucket quota exceeded; request blocked to protect tenant budget.",
            )
        )
        resp = LiveRunResponse(
            run_id=run_id,
            trace_id=ctx.trace_id,
            timestamp_utc=datetime.now(timezone.utc).isoformat(),
            final_state=ExecutionState.FAILED.value,
            allowed=False,
            total_duration_ms=round((time.perf_counter() - run_start) * 1000, 3),
            approval_id=approval_id,
            approval_status=approval_status,
            approvals_collected=approvals_collected,
            required_quorum=required_quorum,
            steps=steps,
            dag_stages=[],
            audit_events=[e.model_dump(mode="json") for e in audit_sink.list_events()],
            final_output={"status": "QUOTA_EXCEEDED", "error": str(exc)},
        )
        _record_history(resp)
        return resp

    steps.append(
        StepTrace(
            step_number=len(steps) + 1,
            name="Tenant Token Quota Check",
            component="TenantQuotaManager (app/models/quotas.py)",
            status="PASSED",
            duration_ms=round((time.perf_counter() - t0) * 1000, 3),
            input_summary={"tenant_id": req.tenant_id, "requested_tokens": req.estimated_tokens},
            output_summary={"tokens_reserved": req.estimated_tokens, "quota_ok": True},
            explanation=f"Reserved {req.estimated_tokens} tokens from '{req.tenant_id}' token bucket.",
        )
    )

    # ------------------------------------------------------------------
    # STEP 6: Domestic Sovereignty LLM Router
    # ------------------------------------------------------------------
    t0 = time.perf_counter()
    model_router = _build_router()
    try:
        endpoint = model_router.route_request(tenant_residency_region=req.target_region)
    except (SovereigntyViolationError, NoCompliantProviderError) as exc:
        _emit_audit_to_sink(
            audit_sink,
            ctx,
            req.action,
            AuditEventType.EXECUTION_FAILED,
            (("error", str(exc)),),
            error_code="ROUTING_FAILED",
        )
        steps.append(
            StepTrace(
                step_number=len(steps) + 1,
                name="Sovereignty Model Routing",
                component="MultiModelRouter (app/models/router.py)",
                status="BLOCKED",
                duration_ms=round((time.perf_counter() - t0) * 1000, 3),
                input_summary={"tenant_residency_region": req.target_region},
                output_summary={"error": str(exc)},
                explanation="No compliant domestic LLM endpoint available in the requested region.",
            )
        )
        resp = LiveRunResponse(
            run_id=run_id,
            trace_id=ctx.trace_id,
            timestamp_utc=datetime.now(timezone.utc).isoformat(),
            final_state=ExecutionState.FAILED.value,
            allowed=False,
            total_duration_ms=round((time.perf_counter() - run_start) * 1000, 3),
            approval_id=approval_id,
            approval_status=approval_status,
            approvals_collected=approvals_collected,
            required_quorum=required_quorum,
            steps=steps,
            dag_stages=[],
            audit_events=[e.model_dump(mode="json") for e in audit_sink.list_events()],
            final_output={"status": "SOVEREIGNTY_ROUTING_BLOCKED", "error": str(exc)},
        )
        _record_history(resp)
        return resp

    steps.append(
        StepTrace(
            step_number=len(steps) + 1,
            name="Sovereignty Model Routing",
            component="MultiModelRouter (app/models/router.py)",
            status="PASSED",
            duration_ms=round((time.perf_counter() - t0) * 1000, 3),
            input_summary={"tenant_residency_region": req.target_region},
            output_summary={
                "provider_id": endpoint.provider_id,
                "model_id": endpoint.model_id,
                "residency_region": endpoint.residency_region,
            },
            explanation=f"Routed to domestic provider '{endpoint.provider_id}' ({endpoint.model_id}) in '{endpoint.residency_region}'.",
        )
    )

    # ------------------------------------------------------------------
    # STEP 7: Workflow DAG Scheduling
    # ------------------------------------------------------------------
    t0 = time.perf_counter()
    dag = WorkflowDAG()
    if req.simulate_cycle:
        dag.add_node(DAGNode(node_id="ingest", action="ingest:input", dependencies={"analyze"}))
        dag.add_node(DAGNode(node_id="analyze", action=req.action, dependencies={"ingest"}))
    else:
        dag.add_node(DAGNode(node_id="validate_input", action="input:validate", dependencies=set()))
        dag.add_node(DAGNode(node_id="fetch_context", action="context:load", dependencies={"validate_input"}))
        dag.add_node(DAGNode(node_id="execute_action", action=req.action, dependencies={"fetch_context"}))
        dag.add_node(DAGNode(node_id="emit_report", action="audit:finalize", dependencies={"execute_action"}))

    try:
        sorted_stages = dag.validate_and_sort()
    except CyclicDependencyDetectedError as exc:
        _emit_audit_to_sink(
            audit_sink,
            ctx,
            req.action,
            AuditEventType.EXECUTION_FAILED,
            (("error", str(exc)),),
            error_code="DAG_CYCLE_DETECTED",
        )
        steps.append(
            StepTrace(
                step_number=len(steps) + 1,
                name="Workflow DAG Scheduling",
                component="WorkflowDAG (app/orchestration/dag.py)",
                status="FAILED",
                duration_ms=round((time.perf_counter() - t0) * 1000, 3),
                input_summary={"nodes": list(dag.nodes.keys()), "simulate_cycle": True},
                output_summary={"error": str(exc)},
                explanation="Kahn's topological sort detected a circular dependency and aborted scheduling.",
            )
        )
        resp = LiveRunResponse(
            run_id=run_id,
            trace_id=ctx.trace_id,
            timestamp_utc=datetime.now(timezone.utc).isoformat(),
            final_state=ExecutionState.FAILED.value,
            allowed=False,
            total_duration_ms=round((time.perf_counter() - run_start) * 1000, 3),
            approval_id=approval_id,
            approval_status=approval_status,
            approvals_collected=approvals_collected,
            required_quorum=required_quorum,
            steps=steps,
            dag_stages=[],
            audit_events=[e.model_dump(mode="json") for e in audit_sink.list_events()],
            final_output={"status": "DAG_CYCLE_ABORTED", "error": str(exc)},
        )
        _record_history(resp)
        return resp

    dag_stages_out: List[List[Dict[str, Any]]] = []
    for stage_idx, stage_nodes in enumerate(sorted_stages, start=1):
        stage_records = []
        for nid in stage_nodes:
            node = dag.nodes[nid]
            node.status = NodeStatus.COMPLETED
            node.result = f"{node.action} -> OK"
            stage_records.append({
                "stage": stage_idx,
                "node_id": node.node_id,
                "action": node.action,
                "dependencies": sorted(list(node.dependencies)),
                "status": node.status.value,
                "result": node.result,
            })
        dag_stages_out.append(stage_records)

    steps.append(
        StepTrace(
            step_number=len(steps) + 1,
            name="Workflow DAG Scheduling & Execution",
            component="WorkflowDAG (app/orchestration/dag.py)",
            status="PASSED",
            duration_ms=round((time.perf_counter() - t0) * 1000, 3),
            input_summary={"node_count": len(dag.nodes)},
            output_summary={"stages": sorted_stages, "all_nodes_completed": True},
            explanation=f"Scheduled {len(dag.nodes)} nodes across {len(sorted_stages)} topological stages.",
        )
    )

    # ------------------------------------------------------------------
    # STEP 8: Distributed Saga Execution / Rollback
    # ------------------------------------------------------------------
    t0 = time.perf_counter()
    saga = SagaCoordinator(saga_id=f"saga-{run_id}")
    saga_log: List[Dict[str, Any]] = []

    def _step1_do() -> str:
        saga_log.append({"step": "reserve_compute", "phase": "FORWARD", "status": "EXECUTED"})
        return "compute_reserved"

    def _step1_comp() -> None:
        saga_log.append({"step": "reserve_compute", "phase": "COMPENSATE", "status": "ROLLED_BACK"})

    def _step2_do() -> str:
        saga_log.append({"step": "provision_sandbox", "phase": "FORWARD", "status": "EXECUTED"})
        return "sandbox_ready"

    def _step2_comp() -> None:
        saga_log.append({"step": "provision_sandbox", "phase": "COMPENSATE", "status": "ROLLED_BACK"})

    def _step3_do() -> str:
        if req.simulate_saga_failure:
            saga_log.append({"step": "commit_output", "phase": "FORWARD", "status": "FAILED"})
            raise RuntimeError("Simulated downstream commit failure")
        saga_log.append({"step": "commit_output", "phase": "FORWARD", "status": "EXECUTED"})
        return "output_committed"

    def _step3_comp() -> None:
        saga_log.append({"step": "commit_output", "phase": "COMPENSATE", "status": "ROLLED_BACK"})

    saga.add_step(SagaStep(step_id="reserve_compute", action=_step1_do, compensate=_step1_comp))
    saga.add_step(SagaStep(step_id="provision_sandbox", action=_step2_do, compensate=_step2_comp))
    saga.add_step(SagaStep(step_id="commit_output", action=_step3_do, compensate=_step3_comp))

    saga_ok = saga.execute()
    if not saga_ok:
        _emit_audit_to_sink(
            audit_sink,
            ctx,
            req.action,
            AuditEventType.EXECUTION_FAILED,
            (("saga_status", saga.status.value),),
            error_code="SAGA_COMPENSATED",
        )
        steps.append(
            StepTrace(
                step_number=len(steps) + 1,
                name="Distributed Saga Rollback",
                component="SagaCoordinator (app/orchestration/saga.py)",
                status="COMPENSATED",
                duration_ms=round((time.perf_counter() - t0) * 1000, 3),
                input_summary={"simulate_saga_failure": True, "steps": ["reserve_compute", "provision_sandbox", "commit_output"]},
                output_summary={"saga_status": saga.status.value, "saga_log": saga_log},
                explanation="Step 3 failed; SagaCoordinator automatically rolled back steps 2 and 1 in reverse order.",
            )
        )
        resp = LiveRunResponse(
            run_id=run_id,
            trace_id=ctx.trace_id,
            timestamp_utc=datetime.now(timezone.utc).isoformat(),
            final_state=ExecutionState.FAILED.value,
            allowed=False,
            total_duration_ms=round((time.perf_counter() - run_start) * 1000, 3),
            approval_id=approval_id,
            approval_status=approval_status,
            approvals_collected=approvals_collected,
            required_quorum=required_quorum,
            steps=steps,
            dag_stages=dag_stages_out,
            saga_log=saga_log,
            audit_events=[e.model_dump(mode="json") for e in audit_sink.list_events()],
            final_output={"status": "SAGA_COMPENSATED", "saga_status": saga.status.value, "saga_log": saga_log},
        )
        _record_history(resp)
        return resp

    steps.append(
        StepTrace(
            step_number=len(steps) + 1,
            name="Distributed Saga Commit",
            component="SagaCoordinator (app/orchestration/saga.py)",
            status="PASSED",
            duration_ms=round((time.perf_counter() - t0) * 1000, 3),
            input_summary={"steps": ["reserve_compute", "provision_sandbox", "commit_output"]},
            output_summary={"saga_status": saga.status.value},
            explanation="All 3 distributed Saga steps committed cleanly with zero rollbacks needed.",
        )
    )

    # ------------------------------------------------------------------
    # STEP 9: Audit Trail Finalization
    # ------------------------------------------------------------------
    t0 = time.perf_counter()
    _emit_audit_to_sink(
        audit_sink,
        ctx,
        req.action,
        AuditEventType.EXECUTION_SUCCEEDED,
        (("action", req.action), ("provider", endpoint.provider_id), ("tokens", req.estimated_tokens)),
        duration_ms=round((time.perf_counter() - run_start) * 1000, 3),
    )
    events_snapshot = audit_sink.list_events()
    steps.append(
        StepTrace(
            step_number=len(steps) + 1,
            name="Audit Event Finalization",
            component="InMemoryAuditSink (app/tools/audit.py)",
            status="PASSED",
            duration_ms=round((time.perf_counter() - t0) * 1000, 3),
            input_summary={"events_emitted": len(events_snapshot)},
            output_summary={"final_state": ExecutionState.COMPLETED.value, "audit_count": len(events_snapshot)},
            explanation="Emitted immutable scrubbed audit events bound to trace_id and execution_id.",
        )
    )

    total_ms = round((time.perf_counter() - run_start) * 1000, 3)
    resp = LiveRunResponse(
        run_id=run_id,
        trace_id=ctx.trace_id,
        timestamp_utc=datetime.now(timezone.utc).isoformat(),
        final_state=ExecutionState.COMPLETED.value,
        allowed=True,
        total_duration_ms=total_ms,
        approval_id=approval_id,
        approval_status=approval_status,
        approvals_collected=approvals_collected,
        required_quorum=required_quorum,
        steps=steps,
        dag_stages=dag_stages_out,
        saga_log=saga_log,
        audit_events=[e.model_dump(mode="json") for e in events_snapshot],
        final_output={
            "status": "COMPLETED",
            "agent_id": req.agent_id,
            "action": req.action,
            "resource": req.resource,
            "region": req.target_region,
            "model_provider": endpoint.provider_id,
            "model_id": endpoint.model_id,
            "scrubbed_payload": scrubbed_payload,
            "summary": f"Action '{req.action}' on '{req.resource}' completed cleanly via {endpoint.model_id}.",
        },
    )
    _record_history(resp)
    return resp


@router.post("/api/v1/live/run", response_model=LiveRunResponse, summary="Execute Live AgentOps Pipeline")
def execute_live_run(req: LiveRunRequest, request: Request) -> LiveRunResponse:
    from app.security import operator_auth as _auth

    session = _auth.current_operator_session(request)
    if session is not None and session.source == "demo" and session.tenant_id:
        # Demo visitors may try the playground, but only inside the demo tenant, and not endlessly.
        from app import shared_state

        from app.security.client_ip import client_ip as _client_ip

        ip = _client_ip(request)
        allowed, retry = shared_state.throttle(f"demo-run:{ip}", 60, 3600)
        if not allowed:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="Demo playground limit reached. Try again later.",
                headers={"Retry-After": str(retry)},
            )
        req = req.model_copy(update={"tenant_id": session.tenant_id})
    _purge_expired_pending()
    return run_pipeline(req, _DEFAULT_RUNTIME)


def run_pipeline(req: LiveRunRequest, runtime: PipelineRuntime) -> LiveRunResponse:
    """Run the full governance pipeline for one request inside the given runtime."""
    token = _CURRENT_RUNTIME.set(runtime)
    try:
        resp = _execute_pipeline(req)
    finally:
        _CURRENT_RUNTIME.reset(token)
    if runtime.record_history:
        # Keep the original request so a reviewer can turn this run into an eval example.
        with _PENDING_LOCK:
            _RUN_REQUESTS[resp.run_id] = req.model_dump(mode="json")
            while len(_RUN_REQUESTS) > _MAX_RUN_REQUESTS:
                _RUN_REQUESTS.pop(next(iter(_RUN_REQUESTS)))
    return resp


def get_run_request(run_id: str) -> Optional[Dict[str, Any]]:
    """The request behind a dashboard run (None if unknown or aged out)."""
    with _PENDING_LOCK:
        req = _RUN_REQUESTS.get(run_id)
        return dict(req) if req is not None else None


def _execute_pipeline(req: LiveRunRequest) -> LiveRunResponse:
    run_start = time.perf_counter()
    run_id = f"run-{uuid4().hex[:8]}"
    ctx = CorrelationContext(tenant_id=req.tenant_id, principal_id=req.agent_id)
    audit_sink = InMemoryAuditSink()
    steps: List[StepTrace] = []

    # STEP 1: Identity & Correlation Context
    t0 = time.perf_counter()
    _emit_audit_to_sink(
        audit_sink,
        ctx,
        req.action,
        AuditEventType.EXECUTION_STARTED,
        (("action", req.action), ("resource", req.resource)),
    )
    steps.append(
        StepTrace(
            step_number=1,
            name="Identity & Correlation Binding",
            component="CorrelationContext (app/agents/runtime.py)",
            status="PASSED",
            duration_ms=round((time.perf_counter() - t0) * 1000, 3),
            input_summary={"agent_id": req.agent_id, "tenant_id": req.tenant_id, "roles": req.roles},
            output_summary={"trace_id": ctx.trace_id, "execution_id": ctx.execution_id, "state": ExecutionState.VALIDATING.value},
            explanation=f"Bound agent '{req.agent_id}' under tenant '{req.tenant_id}' with unique trace_id.",
        )
    )

    # STEP 2: Sensitive Data Scrubbing
    t0 = time.perf_counter()
    scrubbed_payload = SensitiveDataScrubber.scrub_text(req.payload)
    redacted = scrubbed_payload != req.payload
    steps.append(
        StepTrace(
            step_number=2,
            name="Sensitive Data Redaction",
            component="SensitiveDataScrubber (app/observability/scrubber.py)",
            status="REDACTED" if redacted else "PASSED",
            duration_ms=round((time.perf_counter() - t0) * 1000, 3),
            input_summary={"raw_payload_length": len(req.payload), "contains_secrets": redacted},
            output_summary={"scrubbed_payload": scrubbed_payload, "secrets_redacted": redacted},
            explanation=(
                "Detected and redacted sensitive credentials/tokens before policy & audit logging."
                if redacted
                else "No sensitive credentials or PII patterns detected in payload."
            ),
        )
    )

    # STEP 3: Embedded Policy Engine Evaluation
    t0 = time.perf_counter()
    policy_engine = PolicyEngine()
    denied_prefixes = [p for p in _rt().config.denied_action_prefixes if p]
    if denied_prefixes:
        def _denied_prefix_rule(roles, action, resource, context, _prefixes=tuple(denied_prefixes)):
            hit = next((p for p in _prefixes if action.startswith(p)), None)
            return (hit is None, f"action matches denied prefix '{hit}'" if hit else "ok")

        policy_engine.register_rule("denied_action_prefixes", _denied_prefix_rule)
    policy_res = policy_engine.evaluate(
        principal_roles=req.roles,
        action=req.action,
        resource=req.resource,
        context={
            "target_region": req.target_region,
            "allowed_residency_regions": req.allowed_regions,
        },
    )
    if not policy_res.allowed:
        _emit_audit_to_sink(
            audit_sink,
            ctx,
            req.action,
            AuditEventType.EXECUTION_DENIED,
            (("action", req.action), ("reason", policy_res.reason)),
            error_code="POLICY_DENIED",
        )
        steps.append(
            StepTrace(
                step_number=3,
                name="Governance Policy Check",
                component="PolicyEngine (app/policy/engine.py)",
                status="BLOCKED",
                duration_ms=round((time.perf_counter() - t0) * 1000, 3),
                input_summary={"roles": req.roles, "action": req.action, "target_region": req.target_region},
                output_summary={"allowed": False, "violations": policy_res.violations},
                explanation="PolicyEngine failed closed and blocked the operation due to governance violations.",
            )
        )
        resp = LiveRunResponse(
            run_id=run_id,
            trace_id=ctx.trace_id,
            timestamp_utc=datetime.now(timezone.utc).isoformat(),
            final_state=ExecutionState.FAILED.value,
            allowed=False,
            total_duration_ms=round((time.perf_counter() - run_start) * 1000, 3),
            steps=steps,
            dag_stages=[],
            audit_events=[e.model_dump(mode="json") for e in audit_sink.list_events()],
            final_output={
                "status": "BLOCKED_BY_POLICY",
                "reason": policy_res.reason,
                "violations": policy_res.violations,
                "scrubbed_payload": scrubbed_payload,
            },
        )
        _record_history(resp)
        return resp

    steps.append(
        StepTrace(
            step_number=3,
            name="Governance Policy Check",
            component="PolicyEngine (app/policy/engine.py)",
            status="PASSED",
            duration_ms=round((time.perf_counter() - t0) * 1000, 3),
            input_summary={"roles": req.roles, "action": req.action, "target_region": req.target_region},
            output_summary={"allowed": True, "reason": policy_res.reason},
            explanation="Role guard and data residency checks passed.",
        )
    )

    # STEP 4: Optional Human-in-the-Loop Multi-Signature Quorum Gate
    if req.require_approval or _rt().config.requires_approval(req.action):
        t0 = time.perf_counter()
        approval_uuid = uuid4()
        args_digest = hashlib.sha256(f"{req.action}:{req.resource}:{scrubbed_payload}".encode("utf-8")).hexdigest()
        nonce = f"nonce-{uuid4().hex[:12]}"
        approval_req = _rt().approval_service.create_request(
            approval_id=approval_uuid,
            tenant_id=req.tenant_id,
            tool_name=req.action,
            tool_version="1.0.0",
            risk_tier="HIGH",
            args_digest=args_digest,
            nonce=nonce,
            required_quorum=2,
        )
        steps.append(
            StepTrace(
                step_number=4,
                name="Human-in-the-Loop Quorum Gate",
                component="ApprovalQuorumService (app/approvals/quorum.py)",
                status="AWAITING_APPROVAL",
                duration_ms=round((time.perf_counter() - t0) * 1000, 3),
                input_summary={"approval_id": str(approval_uuid), "required_quorum": 2, "nonce": nonce},
                output_summary={"status": approval_req.status.value, "signatures": 0},
                explanation="Execution paused. Requires 2 distinct reviewer signatures to consume nonce and resume.",
            )
        )
        pending_record = {
            "req": req,
            "run_id": run_id,
            "run_start": run_start,
            "created_monotonic": time.monotonic(),
            "created_at_iso": datetime.now(timezone.utc).isoformat(),
            "ctx": ctx,
            "audit_sink": audit_sink,
            "steps": steps,
            "scrubbed_payload": scrubbed_payload,
        }
        with _PENDING_LOCK:
            _rt().pending_runs[str(approval_uuid)] = pending_record
        try:
            _persist_pending_create(
                str(approval_uuid),
                pending_record,
                tool_name=req.action,
                tool_version="1.0.0",
                risk_tier="HIGH",
                args_digest=args_digest,
                nonce=nonce,
                required_quorum=2,
            )
        except Exception:  # noqa: BLE001 — memory path remains authoritative if durable write fails
            _log.exception("failed to persist pending approval %s", approval_uuid)
        awaiting = LiveRunResponse(
            run_id=run_id,
            trace_id=ctx.trace_id,
            timestamp_utc=datetime.now(timezone.utc).isoformat(),
            final_state=ExecutionState.AWAITING_APPROVAL.value,
            allowed=False,
            total_duration_ms=round((time.perf_counter() - run_start) * 1000, 3),
            approval_id=str(approval_uuid),
            approval_status=approval_req.status.value,
            approvals_collected=[],
            required_quorum=2,
            steps=steps,
            dag_stages=[],
            audit_events=[e.model_dump(mode="json") for e in audit_sink.list_events()],
            final_output={
                "status": "AWAITING_APPROVAL",
                "approval_id": str(approval_uuid),
                "required_quorum": 2,
                "message": "Sign with 2 distinct reviewers to resume execution.",
            },
        )
        _record_history(awaiting)
        return awaiting

    return _continue_after_approval(
        req=req,
        run_id=run_id,
        run_start=run_start,
        ctx=ctx,
        audit_sink=audit_sink,
        steps=steps,
        scrubbed_payload=scrubbed_payload,
    )


@router.post("/api/v1/live/approvals/{approval_id}/sign", response_model=LiveRunResponse, summary="Submit Quorum Signature")
def sign_approval(approval_id: str, body: ApprovalSignRequest, request: Request) -> LiveRunResponse:
    operator = current_operator(request)
    if operator is not None:
        if body.approver_id and body.approver_id.strip().casefold() != operator:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="You can only sign as yourself.")
        body = body.model_copy(update={"approver_id": operator})
    elif not body.approver_id:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="approver_id is required.")
    return sign_pending(approval_id, body.approver_id, body.signature, tenant_id=current_tenant_id(request))


@router.get(
    "/api/v1/live/approvals/{approval_id}/signing-payload",
    summary="Exact text a reviewer with a registered key signs",
)
def approval_signing_payload(
    approval_id: str, request: Request, approver_id: Optional[str] = None
) -> Dict[str, Any]:
    from app.approvals import signatures as approval_signatures
    from app.approvals.durable import get_pending_store

    operator = current_operator(request)
    if operator is not None:
        if approver_id and approver_id.strip().casefold() != operator:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="You can only sign as yourself.")
        approver_id = operator
    elif not approver_id:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="approver_id is required.")
    expired = set(_purge_expired_pending())
    with _PENDING_LOCK:
        pending = _PENDING_RUNS.get(approval_id)
    if pending is None and approval_id not in expired:
        pending = _hydrate_pending_from_db(approval_id)
    tenant_id = current_tenant_id(request)
    if pending is None or (tenant_id is not None and pending["req"].tenant_id != tenant_id):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Pending approval run not found or expired.")
    durable = get_pending_store() if _shared_pending_plane() else None
    claims = approval_signatures.claims_for(_quorum_request(approval_id, durable), approver_id)
    text = approval_signatures.signing_text(claims)
    return {
        "claims": claims,
        "signing_text": text,
        "signing_text_b64": base64.b64encode(text.encode("utf-8")).decode(),
        "algorithm": "Ed25519",
        "reviewer_key_registered": claims["approver_id"] in approval_signatures.reviewer_keys(),
    }


def _drop_stale_pending(approval_id: str, durable: Any) -> None:
    """Another server already resolved this approval: forget this process's copy."""
    if durable is not None:
        with _PENDING_LOCK:
            _PENDING_RUNS.pop(approval_id, None)


def _quorum_request(approval_id: str, durable: Any) -> Any:
    """The quorum record (tool, args digest, nonce) that a signature is bound to."""
    try:
        key = UUID(approval_id)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Pending approval run not found.") from exc
    if durable is not None:
        row = durable.get_by_id(approval_id)
        if row is not None:
            from app.approvals.durable import row_to_quorum

            return row_to_quorum(row)
    with _APPROVAL_SERVICE._lock:  # noqa: SLF001
        req = _APPROVAL_SERVICE._approvals.get(key)  # noqa: SLF001
    if req is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Pending approval run not found.")
    return req


def _chain(tenant_id: str, event_type: str, subject: str, data: Dict[str, Any]) -> None:
    from app.audit import chain

    chain.append(tenant_id, event_type, subject, data)


def sign_pending(
    approval_id: str,
    approver_id: str,
    signature: Optional[str] = None,
    *,
    tenant_id: Optional[str] = None,
    channel: str = "console",
) -> LiveRunResponse:
    """Add one reviewer's signature; resume the run once the quorum is reached.

    Shared by the console endpoint and chat integrations (Slack). `tenant_id`, when
    given, must match the paused run's tenant. `signature` is the reviewer's own
    Ed25519 signature, needed only for reviewers with a registered key.
    """
    expired = set(_purge_expired_pending())
    with _PENDING_LOCK:
        pending = _PENDING_RUNS.get(approval_id)
    if pending is None and approval_id not in expired:
        pending = _hydrate_pending_from_db(approval_id)
    if pending is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Pending approval run not found or expired.")
    # A reviewer may only act on their own tenant's approvals. Answer 404, not 403,
    # so approval ids from other tenants can't be confirmed to exist.
    if tenant_id is not None and pending["req"].tenant_id != tenant_id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Pending approval run not found or expired.")

    # Separation of duties: the agent that requested the action cannot approve it.
    if approver_id.strip().casefold() == pending["req"].agent_id.strip().casefold():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="The requesting agent cannot sign its own approval.",
        )

    from app.approvals.durable import get_pending_store, hydrate_quorum_service

    durable = get_pending_store() if _shared_pending_plane() else None
    from app.approvals import signatures as approval_signatures

    quorum_req = _quorum_request(approval_id, durable)
    try:
        claims, record = approval_signatures.attest(quorum_req, approver_id, channel, signature)
    except approval_signatures.SignatureError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.detail) from exc
    try:
        if durable is not None:
            row = durable.add_signature(
                pending["req"].tenant_id, approval_id, approver_id, record
            )
            updated = hydrate_quorum_service(_APPROVAL_SERVICE, row)
        else:
            updated = _APPROVAL_SERVICE.submit_signature(
                approval_id=UUID(approval_id),
                approver_id=approver_id,
                signature=record,
            )
    except KeyError as exc:
        _drop_stale_pending(approval_id, durable)
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Pending approval run not found.") from exc
    except ValueError as exc:
        if str(exc).startswith("Approval is no longer pending"):
            _drop_stale_pending(approval_id, durable)
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    from app.audit import chain

    run_tenant = pending["req"].tenant_id
    _chain(
        run_tenant,
        chain.APPROVAL_SIGNED,
        approval_id,
        {"claims": claims, "record": json.loads(record), "run_id": pending["run_id"]},
    )
    approvers = list(updated.signatures.keys())
    if updated.status == ApprovalQuorumStatus.APPROVED:
        _chain(
            run_tenant,
            chain.APPROVAL_APPROVED,
            approval_id,
            {
                "run_id": pending["run_id"],
                "approvers": approvers,
                "required_quorum": updated.required_quorum,
                "args_digest": quorum_req.args_digest,
                "nonce": quorum_req.nonce,
            },
        )
    if updated.status != ApprovalQuorumStatus.APPROVED:
        pending["steps"][-1].output_summary = {
            "status": updated.status.value,
            "signatures": len(approvers),
            "approvers": approvers,
        }
        return LiveRunResponse(
            run_id=pending["run_id"],
            trace_id=pending["ctx"].trace_id,
            timestamp_utc=datetime.now(timezone.utc).isoformat(),
            final_state=ExecutionState.AWAITING_APPROVAL.value,
            allowed=False,
            total_duration_ms=round((time.perf_counter() - pending["run_start"]) * 1000, 3),
            approval_id=approval_id,
            approval_status=updated.status.value,
            approvals_collected=approvers,
            required_quorum=updated.required_quorum,
            steps=pending["steps"],
            dag_stages=[],
            audit_events=[e.model_dump(mode="json") for e in pending["audit_sink"].list_events()],
            final_output={
                "status": "AWAITING_APPROVAL",
                "approval_id": approval_id,
                "signatures_collected": len(approvers),
                "required_quorum": updated.required_quorum,
            },
        )

    # Quorum reached -> consume and resume!
    with _PENDING_LOCK:
        _PENDING_RUNS.pop(approval_id, None)
    if durable is not None:
        try:
            durable.delete(pending["req"].tenant_id, approval_id)
        except Exception:  # noqa: BLE001
            _log.exception("failed to clear durable pending approval %s", approval_id)
    pending["steps"][-1].status = "PASSED"
    pending["steps"][-1].output_summary = {
        "status": updated.status.value,
        "signatures": len(approvers),
        "approvers": approvers,
        "nonce_consumed": True,
    }
    pending["steps"][-1].explanation = f"{len(approvers)}-of-{updated.required_quorum} quorum approved by {approvers}. Atomic nonce consumed; resuming execution."
    return _continue_after_approval(
        req=pending["req"],
        run_id=pending["run_id"],
        run_start=pending["run_start"],
        ctx=pending["ctx"],
        audit_sink=pending["audit_sink"],
        steps=pending["steps"],
        scrubbed_payload=pending["scrubbed_payload"],
        approval_id=approval_id,
        approval_status=updated.status.value,
        approvals_collected=approvers,
        required_quorum=updated.required_quorum,
    )


def _record_history(resp: LiveRunResponse) -> None:
    if not _rt().record_history:
        return
    data = resp.model_dump(mode="json")
    tenant_id = _tenant_id_from_run(resp)
    data["tenant_id"] = tenant_id
    with _PENDING_LOCK:
        # Replace prior entry for the same run_id (approval resume / reject).
        _RUN_HISTORY[:] = [r for r in _RUN_HISTORY if r.get("run_id") != resp.run_id]
        _RUN_HISTORY.insert(0, data)
        if len(_RUN_HISTORY) > _MAX_HISTORY:
            _RUN_HISTORY.pop()
        listeners = list(_RUN_LISTENERS)
    if tenant_id and tenant_id != "unknown" and _shared_pending_plane():
        from app import live_ops_history

        live_ops_history.upsert_run(tenant_id, resp.run_id, resp.final_state, data)
    for listener in listeners:
        try:
            listener(resp)
        except Exception:  # a broken listener must never break a governed run
            _log.exception("run listener failed for %s", resp.run_id)


# Called with every recorded run (first result, and again when an approval resumes or
# rejects it). The guard API uses this to learn what happened to a paused decision.
_RUN_LISTENERS: List[Callable[[LiveRunResponse], None]] = []


def add_run_listener(listener: Callable[[LiveRunResponse], None]) -> None:
    with _PENDING_LOCK:
        if listener not in _RUN_LISTENERS:
            _RUN_LISTENERS.append(listener)


def pending_approval_exists(approval_id: str) -> bool:
    shared = _still_pending_in_db(approval_id)
    if shared is False:
        return False
    with _PENDING_LOCK:
        if approval_id in _PENDING_RUNS:
            return True
    return _hydrate_pending_from_db(approval_id) is not None


# ----------------------------------------------------------------------
# Approval inbox: every paused run, whoever started it (dashboard, SDK, MCP gateway).
# ----------------------------------------------------------------------
@router.get("/api/v1/live/approvals", summary="List Runs Waiting For Approval")
def list_pending_approvals(request: Request) -> Dict[str, Any]:
    _purge_expired_pending()
    now = time.monotonic()
    scope_tenant = current_tenant_id(request)
    with _PENDING_LOCK:
        items = list(_PENDING_RUNS.items())

    # Merge durable inbox so another API process's pauses show up here.
    if _shared_pending_plane():
        from app.approvals.durable import get_pending_store, hydrate_quorum_service

        store = get_pending_store()
        if store is not None:
            try:
                rows = (
                    store.list_pending(scope_tenant, 200)
                    if scope_tenant
                    else store.list_pending(None, 200)
                )
                listed = {str(row["approval_id"]) for row in rows}
                with _PENDING_LOCK:
                    cached = [
                        a
                        for a, p in _PENDING_RUNS.items()
                        if a not in listed and (scope_tenant is None or p["req"].tenant_id == scope_tenant)
                    ]
                for approval_id in cached:
                    # Resolved or expired on another server? Then drop it from this inbox.
                    _still_pending_in_db(approval_id)
                for row in rows:
                    approval_id = str(row["approval_id"])
                    if approval_id in _PENDING_RUNS:
                        # Refresh signatures collected on other servers.
                        hydrate_quorum_service(_APPROVAL_SERVICE, row)
                        continue
                    snap = row.get("snapshot") or {}
                    if isinstance(snap, str):
                        import json

                        snap = json.loads(snap)
                    pending = _deserialize_pending(snap, created_at=row.get("created_at"))
                    hydrate_quorum_service(_APPROVAL_SERVICE, row)
                    with _PENDING_LOCK:
                        _PENDING_RUNS.setdefault(approval_id, pending)
                with _PENDING_LOCK:
                    items = list(_PENDING_RUNS.items())
            except Exception:  # noqa: BLE001
                _log.warning("durable pending list merge failed", exc_info=True)

    out = []
    for approval_id, pending in items:
        req: LiveRunRequest = pending["req"]
        if scope_tenant is not None and req.tenant_id != scope_tenant:
            continue
        try:
            signers = list(_APPROVAL_SERVICE._approvals[UUID(approval_id)].signatures)  # noqa: SLF001
        except (KeyError, ValueError):
            signers = []
        out.append(
            {
                "approval_id": approval_id,
                "run_id": pending["run_id"],
                "agent_id": req.agent_id,
                "tenant_id": req.tenant_id,
                "action": req.action,
                "resource": req.resource,
                "payload": pending["scrubbed_payload"],
                "signatures": signers,
                "required_quorum": 2,
                "waiting_seconds": int(now - pending.get("created_monotonic", now)),
                "expires_in_seconds": max(
                    0, int(PENDING_APPROVAL_TTL_SECONDS - (now - pending.get("created_monotonic", now)))
                ),
            }
        )
    out.sort(key=lambda a: a["waiting_seconds"], reverse=True)
    return {"approvals": out, "tenant_id": scope_tenant}


class ApprovalRejectRequest(BaseModel):
    approver_id: Optional[str] = Field(default=None, min_length=1, max_length=100)
    reason: str = Field(default="", max_length=500)


@router.post(
    "/api/v1/live/approvals/{approval_id}/reject",
    response_model=LiveRunResponse,
    summary="Reject A Paused Run",
)
def reject_approval(approval_id: str, body: ApprovalRejectRequest, request: Request) -> LiveRunResponse:
    operator = current_operator(request)
    if operator is not None:
        if body.approver_id and body.approver_id.strip().casefold() != operator:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="You can only reject as yourself.")
        approver = operator
    elif body.approver_id:
        approver = body.approver_id.strip()
    else:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="approver_id is required.")
    return reject_pending(approval_id, approver, body.reason, tenant_id=current_tenant_id(request))


def reject_pending(
    approval_id: str,
    approver: str,
    reason: str = "",
    *,
    tenant_id: Optional[str] = None,
) -> LiveRunResponse:
    """One reviewer's rejection ends the request. Shared by the console and chat integrations."""
    expired = set(_purge_expired_pending())
    with _PENDING_LOCK:
        pending = _PENDING_RUNS.get(approval_id)
    if pending is None and approval_id not in expired:
        pending = _hydrate_pending_from_db(approval_id)
    if pending is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Pending approval run not found or expired.")
    # A reviewer may only act on their own tenant's approvals. Answer 404, not 403,
    # so approval ids from other tenants can't be confirmed to exist.
    if tenant_id is not None and pending["req"].tenant_id != tenant_id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Pending approval run not found or expired.")
    from app.approvals.durable import get_pending_store, hydrate_quorum_service

    durable = get_pending_store() if _shared_pending_plane() else None
    try:
        if durable is not None:
            row = durable.reject(pending["req"].tenant_id, approval_id, approver)
            hydrate_quorum_service(_APPROVAL_SERVICE, row)
        else:
            _APPROVAL_SERVICE.reject(UUID(approval_id), approver)
    except KeyError as exc:
        _drop_stale_pending(approval_id, durable)
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Pending approval run not found.") from exc
    except ValueError as exc:
        if str(exc).startswith("Approval is no longer pending"):
            _drop_stale_pending(approval_id, durable)
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
    with _PENDING_LOCK:
        _PENDING_RUNS.pop(approval_id, None)
    if durable is not None:
        try:
            durable.delete(pending["req"].tenant_id, approval_id)
        except Exception:  # noqa: BLE001
            _log.exception("failed to clear durable rejected approval %s", approval_id)

    reason = SensitiveDataScrubber.scrub_text(reason.strip()) or "No reason given."
    from app.audit import chain

    _chain(
        pending["req"].tenant_id,
        chain.APPROVAL_REJECTED,
        approval_id,
        {"run_id": pending["run_id"], "rejected_by": approver.strip().casefold(), "reason": reason[:500]},
    )
    req: LiveRunRequest = pending["req"]
    ctx: CorrelationContext = pending["ctx"]
    audit_sink: InMemoryAuditSink = pending["audit_sink"]
    _emit_audit_to_sink(
        audit_sink,
        ctx,
        req.action,
        AuditEventType.EXECUTION_DENIED,
        (("rejected_by", approver), ("reason", reason)),
        error_code="APPROVAL_REJECTED",
    )
    steps: List[StepTrace] = pending["steps"]
    steps[-1].status = "BLOCKED"
    steps[-1].output_summary = {"status": ApprovalQuorumStatus.REJECTED.value, "rejected_by": approver, "reason": reason}
    steps[-1].explanation = f"Rejected by {approver}: {reason} The nonce is burned, so this request can never run."
    resp = LiveRunResponse(
        run_id=pending["run_id"],
        trace_id=ctx.trace_id,
        timestamp_utc=datetime.now(timezone.utc).isoformat(),
        final_state=ExecutionState.FAILED.value,
        allowed=False,
        total_duration_ms=round((time.perf_counter() - pending["run_start"]) * 1000, 3),
        approval_id=approval_id,
        approval_status=ApprovalQuorumStatus.REJECTED.value,
        required_quorum=2,
        steps=steps,
        dag_stages=[],
        audit_events=[e.model_dump(mode="json") for e in audit_sink.list_events()],
        final_output={
            "status": "REJECTED_BY_APPROVER",
            "reason": reason,
            "rejected_by": approver,
            "scrubbed_payload": pending["scrubbed_payload"],
        },
    )
    # Rejections come from the dashboard runtime, which always records history.
    token = _CURRENT_RUNTIME.set(_DEFAULT_RUNTIME)
    try:
        _record_history(resp)
    finally:
        _CURRENT_RUNTIME.reset(token)
    return resp
