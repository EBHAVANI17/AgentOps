
from datetime import datetime, timedelta, timezone

import pytest
from pydantic import BaseModel

from app.security.identity import AgentIdentity
from app.security.authorization import (
    AuthorizationDenied,
    AuthorizationPolicy,
    VerifiedApprovalGrant,
)
from app.tools.contracts import (
    ToolContract,
    ToolRiskLevel,
)


class DeploymentArgs(BaseModel):
    service_name: str


NOW = datetime(2026, 11, 16, 12, 0, tzinfo=timezone.utc)


def make_identity(
    permissions=frozenset({"deployment:read"}),
):
    return AgentIdentity(
        agent_id="incident-response-agent",
        tenant_id="tenant-acme",
        issuer="agentops-auth",
        subject_type="service",
        permissions=permissions,
    )


def make_contract(
    risk=ToolRiskLevel.LOW,
    requires_approval=False,
):
    return ToolContract(
        name="deployment.get_status",
        version="1.0.0",
        description="Retrieve deployment status for a service.",
        args_schema=DeploymentArgs,
        risk_level=risk,
        required_permissions=frozenset({"deployment:read"}),
        requires_approval=requires_approval,
    )


def make_approval(**overrides):
    data = {
        "approval_id": "approval-001",
        "tenant_id": "tenant-acme",
        "agent_id": "incident-response-agent",
        "tool_name": "deployment.get_status",
        "tool_version": "1.0.0",
        "execution_id": "exec-001",
        "approved_by": "security-operator",
        "expires_at": NOW + timedelta(minutes=5),
    }
    data.update(overrides)
    return VerifiedApprovalGrant(**data)


def test_authorized_agent_is_allowed():
    decision = AuthorizationPolicy().authorize(
        identity=make_identity(),
        contract=make_contract(),
        execution_id="exec-001",
        now=NOW,
    )
    assert decision.allowed is True
    assert decision.tenant_id == "tenant-acme"


def test_missing_permission_is_denied():
    identity = make_identity(
        permissions=frozenset({"incident:read"})
    )
    with pytest.raises(AuthorizationDenied):
        AuthorizationPolicy().authorize(
            identity, make_contract(), "exec-001", now=NOW
        )


def test_approval_is_required_for_sensitive_tool():
    with pytest.raises(AuthorizationDenied):
        AuthorizationPolicy().authorize(
            make_identity(),
            make_contract(
                risk=ToolRiskLevel.HIGH,
                requires_approval=True,
            ),
            "exec-001",
            now=NOW,
        )


def test_valid_approval_is_accepted():
    contract = make_contract(
        risk=ToolRiskLevel.HIGH,
        requires_approval=True,
    )
    decision = AuthorizationPolicy().authorize(
        make_identity(),
        contract,
        "exec-001",
        approval=make_approval(),
        now=NOW,
    )
    assert decision.allowed is True


def test_cross_tenant_approval_is_denied():
    with pytest.raises(AuthorizationDenied):
        AuthorizationPolicy().authorize(
            make_identity(),
            make_contract(
                risk=ToolRiskLevel.HIGH,
                requires_approval=True,
            ),
            "exec-001",
            approval=make_approval(tenant_id="tenant-other"),
            now=NOW,
        )


def test_approval_cannot_be_reused_for_another_execution():
    with pytest.raises(AuthorizationDenied):
        AuthorizationPolicy().authorize(
            make_identity(),
            make_contract(
                risk=ToolRiskLevel.HIGH,
                requires_approval=True,
            ),
            "exec-002",
            approval=make_approval(),
            now=NOW,
        )


def test_expired_approval_is_denied():
    with pytest.raises(AuthorizationDenied):
        AuthorizationPolicy().authorize(
            make_identity(),
            make_contract(
                risk=ToolRiskLevel.HIGH,
                requires_approval=True,
            ),
            "exec-001",
            approval=make_approval(
                expires_at=NOW - timedelta(seconds=1)
            ),
            now=NOW,
        )


def test_naive_approval_expiry_is_rejected():
    with pytest.raises(ValueError):
        make_approval(
            expires_at=datetime(2026, 11, 16, 12, 0)
        )


def test_blank_execution_id_is_denied():
    with pytest.raises(AuthorizationDenied):
        AuthorizationPolicy().authorize(
            make_identity(),
            make_contract(),
            " ",
            now=NOW,
        )


def test_approval_cannot_be_replayed_for_same_execution():
    policy = AuthorizationPolicy()
    identity = make_identity()
    contract = make_contract(
        risk=ToolRiskLevel.HIGH,
        requires_approval=True,
    )
    approval = make_approval()

    first = policy.authorize(
        identity,
        contract,
        "exec-001",
        approval=approval,
        now=NOW,
    )
    assert first.allowed is True

    with pytest.raises(AuthorizationDenied):
        policy.authorize(
            identity,
            contract,
            "exec-001",
            approval=approval,
            now=NOW,
        )


def test_failed_authorization_does_not_consume_approval():
    policy = AuthorizationPolicy()
    approval = make_approval()
    contract = make_contract(
        risk=ToolRiskLevel.HIGH,
        requires_approval=True,
    )

    unauthorized_identity = make_identity(
        permissions=frozenset({"incident:read"})
    )

    with pytest.raises(AuthorizationDenied):
        policy.authorize(
            unauthorized_identity,
            contract,
            "exec-001",
            approval=approval,
            now=NOW,
        )

    # A valid invocation can still use the unconsumed approval.
    decision = policy.authorize(
        make_identity(),
        contract,
        "exec-001",
        approval=approval,
        now=NOW,
    )
    assert decision.allowed is True
