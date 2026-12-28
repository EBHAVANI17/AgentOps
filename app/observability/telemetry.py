"""
OpenTelemetry export: AgentOps decisions in the monitoring tools companies already use
(Datadog, Grafana, Honeycomb, New Relic, Jaeger, any OTLP backend).

Off by default. Turn it on with AGENTOPS_OTEL_ENABLED=true and the standard OpenTelemetry
settings, for example:

    AGENTOPS_OTEL_ENABLED=true
    OTEL_EXPORTER_OTLP_ENDPOINT=http://127.0.0.1:4318     # an OpenTelemetry Collector or agent
    OTEL_EXPORTER_OTLP_HEADERS=x-honeycomb-team=...       # if the backend needs a key
    OTEL_SERVICE_NAME=agentops                             # default "agentops"
    OTEL_TRACES_EXPORTER=otlp | console | none             # default otlp
    OTEL_METRICS_EXPORTER=otlp | console | none            # default otlp

What is sent (payloads and tool outputs never are):

  Traces, one per guard decision
    agentops.guard.check          the decision, with one child span per pipeline step
      agentops.step <name>        identity, scrubber, policy, approval, quota ... with timings
    agentops.guard.approval       the wait for reviewers, from request to approve/reject/expiry
    agentops.action.result        what happened when the agent ran the action
    agentops.guard.blocked        something a client (the MCP gateway) refused on its own
    agentops.eval.grounding       one answer-grounding check (POST /guard/grounding): scores only
  If the agent sends a W3C `traceparent` header (the Python SDK does when the agent itself
  uses OpenTelemetry), the check joins the agent's own trace.

  LLM observability tools (Langfuse, Arize Phoenix) read the same spans: each check is tagged
  as a guardrail (OpenInference `openinference.span.kind=GUARDRAIL`, Langfuse
  `langfuse.observation.type=guardrail`), each reported result as a tool call, with
  `input.value` / `output.value` (action, resource, decision, reason; never the payload) and a
  session id (the agent run, else the trace id) so one run's steps group together. A result that
  reports LLM usage carries the OpenTelemetry GenAI and OpenInference token attributes.
  Point OTEL_EXPORTER_OTLP_ENDPOINT at Langfuse or Phoenix (README: "LLM observability") and set
  OTEL_METRICS_EXPORTER=none, since neither takes OTLP metrics.

  Metrics
    agentops.guard.decisions      counter: final outcomes by decision, source, action category
    agentops.guard.check.duration histogram (ms): time to decide
    agentops.guard.approval.wait  histogram (s): time reviewers took
    agentops.action.results       counter: reported outcomes (succeeded / failed)
    agentops.llm.tokens           counter: LLM tokens agents reported, by direction and model
    agentops.llm.cost             counter (USD): LLM cost agents reported, by model
    agentops.eval.grounding       counter: answer-grounding checks by verdict

Telemetry must never break a decision: every hook swallows its own errors.
"""

from __future__ import annotations

import logging
import os
import threading
import time
from collections import OrderedDict
from datetime import datetime
from typing import TYPE_CHECKING, Any, Mapping, Optional, Sequence

if TYPE_CHECKING:  # pragma: no cover
    from app.guard.store import Decision
    from app.live_ops import LiveRunResponse

_log = logging.getLogger("agentops.telemetry")

SCOPE = "agentops"
MAX_CONTEXTS = 5000
_TEXT_LIMIT = 256
_DENIED_STEP = {"BLOCKED", "FAILED"}


def _truthy(name: str) -> bool:
    return os.getenv(name, "").strip().lower() in {"1", "true", "yes", "on"}


def _ns(iso: Optional[str]) -> Optional[int]:
    if not iso:
        return None
    try:
        return int(datetime.fromisoformat(iso).timestamp() * 1e9)
    except ValueError:
        return None


def category(action: str) -> str:
    """Low-cardinality label for metrics: 'k8s:restart' -> 'k8s', 'mcp:github:x' -> 'mcp:github'."""
    parts = action.split(":")
    return ":".join(parts[:2]) if parts[0] == "mcp" and len(parts) > 2 else parts[0]


