"""Personal-data detection: detectors, policy parsing, and enforcement in /api/v1/guard/check."""

from __future__ import annotations

import json
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app.guard import api_keys, pii
from app.main import app

VISA = "4111 1111 1111 1111"
AADHAAR = "2341 2341 2346"


# ---------------------------------------------------------------- detectors
@pytest.mark.parametrize(
    "text, kind",
    [
        ("mail jane.doe+x@example.co.uk", "email"),
        (f"card {VISA}", "card"),
        ("card 378282246310005", "card"),  # Amex test number
        ("ssn 123-45-6789", "us_ssn"),
        (f"aadhaar {AADHAAR}", "in_aadhaar"),
        ("PAN ABCPE1234F", "in_pan"),
        ("IBAN DE89 3704 0044 0532 0130 00", "iban"),
        ("GB82WEST12345698765432", "iban"),
        ("NI AB 12 34 56 C", "uk_nino"),
        ("call +91 98765 43210", "phone"),
        ("call +44 20 7946 0958", "phone"),
        ('{"phone": "9876543210"}', "phone"),
        ("mobile: 09876543210", "phone"),
        ("(555) 123-4567", "phone"),
    ],
)
def test_detects(text, kind):
    assert pii.scan(text) == {kind: 1}, text
    assert f"[PII:{kind}]" in pii.redact(text)


@pytest.mark.parametrize(
    "text",
    [
        "agent alice@tenant-acme",  # no dot in the domain: an agent id, not an email
        "card 4111 1111 1111 1112",  # fails Luhn
        "ts=1734520000000 id 17345200000001",  # Luhn may pass, but no card issuer prefix
        "aadhaar 2341 2341 2345",  # fails Verhoeff
        "order 9876543210 shipped",  # bare 10 digits with no phone word nearby
        "2026-12-18 and 10.0.0.1 and v1.2.3",
        "refund 750.00 USD order ORD-123456",
        "id 4f3c2a1b-1234-5678-9abc-def012345678",
        "NI QQ 12 34 56 C",  # QQ is never issued
        "ssn 000-12-3456 and 666-12-3456",
        "IBAN DE89 3704 0044 0532 0130 01",  # fails mod 97
        "0000 0000 0000 0000",
    ],
)
def test_ignores(text):
    assert pii.scan(text) == {}, text


def test_each_value_is_counted_once_and_kinds_filter():
    text = f"jane@example.com paid with {VISA}; backup JANE@example.com, bob@example.com"
    assert pii.scan(text) == {"email": 2, "card": 1}  # distinct values, case-insensitive
    assert pii.scan(text, ["card"]) == {"card": 1}
    assert pii.redact(text, ["card"]) == "jane@example.com paid with [PII:card]; backup JANE@example.com, bob@example.com"


def test_flatten_uses_keys_as_context():
    args = {"customer": {"mobile": 9876543210, "notes": ["vip"]}, "flag": True, "n": None}
    assert pii.flatten(args) == ["customer.mobile: 9876543210", "customer.notes: vip"]
    assert pii.scan(" ".join(pii.flatten(args))) == {"phone": 1}


def test_text_past_the_scan_limit_is_not_kept():
    text = "x" * pii.MAX_SCAN_CHARS + " jane@example.com"
    out = pii.redact(text)
    assert "jane@example.com" not in out and out.endswith("[PII:unscanned]")


# ---------------------------------------------------------------- policy
@pytest.mark.parametrize(
    "raw, message",
    [
        ("block", "must be an object"),
        ({"mode": "warn"}, "mode must be one of"),
        ({"kinds": ["passport"]}, "unknown PII kind"),
        ({"kinds": "email"}, "list of names"),
        ({"allow_actions": ["bad action!"]}, "invalid action pattern"),
        ({"allow_actions": [f"a{i}" for i in range(51)]}, "at most 50"),
        ({"mode": "block", "extra": 1}, "unknown PII policy field"),
    ],
)
def test_invalid_policy_is_rejected(raw, message):
    with pytest.raises(pii.PiiPolicyError, match=message):
        pii.parse_policy(raw)


def test_policy_outcomes():
    texts = ["to jane@example.com"]
    assert pii.check(pii.PiiPolicy(mode="off"), "email:send", texts).found == {}
    assert pii.check(pii.PiiPolicy(mode="redact"), "email:send", texts).effect == "redact"
    assert pii.check(pii.PiiPolicy(mode="approval"), "email:send", texts).require_approval
    blocked = pii.check(pii.PiiPolicy(mode="block"), "email:send", texts)
    assert blocked.deny and blocked.violations() == ["pii:email"]
    assert "1 email address." in blocked.reason()
    two = pii.check(pii.PiiPolicy(mode="block"), "x", ["a@example.com", "b@example.com 4111111111111111 4012888888881881"])
    assert "2 email addresses" in two.reason() and "2 payment card numbers" in two.reason()
    # Allowed actions are never held; kinds limit what counts.
    allow = pii.PiiPolicy(mode="block", allow_actions=("crm:", "mail*send"))
    assert pii.check(allow, "crm:update", texts).effect == "redact"
    assert pii.check(allow, "mail.send", texts).effect == "redact"
    assert pii.check(allow, "email:send", texts).deny
    assert pii.check(pii.PiiPolicy(mode="block", kinds=("card",)), "email:send", texts).found == {}
    # A broken config denies only actions that carry personal data.
    broken = pii.check(pii.PiiPolicy(mode="block"), "email:send", texts, config_error="x is invalid")
    assert broken.deny and "x is invalid" in broken.reason()
    assert not pii.check(pii.PiiPolicy(mode="block"), "email:send", ["hi"], config_error="x").deny


