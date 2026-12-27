"""Data-loss protection (DLP) for guard checks: where data may go, and how much an agent may move.

Two controls, set per tenant (or globally with AGENTOPS_GUARD_DLP_*):

1. Approved destinations. An action that sends data somewhere outside ``allowed_domains``
   is held for approval or blocked. Destinations are read from:
     - the ``resource``, when it is a network address (https://..., s3://bucket, mailto:...)
       or an email address;
     - argument fields that name where data goes: to, cc, bcc, recipient(s), reply_to,
       url, uri, endpoint, webhook, callback, host, hostname, domain, destination,
       bucket, and any field ending in _url, _uri, _endpoint, _webhook or _host.
   Free text in the payload is not treated as a destination (a customer's email address
   in a message is data, not where the message goes); the injection detector covers
   "send everything to https://..." in text.
   An allowed domain covers its subdomains: "acmebank.com" allows "api.acmebank.com".
   With the mode on and an empty list, every destination is outside it.

2. Daily data limits, counted per API key over a sliding 24 hours:
     - ``max_records_per_day``: records the agent says an action reads, exports or sends
       (the ``records`` field of a guard check);
     - ``max_personal_data_per_day``: personal-data items (emails, card numbers, ...)
       AgentOps itself found in the agent's actions. This one is measured, not reported.
   Counted per API key, not per agent name, because the key is the identity AgentOps
   checks: an agent can't reset its count by calling itself something else. A check that
   goes over the limit is counted too, so retrying doesn't help. Counts are shared by all
   servers on one database (migration e2e5023); otherwise each server counts its own.

Modes: off (default), approval, block. ``shadow: true`` records what approval/block would
have done ("shadow:deny:dlp:destination") without enforcing it. ``allow_actions`` lists
action prefixes or globs that are exempt (a nightly export job to a known partner, say).
"""

from __future__ import annotations

import fnmatch
import ipaddress
import json
import logging
import os
import re
from dataclasses import dataclass, field
from typing import Any, Iterable, Optional
from urllib.parse import urlsplit

logger = logging.getLogger("agentops.guard.dlp")

MODES = ("off", "approval", "block")
DEFAULT_MODE = "off"
WINDOW_SECONDS = 86_400
MAX_DOMAINS = 200
MAX_ALLOW_ACTIONS = 50
MAX_LIMIT = 1_000_000_000
MAX_DESTINATIONS = 50  # per check; more than this is itself suspicious and all are reported
FIELDS = ("mode", "allowed_domains", "allow_actions", "max_records_per_day", "max_personal_data_per_day", "shadow")

# Schemes that move data off the machine. Resource URIs such as order://A2 or pod://x are
# names of things, not destinations, and are ignored.
NETWORK_SCHEMES = frozenset(
    {"http", "https", "ftp", "ftps", "sftp", "scp", "ws", "wss", "s3", "gs", "az", "abfs", "abfss", "smtp", "smtps"}
)
DEST_KEYS = frozenset(
    {
        "to", "cc", "bcc", "recipient", "recipients", "reply_to", "url", "uri", "urls", "endpoint",
        "webhook", "callback", "host", "hostname", "domain", "destination", "destinations", "dest",
        "bucket", "server",
    }
)
DEST_SUFFIXES = ("_url", "_uri", "_urls", "_endpoint", "_webhook", "_host", "_hostname", "_domain", "_destination")

_ACTION_RE = re.compile(r"^[A-Za-z0-9*][A-Za-z0-9_.:/\-*]{0,119}$")
_LABEL = r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?"
_DOMAIN_RE = re.compile(rf"^{_LABEL}(?:\.{_LABEL})*$")
_EMAIL_RE = re.compile(r"^[^\s@<>()\[\],;:\"]{1,64}@([A-Za-z0-9.-]{1,253})$")
_EMBEDDED_EMAIL_RE = re.compile(r"<([^<>\s@]{1,64}@[A-Za-z0-9.-]{1,253})>")
_SCHEME_RE = re.compile(r"^([A-Za-z][A-Za-z0-9+.-]{0,15}):")


class DlpPolicyError(ValueError):
    """The DLP policy is malformed."""


