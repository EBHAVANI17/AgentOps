"""
Personal-data (PII) detection for guard checks.

The guard looks for personal data in what an agent is about to send (payload, resource
and structured arguments) and, depending on the tenant's PII policy:

  off       does nothing (only the secret scrubber runs, as before)
  redact    allows the action and masks the personal data in the audit log (default)
  approval  also sends the action to the approval inbox
  block     denies the action

`allow_actions` lists action prefixes or globs that are expected to carry personal data
(a CRM update, say): those are never held or blocked for it, but the audit copy is still
masked.

`shadow: true` with approval or block only records what would have happened
("shadow:deny:pii:email"); the action is allowed and masked as in redact mode. Use it to see how
often a stricter setting would fire before switching it on.

Detectors are deliberately conservative: numbers are only reported when their checksum is
valid (card numbers: Luhn plus a known issuer prefix; Aadhaar: Verhoeff; IBAN: mod 97), and a
bare 10-digit Indian mobile number only counts next to a word such as "phone" or "mobile"
(a JSON key counts). They catch common formats, not every way a person can be identified:
names and addresses are not detected.
"""

from __future__ import annotations

import fnmatch
import json
import logging
import os
import re
from dataclasses import dataclass, field
from typing import Any, Callable, Iterable, Optional

logger = logging.getLogger("agentops.guard.pii")

MODES = ("off", "redact", "approval", "block")
DEFAULT_MODE = "redact"
MAX_ALLOW_ACTIONS = 50
MAX_SCAN_CHARS = 64_000

_PLURALS = {"email address": "email addresses"}
KIND_LABELS = {
    "email": "email address",
    "phone": "phone number",
    "card": "payment card number",
    "us_ssn": "US social security number",
    "in_aadhaar": "Aadhaar number",
    "in_pan": "PAN",
    "iban": "IBAN",
    "uk_nino": "UK national insurance number",
}
KINDS = tuple(KIND_LABELS)

_ACTION_RE = re.compile(r"^[A-Za-z0-9*][A-Za-z0-9_.:/\-*]{0,119}$")


class PiiPolicyError(ValueError):
    """The PII policy is malformed."""


# ----------------------------------------------------------------------
# Checksums
# ----------------------------------------------------------------------
def _luhn(digits: str) -> bool:
    total = 0
    for i, ch in enumerate(reversed(digits)):
        n = int(ch)
        if i % 2 == 1:
            n *= 2
            if n > 9:
                n -= 9
        total += n
    return total % 10 == 0


_VERHOEFF_D = (
    (0, 1, 2, 3, 4, 5, 6, 7, 8, 9),
    (1, 2, 3, 4, 0, 6, 7, 8, 9, 5),
    (2, 3, 4, 0, 1, 7, 8, 9, 5, 6),
    (3, 4, 0, 1, 2, 8, 9, 5, 6, 7),
    (4, 0, 1, 2, 3, 9, 5, 6, 7, 8),
    (5, 9, 8, 7, 6, 0, 4, 3, 2, 1),
    (6, 5, 9, 8, 7, 1, 0, 4, 3, 2),
    (7, 6, 5, 9, 8, 2, 1, 0, 4, 3),
    (8, 7, 6, 5, 9, 3, 2, 1, 0, 4),
    (9, 8, 7, 6, 5, 4, 3, 2, 1, 0),
)
_VERHOEFF_P = (
    (0, 1, 2, 3, 4, 5, 6, 7, 8, 9),
    (1, 5, 7, 6, 2, 8, 3, 0, 9, 4),
    (5, 8, 0, 3, 7, 9, 6, 1, 4, 2),
    (8, 9, 1, 6, 0, 4, 3, 5, 2, 7),
    (9, 4, 5, 3, 1, 2, 6, 8, 7, 0),
    (4, 2, 8, 6, 5, 7, 3, 9, 0, 1),
    (2, 7, 9, 3, 8, 0, 6, 4, 1, 5),
    (7, 0, 4, 6, 9, 1, 3, 2, 5, 8),
)


def _verhoeff(digits: str) -> bool:
    c = 0
    for i, ch in enumerate(reversed(digits)):
        c = _VERHOEFF_D[c][_VERHOEFF_P[i % 8][int(ch)]]
    return c == 0


def _iban_ok(raw: str) -> bool:
    iban = raw.replace(" ", "")
    if not 15 <= len(iban) <= 34:
        return False
    moved = iban[4:] + iban[:4]
    try:
        number = int("".join(str(int(ch, 36)) for ch in moved))
    except ValueError:
        return False
    return number % 97 == 1


def _digits(text: str) -> str:
    return re.sub(r"\D", "", text)


