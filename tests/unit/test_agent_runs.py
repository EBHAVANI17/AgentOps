"""Agent runs: limits, loop detection, scope, delegation, plan approval, kill switch."""

from __future__ import annotations

from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app.audit import chain
from app.guard import api_keys, runs
from app.main import app

client = TestClient(app)


@pytest.fixture(params=["off", "auto"])
def env(monkeypatch, request):
    """Fresh tenant. "auto" uses Postgres when it is up (skips the Postgres-only parts otherwise)."""
    monkeypatch.setenv("AGENTOPS_DASHBOARD_AUTH", "off")
    monkeypatch.setenv("AGENTOPS_GUARD_DURABLE", request.param)
    monkeypatch.setenv("AGENTOPS_HTTP_RATE_LIMIT", "0")
    for name in (
        "AGENTOPS_GUARD_DENY",
        "AGENTOPS_GUARD_REQUIRE_APPROVAL",
        "AGENTOPS_GUARD_ALLOWED_REGIONS",
        "AGENTOPS_GUARD_ARG_RULES",
        "AGENTOPS_REVIEWER_KEYS",
        "AGENTOPS_REVIEWER_KEYS_REQUIRED",
        "AGENTOPS_RUN_MAX_STEPS",
        "AGENTOPS_RUN_PLAN_QUORUM",
    ):
        monkeypatch.delenv(name, raising=False)
    runs.use_backend(None)
    chain.use_backend(None)
    if request.param == "auto" and runs.backend().name != "postgres":
        pytest.skip("Postgres not available")
    key = api_keys.generate_key()
    other = api_keys.generate_key()
    tenant = f"tenant-run-{uuid4().hex[:8]}"
    monkeypatch.setenv(
        "AGENTOPS_API_KEYS",
        ",".join(
            [
                api_keys.config_entry("bot", tenant, key, ("agent",)),
                api_keys.config_entry("other", f"{tenant}-x", other, ("agent",)),
            ]
        ),
    )
    yield {"key": key, "other": other, "tenant": tenant}
    runs.use_backend(None)
    chain.use_backend(None)


def _h(key: str) -> dict:
    return {"Authorization": f"Bearer {key}"}


def _run(env, **body) -> dict:
    r = client.post("/api/v1/guard/runs", json={"agent_id": "planner", **body}, headers=_h(env["key"]))
    assert r.status_code == 200, r.text
    return r.json()


def _check(env, run_id: str, action: str = "data:analyze", agent: str = "planner", **body) -> dict:
    r = client.post(
        "/api/v1/guard/check",
        json={"agent_id": agent, "action": action, "run_id": run_id, **body},
        headers=_h(env["key"]),
    )
    assert r.status_code == 200, r.text
    return r.json()


def _console(env, method: str, path: str, **body):
    return client.request(
        method, f"/api/v1/guard/console/runs/{path}", params={"tenant_id": env["tenant"]}, json=body or None
    )


# ---------------------------------------------------------------- limits and loops
def test_step_limit_and_budget_shown(env):
    run = _run(env, limits={"max_steps": 2})
    a = _check(env, run["run_id"], resource="dataset://a")
    assert a["status"] == "allow" and a["run_id"] == run["run_id"]
    assert a["run"]["remaining"]["steps"] == 1
    assert _check(env, run["run_id"], resource="dataset://b")["status"] == "allow"
    third = _check(env, run["run_id"], resource="dataset://c")
    assert third["status"] == "deny" and third["blocked_by"] == "run"
    assert "run:max_steps" in third["violations"] and "Step limit" in third["reason"]
    state = client.get(f"/api/v1/guard/runs/{run['run_id']}", headers=_h(env["key"])).json()
    assert state["steps"] == 2 and state["denied_steps"] == 1 and len(state["decisions"]) == 3


def test_token_budget(env):
    run = _run(env, limits={"max_tokens": 1000})
    assert _check(env, run["run_id"], estimated_tokens=800)["status"] == "allow"
    over = _check(env, run["run_id"], estimated_tokens=300, resource="x")
    assert over["status"] == "deny" and "run:max_tokens" in over["violations"]


