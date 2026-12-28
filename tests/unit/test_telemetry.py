"""OpenTelemetry export of guard decisions: spans, step children, trace joining, metrics, privacy."""

from __future__ import annotations

import json
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from opentelemetry.sdk.metrics.export import InMemoryMetricReader
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter
from opentelemetry.trace import StatusCode

from agentops_client import Guard
from agentops_client.client import TransportResponse
from app.guard import api_keys
from app.main import app
from app.observability.telemetry import TELEMETRY, Telemetry, category

client = TestClient(app)
SECRET = "sk_live_abcdef1234567890"


@pytest.fixture
def otel():
    spans = InMemorySpanExporter()
    metrics = InMemoryMetricReader()
    TELEMETRY.configure(span_processors=[SimpleSpanProcessor(spans)], metric_readers=[metrics])
    yield spans, metrics
    TELEMETRY.shutdown()


@pytest.fixture
def key(monkeypatch):
    monkeypatch.setenv("AGENTOPS_DASHBOARD_AUTH", "off")
    for name in ("AGENTOPS_GUARD_DENY", "AGENTOPS_GUARD_REQUIRE_APPROVAL", "AGENTOPS_GUARD_ALLOWED_REGIONS"):
        monkeypatch.delenv(name, raising=False)
    k = api_keys.generate_key()
    monkeypatch.setenv("AGENTOPS_API_KEYS", api_keys.config_entry("otel", f"tenant-o-{uuid4().hex[:6]}", k))
    return k


def _h(k, **extra):
    return {"Authorization": f"Bearer {k}", **extra}


def _check(k, headers=None, **body):
    payload = {"agent_id": "billing-bot", "action": "payments:refund", "resource": "order://1",
               "payload": f"token api_key={SECRET}", **body}
    r = client.post("/api/v1/guard/check", json=payload, headers=_h(k, **(headers or {})))
    assert r.status_code == 200, r.text
    return r.json()


def _by_name(spans, name):
    return [s for s in spans.get_finished_spans() if s.name == name]


def _points(metrics, name):
    data = metrics.get_metrics_data()
    out = []
    for rm in data.resource_metrics if data else []:
        for sm in rm.scope_metrics:
            for m in sm.metrics:
                if m.name == name:
                    out.extend(m.data.data_points)
    return out


def test_off_by_default(key, monkeypatch):
    monkeypatch.delenv("AGENTOPS_OTEL_ENABLED", raising=False)
    t = Telemetry()
    assert t.setup_from_env() is False and not t.enabled
    _check(key)  # the global instance is not configured either: nothing to assert but no error


def test_check_becomes_a_trace_with_one_child_per_step(key, otel):
    spans, metrics = otel
    d = _check(key)
    assert d["status"] == "allow"
    (check,) = _by_name(spans, "agentops.guard.check")
    a = check.attributes
    assert a["agentops.decision"] == "allow" and a["agentops.action"] == "payments:refund"
    assert a["agentops.action.category"] == "payments" and a["agentops.decision.id"] == d["decision_id"]
    assert a["gen_ai.agent.id"] == "billing-bot" and a["agentops.payload.redacted"] is True
    steps = [s for s in spans.get_finished_spans() if s.name.startswith("agentops.step ")]
    assert len(steps) >= 5
    assert all(s.parent.span_id == check.context.span_id for s in steps)
    assert all(s.context.trace_id == check.context.trace_id for s in steps)
    assert check.resource.attributes["service.name"] == "agentops"

    (point,) = [p for p in _points(metrics, "agentops.guard.decisions")
                if p.attributes["agentops.tenant.id"] == a["agentops.tenant.id"]]
    assert point.value == 1 and point.attributes["agentops.decision"] == "allow"
    assert _points(metrics, "agentops.guard.check.duration")


def test_payloads_and_secrets_never_leave(key, otel):
    spans, _ = otel
    _check(key, payload=f"card 4111 1111 1111 1111 and {SECRET}")
    dumped = json.dumps([dict(s.attributes) for s in spans.get_finished_spans()], default=str)
    assert SECRET not in dumped and "4111" not in dumped