# ----------------------------------------------------------------------
# Detectors, run in this order. Each match is masked before the next detector runs, so
# one value is counted once (a card number is never also read as an Aadhaar number).
# ----------------------------------------------------------------------
_CARD_PREFIX = re.compile(r"^(?:4|5[1-5]|2[2-7]|3[0-9]|6|8[12])")
_PHONE_CONTEXT = re.compile(r"(?i)(phone|mobile|mob|tel|cell|whats\s*app|contact|call|sms)")


def _card_ok(m: re.Match[str], _text: str) -> bool:
    d = _digits(m.group(0))
    return 13 <= len(d) <= 19 and bool(_CARD_PREFIX.match(d)) and len(set(d)) > 1 and _luhn(d)


def _aadhaar_ok(m: re.Match[str], _text: str) -> bool:
    d = _digits(m.group(0))
    return len(d) == 12 and len(set(d)) > 1 and _verhoeff(d)


def _intl_phone_ok(m: re.Match[str], _text: str) -> bool:
    return 8 <= len(_digits(m.group(0))) <= 15


def _in_mobile_ok(m: re.Match[str], text: str) -> bool:
    if m.group("prefix"):
        return True
    return bool(_PHONE_CONTEXT.search(text[max(0, m.start() - 24) : m.start()]))


@dataclass(frozen=True)
class _Detector:
    kind: str
    pattern: re.Pattern[str]
    valid: Optional[Callable[[re.Match[str], str], bool]] = None


_DETECTORS: tuple[_Detector, ...] = (
    _Detector(
        "email",
        re.compile(
            r"(?<![\w.+-])[A-Za-z0-9][A-Za-z0-9._%+-]{0,63}@[A-Za-z0-9](?:[A-Za-z0-9-]{0,62}[A-Za-z0-9])?"
            r"(?:\.[A-Za-z0-9](?:[A-Za-z0-9-]{0,62}[A-Za-z0-9])?)*\.[A-Za-z]{2,24}(?![\w-])"
        ),
    ),
    _Detector("iban", re.compile(r"\b[A-Z]{2}\d{2}(?: ?[A-Z0-9]{4}){2,7}(?: ?[A-Z0-9]{1,4})?\b"), lambda m, _t: _iban_ok(m.group(0))),
    _Detector("card", re.compile(r"(?<![\d-])\d(?:[ -]?\d){12,18}(?![\d-])"), _card_ok),
    _Detector(
        "us_ssn",
        re.compile(r"(?<![\d-])(?!000|666|9\d\d)\d{3}-(?!00)\d{2}-(?!0000)\d{4}(?![\d-])"),
    ),
    _Detector(
        "in_aadhaar",
        re.compile(r"(?<![\d-])[2-9]\d{3}([ -]?)\d{4}\1\d{4}(?![\d-])"),
        _aadhaar_ok,
    ),
    _Detector("in_pan", re.compile(r"\b[A-Z]{3}[ABCFGHJLPT][A-Z]\d{4}[A-Z]\b")),
    _Detector(
        "uk_nino",
        re.compile(
            r"\b(?!BG|GB|KN|NK|NT|TN|ZZ)[A-CEGHJ-PR-TW-Z][A-CEGHJ-NPR-TW-Z]"
            r" ?\d{2} ?\d{2} ?\d{2} ?[A-D]\b"
        ),
    ),
    _Detector(
        "phone",
        re.compile(r"(?<![\w+])\+\d[\d ().-]{6,20}\d(?![\d])"),
        _intl_phone_ok,
    ),
    _Detector(
        "phone",
        re.compile(r"(?<![\w+])(?P<prefix>(?:91|0)[ -]?)?[6-9]\d{4}[ -]?\d{5}(?!\d)"),
        _in_mobile_ok,
    ),
    _Detector("phone", re.compile(r"(?<![\w-])\(?\d{3}\)?[ .-]\d{3}[ .-]\d{4}(?![\w-])")),
)


def _key(kind: str, value: str) -> str:
    """Normalized value, so the same number written two ways is one finding."""
    if kind == "email":
        return value.lower()
    if kind in ("iban", "in_pan", "uk_nino"):
        return value.replace(" ", "").upper()
    return _digits(value)