def test_loop_detection_counts_identical_calls_only(env):
    run = _run(env, limits={"max_repeats": 2})
    same = {"resource": "ticket://1", "args": {"q": "status"}}
    assert _check(env, run["run_id"], **same)["status"] == "allow"
    assert _check(env, run["run_id"], **same)["status"] == "allow"
    looped = _check(env, run["run_id"], **same)
    assert looped["status"] == "deny" and "run:loop" in looped["violations"]
    # A different argument is a different call.
    assert _check(env, run["run_id"], resource="ticket://1", args={"q": "owner"})["status"] == "allow"


def test_time_limit(env, monkeypatch):
    run = _run(env, limits={"max_seconds": 60})
    monkeypatch.setattr(runs.Run, "elapsed_seconds", lambda self: 61.0)
    late = _check(env, run["run_id"])
    assert late["status"] == "deny" and "run:max_seconds" in late["violations"]


# ---------------------------------------------------------------- scope and delegation
def test_scope_and_wrong_agent(env):
    run = _run(env, allowed_actions=["crm:*", "email:send"])
    assert _check(env, run["run_id"], action="crm:lookup")["status"] == "allow"
    out = _check(env, run["run_id"], action="payments:refund")
    assert out["status"] == "deny" and "run:scope" in out["violations"]
    wrong = _check(env, run["run_id"], action="crm:lookup", agent="someone-else")
    assert wrong["status"] == "deny" and "run:wrong_agent" in wrong["violations"]


def test_sub_agent_can_only_narrow(env):
    parent = _run(env, allowed_actions=["crm:", "email:send"], limits={"max_steps": 5})
    too_wide = client.post(
        "/api/v1/guard/runs",
        json={"agent_id": "researcher", "parent_run_id": parent["run_id"], "allowed_actions": ["payments:*"]},
        headers=_h(env["key"]),
    )
    assert too_wide.status_code == 403
    child = _run(env, agent_id="researcher", parent_run_id=parent["run_id"], allowed_actions=["crm:lookup"],
                 limits={"max_steps": 100})
    assert child["max_steps"] == 5  # capped at what the parent has left
    assert child["depth"] == 1 and child["root_run_id"] == parent["run_id"]
    inherit = _run(env, agent_id="writer", parent_run_id=parent["run_id"])
    assert inherit["allowed_actions"] == ["crm:", "email:send"]

    assert _check(env, child["run_id"], action="crm:lookup", agent="researcher")["status"] == "allow"
    assert _check(env, child["run_id"], action="email:send", agent="researcher")["status"] == "deny"
    # The child's steps count against the parent too.
    tree = client.get(f"/api/v1/guard/runs/{parent['run_id']}", headers=_h(env["key"])).json()
    assert tree["steps"] == 1
    assert {c["run_id"] for c in tree["children"]} == {child["run_id"], inherit["run_id"]}


def test_delegated_budget_is_shared(env):
    parent = _run(env, limits={"max_steps": 2})
    child = _run(env, agent_id="worker", parent_run_id=parent["run_id"])
    assert _check(env, parent["run_id"], resource="a")["status"] == "allow"
    assert _check(env, child["run_id"], agent="worker", resource="b")["status"] == "allow"
    blocked = _check(env, child["run_id"], agent="worker", resource="c")
    assert blocked["status"] == "deny" and "parent run" in blocked["reason"]


def test_depth_limit(env, monkeypatch):
    monkeypatch.setenv("AGENTOPS_RUN_MAX_DEPTH", "1")
    a = _run(env)
    b = _run(env, agent_id="b", parent_run_id=a["run_id"])
    r = client.post(
        "/api/v1/guard/runs", json={"agent_id": "c", "parent_run_id": b["run_id"]}, headers=_h(env["key"])
    )
    assert r.status_code == 409


