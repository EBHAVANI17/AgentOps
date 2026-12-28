"""Read-only views over past decisions: the agent report card and the policy "what if" preview.

Both work on decisions already stored (at most the 500 most recent in the period) and say so
when they were capped. Neither changes anything.
"""

from __future__ import annotations

from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
from typing import Any, Iterable, Optional, Sequence

SCAN_LIMIT = 500
# A report card flags an agent for a look when at least this share of its actions is blocked...
ATTENTION_BLOCK_RATE = 0.2
# ...and it made at least this many checks (one blocked call out of two says little).
ATTENTION_MIN_CHECKS = 5


def _parse(ts: Any) -> Optional[datetime]:
    from app.guard.store import _parse_iso

    return _parse_iso(ts)


def in_window(decisions: Iterable[Any], days: int, now: Optional[datetime] = None) -> list[Any]:
    since = (now or datetime.now(timezone.utc)) - timedelta(days=days)
    return [d for d in decisions if (_parse(d.created_at) or since) >= since]


# ----------------------------------------------------------------------
# Agent report card
# ----------------------------------------------------------------------
def _outcome(d: Any) -> str:
    if d.rejected_by:
        return "rejected"
    if d.status == "allow" and d.approvers:
        return "approved"
    return {"allow": "allowed", "deny": "blocked", "pending": "waiting", "expired": "expired"}.get(d.status, d.status)


def report_card(decisions: Sequence[Any], days: int, now: Optional[datetime] = None) -> list[dict[str, Any]]:
    """One row per agent: what it tried, how often it was stopped, and the daily trend."""
    now = now or datetime.now(timezone.utc)
    day0 = (now - timedelta(days=days - 1)).date()
    by_agent: dict[str, list[Any]] = defaultdict(list)
    for d in decisions:
        by_agent[d.agent_id or "unknown"].append(d)

    rows = []
    for agent, items in by_agent.items():
        outcomes = Counter(_outcome(d) for d in items)
        total = len(items)
        blocked = outcomes.get("blocked", 0) + outcomes.get("rejected", 0)
        trend = [{"day": (day0 + timedelta(days=i)).isoformat(), "checks": 0, "blocked": 0} for i in range(days)]
        index = {t["day"]: t for t in trend}
        for d in items:
            ts = _parse(d.created_at)
            slot = index.get(ts.date().isoformat()) if ts else None
            if slot is not None:
                slot["checks"] += 1
                slot["blocked"] += 1 if _outcome(d) in {"blocked", "rejected"} else 0
        stopped = Counter((d.action, (d.blocked_by or "")) for d in items if _outcome(d) in {"blocked", "rejected"})
        top_blocked = [
            {"action": a, "by": by or "people", "count": n} for (a, by), n in stopped.most_common(3)
        ]
        loops = sum(1 for d in items if (d.blocked_by or "") == "run" and "Loop" in (d.reason or ""))
        attention = []
        rate = blocked / total if total else 0.0
        if total >= ATTENTION_MIN_CHECKS and rate >= ATTENTION_BLOCK_RATE:
            attention.append(f"{round(rate * 100)}% of its actions were stopped")
        if loops:
            attention.append(f"stuck in a loop {loops} time{'s' if loops != 1 else ''}")
        if any((d.blocked_by or "") == "dlp" for d in items):
            attention.append("tried to send data somewhere not approved")
        if any(v.startswith("injection") for d in items for v in d.violations):
            attention.append("received a prompt-injection attempt")
        usage = _usage(items)
        rows.append({
            "agent_id": agent,
            "llm": usage,
            "checks": total,
            "allowed": outcomes.get("allowed", 0),
            "approved": outcomes.get("approved", 0),
            "blocked": outcomes.get("blocked", 0),
            "rejected": outcomes.get("rejected", 0),
            "waiting": outcomes.get("waiting", 0),
            "expired": outcomes.get("expired", 0),
            "stopped_rate": round(rate, 3),
            "actions": dict(Counter(d.action for d in items).most_common(5)),
            "top_blocked": top_blocked,
            "trend": trend,
            "last_seen": max((d.created_at for d in items), default=None),
            "needs_attention": attention,
        })
    rows.sort(key=lambda r: (-len(r["needs_attention"]), -r["stopped_rate"], -r["checks"], r["agent_id"]))
    return rows


def _usage(items: Sequence[Any]) -> dict[str, Any]:
    """Totals of the LLM usage agents reported with their results (POST .../result "usage")."""
    tin = tout = 0
    cost = 0.0
    priced = reported = 0
    models: Counter = Counter()
    for d in items:
        u = (d.result or {}).get("usage") if isinstance(d.result, dict) else None
        if not u:
            continue
        reported += 1
        tin += int(u.get("input_tokens") or 0)
        tout += int(u.get("output_tokens") or 0)
        if u.get("cost_usd") is not None:
            cost += float(u["cost_usd"])
            priced += 1
        if u.get("model"):
            models[u["model"]] += 1
    return {
        "reported": reported,
        "input_tokens": tin,
        "output_tokens": tout,
        "cost_usd": round(cost, 6) if priced else None,
        "models": dict(models.most_common(3)),
    }


# ----------------------------------------------------------------------
# Policy "what if"
# ----------------------------------------------------------------------
def _match(action: str, prefixes: Sequence[str]) -> Optional[str]:
    for p in prefixes:
        if p and action.startswith(p):
            return p
    return None


def what_if(
    decisions: Sequence[Any],
    *,
    current_deny: Sequence[str],
    current_approval: Sequence[str],
    new_deny: Sequence[str],
    new_approval: Sequence[str],
) -> dict[str, Any]:
    """Replays the action-prefix rules of a draft policy over past decisions.

    Only the prefix rules are replayed: arguments are not stored (only a digest), so argument
    rules, personal-data and data-loss checks can't be re-run on old traffic.
    """
    changes: dict[str, dict[str, dict[str, Any]]] = {"block": {}, "hold": {}, "release": {}}

    def note(kind: str, d: Any, prefix: str) -> None:
        row = changes[kind].setdefault(d.action, {"action": d.action, "rule": prefix, "count": 0,
                                                  "agents": set(), "example": d.decision_id})
        row["count"] += 1
        row["agents"].add(d.agent_id)

    for d in decisions:
        new_d = _match(d.action, new_deny)
        old_d = _match(d.action, current_deny)
        new_a = None if new_d else _match(d.action, new_approval)
        old_a = None if old_d else _match(d.action, current_approval)
        if new_d and not old_d and d.status != "deny":
            note("block", d, new_d)
        elif new_a and not old_a and d.status == "allow" and not d.approvers:
            note("hold", d, new_a)
        elif old_d and not new_d and d.status == "deny" and (d.blocked_by or "").lower().startswith("governance"):
            # Was blocked by a prefix rule the draft drops. Other checks could still block it.
            note("release", d, old_d)

    def out(kind: str) -> list[dict[str, Any]]:
        rows = sorted(changes[kind].values(), key=lambda r: -r["count"])
        return [{**r, "agents": sorted(r["agents"])} for r in rows]

    block, hold, release = out("block"), out("hold"), out("release")
    return {
        "would_block": sum(r["count"] for r in block),
        "would_hold": sum(r["count"] for r in hold),
        "would_release": sum(r["count"] for r in release),
        "block": block,
        "hold": hold,
        "release": release,
        "replayed": len(decisions),
        "note": "Only action-prefix rules are replayed. Argument rules, personal-data and data-loss "
                "checks need the original arguments, which AgentOps does not keep.",
    }
