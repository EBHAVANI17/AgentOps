"""Shadow mode: rules and the PII setting record what they would do without enforcing it."""

from __future__ import annotations

import json
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app.guard import api_keys, pii
from app.guard.arg_rules import ArgRuleError, evaluate, parse_rules
from app.main import app

REFUND = {
    "name": "refund-over-500",
    "action": "payments:refund",
    "field": "amount",
    "op": "gt",
    "value": 500,
    "effect": "require_approval",
}
NO_PROD = {"name": "no-prod", "action": "db:", "field": "env", "op": "eq", "value": "prod", "effect": "deny"}


# ---------------------------------------------------------------- rules
def test_shadow_flag_is_validated_and_round_trips():
    (rule,) = parse_rules([{**REFUND, "shadow": True}])
    assert rule.shadow and rule.to_dict()["shadow"] is True
    assert "shadow" not in parse_rules([REFUND])[0].to_dict()  # unchanged output for old rules
    with pytest.raises(ArgRuleError, match="shadow must be true or false"):
        parse_rules([{**REFUND, "shadow": "yes"}])


def test_shadow_rule_is_recorded_not_enforced():
    rules = parse_rules([{**NO_PROD, "shadow": True}, REFUND])
    out = evaluate(rules, "db:drop", {"env": "prod"})
    assert not out.deny and not out.require_approval
    assert out.shadow_violations() == ["shadow:deny:arg_rule:no-prod"]
    assert "no-prod would deny" in out.shadow_reason()
    # An enforced rule still works next to a shadow one.
    out = evaluate(rules, "payments:refund", {"amount": 900})
    assert out.require_approval and out.shadow_violations() == []


def test_invalid_rules_still_fail_closed():
    out = evaluate((), "db:drop", {}, config_error="bad json")
    assert out.deny


# ---------------------------------------------------------------- PII
def test_pii_shadow():
    texts = ["to jane@example.com"]
    out = pii.check(pii.PiiPolicy(mode="block", shadow=True), "email:send", texts)
    assert out.effect == "redact" and out.shadow_violations() == ["shadow:deny:pii:email"]
    assert "Shadow mode" in out.reason()
    out = pii.check(pii.PiiPolicy(mode="approval", shadow=True), "email:send", texts)
    assert out.shadow_violations() == ["shadow:approval:pii:email"]
    # Nothing to shadow in redact mode or for allowed actions; broken config still denies.
    assert pii.check(pii.PiiPolicy(mode="redact", shadow=True), "x", texts).shadow_violations() == []
    allowed = pii.PiiPolicy(mode="block", shadow=True, allow_actions=("email:",))
    assert pii.check(allowed, "email:send", texts).shadow_violations() == []
    assert pii.check(pii.PiiPolicy(mode="block", shadow=True), "x", texts, config_error="bad").deny
    with pytest.raises(pii.PiiPolicyError, match="shadow"):
        pii.parse_policy({"mode": "block", "shadow": 1})


# ---------------------------------------------------------------- guard API (env, no DB)
client = TestClient(app)


@pytest.fixture
def agent_key(monkeypatch):
    monkeypatch.setenv("AGENTOPS_DASHBOARD_AUTH", "off")
    monkeypatch.setenv("AGENTOPS_GUARD_DURABLE", "off")
    monkeypatch.setenv("AGENTOPS_HTTP_RATE_LIMIT", "0")
    for name in (
        "AGENTOPS_GUARD_DENY",
        "AGENTOPS_GUARD_REQUIRE_APPROVAL",
        "AGENTOPS_GUARD_ALLOWED_REGIONS",
        "AGENTOPS_GUARD_PII_KINDS",
        "AGENTOPS_GUARD_PII_ALLOW_ACTIONS",
    ):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("AGENTOPS_GUARD_ARG_RULES", json.dumps([{**NO_PROD, "shadow": True}, REFUND]))
    monkeypatch.setenv("AGENTOPS_GUARD_PII_MODE", "block")
    monkeypatch.setenv("AGENTOPS_GUARD_PII_SHADOW", "true")
    tenant = f"tenant-sh-{uuid4().hex[:8]}"
    key = api_keys.generate_key()
    monkeypatch.setenv("AGENTOPS_API_KEYS", api_keys.config_entry("bot", tenant, key, ("agent",)))
    return key


def _check(key: str, **body) -> dict:
    payload = {"agent_id": "ops-bot", **body}
    resp = client.post("/api/v1/guard/check", json=payload, headers={"Authorization": f"Bearer {key}"})
    assert resp.status_code == 200, resp.text
    return resp.json()


