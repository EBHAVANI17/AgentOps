"""Argument rules: guard decisions that depend on an action's arguments.

Prefix rules (``AGENTOPS_GUARD_DENY`` / ``..._REQUIRE_APPROVAL``) look only at the action name.
Argument rules look inside the call, for example:

    {"name": "refund-over-500", "action": "payments:refund", "field": "amount",
     "op": "gt", "value": 500, "effect": "require_approval"}

    {"name": "no-prod-deletes", "action": "db:", "field": "env",
     "op": "eq", "value": "prod", "effect": "deny"}

Fields
  name        short id shown in decisions and the audit trail
  action      action prefix the rule applies to ("payments:refund", "db:", or "*" for all).
              A value containing "*" is matched as a glob ("payments:*:create").
  field       dotted path into the arguments ("amount", "customer.country", "items.0.qty")
  op          gt, gte, lt, lte (numbers); eq, ne; in, not_in (value is a list);
              contains (substring or list member); starts_with, ends_with (strings)
  value       what to compare with
  effect      "deny" or "require_approval" (deny wins when both match)
  on_missing  "match" (default) or "skip": what to do when the field is absent.
              "match" fails closed, so an agent cannot dodge a rule by leaving the field out.
  shadow      true to only record what the rule would do ("shadow:deny:arg_rule:<name>")
              without enforcing it; try a rule on real traffic before switching it on.
  reason      optional text shown to the agent and reviewers

A value that cannot be compared (text where a number is expected) counts as a match, for the
same reason. There is deliberately no regular-expression operator: rules are written by tenant
admins and run on a shared server, and a slow pattern would stall every tenant.

Rules only see what the client sends. With the MCP gateway and the framework plug-ins that is the
real tool call; with hand-written SDK calls it is whatever the code passes, so pair rules with
credentials that only the governed path holds (see README, "Known limitations").
"""

from __future__ import annotations

import fnmatch
import json
import logging
import math
import os
import re
from dataclasses import asdict, dataclass, field
from typing import Any, Optional

logger = logging.getLogger("agentops.guard.arg_rules")

MAX_RULES = 50
MAX_ARGS_JSON = 8000
MAX_DEPTH = 6
NUMERIC_OPS = frozenset({"gt", "gte", "lt", "lte"})
LIST_OPS = frozenset({"in", "not_in"})
STRING_OPS = frozenset({"starts_with", "ends_with"})
OPS = NUMERIC_OPS | LIST_OPS | STRING_OPS | frozenset({"eq", "ne", "contains"})
EFFECTS = ("deny", "require_approval")
_NAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.:\-]{0,63}$")
_ACTION_RE = re.compile(r"^(\*|[A-Za-z0-9*][A-Za-z0-9_.:/\-*]{0,119})$")
_FIELD_RE = re.compile(r"^[A-Za-z0-9_\-]{1,64}(\.[A-Za-z0-9_\-]{1,64}){0,5}$")
_MISSING = object()


class ArgRuleError(ValueError):
    """A rule set failed validation. The message says which rule and why."""


@dataclass(frozen=True)
class ArgRule:
    name: str
    action: str
    field: str
    op: str
    value: Any
    effect: str
    on_missing: str = "match"
    reason: str = ""
    # Shadow rules are evaluated and recorded ("shadow:deny:arg_rule:<name>") but never enforced.
    shadow: bool = False

    def applies_to(self, action: str) -> bool:
        if self.action in ("*", ""):
            return True
        if "*" in self.action:
            return fnmatch.fnmatchcase(action, self.action)
        return action.startswith(self.action)

    def to_dict(self) -> dict[str, Any]:
        data = asdict(self)
        if not data["reason"]:
            data.pop("reason")
        if not data["shadow"]:
            data.pop("shadow")
        return data


@dataclass
class ArgRuleOutcome:
    denied_by: list[ArgRule] = field(default_factory=list)
    approval_by: list[ArgRule] = field(default_factory=list)
    shadow_hits: list[ArgRule] = field(default_factory=list)
    error: Optional[str] = None  # rules could not be loaded: caller must fail closed

    @property
    def deny(self) -> bool:
        return bool(self.denied_by) or self.error is not None

    @property
    def require_approval(self) -> bool:
        return bool(self.approval_by)

    def reason(self) -> str:
        if self.error:
            return f"Argument rules could not be loaded, so the action is denied: {self.error}"
        hits = self.denied_by or self.approval_by
        parts = [(r.reason or f"{r.field} {r.op} {json.dumps(r.value)}").rstrip(". ") for r in hits]
        verb = "Denied" if self.denied_by else "Needs approval"
        names = ", ".join(r.name for r in hits)
        return f"{verb} by argument rule {names}: {'; '.join(parts)}."

    def violations(self) -> list[str]:
        if self.error:
            return ["arg_rule:config_error"]
        return [f"arg_rule:{r.name}" for r in (*self.denied_by, *self.approval_by)]

    def shadow_violations(self) -> list[str]:
        """What shadow rules would have done: shadow:deny:arg_rule:<name> / shadow:approval:..."""
        return [
            f"shadow:{'deny' if r.effect == 'deny' else 'approval'}:arg_rule:{r.name}"
            for r in self.shadow_hits
        ]

    def shadow_reason(self) -> str:
        parts = [
            f"{r.name} would {'deny' if r.effect == 'deny' else 'require approval'}"
            for r in self.shadow_hits
        ]
        return f"Shadow rule {'; '.join(parts)} (not enforced)." if parts else ""