def test_kill_switch_stops_the_whole_tree(env):
    parent = _run(env)
    child = _run(env, agent_id="worker", parent_run_id=parent["run_id"])
    stop = _console(env, "POST", f"{parent['run_id']}/stop", approver_id="oncall", reason="Runaway costs")
    assert stop.status_code == 200 and stop.json()["status"] == "stopped"
    mine = _check(env, parent["run_id"])
    theirs = _check(env, child["run_id"], agent="worker")
    assert mine["status"] == theirs["status"] == "deny"
    assert "Runaway costs" in theirs["reason"] and "Parent run" in theirs["reason"]
    new_child = client.post(
        "/api/v1/guard/runs", json={"agent_id": "x", "parent_run_id": parent["run_id"]}, headers=_h(env["key"])
    )
    assert new_child.status_code == 409


def test_finish_and_unknown_run(env):
    run = _run(env)
    done = client.post(f"/api/v1/guard/runs/{run['run_id']}/finish", json={"agent_id": "planner"}, headers=_h(env["key"]))
    assert done.status_code == 200 and done.json()["status"] == "completed"
    assert _check(env, run["run_id"])["status"] == "deny"
    missing = client.post(
        "/api/v1/guard/check", json={"agent_id": "planner", "action": "x:y", "run_id": "nope"}, headers=_h(env["key"])
    )
    assert missing.status_code == 404


def test_runs_are_tenant_scoped(env):
    run = _run(env)
    assert client.get(f"/api/v1/guard/runs/{run['run_id']}", headers=_h(env["other"])).status_code == 404
    r = client.post(
        "/api/v1/guard/check",
        json={"agent_id": "planner", "action": "x:y", "run_id": run["run_id"]},
        headers=_h(env["other"]),
    )
    assert r.status_code == 404
    same_id = client.post(
        "/api/v1/guard/runs", json={"agent_id": "planner", "run_id": run["run_id"]}, headers=_h(env["other"])
    )
    assert same_id.status_code == 200  # ids are per tenant
    dup = client.post("/api/v1/guard/runs", json={"agent_id": "planner", "run_id": run["run_id"]}, headers=_h(env["key"]))
    assert dup.status_code == 409


# ---------------------------------------------------------------- plans
def _plan(env, run_id: str, steps: list[dict], agent: str = "planner"):
    return client.post(
        f"/api/v1/guard/runs/{run_id}/plan", json={"agent_id": agent, "steps": steps}, headers=_h(env["key"])
    )


def test_approved_plan_replaces_per_step_approval(env):
    run = _run(env)
    plan = _plan(env, run["run_id"], [{"action": "k8s:restart", "resource": "deploy://api", "max_times": 1}])
    assert plan.status_code == 200 and plan.json()["plan_status"] == "pending"
    assert _console(env, "POST", f"{run['run_id']}/plan/approve", approver_id="planner").status_code == 400
    assert _console(env, "POST", f"{run['run_id']}/plan/approve", approver_id="alice").json()["plan_status"] == "pending"
    assert _console(env, "POST", f"{run['run_id']}/plan/approve", approver_id="alice").status_code == 400
    approved = _console(env, "POST", f"{run['run_id']}/plan/approve", approver_id="bob").json()
    assert approved["plan_status"] == "approved" and approved["plan_approvers"] == ["alice", "bob"]

    # High risk would normally pause for two reviewers; the plan already has them.
    ok = _check(env, run["run_id"], action="k8s:restart", resource="deploy://api", risk="high")
    assert ok["status"] == "allow" and sorted(ok["approvers"]) == ["alice", "bob"]
    assert "approved plan" in ok["reason"]
    # Its single use is spent: the next one goes back to a reviewer.
    again = _check(env, run["run_id"], action="k8s:restart", resource="deploy://api", risk="high", payload="2")
    assert again["status"] == "pending" and "run:outside_plan" in again["violations"]
    # Not in the plan at all, even low risk: needs a reviewer.
    off_plan = _check(env, run["run_id"], action="data:export", risk="low")
    assert off_plan["status"] == "pending" and "approved plan" in off_plan["reason"]


