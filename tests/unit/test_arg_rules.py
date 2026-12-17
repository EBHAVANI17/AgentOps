"""Argument rules: validation, matching, and enforcement in /api/v1/guard/check."""

from __future__ import annotations

import json
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app.guard import api_keys
from app.guard.arg_rules import (
    ArgRuleError,
    args_from_request,
    evaluate,
    normalize_args,
    parse_rules,
)
from app.main import app

REFUND = {
    "name": "refund-over-500",
    "action": "payments:refund",
    "field": "amount",
    "op": "gt",
    "value": 500,
    "effect": "require_approval",
    "reason": "Refunds over $500 need two reviewers.",
}
NO_PROD_DELETE = {"name": "no-prod", "action": "db:", "field": "env", "op": "eq", "value": "prod", "effect": "deny"}


# ---------------------------------------------------------------- validation
@pytest.mark.parametrize(
    "bad, message",
    [
        ({**REFUND, "op": "matches"}, "op must be one of"),
        ({**REFUND, "value": "500"}, "needs a number"),
        ({**REFUND, "effect": "allow"}, "effect must be"),
        ({**REFUND, "field": "a..b"}, "dotted path"),
        ({**REFUND, "name": ""}, "name must be"),
        ({**REFUND, "op": "in", "value": []}, "list of 1-100"),
        ({**REFUND, "op": "starts_with", "value": 3}, "non-empty text"),
        ({**REFUND, "extra": 1}, "unknown keys"),
        ({k: v for k, v in REFUND.items() if k != "value"}, "value is required"),
        ({**REFUND, "on_missing": "maybe"}, "on_missing"),
    ],
)
def test_invalid_rules_are_rejected_with_a_reason(bad, message):
    with pytest.raises(ArgRuleError, match=message):
        parse_rules([bad])


def test_duplicate_names_and_too_many_rules():
    with pytest.raises(ArgRuleError, match="unique"):
        parse_rules([REFUND, REFUND])
    many = [{**REFUND, "name": f"r{i}"} for i in range(51)]
    with pytest.raises(ArgRuleError, match="At most 50"):
        parse_rules(many)


def test_bool_is_not_a_number():
    with pytest.raises(ArgRuleError):
        parse_rules([{**REFUND, "value": True}])


# ---------------------------------------------------------------- matching
def _run(rule: dict, action: str, args):
    return evaluate(parse_rules([rule]), action, args)


def test_numeric_threshold():
    assert _run(REFUND, "payments:refund", {"amount": 750}).require_approval
    assert not _run(REFUND, "payments:refund", {"amount": 500}).require_approval
    assert _run(REFUND, "payments:refund", {"amount": "1,250.00"}).require_approval  # numeric text
    assert not _run(REFUND, "payments:charge", {"amount": 9999}).require_approval  # other action


def test_missing_field_fails_closed_unless_skip():
    assert _run(REFUND, "payments:refund", {}).require_approval
    assert _run(REFUND, "payments:refund", None).require_approval
    assert not _run({**REFUND, "on_missing": "skip"}, "payments:refund", {}).require_approval


def test_uncomparable_value_fails_closed():
    assert _run(REFUND, "payments:refund", {"amount": "lots"}).require_approval
    assert _run(REFUND, "payments:refund", {"amount": None}).require_approval
    assert _run(REFUND, "payments:refund", {"amount": True}).require_approval


def test_nested_paths_and_list_index():
    rule = {"name": "eu", "action": "*", "field": "customer.address.country", "op": "not_in",
            "value": ["DE", "FR"], "effect": "deny"}
    assert _run(rule, "crm:update", {"customer": {"address": {"country": "US"}}}).deny
    assert not _run(rule, "crm:update", {"customer": {"address": {"country": "DE"}}}).deny
    first = {"name": "qty", "action": "*", "field": "items.0.qty", "op": "gte", "value": 100, "effect": "deny"}
    assert _run(first, "orders:create", {"items": [{"qty": 150}]}).deny
    assert not _run(first, "orders:create", {"items": [{"qty": 5}]}).deny


def test_string_and_list_ops():
    contains = {"name": "c", "action": "*", "field": "sql", "op": "contains", "value": "DROP", "effect": "deny"}
    assert _run(contains, "db:query", {"sql": "DROP TABLE users"}).deny
    assert not _run(contains, "db:query", {"sql": "SELECT 1"}).deny
    tags = {"name": "t", "action": "*", "field": "tags", "op": "contains", "value": "pii", "effect": "deny"}
    assert _run(tags, "x:y", {"tags": ["pii", "eu"]}).deny
    sw = {"name": "s", "action": "*", "field": "path", "op": "starts_with", "value": "/etc/", "effect": "deny"}
    assert _run(sw, "fs:write", {"path": "/etc/passwd"}).deny
    assert not _run(sw, "fs:write", {"path": "/tmp/x"}).deny
    ins = {"name": "i", "action": "*", "field": "env", "op": "in", "value": ["prod", "staging"], "effect": "deny"}
    assert _run(ins, "deploy:run", {"env": "prod"}).deny
    assert not _run(ins, "deploy:run", {"env": "dev"}).deny