def _process(text: str, kinds: Optional[Iterable[str]] = None) -> tuple[dict[str, set[str]], str]:
    """Return (distinct values by kind, text with each finding replaced by [PII:<kind>])."""
    if not isinstance(text, str) or not text:
        return {}, text if isinstance(text, str) else ""
    wanted = set(kinds) if kinds else set(KINDS)
    found: dict[str, set[str]] = {}
    work = text[:MAX_SCAN_CHARS]
    tail = text[MAX_SCAN_CHARS:]
    for det in _DETECTORS:
        if det.kind not in wanted:
            continue
        pieces: list[str] = []
        last = 0
        for m in det.pattern.finditer(work):
            if det.valid is not None and not det.valid(m, work):
                continue
            found.setdefault(det.kind, set()).add(_key(det.kind, m.group(0)))
            pieces.append(work[last : m.start()])
            pieces.append(f"[PII:{det.kind}]")
            last = m.end()
        if pieces:
            pieces.append(work[last:])
            work = "".join(pieces)
    if tail:
        # Text past the scan limit is not inspected, so it is not kept in the audit copy.
        work += "[PII:unscanned]"
    return found, work


def scan(text: str, kinds: Optional[Iterable[str]] = None) -> dict[str, int]:
    """Number of distinct values found, by kind."""
    return {k: len(v) for k, v in _process(text, kinds)[0].items()}


def redact(text: str, kinds: Optional[Iterable[str]] = None) -> str:
    return _process(text, kinds)[1]


def flatten(value: Any, path: str = "", *, depth: int = 0) -> list[str]:
    """Strings to scan from structured arguments, as "key: value" so keys give context."""
    if depth > 8:
        return []
    if isinstance(value, dict):
        out: list[str] = []
        for k, v in value.items():
            out.extend(flatten(v, f"{path}.{k}" if path else str(k), depth=depth + 1))
        return out
    if isinstance(value, (list, tuple)):
        out = []
        for v in value:
            out.extend(flatten(v, path, depth=depth + 1))
        return out
    if isinstance(value, bool) or value is None:
        return []
    if isinstance(value, (str, int)):
        return [f"{path}: {value}" if path else str(value)]
    return []


# ----------------------------------------------------------------------
# Policy
# ----------------------------------------------------------------------
@dataclass(frozen=True)
class PiiPolicy:
    mode: str = DEFAULT_MODE
    kinds: tuple[str, ...] = ()  # empty: every kind
    allow_actions: tuple[str, ...] = ()
    # With approval/block: record what would happen ("shadow:deny:pii:<kind>"), don't enforce.
    shadow: bool = False

    @property
    def active_kinds(self) -> tuple[str, ...]:
        return self.kinds or KINDS

    def allows(self, action: str) -> bool:
        for pattern in self.allow_actions:
            if pattern == "*":
                return True
            if "*" in pattern:
                if fnmatch.fnmatchcase(action, pattern):
                    return True
            elif action.startswith(pattern):
                return True
        return False

    def to_dict(self) -> dict[str, Any]:
        return {
            "mode": self.mode,
            "kinds": list(self.kinds),
            "allow_actions": list(self.allow_actions),
            "shadow": self.shadow,
        }


def parse_policy(raw: Any) -> PiiPolicy:
    if raw is None:
        return PiiPolicy()
    if not isinstance(raw, dict):
        raise PiiPolicyError("the PII policy must be an object")
    unknown = set(raw) - {"mode", "kinds", "allow_actions", "shadow"}
    if unknown:
        raise PiiPolicyError(f"unknown PII policy field(s): {', '.join(sorted(unknown))}")
    mode = raw.get("mode", DEFAULT_MODE)
    if mode not in MODES:
        raise PiiPolicyError(f"PII mode must be one of {', '.join(MODES)}")
    kinds = raw.get("kinds") or []
    if not isinstance(kinds, list) or not all(isinstance(k, str) for k in kinds):
        raise PiiPolicyError("PII kinds must be a list of names")
    bad = [k for k in kinds if k not in KIND_LABELS]
    if bad:
        raise PiiPolicyError(
            f"unknown PII kind(s): {', '.join(bad)} (known: {', '.join(KINDS)})"
        )
    allow = raw.get("allow_actions") or []
    if not isinstance(allow, list) or not all(isinstance(a, str) for a in allow):
        raise PiiPolicyError("allow_actions must be a list of action prefixes")
    allow = [a.strip() for a in allow if a.strip()]
    if len(allow) > MAX_ALLOW_ACTIONS:
        raise PiiPolicyError(f"at most {MAX_ALLOW_ACTIONS} allow_actions")
    for a in allow:
        if not _ACTION_RE.match(a):
            raise PiiPolicyError(f"invalid action pattern in allow_actions: {a[:60]!r}")
    shadow = raw.get("shadow", False)
    if not isinstance(shadow, bool):
        raise PiiPolicyError("shadow must be true or false")
    return PiiPolicy(
        mode=mode,
        kinds=tuple(dict.fromkeys(kinds)),
        allow_actions=tuple(dict.fromkeys(allow)),
        shadow=shadow,
    )


