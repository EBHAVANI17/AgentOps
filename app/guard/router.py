"""
Guard API: the endpoint every client of AgentOps talks to.

An agent (through the Python SDK, a framework plug-in or the MCP gateway) asks before it
acts:  POST /api/v1/guard/check  {agent_id, action, resource, payload, risk}

AgentOps runs the governance pipeline (scrubber, policy, approval quorum, sandbox
profile, quota, model routing, audit) and answers allow, deny or pending. A pending
decision shows up in the dashboard's approval inbox; the agent polls
GET /api/v1/guard/decisions/{id} until two reviewers sign (allow) or one rejects (deny).
After running the action the agent reports the outcome with POST .../result, so the
audit trail covers what actually happened, not just what was allowed.

Clients that stop something on their own (the MCP gateway refusing a poisoned or changed
tool) record it with POST /api/v1/guard/blocked. That endpoint can only add denials, so it
cannot be used to make anything look allowed.

Server-side policy (cannot be weakened by the client):
  AGENTOPS_GUARD_DENY              comma list of action prefixes that are always denied
  AGENTOPS_GUARD_REQUIRE_APPROVAL  comma list of action prefixes that always need approval
                                   (default "critical:"); a client may ask for more, never less
  AGENTOPS_GUARD_ALLOWED_REGIONS   regions actions may run in (default us-east-1,eu-central-1)
  AGENTOPS_GUARD_ARG_RULES         JSON list of argument rules, e.g. "refunds over 500 need
                                   approval" (app/guard/arg_rules.py); tenants can set their own
  AGENTOPS_GUARD_PII_MODE          what to do with personal data found in a check: off, redact
                                   (default: allow and mask it in the audit log), approval or
                                   block (app/guard/pii.py); also _PII_KINDS, _PII_ALLOW_ACTIONS
  AGENTOPS_GUARD_INJECTION_MODE    prompt injection found in a check: off, flag (default: record
                                   only), approval or block (app/guard/injection.py); also
                                   _INJECTION_THRESHOLD, _INJECTION_ALLOW_ACTIONS, _INJECTION_SHADOW
  AGENTOPS_GUARD_DLP_MODE          data-loss protection: off (default), approval or block for
                                   data sent outside _DLP_ALLOWED_DOMAINS or over the daily
                                   _DLP_MAX_RECORDS_PER_DAY / _DLP_MAX_PERSONAL_DATA_PER_DAY
                                   (app/guard/dlp.py); also _DLP_ALLOW_ACTIONS, _DLP_SHADOW
Tenant and roles come from the API key (see app/guard/api_keys.py).
"""

from __future__ import annotations

import os
import time
import uuid
from datetime import datetime, timezone
from typing import Annotated, Any, Literal, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from pydantic import BaseModel, Field, field_validator

from app.agents.runtime import ExecutionState
from app import live_ops
from app.guard.api_keys import (
    ApiKey,
    all_keys_for_tenant,
    configured_keys,
    create_db_key,
    require_api_key,
    revoke_db_key,
    valid_name,
)
from app.guard.arg_rules import (
    ArgRuleError,
    args_from_request,
    check_args_size,
    evaluate,
    normalize_args,
)
from app.evals import grounding
from app.guard import dlp, grants, injection, pii, redteam, runs
from app.guard.policy_store import get_tenant_policy, upsert_tenant_policy
from app.guard.store import ALLOW, DENY, EXPIRED, PENDING, STORE, Decision, age_seconds
from app.integrations import slack
from app.notify import approvals as approval_notify
from app.observability.scrubber import SensitiveDataScrubber
from app.observability.telemetry import TELEMETRY
from app.security.operator_auth import current_operator_session, current_tenant_id

router = APIRouter(prefix="/api/v1/guard", tags=["Guard"])
console_router = APIRouter(
    prefix="/api/v1/guard/console",
    tags=["Guard"],
    dependencies=[Depends(live_ops._require_live_dashboard_enabled)],  # noqa: SLF001
)

_ACTION_RE = r"^[A-Za-z0-9][A-Za-z0-9_.:/\-*]{0,119}$"
_SOURCE_RE = r"^[a-z0-9][a-z0-9_.-]{0,31}$"
MAX_PAYLOAD = 2000
MAX_RESULT_TEXT = 4000


def _prefixes(name: str, default: str = "") -> list[str]:
    return [p.strip() for p in os.getenv(name, default).split(",") if p.strip()]


def guard_config(tenant_id: Optional[str] = None) -> live_ops.PipelineConfig:
    if tenant_id:
        policy = get_tenant_policy(tenant_id)
        return live_ops.PipelineConfig(
            name="guard",
            description=f"Guard policy for {tenant_id} ({policy.source}).",
            denied_action_prefixes=list(policy.deny_prefixes),
            approval_required_prefixes=list(policy.approval_required_prefixes),
        )
    return live_ops.PipelineConfig(
        name="guard",
        description="Server-side guard policy from AGENTOPS_GUARD_* settings.",
        denied_action_prefixes=_prefixes("AGENTOPS_GUARD_DENY"),
        approval_required_prefixes=_prefixes("AGENTOPS_GUARD_REQUIRE_APPROVAL", "critical:"),
    )


def allowed_regions(tenant_id: Optional[str] = None) -> list[str]:
    if tenant_id:
        return list(get_tenant_policy(tenant_id).allowed_regions)
    return _prefixes("AGENTOPS_GUARD_ALLOWED_REGIONS", "us-east-1,eu-central-1")


def _runtime(tenant_id: Optional[str] = None, *, plan_covered: bool = False) -> live_ops.PipelineRuntime:
    # Shares the dashboard's quota buckets, approval service and pending-run store, so
    # paused guard decisions appear in the same approval inbox and quotas are real.
    config = guard_config(tenant_id)
    if plan_covered:
        # Reviewers already approved this step as part of the run's plan.
        config = config.model_copy(update={"approval_required_prefixes": []})
    return live_ops.PipelineRuntime(
        config=config,
        quota_manager=live_ops._QUOTA_MANAGER,  # noqa: SLF001
        approval_service=live_ops._APPROVAL_SERVICE,  # noqa: SLF001
        pending_runs=live_ops._PENDING_RUNS,  # noqa: SLF001
        record_history=True,
    )


def _require_console_admin(request: Request) -> tuple[str, str]:
    """Returns (username, tenant_id). Requires a tenant-bound admin session."""
    session = current_operator_session(request)
    if session is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Sign in to manage keys and policy.",
        )
    if not session.tenant_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=(
                "Your account is not bound to a tenant. "
                "Use create_tenant_user.py or AGENTOPS_DASHBOARD_USER_TENANTS."
            ),
        )
    # Env users mapped to a tenant are issued role=admin; DB reviewers/viewers cannot mint keys.
    if session.role not in (None, "admin"):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Admin role required.")
    return session.username, session.tenant_id


class GuardCheckRequest(BaseModel):
    agent_id: str = Field(min_length=1, max_length=100, pattern=r"^[A-Za-z0-9][A-Za-z0-9_.:@\-]{0,99}$")
    action: str = Field(min_length=1, max_length=120, pattern=_ACTION_RE)
    resource: str = Field(default="", max_length=200)
    payload: str = Field(default="", max_length=MAX_PAYLOAD)
    risk: Literal["low", "normal", "high"] = "normal"
    target_region: Optional[str] = Field(default=None, min_length=1, max_length=64)
    estimated_tokens: int = Field(default=500, ge=1, le=500_000)
    source: str = Field(default="api", pattern=_SOURCE_RE)
    # Structured arguments for argument rules. Optional: without it, a payload that is a
    # JSON object is used. Never stored as-is; the scrubbed payload is the audit record.
    args: Optional[dict[str, Any]] = None
    # The agent run this step belongs to (POST /api/v1/guard/runs). Adds run limits, loop
    # detection, scope and plan checks.
    run_id: Optional[str] = Field(default=None, pattern=runs.RUN_ID_RE)
    # How many records (customers, rows, files) the action reads, exports or sends. Counts
    # toward the tenant's daily data limit (app/guard/dlp.py).
    records: Optional[int] = Field(default=None, ge=0, le=10_000_000)

    @field_validator("args")
    @classmethod
    def _args_size(cls, value: Optional[dict[str, Any]]) -> Optional[dict[str, Any]]:
        return normalize_args(value)


class LlmUsage(BaseModel):
    """What the LLM calls behind this action used. All optional."""

    model: str = Field(default="", max_length=100, pattern=r"^[A-Za-z0-9._:/@\-]*$")
    input_tokens: Optional[int] = Field(default=None, ge=0, le=1_000_000_000)
    output_tokens: Optional[int] = Field(default=None, ge=0, le=1_000_000_000)
    cost_usd: Optional[float] = Field(default=None, ge=0, le=1_000_000)


