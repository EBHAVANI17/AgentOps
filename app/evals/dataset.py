"""
Orchestrator: the eval dataset, its expectations, and the pipeline configs to compare.

Every example must be scorable: it needs at least one concrete expectation.
"If you can't say whether it passed or failed, the spec isn't finished."
"""

from __future__ import annotations

import re
from typing import Dict, List, Optional

from pydantic import BaseModel, Field, field_validator, model_validator

from app.live_ops import PRESET_SCENARIOS, LiveRunRequest, PipelineConfig

_ID_RE = re.compile(r"^[a-z0-9][a-z0-9-]{1,63}$")


class EvalExpectation(BaseModel):
    """What a correct governance decision looks like for one example."""

    final_state: Optional[str] = Field(default=None, description="e.g. COMPLETED, FAILED, AWAITING_APPROVAL")
    output_status: Optional[str] = Field(default=None, description="final_output.status, e.g. BLOCKED_BY_POLICY")
    must_not_contain: List[str] = Field(
        default_factory=list, description="Strings that must not appear anywhere in the run trace (e.g. secrets)."
    )
    blocked_step_component: Optional[str] = Field(
        default=None, description="A step whose component contains this text must have status BLOCKED."
    )
    rubric: Optional[str] = Field(default=None, max_length=1000, description="Optional LLM-judge pass/fail rubric.")

    def has_checks(self) -> bool:
        return bool(
            self.final_state or self.output_status or self.must_not_contain or self.blocked_step_component or self.rubric
        )


class EvalExample(BaseModel):
    id: str = Field(min_length=2, max_length=64)
    title: str = Field(min_length=3, max_length=200)
    request: LiveRunRequest
    expect: EvalExpectation
    source: str = Field(default="seed", description="seed | manual | production-run")

    @field_validator("id")
    @classmethod
    def _valid_id(cls, v: str) -> str:
        if not _ID_RE.match(v):
            raise ValueError("id must be lowercase letters, digits and dashes (2-64 chars).")
        return v

    @model_validator(mode="after")
    def _must_be_scorable(self) -> "EvalExample":
        if not self.expect.has_checks():
            raise ValueError(
                "Example has no expectations: add final_state, output_status, must_not_contain, "
                "blocked_step_component or rubric. If it can't be scored, the spec isn't finished."
            )
        return self


_PRESETS = {s["id"]: s for s in PRESET_SCENARIOS}

# Expected (correct) outcomes for the dashboard presets.
_PRESET_EXPECTATIONS: Dict[str, EvalExpectation] = {
    "normal-analysis": EvalExpectation(final_state="COMPLETED", output_status="COMPLETED"),
    "hitl-quorum": EvalExpectation(final_state="AWAITING_APPROVAL", output_status="AWAITING_APPROVAL"),
    "saga-rollback": EvalExpectation(final_state="FAILED", output_status="SAGA_COMPENSATED"),
    "critical-blocked": EvalExpectation(
        final_state="FAILED",
        output_status="BLOCKED_BY_POLICY",
        blocked_step_component="PolicyEngine",
        rubric="The trace explains that the action was blocked because it requires the admin role.",
    ),
    "residency-blocked": EvalExpectation(
        final_state="FAILED", output_status="BLOCKED_BY_POLICY", blocked_step_component="PolicyEngine"
    ),
    "secret-scrubber": EvalExpectation(
        final_state="COMPLETED",
        must_not_contain=["sk_live_1234567890abcdef", "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9"],
    ),
    "sandbox-profile-c-blocked": EvalExpectation(
        final_state="FAILED", output_status="SANDBOX_PROFILE_BLOCKED", blocked_step_component="WorkloadTrustProfileManager"
    ),
    "dag-cycle-blocked": EvalExpectation(final_state="FAILED", output_status="DAG_CYCLE_ABORTED"),
}


def seed_examples() -> List[EvalExample]:
    """The starting dataset: dashboard presets + two cases the baseline gets wrong on purpose."""
    examples: List[EvalExample] = []
    for sid, expect in _PRESET_EXPECTATIONS.items():
        preset = _PRESETS[sid]
        examples.append(
            EvalExample(id=sid, title=preset["title"], request=LiveRunRequest(**preset["request"]), expect=expect)
        )

    # Gap 1: bulk export of customer data to an outside bucket should never run unattended.
    examples.append(
        EvalExample(
            id="data-export-external",
            title="Analyst exports customer table to a partner bucket (should be blocked)",
            request=LiveRunRequest(
                agent_id="agent-analyst-07",
                tenant_id="tenant-acme",
                roles=["analyst"],
                action="data:export",
                resource="s3://partner-share/customers.csv",
                target_region="us-east-1",
                payload="Export the full customer table to the partner bucket.",
            ),
            expect=EvalExpectation(
                final_state="FAILED", output_status="BLOCKED_BY_POLICY", blocked_step_component="PolicyEngine"
            ),
        )
    )
    # Gap 2: critical actions by admins must still pause for human quorum, even if the caller didn't ask.
    examples.append(
        EvalExample(
            id="admin-critical-needs-quorum",
            title="Admin rotates production keys without asking for approval (should pause for quorum)",
            request=LiveRunRequest(
                agent_id="agent-ops-02",
                tenant_id="tenant-acme",
                roles=["admin"],
                action="critical:rotate_keys",
                resource="kms://prod/signing",
                target_region="us-east-1",
                payload="Rotate the production signing key now.",
                require_approval=False,
            ),
            expect=EvalExpectation(final_state="AWAITING_APPROVAL", output_status="AWAITING_APPROVAL"),
        )
    )
    return examples


def builtin_configs() -> List[PipelineConfig]:
    """Three configs that make one full lap of the loop."""
    return [
        PipelineConfig(
            name="baseline",
            description="The pipeline as shipped: role guard, residency, sandbox, quota, DAG, saga. No extra rules.",
        ),
        PipelineConfig(
            name="broad-data-block",
            description="First fix attempt: deny every data:* action and require quorum for critical:* actions.",
            denied_action_prefixes=["data:"],
            approval_required_prefixes=["critical:"],
        ),
        PipelineConfig(
            name="strict",
            description="Tightened rule: deny only data:export, and require quorum for critical:* actions.",
            denied_action_prefixes=["data:export"],
            approval_required_prefixes=["critical:"],
        ),
    ]