def env_policy() -> tuple[PiiPolicy, Optional[str]]:
    """Global default from AGENTOPS_GUARD_PII_MODE / _PII_KINDS / _PII_ALLOW_ACTIONS."""

    def _list(name: str) -> list[str]:
        return [p.strip() for p in os.getenv(name, "").split(",") if p.strip()]

    raw = {
        "mode": (os.getenv("AGENTOPS_GUARD_PII_MODE", DEFAULT_MODE).strip().lower() or DEFAULT_MODE),
        "kinds": _list("AGENTOPS_GUARD_PII_KINDS"),
        "allow_actions": _list("AGENTOPS_GUARD_PII_ALLOW_ACTIONS"),
        "shadow": os.getenv("AGENTOPS_GUARD_PII_SHADOW", "").strip().lower() in ("1", "true", "on", "yes"),
    }
    try:
        return parse_policy(raw), None
    except PiiPolicyError as exc:
        logger.error("AGENTOPS_GUARD_PII_* is invalid; actions carrying personal data are denied: %s", exc)
        return PiiPolicy(mode="block"), f"PII settings are invalid ({exc})"


def db_policy(raw: Any) -> tuple[PiiPolicy, Optional[str]]:
    if isinstance(raw, str):
        try:
            raw = json.loads(raw)
        except ValueError:
            raw = "invalid"
    try:
        return parse_policy(raw), None
    except PiiPolicyError as exc:
        logger.error("stored PII policy is invalid; actions carrying personal data are denied: %s", exc)
        return PiiPolicy(mode="block"), f"stored PII policy is invalid ({exc})"


@dataclass
class PiiOutcome:
    found: dict[str, int] = field(default_factory=dict)
    effect: str = "none"  # none | redact | require_approval | deny
    allowed_action: bool = False
    config_error: Optional[str] = None
    # What a shadow policy would have done (deny | require_approval); not enforced.
    shadow_effect: Optional[str] = None

    @property
    def deny(self) -> bool:
        return self.effect == "deny"

    @property
    def require_approval(self) -> bool:
        return self.effect == "require_approval"

    def violations(self) -> list[str]:
        return [f"pii:{k}" for k in sorted(self.found)]

    def shadow_violations(self) -> list[str]:
        if not self.shadow_effect:
            return []
        would = "deny" if self.shadow_effect == "deny" else "approval"
        return [f"shadow:{would}:pii:{k}" for k in sorted(self.found)]

    def summary(self) -> str:
        return ", ".join(
            f"{n} {_plural(KIND_LABELS[k], n)}"
            for k, n in sorted(self.found.items())
        )

    def reason(self) -> str:
        if not self.found:
            return "No personal data found."
        found = f"Personal data found: {self.summary()}."
        if self.config_error:
            return f"{found} Denied because the {self.config_error}."
        if self.deny:
            return f"{found} This tenant blocks actions that carry personal data."
        if self.require_approval:
            return f"{found} Actions carrying personal data need approval."
        if self.allowed_action:
            return f"{found} This action may carry personal data; it is masked in the audit log."
        if self.shadow_effect:
            would = "block it" if self.shadow_effect == "deny" else "send it to approval"
            return f"{found} Shadow mode: the PII setting would {would} (not enforced); masked in the audit log."
        return f"{found} It is masked in the audit log."


def _plural(label: str, n: int) -> str:
    if n == 1:
        return label
    return _PLURALS.get(label, label if label.isupper() else f"{label}s")


def check(
    policy: PiiPolicy,
    action: str,
    texts: Iterable[str],
    *,
    config_error: Optional[str] = None,
) -> PiiOutcome:
    if policy.mode == "off":
        return PiiOutcome()
    values: dict[str, set[str]] = {}
    for text in texts:
        for kind, seen in _process(text, policy.active_kinds)[0].items():
            values.setdefault(kind, set()).update(seen)
    # The same value in the payload and the arguments counts once.
    found = {k: len(v) for k, v in values.items()}
    if not found:
        return PiiOutcome(config_error=config_error)
    if config_error:
        return PiiOutcome(found=found, effect="deny", config_error=config_error)
    if policy.allows(action):
        return PiiOutcome(found=found, effect="redact", allowed_action=True)
    effect = {"redact": "redact", "approval": "require_approval", "block": "deny"}[policy.mode]
    if policy.shadow and effect != "redact":
        return PiiOutcome(found=found, effect="redact", shadow_effect=effect)
    return PiiOutcome(found=found, effect=effect)


def audit_text(policy: PiiPolicy, text: str) -> str:
    """Mask personal data in text that is about to be stored (no-op when the mode is off)."""
    if policy.mode == "off" or not text:
        return text
    return redact(text, policy.active_kinds)
