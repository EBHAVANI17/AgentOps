"""Setup checklist and the landing page's contact form."""

from __future__ import annotations

import uuid

import pytest
from fastapi.testclient import TestClient

from app import shared_state
from app.security import operator_auth

ORIGIN = {"Origin": "http://testserver"}


@pytest.fixture()
def client(monkeypatch):
    for name in ("AGENTOPS_CONTACT_EMAIL", "AGENTOPS_CONTACT_WEBHOOK_URL", "AGENTOPS_SMTP_HOST"):
        monkeypatch.delenv(name, raising=False)
    shared_state.use_backend(None)
    for key in ("http:ip:testclient", "contact-ip:testclient", "contact-all"):
        shared_state.clear(key)
    from app.main import app

    yield TestClient(app, base_url="http://testserver")
    for key in ("contact-ip:testclient", "contact-all"):
        shared_state.clear(key)


# ----------------------------------------------------------------------
# Setup checklist
# ----------------------------------------------------------------------
def _sign_in(c, monkeypatch, *, role_admin=True):
    tenant = f"tenant-setup-{uuid.uuid4().hex[:8]}"
    monkeypatch.setenv("AGENTOPS_DASHBOARD_AUTH", "on")
    monkeypatch.setenv("AGENTOPS_DASHBOARD_SESSION_SECRET", "s" * 40)
    monkeypatch.setenv("AGENTOPS_DASHBOARD_COOKIE_SECURE", "off")
    monkeypatch.setenv("AGENTOPS_DASHBOARD_USERS", "ann:" + operator_auth.hash_password("correct-horse-battery"))
    monkeypatch.setenv("AGENTOPS_DASHBOARD_USER_TENANTS", f"ann:{tenant}")
    operator_auth.reset_login_throttle()
    r = c.post("/api/v1/console/login", json={"username": "ann", "password": "correct-horse-battery"}, headers=ORIGIN)
    assert r.status_code == 200, r.text
    return tenant


def test_setup_for_a_new_tenant(client, monkeypatch):
    for name in ("AGENTOPS_GRANT_SIGNING_KEY", "AGENTOPS_TRUSTED_PROXY_HOPS", "AGENTOPS_RETENTION_DAYS", "AGENTOPS_PUBLIC_URL"):
        monkeypatch.delenv(name, raising=False)
    _sign_in(client, monkeypatch)
    r = client.get("/api/v1/guard/console/setup", headers={"X-Forwarded-For": "203.0.113.9"})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["steps_done"] == 0 and body["steps_total"] == 4
    assert all(s["hint"] for s in body["steps"])
    missing = set(body["server_missing"])
    assert {"signing", "proxy", "retention", "public_url"} <= missing


def test_setup_server_items_turn_green(client, monkeypatch):
    import subprocess
    import sys

    out = subprocess.run([sys.executable, "scripts/generate_grant_key.py"], capture_output=True, text=True, check=True).stdout
    key = next(line.split("=", 1)[1] for line in out.splitlines() if line.startswith("AGENTOPS_GRANT_SIGNING_KEY="))
    monkeypatch.setenv("AGENTOPS_GRANT_SIGNING_KEY", key)
    monkeypatch.setenv("AGENTOPS_TRUSTED_PROXY_HOPS", "1")
    monkeypatch.setenv("AGENTOPS_RETENTION_DAYS", "365")
    monkeypatch.setenv("AGENTOPS_PUBLIC_URL", "https://agentops.example.com")
    _sign_in(client, monkeypatch)
    body = client.get("/api/v1/guard/console/setup", headers={"X-Forwarded-For": "203.0.113.9"}).json()
    missing = set(body["server_missing"])
    assert not {"signing", "proxy", "retention", "public_url"} & missing


def test_setup_never_reveals_secret_values(client, monkeypatch):
    monkeypatch.setenv("AGENTOPS_APPROVAL_WEBHOOK_URL", "https://hooks.example.com/very-secret-path")
    _sign_in(client, monkeypatch)
    text = client.get("/api/v1/guard/console/setup").text
    assert "very-secret-path" not in text