class GuardResultRequest(BaseModel):
    status: Literal["succeeded", "failed"]
    output: str = Field(default="", max_length=20_000)
    error: str = Field(default="", max_length=20_000)
    duration_ms: Optional[float] = Field(default=None, ge=0, le=86_400_000)
    usage: Optional[LlmUsage] = None


class GuardBlockedRequest(BaseModel):
    agent_id: str = Field(min_length=1, max_length=100, pattern=r"^[A-Za-z0-9][A-Za-z0-9_.:@\-]{0,99}$")
    action: str = Field(min_length=1, max_length=120, pattern=_ACTION_RE)
    resource: str = Field(default="", max_length=200)
    payload: str = Field(default="", max_length=MAX_PAYLOAD)
    reason: str = Field(min_length=1, max_length=500)
    blocked_by: str = Field(pattern=r"^[a-z0-9][a-z0-9_.-]{0,47}$")
    findings: list[str] = Field(default_factory=list, max_length=20)
    source: str = Field(default="api", pattern=_SOURCE_RE)


def _audit(policy: Any, text: str) -> str:
    """The copy of client text that is stored: secrets scrubbed, personal data masked."""
    return pii.audit_text(policy.pii, SensitiveDataScrubber.scrub_text(text or ""))


def _blocked_step(resp: live_ops.LiveRunResponse) -> Optional[live_ops.StepTrace]:
    return next((s for s in resp.steps if s.status in {"BLOCKED", "FAILED"}), None)


def _apply_run(decision: Decision, resp: live_ops.LiveRunResponse) -> None:
    """Copy a pipeline outcome onto the decision."""
    out = resp.final_output or {}
    decision.trace_id = resp.trace_id
    decision.approval_id = resp.approval_id or decision.approval_id
    decision.required_quorum = resp.required_quorum or decision.required_quorum
    decision.approvers = list(resp.approvals_collected or [])
    if resp.final_state == ExecutionState.COMPLETED.value:
        decision.status = ALLOW
        decision.reason = (
            f"Approved by {', '.join(decision.approvers)}." if decision.approvers else "Allowed by policy."
        )
    elif resp.final_state == ExecutionState.AWAITING_APPROVAL.value:
        decision.status = PENDING
        decision.reason = f"Waiting for {resp.required_quorum or 2} reviewers to approve in the AgentOps dashboard."
    else:
        decision.status = DENY
        step = _blocked_step(resp)
        decision.blocked_by = step.name if step else None
        decision.violations = [str(v) for v in out.get("violations", [])][:20]
        decision.rejected_by = out.get("rejected_by")
        reason = out.get("reason") or out.get("error") or (step.explanation if step else "")
        if decision.violations:
            reason = f"{reason} {'; '.join(decision.violations)}".strip()
        decision.reason = reason or "Blocked by AgentOps governance."
    if decision.status != PENDING:
        decision.decided_at = datetime.now(timezone.utc).isoformat()


def _on_run(resp: live_ops.LiveRunResponse) -> None:
    decision = STORE.get(resp.run_id)
    if decision is not None and decision.status == PENDING:
        _apply_run(decision, resp)
        STORE.save(decision)
        if decision.status != PENDING:
            TELEMETRY.record_resolution(decision)
            slack.notify_resolved(decision)
            approval_notify.notify_resolved(decision)


live_ops.add_run_listener(_on_run)


def _refresh(decision: Decision) -> Decision:
    """Mark a paused decision expired once its approval window has passed."""
    if decision.status != PENDING or not decision.approval_id:
        return decision
    live_ops._purge_expired_pending()  # noqa: SLF001
    if live_ops.pending_approval_exists(decision.approval_id):
        return decision
    # Not paused any more. If no listener result arrived, it timed out (allow a short grace
    # period for a signature that is being processed right now). Use wall-clock age so TTL
    # still works after a process restart with durable decisions.
    age = age_seconds(decision)
    if age >= live_ops.PENDING_APPROVAL_TTL_SECONDS:
        decision.status = EXPIRED
        decision.reason = "Nobody approved this in time. Ask again to restart the approval."
        decision.decided_at = datetime.now(timezone.utc).isoformat()
        STORE.save(decision)
        TELEMETRY.record_resolution(decision)
        slack.notify_resolved(decision)
        approval_notify.notify_resolved(decision)
    return decision


def _add(decision: Decision, run_id: Optional[str]) -> None:
    decision.run_id = run_id
    STORE.add(decision)
    if run_id:
        runs.record_decision(decision.tenant_id, run_id, decision.decision_id)


def _own(decision_id: str, key: ApiKey) -> Decision:
    decision = STORE.get(decision_id, tenant_id=key.tenant_id)
    if decision is None or decision.tenant_id != key.tenant_id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Decision not found.")
    return decision