# ---------------------------------------------------------------------------
# Validation
# ---------------------------------------------------------------------------
def _is_number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def _is_scalar(value: Any) -> bool:
    return value is None or isinstance(value, (str, bool)) or _is_number(value)


def parse_rule(raw: Any, index: int = 0) -> ArgRule:
    where = f"rule {index + 1}"
    if not isinstance(raw, dict):
        raise ArgRuleError(f"{where}: must be an object.")
    unknown = set(raw) - {"name", "action", "field", "op", "value", "effect", "on_missing", "reason", "shadow"}
    if unknown:
        raise ArgRuleError(f"{where}: unknown keys {sorted(unknown)}.")
    name = str(raw.get("name", "")).strip()
    if not _NAME_RE.match(name):
        raise ArgRuleError(f"{where}: name must be 1-64 letters, digits, '_', '.', ':' or '-'.")
    where = f"rule '{name}'"
    action = str(raw.get("action", "*")).strip() or "*"
    if not _ACTION_RE.match(action):
        raise ArgRuleError(f"{where}: action must be an action prefix, a glob, or '*'.")
    field_path = str(raw.get("field", "")).strip()
    if not _FIELD_RE.match(field_path):
        raise ArgRuleError(f"{where}: field must be a dotted path such as 'amount' or 'customer.country'.")
    op = str(raw.get("op", "")).strip()
    if op not in OPS:
        raise ArgRuleError(f"{where}: op must be one of {sorted(OPS)}.")
    if "value" not in raw:
        raise ArgRuleError(f"{where}: value is required.")
    value = raw["value"]
    if op in NUMERIC_OPS and not _is_number(value):
        raise ArgRuleError(f"{where}: '{op}' needs a number value.")
    if op in LIST_OPS:
        if not isinstance(value, list) or not value or len(value) > 100 or not all(_is_scalar(v) for v in value):
            raise ArgRuleError(f"{where}: '{op}' needs a list of 1-100 plain values.")
    elif op in STRING_OPS:
        if not isinstance(value, str) or not value:
            raise ArgRuleError(f"{where}: '{op}' needs a non-empty text value.")
    elif not _is_scalar(value):
        raise ArgRuleError(f"{where}: value must be text, a number, true/false or null.")
    if isinstance(value, str) and len(value) > 200:
        raise ArgRuleError(f"{where}: value is longer than 200 characters.")
    effect = str(raw.get("effect", "")).strip()
    if effect not in EFFECTS:
        raise ArgRuleError(f"{where}: effect must be 'deny' or 'require_approval'.")
    on_missing = str(raw.get("on_missing", "match")).strip()
    if on_missing not in ("match", "skip"):
        raise ArgRuleError(f"{where}: on_missing must be 'match' or 'skip'.")
    reason = str(raw.get("reason", "") or "").strip()
    if len(reason) > 300:
        raise ArgRuleError(f"{where}: reason is longer than 300 characters.")
    shadow = raw.get("shadow", False)
    if not isinstance(shadow, bool):
        raise ArgRuleError(f"{where}: shadow must be true or false.")
    return ArgRule(name, action, field_path, op, value, effect, on_missing, reason, shadow)


def parse_rules(raw: Any) -> tuple[ArgRule, ...]:
    """Validate a rule list (from JSON). Raises ArgRuleError with a readable message."""
    if raw is None:
        return ()
    if not isinstance(raw, list):
        raise ArgRuleError("Argument rules must be a JSON list.")
    if len(raw) > MAX_RULES:
        raise ArgRuleError(f"At most {MAX_RULES} argument rules are allowed.")
    rules = tuple(parse_rule(item, i) for i, item in enumerate(raw))
    names = [r.name for r in rules]
    dupes = sorted({n for n in names if names.count(n) > 1})
    if dupes:
        raise ArgRuleError(f"Rule names must be unique; repeated: {dupes}.")
    return rules


def env_rules() -> tuple[tuple[ArgRule, ...], Optional[str]]:
    """Rules from AGENTOPS_GUARD_ARG_RULES (JSON). Returns (rules, error)."""
    raw = os.getenv("AGENTOPS_GUARD_ARG_RULES", "").strip()
    if not raw:
        return (), None
    try:
        return parse_rules(json.loads(raw)), None
    except (ValueError, ArgRuleError) as exc:
        logger.error("AGENTOPS_GUARD_ARG_RULES is invalid; matching actions are denied: %s", exc)
        return (), f"AGENTOPS_GUARD_ARG_RULES is invalid ({exc})"


