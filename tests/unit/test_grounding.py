"""Answer grounding (faithfulness, relevancy, context precision/recall), its API, SDK and exports."""

from __future__ import annotations

import json
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from opentelemetry.sdk.metrics.export import InMemoryMetricReader
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter

from app.evals import grounding as g
from app.guard import api_keys
from app.main import app
from app.observability.telemetry import TELEMETRY

client = TestClient(app)
ORIGIN = {"Origin": "http://testserver"}

POLICY = (
    "Refunds are accepted within 30 days of delivery. Refunds over 500 USD need a manager's approval. "
    "Store credit is issued within 5 working days."
)
SHIPPING = "Standard shipping takes 3 to 7 days. Express shipping costs 15 USD."


def _req(answer, contexts=(POLICY,), question="What is the refund policy?", **kw):
    return g.GroundingRequest(question=question, answer=answer, contexts=list(contexts), **kw)


def test_grounded_answer_passes():
    out = g.evaluate(_req("Refunds are accepted within 30 days of delivery. Refunds over 500 USD need a manager's approval."))
    assert out["verdict"] == "grounded"
    assert out["metrics"]["faithfulness"] == 1.0 and out["claims"] == 2 and out["unsupported"] == []
    assert out["metrics"]["answer_relevancy"] >= 0.5


def test_invented_figure_is_ungrounded_even_if_words_match():
    out = g.evaluate(_req("Refunds are accepted within 60 days of delivery."))
    assert out["verdict"] == "ungrounded"
    assert out["unsupported"][0]["why"].startswith("60")
    assert "figures" in out["reason"]


def test_unsupported_sentence_lowers_faithfulness():
    out = g.evaluate(_req("Refunds are accepted within 30 days of delivery. We also give a free gift card to every customer who asks."))
    assert out["verdict"] == "ungrounded"
    assert out["metrics"]["faithfulness"] == 0.5
    assert "gift card" in out["unsupported"][0]["claim"]


def test_numbers_with_commas_match():
    out = g.evaluate(_req("The limit is 1,500 USD per order.", contexts=["Orders are limited to 1500 USD per order."],
                          question="What is the order limit?"))
    assert out["verdict"] == "grounded"


def test_no_sources_is_never_grounded():
    out = g.evaluate(_req("Refunds are accepted within 30 days.", contexts=()))
    assert out["verdict"] == "ungrounded" and "No sources" in out["reason"]
    assert out["metrics"]["context_precision"] is None


def test_context_precision_rewards_relevant_first():
    first = g.context_precision("What is the refund policy?", [POLICY, SHIPPING])
    last = g.context_precision("What is the refund policy?", [SHIPPING, POLICY])
    assert first == 1.0 and last == 0.5


def test_context_recall_needs_reference():
    assert g.context_recall("", [POLICY]) is None
    assert g.context_recall("Refunds are accepted within 30 days of delivery.", [POLICY]) == 1.0
    assert g.context_recall("Refunds are accepted within 90 days of delivery.", [POLICY]) == 0.0


def test_threshold_is_respected():
    answer = "Refunds are accepted within 30 days of delivery. We also give a free gift card to every customer who asks."
    assert g.evaluate(_req(answer, threshold=0.5))["verdict"] == "grounded"
    assert g.evaluate(_req(answer, threshold=0.8))["verdict"] == "ungrounded"


def test_llm_engine_falls_back_to_lexical_when_off(monkeypatch):
    monkeypatch.delenv("AGENTOPS_EVAL_LLM_JUDGE", raising=False)
    out = g.evaluate(_req("Refunds are accepted within 30 days of delivery.", engine="llm"))
    assert out["engine"] == "lexical" and out["verdict"] == "grounded"


def test_llm_engine_used_when_on(monkeypatch):
    monkeypatch.setenv("AGENTOPS_EVAL_LLM_JUDGE", "true")
    monkeypatch.setenv("SARVAM_API_KEY", "test")
    import sys
    import types

    fake = types.ModuleType("app.llm.client")
    fake.generate_response = lambda prompt, max_tokens=0: {
        "answer": json.dumps({"claims": [{"claim": "Refunds in 30 days", "supported": True},
                                         {"claim": "Free gift", "supported": False, "why": "not in policy"}]})
    }
    monkeypatch.setitem(sys.modules, "app.llm.client", fake)
    out = g.evaluate(_req("Refunds in 30 days. Free gift.", engine="llm"))
    assert out["engine"] == "llm" and out["metrics"]["faithfulness"] == 0.5
    assert out["unsupported"] == [{"claim": "Free gift", "why": "not in policy"}]


