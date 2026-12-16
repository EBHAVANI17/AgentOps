"""Unit tests for the live AgentOps execution dashboard and API."""

from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app import live_ops
from app.main import app

client = TestClient(app)


@pytest.fixture(autouse=True)
def _console_login_off(monkeypatch):
    # These tests cover console behaviour; operator login is tested in test_dashboard_auth.py.
    monkeypatch.setenv("AGENTOPS_DASHBOARD_AUTH", "off")
    monkeypatch.setenv("AGENTOPS_HTTP_RATE_LIMIT", "0")


def _tenant(prefix: str) -> str:
    # Unique tenant per test so the shared quota buckets never couple tests.
    return f"{prefix}-{uuid4().hex[:8]}"


def _approval_run(agent_id: str = "agent-deploy") -> str:
    resp = client.post(
        "/api/v1/live/run",
        json={
            "agent_id": agent_id,
            "tenant_id": _tenant("t-quorum"),
            "roles": ["admin"],
            "action": "critical:rotate_keys",
            "resource": "kms://prod",
            "target_region": "us-east-1",
            "payload": "rotate keys",
            "require_approval": True,
        },
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["final_state"] == "AWAITING_APPROVAL"
    return data["approval_id"]


def test_dashboard_html_served():
    resp = client.get("/")
    assert resp.status_code == 200
    assert "AgentOps Platform" in resp.text
    assert "/api/v1/live/approvals/" in resp.text


def test_dashboard_html_escapes_untrusted_values():
    """The page must escape server/user values before putting them in innerHTML."""
    html = client.get("/").text
    assert "function esc(" in html
    assert "${esc(s.explanation)}" in html
    assert "${esc(n.action)}" in html
    # No raw interpolation inside the HTML templates (the Markdown download is plain text).
    assert "— ${s.explanation}</div>" not in html
    assert "<br/>${n.action}<br/>" not in html
    # HTTP errors are surfaced instead of crashing renderResult.
    assert "async function fetchJson(" in html
    assert "if (!r.ok)" in html


def test_list_scenarios_and_normal_run():
    sc_resp = client.get("/api/v1/live/scenarios")
    assert sc_resp.status_code == 200
    scenarios = sc_resp.json()["scenarios"]
    assert len(scenarios) >= 8

    run_resp = client.post("/api/v1/live/run", json=scenarios[0]["request"])
    assert run_resp.status_code == 200
    data = run_resp.json()
    assert data["allowed"] is True
    assert data["final_state"] == "COMPLETED"
    assert len(data["steps"]) == 9
    assert len(data["dag_stages"]) == 4
    assert data["final_output"]["model_provider"] == "openai-us-primary"


def test_critical_action_blocked_for_non_admin():
    resp = client.post(
        "/api/v1/live/run",
        json={
            "agent_id": "agent-junior",
            "tenant_id": _tenant("t1"),
            "roles": ["analyst"],
            "action": "critical:delete_db",
            "resource": "postgres://prod",
            "target_region": "us-east-1",
            "payload": "drop table",
        },
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["allowed"] is False
    assert data["final_state"] == "FAILED"
    assert data["steps"][-1]["status"] == "BLOCKED"


def test_data_residency_violation_blocked():
    resp = client.post(
        "/api/v1/live/run",
        json={
            "agent_id": "agent-admin",
            "tenant_id": _tenant("t-residency"),
            "roles": ["admin"],
            "action": "data:analyze",
            "resource": "dataset://sales",
            "target_region": "ap-south-1",
            "payload": "analyze",
        },
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["allowed"] is False
    assert data["final_state"] == "FAILED"
    assert data["final_output"]["status"] == "BLOCKED_BY_POLICY"


def test_secret_scrubber_redacts_api_key():
    resp = client.post(
        "/api/v1/live/run",
        json={
            "agent_id": "agent-1",
            "tenant_id": _tenant("t1"),
            "roles": ["analyst"],
            "action": "ticket:triage",
            "resource": "queue://support",
            "target_region": "us-east-1",
            "payload": "api_key=sk_live_1234567890abcdef",
        },
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["allowed"] is True
    assert "sk_live_1234567890abcdef" not in data["final_output"]["scrubbed_payload"]
    assert "[REDACTED_API_KEY]" in data["final_output"]["scrubbed_payload"]


def test_cyclic_dag_aborts_safely():
    resp = client.post(
        "/api/v1/live/run",
        json={
            "agent_id": "agent-1",
            "tenant_id": _tenant("t1"),
            "roles": ["admin"],
            "action": "workflow:run",
            "resource": "pipeline://etl",
            "target_region": "us-east-1",
            "payload": "test cycle",
            "simulate_cycle": True,
        },
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["allowed"] is False
    assert data["final_state"] == "FAILED"
    assert data["final_output"]["status"] == "DAG_CYCLE_ABORTED"


def test_hitl_quorum_approval_and_resume():
    approval_id = _approval_run()

    # First signature
    s1 = client.post(f"/api/v1/live/approvals/{approval_id}/sign", json={"approver_id": "alice"})
    assert s1.status_code == 200
    assert s1.json()["final_state"] == "AWAITING_APPROVAL"
    assert s1.json()["approvals_collected"] == ["alice"]

    # Second signature reaches 2-of-2 quorum and completes
    s2 = client.post(f"/api/v1/live/approvals/{approval_id}/sign", json={"approver_id": "bob"})
    assert s2.status_code == 200
    d2 = s2.json()
    assert d2["final_state"] == "COMPLETED"
    assert d2["allowed"] is True
    assert d2["approval_status"] == "APPROVED"

    # Consumed: the same approval cannot be signed again.
    s3 = client.post(f"/api/v1/live/approvals/{approval_id}/sign", json={"approver_id": "carol"})
    assert s3.status_code == 404


def test_sign_unknown_approval_returns_404():
    resp = client.post(f"/api/v1/live/approvals/{uuid4()}/sign", json={"approver_id": "alice"})
    assert resp.status_code == 404
    assert resp.headers["content-type"].startswith("application/problem+json")


def test_same_approver_cannot_sign_twice():
    approval_id = _approval_run()
    assert client.post(f"/api/v1/live/approvals/{approval_id}/sign", json={"approver_id": "alice"}).status_code == 200
    again = client.post(f"/api/v1/live/approvals/{approval_id}/sign", json={"approver_id": "alice"})
    assert again.status_code == 400
    assert "already submitted" in again.json()["detail"]


def test_requesting_agent_cannot_self_approve():
    approval_id = _approval_run(agent_id="agent-self")
    resp = client.post(f"/api/v1/live/approvals/{approval_id}/sign", json={"approver_id": "Agent-Self"})
    assert resp.status_code == 400
    assert "cannot sign its own approval" in resp.json()["detail"]


def test_expired_pending_approval_is_purged(monkeypatch):
    approval_id = _approval_run()
    assert approval_id in live_ops._PENDING_RUNS
    # Pretend the TTL elapsed.
    live_ops._PENDING_RUNS[approval_id]["created_monotonic"] -= live_ops.PENDING_APPROVAL_TTL_SECONDS + 1
    resp = client.post(f"/api/v1/live/approvals/{approval_id}/sign", json={"approver_id": "alice"})
    assert resp.status_code == 404
    assert approval_id not in live_ops._PENDING_RUNS


def test_run_history_includes_awaiting_approval_runs():
    approval_id = _approval_run()
    resp = client.get("/api/v1/live/runs")
    assert resp.status_code == 200
    runs = resp.json()["runs"]
    assert any(r.get("approval_id") == approval_id and r["final_state"] == "AWAITING_APPROVAL" for r in runs)
    assert len(runs) <= live_ops._MAX_HISTORY


def test_invalid_request_returns_422_problem_details():
    resp = client.post("/api/v1/live/run", json={"estimated_tokens": 500_001, "agent_id": ""})
    assert resp.status_code == 422
    body = resp.json()
    fields = {e["field"] for e in body["errors"]}
    assert {"estimated_tokens", "agent_id"} <= fields


@pytest.mark.parametrize("flag", ["false", "0", "off"])
def test_dashboard_disabled_by_env_flag(monkeypatch, flag):
    monkeypatch.setenv("AGENTOPS_ENABLE_LIVE_DASHBOARD", flag)
    assert client.get("/").status_code == 404
    assert client.get("/api/v1/live/scenarios").status_code == 404
    assert client.get("/api/v1/live/runs").status_code == 404
    assert client.post("/api/v1/live/run", json={}).status_code == 404
    # Core API is unaffected.
    assert client.get("/health").status_code == 200


def test_saga_rollback_compensates_in_reverse():
    resp = client.post(
        "/api/v1/live/run",
        json={
            "agent_id": "agent-tx",
            "tenant_id": _tenant("t-saga"),
            "roles": ["admin"],
            "action": "billing:provision",
            "resource": "cluster://gpu",
            "target_region": "eu-central-1",
            "payload": "provision",
            "simulate_saga_failure": True,
        },
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["allowed"] is False
    assert data["final_output"]["status"] == "SAGA_COMPENSATED"
    assert data["final_output"]["saga_status"] == "COMPENSATED"
    comp_steps = [e["step"] for e in data["saga_log"] if e["phase"] == "COMPENSATE"]
    assert comp_steps == ["provision_sandbox", "reserve_compute"]


def test_quota_exceeded_blocks_request():
    resp = client.post(
        "/api/v1/live/run",
        json={
            "agent_id": "agent-heavy",
            "tenant_id": _tenant("t-quota-test"),
            "roles": ["analyst"],
            "action": "data:analyze",
            "resource": "dataset://huge",
            "target_region": "us-east-1",
            "payload": "huge job",
            # Above the per-tenant bucket capacity, so this fails on a fresh tenant.
            "estimated_tokens": live_ops._QUOTA_MANAGER_CAPACITY + 1,
        },
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["allowed"] is False
    assert data["final_output"]["status"] == "QUOTA_EXCEEDED"


def test_sandbox_profile_c_blocks_untrusted_gpu():
    resp = client.post(
        "/api/v1/live/run",
        json={
            "agent_id": "agent-gpu",
            "tenant_id": _tenant("t-sandbox"),
            "roles": ["analyst"],
            "action": "compute:gpu_eval",
            "resource": "gpu://cluster",
            "target_region": "us-east-1",
            "payload": "custom cuda kernel",
            "requested_gpu": True,
            "is_user_code": True,
        },
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["allowed"] is False
    assert data["final_output"]["status"] == "SANDBOX_PROFILE_BLOCKED"