@router.post("/check", summary="Ask AgentOps before an agent acts")
def check(body: GuardCheckRequest, request: Request, key: ApiKey = Depends(require_api_key)) -> dict[str, Any]:
    started_ns = time.time_ns()
    policy = get_tenant_policy(key.tenant_id)
    regions = list(policy.allowed_regions)
    payload = _audit(policy, body.payload)
    resource = body.resource.strip() or f"agent://{body.agent_id}"
    scrubbed_resource = _audit(policy, resource)[:200]
    # Personal data is looked for in the raw values, before anything is masked.
    pii_outcome = pii.check(
        policy.pii,
        body.action,
        [body.payload, body.resource, *pii.flatten(body.args)],
        config_error=policy.pii_error,
    )

    # Argument rules run on the raw arguments (amounts must not be scrubbed away) and
    # before anything else, so a deny never reaches the pipeline.
    checked_args = args_from_request(body.args, body.payload)
    run_outcome: Optional[runs.RunOutcome] = None
    if body.run_id:
        try:
            run_outcome = runs.evaluate(
                key.tenant_id,
                body.run_id,
                agent_id=body.agent_id,
                action=body.action,
                resource=scrubbed_resource,
                tokens=body.estimated_tokens,
                fp=runs.fingerprint(body.action, scrubbed_resource, grants.args_digest(checked_args), payload),
            )
        except runs.RunError as exc:
            raise HTTPException(status_code=exc.status_code, detail=exc.detail) from exc
        if run_outcome.deny:
            decision = Decision(
                decision_id=f"rn-{uuid.uuid4().hex}",
                tenant_id=key.tenant_id,
                key_label=key.label,
                agent_id=body.agent_id,
                source=body.source,
                action=body.action,
                resource=scrubbed_resource,
                payload=payload,
                redacted=payload != body.payload,
                status=DENY,
                reason=run_outcome.reason,
                trace_id=uuid.uuid4().hex,
                decided_at=datetime.now(timezone.utc).isoformat(),
                blocked_by="run",
                violations=[run_outcome.violation] if run_outcome.violation else [],
            )
            _add(decision, body.run_id)
            return {**decision.public(), "run": run_outcome.run}
    plan_covered = bool(run_outcome and run_outcome.plan_covered)
    outside_plan = bool(run_outcome and run_outcome.require_approval)
    rule_outcome = evaluate(
        policy.arg_rules,
        body.action,
        checked_args,
        config_error=policy.arg_rules_error,
    )
    # Prompt injection carried into the action (e.g. from a poisoned email or web page).
    injection_outcome = injection.check(
        policy.injection,
        body.action,
        [body.payload, body.resource, *pii.flatten(body.args)],
        config_error=policy.injection_error,
    )
    # What shadow rules and shadow PII / injection settings would have done. Recorded, never enforced.
    shadow_tags = [
        *rule_outcome.shadow_violations(),
        *pii_outcome.shadow_violations(),
        *injection_outcome.shadow_violations(),
    ]
    if rule_outcome.deny:
        decision = Decision(
            decision_id=f"ar-{uuid.uuid4().hex}",
            tenant_id=key.tenant_id,
            key_label=key.label,
            agent_id=body.agent_id,
            source=body.source,
            action=body.action,
            resource=scrubbed_resource,
            payload=payload,
            redacted=payload != body.payload,
            status=DENY,
            reason=rule_outcome.reason(),
            trace_id=uuid.uuid4().hex,
            decided_at=datetime.now(timezone.utc).isoformat(),
            blocked_by="arg_rule",
            violations=[*rule_outcome.violations(), *shadow_tags],
        )
        _add(decision, body.run_id)
        return decision.public()

    if pii_outcome.deny:
        decision = Decision(
            decision_id=f"pii-{uuid.uuid4().hex}",
            tenant_id=key.tenant_id,
            key_label=key.label,
            agent_id=body.agent_id,
            source=body.source,
            action=body.action,
            resource=scrubbed_resource,
            payload=payload,
            redacted=payload != body.payload,
            status=DENY,
            reason=pii_outcome.reason(),
            trace_id=uuid.uuid4().hex,
            decided_at=datetime.now(timezone.utc).isoformat(),
            blocked_by="pii",
            violations=[*pii_outcome.violations(), *shadow_tags],
        )
        _add(decision, body.run_id)
        return decision.public()

    if injection_outcome.deny:
        decision = Decision(
            decision_id=f"inj-{uuid.uuid4().hex}",
            tenant_id=key.tenant_id,
            key_label=key.label,
            agent_id=body.agent_id,
            source=body.source,
            action=body.action,
            resource=scrubbed_resource,
            payload=payload,
            redacted=payload != body.payload,
            status=DENY,
            reason=injection_outcome.reason(),
            trace_id=uuid.uuid4().hex,
            decided_at=datetime.now(timezone.utc).isoformat(),
            blocked_by="injection",
            violations=[*injection_outcome.violations(), *pii_outcome.violations(), *shadow_tags],
        )
        _add(decision, body.run_id)
        return decision.public()

    # Data-loss protection: where the data goes, and how much this key has moved today.
    personal_items = dlp.personal_data_count(pii_outcome.found)
    if not personal_items and policy.pii.mode == "off" and policy.dlp.max_personal_data_per_day is not None:
        personal_items = dlp.scan_count([body.payload, body.resource, *pii.flatten(body.args)])
    dlp_outcome = dlp.check(
        policy.dlp,
        tenant_id=key.tenant_id,
        key_label=key.label,
        action=body.action,
        resource=resource,
        args=checked_args,
        records=body.records,
        personal_data=personal_items,
        config_error=policy.dlp_error,
    )
    shadow_tags.extend(dlp_outcome.shadow_violations())
    if dlp_outcome.deny:
        decision = Decision(
            decision_id=f"dlp-{uuid.uuid4().hex}",
            tenant_id=key.tenant_id,
            key_label=key.label,
            agent_id=body.agent_id,
            source=body.source,
            action=body.action,
            resource=scrubbed_resource,
            payload=payload,
            redacted=payload != body.payload,
            status=DENY,
            reason=dlp_outcome.reason(),
            trace_id=uuid.uuid4().hex,
            decided_at=datetime.now(timezone.utc).isoformat(),
            blocked_by="dlp",
            violations=[*dlp_outcome.violations(), *pii_outcome.violations(), *shadow_tags],
        )
        _add(decision, body.run_id)
        out = decision.public()
        out["dlp"] = dlp_outcome.public()
        return out

    dm_advice = None
    try:
        from app.decision_models.guard_hook import advise_guard_check

        dm_advice = advise_guard_check(
            action=body.action,
            resource=scrubbed_resource,
            payload=payload,
            risk=body.risk,
            tenant_id=key.tenant_id,
        )
    except Exception:  # noqa: BLE001 — never fail the guard path
        dm_advice = None

    if dm_advice is not None and dm_advice.force_deny:
        now = datetime.now(timezone.utc).isoformat()
        decision = Decision(
            decision_id=f"dm-{uuid.uuid4().hex}",
            tenant_id=key.tenant_id,
            key_label=key.label,
            agent_id=body.agent_id,
            source=body.source,
            action=body.action,
            resource=scrubbed_resource,
            payload=payload,
            redacted=payload != body.payload,
            status=DENY,
            reason=dm_advice.reason or "Denied by decision model.",
            trace_id=uuid.uuid4().hex,
            decided_at=now,
            blocked_by="decision_model",
            violations=list(shadow_tags),
        )
        _add(decision, body.run_id)
        out = decision.public()
        out["decision_model"] = dm_advice.payload
        return out

    req = live_ops.LiveRunRequest(
        agent_id=body.agent_id,
        tenant_id=key.tenant_id,
        roles=list(key.roles),
        action=body.action,
        resource=scrubbed_resource,
        target_region=body.target_region or (regions[0] if regions else "us-east-1"),
        allowed_regions=regions,
        payload=payload,
        estimated_tokens=body.estimated_tokens,
        # An approved plan stands in for the per-action approval that risk asks for; rules,
        # personal data, injection and decision models still ask for their own.
        require_approval=(body.risk == "high" and not plan_covered)
        or outside_plan
        or rule_outcome.require_approval
        or pii_outcome.require_approval
        or injection_outcome.require_approval
        or dlp_outcome.require_approval
        or (dm_advice.force_approval if dm_advice is not None else False),
    )
    resp = live_ops.run_pipeline(req, _runtime(key.tenant_id, plan_covered=plan_covered))
    decision = Decision(
        decision_id=resp.run_id,
        tenant_id=key.tenant_id,
        key_label=key.label,
        agent_id=body.agent_id,
        source=body.source,
        action=body.action,
        resource=req.resource,
        payload=payload,
        redacted=payload != body.payload,
        status=PENDING,
        reason="",
        trace_id=resp.trace_id,
        args_sha256=grants.args_digest(checked_args),
    )
    _apply_run(decision, resp)
    if rule_outcome.require_approval:
        decision.violations = [*decision.violations, *rule_outcome.violations()]
        if decision.status == PENDING:
            decision.reason = f"{decision.reason} {rule_outcome.reason()}".strip()
    if pii_outcome.found:
        # Recorded on every decision that carried personal data, so the audit log shows it.
        decision.violations = [*decision.violations, *pii_outcome.violations()]
        if pii_outcome.require_approval and decision.status == PENDING:
            decision.reason = f"{decision.reason} {pii_outcome.reason()}".strip()
    if injection_outcome.found:
        decision.violations = [*decision.violations, *injection_outcome.violations()]
        decision.reason = f"{decision.reason} {injection_outcome.reason()}".strip()
    if dlp_outcome.tags:
        decision.violations = [*decision.violations, *dlp_outcome.violations()]
        decision.reason = f"{decision.reason} {dlp_outcome.reason()}".strip()
    if shadow_tags:
        decision.violations = [*decision.violations, *shadow_tags]
    if run_outcome is not None:
        if plan_covered and decision.status == ALLOW and not decision.approvers:
            decision.approvers = list(run_outcome.plan_approvers)
            decision.reason = (
                f"Step {run_outcome.plan_step + 1} of the approved plan for run '{run_outcome.run_id}' "
                f"(approved by {', '.join(run_outcome.plan_approvers)})."
            )
        if outside_plan:
            decision.violations = [*decision.violations, "run:outside_plan"]
            if decision.status == PENDING:
                decision.reason = f"{decision.reason} {run_outcome.approval_reason}".strip()
    _add(decision, body.run_id)
    TELEMETRY.record_check(decision, resp, started_ns=started_ns, headers=request.headers)
    if decision.status == PENDING:
        slack.notify_pending(decision)
        approval_notify.notify_pending(decision)
    out = decision.public()
    if dlp_outcome.public():
        out["dlp"] = dlp_outcome.public()
    if run_outcome is not None:
        out["run"] = run_outcome.run
    if dm_advice is not None:
        out["decision_model"] = dm_advice.payload
        if dm_advice.reason and decision.status == PENDING and "Waiting" in (decision.reason or ""):
            out["reason"] = f"{decision.reason} ({dm_advice.reason})"
    return out


@router.post("/blocked", summary="Record an action a client blocked on its own (audit only)")
def record_blocked(
    body: GuardBlockedRequest, request: Request, key: ApiKey = Depends(require_api_key)
) -> dict[str, Any]:
    policy = get_tenant_policy(key.tenant_id)
    payload = _audit(policy, body.payload)
    now = datetime.now(timezone.utc).isoformat()
    decision = Decision(
        decision_id=f"blk-{uuid.uuid4().hex}",
        tenant_id=key.tenant_id,
        key_label=key.label,
        agent_id=body.agent_id,
        source=body.source,
        action=body.action,
        resource=_audit(policy, body.resource.strip() or f"agent://{body.agent_id}")[:200],
        payload=payload,
        redacted=payload != body.payload,
        status=DENY,
        reason=_audit(policy, body.reason)[:500],
        trace_id=uuid.uuid4().hex,
        decided_at=now,
        blocked_by=body.blocked_by,
        violations=[str(f)[:80] for f in body.findings],
    )
    STORE.add(decision)
    TELEMETRY.record_blocked(decision, headers=request.headers)
    return decision.public()