def test_eq_compares_numbers_by_value():
    rule = {"name": "e", "action": "*", "field": "n", "op": "eq", "value": 5, "effect": "deny"}
    assert _run(rule, "x:y", {"n": 5.0}).deny
    assert _run(rule, "x:y", {"n": "5"}).deny
    assert not _run(rule, "x:y", {"n": True}).deny


def test_glob_action_and_star():
    rule = {**NO_PROD_DELETE, "action": "db:*:delete"}
    assert _run(rule, "db:users:delete", {"env": "prod"}).deny
    assert not _run(rule, "db:users:read", {"env": "prod"}).deny
    assert _run({**NO_PROD_DELETE, "action": "*"}, "anything", {"env": "prod"}).deny


def test_deny_wins_and_reason_names_rules():
    rules = parse_rules([REFUND, {**NO_PROD_DELETE, "action": "payments:"}])
    out = evaluate(rules, "payments:refund", {"amount": 900, "env": "prod"})
    assert out.deny and out.require_approval
    assert "no-prod" in out.reason() and out.reason().startswith("Denied")
    assert out.violations() == ["arg_rule:no-prod", "arg_rule:refund-over-500"]


def test_config_error_denies_everything():
    out = evaluate((), "any:thing", {}, config_error="bad json")
    assert out.deny and "could not be loaded" in out.reason()


def test_args_from_payload_fallback():
    assert args_from_request(None, '{"amount": 10}') == {"amount": 10}
    assert args_from_request({"a": 1}, '{"amount": 10}') == {"a": 1}
    assert args_from_request(None, '{"amount": 10, "x": "...[truncated]') is None
    assert args_from_request(None, "plain text") is None


def test_oversized_args_are_dropped_not_rejected():
    assert normalize_args({"blob": "x" * 9000}) is None
    deep: dict = {}
    node = deep
    for _ in range(10):
        node["n"] = {}
        node = node["n"]
    assert normalize_args(deep) is None
    assert normalize_args({"amount": 1}) == {"amount": 1}


# ---------------------------------------------------------------- guard API (env rules, no DB)
client = TestClient(app)


@pytest.fixture
def agent_key(monkeypatch):
    monkeypatch.setenv("AGENTOPS_DASHBOARD_AUTH", "off")
    monkeypatch.setenv("AGENTOPS_GUARD_DURABLE", "off")
    for name in ("AGENTOPS_GUARD_DENY", "AGENTOPS_GUARD_REQUIRE_APPROVAL", "AGENTOPS_GUARD_ALLOWED_REGIONS"):
        monkeypatch.delenv(name, raising=False)
    # No tenant row: get_tenant_policy falls back to env (including when no DB is reachable).
    tenant = f"tenant-ar-{uuid4().hex[:8]}"
    key = api_keys.generate_key()
    monkeypatch.setenv("AGENTOPS_API_KEYS", api_keys.config_entry("bot", tenant, key, ("agent",)))
    monkeypatch.setenv("AGENTOPS_GUARD_ARG_RULES", json.dumps([REFUND, NO_PROD_DELETE]))
    return key


def _check(key: str, **body) -> dict:
    payload = {"agent_id": "billing-bot", "action": "payments:refund", **body}
    resp = client.post("/api/v1/guard/check", json=payload, headers={"Authorization": f"Bearer {key}"})
    assert resp.status_code == 200, resp.text
    return resp.json()


def test_small_refund_is_allowed(agent_key):
    d = _check(agent_key, args={"amount": 120})
    assert d["status"] == "allow", d


def test_large_refund_waits_for_approval(agent_key):
    d = _check(agent_key, args={"amount": 750})
    assert d["status"] == "pending" and d["approval_id"]
    assert "arg_rule:refund-over-500" in d["violations"]
    assert "Refunds over $500" in d["reason"]


def test_payload_json_is_used_when_args_missing(agent_key):
    d = _check(agent_key, payload=json.dumps({"amount": 900}))
    assert d["status"] == "pending"


def test_missing_amount_fails_closed(agent_key):
    assert _check(agent_key, payload="refund the customer")["status"] == "pending"


