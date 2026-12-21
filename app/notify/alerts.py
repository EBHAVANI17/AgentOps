"""Outbound alert webhooks (Slack/Discord/generic JSON) with rule filters.

Rules (comma-separated AGENTOPS_ALERT_RULES, default all):
  status      — public /status degraded
  usage       — plan soft-limit transitions (warn / grace / over)
  deny_burst  — many deny decisions in a short window for one tenant
  billing     — Stripe checkout/subscription webhook outcomes

Dedupe marks, deny counts and the last usage state live in app/shared_state.py:
in Postgres when configured, so several API servers send one alert, not one each.
"""

from __future__ import annotations

import logging
import os
import threading
from typing import Any, Optional

import httpx

from app import shared_state

logger = logging.getLogger("agentops.notify.alerts")

_DEDUP_SECONDS = 300.0
_USAGE_STATE_SECONDS = 40 * 86_400  # longer than a billing month
_SEEN_USAGE_STATE: dict[str, str] = {}
_SEEN_LOCK = threading.Lock()
# Shared keys this process wrote, so the test helper can clear them (flags vs counters).
_TOUCHED_FLAGS: set[str] = set()
_TOUCHED_COUNTERS: set[str] = set()


def _flag(key: str) -> str:
    with _SEEN_LOCK:
        _TOUCHED_FLAGS.add(key)
    return key


def _counter(key: str) -> str:
    with _SEEN_LOCK:
        _TOUCHED_COUNTERS.add(key)
    return key
_DEFAULT_RULES = ("status", "usage", "deny_burst", "billing")


def webhook_url() -> str:
    return os.getenv("AGENTOPS_ALERT_WEBHOOK_URL", "").strip()


def alerts_configured() -> bool:
    return bool(webhook_url())


def enabled_rules() -> set[str]:
    raw = os.getenv("AGENTOPS_ALERT_RULES", "").strip()
    if not raw:
        return set(_DEFAULT_RULES)
    parts = {p.strip().lower() for p in raw.split(",") if p.strip()}
    return parts or set(_DEFAULT_RULES)


def rule_enabled(name: str) -> bool:
    return name.strip().lower() in enabled_rules()


def deny_burst_threshold() -> int:
    raw = os.getenv("AGENTOPS_ALERT_DENY_BURST", "25").strip()
    try:
        return max(1, int(raw))
    except ValueError:
        return 25


def deny_burst_window_seconds() -> float:
    raw = os.getenv("AGENTOPS_ALERT_DENY_WINDOW_SECONDS", "300").strip()
    try:
        return max(30.0, float(raw))
    except ValueError:
        return 300.0


def send_alert(
    title: str,
    message: str,
    *,
    severity: str = "warning",
    fields: Optional[dict[str, Any]] = None,
    dedupe_key: Optional[str] = None,
) -> dict[str, Any]:
    key = dedupe_key or f"{severity}:{title}"
    if not shared_state.claim(_flag(f"alert:{key}"), _DEDUP_SECONDS):
        return {"status": "deduped"}

    url = webhook_url()
    if not url:
        logger.info("alert stub [%s] %s — %s", severity, title, message)
        return {"status": "stubbed"}

    payload = {
        "text": f"[{severity.upper()}] {title}: {message}",
        "severity": severity,
        "title": title,
        "message": message,
        "fields": fields or {},
        "service": "agentops-runtime",
    }
    try:
        with httpx.Client(timeout=10.0) as client:
            resp = client.post(url, json=payload)
        ok = 200 <= resp.status_code < 300
        if not ok:
            logger.warning("alert webhook HTTP %s: %s", resp.status_code, resp.text[:200])
        return {"status": "sent" if ok else "error", "http_status": resp.status_code}
    except Exception as exc:  # noqa: BLE001
        logger.exception("alert webhook failed")
        return {"status": "error", "detail": type(exc).__name__}


def maybe_alert_status(status_body: dict[str, Any]) -> None:
    """Fire when public status is degraded (deduped)."""
    if not rule_enabled("status"):
        return
    if status_body.get("status") == "ok":
        return
    checks = status_body.get("checks") or {}
    send_alert(
        "AgentOps status degraded",
        f"checks={checks}",
        severity="error",
        fields={"checks": checks, "version": status_body.get("version")},
        dedupe_key="status-degraded",
    )


