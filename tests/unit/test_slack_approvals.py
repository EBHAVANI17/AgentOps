"""Slack approvals: config, signature checks, messages, and the full click-to-approve flow."""

from __future__ import annotations

import hashlib
import hmac
import json
import time
from types import SimpleNamespace
from urllib.parse import urlencode
from uuid import uuid4

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient

from app import live_ops
from app.guard import api_keys
from app.integrations import slack
from app.main import app

SECRET = "test-signing-secret"
client = TestClient(app)


# ---------------------------------------------------------------- config
def test_reviewers_parse_scope_and_casefold(monkeypatch, caplog):
    monkeypatch.setenv(
        "AGENTOPS_SLACK_REVIEWERS",
        "U0AAA=Alice@tenant-acme, U0BBB=bob@*, bad-entry, U0CCC=carol, x=y@t",
    )
    r = slack.reviewers()
    assert set(r) == {"U0AAA", "U0BBB"}
    assert r["U0AAA"].name == "alice" and r["U0AAA"].tenant == "tenant-acme"
    assert r["U0BBB"].tenant == "*"


def test_channels(monkeypatch):
    monkeypatch.setenv("AGENTOPS_SLACK_CHANNELS", "tenant-acme=C111,*=C999")
    assert slack.channel_for("tenant-acme") == "C111"
    assert slack.channel_for("other") == "C999"
    monkeypatch.setenv("AGENTOPS_SLACK_CHANNELS", "C555")
    assert slack.channel_for("anyone") == "C555"
    monkeypatch.setenv("AGENTOPS_SLACK_CHANNELS", "tenant-acme=C111")
    assert slack.channel_for("other") is None


# ---------------------------------------------------------------- signatures
def _sign(body: bytes, ts: int, secret: str = SECRET) -> str:
    return "v0=" + hmac.new(secret.encode(), b"v0:" + str(ts).encode() + b":" + body, hashlib.sha256).hexdigest()


def test_verify_signature(monkeypatch):
    monkeypatch.setenv("AGENTOPS_SLACK_SIGNING_SECRET", SECRET)
    body, ts = b"payload=%7B%7D", int(time.time())
    assert slack.verify_signature(body, str(ts), _sign(body, ts))
    assert not slack.verify_signature(body + b"x", str(ts), _sign(body, ts))  # tampered
    assert not slack.verify_signature(body, str(ts), _sign(body, ts, "other-secret"))
    old = ts - 600
    assert not slack.verify_signature(body, str(old), _sign(body, old))  # replayed
    assert not slack.verify_signature(body, "nan", "v0=00")
    monkeypatch.setenv("AGENTOPS_SLACK_SIGNING_SECRET", "")
    assert not slack.verify_signature(body, str(ts), _sign(body, ts))


# ---------------------------------------------------------------- messages
def _decision(**over):
    base = dict(agent_id="billing-bot", action="payments:refund", resource="order://A2", tenant_id="t1",
                reason="Needs approval <b>", payload="x" * 900, approval_id="appr-1", required_quorum=2,
                status="pending", approvers=[], rejected_by=None)
    base.update(over)
    return SimpleNamespace(**base)


def test_pending_message_buttons_only_when_clicks_can_be_verified(monkeypatch):
    monkeypatch.setenv("AGENTOPS_SLACK_SIGNING_SECRET", "")
    msg = slack.pending_message(_decision())
    assert not any(b["type"] == "actions" for b in msg["blocks"])
    monkeypatch.setenv("AGENTOPS_SLACK_SIGNING_SECRET", SECRET)
    monkeypatch.setenv("AGENTOPS_SLACK_REVIEWERS", "U0AAA=alice@t1")
    msg = slack.pending_message(_decision())
    actions = next(b for b in msg["blocks"] if b["type"] == "actions")
    assert [e["action_id"] for e in actions["elements"]] == [slack.APPROVE_ACTION, slack.REJECT_ACTION]
    text = json.dumps(msg)
    assert "&lt;b&gt;" in text and "<b>" not in text  # reason is escaped
    assert "x" * 501 not in text  # payload is cut