def test_setup_hides_server_checks_from_viewers(client, monkeypatch):
    monkeypatch.setenv("AGENTOPS_DASHBOARD_AUTH", "on")
    monkeypatch.setenv("AGENTOPS_DASHBOARD_SESSION_SECRET", "s" * 40)
    monkeypatch.setenv("AGENTOPS_DASHBOARD_COOKIE_SECURE", "off")
    monkeypatch.setenv("AGENTOPS_DEMO_LOGIN", "on")
    shared_state.clear("demo-login:testclient")
    assert client.post("/api/v1/console/demo-login", headers=ORIGIN).status_code == 200
    body = client.get("/api/v1/guard/console/setup").json()
    assert "server" not in body and body["steps_total"] == 4
    shared_state.clear("demo-login:testclient")


def test_setup_needs_sign_in(client, monkeypatch):
    monkeypatch.setenv("AGENTOPS_DASHBOARD_AUTH", "on")
    monkeypatch.setenv("AGENTOPS_DASHBOARD_SESSION_SECRET", "s" * 40)
    assert client.get("/api/v1/guard/console/setup").status_code == 401


# ----------------------------------------------------------------------
# Contact form
# ----------------------------------------------------------------------
GOOD = {"name": "Dana", "email": "dana@bank.example", "company": "Example Bank", "message": "Refund agent."}


def test_contact_off_by_default(client):
    assert client.get("/api/v1/public/contact").json() == {"enabled": False}
    assert client.post("/api/v1/public/contact", json=GOOD).status_code == 404


def test_contact_needs_smtp_for_email(client, monkeypatch):
    monkeypatch.setenv("AGENTOPS_CONTACT_EMAIL", "sales@example.com")
    assert client.get("/api/v1/public/contact").json() == {"enabled": False}
    monkeypatch.setenv("AGENTOPS_SMTP_HOST", "smtp.example.com")
    assert client.get("/api/v1/public/contact").json() == {"enabled": True}


def test_contact_sends_email(client, monkeypatch):
    from app.notify import email

    mails = []
    monkeypatch.setattr(email, "send_email", lambda to, subject, body, **kw: mails.append((to, subject, body)) or {"status": "sent"})
    monkeypatch.setenv("AGENTOPS_SMTP_HOST", "smtp.example.com")
    monkeypatch.setenv("AGENTOPS_CONTACT_EMAIL", "sales@example.com, ceo@example.com")
    r = client.post("/api/v1/public/contact", json=GOOD, headers=ORIGIN)
    assert r.status_code == 200 and r.json() == {"ok": True}
    assert [m[0] for m in mails] == ["sales@example.com", "ceo@example.com"]
    assert "Dana" in mails[0][1] and "dana@bank.example" in mails[0][2] and "Refund agent." in mails[0][2]


def test_contact_honeypot_sends_nothing(client, monkeypatch):
    from app.notify import email

    mails = []
    monkeypatch.setattr(email, "send_email", lambda *a, **kw: mails.append(a) or {"status": "sent"})
    monkeypatch.setenv("AGENTOPS_SMTP_HOST", "smtp.example.com")
    monkeypatch.setenv("AGENTOPS_CONTACT_EMAIL", "sales@example.com")
    r = client.post("/api/v1/public/contact", json={**GOOD, "website": "http://spam.example"}, headers=ORIGIN)
    assert r.status_code == 200 and mails == []


def test_contact_validation_cross_site_and_limits(client, monkeypatch):
    from app.notify import email

    monkeypatch.setattr(email, "send_email", lambda *a, **kw: {"status": "sent"})
    monkeypatch.setenv("AGENTOPS_SMTP_HOST", "smtp.example.com")
    monkeypatch.setenv("AGENTOPS_CONTACT_EMAIL", "sales@example.com")
    assert client.post("/api/v1/public/contact", json={**GOOD, "email": "not-an-email"}).status_code == 422
    assert client.post("/api/v1/public/contact", json={**GOOD, "message": "x" * 2001}).status_code == 422
    assert client.post("/api/v1/public/contact", json=GOOD, headers={"Origin": "https://evil.example"}).status_code == 403
    codes = [client.post("/api/v1/public/contact", json=GOOD, headers=ORIGIN).status_code for _ in range(6)]
    assert codes[:5] == [200] * 5 and codes[5] == 429


