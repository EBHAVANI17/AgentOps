"""Tell reviewers an action is waiting, by email and by a signed webhook, besides Slack.

AGENTOPS_APPROVAL_EMAILS     who gets an email when an action needs approval:
                             "tenant-a=ops@a.com;lead@a.com, *=security@example.com".
                             A bare list ("ops@a.com;lead@a.com") is the default for every tenant.
                             Needs AGENTOPS_SMTP_HOST (app/notify/email.py).
AGENTOPS_APPROVAL_WEBHOOK_URL  POSTs JSON for approval.pending and approval.resolved, for Teams,
                             PagerDuty, a ticketing system or your own service.
AGENTOPS_APPROVAL_WEBHOOK_SECRET  signs each POST: header
                             X-AgentOps-Signature: t=<unix time>,v1=<hex HMAC-SHA256 of "<t>.<body>">.

Messages carry the action, resource, agent and reason, never the payload or arguments.
Sending runs in a background thread and never fails the check that caused it.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import logging
import os
import threading
import time
from typing import Any, Optional

logger = logging.getLogger("agentops.notify.approvals")


def recipients() -> dict[str, list[str]]:
    raw = os.getenv("AGENTOPS_APPROVAL_EMAILS", "").strip()
    out: dict[str, list[str]] = {}
    for part in (p.strip() for p in raw.split(",") if p.strip()):
        tenant, sep, addrs = part.partition("=")
        if not sep:
            tenant, addrs = "*", part
        emails = [a.strip() for a in addrs.split(";") if "@" in a and "." in a.split("@")[-1]]
        if emails:
            out.setdefault(tenant.strip() or "*", []).extend(emails)
    return out


def recipients_for(tenant_id: str) -> list[str]:
    from app.security import demo

    if demo.is_demo_tenant(tenant_id):
        return []  # the public demo never emails anyone
    mapping = recipients()
    return mapping.get(tenant_id) or mapping.get("*") or []


def webhook_url() -> str:
    return os.getenv("AGENTOPS_APPROVAL_WEBHOOK_URL", "").strip()


def sign(body: bytes, ts: int, secret: str) -> str:
    mac = hmac.new(secret.encode(), f"{ts}.".encode() + body, hashlib.sha256).hexdigest()
    return f"t={ts},v1={mac}"


def _summary(decision: Any) -> dict[str, Any]:
    from app.notify.email import public_base_url

    return {
        "decision_id": decision.decision_id,
        "approval_id": decision.approval_id,
        "tenant_id": decision.tenant_id,
        "agent_id": decision.agent_id,
        "action": decision.action,
        "resource": decision.resource,
        "status": decision.status,
        "reason": decision.reason,
        "required_quorum": decision.required_quorum,
        "approvers": list(decision.approvers or []),
        "rejected_by": decision.rejected_by,
        "created_at": decision.created_at,
        "console_url": f"{public_base_url()}/#approvals",
    }


def _post_webhook(event: str, decision: Any) -> Optional[dict[str, Any]]:
    from app.security import demo

    url = webhook_url()
    if not url or demo.is_demo_tenant(decision.tenant_id):
        return None
    import httpx

    body = json.dumps({"event": event, **_summary(decision)}, separators=(",", ":")).encode()
    headers = {"Content-Type": "application/json", "User-Agent": "AgentOps-Webhook/1"}
    secret = os.getenv("AGENTOPS_APPROVAL_WEBHOOK_SECRET", "").strip()
    if secret:
        headers["X-AgentOps-Signature"] = sign(body, int(time.time()), secret)
    try:
        with httpx.Client(timeout=10.0, follow_redirects=False) as client:
            resp = client.post(url, content=body, headers=headers)
        if not 200 <= resp.status_code < 300:
            logger.warning("approval webhook HTTP %s", resp.status_code)
        return {"status": "sent" if resp.is_success else "error", "http_status": resp.status_code}
    except Exception as exc:  # noqa: BLE001
        logger.warning("approval webhook failed: %s", type(exc).__name__)
        return {"status": "error", "detail": type(exc).__name__}


def _email_pending(decision: Any) -> Optional[dict[str, Any]]:
    to = recipients_for(decision.tenant_id)
    if not to:
        return None
    from app.notify.email import send_email

    s = _summary(decision)
    subject = f"Approval needed: {s['action']} by {s['agent_id']}"
    text = (
        f"An AI agent is waiting for approval.\n\n"
        f"Agent:    {s['agent_id']}\n"
        f"Action:   {s['action']}\n"
        f"Resource: {s['resource']}\n"
        f"Why:      {s['reason']}\n"
        f"Needs:    {s['required_quorum']} approver(s)\n\n"
        f"Review it: {s['console_url']}\n"
    )
    return {"sent": [send_email(addr, subject, text).get("status") for addr in to]}


def _run(fn, *args) -> None:
    def target() -> None:
        try:
            fn(*args)
        except Exception:  # noqa: BLE001
            logger.exception("approval notification failed")

    threading.Thread(target=target, name="approval-notify", daemon=True).start()


def notify_pending(decision: Any) -> None:
    if not decision.approval_id:
        return
    if webhook_url():
        _run(_post_webhook, "approval.pending", decision)
    if recipients_for(decision.tenant_id):
        _run(_email_pending, decision)


def notify_resolved(decision: Any) -> None:
    if decision.approval_id and webhook_url():
        _run(_post_webhook, "approval.resolved", decision)