def test_shadow_deny_lets_the_action_through_and_reports_it(agent_key):
    d = _check(agent_key, action="db:drop", args={"env": "prod"})
    assert d["status"] == "allow", d
    assert d["shadow"] == ["shadow:deny:arg_rule:no-prod"]
    assert d["violations"] == []  # shadow tags are not reported as violations


def test_pii_shadow_through_the_api(agent_key):
    d = _check(agent_key, action="email:send", payload="to jane@example.com")
    assert d["status"] == "allow" and d["violations"] == ["pii:email"]
    assert d["shadow"] == ["shadow:deny:pii:email"]
    assert "jane@example.com" not in d["payload"]


def test_shadow_tags_ride_along_with_real_blocks(agent_key):
    d = _check(agent_key, action="payments:refund", args={"amount": 900, "env": "prod", "to": "jane@example.com"})
    assert d["status"] == "pending"
    assert "arg_rule:refund-over-500" in d["violations"]
    assert d["shadow"] == ["shadow:deny:pii:email"]  # no-prod only applies to db: actions


@pytest.mark.parametrize("durable", ["off", "auto"])
def test_report_counts_rules_and_changed_outcomes(monkeypatch, durable):
    """Console report with an env admin bound to the tenant; "auto" uses Postgres when it is up."""
    monkeypatch.setenv("AGENTOPS_GUARD_DURABLE", durable)
    monkeypatch.setenv("AGENTOPS_HTTP_RATE_LIMIT", "0")
    monkeypatch.setenv("AGENTOPS_GUARD_ARG_RULES", json.dumps([{**NO_PROD, "shadow": True}]))
    monkeypatch.setenv("AGENTOPS_GUARD_PII_MODE", "approval")
    monkeypatch.setenv("AGENTOPS_GUARD_PII_SHADOW", "1")
    for name in ("AGENTOPS_GUARD_DENY", "AGENTOPS_GUARD_REQUIRE_APPROVAL", "AGENTOPS_GUARD_PII_KINDS"):
        monkeypatch.delenv(name, raising=False)
    tenant = f"tenant-sh-{uuid4().hex[:8]}"
    key = api_keys.generate_key()
    monkeypatch.setenv("AGENTOPS_API_KEYS", api_keys.config_entry("bot", tenant, key, ("agent",)))

    monkeypatch.setenv("AGENTOPS_DASHBOARD_AUTH", "off")
    for _ in range(3):
        _check(key, action="db:drop", args={"env": "prod"})
    _check(key, action="db:drop", args={"env": "dev"})
    _check(key, action="email:send", payload="to jane@example.com")

    from app.security import operator_auth

    monkeypatch.setenv("AGENTOPS_DASHBOARD_AUTH", "on")
    monkeypatch.setenv("AGENTOPS_DASHBOARD_SESSION_SECRET", "s" * 48)
    pw = "a sufficiently long password"
    monkeypatch.setenv("AGENTOPS_DASHBOARD_USERS", f"shadmin:{operator_auth.hash_password(pw)}")
    monkeypatch.setenv("AGENTOPS_DASHBOARD_USER_TENANTS", f"shadmin:{tenant}")
    c = TestClient(app)
    login = c.post("/api/v1/console/login", json={"username": "shadmin", "password": pw})
    assert login.status_code == 200, login.text

    r = c.get("/api/v1/guard/console/shadow?days=7")
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["decisions"] == 5 and body["shadowed_decisions"] == 4
    by_rule = {row["rule"]: row for row in body["rules"]}
    assert by_rule["arg_rule:no-prod"]["fired"] == 3
    assert by_rule["arg_rule:no-prod"]["would"] == "deny"
    assert by_rule["arg_rule:no-prod"]["would_change"] == 3
    assert by_rule["arg_rule:no-prod"]["actions"] == {"db:drop": 3}
    assert by_rule["pii:email"]["would"] == "approval" and by_rule["pii:email"]["fired"] == 1
    assert len(by_rule["arg_rule:no-prod"]["examples"]) == 3

    # Dry runs report shadow hits too.
    t = c.post(
        "/api/v1/guard/console/policy/arg-rules/test",
        json={"action": "db:drop", "args": {"env": "prod"}},
    ).json()
    assert t["effect"] == "no_rule_matched" and t["shadow"] == ["shadow:deny:arg_rule:no-prod"]
    assert "not enforced" in t["reason"]

    assert c.get("/api/v1/guard/console/shadow?days=0").status_code == 422
