"""Slack approvals: post pending guard decisions and agent-run plans to Slack with Approve / Reject buttons.

Off unless configured. Settings:

| Variable | Example | Meaning |
|---|---|---|
| ``AGENTOPS_SLACK_BOT_TOKEN`` | ``xoxb-...`` | Bot token with ``chat:write``. Needed to post. |
| ``AGENTOPS_SLACK_CHANNELS`` | ``tenant-acme=C0123,*=C0999`` | Channel per tenant; ``*`` (or a bare id) for the rest. |
| ``AGENTOPS_SLACK_SIGNING_SECRET`` | from the Slack app | Verifies button clicks. Without it, messages have no buttons. |
| ``AGENTOPS_SLACK_REVIEWERS`` | ``U0123=alice@tenant-acme,U0456=bob@*`` | Who may click, as whom, for which tenant. |
| ``AGENTOPS_PUBLIC_URL`` | ``https://agentops.example.com`` | Optional: adds an "Open in console" link. |

Security model
- A click is accepted only with a valid Slack signature (HMAC-SHA256 over the raw body,
  timestamp within 5 minutes), from a Slack user listed in ``AGENTOPS_SLACK_REVIEWERS``.
- Each Slack user maps to a reviewer name. A click signs as that name through the same code as
  the console (``live_ops.sign_pending`` / ``reject_pending``), so the quorum still needs two
  *different* reviewers, the requesting agent still can't approve itself, and a reviewer who
  already approved in the console can't approve again from Slack.
- A reviewer is scoped to one tenant (``alice@tenant-acme``) or, explicitly, to all (``bob@*``).
  There is no implicit "all tenants".
- Messages show the scrubbed payload only (secrets were removed when the decision was made),
  cut to 500 characters.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import logging
import os
import re
import threading
import time
from dataclasses import dataclass
from typing import Any, Optional
from urllib.parse import parse_qs

import httpx
from fastapi import APIRouter, Depends, HTTPException, Request, Response, status

logger = logging.getLogger("agentops.integrations.slack")

SLACK_API = "https://slack.com/api"
APPROVE_ACTION = "agentops_approve"
REJECT_ACTION = "agentops_reject"
PLAN_APPROVE_ACTION = "agentops_plan_approve"
PLAN_REJECT_ACTION = "agentops_plan_reject"
MAX_PLAN_STEPS_SHOWN = 15
MAX_SKEW_SECONDS = 300
MAX_PAYLOAD_SHOWN = 500
_USER_RE = re.compile(r"^[UW][A-Z0-9]{2,20}$")
_NAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.@\-]{0,99}$")

# approval_id -> (channel, ts), so the message can be updated when the decision resolves.
# Kept in app/shared_state.py (Postgres when configured), so whichever server resolves
# the decision can update the message, also after a restart.
_MESSAGE_TTL_SECONDS = 86_400


def _remember_message(approval_id: str, channel: str, ts: str) -> None:
    from app import shared_state

    shared_state.swap(f"slack-msg:{approval_id}", f"{channel}\t{ts}", _MESSAGE_TTL_SECONDS)


def _forget_message(approval_id: str) -> Optional[tuple[str, str]]:
    from app import shared_state

    raw = shared_state.take(f"slack-msg:{approval_id}") if approval_id else None
    if not raw or "\t" not in raw:
        return None
    channel, ts = raw.split("\t", 1)
    return channel, ts


@dataclass(frozen=True)
class Reviewer:
    slack_user: str
    name: str
    tenant: str  # a tenant id, or "*" for every tenant


# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------
def _token() -> str:
    return os.getenv("AGENTOPS_SLACK_BOT_TOKEN", "").strip()


def _signing_secret() -> str:
    return os.getenv("AGENTOPS_SLACK_SIGNING_SECRET", "").strip()


def channels() -> dict[str, str]:
    raw = os.getenv("AGENTOPS_SLACK_CHANNELS", "").strip()
    out: dict[str, str] = {}
    for part in (p.strip() for p in raw.split(",") if p.strip()):
        tenant, sep, channel = part.partition("=")
        if not sep:
            tenant, channel = "*", part
        if tenant.strip() and channel.strip():
            out[tenant.strip()] = channel.strip()
    return out


def channel_for(tenant_id: str) -> Optional[str]:
    from app.security import demo

    if demo.is_demo_tenant(tenant_id):
        return None  # the public demo never posts to a real channel
    mapping = channels()
    return mapping.get(tenant_id) or mapping.get("*")


def reviewers() -> dict[str, Reviewer]:
    """Parse AGENTOPS_SLACK_REVIEWERS. Malformed entries are skipped with a warning."""
    raw = os.getenv("AGENTOPS_SLACK_REVIEWERS", "").strip()
    out: dict[str, Reviewer] = {}
    for part in (p.strip() for p in raw.split(",") if p.strip()):
        user, sep, rest = part.partition("=")
        name, at, tenant = rest.rpartition("@")
        user, name, tenant = user.strip(), name.strip(), tenant.strip()
        if not sep or not at or not _USER_RE.match(user) or not _NAME_RE.match(name) or not tenant:
            logger.warning("Ignoring malformed AGENTOPS_SLACK_REVIEWERS entry (want U123=name@tenant).")
            continue
        # Casefold like console operator names, so "Alice" here and "alice" there are one person.
        out[user] = Reviewer(user, name.casefold(), tenant)
    return out


def posting_enabled() -> bool:
    return bool(_token() and channels())


def buttons_enabled() -> bool:
    return bool(_signing_secret() and reviewers())


# ---------------------------------------------------------------------------
# Slack Web API
# ---------------------------------------------------------------------------
def _api(method: str, body: dict[str, Any]) -> Optional[dict[str, Any]]:
    try:
        with httpx.Client(timeout=10.0) as client:
            resp = client.post(
                f"{SLACK_API}/{method}",
                json=body,
                headers={"Authorization": f"Bearer {_token()}"},
            )
        data = resp.json()
    except Exception as exc:  # noqa: BLE001 - Slack being down must never affect the guard
        logger.warning("Slack %s failed: %s", method, type(exc).__name__)
        return None
    if not data.get("ok"):
        logger.warning("Slack %s returned error: %s", method, data.get("error"))
        return None
    return data


def _respond(response_url: str, body: dict[str, Any]) -> None:
    # response_url is only accepted from a verified Slack request, and only for Slack hosts.
    if not response_url.startswith("https://hooks.slack.com/"):
        logger.warning("Ignoring unexpected Slack response_url host.")
        return
    try:
        with httpx.Client(timeout=10.0) as client:
            client.post(response_url, json=body)
    except Exception as exc:  # noqa: BLE001
        logger.warning("Slack response_url post failed: %s", type(exc).__name__)


def _background(fn, *args: Any) -> None:
    threading.Thread(target=fn, args=args, daemon=True).start()


# ---------------------------------------------------------------------------
# Messages
# ---------------------------------------------------------------------------
def _mrkdwn_escape(text: str) -> str:
    return text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def _summary_blocks(decision: Any) -> list[dict[str, Any]]:
    payload = (decision.payload or "")[:MAX_PAYLOAD_SHOWN]
    if len(decision.payload or "") > MAX_PAYLOAD_SHOWN:
        payload += "…"
    fields = [
        f"*Agent*\n`{_mrkdwn_escape(decision.agent_id)}`",
        f"*Action*\n`{_mrkdwn_escape(decision.action)}`",
        f"*Resource*\n{_mrkdwn_escape(decision.resource or '-')}",
        f"*Tenant*\n{_mrkdwn_escape(decision.tenant_id)}",
    ]
    blocks: list[dict[str, Any]] = [
        {"type": "section", "fields": [{"type": "mrkdwn", "text": f} for f in fields]},
    ]
    if decision.reason:
        blocks.append({"type": "section", "text": {"type": "mrkdwn", "text": _mrkdwn_escape(decision.reason)[:1500]}})
    if payload:
        safe = payload.replace("```", "'''")
        blocks.append({"type": "section", "text": {"type": "mrkdwn", "text": f"```{safe}```"}})
    return blocks


def _console_link() -> Optional[str]:
    base = os.getenv("AGENTOPS_PUBLIC_URL", "").strip().rstrip("/")
    return f"{base}/#approvals" if base.startswith("https://") else None


def pending_message(decision: Any) -> dict[str, Any]:
    blocks: list[dict[str, Any]] = [
        {"type": "header", "text": {"type": "plain_text", "text": "Approval needed"}},
        *_summary_blocks(decision),
    ]
    elements: list[dict[str, Any]] = []
    if buttons_enabled() and decision.approval_id:
        elements += [
            {"type": "button", "action_id": APPROVE_ACTION, "style": "primary",
             "text": {"type": "plain_text", "text": "Approve"}, "value": decision.approval_id},
            {"type": "button", "action_id": REJECT_ACTION, "style": "danger",
             "text": {"type": "plain_text", "text": "Reject"}, "value": decision.approval_id,
             "confirm": {"title": {"type": "plain_text", "text": "Reject this action?"},
                         "text": {"type": "plain_text", "text": "One rejection ends the request. The agent is told it was denied."},
                         "confirm": {"type": "plain_text", "text": "Reject"},
                         "deny": {"type": "plain_text", "text": "Cancel"}}},
        ]
    link = _console_link()
    if link:
        elements.append({"type": "button", "action_id": "agentops_open", "url": link,
                         "text": {"type": "plain_text", "text": "Open in console"}})
    if elements:
        blocks.append({"type": "actions", "elements": elements})
    quorum = decision.required_quorum or 2
    blocks.append({"type": "context", "elements": [{"type": "mrkdwn",
                   "text": f"Needs {quorum} different reviewers · approval `{decision.approval_id}`"}]})
    return {
        "text": f"Approval needed: {decision.agent_id} wants to run {decision.action}",
        "blocks": blocks,
    }


def progress_message(decision: Any, approvers: list[str], quorum: int) -> dict[str, Any]:
    msg = pending_message(decision)
    names = ", ".join(approvers) or "nobody yet"
    msg["blocks"][-1] = {"type": "context", "elements": [{"type": "mrkdwn",
                         "text": f"{len(approvers)} of {quorum} approvals ({_mrkdwn_escape(names)}) · approval `{decision.approval_id}`"}]}
    return msg


def resolved_message(decision: Any) -> dict[str, Any]:
    if decision.status == "allow":
        title = f"Approved by {', '.join(decision.approvers) or 'reviewers'}"
    elif decision.rejected_by:
        title = f"Rejected by {decision.rejected_by}"
    elif decision.status == "expired":
        title = "Expired without enough approvals"
    else:
        title = "Denied"
    return {
        "text": f"{title}: {decision.agent_id} → {decision.action}",
        "blocks": [
            {"type": "header", "text": {"type": "plain_text", "text": title[:150]}},
            *_summary_blocks(decision),
            {"type": "context", "elements": [{"type": "mrkdwn", "text": f"approval `{decision.approval_id}`"}]},
        ],
    }


# ---------------------------------------------------------------------------
# Hooks called by the guard
# ---------------------------------------------------------------------------
def _post_pending(decision: Any) -> None:
    channel = channel_for(decision.tenant_id)
    if not channel:
        return
    data = _api("chat.postMessage", {"channel": channel, **pending_message(decision)})
    if data and decision.approval_id and data.get("ts"):
        _remember_message(decision.approval_id, str(data.get("channel") or channel), str(data.get("ts")))


def notify_pending(decision: Any) -> None:
    """Post a new pending decision to Slack. Returns at once; never raises."""
    if posting_enabled() and decision.approval_id:
        _background(_post_pending, decision)


def _update_resolved(decision: Any) -> None:
    where = _forget_message(decision.approval_id or "")
    if where:
        _api("chat.update", {"channel": where[0], "ts": where[1], **resolved_message(decision)})


def notify_resolved(decision: Any) -> None:
    """Replace the Slack message once the decision is approved, rejected or expired."""
    if posting_enabled() and decision.approval_id:
        _background(_update_resolved, decision)


# ---------------------------------------------------------------------------
# Agent run plans (app/guard/runs.py): approve once, in Slack too
# ---------------------------------------------------------------------------
def _plan_key(run: Any) -> str:
    return f"plan:{run.tenant_id}:{run.run_id}:v{run.plan_version}"


def _plan_value(run: Any) -> str:
    # Echoed back by Slack (signed). The click handler re-checks tenant scope and version.
    return f"{run.tenant_id}|{run.run_id}|{run.plan_version}"


def _plan_blocks(run: Any) -> list[dict[str, Any]]:
    lines = []
    for i, step in enumerate(run.plan[:MAX_PLAN_STEPS_SHOWN], start=1):
        where = f" on {_mrkdwn_escape(step.resource)}" if step.resource and step.resource != "*" else ""
        lines.append(f"{i}. `{_mrkdwn_escape(step.action)}`{where} · up to {step.max_times}×")
    if len(run.plan) > MAX_PLAN_STEPS_SHOWN:
        lines.append(f"…and {len(run.plan) - MAX_PLAN_STEPS_SHOWN} more (see the console)")
    fields = [
        f"*Agent*\n`{_mrkdwn_escape(run.agent_id)}`",
        f"*Run*\n`{_mrkdwn_escape(run.run_id)}`",
        f"*Tenant*\n{_mrkdwn_escape(run.tenant_id)}",
        f"*Budget*\n{run.max_steps} steps · {run.max_tokens} tokens",
    ]
    blocks: list[dict[str, Any]] = [{"type": "section", "fields": [{"type": "mrkdwn", "text": f} for f in fields]}]
    if run.goal:
        blocks.append({"type": "section", "text": {"type": "mrkdwn", "text": f"*Goal:* {_mrkdwn_escape(run.goal)[:500]}"}})
    blocks.append({"type": "section", "text": {"type": "mrkdwn", "text": "\n".join(lines)[:2900]}})
    return blocks


def plan_message(run: Any) -> dict[str, Any]:
    blocks: list[dict[str, Any]] = [
        {"type": "header", "text": {"type": "plain_text", "text": "Plan approval needed"}},
        *_plan_blocks(run),
    ]
    elements: list[dict[str, Any]] = []
    if buttons_enabled():
        elements += [
            {"type": "button", "action_id": PLAN_APPROVE_ACTION, "style": "primary",
             "text": {"type": "plain_text", "text": "Approve plan"}, "value": _plan_value(run)},
            {"type": "button", "action_id": PLAN_REJECT_ACTION, "style": "danger",
             "text": {"type": "plain_text", "text": "Reject"}, "value": _plan_value(run),
             "confirm": {"title": {"type": "plain_text", "text": "Reject this plan?"},
                         "text": {"type": "plain_text", "text": "The agent must submit a new plan."},
                         "confirm": {"type": "plain_text", "text": "Reject"},
                         "deny": {"type": "plain_text", "text": "Cancel"}}},
        ]
    base = os.getenv("AGENTOPS_PUBLIC_URL", "").strip().rstrip("/")
    if base.startswith("https://"):
        elements.append({"type": "button", "action_id": "agentops_open", "url": f"{base}/#agentruns",
                         "text": {"type": "plain_text", "text": "Open in console"}})
    if elements:
        blocks.append({"type": "actions", "elements": elements})
    approvers = sorted(getattr(run, "plan_signatures", {}) or {})
    note = (f"{len(approvers)} of {run.plan_quorum} approvals ({_mrkdwn_escape(', '.join(approvers))})"
            if approvers else f"Needs {run.plan_quorum} different reviewers")
    blocks.append({"type": "context", "elements": [{"type": "mrkdwn",
                   "text": f"{note} · steps inside the plan then run without asking again · plan v{run.plan_version}"}]})
    return {"text": f"Plan approval needed: {run.agent_id} plans {len(run.plan)} steps", "blocks": blocks}


def plan_resolved_message(run: Any) -> dict[str, Any]:
    if run.plan_status == "approved":
        title = f"Plan approved by {', '.join(sorted(run.plan_signatures)) or 'reviewers'}"
    elif run.plan_status == "rejected":
        title = f"Plan rejected by {run.plan_rejected_by or 'a reviewer'}"
    else:
        title = f"Plan {run.plan_status}"
    blocks = [{"type": "header", "text": {"type": "plain_text", "text": title[:150]}}, *_plan_blocks(run)]
    if run.plan_status == "rejected" and run.plan_reject_reason:
        blocks.append({"type": "context", "elements": [{"type": "mrkdwn", "text": _mrkdwn_escape(run.plan_reject_reason)[:500]}]})
    return {"text": f"{title}: {run.agent_id} · {run.run_id}", "blocks": blocks}


def _post_plan(run: Any) -> None:
    channel = channel_for(run.tenant_id)
    if not channel:
        return
    data = _api("chat.postMessage", {"channel": channel, **plan_message(run)})
    if data and data.get("ts"):
        _remember_message(_plan_key(run), str(data.get("channel") or channel), str(data.get("ts")))


def notify_plan_pending(run: Any) -> None:
    """Post a submitted plan to Slack. Returns at once; never raises."""
    if posting_enabled():
        _background(_post_plan, run)


def _update_plan(run: Any, done: bool) -> None:
    key = _plan_key(run)
    where = _forget_message(key)
    if where and not done:
        _remember_message(key, where[0], where[1])
    if where:
        msg = plan_resolved_message(run) if done else plan_message(run)
        _api("chat.update", {"channel": where[0], "ts": where[1], **msg})


def notify_plan_changed(run: Any) -> None:
    """Keep the Slack message in step after a console approval, rejection or partial approval."""
    if posting_enabled():
        _background(_update_plan, run, run.plan_status in ("approved", "rejected"))


def _handle_plan_action(action_id: str, value: str, reviewer: "Reviewer") -> tuple[Optional[dict[str, Any]], Optional[dict[str, Any]]]:
    from app.guard import runs

    tenant_id, _, rest = value.partition("|")
    run_id, _, version = rest.rpartition("|")
    if not tenant_id or not run_id or not version.isdigit():
        return None, _ephemeral("Not recorded: this button is not valid.")
    if reviewer.tenant not in ("*", tenant_id):
        return None, _ephemeral("Not recorded: you can't review runs of this tenant.")
    try:
        if action_id == PLAN_APPROVE_ACTION:
            run = runs.approve_plan(tenant_id, run_id, reviewer.name, channel="slack", expected_version=int(version))
        else:
            run = runs.reject_plan(
                tenant_id, run_id, reviewer.name, f"Rejected in Slack by {reviewer.name}.", expected_version=int(version)
            )
    except runs.RunError as exc:
        return None, _ephemeral(f"Not recorded: {exc.detail}")
    if run.plan_status in ("approved", "rejected"):
        _forget_message(_plan_key(run))
        return plan_resolved_message(run), None
    return plan_message(run), None


# ---------------------------------------------------------------------------
# Interactivity endpoint (button clicks)
# ---------------------------------------------------------------------------
def verify_signature(body: bytes, timestamp: str, signature: str, *, now: Optional[float] = None) -> bool:
    secret = _signing_secret()
    if not secret or not timestamp or not signature:
        return False
    try:
        ts = int(timestamp)
    except ValueError:
        return False
    if abs((now if now is not None else time.time()) - ts) > MAX_SKEW_SECONDS:
        return False
    base = b"v0:" + timestamp.encode() + b":" + body
    expected = "v0=" + hmac.new(secret.encode(), base, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, signature)


def _ephemeral(text: str) -> dict[str, Any]:
    return {"response_type": "ephemeral", "replace_original": False, "text": text}


def handle_action(payload: dict[str, Any]) -> tuple[Optional[dict[str, Any]], Optional[dict[str, Any]]]:
    """Process one verified block_actions payload.

    Returns (replacement for the original message or None, ephemeral note or None).
    """
    from app import live_ops
    from app.guard.store import STORE

    actions = payload.get("actions") or []
    action = actions[0] if actions else {}
    action_id = action.get("action_id")
    if action_id not in (APPROVE_ACTION, REJECT_ACTION, PLAN_APPROVE_ACTION, PLAN_REJECT_ACTION):
        return None, None  # e.g. the "Open in console" link button
    approval_id = str(action.get("value") or "")
    user_id = str((payload.get("user") or {}).get("id") or "")
    reviewer = reviewers().get(user_id)
    if reviewer is None:
        logger.warning("Slack approval click from a user who is not a configured reviewer.")
        return None, _ephemeral("You're not set up as an AgentOps reviewer, so this click was ignored.")
    if action_id in (PLAN_APPROVE_ACTION, PLAN_REJECT_ACTION):
        return _handle_plan_action(action_id, approval_id, reviewer)

    tenant_scope = None if reviewer.tenant == "*" else reviewer.tenant
    try:
        if action_id == APPROVE_ACTION:
            resp = live_ops.sign_pending(approval_id, reviewer.name, tenant_id=tenant_scope, channel="slack")
        else:
            resp = live_ops.reject_pending(
                approval_id, reviewer.name, f"Rejected in Slack by {reviewer.name}.", tenant_id=tenant_scope
            )
    except HTTPException as exc:
        return None, _ephemeral(f"Not recorded: {exc.detail}")

    decision = STORE.get(resp.run_id)
    if decision is None:
        return None, _ephemeral("Recorded.")
    if decision.status == "pending":
        quorum = resp.required_quorum or decision.required_quorum or 2
        return progress_message(decision, list(resp.approvals_collected or []), quorum), None
    # Resolved: the run listener has already updated the decision; replace the buttons.
    _forget_message(approval_id)
    return resolved_message(decision), None


def _require_enabled() -> None:
    if not buttons_enabled():
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Slack approvals are not configured.")


def _dashboard_enabled() -> None:
    # Approvals follow AGENTOPS_ENABLE_LIVE_DASHBOARD like the console. The console's own
    # dependency also demands a signed-in session, which a Slack callback never has; the
    # Slack signature and reviewer list stand in for it here.
    from app.live_ops import live_dashboard_enabled

    if not live_dashboard_enabled():
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Not Found")


router = APIRouter(prefix="/api/v1/integrations/slack", tags=["Integrations"])


@router.post(
    "/interactions",
    summary="Slack interactivity endpoint (Approve / Reject buttons)",
    dependencies=[Depends(_dashboard_enabled)],
)
async def slack_interactions(request: Request) -> Response:
    _require_enabled()
    body = await request.body()
    if len(body) > 64 * 1024 or not verify_signature(
        body,
        request.headers.get("x-slack-request-timestamp", ""),
        request.headers.get("x-slack-signature", ""),
    ):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid Slack signature.")
    try:
        payload = json.loads(parse_qs(body.decode("utf-8")).get("payload", ["{}"])[0])
    except (ValueError, UnicodeDecodeError) as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Bad Slack payload.") from exc
    if payload.get("type") != "block_actions":
        return Response(status_code=status.HTTP_200_OK)

    import asyncio

    # sign/reject touch the database and resume the run: keep them off the event loop.
    replacement, note = await asyncio.to_thread(handle_action, payload)
    response_url = str(payload.get("response_url") or "")
    if response_url and replacement is not None:
        _background(_respond, response_url, {"replace_original": True, **replacement})
    if response_url and note is not None:
        _background(_respond, response_url, note)
    # Slack wants a fast 200; the message is updated through response_url.
    return Response(status_code=status.HTTP_200_OK)