@router.get("/decisions/{decision_id}", summary="Current state of a decision")
def get_decision(decision_id: str, key: ApiKey = Depends(require_api_key)) -> dict[str, Any]:
    return _refresh(_own(decision_id, key)).public()


@router.get("/decisions", summary="Recent decisions for this API key's tenant")
def list_decisions(
    limit: int = Query(default=50, ge=1, le=500), key: ApiKey = Depends(require_api_key)
) -> dict[str, Any]:
    return {"decisions": [_refresh(d).public() for d in STORE.recent(key.tenant_id, limit)]}


def _clip(text: str, limit: int = MAX_RESULT_TEXT, policy: Any = None) -> str:
    text = _audit(policy, text) if policy is not None else SensitiveDataScrubber.scrub_text(text or "")
    return text if len(text) <= limit else text[:limit] + "...[truncated]"


@router.post("/decisions/{decision_id}/result", summary="Report what happened after an allowed action")
def report_result(
    decision_id: str, body: GuardResultRequest, key: ApiKey = Depends(require_api_key)
) -> dict[str, Any]:
    decision = _refresh(_own(decision_id, key))
    if decision.status != ALLOW:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Only allowed actions can report a result (this decision is '{decision.status}').",
        )
    policy = get_tenant_policy(key.tenant_id)
    result = {
        "status": body.status,
        "output": _clip(body.output, policy=policy),
        "error": _clip(body.error, 2000, policy=policy),
        "duration_ms": body.duration_ms,
        "reported_at": datetime.now(timezone.utc).isoformat(),
    }
    if body.usage is not None:
        result["usage"] = body.usage.model_dump(exclude_none=True)
    decision, stored = STORE.set_result_once(decision_id, result, tenant_id=key.tenant_id)
    if not stored:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="A result was already reported.")
    TELEMETRY.record_result(decision, result)
    return decision.public()


class GrantRequest(BaseModel):
    audience: str = Field(min_length=1, max_length=128, pattern=grants.AUDIENCE_PATTERN)
    ttl_seconds: int = Field(default=grants.DEFAULT_TTL, ge=grants.MIN_TTL, le=grants.MAX_TTL)


@router.post("/decisions/{decision_id}/grant", summary="Get a short-lived signed grant for an allowed action")
def issue_grant(decision_id: str, body: GrantRequest, key: ApiKey = Depends(require_api_key)) -> dict[str, Any]:
    """The receiving service checks the grant (signature, audience, action, arguments) and redeems it.

    Several grants may be issued for one decision (retries), but only one can be redeemed.
    """
    decision = _refresh(_own(decision_id, key))
    if decision.status != ALLOW:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Only allowed actions get a grant (this decision is '{decision.status}').",
        )
    decided = decision.decided_at or decision.created_at
    try:
        age = (datetime.now(timezone.utc) - datetime.fromisoformat(decided.replace("Z", "+00:00"))).total_seconds()
    except (AttributeError, ValueError):
        age = float("inf")
    if age > grants.max_decision_age():
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This decision is too old for a grant. Ask the guard again.",
        )
    issued, used = grants.GRANTS.stats(key.tenant_id, decision.decision_id)
    if used:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="This decision was already used.")
    if issued >= grants.MAX_GRANTS_PER_DECISION:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many grants for this decision. Ask the guard again.",
        )
    try:
        token, claims = grants.issue(decision, body.audience, body.ttl_seconds)
    except grants.GrantError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.detail) from exc
    grants.GRANTS.add(
        grants.GrantRecord(
            jti=claims["jti"],
            tenant_id=decision.tenant_id,
            decision_id=decision.decision_id,
            agent_id=decision.agent_id,
            action=decision.action,
            audience=body.audience,
            args_sha256=claims.get("args"),
            issued_at=datetime.fromtimestamp(claims["iat"], timezone.utc),
            expires_at=datetime.fromtimestamp(claims["exp"], timezone.utc),
        )
    )
    return {
        "grant": token,
        "jti": claims["jti"],
        "audience": body.audience,
        "decision_id": decision.decision_id,
        "action": decision.action,
        "args_sha256": claims.get("args"),
        "expires_at": datetime.fromtimestamp(claims["exp"], timezone.utc).isoformat(),
    }


@router.post("/grounding", summary="Check that an answer is backed by its sources before it goes out")
def check_grounding(body: grounding.GroundingRequest, key: ApiKey = Depends(require_api_key)) -> dict[str, Any]:
    """Faithfulness, answer relevancy and context precision/recall for one answer. Nothing is stored."""
    started_ns = time.time_ns()
    out = grounding.evaluate(body)
    TELEMETRY.record_grounding(key.tenant_id, out, started_ns=started_ns)
    return out


_DraftPrefix = Annotated[str, Field(max_length=120)]


class ConsoleRedTeam(BaseModel):
    """Parts of a draft policy to test instead of the saved ones. Omitted parts stay as saved."""

    deny_prefixes: Optional[list[_DraftPrefix]] = Field(default=None, max_length=200)
    approval_required_prefixes: Optional[list[_DraftPrefix]] = Field(default=None, max_length=200)
    allowed_regions: Optional[list[str]] = Field(default=None, max_length=50)
    arg_rules: Optional[list[dict[str, Any]]] = None
    pii: Optional[dict[str, Any]] = None
    dlp: Optional[dict[str, Any]] = None
    injection: Optional[dict[str, Any]] = None


@console_router.post("/redteam", summary="Send a fixed set of attacks through this tenant's rules, without acting")
def console_redteam(request: Request, body: Optional[ConsoleRedTeam] = None) -> dict[str, Any]:
    """Nothing is saved, recorded or sent, so the read-only demo may use it too."""
    session = current_operator_session(request)
    tenant_id = session.tenant_id if session else current_tenant_id(request)
    draft = body.model_dump(exclude_none=True) if body else {}
    try:
        return redteam.run(tenant_id, draft)
    except (ArgRuleError, pii.PiiPolicyError, dlp.DlpPolicyError, injection.InjectionPolicyError) as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@console_router.post("/grounding/run", summary="Score a golden set of questions, answers and sources")
def console_grounding_run(body: grounding.GoldenSet) -> dict[str, Any]:
    """Uses only what is sent; nothing is read from or stored in any tenant's data."""
    return grounding.run_set(body)


@console_router.post("/grounding/export", summary="A golden set as a Ragas, DeepEval or Promptfoo dataset")
def console_grounding_export(body: grounding.GoldenSet, format: str = "ragas") -> dict[str, Any]:
    try:
        data = grounding.export(body, format)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return {"format": format, "data": data}


grants_router = APIRouter(tags=["Grants"])


class ConsumeGrantRequest(BaseModel):
    grant: str = Field(min_length=20, max_length=8000)
    audience: str = Field(min_length=1, max_length=128, pattern=grants.AUDIENCE_PATTERN)


@grants_router.post("/api/v1/grants/consume", summary="Redeem an action grant (single use)")
def consume_grant(body: ConsumeGrantRequest) -> dict[str, Any]:
    """Called by the service that receives the grant. Needs no API key: the grant is the credential.

    Verifies the grant like an offline check would, then marks it used. 409 if it, or another
    grant for the same decision, was already redeemed.
    """
    try:
        claims = grants.verify(body.grant, body.audience)
    except grants.GrantError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.detail) from exc
    outcome = grants.GRANTS.consume(str(claims.get("tid") or ""), str(claims["jti"]))
    if outcome == "ok":
        return {"consumed": True, "claims": claims}
    detail = {
        "used": "This grant was already used.",
        "decision_used": "This decision was already used with another grant.",
        "expired": "Grant expired.",
        "unknown": "Grant not recognised.",
    }[outcome]
    code = status.HTTP_401_UNAUTHORIZED if outcome in ("expired", "unknown") else status.HTTP_409_CONFLICT
    raise HTTPException(status_code=code, detail=detail)


@grants_router.get("/.well-known/jwks.json", summary="Public keys that sign action grants")
def grant_jwks() -> dict[str, Any]:
    return grants.jwks()


# ----------------------------------------------------------------------
# Tamper-evident audit log (app/audit/chain.py)
# ----------------------------------------------------------------------
class AuditVerifyRequest(BaseModel):
    # A checkpoint saved earlier from GET .../audit/checkpoint. With it, entries removed
    # from the end of the chain, or a rewritten chain, are caught too.
    checkpoint: Optional[dict[str, Any]] = None


def _audit_entries(tenant_id: str, after_seq: int, limit: int) -> dict[str, Any]:
    from app.audit import chain

    items = chain.entries(tenant_id, after_seq, limit)
    return {
        "tenant_id": tenant_id,
        "entries": [e.public() for e in items],
        "next_after_seq": items[-1].seq if len(items) == limit else None,
    }


