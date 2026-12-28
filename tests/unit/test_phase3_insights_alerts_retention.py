"""Phase 3: agent report card, policy what-if, approval alerts, retention, audit export and
verifier, and the forgot-password flow."""

from __future__ import annotations

import json
import uuid
from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient

from app import shared_state
from app.guard import insights
from app.guard.store import Decision
from app.security import operator_auth

ORIGIN = {"Origin": "http://testserver"}


def _d(i, agent, action, status, *, days_ago=0, blocked_by=None, approvers=(), rejected_by=None, reason=""):
    d = Decision(f"d{i}", "t", "k", agent, "sdk", action, "r", "", False, status, reason, "tr")
    d.created_at = (datetime.now(timezone.utc) - timedelta(days=days_ago)).isoformat()
    d.blocked_by, d.approvers, d.rejected_by = blocked_by, list(approvers), rejected_by
    return d


# ----------------------------------------------------------------------
# Report card and what-if (pure)
# ----------------------------------------------------------------------
def test_report_card_counts_and_flags():
    ds = [_d(i, "bot", "db:drop", "deny", blocked_by="Governance Policy Check") for i in range(4)]
    ds += [_d(10 + i, "bot", "crm:lookup", "allow") for i in range(4)]
    ds += [_d(20, "bot", "payments:refund", "allow", approvers=["ann", "bo"])]
    ds += [_d(21, "quiet", "crm:lookup", "allow", days_ago=2)]
    rows = insights.report_card(insights.in_window(ds, 7), 7)
    bot = rows[0]
    assert bot["agent_id"] == "bot" and bot["checks"] == 9
    assert (bot["allowed"], bot["approved"], bot["blocked"]) == (4, 1, 4)
    assert bot["top_blocked"][0] == {"action": "db:drop", "by": "Governance Policy Check", "count": 4}
    assert bot["needs_attention"] and "44%" in bot["needs_attention"][0]
    assert len(bot["trend"]) == 7 and bot["trend"][-1]["checks"] == 9 and bot["trend"][-1]["blocked"] == 4
    quiet = rows[1]
    assert quiet["needs_attention"] == [] and quiet["trend"][-3]["checks"] == 1


def test_in_window_drops_old_decisions():
    ds = [_d(1, "a", "x:y", "allow", days_ago=1), _d(2, "a", "x:y", "allow", days_ago=10)]
    assert [d.decision_id for d in insights.in_window(ds, 7)] == ["d1"]


def test_what_if_block_hold_release():
    ds = [
        _d(1, "a", "crm:export", "allow"),
        _d(2, "a", "crm:export", "allow"),
        _d(3, "b", "payments:refund", "allow"),
        _d(4, "b", "payments:refund", "allow", approvers=["ann"]),  # already approved: no change
        _d(5, "c", "shell:rm", "deny", blocked_by="Governance Policy Check"),
        _d(6, "c", "kb:read", "allow"),
    ]
    r = insights.what_if(ds, current_deny=["shell:"], current_approval=[],
                         new_deny=["crm:export"], new_approval=["payments:"])
    assert r["would_block"] == 2 and r["block"][0]["action"] == "crm:export" and r["block"][0]["agents"] == ["a"]
    assert r["would_hold"] == 1
    assert r["would_release"] == 1 and r["release"][0]["rule"] == "shell:"
    assert r["replayed"] == 6 and "arguments" in r["note"]


def test_what_if_no_change_for_same_policy():
    ds = [_d(1, "a", "shell:rm", "deny", blocked_by="Governance Policy Check"), _d(2, "a", "kb:read", "allow")]
    r = insights.what_if(ds, current_deny=["shell:"], current_approval=["critical:"],
                         new_deny=["shell:"], new_approval=["critical:"])
    assert (r["would_block"], r["would_hold"], r["would_release"]) == (0, 0, 0)