def test_env_policy(monkeypatch):
    monkeypatch.setenv("AGENTOPS_GUARD_PII_MODE", "Approval")
    monkeypatch.setenv("AGENTOPS_GUARD_PII_KINDS", "email, card")
    monkeypatch.setenv("AGENTOPS_GUARD_PII_ALLOW_ACTIONS", "crm:")
    policy, error = pii.env_policy()
    assert error is None and policy == pii.PiiPolicy("approval", ("email", "card"), ("crm:",))
    monkeypatch.setenv("AGENTOPS_GUARD_PII_MODE", "nonsense")
    policy, error = pii.env_policy()
    assert policy.mode == "block" and "invalid" in error


# ---------------------------------------------------------------- guard API (env policy, no DB)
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
        "AGENTOPS_GUARD_ARG_RULES",
        "AGENTOPS_GUARD_PII_MODE",
        "AGENTOPS_GUARD_PII_KINDS",
        "AGENTOPS_GUARD_PII_ALLOW_ACTIONS",
    ):
        monkeypatch.delenv(name, raising=False)
    tenant = f"tenant-pii-{uuid4().hex[:8]}"
    key = api_keys.generate_key()
    monkeypatch.setenv("AGENTOPS_API_KEYS", api_keys.config_entry("bot", tenant, key, ("agent",)))
    return key


def _headers(key: str) -> dict:
    return {"Authorization": f"Bearer {key}"}


def _check(key: str, **body) -> dict:
    payload = {"agent_id": "support-bot", "action": "email:send", **body}
    resp = client.post("/api/v1/guard/check", json=payload, headers=_headers(key))
    assert resp.status_code == 200, resp.text
    return resp.json()


def test_default_allows_and_masks_the_audit_copy(agent_key):
    d = _check(agent_key, payload=f"Refund jane@example.com on card {VISA}", resource="mailto:jane@example.com")
    assert d["status"] == "allow", d
    assert sorted(d["violations"]) == ["pii:card", "pii:email"]
    stored = client.get(f"/api/v1/guard/decisions/{d['decision_id']}", headers=_headers(agent_key)).json()
    for text in (json.dumps(stored), json.dumps(d)):
        assert "jane@example.com" not in text and "4111" not in text
    assert "[PII:email]" in stored["payload"] and stored["redacted"] is True
    assert "[PII:email]" in stored["resource"]


def test_clean_action_has_no_pii_violations(agent_key):
    d = _check(agent_key, payload="Summarize Q4 retention")
    assert d["status"] == "allow" and d["violations"] == []


def test_approval_mode_holds_the_action(agent_key, monkeypatch):
    monkeypatch.setenv("AGENTOPS_GUARD_PII_MODE", "approval")
    d = _check(agent_key, args={"to": "jane@example.com", "body": "hi"})
    assert d["status"] == "pending" and d["approval_id"]
    assert "pii:email" in d["violations"]
    assert "need approval" in d["reason"]


def test_block_mode_denies_before_the_pipeline(agent_key, monkeypatch):
    monkeypatch.setenv("AGENTOPS_GUARD_PII_MODE", "block")
    d = _check(agent_key, args={"customer": {"aadhaar": AADHAAR}})
    assert d["status"] == "deny" and d["blocked_by"] == "pii"
    assert d["violations"] == ["pii:in_aadhaar"] and d["decision_id"].startswith("pii-")
    assert "1 Aadhaar number" in d["reason"]
    assert _check(agent_key, args={"amount": 10})["status"] == "allow"


def test_same_value_in_payload_and_args_counts_once(agent_key, monkeypatch):
    # The SDKs send a dict both as the payload (JSON) and as args.
    monkeypatch.setenv("AGENTOPS_GUARD_PII_MODE", "block")
    args = {"to": "priya@example.com"}
    d = _check(agent_key, payload=json.dumps(args), args=args)
    assert d["status"] == "deny" and "1 email address." in d["reason"]


def test_allowed_actions_pass_but_are_still_masked(agent_key, monkeypatch):
    monkeypatch.setenv("AGENTOPS_GUARD_PII_MODE", "block")
    monkeypatch.setenv("AGENTOPS_GUARD_PII_ALLOW_ACTIONS", "crm:")
    d = _check(agent_key, action="crm:update_contact", payload="phone +91 98765 43210")
    assert d["status"] == "allow" and d["violations"] == ["pii:phone"]
    assert "98765" not in d["payload"]