def test_console_link_only_for_https(monkeypatch):
    monkeypatch.setenv("AGENTOPS_PUBLIC_URL", "http://insecure.example")
    assert slack._console_link() is None
    monkeypatch.setenv("AGENTOPS_PUBLIC_URL", "https://agentops.example/")
    assert slack._console_link() == "https://agentops.example/#approvals"


def test_respond_only_to_slack_hosts(monkeypatch):
    calls = []

    class FakeClient:
        def __init__(self, **kw): pass
        def __enter__(self): return self
        def __exit__(self, *a): return False
        def post(self, url, **kw): calls.append(url)

    monkeypatch.setattr(slack.httpx, "Client", FakeClient)
    slack._respond("https://evil.example/hook", {"text": "x"})  # ignored
    slack._respond("https://hooks.slack.com.evil.example/x", {"text": "x"})  # ignored
    slack._respond("https://hooks.slack.com/actions/T/1/x", {"text": "x"})
    assert calls == ["https://hooks.slack.com/actions/T/1/x"]


# ---------------------------------------------------------------- full flow
# "auto" stores decisions and pending approvals in Postgres when one is reachable (as in
# production) and falls back to memory otherwise.
@pytest.fixture(params=["off", "auto"])
def slack_env(monkeypatch, request):
    monkeypatch.setenv("AGENTOPS_DASHBOARD_AUTH", "off")
    monkeypatch.setenv("AGENTOPS_GUARD_DURABLE", request.param)
    # Many requests from one test client; keep them out of the shared per-IP rate limit.
    monkeypatch.setenv("AGENTOPS_HTTP_RATE_LIMIT", "0")
    monkeypatch.setenv("AGENTOPS_GUARD_ARG_RULES", "")
    for name in ("AGENTOPS_GUARD_DENY", "AGENTOPS_GUARD_REQUIRE_APPROVAL", "AGENTOPS_GUARD_ALLOWED_REGIONS"):
        monkeypatch.delenv(name, raising=False)
    tenant = f"tenant-sl-{uuid4().hex[:6]}"
    key = api_keys.generate_key()
    monkeypatch.setenv("AGENTOPS_API_KEYS", api_keys.config_entry("bot", tenant, key, ("agent",)))
    monkeypatch.setenv("AGENTOPS_SLACK_BOT_TOKEN", "xoxb-test")
    monkeypatch.setenv("AGENTOPS_SLACK_CHANNELS", "C999")
    monkeypatch.setenv("AGENTOPS_SLACK_SIGNING_SECRET", SECRET)
    monkeypatch.setenv(
        "AGENTOPS_SLACK_REVIEWERS",
        f"U0ALICE=Alice@{tenant},U0BOB=bob@*,U0EVE=eve@tenant-other,U0BOT=billing-bot@*",
    )
    api_calls: list[tuple[str, dict]] = []
    responses: list[dict] = []

    def fake_api(method, body):
        api_calls.append((method, body))
        return {"ok": True, "channel": body.get("channel"), "ts": "1700000000.000100"}

    monkeypatch.setattr(slack, "_api", fake_api)
    monkeypatch.setattr(slack, "_respond", lambda url, body: responses.append(body))
    monkeypatch.setattr(slack, "_background", lambda fn, *args: fn(*args))
    return SimpleNamespace(key=key, tenant=tenant, api=api_calls, responses=responses)


def _check(env, **body) -> dict:
    payload = {"agent_id": "billing-bot", "action": "payments:refund", "risk": "high", **body}
    resp = client.post("/api/v1/guard/check", json=payload, headers={"Authorization": f"Bearer {env.key}"})
    assert resp.status_code == 200, resp.text
    return resp.json()


def _click(user: str, action_id: str, approval_id: str, *, secret: str = SECRET, ts=None):
    payload = {
        "type": "block_actions",
        "user": {"id": user},
        "response_url": "https://hooks.slack.com/actions/T/1/x",
        "actions": [{"action_id": action_id, "value": approval_id}],
    }
    body = urlencode({"payload": json.dumps(payload)}).encode()
    ts = ts or int(time.time())
    return client.post(
        "/api/v1/integrations/slack/interactions",
        content=body,
        headers={
            "Content-Type": "application/x-www-form-urlencoded",
            "X-Slack-Request-Timestamp": str(ts),
            "X-Slack-Signature": _sign(body, ts, secret),
        },
    )


