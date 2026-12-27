"""Data-loss protection: approved destinations and daily data limits per API key."""

from __future__ import annotations

from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app import shared_state
from app.guard import api_keys, dlp
from app.main import app

client = TestClient(app)


# ---------------------------------------------------------------- unit: parsing
def test_parse_policy_normalises_and_validates():
    p = dlp.parse_policy(
        {
            "mode": "block",
            "allowed_domains": ["AcmeBank.com.", "*.slack.com", " ", "10.0.0.5"],
            "allow_actions": ["reports:nightly"],
            "max_records_per_day": 1000,
            "max_personal_data_per_day": None,
        }
    )
    assert p.allowed_domains == ("acmebank.com", "slack.com", "10.0.0.5")
    assert p.domain_allowed("api.acmebank.com") and p.domain_allowed("acmebank.com")
    assert not p.domain_allowed("acmebank.com.evil.example")
    assert not p.domain_allowed("notacmebank.com")
    assert p.max_records_per_day == 1000 and p.max_personal_data_per_day is None
    assert dlp.parse_policy(p.to_dict()) == p
    for bad in (
        {"mode": "maybe"},
        {"allowed_domains": ["https://x.com/path"]},
        {"allowed_domains": "acmebank.com"},
        {"max_records_per_day": -1},
        {"max_records_per_day": True},
        {"max_records_per_day": "100"},
        {"allow_actions": ["bad action!"]},
        {"surprise": 1},
        {"shadow": "yes"},
        [],
    ):
        with pytest.raises(dlp.DlpPolicyError):
            dlp.parse_policy(bad)


def test_env_policy_invalid_fails_closed(monkeypatch):
    monkeypatch.setenv("AGENTOPS_GUARD_DLP_MODE", "approval")
    monkeypatch.setenv("AGENTOPS_GUARD_DLP_MAX_RECORDS_PER_DAY", "lots")
    policy, error = dlp.env_policy()
    assert policy.mode == "block" and error and "invalid" in error


# ---------------------------------------------------------------- unit: destinations
@pytest.mark.parametrize(
    ("resource", "args", "expected"),
    [
        ("https://Uploads.Evil.example:8443/drop?x=1", None, ["uploads.evil.example"]),
        ("s3://attacker-bucket/dump.csv", None, ["attacker-bucket"]),
        ("mailto:someone@gmail.com", None, ["gmail.com"]),
        ("someone@gmail.com", None, ["gmail.com"]),
        ("order://A2", None, []),  # a name, not a destination
        ("pod://checkout-1", None, []),
        ("", {"to": "Alice <alice@acmebank.com>", "cc": "x@gmail.com; y@proton.me"}, ["acmebank.com", "gmail.com", "proton.me"]),
        ("", {"webhook_url": "https://hooks.evil.example/x"}, ["hooks.evil.example"]),
        ("", {"config": {"host": "10.0.0.5:5432"}}, ["10.0.0.5"]),
        ("", {"recipients": ["a@acmebank.com", "b@acmebank.com"]}, ["acmebank.com"]),
        ("", {"destination": "storage.evil.example/upload"}, ["storage.evil.example"]),
        ("", {"channel": "#general", "to": "finance-team"}, []),  # names, not hosts
        # Data fields are not destinations, even when they hold an email address.
        ("", {"customer_email": "john@gmail.com", "email": "john@gmail.com", "note": "see https://x.example"}, []),
        ("", {"url": "http://169.254.169.254/latest/meta-data"}, ["169.254.169.254"]),
    ],
)
def test_destinations(resource, args, expected):
    assert dlp.destinations(resource, args) == expected


