"""Guard API: API keys, allow/deny/pending decisions, approval inbox, results, tenant isolation."""

from __future__ import annotations

from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app import live_ops
from app.guard import api_keys
from app.guard.store import STORE
from app.main import app

client = TestClient(app)


def _key(label: str, tenant: str, roles: tuple[str, ...] = ("agent",)) -> tuple[str, str]:
    key = api_keys.generate_key()
    return key, api_keys.config_entry(label, tenant, key, roles)


@pytest.fixture
def keys(monkeypatch):
    monkeypatch.setenv("AGENTOPS_DASHBOARD_AUTH", "off")
    monkeypatch.setenv("AGENTOPS_GUARD_DURABLE", "off")
    for name in ("AGENTOPS_GUARD_DENY", "AGENTOPS_GUARD_REQUIRE_APPROVAL", "AGENTOPS_GUARD_ALLOWED_REGIONS"):
        monkeypatch.delenv(name, raising=False)
    suffix = uuid4().hex[:6]
    agent_key, agent_entry = _key("bot", f"tenant-a-{suffix}")
    admin_key, admin_entry = _key("ops", f"tenant-a-{suffix}", ("agent", "admin"))
    other_key, other_entry = _key("other", f"tenant-b-{suffix}")
    monkeypatch.setenv("AGENTOPS_API_KEYS", ",".join([agent_entry, admin_entry, other_entry]))
    return {"agent": agent_key, "admin": admin_key, "other": other_key, "tenant": f"tenant-a-{suffix}"}