def _last_text(env) -> str:
    return json.dumps(env.responses[-1])


def test_two_slack_reviewers_approve(slack_env):
    d = _check(slack_env)
    assert d["status"] == "pending"
    method, posted = slack_env.api[0]
    assert method == "chat.postMessage" and posted["channel"] == "C999"
    assert d["approval_id"] in json.dumps(posted)

    assert _click("U0ALICE", slack.APPROVE_ACTION, d["approval_id"]).status_code == 200
    assert "1 of 2 approvals (alice)" in _last_text(slack_env)

    # Same person again: refused, nothing changes.
    _click("U0ALICE", slack.APPROVE_ACTION, d["approval_id"])
    assert slack_env.responses[-1]["response_type"] == "ephemeral"
    assert "already submitted" in slack_env.responses[-1]["text"]

    _click("U0BOB", slack.APPROVE_ACTION, d["approval_id"])
    assert "Approved by" in _last_text(slack_env)
    got = client.get(f"/api/v1/guard/decisions/{d['decision_id']}", headers={"Authorization": f"Bearer {slack_env.key}"}).json()
    assert got["status"] == "allow" and set(got["approvers"]) == {"alice", "bob"}
    # The original message was also updated through chat.update.
    assert any(m == "chat.update" for m, _ in slack_env.api)


def test_reject_from_slack(slack_env):
    d = _check(slack_env)
    _click("U0BOB", slack.REJECT_ACTION, d["approval_id"])
    assert "Rejected by bob" in _last_text(slack_env)
    got = client.get(f"/api/v1/guard/decisions/{d['decision_id']}", headers={"Authorization": f"Bearer {slack_env.key}"}).json()
    assert got["status"] == "deny" and got["rejected_by"] == "bob"


def test_unknown_or_out_of_scope_users_cannot_approve(slack_env):
    d = _check(slack_env)
    _click("U0STRANGER", slack.APPROVE_ACTION, d["approval_id"])
    assert "not set up as an AgentOps reviewer" in slack_env.responses[-1]["text"]
    _click("U0EVE", slack.APPROVE_ACTION, d["approval_id"])  # reviewer for another tenant
    assert "not found" in slack_env.responses[-1]["text"]
    # The requesting agent's own name can't approve, even when mapped to a Slack user.
    _click("U0BOT", slack.APPROVE_ACTION, d["approval_id"])
    assert "cannot sign its own approval" in slack_env.responses[-1]["text"]
    assert live_ops.pending_approval_exists(d["approval_id"])  # still waiting


def test_bad_signature_and_not_configured(slack_env, monkeypatch):
    d = _check(slack_env)
    assert _click("U0ALICE", slack.APPROVE_ACTION, d["approval_id"], secret="wrong").status_code == 401
    old = int(time.time()) - 3600
    assert _click("U0ALICE", slack.APPROVE_ACTION, d["approval_id"], ts=old).status_code == 401
    monkeypatch.setenv("AGENTOPS_SLACK_SIGNING_SECRET", "")
    assert _click("U0ALICE", slack.APPROVE_ACTION, d["approval_id"]).status_code == 404
    assert live_ops.pending_approval_exists(d["approval_id"])


def test_nothing_posted_when_slack_is_off(slack_env, monkeypatch):
    monkeypatch.setenv("AGENTOPS_SLACK_BOT_TOKEN", "")
    _check(slack_env)
    assert slack_env.api == []


def test_allowed_actions_are_not_posted(slack_env):
    assert _check(slack_env, risk="normal", action="data:analyze")["status"] == "allow"
    assert slack_env.api == []


# ---------------------------------------------------------------- tenant check (console path too)
def test_sign_and_reject_refuse_other_tenants(slack_env):
    d = _check(slack_env)
    for fn in (live_ops.sign_pending, live_ops.reject_pending):
        with pytest.raises(HTTPException) as exc:
            fn(d["approval_id"], "mallory", tenant_id="tenant-other")
        assert exc.value.status_code == 404
    assert live_ops.pending_approval_exists(d["approval_id"])