def test_denied_check_names_the_blocking_step(key, otel, monkeypatch):
    spans, metrics = otel
    monkeypatch.setenv("AGENTOPS_GUARD_DENY", "payments:")
    d = _check(key)
    assert d["status"] == "deny"
    (check,) = _by_name(spans, "agentops.guard.check")
    assert check.attributes["agentops.decision"] == "deny" and check.attributes["agentops.blocked_by"]
    assert any(s.attributes.get("agentops.step.status") == "BLOCKED" for s in spans.get_finished_spans())
    assert any(p.attributes["agentops.decision"] == "deny" for p in _points(metrics, "agentops.guard.decisions"))


def test_agent_trace_continues_through_agentops(key, otel):
    spans, _ = otel

    class AppTransport:
        def request(self, method, path, *, json=None, headers=None):
            r = client.request(method, path, json=json, headers=headers)
            return TransportResponse(r.status_code, r.json(), dict(r.headers))

    agent_spans = InMemorySpanExporter()
    agent_provider = TracerProvider()
    agent_provider.add_span_processor(SimpleSpanProcessor(agent_spans))
    tracer = agent_provider.get_tracer("my-agent")
    guard = Guard("http://unused", key, agent_id="support-bot", transport=AppTransport())
    with tracer.start_as_current_span("agent.handle_ticket") as root:
        guard.check("tool:lookup_order", "order://9")
    (check,) = _by_name(spans, "agentops.guard.check")
    assert check.context.trace_id == root.get_span_context().trace_id
    assert check.parent.span_id == root.get_span_context().span_id

    # Without an active agent span, AgentOps starts its own trace.
    guard.check("tool:lookup_order", "order://10")
    second = _by_name(spans, "agentops.guard.check")[-1]
    assert second.context.trace_id != root.get_span_context().trace_id and second.parent is None


def test_approval_and_result_join_the_decision_trace(key, otel):
    spans, metrics = otel
    d = _check(key, risk="high")
    assert d["status"] == "pending"
    assert not any(p.attributes["agentops.decision"] == "pending" for p in _points(metrics, "agentops.guard.decisions"))
    for who in ("alice", "bob"):
        assert client.post(f"/api/v1/live/approvals/{d['approval_id']}/sign", json={"approver_id": who}).status_code == 200
    (check,) = _by_name(spans, "agentops.guard.check")
    (approval,) = _by_name(spans, "agentops.guard.approval")
    assert approval.context.trace_id == check.context.trace_id and approval.parent.span_id == check.context.span_id
    assert approval.attributes["agentops.decision"] == "allow"
    assert sorted(approval.attributes["agentops.approval.approvers"]) == ["alice", "bob"]
    assert _points(metrics, "agentops.guard.approval.wait")

    r = client.post(f"/api/v1/guard/decisions/{d['decision_id']}/result",
                    json={"status": "failed", "error": "gateway timeout", "duration_ms": 250}, headers=_h(key))
    assert r.status_code == 200
    (result,) = _by_name(spans, "agentops.action.result")
    assert result.parent.span_id == check.context.span_id
    assert result.status.status_code == StatusCode.ERROR
    assert (result.end_time - result.start_time) == pytest.approx(250e6, rel=0.01)
    assert any(p.attributes["agentops.result.status"] == "failed" for p in _points(metrics, "agentops.action.results"))


def test_rejection_is_traced(key, otel):
    spans, _ = otel
    d = _check(key, risk="high")
    r = client.post(f"/api/v1/live/approvals/{d['approval_id']}/reject", json={"approver_id": "carol", "reason": "no"})
    assert r.status_code == 200
    (approval,) = _by_name(spans, "agentops.guard.approval")
    assert approval.attributes["agentops.decision"] == "deny"
    assert approval.attributes["agentops.approval.rejected_by"] == "carol"


def test_client_side_blocks_are_traced(key, otel):
    spans, metrics = otel
    body = {"agent_id": "claude-desktop", "action": "mcp:github:add", "reason": "poisoned",
            "blocked_by": "mcp-tool-poisoned", "source": "mcp"}
    assert client.post("/api/v1/guard/blocked", json=body, headers=_h(key)).status_code == 200
    (span,) = _by_name(spans, "agentops.guard.blocked")
    assert span.attributes["agentops.blocked_by"] == "mcp-tool-poisoned"
    assert span.attributes["agentops.action.category"] == "mcp:github"
    assert any(p.attributes.get("agentops.blocked_by") == "mcp-tool-poisoned"
               for p in _points(metrics, "agentops.guard.decisions"))