@router.get("/audit/entries", summary="Hash-chained audit entries for this API key's tenant")
def audit_entries(
    after_seq: int = Query(default=0, ge=0),
    limit: int = Query(default=100, ge=1, le=1000),
    key: ApiKey = Depends(require_api_key),
) -> dict[str, Any]:
    return _audit_entries(key.tenant_id, after_seq, limit)


@router.get("/audit/checkpoint", summary="Signed head of the audit chain: store it outside AgentOps")
def audit_checkpoint(key: ApiKey = Depends(require_api_key)) -> dict[str, Any]:
    from app.audit import chain

    return chain.checkpoint(key.tenant_id)


@router.get("/audit/verify", summary="Check that no audit entry was edited, removed or reordered")
def audit_verify(key: ApiKey = Depends(require_api_key)) -> dict[str, Any]:
    from app.audit import chain

    return chain.verify(key.tenant_id)


@router.post("/audit/verify", summary="Check the audit chain against a saved checkpoint")
def audit_verify_checkpoint(body: AuditVerifyRequest, key: ApiKey = Depends(require_api_key)) -> dict[str, Any]:
    from app.audit import chain

    return chain.verify(key.tenant_id, body.checkpoint)


def _console_tenant(request: Request) -> str:
    tenant_id = current_tenant_id(request)
    if not tenant_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Sign in with an account bound to a tenant to see its audit log.",
        )
    return tenant_id


@console_router.get("/audit/entries", summary="Audit chain entries for the signed-in tenant")
def console_audit_entries(
    request: Request,
    after_seq: int = Query(default=0, ge=0),
    limit: int = Query(default=100, ge=1, le=1000),
) -> dict[str, Any]:
    return _audit_entries(_console_tenant(request), after_seq, limit)


@console_router.get("/audit/checkpoint", summary="Signed head of the signed-in tenant's audit chain")
def console_audit_checkpoint(request: Request) -> dict[str, Any]:
    from app.audit import chain

    return chain.checkpoint(_console_tenant(request))


@console_router.post("/audit/verify", summary="Verify the signed-in tenant's audit chain")
def console_audit_verify(body: AuditVerifyRequest, request: Request) -> dict[str, Any]:
    from app.audit import chain

    return chain.verify(_console_tenant(request), body.checkpoint)


# ----------------------------------------------------------------------
# Agent runs (app/guard/runs.py)
# ----------------------------------------------------------------------
_AGENT_RE = r"^[A-Za-z0-9][A-Za-z0-9_.:@\-]{0,99}$"


class RunLimits(BaseModel):
    max_steps: Optional[int] = Field(default=None, ge=1, le=100_000)
    max_tokens: Optional[int] = Field(default=None, ge=1, le=1_000_000_000)
    max_seconds: Optional[int] = Field(default=None, ge=1, le=30 * 86400)
    max_repeats: Optional[int] = Field(default=None, ge=1, le=1000)


class RunCreateRequest(BaseModel):
    agent_id: str = Field(min_length=1, max_length=100, pattern=_AGENT_RE)
    run_id: Optional[str] = Field(default=None, pattern=runs.RUN_ID_RE)
    parent_run_id: Optional[str] = Field(default=None, pattern=runs.RUN_ID_RE)
    goal: str = Field(default="", max_length=500)
    limits: RunLimits = Field(default_factory=RunLimits)
    allowed_actions: list[str] = Field(default_factory=list, max_length=runs.MAX_SCOPE)
    require_plan: bool = False


class PlanStepIn(BaseModel):
    action: str = Field(min_length=1, max_length=120)
    resource: str = Field(default="*", max_length=200)
    max_times: int = Field(default=1, ge=1, le=1000)
    note: str = Field(default="", max_length=200)


class RunPlanRequest(BaseModel):
    agent_id: str = Field(min_length=1, max_length=100, pattern=_AGENT_RE)
    steps: list[PlanStepIn] = Field(min_length=1, max_length=runs.MAX_PLAN_STEPS)


class RunFinishRequest(BaseModel):
    agent_id: str = Field(min_length=1, max_length=100, pattern=_AGENT_RE)
    status: Literal["completed", "failed"] = "completed"


class RunReviewRequest(BaseModel):
    approver_id: Optional[str] = Field(default=None, min_length=1, max_length=100)
    # For reviewers with a registered key (AGENTOPS_REVIEWER_KEYS): Ed25519 signature over
    # the plan's signing payload.
    signature: Optional[str] = Field(default=None, max_length=200)
    reason: str = Field(default="", max_length=500)


def _run_call(fn, *args, **kwargs):
    try:
        return fn(*args, **kwargs)
    except runs.RunError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.detail) from exc


@router.post("/runs", summary="Start an agent run (or a sub-agent run under a parent)")
def create_run(body: RunCreateRequest, key: ApiKey = Depends(require_api_key)) -> dict[str, Any]:
    run = _run_call(
        runs.create,
        key.tenant_id,
        body.agent_id,
        run_id=body.run_id,
        parent_run_id=body.parent_run_id,
        goal=body.goal,
        limits=body.limits.model_dump(),
        allowed_actions=body.allowed_actions,
        require_plan=body.require_plan,
    )
    return run.public()


@router.get("/runs/{run_id}", summary="A run, its budget left and the runs it delegated")
def get_run(run_id: str, key: ApiKey = Depends(require_api_key)) -> dict[str, Any]:
    return _run_call(runs.tree, key.tenant_id, run_id)


@router.post("/runs/{run_id}/plan", summary="Submit the run's plan for reviewers to approve once")
def submit_run_plan(run_id: str, body: RunPlanRequest, key: ApiKey = Depends(require_api_key)) -> dict[str, Any]:
    run = _run_call(
        runs.submit_plan, key.tenant_id, run_id, body.agent_id, [s.model_dump() for s in body.steps]
    )
    return run.public()


@router.post("/runs/{run_id}/finish", summary="Mark the run completed or failed")
def finish_run(run_id: str, body: RunFinishRequest, key: ApiKey = Depends(require_api_key)) -> dict[str, Any]:
    return _run_call(runs.finish, key.tenant_id, run_id, body.agent_id, body.status).public()


def _run_tenant(request: Request, tenant_id: Optional[str]) -> str:
    """Signed in: the operator's tenant. Sign-in off (local only): ?tenant_id= is required."""
    session_tenant = current_tenant_id(request)
    if session_tenant:
        if tenant_id and tenant_id != session_tenant:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Run not found.")
        return session_tenant
    if current_operator_session(request) is not None:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Your account is not bound to a tenant.")
    if not tenant_id:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="tenant_id is required.")
    return tenant_id


def _reviewer(request: Request, approver_id: Optional[str]) -> str:
    operator = live_ops.current_operator(request)
    if operator is not None:
        if approver_id and approver_id.strip().casefold() != operator:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="You can only review as yourself.")
        return operator
    if not approver_id:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="approver_id is required.")
    return approver_id.strip()


@console_router.get("/runs", summary="Recent agent runs for the signed-in tenant")
def console_runs(
    request: Request, tenant_id: Optional[str] = None, limit: int = Query(default=50, ge=1, le=200)
) -> dict[str, Any]:
    tenant = _run_tenant(request, tenant_id)
    return {"tenant_id": tenant, "runs": [r.public() for r in runs.recent(tenant, limit)]}


@console_router.get("/runs/{run_id}", summary="One run with the runs it delegated")
def console_run(run_id: str, request: Request, tenant_id: Optional[str] = None) -> dict[str, Any]:
    return _run_call(runs.tree, _run_tenant(request, tenant_id), run_id)


@console_router.get("/runs/{run_id}/plan/signing-payload", summary="Exact text a reviewer with a key signs")
def console_run_plan_payload(
    run_id: str, request: Request, tenant_id: Optional[str] = None, approver_id: Optional[str] = None
) -> dict[str, Any]:
    tenant = _run_tenant(request, tenant_id)
    return _run_call(runs.plan_signing_payload, tenant, run_id, _reviewer(request, approver_id))


@console_router.post("/runs/{run_id}/plan/approve", summary="Approve the run's plan (one reviewer's signature)")
def console_approve_plan(
    run_id: str, body: RunReviewRequest, request: Request, tenant_id: Optional[str] = None
) -> dict[str, Any]:
    tenant = _run_tenant(request, tenant_id)
    run = _run_call(
        runs.approve_plan, tenant, run_id, _reviewer(request, body.approver_id), signature=body.signature
    )
    return run.public()