# ---------------------------------------------------------------- agent-run plans
def _plan_run(env, steps=None):
    from app.guard import runs

    runs.use_backend(None)
    h = {"Authorization": f"Bearer {env.key}"}
    run = client.post("/api/v1/guard/runs", json={"agent_id": "billing-bot", "goal": "Refund <A2>"}, headers=h).json()
    r = client.post(
        f"/api/v1/guard/runs/{run['run_id']}/plan",
        json={"agent_id": "billing-bot", "steps": steps or [{"action": "payments:refund", "resource": "order://A2"}]},
        headers=h,
    )
    assert r.status_code == 200, r.text
    return run["run_id"]


def _plan_value(env, run_id: str, version: int = 1) -> str:
    return f"{env.tenant}|{run_id}|{version}"


def test_plan_is_posted_and_approved_from_slack(slack_env):
    run_id = _plan_run(slack_env)
    method, posted = slack_env.api[-1]
    text = json.dumps(posted)
    assert method == "chat.postMessage" and "Plan approval needed" in text
    assert slack.PLAN_APPROVE_ACTION in text and "payments:refund" in text and "&lt;A2&gt;" in text

    assert _click("U0BOT", slack.PLAN_APPROVE_ACTION, _plan_value(slack_env, run_id)).status_code == 200
    assert "can't approve its own plan" in _last_text(slack_env)  # the run's own agent
    _click("U0ALICE", slack.PLAN_APPROVE_ACTION, _plan_value(slack_env, run_id))
    assert "1 of 2 approvals" in _last_text(slack_env)
    _click("U0ALICE", slack.PLAN_APPROVE_ACTION, _plan_value(slack_env, run_id))
    assert "already approved" in _last_text(slack_env)
    _click("U0BOB", slack.PLAN_APPROVE_ACTION, _plan_value(slack_env, run_id))
    assert "Plan approved by alice, bob" in _last_text(slack_env)

    from app.guard import runs

    run = runs.get(slack_env.tenant, run_id)
    assert run.plan_status == "approved"
    records = [json.loads(v) for v in run.plan_signatures.values()]
    assert {r["channel"] for r in records} == {"slack"}


def test_plan_rejected_from_slack_and_scope_checked(slack_env):
    run_id = _plan_run(slack_env)
    _click("U0EVE", slack.PLAN_APPROVE_ACTION, _plan_value(slack_env, run_id))
    assert "can't review runs of this tenant" in _last_text(slack_env)
    _click("U0NOBODY", slack.PLAN_APPROVE_ACTION, _plan_value(slack_env, run_id))
    assert "not set up as an AgentOps reviewer" in _last_text(slack_env)
    _click("U0ALICE", slack.PLAN_APPROVE_ACTION, "garbage")
    assert "not valid" in _last_text(slack_env)
    _click("U0ALICE", slack.PLAN_REJECT_ACTION, _plan_value(slack_env, run_id))
    assert "Plan rejected by alice" in _last_text(slack_env)


def test_old_plan_message_cannot_approve_a_new_plan(slack_env):
    from app.guard import runs

    run_id = _plan_run(slack_env)
    h = {"Authorization": f"Bearer {slack_env.key}"}
    client.post(
        f"/api/v1/guard/runs/{run_id}/plan",
        json={"agent_id": "billing-bot", "steps": [{"action": "payments:refund", "max_times": 50}]},
        headers=h,
    )
    _click("U0ALICE", slack.PLAN_APPROVE_ACTION, _plan_value(slack_env, run_id, 1))
    assert "plan changed" in _last_text(slack_env)
    assert runs.get(slack_env.tenant, run_id).plan_signatures == {}


def test_console_plan_decision_updates_the_slack_message(slack_env):
    run_id = _plan_run(slack_env)
    for who in ("alice", "bob"):
        r = client.post(
            f"/api/v1/guard/console/runs/{run_id}/plan/approve",
            params={"tenant_id": slack_env.tenant},
            json={"approver_id": who},
        )
        assert r.status_code == 200
    updates = [b for m, b in slack_env.api if m == "chat.update"]
    assert updates and "Plan approved by alice, bob" in json.dumps(updates[-1])