# ----------------------------------------------------------------------
# Console endpoints
# ----------------------------------------------------------------------
@pytest.fixture()
def admin(monkeypatch):
    tenant = f"tenant-p3-{uuid.uuid4().hex[:8]}"
    monkeypatch.setenv("AGENTOPS_DASHBOARD_AUTH", "on")
    monkeypatch.setenv("AGENTOPS_DASHBOARD_SESSION_SECRET", "s" * 40)
    monkeypatch.setenv("AGENTOPS_DASHBOARD_COOKIE_SECURE", "off")
    monkeypatch.setenv("AGENTOPS_DASHBOARD_USERS", "ann:" + operator_auth.hash_password("correct-horse-battery"))
    monkeypatch.setenv("AGENTOPS_DASHBOARD_USER_TENANTS", f"ann:{tenant}")
    monkeypatch.setenv("AGENTOPS_SLACK_CHANNELS", "")
    shared_state.use_backend(None)
    shared_state.clear("http:ip:testclient")
    operator_auth.reset_login_throttle()
    from app.main import app
    from app.security import demo

    monkeypatch.setenv("AGENTOPS_DEMO_LOGIN", "on")
    monkeypatch.setenv("AGENTOPS_DEMO_TENANT", tenant)  # reuse the demo's sample activity
    demo.seed(force=True)
    monkeypatch.setenv("AGENTOPS_DEMO_TENANT", "demo-bank")

    c = TestClient(app, base_url="http://testserver")
    r = c.post("/api/v1/console/login", json={"username": "ann", "password": "correct-horse-battery"}, headers=ORIGIN)
    assert r.status_code == 200, r.text
    return c, tenant


def test_agent_report_endpoint(admin):
    c, _ = admin
    r = c.get("/api/v1/guard/console/agents/report?days=7")
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["decisions"] > 0 and body["agents"]
    support = next(a for a in body["agents"] if a["agent_id"] == "support-agent")
    assert support["blocked"] >= 1 and support["needs_attention"]


def test_what_if_endpoint(admin):
    c, _ = admin
    r = c.post("/api/v1/guard/console/policy/what-if", headers=ORIGIN,
               json={"deny_prefixes": ["crm:"], "approval_required_prefixes": [], "days": 7})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["would_block"] >= 1 and any(x["action"].startswith("crm:") for x in body["block"])
    # Nothing was saved.
    assert "crm:" not in c.get("/api/v1/guard/console/policy").json()["deny_prefixes"]


def test_what_if_refused_for_demo_viewer(admin):
    c, _ = admin
    c.post("/api/v1/console/logout", headers=ORIGIN)
    c.post("/api/v1/console/demo-login", headers=ORIGIN)
    r = c.post("/api/v1/guard/console/policy/what-if", headers=ORIGIN, json={"deny_prefixes": ["x:"]})
    assert r.status_code == 403


def test_audit_export_verifies_offline(admin):
    c, tenant = admin
    r = c.get("/api/v1/guard/console/audit/export")
    assert r.status_code == 200 and "attachment" in r.headers["content-disposition"]
    data = r.json()
    assert data["tenant_id"] == tenant and data["entries"] and "data" not in data["entries"][0]
    from scripts.verify_audit_chain import verify

    ok, message = verify(data["entries"], data["checkpoint"])
    assert ok, message
    tampered = json.loads(json.dumps(data["entries"]))
    tampered[0]["body"] = tampered[0]["body"].replace("}", ',"x":1}', 1)
    assert verify(tampered, data["checkpoint"])[0] is False


def test_retention_status_endpoint(admin, monkeypatch):
    c, _ = admin
    monkeypatch.setenv("AGENTOPS_RETENTION_DAYS", "90")
    body = c.get("/api/v1/guard/console/retention").json()
    assert body["days"] == 90 and body["kept_forever"]


def test_verify_page_is_public():
    from app.main import app

    r = TestClient(app).get("/verify")
    assert r.status_code == 200 and "Verify an audit log" in r.text
    assert "crypto.subtle" in r.text  # checked in the browser, nothing uploaded


# ----------------------------------------------------------------------
# Approval alerts
# ----------------------------------------------------------------------
def test_recipients_parsing(monkeypatch):
    from app.notify import approvals

    monkeypatch.setenv("AGENTOPS_APPROVAL_EMAILS", "acme=a@acme.com;b@acme.com, *=sec@example.com, bad=nope")
    assert approvals.recipients_for("acme") == ["a@acme.com", "b@acme.com"]
    assert approvals.recipients_for("other") == ["sec@example.com"]
    monkeypatch.setenv("AGENTOPS_APPROVAL_EMAILS", "ops@x.io")
    assert approvals.recipients_for("anyone") == ["ops@x.io"]
    monkeypatch.setenv("AGENTOPS_DEMO_LOGIN", "on")
    monkeypatch.setenv("AGENTOPS_DEMO_TENANT", "demo-bank")
    assert approvals.recipients_for("demo-bank") == []