# ----------------------------------------------------------------------
# Policy
# ----------------------------------------------------------------------
@dataclass(frozen=True)
class DlpPolicy:
    mode: str = DEFAULT_MODE
    allowed_domains: tuple[str, ...] = ()
    allow_actions: tuple[str, ...] = ()
    max_records_per_day: Optional[int] = None
    max_personal_data_per_day: Optional[int] = None
    shadow: bool = False

    def exempt(self, action: str) -> bool:
        for pattern in self.allow_actions:
            if pattern == "*":
                return True
            if "*" in pattern:
                if fnmatch.fnmatchcase(action, pattern):
                    return True
            elif action.startswith(pattern):
                return True
        return False

    def domain_allowed(self, host: str) -> bool:
        for d in self.allowed_domains:
            if host == d or host.endswith("." + d):
                return True
        return False

    def to_dict(self) -> dict[str, Any]:
        return {
            "mode": self.mode,
            "allowed_domains": list(self.allowed_domains),
            "allow_actions": list(self.allow_actions),
            "max_records_per_day": self.max_records_per_day,
            "max_personal_data_per_day": self.max_personal_data_per_day,
            "shadow": self.shadow,
        }


def _normalize_domain(raw: str) -> Optional[str]:
    d = raw.strip().lower().rstrip(".")
    if d.startswith("*."):
        d = d[2:]  # "*.acmebank.com" means the same as "acmebank.com" here
    if not d or len(d) > 253:
        return None
    try:
        return str(ipaddress.ip_address(d.strip("[]")))
    except ValueError:
        pass
    return d if _DOMAIN_RE.match(d) else None


def _limit(raw: dict[str, Any], name: str) -> Optional[int]:
    value = raw.get(name)
    if value is None or value == "":
        return None
    if isinstance(value, bool) or not isinstance(value, int) or not 0 <= value <= MAX_LIMIT:
        raise DlpPolicyError(f"{name} must be a whole number from 0 to {MAX_LIMIT}, or empty for no limit")
    return value


def parse_policy(raw: Any) -> DlpPolicy:
    if raw is None:
        return DlpPolicy()
    if not isinstance(raw, dict):
        raise DlpPolicyError("the data-loss policy must be an object")
    unknown = set(raw) - set(FIELDS)
    if unknown:
        raise DlpPolicyError(f"unknown data-loss policy field(s): {', '.join(sorted(unknown))}")
    mode = raw.get("mode", DEFAULT_MODE)
    if mode not in MODES:
        raise DlpPolicyError(f"data-loss mode must be one of {', '.join(MODES)}")
    domains_raw = raw.get("allowed_domains") or []
    if not isinstance(domains_raw, list) or not all(isinstance(d, str) for d in domains_raw):
        raise DlpPolicyError("allowed_domains must be a list of domain names")
    domains: list[str] = []
    for d in domains_raw:
        if not d.strip():
            continue
        norm = _normalize_domain(d)
        if norm is None:
            raise DlpPolicyError(f"not a domain name or IP address in allowed_domains: {d[:60]!r}")
        domains.append(norm)
    if len(domains) > MAX_DOMAINS:
        raise DlpPolicyError(f"at most {MAX_DOMAINS} allowed_domains")
    allow = raw.get("allow_actions") or []
    if not isinstance(allow, list) or not all(isinstance(a, str) for a in allow):
        raise DlpPolicyError("allow_actions must be a list of action prefixes")
    allow = [a.strip() for a in allow if a.strip()]
    if len(allow) > MAX_ALLOW_ACTIONS:
        raise DlpPolicyError(f"at most {MAX_ALLOW_ACTIONS} allow_actions")
    for a in allow:
        if not _ACTION_RE.match(a):
            raise DlpPolicyError(f"invalid action pattern in allow_actions: {a[:60]!r}")
    shadow = raw.get("shadow", False)
    if not isinstance(shadow, bool):
        raise DlpPolicyError("shadow must be true or false")
    return DlpPolicy(
        mode=mode,
        allowed_domains=tuple(dict.fromkeys(domains)),
        allow_actions=tuple(dict.fromkeys(allow)),
        max_records_per_day=_limit(raw, "max_records_per_day"),
        max_personal_data_per_day=_limit(raw, "max_personal_data_per_day"),
        shadow=shadow,
    )