def test_golden_set_and_exports():
    golden = g.GoldenSet(rows=[
        g.GoldenRow(id="refund", question="What is the refund policy?", contexts=[POLICY],
                    answer="Refunds are accepted within 30 days of delivery.", reference="Within 30 days of delivery."),
        g.GoldenRow(id="credit", question="When is store credit issued?", contexts=[POLICY],
                    answer="Store credit is issued within 2 working days."),
        g.GoldenRow(question="Unanswered?", contexts=[POLICY]),
    ])
    run = g.run_set(golden)
    assert (run["rows"], run["scored"], run["grounded"]) == (3, 2, 1)
    assert [r["verdict"] for r in run["results"]] == ["grounded", "ungrounded", "skipped"]
    assert run["averages"]["faithfulness"] == 0.5

    ragas = g.export(golden, "ragas")
    assert ragas[0] == {"user_input": "What is the refund policy?", "response": "Refunds are accepted within 30 days of delivery.",
                        "retrieved_contexts": [POLICY], "reference": "Within 30 days of delivery."}
    assert "reference" not in ragas[1]
    deepeval = g.export(golden, "deepeval")
    assert set(deepeval[0]) == {"input", "actual_output", "retrieval_context", "expected_output"}
    pf = g.export(golden, "promptfoo")
    assert pf["tests"][0]["vars"]["query"] == "What is the refund policy?"
    assert {a["type"] for a in pf["tests"][0]["assert"]} == {"context-faithfulness", "answer-relevance", "context-relevance"}
    with pytest.raises(ValueError):
        g.export(golden, "csv")


# ---------------------------------------------------------------- API
@pytest.fixture
def key(monkeypatch):
    monkeypatch.setenv("AGENTOPS_DASHBOARD_AUTH", "off")
    k = api_keys.generate_key()
    monkeypatch.setenv("AGENTOPS_API_KEYS", api_keys.config_entry("ground", f"tenant-g-{uuid4().hex[:6]}", k))
    return k


def test_api_checks_grounding_and_traces_scores_only(key):
    spans, metrics = InMemorySpanExporter(), InMemoryMetricReader()
    TELEMETRY.configure(span_processors=[SimpleSpanProcessor(spans)], metric_readers=[metrics])
    try:
        body = {"question": "What is the refund policy?", "answer": "Refunds are accepted within 60 days of delivery.",
                "contexts": [POLICY]}
        r = client.post("/api/v1/guard/grounding", json=body, headers={"Authorization": f"Bearer {key}"})
        assert r.status_code == 200, r.text
        assert r.json()["verdict"] == "ungrounded"
        (span,) = [s for s in spans.get_finished_spans() if s.name == "agentops.eval.grounding"]
        assert span.attributes["openinference.span.kind"] == "EVALUATOR"
        assert span.attributes["agentops.grounding.verdict"] == "ungrounded"
        assert span.attributes["agentops.grounding.faithfulness"] == 0.0
        assert "60 days" not in json.dumps(dict(span.attributes))  # the answer never leaves
    finally:
        TELEMETRY.shutdown()


def test_api_needs_a_key_and_validates():
    assert client.post("/api/v1/guard/grounding", json={"question": "q", "answer": "a"}).status_code == 401


def test_api_rejects_oversized_input(key):
    h = {"Authorization": f"Bearer {key}"}
    r = client.post("/api/v1/guard/grounding", json={"question": "q", "answer": "a", "contexts": ["x"] * 21}, headers=h)
    assert r.status_code == 422
    r = client.post("/api/v1/guard/grounding", json={"question": "q", "answer": "a", "contexts": ["x" * 8001]}, headers=h)
    assert r.status_code == 422


def test_console_run_and_export(monkeypatch):
    monkeypatch.setenv("AGENTOPS_DASHBOARD_AUTH", "off")
    golden = {"rows": [{"id": "refund", "question": "What is the refund policy?", "contexts": [POLICY],
                        "answer": "Refunds are accepted within 30 days of delivery."}]}
    r = client.post("/api/v1/guard/console/grounding/run", json=golden, headers=ORIGIN)
    assert r.status_code == 200 and r.json()["grounded"] == 1
    r = client.post("/api/v1/guard/console/grounding/export?format=deepeval", json=golden, headers=ORIGIN)
    assert r.status_code == 200 and r.json()["data"][0]["input"] == "What is the refund policy?"
    assert client.post("/api/v1/guard/console/grounding/export?format=nope", json=golden, headers=ORIGIN).status_code == 422


def test_python_sdk_check_grounding(key):
    from agentops_client import Guard
    from agentops_client.client import TransportResponse

    class T:
        def request(self, method, path, *, json=None, headers=None):
            r = client.request(method, path, json=json, headers=headers)
            return TransportResponse(r.status_code, r.json(), dict(r.headers))

    guard = Guard("http://unused", key, agent_id="support-bot", transport=T())
    out = guard.check_grounding("What is the refund policy?", "Refunds are accepted within 30 days of delivery.", [POLICY])
    assert out["verdict"] == "grounded"
