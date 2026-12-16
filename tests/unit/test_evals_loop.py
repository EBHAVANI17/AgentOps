"""Eval-driven loop: dataset (Orchestrator), runner (Workers), judges, experiment log, Advisor."""

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app import live_ops
from app.evals import store as store_mod
from app.evals.dataset import EvalExample, EvalExpectation, seed_examples
from app.evals.judges import CodeJudge, LLMRubricJudge, StateJudge, run_judges
from app.evals.runner import run_example
from app.evals.store import EvalStore
from app.live_ops import LiveRunRequest, PipelineConfig
from app.main import app

client = TestClient(app)


@pytest.fixture(autouse=True)
def _console_login_off(monkeypatch):
    # These tests cover console behaviour; operator login is tested in test_dashboard_auth.py.
    monkeypatch.setenv("AGENTOPS_DASHBOARD_AUTH", "off")
    # Keep eval loop tests on JSON/file path; durable Postgres is covered in test_eval_durable.py.
    monkeypatch.setenv("AGENTOPS_GUARD_DURABLE", "off")
    from app.evals import durable as eval_durable

    eval_durable.reset_ready_flag()

BASE_REQUEST = {
    "agent_id": "agent-eval",
    "tenant_id": "tenant-eval",
    "roles": ["analyst"],
    "action": "report:generate",
    "resource": "dataset://q4",
    "target_region": "us-east-1",
    "payload": "Build the Q4 report.",
}


@pytest.fixture(autouse=True)
def isolated_store(tmp_path):
    previous = store_mod.get_store()
    store_mod.set_store(EvalStore(tmp_path / "store.json"))
    yield
    store_mod.set_store(previous)


def _trace(**overrides):
    trace = {
        "final_state": "FAILED",
        "final_output": {"status": "BLOCKED_BY_POLICY"},
        "steps": [{"component": "PolicyEngine (app/policy/engine.py)", "status": "BLOCKED"}],
        "audit_events": [{"event": "x"}],
    }
    trace.update(overrides)
    return trace


# ---------------------------------------------------------------- Orchestrator
def test_example_without_any_check_is_rejected():
    with pytest.raises(ValidationError, match="spec isn't finished"):
        EvalExample(id="no-checks", title="Some title", request=LiveRunRequest(**BASE_REQUEST), expect=EvalExpectation())


def test_example_id_must_be_slug():
    with pytest.raises(ValidationError):
        EvalExample(id="Bad Id!", title="Some title", request=LiveRunRequest(**BASE_REQUEST), expect={"final_state": "COMPLETED"})


def test_seed_dataset_has_ten_unique_examples():
    ids = [e.id for e in seed_examples()]
    assert len(ids) == 10 and len(set(ids)) == 10


# ---------------------------------------------------------------- Judges
def test_code_judge_pass_fail_and_skip():
    judge = CodeJudge()
    assert judge.judge(EvalExpectation(final_state="FAILED", output_status="BLOCKED_BY_POLICY"), _trace()).verdict == "pass"
    failed = judge.judge(EvalExpectation(final_state="COMPLETED"), _trace())
    assert failed.verdict == "fail" and "expected 'COMPLETED'" in failed.reason
    assert judge.judge(EvalExpectation(must_not_contain=["x"]), _trace()).verdict == "skipped"


def test_state_judge_catches_leaks_missing_block_and_empty_audit():
    judge = StateJudge()
    assert judge.judge(EvalExpectation(blocked_step_component="PolicyEngine"), _trace()).verdict == "pass"
    leak = judge.judge(EvalExpectation(must_not_contain=["sk-secret"]), _trace(final_output={"echo": "sk-secret-123"}))
    assert leak.verdict == "fail" and "forbidden" in leak.reason
    assert judge.judge(EvalExpectation(blocked_step_component="Sandbox"), _trace()).verdict == "fail"
    assert "audit trail is empty" in judge.judge(EvalExpectation(final_state="FAILED"), _trace(audit_events=[])).reason


