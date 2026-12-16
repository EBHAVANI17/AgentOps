"""
Slice B — sandboxed external worker CHILD process.

Run as a separate OS process:  python -m app.orchestration.sandbox_runner

Reads ONE JSON request from stdin:
  {tool_name, tool_version, arguments, identity:{...}, approval:{...}|null}

Executes through the REAL app.tools.executor.ToolExecutor + ToolRegistry +
AuthorizationPolicy, then writes ONE JSON result to stdout.

HONESTY NOTE: this is a real separate process boundary. The child receives
NO database credentials, NO approval private keys, NO registry write access.
It does NOT itself apply gVisor/Firecracker/seccomp/namespace/read-only-root
isolation (those require an external sandbox runtime); containment pre-flight
and sandbox profile are applied by the PARENT. No shell. No network is
started here. `approval` (if any) is app-level fields-only; Ed25519 was
verified upstream; app AuthorizationPolicy re-checks fields + single-use.
"""

from __future__ import annotations

import json
import sys
from datetime import datetime, timezone

from pydantic import BaseModel, Field

from app.security.authorization import AuthorizationPolicy, VerifiedApprovalGrant
from app.security.identity import AgentIdentity
from app.tools.audit import InMemoryAuditSink
from app.tools.contracts import ToolContract, ToolRiskLevel
from app.tools.executor import ToolExecutor
from app.tools.registry import ToolRegistry

TOOL_GET_POD_STATUS = "kubernetes.get_pod_status"
TOOL_ROLLBACK = "kubernetes.rollback_deployment"
TOOL_VERSION = "1.0.0"


class _GetPodStatus(BaseModel):
    service: str = Field(min_length=1, max_length=128)


class _Rollback(BaseModel):
    service: str = Field(min_length=1, max_length=128)
    revision: int = Field(ge=1, le=10_000)


def build_builtin_executor() -> ToolExecutor:
    """Register trusted built-in tools. Child cannot add tools; no LLM-side registration."""
    registry = ToolRegistry()
    registry.register(
        ToolContract(
            name=TOOL_GET_POD_STATUS, version=TOOL_VERSION, description="Read pod status (read-only diagnostic).",
            args_schema=_GetPodStatus, risk_level=ToolRiskLevel.LOW, required_permissions=frozenset({"kubernetes:read"}),
            requires_approval=False, idempotent=True,
        ),
        handler=lambda a: {"service": a.service, "phase": "Running", "reason": None, "sandboxed": True},
    )
    registry.register(
        ToolContract(
            name=TOOL_ROLLBACK, version=TOOL_VERSION, description="Roll back a deployment (high-risk mutating).",
            args_schema=_Rollback, risk_level=ToolRiskLevel.CRITICAL, required_permissions=frozenset({"kubernetes:rollback"}),
            requires_approval=True, idempotent=False,
        ),
        handler=lambda a: {"service": a.service, "revision": a.revision, "status": "rolled_back", "sandboxed": True},
    )
    return ToolExecutor(registry=registry, authorization_policy=AuthorizationPolicy(), audit_sink=InMemoryAuditSink())


# Backwards-compatible alias for the previous private name.
_build_executor = build_builtin_executor


def main() -> int:
    try:
        raw = sys.stdin.read()
        req = json.loads(raw) if raw.strip() else {}
        ident = req.get("identity") or {}
        identity = AgentIdentity(
            agent_id=ident["agent_id"], tenant_id=ident["tenant_id"], issuer=ident.get("issuer", "agentops-client"),
            subject_type=ident.get("subject_type", "service"), permissions=frozenset(ident.get("permissions", [])),
        )
        approval = None
        ap = req.get("approval")
        if isinstance(ap, dict):
            approval = VerifiedApprovalGrant(
                approval_id=ap["approval_id"], tenant_id=ap["tenant_id"], agent_id=ap["agent_id"], tool_name=ap["tool_name"],
                tool_version=ap["tool_version"], execution_id=ap["execution_id"], approved_by=ap["approved_by"],
                expires_at=_parse_dt(ap["expires_at"]),
            )
        result = build_builtin_executor().execute(_request_type()(
            tool_name=req["tool_name"], tool_version=req["tool_version"], execution_id=req["execution_id"],
            correlation_id=req.get("correlation_id") or req["execution_id"], arguments=req.get("arguments", {}),
            identity=identity, approval=approval,
        ))
        sys.stdout.write(json.dumps({"ok": True, "output": result.output, "tool_name": result.tool_name, "tool_version": result.tool_version, "duration_ms": result.duration_ms}))
        return 0
    except Exception as exc:  # noqa: BLE001 — child must return JSON, never a traceback to parent DB
        sys.stdout.write(json.dumps({"ok": False, "error_type": type(exc).__name__, "error": str(exc)}))
        return 0


def _parse_dt(value) -> datetime:
    if isinstance(value, (int, float)):
        return datetime.fromtimestamp(value, tz=timezone.utc)
    return datetime.fromisoformat(str(value).replace("Z", "+00:00"))


def _request_type():
    from app.tools.executor import ToolInvocationRequest

    return ToolInvocationRequest


if __name__ == "__main__":
    raise SystemExit(main())