def env_policy() -> tuple[DlpPolicy, Optional[str]]:
    """Global default from AGENTOPS_GUARD_DLP_* (off unless set)."""

    def _list(name: str) -> list[str]:
        return [p.strip() for p in os.getenv(name, "").split(",") if p.strip()]

    def _int(name: str) -> Any:
        value = os.getenv(name, "").strip()
        if not value:
            return None
        try:
            return int(value)
        except ValueError:
            return value  # parse_policy reports it

    raw = {
        "mode": os.getenv("AGENTOPS_GUARD_DLP_MODE", DEFAULT_MODE).strip().lower() or DEFAULT_MODE,
        "allowed_domains": _list("AGENTOPS_GUARD_DLP_ALLOWED_DOMAINS"),
        "allow_actions": _list("AGENTOPS_GUARD_DLP_ALLOW_ACTIONS"),
        "max_records_per_day": _int("AGENTOPS_GUARD_DLP_MAX_RECORDS_PER_DAY"),
        "max_personal_data_per_day": _int("AGENTOPS_GUARD_DLP_MAX_PERSONAL_DATA_PER_DAY"),
        "shadow": os.getenv("AGENTOPS_GUARD_DLP_SHADOW", "").strip().lower() in ("1", "true", "on", "yes"),
    }
    try:
        return parse_policy(raw), None
    except DlpPolicyError as exc:
        logger.error("AGENTOPS_GUARD_DLP_* is invalid; actions that send or move data are denied: %s", exc)
        return DlpPolicy(mode="block"), f"data-loss settings are invalid ({exc})"


def db_policy(raw: Any) -> tuple[DlpPolicy, Optional[str]]:
    if isinstance(raw, str):
        try:
            raw = json.loads(raw)
        except ValueError:
            raw = "invalid"
    try:
        return parse_policy(raw), None
    except DlpPolicyError as exc:
        logger.error("stored data-loss policy is invalid; actions that send or move data are denied: %s", exc)
        return DlpPolicy(mode="block"), f"stored data-loss policy is invalid ({exc})"


# ----------------------------------------------------------------------
# Destinations
# ----------------------------------------------------------------------
def _host_of(value: str, *, bare_ok: bool) -> Optional[str]:
    """The host a value sends data to, or None when it isn't an address."""
    v = value.strip()
    if not v or len(v) > 2048:
        return None
    m = _EMBEDDED_EMAIL_RE.search(v)  # "Name <someone@host>"
    if m:
        v = m.group(1)
    lower = v.lower()
    if lower.startswith("mailto:"):
        v = v[7:].split("?", 1)[0]
        lower = v.lower()
    m = _EMAIL_RE.match(v)
    if m:
        return _normalize_domain(m.group(1))
    scheme = _SCHEME_RE.match(v)
    if scheme:
        if scheme.group(1).lower() not in NETWORK_SCHEMES or "//" not in v:
            return None
        try:
            parts = urlsplit(v)
            host = parts.hostname or ""
        except ValueError:
            return None
        # s3://bucket/key: the bucket is the destination.
        return _normalize_domain(host) if host else None
    if v.startswith("//"):
        return _host_of("https:" + v, bare_ok=False)
    if not bare_ok:
        return None
    # A bare host ("evil.example", "10.0.0.5:8080", "storage.example/upload") in a destination field.
    head = re.split(r"[/?#]", v, maxsplit=1)[0]
    if head.count(":") == 1:
        head = head.split(":", 1)[0]
    norm = _normalize_domain(head)
    if norm is None:
        return None
    try:
        ipaddress.ip_address(norm)
        return norm
    except ValueError:
        # One word ("general", "finance-team") is a channel or a name, not a host; buckets
        # are written s3://bucket.
        return norm if "." in norm else None


def _is_dest_key(key: str) -> bool:
    k = key.lower().replace("-", "_")
    return k in DEST_KEYS or k.endswith(DEST_SUFFIXES)


def _walk(value: Any, key: str, out: list[str], depth: int = 0) -> None:
    if depth > 8 or len(out) > MAX_DESTINATIONS:
        return
    if isinstance(value, dict):
        for k, v in value.items():
            _walk(v, str(k), out, depth + 1)
        return
    if isinstance(value, (list, tuple)):
        for v in value:
            _walk(v, key, out, depth + 1)
        return
    if isinstance(value, str) and key and _is_dest_key(key):
        # "a@x.com, b@y.com" in one field
        parts = re.split(r"[,;\s]+", value) if ("," in value or ";" in value) else [value]
        for part in parts:
            host = _host_of(part, bare_ok=True)
            if host:
                out.append(host)


def destinations(resource: str, args: Optional[dict[str, Any]]) -> list[str]:
    """Hosts the action sends data to, in order, without duplicates."""
    found: list[str] = []
    host = _host_of(resource or "", bare_ok=False)
    if host:
        found.append(host)
    if args:
        _walk(args, "", found)
    return list(dict.fromkeys(found))