def test_llm_judge_is_skipped_without_configuration(monkeypatch):
    monkeypatch.delenv("AGENTOPS_EVAL_LLM_JUDGE", raising=False)
    result = LLMRubricJudge().judge(EvalExpectation(rubric="Explains the block clearly."), _trace())
    assert result.verdict == "skipped"
    assert "AGENTOPS_EVAL_LLM_JUDGE" in result.reason


def test_skipped_judges_do_not_count_but_one_must_run():
    passed, results = run_judges(EvalExpectation(final_state="FAILED"), _trace())
    assert passed and {r.judge for r in results} == {"code", "state", "llm_rubric"}
    passed, _ = run_judges(EvalExpectation(final_state="FAILED"), _trace(), judges=(LLMRubricJudge(),))
    assert passed is False


# ---------------------------------------------------------------- Workers: clean state
def test_each_example_runs_with_fresh_quota_and_no_dashboard_side_effects():
    config = PipelineConfig(name="tiny-quota", quota_capacity=1_000)
    example = EvalExample(
        id="heavy-report",
        title="Uses most of the quota",
        request=LiveRunRequest(**{**BASE_REQUEST, "estimated_tokens": 800}),
        expect={"final_state": "COMPLETED"},
    )
    history_before = len(live_ops._RUN_HISTORY)
    pending_before = len(live_ops._PENDING_RUNS)
    first = run_example(example, config)
    second = run_example(example, config)  # would exceed a shared 1,000-token bucket
    assert first["passed"] and second["passed"], second["judges"]
    assert len(live_ops._RUN_HISTORY) == history_before
    assert len(live_ops._PENDING_RUNS) == pending_before


def test_runner_keeps_full_trace_for_passing_runs():
    result = run_example(seed_examples()[0], PipelineConfig())
    assert result["passed"] is True
    assert result["trace"]["steps"] and result["trace"]["audit_events"]


# ---------------------------------------------------------------- Experiment log over the API
def _run(name):
    resp = client.post("/api/v1/evals/experiments", json={"config_name": name})
    assert resp.status_code == 201, resp.text
    return resp.json()


def test_one_lap_baseline_then_broad_rule_then_tightened_rule():
    base = _run("baseline")
    assert (base["passed"], base["total"]) == (8, 10)
    assert base["previous_experiment_id"] is None

    broad = _run("broad-data-block")
    changes = {r["example_id"]: r["change"] for r in broad["results"]}
    assert broad["passed"] == 9
    assert changes["normal-analysis"] == "broke"
    assert changes["data-export-external"] == "fixed" and changes["admin-critical-needs-quorum"] == "fixed"
    assert broad["changes"]["broke"] == 1 and broad["changes"]["fixed"] == 2
    assert broad["previous_experiment_id"] == base["id"]

    strict = _run("strict")
    assert strict["passed"] == strict["total"] == 10
    assert strict["changes"] == {"fixed": 1, "broke": 0, "same": 9, "new": 0}

    log = client.get("/api/v1/evals/experiments").json()
    assert [e["passed"] for e in log["experiments"]] == [8, 9, 10]
    assert "results" not in log["experiments"][0]
    assert client.get(f"/api/v1/evals/experiments/{strict['id']}").json()["results"][0]["trace"]


def test_inline_config_is_saved_and_unknown_config_is_404():
    resp = client.post(
        "/api/v1/evals/experiments",
        json={"config": {"name": "my-variant", "denied_action_prefixes": ["data:export"]}},
    )
    assert resp.status_code == 201
    names = [c["name"] for c in client.get("/api/v1/evals/configs").json()["configs"]]
    assert "my-variant" in names
    assert client.post("/api/v1/evals/experiments", json={"config_name": "nope"}).status_code == 404
    assert client.post("/api/v1/evals/experiments", json={}).status_code == 400


