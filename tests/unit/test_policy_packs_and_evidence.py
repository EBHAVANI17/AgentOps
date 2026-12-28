"""Policy packs (banking, healthcare, EU AI Act) and the compliance evidence pack."""

from __future__ import annotations

import uuid

import pytest
from fastapi.testclient import TestClient

from app import shared_state
from app.guard import dlp, injection, pii, policy_packs
from app.guard.arg_rules import parse_rules
from app.security import operator_auth

ORIGIN = {"Origin": "http://testserver"}


@pytest.mark.parametrize("pack", policy_packs.list_packs(), ids=lambda p: p["id"])
def test_every_pack_passes_the_real_validators(pack):
    pol = pack["policy"]
    parse_rules(pol["arg_rules"])
    pii.parse_policy(pol["pii"])
    dlp.parse_policy(pol["dlp"])
    injection.parse_policy(pol["injection"])
    assert pack["name"] and pack["summary"] and pack["helps_with"]


def test_get_pack_returns_a_copy():
    a = policy_packs.get_pack("banking")
    a["policy"]["deny_prefixes"].append("x")
    assert "x" not in policy_packs.get_pack("banking")["policy"]["deny_prefixes"]
    with pytest.raises(KeyError):
        policy_packs.get_pack("nope")


@pytest.fixture()
def admin(monkeypatch):
    tenant = f"tenant-ev-{uuid.uuid4().hex[:8]}"
    monkeypatch.setenv("AGENTOPS_DASHBOARD_AUTH", "on")
    monkeypatch.setenv("AGENTOPS_DASHBOARD_SESSION_SECRET", "s" * 40)
    monkeypatch.setenv("AGENTOPS_DASHBOARD_COOKIE_SECURE", "off")
    monkeypatch.setenv("AGENTOPS_DASHBOARD_USERS", "ann:" + operator_auth.hash_password("correct-horse-battery"))
    monkeypatch.setenv("AGENTOPS_DASHBOARD_USER_TENANTS", f"ann:{tenant}")
    shared_state.use_backend(None)
    for key in ("http:ip:testclient",):
        shared_state.clear(key)
    operator_auth.reset_login_throttle()
    from app.main import app

    c = TestClient(app, base_url="http://testserver")
    r = c.post("/api/v1/console/login", json={"username": "ann", "password": "correct-horse-battery"}, headers=ORIGIN)
    assert r.status_code == 200, r.text
    return c, tenant


def test_packs_endpoint(admin):
    c, _ = admin
    ids = [p["id"] for p in c.get("/api/v1/guard/console/policy/packs").json()["packs"]]
    assert {"banking", "healthcare", "eu_ai_act", "starter"} <= set(ids)


@pytest.mark.parametrize("pack_id", ["banking", "healthcare", "eu_ai_act", "starter"])
def test_each_pack_saves_through_the_normal_policy_path(admin, pack_id):
    from app.db.config import build_runtime_database_url

    try:
        build_runtime_database_url()
    except RuntimeError:
        pytest.skip("policy storage needs Postgres")
    c, tenant = admin
    pol = policy_packs.get_pack(pack_id)["policy"]
    r = c.put("/api/v1/guard/console/policy", json=pol, headers=ORIGIN)
    assert r.status_code == 200, r.text
    saved = c.get("/api/v1/guard/console/policy").json()
    assert saved["deny_prefixes"] == pol["deny_prefixes"]
    assert saved["dlp"]["mode"] == pol["dlp"]["mode"]


def test_evidence_pack(admin, monkeypatch):
    c, tenant = admin
    from app.security import demo

    # Reuse the demo's sample activity, aimed at this tenant.
    monkeypatch.setenv("AGENTOPS_DEMO_LOGIN", "on")
    monkeypatch.setenv("AGENTOPS_DEMO_TENANT", tenant)
    monkeypatch.setenv("AGENTOPS_SLACK_CHANNELS", "")
    demo.seed(force=True)

    r = c.get("/api/v1/guard/console/evidence?days=30")
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["tenant_id"] == tenant and d["generated_by"] == "ann"
    assert d["totals"]["decisions"] > 0 and d["totals"]["blocked"] > 0 and d["totals"]["waiting"] > 0
    assert all(i["status"] != "allow" or i["approvers"] for i in d["interventions"])
    assert "payload" not in d["interventions"][0]
    assert d["policy"]["tenant_id"] == tenant
    assert "checkpoint" in d["audit"]


def test_evidence_needs_an_admin(admin, monkeypatch):
    c, _ = admin
    monkeypatch.setenv("AGENTOPS_DEMO_LOGIN", "on")
    c.post("/api/v1/console/logout", headers=ORIGIN)
    assert c.get("/api/v1/guard/console/evidence").status_code == 401
    c.post("/api/v1/console/demo-login", headers=ORIGIN)  # a viewer
    assert c.get("/api/v1/guard/console/evidence").status_code == 403


def test_evidence_page_requires_sign_in(admin):
    c, _ = admin
    assert c.get("/evidence").status_code == 200
    c.post("/api/v1/console/logout", headers=ORIGIN)
    r = c.get("/evidence", follow_redirects=False)
    assert r.status_code == 303 and r.headers["location"] == "/login?next=/evidence"
