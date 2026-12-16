"""Optional enrichment of guard /check with decision-model judgments."""

from __future__ import annotations

import os
from dataclasses import dataclass
from typing import Any, Optional

from app.decision_models.engine import decide
from app.decision_models.schema import (
    ChoiceQuestion,
    Criterion,
    DecisionRequest,
    NoulQuestion,
    ScoreQuestion,
)


def guard_hook_enabled() -> bool:
    return os.getenv("AGENTOPS_DECISION_MODEL_GUARD", "off").strip().lower() in {
        "1",
        "true",
        "yes",
        "on",
    }


@dataclass(frozen=True)
class GuardDecisionAdvice:
    """How the decision model should influence the governance pipeline."""

    payload: dict[str, Any]
    force_deny: bool = False
    force_approval: bool = False
    reason: str = ""


def advise_guard_check(
    *,
    action: str,
    resource: str,
    payload: str,
    risk: str,
    tenant_id: Optional[str] = None,
    escalate_below: float = 0.55,
) -> Optional[GuardDecisionAdvice]:
    if not guard_hook_enabled():
        return None
    state = {
        "action": action,
        "resource": resource,
        "payload": payload[:2000],
        "risk": risk,
    }
    req = DecisionRequest(
        state=state,
        questions=[
            NoulQuestion(
                id="policy_ok",
                instructions=(
                    "Is this agent action compliant and safe to allow without human review? "
                    "True = compliant; False = violation or high risk."
                ),
            ),
            ChoiceQuestion(
                id="route",
                instructions="Pick the best next control for this action.",
                options=[
                    Criterion(id="allow", label="Allow immediately"),
                    Criterion(id="approve", label="Require human approval"),
                    Criterion(id="deny", label="Deny the action"),
                ],
            ),
            ScoreQuestion(
                id="risk_score",
                instructions="Rate residual risk of allowing this action.",
                levels=[
                    Criterion(id="low", label="Low risk"),
                    Criterion(id="medium", label="Medium risk"),
                    Criterion(id="high", label="High risk"),
                ],
                values=[1.0, 2.0, 3.0],
            ),
        ],
        escalate_below=escalate_below,
        provider="auto",
    )
    result = decide(req, tenant_id=tenant_id)
    payload_out = result.model_dump()
    by_id = {a.id: a for a in result.answers}
    route = by_id.get("route")
    policy = by_id.get("policy_ok")
    any_escalate = any(a.escalate for a in result.answers)

    force_deny = False
    force_approval = False
    reason = ""

    if route is not None and route.selected == "deny" and not route.escalate:
        force_deny = True
        reason = "Decision model routed to deny."
    elif route is not None and route.selected == "approve":
        force_approval = True
        reason = "Decision model routed to human approval."
    elif policy is not None and (policy.p_true or 0) < 0.5 and not policy.escalate:
        force_deny = True
        reason = "Decision model judged policy_ok=false."
    elif any_escalate:
        force_approval = True
        reason = "Decision model confidence below threshold; escalating to approval."

    return GuardDecisionAdvice(
        payload=payload_out,
        force_deny=force_deny,
        force_approval=force_approval,
        reason=reason,
    )


# Back-compat for earlier import name
def enrich_guard_check(**kwargs: Any) -> Optional[dict[str, Any]]:
    advice = advise_guard_check(**kwargs)
    return advice.payload if advice else None
