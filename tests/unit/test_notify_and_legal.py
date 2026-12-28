"""Email/alert stubs + legal pages + richer alert rules."""

from __future__ import annotations

from types import SimpleNamespace
from uuid import uuid4

from fastapi.testclient import TestClient

from app.main import app


def test_email_stub_without_smtp(monkeypatch):
    monkeypatch.delenv("AGENTOPS_SMTP_HOST", raising=False)
    from app.notify.email import email_configured, send_email

    assert email_configured() is False
    result = send_email("a@example.com", "Hello", "Body text")
    assert result["status"] == "stubbed"


def test_alert_stub_and_dedupe(monkeypatch):
    monkeypatch.delenv("AGENTOPS_ALERT_WEBHOOK_URL", raising=False)
    from app.notify import alerts

    alerts.clear_alert_state()
    r1 = alerts.send_alert("t", "m", dedupe_key="k1")
    r2 = alerts.send_alert("t", "m", dedupe_key="k1")
    assert r1["status"] == "stubbed"
    assert r2["status"] == "deduped"


def test_usage_and_deny_burst_rules(monkeypatch):
    monkeypatch.delenv("AGENTOPS_ALERT_WEBHOOK_URL", raising=False)
    monkeypatch.setenv("AGENTOPS_ALERT_RULES", "usage,deny_burst")
    monkeypatch.setenv("AGENTOPS_ALERT_DENY_BURST", "3")
    monkeypatch.setenv("AGENTOPS_ALERT_DENY_WINDOW_SECONDS", "120")
    from app.notify import alerts

    alerts.clear_alert_state()

    summary = SimpleNamespace(
        tenant_id="t-alert",
        state="warn",
        decisions=80,
        monthly_limit=100,
        used_pct=80.0,
        plan_code="developer",
    )
    r1 = alerts.maybe_alert_usage(summary)
    assert r1 is not None and r1["status"] == "stubbed"
    r1b = alerts.maybe_alert_usage(summary)
    assert r1b is None  # same state, no re-fire

    assert alerts.maybe_alert_deny_burst("t-alert", status="allow") is None
    assert alerts.maybe_alert_deny_burst("t-alert", status="deny") is None
    assert alerts.maybe_alert_deny_burst("t-alert", status="deny") is None
    burst = alerts.maybe_alert_deny_burst("t-alert", status="deny")
    assert burst is not None and burst["status"] == "stubbed"


def test_billing_rule_and_filter(monkeypatch):
    monkeypatch.delenv("AGENTOPS_ALERT_WEBHOOK_URL", raising=False)
    monkeypatch.setenv("AGENTOPS_ALERT_RULES", "billing")
    from app.notify import alerts

    alerts.clear_alert_state()
    assert alerts.maybe_alert_status({"status": "degraded", "checks": {}}) is None
    # A fresh tenant each run: with Postgres the dedupe mark outlives the test for 5 minutes.
    billed = alerts.maybe_alert_billing(
        "checkout.session.completed", {"tenant_id": f"t-{uuid4().hex[:8]}", "handled": True}
    )
    assert billed is not None and billed["status"] == "stubbed"


def test_terms_privacy_dpa_pages():
    c = TestClient(app)
    assert "Terms of Service" in c.get("/terms").text
    assert "Privacy Policy" in c.get("/privacy").text
    assert "Data Processing Agreement" in c.get("/dpa").text


def test_backup_drill_dry_run():
    from scripts.backup_drill import build_commands, main

    cmds = build_commands(
        container="agentops-postgres",
        user="agentops_app",
        database="agentops",
        out_path=__import__("pathlib").Path("backups/demo.sql"),
    )
    assert any("pg_dump" in c for c in cmds)
    assert main([]) == 0