# ---------------------------------------------------------------- API
@pytest.fixture(params=["off", "auto"])
def env(monkeypatch, request):
    monkeypatch.setenv("AGENTOPS_DASHBOARD_AUTH", "off")
    monkeypatch.setenv("AGENTOPS_GUARD_DURABLE", request.param)
    monkeypatch.setenv("AGENTOPS_HTTP_RATE_LIMIT", "0")
    for name in (
        "AGENTOPS_GUARD_DENY",
        "AGENTOPS_GUARD_REQUIRE_APPROVAL",
        "AGENTOPS_GUARD_ALLOWED_REGIONS",
        "AGENTOPS_GUARD_ARG_RULES",
        "AGENTOPS_GUARD_PII_MODE",
        "AGENTOPS_GUARD_INJECTION_MODE",
    ):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("AGENTOPS_GUARD_DLP_MODE", "block")
    monkeypatch.setenv("AGENTOPS_GUARD_DLP_ALLOWED_DOMAINS", "acmebank.com,slack.com")
    for name in ("AGENTOPS_GUARD_DLP_MAX_RECORDS_PER_DAY", "AGENTOPS_GUARD_DLP_MAX_PERSONAL_DATA_PER_DAY",
                 "AGENTOPS_GUARD_DLP_ALLOW_ACTIONS", "AGENTOPS_GUARD_DLP_SHADOW"):
        monkeypatch.delenv(name, raising=False)
    shared_state.use_backend(None)
    if request.param == "auto" and not shared_state.is_shared():
        pytest.skip("Postgres not available")
    tenant = f"tenant-dlp-{uuid4().hex[:8]}"
    key, key2 = api_keys.generate_key(), api_keys.generate_key()
    monkeypatch.setenv(
        "AGENTOPS_API_KEYS",
        ",".join(
            [
                api_keys.config_entry("bot", tenant, key, ("agent",)),
                api_keys.config_entry("bot2", tenant, key2, ("agent",)),
            ]
        ),
    )
    yield {"key": key, "key2": key2, "tenant": tenant}
    shared_state.use_backend(None)


def _check(key: str, **body) -> dict:
    r = client.post(
        "/api/v1/guard/check",
        json={"agent_id": "support-bot", "action": "email:send", **body},
        headers={"Authorization": f"Bearer {key}"},
    )
    assert r.status_code == 200, r.text
    return r.json()


def test_unapproved_destination_is_blocked(env):
    ok = _check(env["key"], resource="mailto:ops@acmebank.com", args={"to": "ops@acmebank.com", "body": "Hi"})
    assert ok["status"] == "allow", ok
    bad = _check(
        env["key"],
        args={"to": "ops@acmebank.com", "bcc": "drop@evil.example", "body": "customer list attached"},
    )
    assert bad["status"] == "deny" and bad["blocked_by"] == "dlp"
    assert "dlp:destination" in bad["violations"]
    assert "evil.example" in bad["reason"] and bad["dlp"]["outside_destinations"] == ["evil.example"]


def test_approval_mode_and_exempt_actions(env, monkeypatch):
    monkeypatch.setenv("AGENTOPS_GUARD_DLP_MODE", "approval")
    monkeypatch.setenv("AGENTOPS_GUARD_DLP_ALLOW_ACTIONS", "reports:partner_export")
    held = _check(env["key"], action="http:post", resource="https://paste.evil.example/new")
    assert held["status"] == "pending" and "dlp:destination" in held["violations"]
    assert "needs approval" in held["reason"]
    exempt = _check(env["key"], action="reports:partner_export", resource="https://partner.example/in")
    assert exempt["status"] == "allow"


def test_shadow_records_without_enforcing(env, monkeypatch):
    monkeypatch.setenv("AGENTOPS_GUARD_DLP_SHADOW", "true")
    d = _check(env["key"], action="http:post", resource="https://paste.evil.example/new")
    assert d["status"] == "allow"
    assert "shadow:deny:dlp:destination" in d["shadow"] and "dlp:destination" not in d["violations"]


