"""One-click demo login: off by default, read-only, scoped to the demo tenant."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app import shared_state
from app.security import demo, operator_auth

ORIGIN = {"Origin": "http://testserver"}


@pytest.fixture()
def client(monkeypatch):
    monkeypatch.setenv("AGENTOPS_DASHBOARD_AUTH", "on")
    monkeypatch.setenv("AGENTOPS_DASHBOARD_SESSION_SECRET", "s" * 40)
    monkeypatch.setenv("AGENTOPS_DASHBOARD_COOKIE_SECURE", "off")
    monkeypatch.setenv("AGENTOPS_DASHBOARD_USERS", "admin:" + operator_auth.hash_password("correct-horse-battery"))
    monkeypatch.setenv("AGENTOPS_DEMO_LOGIN", "on")
    monkeypatch.setenv("AGENTOPS_DEMO_TENANT", "demo-test")
    monkeypatch.setattr(demo, "seed", lambda force=False: False)  # keep tests fast; seed is tested below
    shared_state.use_backend(None)
    _clear_counters()
    from app.main import app

    yield TestClient(app, base_url="http://testserver")
    _clear_counters()


def _clear_counters() -> None:
    # With Postgres configured these counters outlast a test run; start each test clean.
    for key in ("demo-login:testclient", "demo-run:testclient", "http:ip:testclient"):
        shared_state.clear(key)


def _demo(client):
    r = client.post("/api/v1/console/demo-login", headers=ORIGIN)
    assert r.status_code == 200, r.text
    return r


def test_off_by_default(client, monkeypatch):
    monkeypatch.delenv("AGENTOPS_DEMO_LOGIN")
    assert client.get("/api/v1/console/demo").json() == {"enabled": False}
    assert client.post("/api/v1/console/demo-login", headers=ORIGIN).status_code == 404


def test_demo_login_signs_in_read_only_to_demo_tenant(client):
    assert client.get("/api/v1/console/demo").json() == {"enabled": True}
    body = _demo(client).json()
    assert body["tenant_id"] == "demo-test" and body["role"] == "viewer" and body["demo"] is True
    me = client.get("/api/v1/console/me").json()
    assert me["username"] == "demo" and me["tenant_id"] == "demo-test" and me["demo"] is True


def test_session_is_short(client):
    assert _demo(client).json()["expires_in"] == 120 * 60


def test_cross_site_refused(client):
    r = client.post("/api/v1/console/demo-login", headers={"Origin": "https://evil.example"})
    assert r.status_code == 403


@pytest.mark.parametrize(
    "method,path,body",
    [
        ("put", "/api/v1/guard/console/policy", {"mode": "enforce"}),
        ("post", "/api/v1/guard/console/keys", {"label": "x"}),
        ("post", "/api/v1/guard/console/invites", {"email": "a@b.co"}),
        ("post", "/api/v1/guard/console/runs/run-x/plan/approve", {}),
        ("post", "/api/v1/guard/console/runs/run-x/stop", {}),
        ("post", "/api/v1/live/approvals/x/sign", {"approver_id": "a"}),
        ("post", "/api/v1/guard/console/policy/injection/test", {"text": "hi"}),
    ],
)
def test_demo_cannot_change_anything(client, method, path, body):
    _demo(client)
    r = getattr(client, method)(path, json=body, headers=ORIGIN)
    assert r.status_code == 403
    assert "read-only demo" in r.json()["detail"]


def test_demo_may_run_the_red_team_test(client):
    assert _demo(client).status_code == 200
    r = client.post("/api/v1/guard/console/redteam", json={}, headers=ORIGIN)
    assert r.status_code == 200 and r.json()["tenant_id"] == demo.tenant()
    assert client.post("/api/v1/guard/console/redteam", json={}, headers={"Origin": "https://evil.example"}).status_code == 403


def test_demo_cannot_read_other_tenants(client):
    _demo(client)
    assert client.get("/api/v1/guard/console/runs?tenant_id=acme").status_code == 404
    assert client.get("/api/v1/guard/console/export").status_code == 403


def test_playground_is_forced_into_demo_tenant(client):
    _demo(client)
    r = client.post("/api/v1/live/run", json={"tenant_id": "acme", "user_input": "hello"}, headers=ORIGIN)
    assert r.status_code == 200
    run_id = r.json()["run_id"]
    from app import live_ops

    assert live_ops.get_run_request(run_id)["tenant_id"] == "demo-test"


def test_turning_demo_off_ends_sessions(client, monkeypatch):
    _demo(client)
    monkeypatch.setenv("AGENTOPS_DEMO_LOGIN", "off")
    assert client.get("/api/v1/console/me").json()["username"] is None
    assert client.get("/api/v1/guard/console/activity").status_code == 401


def test_forged_demo_session_for_another_user_is_rejected(client):
    token, _ = operator_auth.issue_session(
        "admin", password_hash=demo.session_marker(), tenant_id="acme", role="admin", source="demo"
    )
    client.cookies.set(operator_auth.SESSION_COOKIE, token)
    assert client.get("/api/v1/console/me").json()["username"] is None


def test_demo_tenant_never_posts_to_slack(monkeypatch):
    from app.integrations import slack

    monkeypatch.setenv("AGENTOPS_DEMO_LOGIN", "on")
    monkeypatch.setenv("AGENTOPS_DEMO_TENANT", "demo-test")
    monkeypatch.setenv("AGENTOPS_SLACK_CHANNELS", "C123")
    assert slack.channel_for("demo-test") is None
    assert slack.channel_for("acme") == "C123"


def test_demo_policy_applies_only_to_demo_tenant(monkeypatch):
    from app.guard.policy_store import get_tenant_policy

    monkeypatch.setenv("AGENTOPS_DEMO_LOGIN", "on")
    monkeypatch.setenv("AGENTOPS_DEMO_TENANT", "demo-test")
    p = get_tenant_policy("demo-test")
    assert p.source == "demo" and p.dlp.mode == "block" and p.pii.mode == "redact"
    assert get_tenant_policy("acme").source != "demo"


def test_seed_creates_sample_activity(monkeypatch):
    from app.guard import runs
    from app.guard.router import STORE

    monkeypatch.setenv("AGENTOPS_DEMO_LOGIN", "on")
    import uuid

    tenant = f"demo-seed-{uuid.uuid4().hex[:8]}"  # the 15-minute seed claim outlives a test run
    monkeypatch.setenv("AGENTOPS_DEMO_TENANT", tenant)
    monkeypatch.setenv("AGENTOPS_SLACK_CHANNELS", "")
    shared_state.use_backend(None)
    _clear_counters()
    assert demo.seed(force=True) is True
    decisions = STORE.recent(tenant, 100)
    statuses = {(d.action, d.status) for d in decisions}
    assert ("db:drop_table", "deny") in statuses
    assert ("http:post", "deny") in statuses
    assert ("payments:refund", "pending") in statuses
    assert ("slack:post", "allow") in statuses
    assert ("crm:export", "deny") in statuses  # third export goes over 1,000 records a day
    recent = runs.recent(tenant, 10)
    assert any(r.plan for r in recent)
    # A second seed inside 15 minutes is skipped.
    assert demo.seed() is True and demo.seed() is False