@console_router.post("/runs/{run_id}/plan/reject", summary="Reject the run's plan")
def console_reject_plan(
    run_id: str, body: RunReviewRequest, request: Request, tenant_id: Optional[str] = None
) -> dict[str, Any]:
    tenant = _run_tenant(request, tenant_id)
    return _run_call(runs.reject_plan, tenant, run_id, _reviewer(request, body.approver_id), body.reason).public()


@console_router.post("/runs/{run_id}/stop", summary="Kill switch: stop a run and everything it delegated")
def console_stop_run(
    run_id: str, body: RunReviewRequest, request: Request, tenant_id: Optional[str] = None
) -> dict[str, Any]:
    tenant = _run_tenant(request, tenant_id)
    return _run_call(runs.stop, tenant, run_id, _reviewer(request, body.approver_id), body.reason).public()


# ----------------------------------------------------------------------
# Dashboard views (operator sign-in, like the rest of the console).
# ----------------------------------------------------------------------
@console_router.get("/activity", summary="Recent guard decisions (scoped to the signed-in tenant when set)")
def console_activity(
    request: Request, limit: int = Query(default=50, ge=1, le=500)
) -> dict[str, Any]:
    from app.security.operator_auth import current_tenant_id

    tenant_id = current_tenant_id(request)
    return {
        "tenant_id": tenant_id,
        "decisions": [_refresh(d).public() for d in STORE.recent(tenant_id, limit)],
    }


@console_router.get("/usage", summary="Monthly decision usage and soft plan limit for the signed-in tenant")
def console_usage(request: Request) -> dict[str, Any]:
    from app.security.operator_auth import current_tenant_id
    from app.usage.meter import default_monthly_limit, month_summary

    tenant_id = current_tenant_id(request)
    if not tenant_id:
        return {
            "tenant_id": None,
            "note": "Sign in with a tenant-scoped console user to see usage.",
            "monthly_limit_default": default_monthly_limit(),
        }
    return month_summary(tenant_id).public()


@console_router.get("/billing", summary="Plan, subscription, and usage for the signed-in tenant")
def console_billing(request: Request) -> dict[str, Any]:
    from app.billing.service import get_billing_summary

    _, tenant_id = _require_console_admin(request)
    try:
        return get_billing_summary(tenant_id)
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc)
        ) from exc


class ConsoleCheckoutRequest(BaseModel):
    plan_code: str = Field(min_length=1, max_length=64)
    success_url: str = Field(default="http://127.0.0.1:8010/", max_length=500)
    cancel_url: str = Field(default="http://127.0.0.1:8010/", max_length=500)


@console_router.post("/billing/checkout", summary="Start checkout or stub-upgrade to a plan")
def console_billing_checkout(body: ConsoleCheckoutRequest, request: Request) -> dict[str, Any]:
    from app.billing.service import start_checkout

    username, tenant_id = _require_console_admin(request)
    try:
        return start_checkout(
            tenant_id,
            body.plan_code,
            success_url=body.success_url,
            cancel_url=body.cancel_url,
            created_by=username,
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc)
        ) from exc


@console_router.get("/export", summary="Export tenant data (admin; no secrets)")
def console_export(
    request: Request, decision_limit: int = Query(default=500, ge=1, le=2000)
) -> dict[str, Any]:
    from app.security.tenant_data import export_tenant

    _, tenant_id = _require_console_admin(request)
    try:
        return export_tenant(tenant_id, decision_limit=decision_limit)
    except LookupError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc)
        ) from exc


@console_router.post("/tenant/delete", summary="Soft-delete tenant (revoke keys, status=deleted)")
def console_soft_delete(request: Request) -> dict[str, Any]:
    from app.security.tenant_data import soft_delete_tenant

    _, tenant_id = _require_console_admin(request)
    try:
        return soft_delete_tenant(tenant_id)
    except LookupError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


class ConsoleWipeRequest(BaseModel):
    confirm: str = Field(min_length=1, max_length=128)


@console_router.post("/tenant/wipe", summary="Hard-wipe tenant-scoped rows (confirm=tenant_id)")
def console_wipe(body: ConsoleWipeRequest, request: Request) -> dict[str, Any]:
    from app.security.tenant_data import wipe_tenant

    _, tenant_id = _require_console_admin(request)
    try:
        return wipe_tenant(tenant_id, confirm=body.confirm)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    except LookupError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


@console_router.get("/keys", summary="Configured API keys (labels only) and when each was last used")
def console_keys(request: Request) -> dict[str, Any]:
    tenant_id = current_tenant_id(request)
    recent = STORE.recent(tenant_id, 500)
    keys = all_keys_for_tenant(tenant_id) if tenant_id else configured_keys()
    out = []
    for key in keys:
        mine = [d for d in recent if d.key_label == key.label and d.tenant_id == key.tenant_id]
        out.append(
            {
                "label": key.label,
                "tenant_id": key.tenant_id,
                "roles": list(key.roles),
                "source": key.source,
                "last_used": mine[0].created_at if mine else None,
                "recent_decisions": len(mine),
                "sources": sorted({d.source for d in mine}),
            }
        )
    return {"tenant_id": tenant_id, "keys": out}


class ConsoleCreateKeyRequest(BaseModel):
    label: str = Field(min_length=1, max_length=64)
    roles: list[str] = Field(default_factory=lambda: ["agent"])


@console_router.post("/keys", summary="Create an agent API key for the signed-in tenant")
def console_create_key(body: ConsoleCreateKeyRequest, request: Request) -> dict[str, Any]:
    username, tenant_id = _require_console_admin(request)
    if not valid_name(body.label):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid label.")
    roles = tuple(r.strip() for r in body.roles if valid_name(r.strip())) or ("agent",)
    try:
        from app.security.tenancy import ensure_tenant

        ensure_tenant(tenant_id)
        plaintext, key = create_db_key(
            tenant_id=tenant_id, label=body.label, roles=roles, created_by=username
        )
    except HTTPException:
        raise
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
    return {
        "api_key": plaintext,
        "label": key.label,
        "tenant_id": key.tenant_id,
        "roles": list(key.roles),
        "source": "db",
        "note": "Store this key now; it is not shown again.",
    }


@console_router.post("/keys/{label}/revoke", summary="Revoke a DB API key for the signed-in tenant")
def console_revoke_key(label: str, request: Request) -> dict[str, Any]:
    _, tenant_id = _require_console_admin(request)
    if not revoke_db_key(tenant_id, label):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Key not found or already revoked.")
    return {"revoked": True, "label": label, "tenant_id": tenant_id}


@console_router.get("/policy", summary="Guard policy for the signed-in tenant")
def console_get_policy(request: Request) -> dict[str, Any]:
    session = current_operator_session(request)
    tenant_id = session.tenant_id if session else current_tenant_id(request)
    if not tenant_id:
        # Unscoped env operator: show global env defaults.
        from app.guard.policy_store import env_defaults

        d = env_defaults()
        return {
            "tenant_id": None,
            "source": "env",
            "deny_prefixes": list(d.deny_prefixes),
            "approval_required_prefixes": list(d.approval_required_prefixes),
            "allowed_regions": list(d.allowed_regions),
            "arg_rules": [r.to_dict() for r in d.arg_rules],
            "arg_rules_error": d.arg_rules_error,
            "pii": d.pii.to_dict(),
            "pii_error": d.pii_error,
            "pii_kinds": dict(pii.KIND_LABELS),
            "dlp": d.dlp.to_dict(),
            "dlp_error": d.dlp_error,
            "injection": d.injection.to_dict(),
            "injection_error": d.injection_error,
        }
    return _policy_out(tenant_id, get_tenant_policy(tenant_id))


def _policy_out(tenant_id: str, policy: Any) -> dict[str, Any]:
    return {
        "tenant_id": tenant_id,
        "source": policy.source,
        "deny_prefixes": list(policy.deny_prefixes),
        "approval_required_prefixes": list(policy.approval_required_prefixes),
        "allowed_regions": list(policy.allowed_regions),
        "arg_rules": [r.to_dict() for r in policy.arg_rules],
        "arg_rules_error": policy.arg_rules_error,
        "pii": policy.pii.to_dict(),
        "pii_error": policy.pii_error,
        "pii_kinds": dict(pii.KIND_LABELS),
        "dlp": policy.dlp.to_dict(),
        "dlp_error": policy.dlp_error,
        "injection": policy.injection.to_dict(),
        "injection_error": policy.injection_error,
    }


