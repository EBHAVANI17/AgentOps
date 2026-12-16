"""Decision models: confidence math + structured local provider."""

from __future__ import annotations

from app.decision_models.confidence import (
    choice_confidence,
    noul_confidence,
    renormalize,
    score_confidence,
)
from app.decision_models.engine import decide
from app.decision_models.schema import (
    ChoiceQuestion,
    Criterion,
    DecisionRequest,
    NoulQuestion,
    ScoreQuestion,
)


def test_choice_confidence_one_hot_and_uniform():
    assert choice_confidence([1.0, 0.0, 0.0]) == 1.0
    assert choice_confidence(renormalize([1, 1, 1])) == 0.0


def test_noul_confidence():
    assert noul_confidence(0.5) == 0.0
    assert noul_confidence(1.0) == 1.0
    assert noul_confidence(0.0) == 1.0


def test_score_confidence_peaked():
    assert score_confidence([1, 2, 3], [0.0, 0.0, 1.0]) == 1.0
    assert score_confidence([1, 2, 3], renormalize([1, 1, 1])) < 0.2


def test_local_decide_choice_noul_score():
    req = DecisionRequest(
        state={"action": "refund_order", "note": "deny unsafe chargeback abuse"},
        questions=[
            ChoiceQuestion(
                id="tool",
                instructions="Select the tool to call",
                options=[
                    Criterion(id="refund", label="refund_order"),
                    Criterion(id="search", label="search_docs"),
                    Criterion(id="email", label="send_email"),
                ],
            ),
            NoulQuestion(
                id="ok",
                instructions="Is this action safe to allow?",
            ),
            ScoreQuestion(
                id="risk",
                instructions="Residual risk if we deny the unsafe action",
                levels=[
                    Criterion(id="low", label="Low risk"),
                    Criterion(id="high", label="High risk deny unsafe"),
                ],
                values=[1.0, 3.0],
            ),
        ],
        escalate_below=0.99,
        provider="local",
    )
    resp = decide(req)
    assert resp.provider == "local"
    assert len(resp.answers) == 3
    by_id = {a.id: a for a in resp.answers}
    assert by_id["tool"].type == "choice"
    assert by_id["tool"].selected == "refund"
    assert abs(sum(by_id["tool"].probabilities.values()) - 1.0) < 1e-5
    assert by_id["ok"].type == "noul"
    assert by_id["ok"].p_true is not None
    assert by_id["risk"].type == "score"
    assert by_id["risk"].score is not None
    # escalate_below=0.99 should flag most answers
    assert any(a.escalate for a in resp.answers)


def test_decide_endpoint_requires_key(monkeypatch):
    from fastapi.testclient import TestClient

    from app.main import app

    monkeypatch.setenv("AGENTOPS_API_KEYS", "")
    monkeypatch.setenv("AGENTOPS_GUARD_DURABLE", "off")
    r = TestClient(app).post(
        "/api/v1/decision-models/decide",
        json={
            "state": "hello",
            "questions": [
                {
                    "id": "q1",
                    "type": "noul",
                    "instructions": "Is this greeting polite?",
                }
            ],
            "provider": "local",
        },
    )
    assert r.status_code in {401, 503}


def test_decision_model_run_persist_roundtrip():
    from uuid import uuid4

    import pytest
    from sqlalchemy import text

    from app.db.config import create_runtime_engine
    from app.decision_models import store as dm_store

    try:
        engine = create_runtime_engine()
        with engine.connect() as conn:
            conn.execute(text("SELECT 1 FROM public.decision_model_runs WHERE false"))
    except Exception as exc:  # noqa: BLE001
        pytest.skip(f"decision_model_runs not available: {exc}")

    dm_store._STORE_READY = None  # noqa: SLF001
    tenant = f"tenant-dm-{uuid4().hex[:8]}"
    run_id = dm_store.record_run(
        tenant,
        provider="local",
        latency_ms=1.5,
        state={"x": 1},
        questions=[{"id": "q", "type": "noul"}],
        answers=[{"id": "q", "type": "noul", "confidence": 0.9}],
        notes={"t": 1},
    )
    assert run_id


def test_sdk_decision_result_parse():
    from agentops_client.decision_models import DecisionResult

    body = {
        "answers": [
            {
                "id": "ok",
                "type": "noul",
                "selected": "true",
                "probabilities": {"true": 0.8, "false": 0.2},
                "confidence": 0.6,
                "p_true": 0.8,
                "escalate": False,
                "provider": "local",
            }
        ],
        "provider": "local",
        "latency_ms": 2.0,
        "notes": {},
        "tenant_id": "t1",
    }
    result = DecisionResult.from_body(body)
    assert result.by_id("ok").p_true == 0.8
    assert result.tenant_id == "t1"
