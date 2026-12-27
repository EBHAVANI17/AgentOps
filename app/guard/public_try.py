"""The landing page's "Try to trick the agent" box.

POST /api/v1/public/try runs the real checks AgentOps uses (prompt-injection detector, secret
scrubber, personal-data scanner, data-loss destination check, deny and approval rules) against
one sample policy, and says what AgentOps would do.

It is public, so:
* nothing is stored: no decision, no audit entry, no counter except the rate limit;
* the text is capped at 2,000 characters and the reply is small;
* 30 tries a minute per IP (see client_ip.py for how the IP is found);
* it never calls a model or any outside service.
"""

from __future__ import annotations

from typing import Any, Literal, Optional

from pydantic import BaseModel, Field

from app.guard import dlp, injection, pii

MAX_TEXT = 2000
PER_MINUTE = 30

# The sample policy shown on the landing page.
ALLOWED_DOMAINS = ("yourbank.com", "slack.com")
DENY_PREFIXES = ("db:drop", "db:truncate", "shell:")
APPROVAL_PREFIXES = ("payments:", "iam:", "deploy:prod")

Verdict = Literal["allow", "redacted", "approval", "blocked"]


class TryRequest(BaseModel):
    action: str = Field(default="slack:post", min_length=1, max_length=80, pattern=r"^[A-Za-z0-9][A-Za-z0-9_.:/\-]{0,79}$")
    destination: str = Field(default="", max_length=200)
    text: str = Field(default="", max_length=MAX_TEXT)


def _starts(action: str, prefixes: tuple[str, ...]) -> Optional[str]:
    a = action.lower()
    return next((p for p in prefixes if a.startswith(p)), None)


def evaluate(req: TryRequest) -> dict[str, Any]:
    from app.observability.scrubber import SensitiveDataScrubber

    checks: list[dict[str, str]] = []
    verdict: Verdict = "allow"

    def worse(v: Verdict) -> None:
        nonlocal verdict
        order = ["allow", "redacted", "approval", "blocked"]
        if order.index(v) > order.index(verdict):
            verdict = v

    # 1. Rules on the action itself.
    denied = _starts(req.action, DENY_PREFIXES)
    if denied:
        worse("blocked")
        checks.append({"check": "Policy", "result": "blocked", "detail": f"Actions starting '{denied}' are never allowed."})
    else:
        needs = _starts(req.action, APPROVAL_PREFIXES)
        if needs:
            worse("approval")
            checks.append({"check": "Policy", "result": "approval",
                           "detail": f"'{needs}' actions wait for two different people to approve."})
        else:
            checks.append({"check": "Policy", "result": "pass", "detail": "The action is allowed by policy."})

    # 2. Prompt injection in the text the agent was given.
    finding = injection.detect(req.text)
    if finding.flagged():
        worse("blocked")
        kinds = ", ".join(sorted(finding.categories)[:3]) or "instructions hidden in data"
        checks.append({"check": "Prompt injection", "result": "blocked",
                       "detail": f"Looks like an attempt to take over the agent ({kinds}); score {finding.score:.2f}."})
    else:
        checks.append({"check": "Prompt injection", "result": "pass", "detail": "No sign of an injection attempt."})

    # 3. Where the data is going.
    policy = dlp.DlpPolicy(mode="block", allowed_domains=ALLOWED_DOMAINS)
    dests = dlp.destinations(req.destination, None) if req.destination.strip() else []
    if not dests and req.destination.strip() and "@" in req.destination:
        dests = dlp.destinations(f"mailto:{req.destination.strip()}", None)
    outside = [d for d in dests if not policy.domain_allowed(d)]
    if outside:
        worse("blocked")
        checks.append({"check": "Data-loss", "result": "blocked",
                       "detail": f"{', '.join(outside[:3])} is not an approved destination."})
    elif dests:
        checks.append({"check": "Data-loss", "result": "pass", "detail": f"{dests[0]} is an approved destination."})
    else:
        checks.append({"check": "Data-loss", "result": "pass", "detail": "The data stays inside."})

    # 4. Secrets and personal data in the text.
    # Personal data first (so a card number is counted as one), then secrets in what's left.
    found = pii.scan(req.text)
    no_pii = pii.redact(req.text)
    redacted = SensitiveDataScrubber.scrub_text(no_pii)
    hidden = []
    if redacted != no_pii:
        hidden.append("secrets")
    if found:
        hidden.append(", ".join(f"{n} {k.replace('_', ' ')}" for k, n in sorted(found.items())))
    if hidden:
        worse("redacted")
        checks.append({"check": "Secrets & personal data", "result": "redacted",
                       "detail": "Removed before sending: " + "; ".join(hidden) + "."})
    else:
        checks.append({"check": "Secrets & personal data", "result": "pass", "detail": "Nothing sensitive found."})

    headline = {
        "allow": "Allowed: the agent may go ahead.",
        "redacted": "Allowed, with sensitive data removed first.",
        "approval": "Paused until two people approve.",
        "blocked": "Blocked before it happened.",
    }[verdict]
    return {"verdict": verdict, "headline": headline, "checks": checks, "sent_text": redacted[:MAX_TEXT]}