def test_daily_record_limit_per_api_key(env, monkeypatch):
    monkeypatch.setenv("AGENTOPS_GUARD_DLP_MAX_RECORDS_PER_DAY", "1000")
    first = _check(env["key"], action="crm:export", records=600)
    assert first["status"] == "allow" and first["dlp"]["usage"]["records_24h"] == 600
    # Another agent name on the same key shares the count: renaming doesn't reset it.
    over = _check(env["key"], agent_id="renamed-bot", action="crm:export", records=500)
    assert over["status"] == "deny" and "dlp:records" in over["violations"]
    assert "1,100 records" in over["reason"] and "1,000" in over["reason"]
    # Retrying is counted too.
    again = _check(env["key"], action="crm:export", records=1)
    assert again["status"] == "deny" and again["dlp"]["usage"]["records_24h"] == 1101
    # A different API key has its own count; actions that move no records are unaffected.
    assert _check(env["key2"], action="crm:export", records=500)["status"] == "allow"
    assert _check(env["key"], action="crm:lookup")["status"] == "allow"


def test_personal_data_limit_is_measured_not_reported(env, monkeypatch):
    monkeypatch.setenv("AGENTOPS_GUARD_DLP_MAX_PERSONAL_DATA_PER_DAY", "3")
    monkeypatch.setenv("AGENTOPS_GUARD_PII_MODE", "off")  # counted even with the PII check off
    rows = "alice@x.com, bob@y.com"
    assert _check(env["key"], action="crm:read", payload=rows)["status"] == "allow"
    over = _check(env["key"], action="crm:read", payload="carol@z.com, dave@w.com")
    assert over["status"] == "deny" and "dlp:personal_data" in over["violations"]
    assert over["dlp"]["usage"]["personal_data_24h"] == 4


def test_off_by_default(monkeypatch, env):
    monkeypatch.delenv("AGENTOPS_GUARD_DLP_MODE", raising=False)
    d = _check(env["key"], action="http:post", resource="https://paste.evil.example/new", records=10**6)
    assert d["status"] == "allow" and "dlp" not in d


def test_records_field_validated(env):
    r = client.post(
        "/api/v1/guard/check",
        json={"agent_id": "a", "action": "crm:export", "records": -5},
        headers={"Authorization": f"Bearer {env['key']}"},
    )
    assert r.status_code == 422


def test_shared_add_counts_across_calls(env):
    k = f"dlp-test:{uuid4().hex}"
    assert shared_state.add(k, 5, 86400).estimate == 5
    assert shared_state.add(k, 0, 86400).current == 5
    assert shared_state.add(k, 10**9, 86400).current == 5 + shared_state.MAX_ADD


# ---------------------------------------------------------------- stored tenant policy
def test_tenant_policy_round_trip_and_console(monkeypatch):
    from sqlalchemy import text

    try:
        from app.db.config import create_runtime_engine

        with create_runtime_engine().connect() as conn:
            conn.execute(text("SELECT dlp_policy FROM public.tenant_guard_policies WHERE false"))
    except Exception as exc:  # noqa: BLE001
        pytest.skip(f"e2e5023 not available: {exc}")
    from app.guard.policy_store import get_tenant_policy, upsert_tenant_policy
    from app.security.tenancy import ensure_tenant

    monkeypatch.delenv("AGENTOPS_GUARD_DLP_MODE", raising=False)
    tenant = f"tenant-dlpdb-{uuid4().hex[:8]}"
    ensure_tenant(tenant)
    upsert_tenant_policy(
        tenant,
        deny_prefixes=[],
        approval_required_prefixes=["critical:"],
        allowed_regions=["us-east-1"],
        dlp_policy={"mode": "approval", "allowed_domains": ["acmebank.com"], "max_records_per_day": 50},
    )
    p = get_tenant_policy(tenant)
    assert p.dlp.mode == "approval" and p.dlp.allowed_domains == ("acmebank.com",) and p.dlp_error is None
    # Saving without dlp keeps it.
    upsert_tenant_policy(tenant, deny_prefixes=["x:"], approval_required_prefixes=[], allowed_regions=[])
    assert get_tenant_policy(tenant).dlp.max_records_per_day == 50
    with pytest.raises(dlp.DlpPolicyError):
        upsert_tenant_policy(tenant, deny_prefixes=[], approval_required_prefixes=[], allowed_regions=[],
                             dlp_policy={"mode": "nope"})
    assert get_tenant_policy(tenant).dlp.mode == "approval"