class ConsolePolicyUpdate(BaseModel):
    deny_prefixes: list[str] = Field(default_factory=list)
    approval_required_prefixes: list[str] = Field(default_factory=lambda: ["critical:"])
    allowed_regions: list[str] = Field(default_factory=lambda: ["us-east-1", "eu-central-1"])
    # Omit to keep the stored rules (older console pages do not send this field).
    arg_rules: Optional[list[dict[str, Any]]] = None
    # {"mode", "kinds", "allow_actions"}; omit to keep the stored PII policy.
    pii: Optional[dict[str, Any]] = None
    # Data-loss policy (app/guard/dlp.py); omit to keep the stored one.
    dlp: Optional[dict[str, Any]] = None
    # {"mode", "threshold", "allow_actions", "shadow"} (app/guard/injection.py); omit to keep the stored one.
    injection: Optional[dict[str, Any]] = None


class ConsolePiiTest(BaseModel):
    action: str = Field(min_length=1, max_length=120, pattern=_ACTION_RE)
    text: str = Field(default="", max_length=MAX_PAYLOAD)
    args: dict[str, Any] = Field(default_factory=dict)
    # PII policy to try; omit to test the tenant's saved one.
    pii: Optional[dict[str, Any]] = None

    @field_validator("args")
    @classmethod
    def _args_size(cls, value: dict[str, Any]) -> dict[str, Any]:
        return check_args_size(value) or {}


class ConsoleArgRuleTest(BaseModel):
    action: str = Field(min_length=1, max_length=120, pattern=_ACTION_RE)
    args: dict[str, Any] = Field(default_factory=dict)
    # Rules to try; omit to test the tenant's saved rules.
    arg_rules: Optional[list[dict[str, Any]]] = None

    @field_validator("args")
    @classmethod
    def _args_size(cls, value: dict[str, Any]) -> dict[str, Any]:
        return check_args_size(value) or {}


@console_router.get("/policy/packs", summary="Ready-made policies (banking, healthcare, EU AI Act)")
def console_policy_packs(request: Request) -> dict[str, Any]:
    from app.guard import policy_packs

    return {"packs": policy_packs.list_packs()}


@console_router.get("/setup", summary="Setup checklist (and, for admins, missing production settings)")
def console_setup(request: Request) -> dict[str, Any]:
    from app.guard import setup_check

    tenant_id = _console_tenant(request)
    session = current_operator_session(request)
    is_admin = session is not None and session.role in (None, "admin")
    return setup_check.report(request, tenant_id, is_admin=is_admin)


@console_router.get("/digest/preview", summary="This week's digest email for the signed-in tenant (admin)")
def console_digest_preview(request: Request) -> dict[str, Any]:
    from app.notify import digest
    from app.notify.email import email_configured

    _, tenant_id = _require_console_admin(request)
    out = digest.build(tenant_id)
    out["will_send"] = bool(out["recipients"]) and email_configured()
    return out


@console_router.get("/retention", summary="How long decision history is kept")
def console_retention(request: Request) -> dict[str, Any]:
    from app import retention

    _console_tenant(request)
    return retention.status()


@console_router.get("/audit/export", summary="The whole audit chain plus a fresh signed checkpoint, for /verify")
def console_audit_export(request: Request) -> Any:
    from fastapi.responses import JSONResponse

    from app.audit import chain

    tenant_id = _console_tenant(request)
    entries = [e.public() for e in chain.iter_entries(tenant_id)]
    for e in entries:
        e.pop("data", None)  # "body" is what the hash covers; "data" is a parsed copy
    body = {"tenant_id": tenant_id, "entries": entries, "checkpoint": chain.checkpoint(tenant_id)}
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d")
    return JSONResponse(body, headers={
        "Content-Disposition": f'attachment; filename="agentops-audit-{tenant_id}-{stamp}.json"',
        "Cache-Control": "no-store",
    })


@console_router.get("/agents/report", summary="Agent report card: what each agent tried and how often it was stopped")
def console_agent_report(request: Request, days: int = Query(default=7, ge=1, le=90)) -> dict[str, Any]:
    from app.guard import insights

    tenant_id = _console_tenant(request)
    recent = STORE.recent(tenant_id, insights.SCAN_LIMIT)
    window = insights.in_window(recent, days)
    return {
        "tenant_id": tenant_id,
        "days": days,
        "decisions": len(window),
        "capped": len(recent) >= insights.SCAN_LIMIT and len(window) == len(recent),
        "agents": insights.report_card(window, days),
    }


class ConsoleWhatIf(BaseModel):
    deny_prefixes: list[str] = Field(default_factory=list, max_length=200)
    approval_required_prefixes: list[str] = Field(default_factory=list, max_length=200)
    days: int = Field(default=7, ge=1, le=90)


@console_router.post("/policy/what-if", summary="Replay a draft policy's prefix rules over past decisions")
def console_policy_what_if(body: ConsoleWhatIf, request: Request) -> dict[str, Any]:
    """Nothing is saved. Shows what the draft would have blocked, held or let through."""
    from app.guard import insights

    _, tenant_id = _require_console_admin(request)
    policy = get_tenant_policy(tenant_id)
    recent = STORE.recent(tenant_id, insights.SCAN_LIMIT)
    window = insights.in_window(recent, body.days)
    clean = lambda items: [p.strip() for p in items if p and p.strip()][:200]  # noqa: E731
    result = insights.what_if(
        window,
        current_deny=list(policy.deny_prefixes),
        current_approval=list(policy.approval_required_prefixes),
        new_deny=clean(body.deny_prefixes),
        new_approval=clean(body.approval_required_prefixes),
    )
    return {
        "tenant_id": tenant_id,
        "days": body.days,
        "capped": len(recent) >= insights.SCAN_LIMIT and len(window) == len(recent),
        **result,
    }


@console_router.get("/evidence", summary="Compliance evidence pack for the signed-in tenant (admin)")
def console_evidence(request: Request, days: int = Query(default=30, ge=1, le=365)) -> dict[str, Any]:
    """What an auditor asks for, in one place: the policy in force, what was decided, who approved
    what, and the signed head of the tamper-evident audit log. Payloads are already scrubbed."""
    from collections import Counter
    from datetime import datetime, timedelta, timezone

    from app.audit import chain, signing
    from app.guard.store import _parse_iso

    username, tenant_id = _require_console_admin(request)
    since = datetime.now(timezone.utc) - timedelta(days=days)
    decisions = STORE.recent(tenant_id, 500)
    in_window = [d for d in decisions if (_parse_iso(d.created_at) or since) >= since]
    capped = len(decisions) >= 500 and len(in_window) == len(decisions)
    counts = Counter(d.status for d in in_window)

    def row(d: Any) -> dict[str, Any]:
        p = d.public()
        return {k: p.get(k) for k in ("decision_id", "created_at", "agent_id", "action", "resource", "status",
                                      "reason", "blocked_by", "violations", "approvers", "rejected_by",
                                      "required_quorum", "run_id")}

    # Everything that wasn't a plain allow: blocked, waiting, expired, or decided by people.
    interventions = [row(d) for d in in_window if d.status != "allow" or d.approvers or d.rejected_by]
    try:
        checkpoint = chain.checkpoint(tenant_id)
        verified = chain.verify(tenant_id)
        audit = {"checkpoint": checkpoint, "chain_ok": verified.get("ok"), "entries": verified.get("entries"),
                 "problem": verified.get("problem")}
    except Exception as exc:  # noqa: BLE001 — the pack still has value without the chain
        audit = {"checkpoint": None, "chain_ok": None, "error": f"Audit log unavailable: {type(exc).__name__}"}
    policy = get_tenant_policy(tenant_id)
    return {
        "tenant_id": tenant_id,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "generated_by": username,
        "period_days": days,
        "period_start": since.isoformat(),
        "signing_mode": signing.mode(),
        "policy": _policy_out(tenant_id, policy),
        "totals": {
            "decisions": len(in_window),
            "allowed": counts.get("allow", 0),
            "blocked": counts.get("deny", 0),
            "waiting": counts.get("pending", 0),
            "expired": counts.get("expired", 0),
            "approved_by_people": sum(1 for d in in_window if d.status == "allow" and d.approvers),
            "rejected_by_people": sum(1 for d in in_window if d.rejected_by),
        },
        "capped_at_500": capped,
        "interventions": interventions,
        "audit": audit,
    }


@console_router.put("/policy", summary="Update guard policy for the signed-in tenant")
def console_put_policy(body: ConsolePolicyUpdate, request: Request) -> dict[str, Any]:
    username, tenant_id = _require_console_admin(request)
    try:
        policy = upsert_tenant_policy(
            tenant_id,
            deny_prefixes=body.deny_prefixes,
            approval_required_prefixes=body.approval_required_prefixes,
            allowed_regions=body.allowed_regions,
            updated_by=username,
            arg_rules=body.arg_rules,
            pii=body.pii,
            dlp_policy=body.dlp,
            injection_policy=body.injection,
        )
    except (ArgRuleError, pii.PiiPolicyError, dlp.DlpPolicyError, injection.InjectionPolicyError) as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from exc
    return _policy_out(tenant_id, policy)