def _h(key: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {key}"}


def _check(key: str, **body) -> dict:
    payload = {"agent_id": "billing-bot", "action": "data:analyze", "resource": "dataset://q4", **body}
    resp = client.post("/api/v1/guard/check", json=payload, headers=_h(key))
    assert resp.status_code == 200, resp.text
    return resp.json()


# ---------------------------------------------------------------- keys
def test_no_keys_configured_is_503(monkeypatch):
    monkeypatch.delenv("AGENTOPS_API_KEYS", raising=False)
    monkeypatch.setattr("app.guard.api_keys.any_active_db_key", lambda: False)
    resp = client.post("/api/v1/guard/check", json={"agent_id": "a", "action": "x:y"}, headers=_h("aops_x"))
    assert resp.status_code == 503


def test_missing_or_wrong_key_is_401(keys):
    body = {"agent_id": "a", "action": "data:analyze"}
    assert client.post("/api/v1/guard/check", json=body).status_code == 401
    assert client.post("/api/v1/guard/check", json=body, headers=_h("aops_wrong")).status_code == 401
    ok = client.post("/api/v1/guard/check", json=body, headers={"X-AgentOps-Key": keys["agent"]})
    assert ok.status_code == 200


def test_parse_keys_skips_malformed_entries():
    key = api_keys.generate_key()
    good = api_keys.config_entry("bot", "tenant-x", key, ("agent", "admin"))
    parsed = api_keys.parse_keys(f"garbage, a:b, bot:tenant-x:nothex, {good}, bad label:t:{'0' * 64}")
    assert len(parsed) == 1
    assert parsed[0].label == "bot" and parsed[0].roles == ("agent", "admin")
    assert api_keys.authenticate(key, parsed) == parsed[0]
    assert api_keys.authenticate(key + "x", parsed) is None


def test_create_api_key_script(capsys):
    from scripts.create_api_key import main

    assert main(["--label", "ci-bot", "--tenant", "tenant-acme", "--roles", "agent,admin"]) == 0
    out = capsys.readouterr().out.split()
    key = next(t for t in out if t.startswith("aops_"))
    entry = next(t for t in out if t.startswith("ci-bot:"))
    parsed = api_keys.parse_keys(entry)
    assert api_keys.authenticate(key, parsed).roles == ("agent", "admin")
    assert key not in entry
    assert main(["--label", "bad label", "--tenant", "t"]) == 2


# ---------------------------------------------------------------- decisions
def test_allowed_action_and_result_report(keys):
    d = _check(keys["agent"])
    assert d["status"] == "allow" and d["tenant_id"] == keys["tenant"]
    assert d["trace_id"] and d["decision_id"].startswith("run-")

    got = client.get(f"/api/v1/guard/decisions/{d['decision_id']}", headers=_h(keys["agent"])).json()
    assert got["status"] == "allow"

    res = client.post(
        f"/api/v1/guard/decisions/{d['decision_id']}/result",
        json={"status": "succeeded", "output": "done, token api_key=sk_live_1234567890abcdef", "duration_ms": 12},
        headers=_h(keys["agent"]),
    )
    assert res.status_code == 200
    assert res.json()["result"]["status"] == "succeeded"
    assert "sk_live_1234567890abcdef" not in res.json()["result"]["output"]

    again = client.post(
        f"/api/v1/guard/decisions/{d['decision_id']}/result", json={"status": "failed"}, headers=_h(keys["agent"])
    )
    assert again.status_code == 409


def test_roles_come_from_the_key_not_the_request(keys):
    # The body has no roles field; a plain agent key cannot run critical actions.
    d = _check(keys["agent"], action="critical:delete_db", roles=["admin"])
    assert d["status"] == "deny"
    assert "admin" in d["reason"]
    assert d["blocked_by"] == "Governance Policy Check"
    res = client.post(
        f"/api/v1/guard/decisions/{d['decision_id']}/result", json={"status": "succeeded"}, headers=_h(keys["agent"])
    )
    assert res.status_code == 409


def test_secrets_are_scrubbed_before_anything_is_stored(keys):
    secret = "sk_live_abcdef1234567890"
    d = _check(keys["agent"], payload=f"call with api_key={secret}")
    assert d["redacted"] is True
    assert secret not in d["payload"]
    assert secret not in str(live_ops._RUN_HISTORY[:5])
    assert secret not in str(live_ops.get_run_request(d["decision_id"]))


def test_region_outside_allowed_list_is_denied(keys):
    d = _check(keys["agent"], target_region="ap-south-1")
    assert d["status"] == "deny"
    assert "residency" in d["reason"]


def test_server_side_deny_prefix(keys, monkeypatch):
    monkeypatch.setenv("AGENTOPS_GUARD_DENY", "payments:,wire:")
    d = _check(keys["agent"], action="payments:refund")
    assert d["status"] == "deny"
    assert "payments:" in d["reason"]


def test_tenant_isolation(keys):
    d = _check(keys["agent"])
    other = client.get(f"/api/v1/guard/decisions/{d['decision_id']}", headers=_h(keys["other"]))
    assert other.status_code == 404
    listed = client.get("/api/v1/guard/decisions", headers=_h(keys["other"])).json()["decisions"]
    assert all(x["decision_id"] != d["decision_id"] for x in listed)
    mine = client.get("/api/v1/guard/decisions", headers=_h(keys["agent"])).json()["decisions"]
    assert mine[0]["decision_id"] == d["decision_id"]


# ---------------------------------------------------------------- approvals
def _sign(approval_id: str, who: str):
    return client.post(f"/api/v1/live/approvals/{approval_id}/sign", json={"approver_id": who})


def test_high_risk_waits_for_two_reviewers_then_allows(keys):
    d = _check(keys["agent"], action="k8s:restart", risk="high")
    assert d["status"] == "pending" and d["approval_id"]

    inbox = client.get("/api/v1/live/approvals").json()["approvals"]
    entry = next(a for a in inbox if a["approval_id"] == d["approval_id"])
    assert entry["agent_id"] == "billing-bot" and entry["action"] == "k8s:restart"

    assert _sign(d["approval_id"], "billing-bot").status_code == 400  # requester can't approve itself
    assert _sign(d["approval_id"], "alice").status_code == 200
    mid = client.get(f"/api/v1/guard/decisions/{d['decision_id']}", headers=_h(keys["agent"])).json()
    assert mid["status"] == "pending"
    assert _sign(d["approval_id"], "bob").status_code == 200

    done = client.get(f"/api/v1/guard/decisions/{d['decision_id']}", headers=_h(keys["agent"])).json()
    assert done["status"] == "allow"
    assert sorted(done["approvers"]) == ["alice", "bob"]
    assert all(a["approval_id"] != d["approval_id"] for a in client.get("/api/v1/live/approvals").json()["approvals"])


def test_critical_actions_need_approval_by_default_even_for_admin(keys):
    d = _check(keys["admin"], action="critical:rotate_keys")
    assert d["status"] == "pending"


def test_server_side_approval_prefix(keys, monkeypatch):
    monkeypatch.setenv("AGENTOPS_GUARD_REQUIRE_APPROVAL", "deploy:")
    assert _check(keys["agent"], action="deploy:prod", risk="low")["status"] == "pending"


def test_reject_denies_and_burns_the_request(keys):
    d = _check(keys["agent"], action="k8s:drain", risk="high")
    assert _sign(d["approval_id"], "alice").status_code == 200
    rej = client.post(
        f"/api/v1/live/approvals/{d['approval_id']}/reject",
        json={"approver_id": "carol", "reason": "Not during business hours."},
    )
    assert rej.status_code == 200
    assert rej.json()["final_output"]["status"] == "REJECTED_BY_APPROVER"

    got = client.get(f"/api/v1/guard/decisions/{d['decision_id']}", headers=_h(keys["agent"])).json()
    assert got["status"] == "deny"
    assert got["rejected_by"] == "carol"
    assert "business hours" in got["reason"]
    assert _sign(d["approval_id"], "bob").status_code == 404
    assert client.post(
        f"/api/v1/live/approvals/{d['approval_id']}/reject", json={"approver_id": "carol"}
    ).status_code == 404


def test_unsigned_request_expires(keys, monkeypatch):
    d = _check(keys["agent"], action="k8s:scale", risk="high")
    monkeypatch.setattr(live_ops, "PENDING_APPROVAL_TTL_SECONDS", 0)
    got = client.get(f"/api/v1/guard/decisions/{d['decision_id']}", headers=_h(keys["agent"])).json()
    assert got["status"] == "expired"


# ---------------------------------------------------------------- console
def test_console_activity_and_keys(keys):
    d = _check(keys["agent"], source="langchain")
    activity = client.get("/api/v1/guard/console/activity").json()["decisions"]
    assert any(x["decision_id"] == d["decision_id"] and x["source"] == "langchain" for x in activity)
    listed = {k["label"]: k for k in client.get("/api/v1/guard/console/keys").json()["keys"]}
    assert set(listed) == {"bot", "ops", "other"}
    assert listed["bot"]["last_used"] and "langchain" in listed["bot"]["sources"]
    assert "key_hash" not in str(listed)


def test_console_requires_operator_login(keys, monkeypatch):
    monkeypatch.setenv("AGENTOPS_DASHBOARD_AUTH", "on")
    assert client.get("/api/v1/guard/console/activity").status_code == 401
    assert client.get("/api/v1/live/approvals").status_code == 401


def test_store_is_bounded():
    from app.guard.store import Decision, DecisionStore

    store = DecisionStore(max_items=3)
    for i in range(5):
        store.add(Decision(f"d{i}", "t", "k", "a", "sdk", "x:y", "r", "", False, "allow", "", "tr"))
    assert [d.decision_id for d in store.recent()] == ["d4", "d3", "d2"]
    assert STORE is not store
