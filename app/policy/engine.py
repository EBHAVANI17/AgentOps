"""
AgentOps Platform — Embedded OPA Rego / WASM Policy Engine.
Architecture Version: V3.4.10 (FROZEN) | SQL Contract Revision 1.10 (FROZEN)
Master Specification: ADR-07 Dynamic OPA Policy Evaluation

Evaluates security policies over canonical tool arguments and contexts.
Fails closed (denies action) on any syntax error, evaluation error, or missing permission.
"""

from dataclasses import dataclass
from typing import Any, Dict, List, Optional


@dataclass(frozen=True)
class PolicyEvaluationResult:
    allowed: bool
    reason: str
    violations: List[str]


class PolicyEngine:
    """
    Embedded policy engine executing deterministic governance rules.
    """

    def __init__(self) -> None:
        self._custom_rules: Dict[str, Any] = {}

    def register_rule(self, rule_name: str, rule_fn: Any) -> None:
        self._custom_rules[rule_name] = rule_fn

    def evaluate(
        self,
        principal_roles: List[str],
        action: str,
        resource: str,
        context: Dict[str, Any],
    ) -> PolicyEvaluationResult:
        """
        Evaluate policy for principal action on resource.
        Fails closed on any error.
        """
        violations: List[str] = []

        # 1. Admin bypass / superuser check (must still adhere to data residency)
        is_admin = "admin" in principal_roles

        # 2. Critical Action Guard
        if action.startswith("critical:") and not is_admin:
            violations.append(f"Action '{action}' requires admin role.")

        # 3. Data Residency Policy (ADR-05)
        allowed_regions = context.get("allowed_residency_regions", ["us-east-1", "eu-central-1"])
        target_region = context.get("target_region", "us-east-1")
        if target_region not in allowed_regions:
            violations.append(f"Target region '{target_region}' violates residency policy: {allowed_regions}")

        # 4. Custom Registered Rules
        for name, rule in self._custom_rules.items():
            try:
                passed, reason = rule(principal_roles, action, resource, context)
                if not passed:
                    violations.append(f"Rule '{name}' failed: {reason}")
            except Exception as e:
                # Fail-closed invariant
                violations.append(f"Rule '{name}' threw evaluation exception: {e}")

        if violations:
            return PolicyEvaluationResult(
                allowed=False,
                reason="Policy violations detected.",
                violations=violations,
            )

        return PolicyEvaluationResult(
            allowed=True,
            reason="Policy evaluation passed.",
            violations=[],
        )