def test_plan_does_not_override_hard_rules(env, monkeypatch):
    monkeypatch.setenv("AGENTOPS_GUARD_DENY", "db:drop")
    monkeypatch.setenv("AGENTOPS_RUN_PLAN_QUORUM", "1")
    run = _run(env)
    _plan(env, run["run_id"], [{"action": "db:*", "max_times": 3}])
    _console(env, "POST", f"{run['run_id']}/plan/approve", approver_id="alice")
    assert _check(env, run["run_id"], action="db:drop_table")["status"] == "deny"
    assert _check(env, run["run_id"], action="db:read", resource="r2")["status"] == "allow"


def test_require_plan(env, monkeypatch):
    monkeypatch.setenv("AGENTOPS_RUN_PLAN_QUORUM", "1")
    run = _run(env, require_plan=True, allowed_actions=["crm:*"])
    blocked = _check(env, run["run_id"], action="crm:lookup")
    assert blocked["status"] == "deny" and "run:plan_required" in blocked["violations"]
    assert _plan(env, run["run_id"], [{"action": "payments:refund"}]).status_code == 403  # outside scope
    assert _plan(env, run["run_id"], [{"action": "crm:lookup"}], agent="intruder").status_code == 403
    assert _plan(env, run["run_id"], [{"action": "crm:lookup", "max_times": 2}]).status_code == 200
    assert _check(env, run["run_id"], action="crm:lookup")["status"] == "deny"  # still pending
    _console(env, "POST", f"{run['run_id']}/plan/approve", approver_id="alice")
    assert _check(env, run["run_id"], action="crm:lookup", resource="a")["status"] == "allow"
    # Sub-agents inherit require_plan.
    child = _run(env, agent_id="w", parent_run_id=run["run_id"])
    assert child["require_plan"] is True


def test_rejected_plan_and_resubmit(env, monkeypatch):
    monkeypatch.setenv("AGENTOPS_RUN_PLAN_QUORUM", "1")
    run = _run(env, require_plan=True)
    _plan(env, run["run_id"], [{"action": "crm:lookup"}])
    rej = _console(env, "POST", f"{run['run_id']}/plan/reject", approver_id="alice", reason="Too broad")
    assert rej.json()["plan_status"] == "rejected" and rej.json()["plan_reject_reason"] == "Too broad"
    assert "rejected" in _check(env, run["run_id"], action="crm:lookup")["reason"]
    again = _plan(env, run["run_id"], [{"action": "crm:lookup"}]).json()
    assert again["plan_status"] == "pending" and again["plan_version"] == 2 and again["plan_approvers"] == []


def test_plan_signatures_and_audit_chain(env, monkeypatch):
    monkeypatch.setenv("AGENTOPS_RUN_PLAN_QUORUM", "1")
    run = _run(env)
    _plan(env, run["run_id"], [{"action": "crm:lookup"}])
    payload = client.get(
        f"/api/v1/guard/console/runs/{run['run_id']}/plan/signing-payload",
        params={"tenant_id": env["tenant"], "approver_id": "alice"},
    )
    assert payload.status_code == 200
    claims = payload.json()["claims"]
    assert claims["tool_name"] == "run.plan" and claims["approval_id"].startswith(f"plan:{run['run_id']}:v1")
    _console(env, "POST", f"{run['run_id']}/plan/approve", approver_id="alice")
    _check(env, run["run_id"], action="crm:lookup")
    _console(env, "POST", f"{run['run_id']}/stop", approver_id="alice")
    kinds = [e.event_type for e in chain.entries(env["tenant"], limit=1000)]
    for kind in ("run.created", "run.plan_submitted", "approval.signed", "run.plan_approved", "run.stopped"):
        assert kind in kinds
    created = [e for e in chain.entries(env["tenant"], limit=1000) if e.event_type == "decision.created"]
    assert created and '"run_id":"' + run["run_id"] in created[-1].body
    assert chain.verify(env["tenant"])["ok"]