class Telemetry:
    def __init__(self) -> None:
        self.enabled = False
        self._tracer: Any = None
        self._meter: Any = None
        self._providers: list[Any] = []
        self._contexts: "OrderedDict[str, Any]" = OrderedDict()  # decision id -> SpanContext of its check
        self._lock = threading.Lock()
        self._instruments: dict[str, Any] = {}

    # ------------------------------------------------------------------
    # Setup
    # ------------------------------------------------------------------
    def setup_from_env(self, service_version: str = "unknown") -> bool:
        """Configure from AGENTOPS_OTEL_* / OTEL_* settings. Returns True when exporting."""
        if self.enabled or not _truthy("AGENTOPS_OTEL_ENABLED"):
            return self.enabled
        try:
            from opentelemetry.sdk.metrics.export import ConsoleMetricExporter, PeriodicExportingMetricReader
            from opentelemetry.sdk.trace.export import BatchSpanProcessor, ConsoleSpanExporter
        except ImportError:
            _log.warning("AGENTOPS_OTEL_ENABLED is set but opentelemetry-sdk is not installed; telemetry is off.")
            return False
        span_processors, readers = [], []
        traces = os.getenv("OTEL_TRACES_EXPORTER", "otlp").strip().lower()
        metrics = os.getenv("OTEL_METRICS_EXPORTER", "otlp").strip().lower()
        try:
            if traces == "otlp":
                from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter

                span_processors.append(BatchSpanProcessor(OTLPSpanExporter()))
            elif traces == "console":
                span_processors.append(BatchSpanProcessor(ConsoleSpanExporter()))
            if metrics == "otlp":
                from opentelemetry.exporter.otlp.proto.http.metric_exporter import OTLPMetricExporter

                readers.append(PeriodicExportingMetricReader(OTLPMetricExporter()))
            elif metrics == "console":
                readers.append(PeriodicExportingMetricReader(ConsoleMetricExporter()))
        except ImportError:
            _log.warning("OTLP export needs opentelemetry-exporter-otlp-proto-http; telemetry is off.")
            return False
        if not span_processors and not readers:
            return False
        self.configure(span_processors=span_processors, metric_readers=readers, service_version=service_version)
        _log.info(
            "OpenTelemetry export on (traces=%s, metrics=%s, endpoint=%s).",
            traces, metrics, os.getenv("OTEL_EXPORTER_OTLP_ENDPOINT", "default http://localhost:4318"),
        )
        return True

    def configure(
        self,
        *,
        span_processors: Sequence[Any] = (),
        metric_readers: Sequence[Any] = (),
        service_version: str = "unknown",
    ) -> None:
        """Wire explicit processors/readers (also used by the tests)."""
        from opentelemetry.sdk.metrics import MeterProvider
        from opentelemetry.sdk.resources import Resource
        from opentelemetry.sdk.trace import TracerProvider

        resource = Resource.create(
            {
                "service.name": os.getenv("OTEL_SERVICE_NAME", "agentops"),
                "service.version": service_version,
            }
        )
        # Own providers, not the global ones: AgentOps never changes how the host app traces.
        tracer_provider = TracerProvider(resource=resource)
        for processor in span_processors:
            tracer_provider.add_span_processor(processor)
        meter_provider = MeterProvider(resource=resource, metric_readers=list(metric_readers))
        self._providers = [tracer_provider, meter_provider]
        self._tracer = tracer_provider.get_tracer(SCOPE)
        self._meter = meter_provider.get_meter(SCOPE)
        self._instruments = {
            "decisions": self._meter.create_counter(
                "agentops.guard.decisions", unit="{decision}", description="Final guard decisions."
            ),
            "check_ms": self._meter.create_histogram(
                "agentops.guard.check.duration", unit="ms", description="Time AgentOps took to decide."
            ),
            "approval_s": self._meter.create_histogram(
                "agentops.guard.approval.wait", unit="s", description="Time reviewers took to decide."
            ),
            "results": self._meter.create_counter(
                "agentops.action.results", unit="{result}", description="Outcomes agents reported."
            ),
            "tokens": self._meter.create_counter(
                "agentops.llm.tokens", unit="{token}", description="LLM tokens agents reported."
            ),
            "cost": self._meter.create_counter(
                "agentops.llm.cost", unit="USD", description="LLM cost agents reported."
            ),
            "grounding": self._meter.create_counter(
                "agentops.eval.grounding", unit="{check}", description="Answer grounding checks, by verdict."
            ),
        }
        with self._lock:
            self._contexts.clear()
        self.enabled = True

    def shutdown(self) -> None:
        for provider in self._providers:
            try:
                provider.shutdown()
            except Exception:  # pragma: no cover - exporter shutdown problems are not fatal
                _log.debug("telemetry shutdown failed", exc_info=True)
        self._providers = []
        self._tracer = self._meter = None
        self._instruments = {}
        self.enabled = False

    def force_flush(self) -> None:
        for provider in self._providers:
            provider.force_flush()

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------
    @staticmethod
    def _attrs(d: "Decision") -> dict[str, Any]:
        attrs: dict[str, Any] = {
            "agentops.decision.id": d.decision_id,
            "agentops.decision": d.status,
            "agentops.action": d.action,
            "agentops.action.category": category(d.action),
            "agentops.resource": d.resource[:_TEXT_LIMIT],
            "agentops.agent.id": d.agent_id,
            "gen_ai.agent.id": d.agent_id,
            "agentops.tenant.id": d.tenant_id,
            "agentops.source": d.source,
            "agentops.key.label": d.key_label,
            "agentops.trace_id": d.trace_id,
            "agentops.payload.redacted": bool(d.redacted),
        }
        if d.reason:
            attrs["agentops.reason"] = d.reason[:_TEXT_LIMIT]
        if d.blocked_by:
            attrs["agentops.blocked_by"] = d.blocked_by
        if d.approval_id:
            attrs["agentops.approval.id"] = d.approval_id
        if d.approvers:
            attrs["agentops.approval.approvers"] = list(d.approvers)
        if d.rejected_by:
            attrs["agentops.approval.rejected_by"] = d.rejected_by
        if d.violations:
            attrs["agentops.violations"] = [v[:_TEXT_LIMIT] for v in d.violations]
        return attrs

    @staticmethod
    def _semantic(d: "Decision", kind: str, output: Optional[dict[str, Any]] = None) -> dict[str, Any]:
        """Tags Langfuse and Phoenix (OpenInference) understand. Never the payload."""
        import json

        session = d.run_id or d.trace_id or d.decision_id
        attrs: dict[str, Any] = {
            "openinference.span.kind": kind,
            "langfuse.observation.type": kind.lower(),
            "session.id": session,
            "langfuse.session.id": session,
            "input.mime_type": "application/json",
            "input.value": json.dumps(
                {"agent_id": d.agent_id, "action": d.action, "resource": d.resource[:_TEXT_LIMIT]}
            ),
            "output.mime_type": "application/json",
            "output.value": json.dumps(
                output if output is not None else {"decision": d.status, "reason": (d.reason or "")[:_TEXT_LIMIT]}
            ),
            "metadata": json.dumps({"tenant_id": d.tenant_id, "decision_id": d.decision_id}),
        }
        return attrs

    @staticmethod
    def _usage_attrs(usage: Mapping[str, Any]) -> dict[str, Any]:
        attrs: dict[str, Any] = {}
        model = str(usage.get("model") or "")[:100]
        tin, tout = usage.get("input_tokens"), usage.get("output_tokens")
        if model:
            attrs.update({"gen_ai.request.model": model, "llm.model_name": model})
        if tin is not None:
            attrs.update({"gen_ai.usage.input_tokens": int(tin), "llm.token_count.prompt": int(tin)})
        if tout is not None:
            attrs.update({"gen_ai.usage.output_tokens": int(tout), "llm.token_count.completion": int(tout)})
        if tin is not None or tout is not None:
            attrs["llm.token_count.total"] = int(tin or 0) + int(tout or 0)
        if usage.get("cost_usd") is not None:
            attrs["agentops.llm.cost_usd"] = float(usage["cost_usd"])
        return attrs

    @staticmethod
    def _metric_attrs(d: "Decision") -> dict[str, str]:
        attrs = {
            "agentops.decision": d.status,
            "agentops.source": d.source,
            "agentops.action.category": category(d.action),
            "agentops.tenant.id": d.tenant_id,
        }
        if d.blocked_by:
            attrs["agentops.blocked_by"] = d.blocked_by
        return attrs

    def _remember(self, decision_id: str, span_context: Any) -> None:
        with self._lock:
            self._contexts[decision_id] = span_context
            while len(self._contexts) > MAX_CONTEXTS:
                self._contexts.popitem(last=False)

    def _parent(self, decision_id: str) -> Any:
        from opentelemetry import trace

        with self._lock:
            sc = self._contexts.get(decision_id)
        return trace.set_span_in_context(trace.NonRecordingSpan(sc)) if sc is not None else None

    @staticmethod
    def _incoming(headers: Optional[Mapping[str, str]]) -> Any:
        if not headers:
            return None
        from opentelemetry.trace.propagation.tracecontext import TraceContextTextMapPropagator

        carrier = {k.lower(): v for k, v in headers.items() if k.lower() in ("traceparent", "tracestate")}
        return TraceContextTextMapPropagator().extract(carrier) if carrier else None

    # ------------------------------------------------------------------
    # Hooks called by the guard API
    # ------------------------------------------------------------------
    def record_check(
        self,
        decision: "Decision",
        resp: "LiveRunResponse",
        *,
        started_ns: int,
        headers: Optional[Mapping[str, str]] = None,
    ) -> None:
        if not self.enabled:
            return
        try:
            from opentelemetry.trace import SpanKind, Status, StatusCode

            end_ns = time.time_ns()
            span = self._tracer.start_span(
                "agentops.guard.check",
                context=self._incoming(headers),
                kind=SpanKind.SERVER,
                start_time=started_ns,
                attributes={**self._attrs(decision), **self._semantic(decision, "GUARDRAIL")},
            )
            from opentelemetry import trace

            ctx = trace.set_span_in_context(span)
            cursor = started_ns
            for step in resp.steps:
                step_ns = max(int(step.duration_ms * 1e6), 1000)
                child = self._tracer.start_span(
                    f"agentops.step {step.name}",
                    context=ctx,
                    start_time=cursor,
                    attributes={
                        "agentops.step.number": step.step_number,
                        "agentops.step.component": step.component,
                        "agentops.step.status": step.status,
                        "agentops.step.explanation": (step.explanation or "")[:_TEXT_LIMIT],
                    },
                )
                if step.status == "FAILED":
                    child.set_status(Status(StatusCode.ERROR, (step.explanation or "")[:_TEXT_LIMIT]))
                cursor = min(cursor + step_ns, end_ns)
                child.end(end_time=cursor)
            span.end(end_time=end_ns)
            self._remember(decision.decision_id, span.get_span_context())
            self._instruments["check_ms"].record((end_ns - started_ns) / 1e6, self._metric_attrs(decision))
            if decision.status != "pending":
                self._instruments["decisions"].add(1, self._metric_attrs(decision))
        except Exception:
            _log.warning("telemetry: could not record a check", exc_info=True)

    def record_resolution(self, decision: "Decision") -> None:
        """A paused decision was approved, rejected or expired."""
        if not self.enabled:
            return
        try:
            start = _ns(decision.created_at) or time.time_ns()
            end = _ns(decision.decided_at) or time.time_ns()
            span = self._tracer.start_span(
                "agentops.guard.approval",
                context=self._parent(decision.decision_id),
                start_time=start,
                attributes=self._attrs(decision),
            )
            span.end(end_time=max(end, start))
            self._instruments["approval_s"].record(max(end - start, 0) / 1e9, self._metric_attrs(decision))
            self._instruments["decisions"].add(1, self._metric_attrs(decision))
        except Exception:
            _log.warning("telemetry: could not record an approval", exc_info=True)

    def record_result(self, decision: "Decision", result: Mapping[str, Any]) -> None:
        if not self.enabled:
            return
        try:
            from opentelemetry.trace import Status, StatusCode

            end = time.time_ns()
            duration = result.get("duration_ms")
            start = end - int(float(duration) * 1e6) if duration is not None else end
            attrs = self._attrs(decision)
            attrs["agentops.result.status"] = str(result.get("status"))
            if duration is not None:
                attrs["agentops.result.duration_ms"] = float(duration)
            usage = result.get("usage") or {}
            attrs.update(self._semantic(decision, "TOOL", {"status": str(result.get("status"))}))
            attrs.update(self._usage_attrs(usage))
            span = self._tracer.start_span(
                "agentops.action.result", context=self._parent(decision.decision_id), start_time=start, attributes=attrs
            )
            if result.get("status") == "failed":
                span.set_status(Status(StatusCode.ERROR, str(result.get("error") or "")[:_TEXT_LIMIT]))
            span.end(end_time=end)
            self._instruments["results"].add(
                1, {**self._metric_attrs(decision), "agentops.result.status": str(result.get("status"))}
            )
            if usage:
                model = {"gen_ai.request.model": str(usage.get("model") or "unknown")[:100]}
                base = {**self._metric_attrs(decision), **model}
                for direction, field in (("input", "input_tokens"), ("output", "output_tokens")):
                    if usage.get(field):
                        self._instruments["tokens"].add(int(usage[field]), {**base, "gen_ai.token.type": direction})
                if usage.get("cost_usd"):
                    self._instruments["cost"].add(float(usage["cost_usd"]), base)
        except Exception:
            _log.warning("telemetry: could not record a result", exc_info=True)

    def record_grounding(self, tenant_id: str, out: Mapping[str, Any], *, started_ns: int) -> None:
        """One EVALUATOR span per grounding check, with the scores. Never the answer or sources."""
        if not self.enabled:
            return
        try:
            import json

            metrics = out.get("metrics") or {}
            attrs: dict[str, Any] = {
                "openinference.span.kind": "EVALUATOR",
                "langfuse.observation.type": "evaluator",
                "agentops.tenant.id": tenant_id,
                "agentops.grounding.verdict": str(out.get("verdict")),
                "agentops.grounding.engine": str(out.get("engine")),
                "agentops.grounding.claims": int(out.get("claims") or 0),
                "agentops.grounding.unsupported": len(out.get("unsupported") or []),
                "output.mime_type": "application/json",
                "output.value": json.dumps({"verdict": out.get("verdict"), "metrics": metrics}),
            }
            for name, value in metrics.items():
                if value is not None:
                    attrs[f"agentops.grounding.{name}"] = float(value)
            span = self._tracer.start_span("agentops.eval.grounding", start_time=started_ns, attributes=attrs)
            span.end()
            self._instruments["grounding"].add(
                1, {"agentops.tenant.id": tenant_id, "agentops.grounding.verdict": str(out.get("verdict"))}
            )
        except Exception:
            _log.warning("telemetry: could not record a grounding check", exc_info=True)

    def record_blocked(self, decision: "Decision", headers: Optional[Mapping[str, str]] = None) -> None:
        if not self.enabled:
            return
        try:
            from opentelemetry.trace import SpanKind

            span = self._tracer.start_span(
                "agentops.guard.blocked", context=self._incoming(headers), kind=SpanKind.SERVER,
                attributes=self._attrs(decision),
            )
            span.end()
            self._remember(decision.decision_id, span.get_span_context())
            self._instruments["decisions"].add(1, self._metric_attrs(decision))
        except Exception:
            _log.warning("telemetry: could not record a block", exc_info=True)


TELEMETRY = Telemetry()