def test_off_mode_keeps_old_behaviour(agent_key, monkeypatch):
    monkeypatch.setenv("AGENTOPS_GUARD_PII_MODE", "off")
    d = _check(agent_key, payload="to jane@example.com")
    assert d["status"] == "allow" and d["violations"] == [] and "jane@example.com" in d["payload"]


def test_invalid_env_mode_denies_only_actions_with_pii(agent_key, monkeypatch):
    monkeypatch.setenv("AGENTOPS_GUARD_PII_MODE", "strict")
    d = _check(agent_key, payload="to jane@example.com")
    assert d["status"] == "deny" and "invalid" in d["reason"]
    assert _check(agent_key, payload="no personal data")["status"] == "allow"


def test_result_and_blocked_records_are_masked(agent_key):
    d = _check(agent_key, payload="ok")
    r = client.post(
        f"/api/v1/guard/decisions/{d['decision_id']}/result",
        json={"status": "succeeded", "output": "sent to jane@example.com"},
        headers=_headers(agent_key),
    )
    assert r.status_code == 200 and "jane@example.com" not in r.text
    b = client.post(
        "/api/v1/guard/blocked",
        json={
            "agent_id": "support-bot",
            "action": "email:send",
            "payload": "jane@example.com",
            "reason": "client refused jane@example.com",
            "blocked_by": "client",
        },
        headers=_headers(agent_key),
    )
    assert b.status_code == 200 and "jane@example.com" not in b.text


# ---------------------------------------------------------------- per-tenant policy (needs e2e5018)
def _require_pii_column():
    try:
        from sqlalchemy import text

        from app.db.config import create_runtime_engine

        with create_runtime_engine().connect() as conn:
            conn.execute(text("SELECT pii_policy FROM public.tenant_guard_policies WHERE false"))
    except Exception as exc:  # noqa: BLE001
        pytest.skip(f"e2e5018 not available: {exc}")


def test_tenant_policy_overrides_env_and_console_api(monkeypatch):
    from app.guard.policy_store import get_tenant_policy
    from app.security.operator_auth import hash_password
    from app.security.tenancy import upsert_console_user

    _require_pii_column()
    monkeypatch.setenv("AGENTOPS_DASHBOARD_AUTH", "on")
    monkeypatch.setenv("AGENTOPS_DASHBOARD_SESSION_SECRET", "x" * 48)
    monkeypatch.setenv("AGENTOPS_DASHBOARD_USERS", "")
    monkeypatch.setenv("AGENTOPS_GUARD_DURABLE", "off")
    monkeypatch.setenv("AGENTOPS_HTTP_RATE_LIMIT", "0")
    monkeypatch.delenv("AGENTOPS_GUARD_PII_MODE", raising=False)

    tenant = f"tenant-pii-{uuid4().hex[:8]}"
    username = f"adm{uuid4().hex[:6]}"
    pw = "a sufficiently long password"
    upsert_console_user(username, hash_password(pw), tenant_id=tenant, role="admin")
    c = TestClient(app)
    assert c.post("/api/v1/console/login", json={"username": username, "password": pw}).status_code == 200

    got = c.get("/api/v1/guard/console/policy").json()
    assert got["pii"]["mode"] == "redact" and "in_aadhaar" in got["pii_kinds"]

    base = {"deny_prefixes": [], "approval_required_prefixes": ["critical:"], "allowed_regions": ["us-east-1"]}
    bad = c.put("/api/v1/guard/console/policy", json={**base, "pii": {"mode": "warn"}})
    assert bad.status_code == 422 and "mode must be one of" in bad.text

    want = {"mode": "block", "kinds": ["email", "card"], "allow_actions": ["crm:"], "shadow": False}
    put = c.put("/api/v1/guard/console/policy", json={**base, "pii": want})
    assert put.status_code == 200, put.text
    assert put.json()["pii"] == want
    assert get_tenant_policy(tenant).pii == pii.parse_policy(want)

    # A save without pii (older console page) keeps it.
    assert c.put("/api/v1/guard/console/policy", json=base).status_code == 200
    assert c.get("/api/v1/guard/console/policy").json()["pii"] == want

    # Dry run: saved policy, then a draft. The response never echoes the raw value.
    t = c.post("/api/v1/guard/console/policy/pii/test", json={"action": "email:send", "text": "to jane@example.com"})
    assert t.status_code == 200 and t.json()["effect"] == "deny"
    assert "jane@example.com" not in t.text and t.json()["masked_text"] == "to [PII:email]"
    t = c.post(
        "/api/v1/guard/console/policy/pii/test",
        json={"action": "crm:update", "text": "to jane@example.com"},
    )
    assert t.json()["effect"] == "allow_and_mask"
    t = c.post(
        "/api/v1/guard/console/policy/pii/test",
        json={"action": "email:send", "text": "to jane@example.com", "pii": {"mode": "off"}},
    )
    assert t.json()["effect"] == "off"