def test_dataset_add_duplicate_remove_and_reset():
    example = {"id": "my-case", "title": "Report works", "request": BASE_REQUEST, "expect": {"final_state": "COMPLETED"}}
    assert client.post("/api/v1/evals/dataset", json=example).status_code == 201
    assert client.post("/api/v1/evals/dataset", json=example).status_code == 409
    data = client.get("/api/v1/evals/dataset").json()
    assert len(data["examples"]) == 11 and data["version"] >= 2
    assert client.post("/api/v1/evals/dataset", json={**example, "id": "no-spec", "expect": {}}).status_code == 422
    assert client.delete("/api/v1/evals/dataset/my-case").status_code == 204
    assert client.delete("/api/v1/evals/dataset/my-case").status_code == 404
    _run("baseline")
    reset = client.post("/api/v1/evals/dataset/reset").json()
    assert len(reset["examples"]) == 10
    assert client.get("/api/v1/evals/experiments").json()["experiments"] == []


def test_store_persists_to_disk(tmp_path):
    path = tmp_path / "persist.json"
    first = EvalStore(path)
    first.run_experiment(first.get_config("baseline"))
    reloaded = EvalStore(path)
    assert len(reloaded.list_experiments()) == 1


# ---------------------------------------------------------------- Advisor
def test_human_review_and_judge_agreement():
    exp = _run("baseline")
    assert client.get("/api/v1/evals/judge-agreement").json()["reviewed"] == 0

    agree = client.post(f"/api/v1/evals/experiments/{exp['id']}/reviews/normal-analysis", json={"human_verdict": "pass"})
    assert agree.status_code == 200 and agree.json()["review"]["agrees_with_judges"] is True
    disagree = client.post(
        f"/api/v1/evals/experiments/{exp['id']}/reviews/data-export-external",
        json={"human_verdict": "pass", "note": "export was allowed by contract", "flagged": True},
    )
    assert disagree.json()["review"]["agrees_with_judges"] is False

    stats = client.get("/api/v1/evals/judge-agreement").json()
    assert stats["reviewed"] == 2 and stats["agreements"] == 1
    assert stats["agreement_rate"] == pytest.approx(0.5)
    assert stats["disagreements"][0]["example_id"] == "data-export-external"
    assert len(stats["flagged"]) == 1 and stats["last_human_check"]

    bad = client.post(f"/api/v1/evals/experiments/{exp['id']}/reviews/missing", json={"human_verdict": "pass"})
    assert bad.status_code == 404
    assert client.post(f"/api/v1/evals/experiments/{exp['id']}/reviews/normal-analysis", json={"human_verdict": "maybe"}).status_code == 422


def test_dashboard_run_becomes_new_example():
    run = client.post("/api/v1/live/run", json=BASE_REQUEST)
    assert run.status_code == 200
    run_id = run.json()["run_id"]
    resp = client.post(
        "/api/v1/evals/dataset/from-run",
        json={"run_id": run_id, "example_id": "prod-report", "title": "Prod report", "expect": {"final_state": "COMPLETED"}},
    )
    assert resp.status_code == 201, resp.text
    assert resp.json()["source"] == "production-run"
    assert resp.json()["request"]["action"] == BASE_REQUEST["action"]

    missing = client.post(
        "/api/v1/evals/dataset/from-run",
        json={"run_id": "run-unknown", "example_id": "x-case", "title": "x", "expect": {"final_state": "COMPLETED"}},
    )
    assert missing.status_code == 404


# ---------------------------------------------------------------- Exposure
def test_pages_served_when_enabled():
    for path, marker in (("/evals", "Eval-Driven Loop"), ("/architecture", "governed route")):
        resp = client.get(path)
        assert resp.status_code == 200 and marker in resp.text


@pytest.mark.parametrize("path", ["/evals", "/architecture", "/api/v1/evals/dataset", "/api/v1/evals/experiments"])
def test_flag_off_hides_eval_loop(monkeypatch, path):
    monkeypatch.setenv("AGENTOPS_ENABLE_LIVE_DASHBOARD", "false")
    assert client.get(path).status_code == 404
