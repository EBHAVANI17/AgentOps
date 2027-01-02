"""The console's setup checklist: what a tenant has done so far, and (for admins) which
production settings the server is missing.

Every item is a fact read from the running server, never a secret's value.
"""

from __future__ import annotations

import os
from typing import Any

from fastapi import Request


def _item(key: str, title: str, done: bool, hint: str, *, link: str = "", severity: str = "todo") -> dict[str, Any]:
    return {"key": key, "title": title, "done": bool(done), "hint": "" if done else hint,
            "link": link, "severity": "ok" if done else severity}


def tenant_steps(tenant_id: str) -> list[dict[str, Any]]:
    from app.guard.api_keys import all_keys_for_tenant
    from app.guard.policy_store import get_tenant_policy
    from app.guard.router import STORE

    try:
        keys = all_keys_for_tenant(tenant_id)
    except Exception:  # noqa: BLE001 — no database: env keys only
        from app.guard.api_keys import configured_keys

        keys = [k for k in configured_keys() if k.tenant_id == tenant_id]
    recent = STORE.recent(tenant_id, 200)
    decided_by_people = any(d.approvers or d.rejected_by for d in recent)
    policy = get_tenant_policy(tenant_id)
    return [
        _item("api_key", "Create an API key", bool(keys),
              "Settings → API keys. Your agents send it with each check.", link="#settings"),
        _item("first_check", "Send your first check", bool(recent),
              "Call guard.check(...) before an agent acts, or wrap your tools with guard_tools([...]). "
              "The Playground shows one without code.", link="#playground"),
        _item("policy", "Set your own policy", policy.source == "db",
              "Settings → start from a ready policy (Banking, Healthcare, EU AI Act) and save it.",
              link="#settings"),
        _item("approval", "Approve or reject an action", decided_by_people,
              "Actions that need approval wait in Approvals until two people decide.", link="#approvals"),
    ]


def server_checks(request: Request) -> list[dict[str, Any]]:
    from app import retention
    from app.audit import signing
    from app.integrations import slack
    from app.notify import approvals
    from app.notify.email import email_configured
    from app.security.client_ip import trusted_hops
    from app.security.operator_auth import cookie_secure

    behind_proxy = bool(request.headers.get("x-forwarded-for"))
    https = request.headers.get("x-forwarded-proto", request.url.scheme) == "https"
    alerts = slack.posting_enabled() or bool(approvals.webhook_url()) or bool(approvals.recipients())
    return [
        _item("signing", "Signed audit checkpoints", signing.mode() == "EdDSA",
              "Set AGENTOPS_GRANT_SIGNING_KEY (python scripts/generate_grant_key.py) so auditors can "
              "verify checkpoints with your public key.", severity="important"),
        _item("proxy", "Real visitor IPs for rate limits", not behind_proxy or trusted_hops() > 0,
              "You're behind a proxy: set AGENTOPS_TRUSTED_PROXY_HOPS=1 (Render, Fly, one load "
              "balancer), or every visitor shares one limit.", severity="important"),
        _item("cookies", "Secure session cookies", cookie_secure() or not https,
              "Set AGENTOPS_DASHBOARD_COOKIE_SECURE=true on HTTPS. It also turns on HSTS.",
              severity="important"),
        _item("public_url", "Links in emails point at your site", bool((os.getenv("AGENTOPS_PUBLIC_URL") or os.getenv("RENDER_EXTERNAL_URL") or "").strip()),
              "Set AGENTOPS_PUBLIC_URL to this site's address (https://…)."),
        _item("alerts", "Reviewers hear about waiting actions", alerts,
              "Connect Slack, or set AGENTOPS_APPROVAL_EMAILS or AGENTOPS_APPROVAL_WEBHOOK_URL."),
        _item("email", "Email delivery", email_configured(),
              "Set AGENTOPS_SMTP_HOST (and user, password, from) for reset links and alerts."),
        _item("retention", "Data retention period", bool(retention.retention_days()),
              "Set AGENTOPS_RETENTION_DAYS (for example 365) so old history is removed."),
    ]


def report(request: Request, tenant_id: str, *, is_admin: bool) -> dict[str, Any]:
    steps = tenant_steps(tenant_id)
    out: dict[str, Any] = {
        "tenant_id": tenant_id,
        "steps": steps,
        "steps_done": sum(s["done"] for s in steps),
        "steps_total": len(steps),
    }
    if is_admin:
        checks = server_checks(request)
        out["server"] = checks
        out["server_missing"] = [c["key"] for c in checks if not c["done"]]
    return out