def _pending():
    d = _d(1, "support-agent", "payments:refund", "pending", reason="Needs two reviewers.")
    d.tenant_id, d.approval_id, d.required_quorum, d.payload = "acme", "ap-1", 2, "SECRET PAYLOAD"
    return d


def test_webhook_is_signed_and_has_no_payload(monkeypatch):
    import hashlib
    import hmac

    import httpx

    from app.notify import approvals

    sent = {}

    def handler(request: httpx.Request) -> httpx.Response:
        sent["body"], sent["headers"] = request.content, request.headers
        return httpx.Response(204)

    real_client = httpx.Client
    monkeypatch.setattr(httpx, "Client", lambda **kw: real_client(transport=httpx.MockTransport(handler), **kw))
    monkeypatch.setenv("AGENTOPS_APPROVAL_WEBHOOK_URL", "https://hooks.example.com/agentops")
    monkeypatch.setenv("AGENTOPS_APPROVAL_WEBHOOK_SECRET", "whsec-test")
    out = approvals._post_webhook("approval.pending", _pending())  # noqa: SLF001
    assert out == {"status": "sent", "http_status": 204}
    body = json.loads(sent["body"])
    assert body["event"] == "approval.pending" and body["action"] == "payments:refund"
    assert "SECRET PAYLOAD" not in sent["body"].decode() and body["console_url"].endswith("/#approvals")
    t, v1 = (p.split("=", 1)[1] for p in sent["headers"]["x-agentops-signature"].split(","))
    expected = hmac.new(b"whsec-test", f"{t}.".encode() + sent["body"], hashlib.sha256).hexdigest()
    assert hmac.compare_digest(v1, expected)


def test_pending_email(monkeypatch):
    from app.notify import approvals, email

    mails = []
    monkeypatch.setattr(email, "send_email", lambda to, subject, text, **kw: mails.append((to, subject, text)) or {"status": "stubbed"})
    monkeypatch.setenv("AGENTOPS_APPROVAL_EMAILS", "acme=lead@acme.com")
    approvals._email_pending(_pending())  # noqa: SLF001
    (to, subject, text), = mails
    assert to == "lead@acme.com" and "payments:refund" in subject and "#approvals" in text
    assert "SECRET PAYLOAD" not in text


def test_notify_pending_does_nothing_when_unconfigured(monkeypatch):
    from app.notify import approvals

    monkeypatch.delenv("AGENTOPS_APPROVAL_WEBHOOK_URL", raising=False)
    monkeypatch.delenv("AGENTOPS_APPROVAL_EMAILS", raising=False)
    started = []
    monkeypatch.setattr(approvals, "_run", lambda *a: started.append(a))
    approvals.notify_pending(_pending())
    approvals.notify_resolved(_pending())
    assert started == []


# ----------------------------------------------------------------------
# Retention
# ----------------------------------------------------------------------
@pytest.mark.parametrize("raw,days", [("", 0), ("0", 0), ("abc", 0), ("90", 90), ("5", 30), ("99999", 3650)])
def test_retention_days(monkeypatch, raw, days):
    from app import retention

    monkeypatch.setenv("AGENTOPS_RETENTION_DAYS", raw)
    assert retention.retention_days() == days


def test_retention_off_does_nothing(monkeypatch):
    from app import retention

    monkeypatch.delenv("AGENTOPS_RETENTION_DAYS", raising=False)
    assert retention.run_once() is None
    with pytest.raises(ValueError):
        retention.purge(7)