class ConsoleInjectionTest(BaseModel):
    text: str = Field(min_length=1, max_length=MAX_PAYLOAD)


@console_router.post("/policy/injection/test", summary="Score sample text for prompt injection")
def console_test_injection(body: ConsoleInjectionTest, request: Request) -> dict[str, Any]:
    """Dry run of the prompt-injection detector. Saves and records nothing."""
    _, tenant_id = _require_console_admin(request)
    saved = get_tenant_policy(tenant_id)
    policy, error = saved.injection, saved.injection_error
    finding = injection.detect(body.text)
    flagged = finding.flagged(policy.threshold)
    return {
        "score": finding.score,
        "threshold": policy.threshold,
        "flagged": flagged,
        "categories": {c: injection.CATEGORY_LABELS[c] for c in finding.categories},
        "decoded": finding.decoded,
        "mode": policy.mode,
        "policy_error": error,
        "would": (
            "none" if not flagged or policy.mode == "off"
            else {"flag": "record", "approval": "require approval", "block": "deny"}[policy.mode]
        ),
    }


@console_router.post("/policy/pii/test", summary="Try the PII policy against sample text")
def console_test_pii(body: ConsolePiiTest, request: Request) -> dict[str, Any]:
    """Dry run: what the guard would find and do. Saves and records nothing.

    The response holds only the masked text, never the personal data itself.
    """
    _, tenant_id = _require_console_admin(request)
    if body.pii is not None:
        try:
            policy, error = pii.parse_policy(body.pii), None
        except pii.PiiPolicyError as exc:
            raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from exc
    else:
        saved = get_tenant_policy(tenant_id)
        policy, error = saved.pii, saved.pii_error
    texts = [body.text, *pii.flatten(body.args)]
    outcome = pii.check(policy, body.action, texts, config_error=error)
    effect = {
        "none": "allow",
        "redact": "allow_and_mask",
        "require_approval": "require_approval",
        "deny": "deny",
    }[outcome.effect]
    if policy.mode == "off":
        effect = "off"
    return {
        "effect": effect,
        "shadow": outcome.shadow_violations(),
        "found": outcome.found,
        "reason": outcome.reason() if policy.mode != "off" else "PII checks are off.",
        "masked_text": pii.audit_text(policy, SensitiveDataScrubber.scrub_text(body.text)),
    }


@console_router.post("/policy/arg-rules/test", summary="Try argument rules against sample arguments")
def console_test_arg_rules(body: ConsoleArgRuleTest, request: Request) -> dict[str, Any]:
    """Dry run: says what the guard would do with these arguments. Saves and records nothing."""
    from app.guard.arg_rules import parse_rules

    _, tenant_id = _require_console_admin(request)
    if body.arg_rules is not None:
        try:
            rules, error = parse_rules(body.arg_rules), None
        except ArgRuleError as exc:
            raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from exc
    else:
        policy = get_tenant_policy(tenant_id)
        rules, error = policy.arg_rules, policy.arg_rules_error
    outcome = evaluate(rules, body.action, body.args, config_error=error)
    effect = "deny" if outcome.deny else "require_approval" if outcome.require_approval else "no_rule_matched"
    if effect == "no_rule_matched":
        reason = outcome.shadow_reason() or "No argument rule matched."
    else:
        reason = f"{outcome.reason()} {outcome.shadow_reason()}".strip()
    return {
        "effect": effect,
        "reason": reason,
        "matched": outcome.violations(),
        "shadow": outcome.shadow_violations(),
    }


@console_router.get("/shadow", summary="What shadow rules would have done")
def console_shadow_report(
    request: Request, days: int = Query(default=7, ge=1, le=90)
) -> dict[str, Any]:
    """Per shadow rule: how often it fired, and how many outcomes it would have changed.

    "Would change" counts decisions that were allowed but the rule would have denied or held.
    """
    from datetime import timedelta

    from app.guard.store import SHADOW_PREFIX, SHADOW_SCAN_LIMIT

    _, tenant_id = _require_console_admin(request)
    since = datetime.now(timezone.utc) - timedelta(days=days)
    try:
        total, decisions = STORE.shadow_window(tenant_id, since)
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc)) from exc
    rules: dict[str, dict[str, Any]] = {}
    for d in decisions:
        for tag in d.violations:
            if not tag.startswith(SHADOW_PREFIX):
                continue
            _, would, source = tag.split(":", 2)
            row = rules.setdefault(
                source,
                {
                    "rule": source,
                    "would": would,
                    "fired": 0,
                    "would_change": 0,
                    "actions": {},
                    "last_seen": d.created_at,
                    "examples": [],
                },
            )
            row["fired"] += 1
            if d.status == ALLOW or (would == "deny" and d.status == PENDING):
                row["would_change"] += 1
            row["actions"][d.action] = row["actions"].get(d.action, 0) + 1
            if len(row["examples"]) < 5:
                row["examples"].append(
                    {"decision_id": d.decision_id, "action": d.action, "status": d.status, "created_at": d.created_at}
                )
    out = sorted(rules.values(), key=lambda r: (-r["fired"], r["rule"]))
    for row in out:
        row["actions"] = dict(sorted(row["actions"].items(), key=lambda kv: -kv[1])[:10])
    return {
        "tenant_id": tenant_id,
        "days": days,
        "decisions": total,
        "shadowed_decisions": len(decisions),
        "truncated": len(decisions) >= SHADOW_SCAN_LIMIT,
        "rules": out,
    }


class ConsoleCreateInviteRequest(BaseModel):
    role: str = Field(default="reviewer", max_length=32)
    email: Optional[str] = Field(default=None, max_length=320)
    ttl_hours: int = Field(default=72, ge=1, le=24 * 30)


@console_router.get("/invites", summary="List invites for the signed-in tenant")
def console_list_invites(
    request: Request, include_closed: bool = Query(default=False)
) -> dict[str, Any]:
    _, tenant_id = _require_console_admin(request)
    from app.security.invites import list_invites

    return {"tenant_id": tenant_id, "invites": list_invites(tenant_id, include_closed=include_closed)}


@console_router.post("/invites", summary="Create a tenant invite (admin; token shown once)")
def console_create_invite(body: ConsoleCreateInviteRequest, request: Request) -> dict[str, Any]:
    username, tenant_id = _require_console_admin(request)
    from app.security.invites import create_invite, join_path

    try:
        inv = create_invite(
            tenant_id,
            role=body.role,
            email=body.email,
            created_by=username,
            ttl_hours=body.ttl_hours,
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc)
        ) from exc
    return {
        "invite_id": str(inv.invite_id),
        "tenant_id": inv.tenant_id,
        "role": inv.role,
        "email": inv.email,
        "expires_at": inv.expires_at.isoformat(),
        "token": inv.token,
        "join_path": join_path(inv.token),
        "note": "Store this token now; it is not shown again.",
    }


class ConsoleMemberRoleRequest(BaseModel):
    role: Literal["admin", "reviewer", "viewer"]


def _team_call(fn: Any, *args: Any) -> dict[str, Any]:
    try:
        return fn(*args)
    except LookupError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except PermissionError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc


@console_router.get("/members", summary="People in the signed-in tenant (admin)")
def console_members(request: Request) -> dict[str, Any]:
    username, tenant_id = _require_console_admin(request)
    from app.security import team

    return {"tenant_id": tenant_id, "you": username, "members": team.members(tenant_id)}


@console_router.post("/members/{username}/role", summary="Change a team member's role (admin)")
def console_member_role(username: str, body: ConsoleMemberRoleRequest, request: Request) -> dict[str, Any]:
    _, tenant_id = _require_console_admin(request)
    from app.security import team

    return _team_call(team.set_role, tenant_id, username, body.role, current_operator_session(request))


@console_router.post("/members/{username}/remove", summary="Remove a team member (admin)")
def console_member_remove(username: str, request: Request) -> dict[str, Any]:
    _, tenant_id = _require_console_admin(request)
    from app.security import team

    return _team_call(team.remove, tenant_id, username, current_operator_session(request))


@console_router.post("/invites/{invite_id}/revoke", summary="Revoke an open invite")
def console_revoke_invite(invite_id: str, request: Request) -> dict[str, Any]:
    _, tenant_id = _require_console_admin(request)
    from app.security.invites import revoke_invite

    if not revoke_invite(tenant_id, invite_id):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Invite not found or already closed.",
        )
    return {"revoked": True, "invite_id": invite_id, "tenant_id": tenant_id}