def test_contact_webhook(client, monkeypatch):
    import httpx

    seen = {}
    real = httpx.Client
    monkeypatch.setattr(httpx, "Client", lambda **kw: real(transport=httpx.MockTransport(
        lambda req: seen.setdefault("body", req.content) and httpx.Response(200)), **kw))
    monkeypatch.setenv("AGENTOPS_CONTACT_WEBHOOK_URL", "https://hooks.example.com/contact")
    r = client.post("/api/v1/public/contact", json=GOOD, headers=ORIGIN)
    assert r.status_code == 200 and b"dana@bank.example" in seen["body"]


def test_contact_reports_failure(client, monkeypatch):
    import httpx

    real = httpx.Client
    monkeypatch.setattr(httpx, "Client", lambda **kw: real(transport=httpx.MockTransport(lambda req: httpx.Response(500)), **kw))
    monkeypatch.setenv("AGENTOPS_CONTACT_WEBHOOK_URL", "https://hooks.example.com/contact")
    r = client.post("/api/v1/public/contact", json=GOOD, headers=ORIGIN)
    assert r.status_code == 503 and "email us" in r.json()["detail"]


def test_landing_has_hidden_contact_section(client):
    html = client.get("/landing").text
    assert 'id="contact"' in html and 'class="lp-wrap lp-sec hidden" id="contact"' in html


# ----------------------------------------------------------------------
# Weekly digest
# ----------------------------------------------------------------------
def test_digest_recipients_need_named_tenants(monkeypatch):
    from app.notify import digest

    monkeypatch.setenv("AGENTOPS_DIGEST_EMAILS", "acme=cto@acme.com;risk@acme.com, *=all@x.com, bad, b=nope")
    assert digest.recipients() == {"acme": ["cto@acme.com", "risk@acme.com"]}


def test_digest_due_from_monday_morning():
    from datetime import datetime, timezone

    from app.notify import digest

    assert not digest.due(datetime(2026, 12, 28, 7, 59, tzinfo=timezone.utc))  # Monday early
    assert digest.due(datetime(2026, 12, 28, 8, 0, tzinfo=timezone.utc))
    assert digest.due(datetime(2026, 12, 30, 1, 0, tzinfo=timezone.utc))  # Wednesday


def test_digest_build_and_send_once_a_week(monkeypatch):
    from datetime import datetime, timezone

    from app.notify import digest, email
    from app.security import demo

    tenant = f"tenant-dg-{uuid.uuid4().hex[:8]}"
    monkeypatch.setenv("AGENTOPS_DEMO_LOGIN", "on")
    monkeypatch.setenv("AGENTOPS_SLACK_CHANNELS", "")
    monkeypatch.setenv("AGENTOPS_DEMO_TENANT", tenant)
    shared_state.use_backend(None)
    demo.seed(force=True)
    monkeypatch.setenv("AGENTOPS_DEMO_TENANT", "demo-bank")

    d = digest.build(tenant)
    assert d["totals"]["checks"] > 0 and "Worth a look" in d["text"] and "support-agent" in d["text"]
    assert "/evidence" in d["text"]

    mails = []
    monkeypatch.setattr(email, "send_email", lambda to, subject, text, **kw: mails.append((to, subject)) or {"status": "sent"})
    monkeypatch.setenv("AGENTOPS_SMTP_HOST", "smtp.example.com")
    monkeypatch.setenv("AGENTOPS_DIGEST_EMAILS", f"{tenant}=cto@acme.com, demo-bank=x@y.com")
    monday = datetime(2031, 1, 6, 9, 0, tzinfo=timezone.utc)  # a week no other test run has used
    assert digest.run_once(monday) == [tenant]  # the demo tenant is skipped
    assert digest.run_once(monday) == []  # once a week
    assert mails == [("cto@acme.com", mails[0][1])] and "AgentOps weekly" in mails[0][1]


def test_digest_preview_endpoint(client, monkeypatch):
    _sign_in(client, monkeypatch)
    r = client.get("/api/v1/guard/console/digest/preview")
    assert r.status_code == 200 and r.json()["will_send"] is False and "weekly summary" in r.json()["text"]