# ---------------------------------------------------------------------------
# Arguments
# ---------------------------------------------------------------------------
def _depth(value: Any, level: int = 0) -> int:
    if level > MAX_DEPTH:
        return level
    if isinstance(value, dict):
        return max((_depth(v, level + 1) for v in value.values()), default=level + 1)
    if isinstance(value, list):
        return max((_depth(v, level + 1) for v in value), default=level + 1)
    return level


def check_args_size(args: Optional[dict[str, Any]]) -> Optional[dict[str, Any]]:
    """Pydantic-side guard for the `args` request field."""
    if args is None:
        return None
    try:
        text = json.dumps(args, allow_nan=False)
    except (TypeError, ValueError) as exc:
        raise ValueError("args must be plain JSON") from exc
    if len(text) > MAX_ARGS_JSON:
        raise ValueError(f"args is larger than {MAX_ARGS_JSON} characters of JSON")
    if _depth(args) > MAX_DEPTH:
        raise ValueError(f"args is nested deeper than {MAX_DEPTH} levels")
    return args


def normalize_args(args: Optional[dict[str, Any]]) -> Optional[dict[str, Any]]:
    """Lenient form of check_args_size for /guard/check: too large or too deep -> None.

    Rejecting the request would break the agent's call; dropping the args instead makes
    every field count as missing, so on_missing="match" rules still apply (fail closed).
    """
    try:
        return check_args_size(args)
    except ValueError:
        return None


def args_from_request(args: Optional[dict[str, Any]], payload: str) -> Optional[dict[str, Any]]:
    """Structured args if sent; otherwise the payload, when it is a JSON object.

    The payload fallback lets rules work with clients that only send `payload` (older SDKs
    send a dict's JSON there). A truncated payload does not parse, so its fields count as
    missing and on_missing="match" rules still apply.
    """
    if isinstance(args, dict):
        return args
    text = (payload or "").strip()
    if text.startswith("{"):
        try:
            parsed = json.loads(text)
        except ValueError:
            return None
        if isinstance(parsed, dict) and _depth(parsed) <= MAX_DEPTH:
            return parsed
    return None


def _lookup(args: Optional[dict[str, Any]], path: str) -> Any:
    node: Any = args
    for part in path.split("."):
        if isinstance(node, dict):
            if part not in node:
                return _MISSING
            node = node[part]
        elif isinstance(node, list) and part.isdigit():
            idx = int(part)
            if idx >= len(node):
                return _MISSING
            node = node[idx]
        else:
            return _MISSING
    return node


def _as_number(value: Any) -> Optional[float]:
    if _is_number(value):
        return float(value)
    if isinstance(value, str):
        try:
            number = float(value.strip().replace(",", ""))
        except ValueError:
            return None
        return number if math.isfinite(number) else None
    return None


def _matches(rule: ArgRule, actual: Any) -> bool:
    """True when the rule's condition holds. Uncomparable values count as a match."""
    op, expected = rule.op, rule.value
    if op in NUMERIC_OPS:
        number = _as_number(actual)
        if number is None:
            return True
        return {
            "gt": number > expected,
            "gte": number >= expected,
            "lt": number < expected,
            "lte": number <= expected,
        }[op]
    if op == "eq":
        return _equal(actual, expected)
    if op == "ne":
        return not _equal(actual, expected)
    if op == "in":
        return any(_equal(actual, v) for v in expected)
    if op == "not_in":
        return not any(_equal(actual, v) for v in expected)
    if op == "contains":
        if isinstance(actual, str):
            return str(expected) in actual
        if isinstance(actual, list):
            return any(_equal(item, expected) for item in actual)
        return True
    if op in STRING_OPS:
        if not isinstance(actual, str):
            return True
        return actual.startswith(expected) if op == "starts_with" else actual.endswith(expected)
    return True  # unreachable with validated rules; fail closed anyway


def _equal(actual: Any, expected: Any) -> bool:
    if _is_number(expected) and not isinstance(actual, bool):
        number = _as_number(actual)
        return number is not None and number == float(expected)
    return actual == expected


def evaluate(
    rules: tuple[ArgRule, ...],
    action: str,
    args: Optional[dict[str, Any]],
    *,
    config_error: Optional[str] = None,
) -> ArgRuleOutcome:
    outcome = ArgRuleOutcome()
    if config_error:
        # The rules could not be read, so we cannot tell which apply: deny (fail closed).
        outcome.error = config_error
        return outcome
    for rule in (r for r in rules if r.applies_to(action)):
        actual = _lookup(args, rule.field)
        if actual is _MISSING:
            hit = rule.on_missing == "match"
        else:
            hit = _matches(rule, actual)
        if not hit:
            continue
        if rule.shadow:
            outcome.shadow_hits.append(rule)
        else:
            (outcome.denied_by if rule.effect == "deny" else outcome.approval_by).append(rule)
    return outcome