def test_telemetry_failures_never_break_a_decision(key, otel, monkeypatch):
    class Broken:
        def start_span(self, *a, **k):
            raise RuntimeError("exporter on fire")

    monkeypatch.setattr(TELEMETRY, "_tracer", Broken())
    assert _check(key)["status"] == "allow"


def test_setup_from_env(monkeypatch):
    monkeypatch.setenv("AGENTOPS_OTEL_ENABLED", "true")
    monkeypatch.setenv("OTEL_TRACES_EXPORTER", "none")
    monkeypatch.setenv("OTEL_METRICS_EXPORTER", "none")
    assert Telemetry().setup_from_env() is False
    monkeypatch.setenv("OTEL_TRACES_EXPORTER", "otlp")
    monkeypatch.setenv("OTEL_EXPORTER_OTLP_ENDPOINT", "http://127.0.0.1:9")  # nothing listens; export is lazy
    t = Telemetry()
    assert t.setup_from_env(service_version="9.9") is True and t.enabled
    t._providers[0].shutdown = lambda *a, **k: None  # don't wait on the unreachable endpoint
    t.shutdown()
    assert not t.enabled


def test_category():
    assert category("k8s:restart") == "k8s"
    assert category("mcp:github:delete_repo") == "mcp:github"
    assert category("tool") == "tool"


def test_spans_carry_langfuse_and_openinference_tags(key, otel):
    spans, _ = otel
    d = _check(key, action="crm:lookup")
    (check,) = _by_name(spans, "agentops.guard.check")
    a = check.attributes
    assert a["openinference.span.kind"] == "GUARDRAIL" and a["langfuse.observation.type"] == "guardrail"
    assert a["session.id"] == a["langfuse.session.id"] and a["session.id"]
    assert json.loads(a["input.value"]) == {"agent_id": "billing-bot", "action": "crm:lookup", "resource": "order://1"}
    assert json.loads(a["output.value"])["decision"] == d["status"]
    assert SECRET not in json.dumps(dict(a))  # the payload never leaves


def test_reported_llm_usage_becomes_genai_attributes_and_metrics(key, otel):
    spans, metrics = otel
    d = _check(key, action="crm:lookup")
    usage = {"model": "claude-sonnet-5-6", "input_tokens": 1200, "output_tokens": 300, "cost_usd": 0.0081}
    r = client.post(f"/api/v1/guard/decisions/{d['decision_id']}/result",
                    json={"status": "succeeded", "usage": usage}, headers=_h(key))
    assert r.status_code == 200 and r.json()["result"]["usage"] == usage
    (result,) = _by_name(spans, "agentops.action.result")
    a = result.attributes
    assert a["openinference.span.kind"] == "TOOL"
    assert (a["gen_ai.request.model"], a["gen_ai.usage.input_tokens"], a["gen_ai.usage.output_tokens"]) == ("claude-sonnet-5-6", 1200, 300)
    assert (a["llm.token_count.prompt"], a["llm.token_count.completion"], a["llm.token_count.total"]) == (1200, 300, 1500)
    tokens = {p.attributes["gen_ai.token.type"]: p.value for p in _points(metrics, "agentops.llm.tokens")}
    assert tokens == {"input": 1200, "output": 300}
    assert _points(metrics, "agentops.llm.cost")[0].value == pytest.approx(0.0081)


def test_usage_is_validated(key, otel):
    d = _check(key, action="crm:lookup")
    r = client.post(f"/api/v1/guard/decisions/{d['decision_id']}/result",
                    json={"status": "succeeded", "usage": {"input_tokens": -1}}, headers=_h(key))
    assert r.status_code == 422
    r = client.post(f"/api/v1/guard/decisions/{d['decision_id']}/result",
                    json={"status": "succeeded", "usage": {"model": "bad model<script>"}}, headers=_h(key))
    assert r.status_code == 422