def maybe_alert_usage(summary: Any) -> Optional[dict[str, Any]]:
    """Alert on plan soft-limit state transitions (ok→warn→grace→over)."""
    if not rule_enabled("usage"):
        return None
    tenant_id = str(getattr(summary, "tenant_id", "") or "")
    state = str(getattr(summary, "state", "ok") or "ok")
    if not tenant_id:
        return None
    # Every decision calls this; only touch the shared store when this server sees a change.
    with _SEEN_LOCK:
        if _SEEN_USAGE_STATE.get(tenant_id) == state:
            return None
        _SEEN_USAGE_STATE[tenant_id] = state
    prev = shared_state.swap(_flag(f"usage-state:{tenant_id}"), state, _USAGE_STATE_SECONDS) or "ok"
    if state == "ok" or prev == state:
        return None

    severity = {"warn": "warning", "grace": "warning", "over": "error"}.get(state, "warning")
    used = getattr(summary, "decisions", None)
    limit = getattr(summary, "monthly_limit", None)
    pct = getattr(summary, "used_pct", None)
    plan = getattr(summary, "plan_code", None)
    return send_alert(
        f"Usage {state}: {tenant_id}",
        f"plan={plan} used={used}/{limit} ({pct}%)",
        severity=severity,
        fields={
            "tenant_id": tenant_id,
            "state": state,
            "decisions": used,
            "monthly_limit": limit,
            "used_pct": pct,
            "plan_code": plan,
            "previous_state": prev,
        },
        dedupe_key=f"usage:{tenant_id}:{state}",
    )


def maybe_alert_deny_burst(tenant_id: str, *, status: str) -> Optional[dict[str, Any]]:
    """Alert when a tenant racks up many deny decisions in a short window."""
    if not rule_enabled("deny_burst"):
        return None
    if not tenant_id or (status or "").strip().lower() != "deny":
        return None

    window = deny_burst_window_seconds()
    threshold = deny_burst_threshold()
    burst_count = int(round(shared_state.hit(_counter(f"deny-burst:{tenant_id}"), window).estimate))
    if burst_count < threshold:
        return None
    # Further fires in this window collapse via send_alert dedupe.

    return send_alert(
        f"Deny burst: {tenant_id}",
        f"{burst_count} denies in {int(window)}s (threshold {threshold})",
        severity="warning",
        fields={
            "tenant_id": tenant_id,
            "deny_count": burst_count,
            "window_seconds": window,
            "threshold": threshold,
        },
        dedupe_key=f"deny-burst:{tenant_id}",
    )


def maybe_alert_billing(event_type: str, detail: Optional[dict[str, Any]] = None) -> Optional[dict[str, Any]]:
    """Alert on notable Stripe webhook outcomes."""
    if not rule_enabled("billing"):
        return None
    etype = (event_type or "").strip()
    if not etype:
        return None
    interesting = {
        "checkout.session.completed",
        "customer.subscription.updated",
        "customer.subscription.deleted",
        "invoice.payment_failed",
    }
    if etype not in interesting:
        return None
    severity = "error" if "failed" in etype or etype.endswith(".deleted") else "info"
    return send_alert(
        f"Billing event: {etype}",
        str(detail or {})[:500],
        severity=severity,
        fields={"event_type": etype, **(detail or {})},
        dedupe_key=f"billing:{etype}:{str((detail or {}).get('tenant_id') or (detail or {}).get('id') or '')}",
    )


def clear_alert_state() -> None:
    """Test helper: reset dedupe / usage / deny-burst state written by this process."""
    with _SEEN_LOCK:
        _SEEN_USAGE_STATE.clear()
        flags, counters = list(_TOUCHED_FLAGS), list(_TOUCHED_COUNTERS)
        _TOUCHED_FLAGS.clear()
        _TOUCHED_COUNTERS.clear()
    for key in flags:
        shared_state.take(key)
    for key in counters:
        shared_state.clear(key)