def test_retention_purge_postgres():
    import sqlalchemy as sa

    from app import retention
    from app.db.session import admin_session

    try:
        with admin_session() as s:
            s.execute(sa.text("SELECT 1 FROM pg_proc WHERE proname = 'fn_guard_retention_purge'")).one()
    except Exception as exc:  # noqa: BLE001
        pytest.skip(f"needs Postgres with migrations: {exc}")
    tenant = f"tenant-ret-{uuid.uuid4().hex[:8]}"
    ins = sa.text(
        "INSERT INTO public.guard_decisions (decision_id, tenant_id, key_label, agent_id, action, status, created_at) "
        "VALUES (:id, :t, 'k', 'a', 'x:y', :st, now() - make_interval(days => :age))"
    )
    with admin_session() as s:
        s.execute(sa.text("SET LOCAL ROLE agentops_db_owner"))
        for did, st, age in (("old-allow", "allow", 400), ("old-pending", "pending", 400), ("new-allow", "allow", 1)):
            s.execute(ins, {"id": f"{tenant}-{did}", "t": tenant, "st": st, "age": age})
    assert retention.purge(365, dry_run=True)["counts"]["decisions"] >= 1
    retention.purge(365)
    with admin_session() as s:
        s.execute(sa.text("SET LOCAL ROLE agentops_db_owner"))
        left = {r[0] for r in s.execute(sa.text("SELECT decision_id FROM public.guard_decisions WHERE tenant_id = :t"), {"t": tenant})}
    assert left == {f"{tenant}-old-pending", f"{tenant}-new-allow"}
    assert retention.status()["last_run"]["days"] == 365


# ----------------------------------------------------------------------
# Forgot password
# ----------------------------------------------------------------------
def test_login_page_has_forgot_and_reset_forms():
    from app.main import app

    html = TestClient(app).get("/login").text
    assert 'id="forgot-form"' in html and 'id="reset-form"' in html and "password-reset/confirm" in html


def test_reset_request_without_database_is_generic(monkeypatch):
    from app.security import password_reset, tenancy

    def boom(_):
        raise RuntimeError("Runtime database credentials are not configured.")

    monkeypatch.setattr(tenancy, "lookup_operator", boom)
    shared_state.clear("pwreset-ip:unknown")
    shared_state.clear(f"pwreset-user:nobody-{uuid.uuid4().hex[:6]}")
    out = password_reset.request_reset(f"nobody-{uuid.uuid4().hex[:6]}")
    assert out == {"ok": True, "detail": "If that account exists, a reset token was issued."}


def test_reset_email_contains_one_time_link(monkeypatch):
    from sqlalchemy import text

    from app.notify import email
    from app.security.operator_auth import hash_password
    from app.security.password_reset import request_reset
    from app.security.tenancy import ensure_tenant, upsert_console_user

    try:
        from app.db.config import create_migrator_engine

        with create_migrator_engine().begin() as conn:
            conn.execute(text("SET LOCAL ROLE agentops_db_owner"))
            conn.execute(text("SELECT 1 FROM public.password_reset_tokens WHERE false"))
    except Exception as exc:  # noqa: BLE001
        pytest.skip(f"needs Postgres: {exc}")
    mails = []
    monkeypatch.setattr(email, "send_email", lambda to, subject, body, **kw: mails.append(body) or {"status": "stubbed"})
    monkeypatch.setenv("AGENTOPS_PUBLIC_URL", "https://agentops.example.com")
    monkeypatch.setenv("AGENTOPS_PASSWORD_RESET_NOTIFY_EMAIL", "it@example.com")
    tid, user = f"tenant-fp-{uuid.uuid4().hex[:8]}", f"fp{uuid.uuid4().hex[:8]}"
    ensure_tenant(tid)
    upsert_console_user(user, hash_password("old-password-12"), tenant_id=tid, role="admin")
    out = request_reset(user, client_ip=f"ip-{uuid.uuid4().hex[:6]}")
    assert "token" not in out
    (body,) = mails
    assert "https://agentops.example.com/login?reset=" in body


def test_report_card_totals_llm_usage():
    a = _d(1, "bot", "llm:answer", "allow")
    a.result = {"status": "succeeded", "usage": {"model": "m1", "input_tokens": 1000, "output_tokens": 200, "cost_usd": 0.01}}
    b = _d(2, "bot", "llm:answer", "allow")
    b.result = {"status": "succeeded", "usage": {"model": "m1", "input_tokens": 500, "output_tokens": 100}}
    c = _d(3, "bot", "crm:lookup", "allow")
    (row,) = insights.report_card([a, b, c], 7)
    assert row["llm"] == {"reported": 2, "input_tokens": 1500, "output_tokens": 300, "cost_usd": 0.01, "models": {"m1": 2}}
    (row2,) = insights.report_card([c], 7)
    assert row2["llm"]["reported"] == 0 and row2["llm"]["cost_usd"] is None
