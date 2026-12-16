"""Post-Approval Invariance inside app.ToolExecutor."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest
from pydantic import BaseModel

from app.agents.runtime import compute_params_hash
from app.security.authorization import AuthorizationDenied, AuthorizationPolicy, VerifiedApprovalGrant
from app.security.identity import AgentIdentity
from app.tools.audit import InMemoryAuditSink
from app.tools.contracts import ToolContract, ToolRiskLevel
from app.tools.executor import ToolExecutor, ToolInvocationRequest
from app.tools.registry import ToolRegistry

ARGS = {"service": "payment-api", "revision": 12}


class _A(BaseModel):
    service: str
    revision: int


def _exec():
    reg = ToolRegistry()
    reg.register(
        ToolContract(name="kubernetes.rollback_deployment", version="1.0.0", description="Roll back deployment.",
                     args_schema=_A, risk_level=ToolRiskLevel.CRITICAL, required_permissions=frozenset({"kubernetes:rollback"}),
                     requires_approval=True, idempotent=False),
        handler=lambda a: {"ok": True},
    )
    return ToolExecutor(registry=reg, authorization_policy=AuthorizationPolicy(), audit_sink=InMemoryAuditSink())


def _ident():
    return AgentIdentity(agent_id="worker-1", tenant_id="tenant-1", issuer="agentops-client", subject_type="service",
                         permissions=frozenset({"kubernetes:rollback"}))


def _grant(digest):
    return VerifiedApprovalGrant(approval_id="approval-1", tenant_id="tenant-1", agent_id="worker-1", tool_name="kubernetes.rollback_deployment",
                                 tool_version="1.0.0", execution_id="exec-1", approved_by="op",
                                 expires_at=datetime.now(timezone.utc) + timedelta(minutes=5), sanitized_params_hash=digest)


def test_matching_digest_passes():
    digest = compute_params_hash(ARGS)
    out = _exec().execute(ToolInvocationRequest(tool_name="kubernetes.rollback_deployment", tool_version="1.0.0",
                                                execution_id="exec-1", arguments=dict(ARGS), identity=_ident(), approval=_grant(digest)))
    assert out.output["ok"] is True


def test_post_approval_mutation_rejected():
    digest = compute_params_hash(ARGS)
    mutated = dict(ARGS, revision=999)
    with pytest.raises(AuthorizationDenied, match="SECURITY_PARAMETER_MUTATION_DETECTED"):
        _exec().execute(ToolInvocationRequest(tool_name="kubernetes.rollback_deployment", tool_version="1.0.0",
                                              execution_id="exec-1", arguments=mutated, identity=_ident(), approval=_grant(digest)))