def test_console_lists_runs(env):
    run = _run(env, goal="Close Q4 tickets")
    listed = client.get("/api/v1/guard/console/runs", params={"tenant_id": env["tenant"]}).json()["runs"]
    assert listed[0]["run_id"] == run["run_id"] and listed[0]["goal"] == "Close Q4 tickets"
    assert "repeats" not in listed[0] and "plan_signatures" not in listed[0]
    assert client.get("/api/v1/guard/console/runs").status_code == 400  # no tenant


# ---------------------------------------------------------------- patterns
@pytest.mark.parametrize(
    "outer,inner,ok",
    [
        ("crm:", "crm:lookup", True),
        ("crm:*", "crm:", True),
        ("crm:*", "crmx:a", False),
        ("crm:lookup", "crm:*", False),
        ("*", "anything:at_all", True),
        ("crm:lookup", "crm:lookup", True),
        ("crm:read*", "crm:*", False),
    ],
)
def test_covers(outer, inner, ok):
    assert runs.covers(outer, inner) is ok


def test_bad_patterns_rejected(env):
    r = client.post("/api/v1/guard/runs", json={"agent_id": "p", "allowed_actions": ["crm:*x"]}, headers=_h(env["key"]))
    assert r.status_code == 422


# ---------------------------------------------------------------- Python SDK
class _AppTransport:
    def request(self, method, path, *, json=None, headers=None):
        from agentops_client.client import TransportResponse

        r = client.request(method, path, json=json, headers=headers)
        try:
            body = r.json()
        except ValueError:
            body = r.text
        return TransportResponse(r.status_code, body, dict(r.headers))


def test_python_sdk_runs(env, monkeypatch):
    from agentops_client.guard import Guard, GuardUnavailable

    monkeypatch.setenv("AGENTOPS_RUN_PLAN_QUORUM", "1")
    guard = Guard("http://test", env["key"], agent_id="planner", transport=_AppTransport())
    run = guard.start_run("Restart the API", max_steps=10, allowed_actions=["k8s:*"])
    assert guard.run_id is None and run.run_id
    run.submit_plan([{"action": "k8s:restart", "resource": "deploy://api"}])
    _console(env, "POST", f"{run.run_id}/plan/approve", approver_id="alice")
    assert run.wait_for_plan(timeout=1)["plan_status"] == "approved"
    d = run.check("k8s:restart", "deploy://api", risk="high")
    assert d.allowed and d.decision_id

    sub = run.delegate("researcher", allowed_actions=["k8s:logs"])
    assert sub.agent_id == "researcher" and sub.run_id != run.run_id
    assert sub.check("k8s:logs", "pod://api-1").allowed
    assert sub.check("k8s:restart", "deploy://api").status == "deny"
    with pytest.raises(GuardUnavailable) as exc:
        run.delegate("x", allowed_actions=["payments:*"])
    assert exc.value.status_code == 403
    state = run.run_state()
    assert state["steps"] == 2 and [c["agent_id"] for c in state["children"]] == ["researcher"]
    assert run.finish_run()["status"] == "completed"


def test_parallel_checks_never_overspend(env):
    """Parallel branches of one run share one budget: the lock on the run makes it exact."""
    from concurrent.futures import ThreadPoolExecutor

    run = runs.create(env["tenant"], "planner", limits={"max_steps": 5})

    def one(i: int) -> bool:
        out = runs.evaluate(
            env["tenant"], run.run_id, agent_id="planner", action="data:analyze",
            resource=f"r{i}", tokens=1, fp=runs.fingerprint("data:analyze", f"r{i}", None, ""),
        )
        return not out.deny

    with ThreadPoolExecutor(max_workers=8) as pool:
        allowed = sum(pool.map(one, range(20)))
    assert allowed == 5
    state = runs.get(env["tenant"], run.run_id)
    assert state.steps == 5 and state.denied_steps == 15