def test_deny_rule_blocks_before_the_pipeline(agent_key):
    d = _check(agent_key, action="db:drop_table", args={"env": "prod"})
    assert d["status"] == "deny" and d["blocked_by"] == "arg_rule"
    assert d["violations"] == ["arg_rule:no-prod"]
    assert _check(agent_key, action="db:drop_table", args={"env": "dev"})["status"] == "allow"


def test_oversized_args_do_not_break_the_call(agent_key):
    d = _check(agent_key, args={"amount": 10, "blob": "x" * 9000})
    assert d["status"] == "pending"  # args dropped -> amount missing -> fails closed


def test_invalid_env_rules_deny(agent_key, monkeypatch):
    monkeypatch.setenv("AGENTOPS_GUARD_ARG_RULES", "[not json")
    d = _check(agent_key, action="data:analyze")
    assert d["status"] == "deny" and "could not be loaded" in d["reason"]


def test_sdk_sends_dict_payload_as_args():
    from agentops_client.guard import _structured_args

    assert _structured_args({"amount": 5, "when": object}) == {"amount": 5, "when": str(object)}
    assert _structured_args("text") is None
    assert _structured_args({"blob": "x" * 9000}) is None


# ---------------------------------------------------------------- per-tenant rules (needs e2e5017)
def _require_arg_rules_column():
    try:
        from sqlalchemy import text

        from app.db.config import create_runtime_engine

        with create_runtime_engine().connect() as conn:
            conn.execute(text("SELECT arg_rules FROM public.tenant_guard_policies WHERE false"))
    except Exception as exc:  # noqa: BLE001
        pytest.skip(f"e2e5017 not available: {exc}")


def test_tenant_rules_override_env_and_console_api(monkeypatch):
    from app.guard.policy_store import get_tenant_policy
    from app.security.operator_auth import hash_password
    from app.security.tenancy import upsert_console_user

    _require_arg_rules_column()
    monkeypatch.setenv("AGENTOPS_DASHBOARD_AUTH", "on")
    monkeypatch.setenv("AGENTOPS_DASHBOARD_SESSION_SECRET", "x" * 48)
    monkeypatch.setenv("AGENTOPS_DASHBOARD_USERS", "")
    monkeypatch.setenv("AGENTOPS_GUARD_DURABLE", "off")
    monkeypatch.setenv("AGENTOPS_GUARD_ARG_RULES", json.dumps([NO_PROD_DELETE]))

    tenant = f"tenant-ar-{uuid4().hex[:8]}"
    username = f"adm{uuid4().hex[:6]}"
    pw = "a sufficiently long password"
    upsert_console_user(username, hash_password(pw), tenant_id=tenant, role="admin")
    c = TestClient(app)
    assert c.post("/api/v1/console/login", json={"username": username, "password": pw}).status_code == 200

    base = {"deny_prefixes": [], "approval_required_prefixes": ["critical:"], "allowed_regions": ["us-east-1"]}
    bad = c.put("/api/v1/guard/console/policy", json={**base, "arg_rules": [{**REFUND, "op": "nope"}]})
    assert bad.status_code == 422 and "op must be one of" in bad.text

    put = c.put("/api/v1/guard/console/policy", json={**base, "arg_rules": [REFUND]})
    assert put.status_code == 200, put.text
    assert [r["name"] for r in put.json()["arg_rules"]] == ["refund-over-500"]

    # Tenant rules replace the env rules for this tenant.
    policy = get_tenant_policy(tenant)
    assert [r.name for r in policy.arg_rules] == ["refund-over-500"]

    # A save without arg_rules (older console page) keeps the stored rules.
    assert c.put("/api/v1/guard/console/policy", json=base).status_code == 200
    assert [r["name"] for r in c.get("/api/v1/guard/console/policy").json()["arg_rules"]] == ["refund-over-500"]

    # Dry run against saved rules and against a draft.
    t = c.post("/api/v1/guard/console/policy/arg-rules/test", json={"action": "payments:refund", "args": {"amount": 800}})
    assert t.status_code == 200 and t.json()["effect"] == "require_approval"
    t = c.post(
        "/api/v1/guard/console/policy/arg-rules/test",
        json={"action": "db:drop", "args": {"env": "prod"}, "arg_rules": [NO_PROD_DELETE]},
    )
    assert t.json()["effect"] == "deny" and t.json()["matched"] == ["arg_rule:no-prod"]

    # Clearing the rules is allowed and does not bring back the env rules.
    assert c.put("/api/v1/guard/console/policy", json={**base, "arg_rules": []}).status_code == 200
    assert get_tenant_policy(tenant).arg_rules == ()
