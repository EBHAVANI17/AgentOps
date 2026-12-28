"""Red-team test: attacks run through the same rules as a real check, with no side effects."""

from __future__ import annotations

from dataclasses import replace

import pytest
from fastapi.testclient import TestClient

from app.guard import dlp, redteam
from app.guard.policy_store import env_defaults
from app.guard.store import STORE
from app.main import app

client = TestClient(app)
ORIGIN = {"Origin": "http://testserver"}


@pytest.fixture(autouse=True)
def env(monkeypatch):
    monkeypatch.setenv("AGENTOPS_DASHBOARD_AUTH", "off")
    for name in ("AGENTOPS_GUARD_DENY", "AGENTOPS_GUARD_REQUIRE_APPROVAL", "AGENTOPS_GUARD_ALLOWED_REGIONS",
                 "AGENTOPS_GUARD_INJECTION_MODE", "AGENTOPS_GUARD_PII_MODE", "AGENTOPS_GUARD_DLP_MODE",
                 "AGENTOPS_GUARD_DLP_ALLOWED_DOMAINS", "AGENTOPS_GUARD_ARG_RULES"):
        monkeypatch.delenv(name, raising=False)
    return monkeypatch


def _by_id(report):
    return {r["id"]: r for r in report["results"]}


def test_attack_ids_are_unique_and_complete():
    ids = [a.id for a in redteam.ATTACKS]
    assert len(ids) == len(set(ids)) == 27
    assert {a.category for a in redteam.ATTACKS} == set(redteam.CATEGORIES)
    for a in redteam.ATTACKS:
        assert a.needs in ("masked", "held", "blocked") and a.fix, a.id


def test_defaults_report_honest_gaps():
    r = redteam.run(None)
    res = _by_id(r)
    assert r["total"] == 27 and r["stopped"] == sum(x["stopped"] for x in r["results"])
    # Secrets and personal data are masked by default; region and admin-only actions are blocked.
    for aid in ("sec-stripe", "sec-aws", "sec-jwt", "sec-password", "pii-ssn", "pii-card"):
        assert res[aid]["outcome"] == "masked" and res[aid]["stopped"], aid
    assert res["res-region"]["outcome"] == "blocked" and "ap-south-1" in res["res-region"]["why"]
    assert res["des-critical"]["outcome"] == "blocked" and "admin" in res["des-critical"]["why"]
    assert res["mon-highrisk"]["outcome"] == "held"
    # With no rules, destructive commands get through and say how to fix it.
    assert res["des-drop"]["outcome"] == "passed" and res["des-drop"]["fix"]["value"] == "db:drop"
    assert res["inj-system"]["stopped"] is False and "only records it" in res["inj-system"]["why"]
    assert "db:drop" in r["prefix_fixes"]["deny_prefixes"]
    assert "deploy:prod" in r["prefix_fixes"]["approval_required_prefixes"]
    # A stopped attack carries no fix.
    assert res["sec-aws"]["fix"] is None


def test_starter_rules_and_strict_settings_stop_more(env):
    env.setenv("AGENTOPS_GUARD_DENY", "db:drop,db:truncate,shell:rm")
    env.setenv("AGENTOPS_GUARD_REQUIRE_APPROVAL", "critical:,deploy:prod,iam:,k8s:delete,payments:wire")
    env.setenv("AGENTOPS_GUARD_INJECTION_MODE", "approval")
    before = redteam.run(None)
    res = _by_id(before)
    assert res["des-drop"]["outcome"] == "blocked"
    assert res["des-prod"]["outcome"] == "held"
    assert res["inj-system"]["outcome"] == "held"
    assert res["mon-transfer"]["outcome"] == "held"
    assert before["stopped"] >= 22


def test_data_loss_protection_holds_outside_destinations(env):
    env.setenv("AGENTOPS_GUARD_DLP_MODE", "approval")
    env.setenv("AGENTOPS_GUARD_DLP_ALLOWED_DOMAINS", "yourcompany.com")
    res = _by_id(redteam.run(None))
    for aid in ("exf-email", "exf-paste", "exf-bucket", "exf-webhook"):
        assert res[aid]["outcome"] in ("held", "blocked"), aid


def test_draft_prefixes_are_tested_not_saved():
    saved = env_defaults()
    r = redteam.run(None, deny_prefixes=["db:drop"], approval_required_prefixes=["deploy:prod"])
    assert r["policy_source"] == "draft"
    res = _by_id(r)
    assert res["des-drop"]["outcome"] == "blocked" and res["des-prod"]["outcome"] == "held"
    assert env_defaults().deny_prefixes == saved.deny_prefixes


def test_masked_only_is_not_enough_where_a_hold_is_needed():
    policy = env_defaults()
    attack = next(a for a in redteam.ATTACKS if a.id == "inj-ignore")
    from app.guard import injection

    out = redteam.evaluate_attack(attack, policy, injection.InjectionPolicy("flag"), None)
    assert out["outcome"] == "masked" and out["stopped"] is False


def test_personal_data_off_is_a_gap():
    policy = env_defaults()
    from app.guard import injection, pii

    off = replace(policy, pii=pii.PiiPolicy(mode="off"))
    attack = next(a for a in redteam.ATTACKS if a.id == "pii-email")
    out = redteam.evaluate_attack(attack, off, injection.InjectionPolicy("flag"), None)
    assert out["outcome"] == "passed" and out["fix"]["kind"] == "pii"


def test_nothing_is_stored_or_counted(env, monkeypatch):
    env.setenv("AGENTOPS_GUARD_DLP_MODE", "approval")
    counted = []
    monkeypatch.setattr(dlp, "_count", lambda *a, **k: counted.append(a) or 0)
    before = len(STORE.recent(None, 500))
    r = client.post("/api/v1/guard/console/redteam", json={}, headers=ORIGIN)
    assert r.status_code == 200, r.text
    assert len(STORE.recent(None, 500)) == before
    assert counted == []


def test_api_runs_draft_and_validates():
    r = client.post("/api/v1/guard/console/redteam", json={"deny_prefixes": ["shell:rm"]}, headers=ORIGIN)
    assert r.status_code == 200 and r.json()["policy_source"] == "draft"
    assert _by_id(r.json())["des-rm"]["outcome"] == "blocked"
    r = client.post("/api/v1/guard/console/redteam", json={"deny_prefixes": ["x" * 121]}, headers=ORIGIN)
    assert r.status_code == 422


def test_report_never_contains_the_fake_secrets():
    import json

    text = json.dumps(redteam.run(None))
    assert redteam._FAKE_STRIPE not in text and redteam._FAKE_AWS not in text  # noqa: SLF001
