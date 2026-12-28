"""Weekly digest email: what each tenant's agents did in the last 7 days.

AGENTOPS_DIGEST_EMAILS  "tenant-a=cto@a.com;risk@a.com, tenant-b=ops@b.com". Only tenants named
                        here get one. Needs AGENTOPS_SMTP_HOST.

Sent once per ISO week per tenant, on the first hourly maintenance run from Monday 08:00 UTC.
A shared claim makes sure several API servers send one email, not one each. Settings shows a
preview of the same text.
"""

from __future__ import annotations

import logging
import os
from datetime import datetime, timezone
from typing import Any, Optional

logger = logging.getLogger("agentops.notify.digest")

SEND_HOUR_UTC = 8


def recipients() -> dict[str, list[str]]:
    raw = os.getenv("AGENTOPS_DIGEST_EMAILS", "").strip()
    out: dict[str, list[str]] = {}
    for part in (p.strip() for p in raw.split(",") if p.strip()):
        tenant, sep, addrs = part.partition("=")
        if not sep or not tenant.strip() or tenant.strip() == "*":
            continue
        emails = [a.strip() for a in addrs.split(";") if "@" in a and "." in a.split("@")[-1]]
        if emails:
            out.setdefault(tenant.strip(), []).extend(emails)
    return out


def build(tenant_id: str, *, days: int = 7) -> dict[str, Any]:
    from app.guard import insights
    from app.guard.router import STORE
    from app.notify.email import public_base_url

    recent = STORE.recent(tenant_id, insights.SCAN_LIMIT)
    window = insights.in_window(recent, days)
    agents = insights.report_card(window, days)
    totals = {k: sum(a[k] for a in agents) for k in ("checks", "allowed", "approved", "blocked", "rejected", "waiting")}
    flagged = [a for a in agents if a["needs_attention"]]
    lines = [
        f"AgentOps weekly summary for {tenant_id} (last {days} days)",
        "",
        f"{totals['checks']} actions checked: {totals['allowed']} allowed, {totals['approved']} approved by people, "
        f"{totals['blocked']} blocked, {totals['rejected']} rejected, {totals['waiting']} waiting now.",
    ]
    if len(recent) >= insights.SCAN_LIMIT and len(window) == len(recent):
        lines.append(f"(Counted from the {insights.SCAN_LIMIT} most recent actions.)")
    lines.append("")
    if flagged:
        lines.append("Worth a look:")
        for a in flagged[:10]:
            lines.append(f"  - {a['agent_id']}: {'; '.join(a['needs_attention'])}")
        lines.append("")
    if agents:
        lines.append("By agent:")
        for a in agents[:20]:
            stopped = round(a["stopped_rate"] * 100)
            top = ", ".join(f"{t['action']} x{t['count']}" for t in a["top_blocked"]) or "nothing"
            llm = a.get("llm") or {}
            spend = ""
            if llm.get("reported"):
                spend = f" LLM: {llm['input_tokens'] + llm['output_tokens']:,} tokens"
                spend += f", ${llm['cost_usd']:.2f}." if llm.get("cost_usd") is not None else "."
            lines.append(f"  - {a['agent_id']}: {a['checks']} checks, {stopped}% stopped. Stopped most: {top}.{spend}")
    else:
        lines.append("No agent activity this week.")
    base = public_base_url()
    lines += ["", f"Details: {base}/#agents", f"Evidence pack: {base}/evidence"]
    subject = f"AgentOps weekly: {totals['checks']} actions, {totals['blocked'] + totals['rejected']} stopped"
    if flagged:
        subject += f", {len(flagged)} agent{'s' if len(flagged) != 1 else ''} to check"
    return {"tenant_id": tenant_id, "subject": subject, "text": "\n".join(lines), "totals": totals,
            "recipients": recipients().get(tenant_id, [])}


def _week(now: datetime) -> str:
    year, week, _ = now.isocalendar()
    return f"{year}-W{week:02d}"


def due(now: datetime) -> bool:
    """From Monday 08:00 UTC until the week ends; the claim keeps it to one send a week."""
    return now.weekday() > 0 or now.hour >= SEND_HOUR_UTC


def run_once(now: Optional[datetime] = None) -> list[str]:
    """Sends this week's digests that haven't gone yet. Returns the tenants sent to."""
    from app import shared_state
    from app.notify.email import email_configured, send_email
    from app.security import demo

    now = now or datetime.now(timezone.utc)
    mapping = recipients()
    if not mapping or not email_configured() or not due(now):
        return []
    sent = []
    for tenant_id, emails in mapping.items():
        if demo.is_demo_tenant(tenant_id):
            continue
        if not shared_state.claim(f"digest:{tenant_id}:{_week(now)}", 8 * 86400):
            continue
        try:
            d = build(tenant_id)
            for to in emails:
                send_email(to, d["subject"], d["text"])
            sent.append(tenant_id)
        except Exception as exc:  # noqa: BLE001
            logger.warning("weekly digest for %s failed: %s", tenant_id, type(exc).__name__)
    return sent