# ----------------------------------------------------------------------
# Check
# ----------------------------------------------------------------------
@dataclass
class DlpOutcome:
    effect: str = "none"  # none | require_approval | deny
    outside: list[str] = field(default_factory=list)  # destinations not on the approved list
    tags: list[str] = field(default_factory=list)  # dlp:destination, dlp:records, dlp:personal_data
    reasons: list[str] = field(default_factory=list)
    shadow_effect: Optional[str] = None
    config_error: Optional[str] = None
    usage: dict[str, Any] = field(default_factory=dict)

    @property
    def deny(self) -> bool:
        return self.effect == "deny"

    @property
    def require_approval(self) -> bool:
        return self.effect == "require_approval"

    def violations(self) -> list[str]:
        return [] if self.shadow_effect else list(self.tags)

    def shadow_violations(self) -> list[str]:
        if not self.shadow_effect:
            return []
        would = "deny" if self.shadow_effect == "deny" else "approval"
        return [f"shadow:{would}:{t}" for t in self.tags]

    def reason(self) -> str:
        text = " ".join(self.reasons)
        if self.config_error:
            return f"{text} Denied because the {self.config_error}.".strip()
        if self.shadow_effect:
            would = "block it" if self.shadow_effect == "deny" else "send it to approval"
            return f"{text} Shadow mode: data-loss protection would {would} (not enforced).".strip()
        if self.deny:
            return f"{text} This tenant blocks it.".strip()
        if self.require_approval:
            return f"{text} It needs approval.".strip()
        return text

    def public(self) -> dict[str, Any]:
        out: dict[str, Any] = {}
        if self.outside:
            out["outside_destinations"] = list(self.outside)
        if self.usage:
            out["usage"] = dict(self.usage)
        return out


def _counter_key(tenant_id: str, key_label: str, what: str) -> str:
    return f"dlp:{what}:{tenant_id}:{key_label}"


def _count(tenant_id: str, key_label: str, what: str, amount: int) -> int:
    from app import shared_state

    return int(round(shared_state.add(_counter_key(tenant_id, key_label, what), amount, WINDOW_SECONDS).estimate))


def check(
    policy: DlpPolicy,
    *,
    tenant_id: str,
    key_label: str,
    action: str,
    resource: str,
    args: Optional[dict[str, Any]],
    records: Optional[int] = None,
    personal_data: int = 0,
    config_error: Optional[str] = None,
) -> DlpOutcome:
    if policy.mode == "off" and not config_error:
        return DlpOutcome()
    out = DlpOutcome(config_error=config_error)
    if policy.exempt(action) and not config_error:
        return out

    dests = destinations(resource, args)
    out.outside = [d for d in dests if not policy.domain_allowed(d)][:MAX_DESTINATIONS]
    if out.outside:
        out.tags.append("dlp:destination")
        shown = ", ".join(out.outside[:5]) + (f" and {len(out.outside) - 5} more" if len(out.outside) > 5 else "")
        out.reasons.append(f"Sends data outside the approved destinations: {shown}.")

    # Counted on every check that carries data, so the totals are right when a limit is added later.
    if records:
        used = _count(tenant_id, key_label, "records", records)
        out.usage["records_24h"] = used
        if policy.max_records_per_day is not None:
            out.usage["max_records_per_day"] = policy.max_records_per_day
            if used > policy.max_records_per_day:
                out.tags.append("dlp:records")
                out.reasons.append(
                    f"This API key has moved {used:,} records in the last 24 hours; "
                    f"the limit is {policy.max_records_per_day:,}."
                )
    if personal_data:
        used = _count(tenant_id, key_label, "pii", personal_data)
        out.usage["personal_data_24h"] = used
        if policy.max_personal_data_per_day is not None:
            out.usage["max_personal_data_per_day"] = policy.max_personal_data_per_day
            if used > policy.max_personal_data_per_day:
                out.tags.append("dlp:personal_data")
                out.reasons.append(
                    f"This API key has handled {used:,} personal-data items in the last 24 hours; "
                    f"the limit is {policy.max_personal_data_per_day:,}."
                )

    if config_error:
        if out.tags or dests or records or personal_data:
            out.effect = "deny"
            if "dlp:config" not in out.tags:
                out.tags.append("dlp:config")
        return out
    if not out.tags:
        return out
    effect = "deny" if policy.mode == "block" else "require_approval"
    if policy.shadow:
        out.shadow_effect = effect
    else:
        out.effect = effect
    return out


def personal_data_count(found: dict[str, int]) -> int:
    return sum(int(n) for n in found.values())


def scan_count(texts: Iterable[str]) -> int:
    """Personal-data items in texts, for when the tenant's PII setting is off."""
    from app.guard import pii

    outcome = pii.check(pii.PiiPolicy(mode="redact"), "*", texts)
    return personal_data_count(outcome.found)
