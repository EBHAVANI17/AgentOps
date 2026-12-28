"""
AgentOps Guard: ask AgentOps before an agent acts.

    from agentops_client import Guard

    guard = Guard.from_env(agent_id="ops-bot")      # AGENTOPS_URL, AGENTOPS_API_KEY

    @guard.protect(action="k8s:restart", resource="svc://{name}", risk="high")
    def restart_service(name: str) -> str:
        ...

Every call to restart_service now:
  1. sends the action, resource and (scrubbed) arguments to AgentOps,
  2. runs only if AgentOps allows it; with risk="high" it waits until two reviewers
     approve it in the dashboard (or one rejects it),
  3. reports the outcome back, so the audit trail shows what really happened.

A blocked call raises ActionBlocked. If AgentOps cannot be reached the call is
blocked too (fail closed), unless you create the guard with fail_open=True.

Works with plain functions and async functions. For agent frameworks, see
agentops_client.integrations; for MCP tools, see agentops_client.mcp_gateway.
"""

from __future__ import annotations

import asyncio
import contextlib
import contextvars
import functools
import inspect
import json
import logging
import os
import time
from dataclasses import dataclass, field
from typing import Any, Callable, Iterator, Literal, Optional, Sequence, TypeVar, Union

from agentops_client.client import HttpxTransport, Transport

# The action grant for the protected call that is running (see Guard.protect(grant_audience=...)).
_CURRENT_GRANT: contextvars.ContextVar[Optional[str]] = contextvars.ContextVar("agentops_grant", default=None)


def current_grant() -> Optional[str]:
    """The action grant fetched for the protected function or `with guard.action(...)` block now running."""
    return _CURRENT_GRANT.get()

__all__ = [
    "Guard",
    "GuardDecision",
    "GuardError",
    "ActionBlocked",
    "ApprovalTimeout",
    "GuardUnavailable",
]

_log = logging.getLogger("agentops.guard")

Risk = Literal["low", "normal", "high"]
F = TypeVar("F", bound=Callable[..., Any])
MAX_PAYLOAD = 2000

ALLOW = "allow"
DENY = "deny"
PENDING = "pending"
EXPIRED = "expired"
UNVERIFIED = "allow-unverified"  # fail_open and AgentOps unreachable


class GuardError(Exception):
    """Base class for guard errors."""


class GuardUnavailable(GuardError):
    """AgentOps could not be reached or answered with an error."""

    def __init__(self, message: str, *, status_code: Optional[int] = None, body: Any = None) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.body = body


@dataclass(frozen=True)
class GuardDecision:
    decision_id: Optional[str]
    status: str
    reason: str = ""
    action: str = ""
    approval_id: Optional[str] = None
    approvers: tuple[str, ...] = ()
    trace_id: Optional[str] = None
    raw: dict[str, Any] = field(default_factory=dict, repr=False, compare=False)

    @property
    def allowed(self) -> bool:
        return self.status in (ALLOW, UNVERIFIED)

    @property
    def pending(self) -> bool:
        return self.status == PENDING

    @classmethod
    def from_body(cls, body: dict[str, Any]) -> "GuardDecision":
        return cls(
            decision_id=body.get("decision_id"),
            status=str(body.get("status", DENY)),
            reason=str(body.get("reason") or ""),
            action=str(body.get("action") or ""),
            approval_id=body.get("approval_id"),
            approvers=tuple(body.get("approvers") or ()),
            trace_id=body.get("trace_id"),
            raw=dict(body),
        )


class ActionBlocked(GuardError):
    """AgentOps denied the action, a reviewer rejected it, or the approval expired."""

    def __init__(self, decision: GuardDecision) -> None:
        label = {DENY: "blocked", EXPIRED: "not approved in time"}.get(decision.status, decision.status)
        super().__init__(f"AgentOps {label}: {decision.action} - {decision.reason}".rstrip(" -"))
        self.decision = decision


class ApprovalTimeout(ActionBlocked):
    """Stopped waiting for reviewers. The request stays in the inbox until it expires."""


def _trace_headers(headers: dict[str, str]) -> None:
    """
    If the agent uses OpenTelemetry, pass its current trace along (W3C traceparent), so the
    AgentOps check shows up inside the agent's own trace. Only trace ids are sent, never
    baggage. Without opentelemetry installed this does nothing.
    """
    try:
        from opentelemetry.trace.propagation.tracecontext import TraceContextTextMapPropagator
    except ImportError:
        return
    try:
        TraceContextTextMapPropagator().inject(headers)
    except Exception:  # tracing must never block a check
        pass


MAX_ARGS_JSON = 8000


def _structured_args(value: Any) -> Optional[dict]:
    """A dict payload as plain JSON for the server's argument rules, or None.

    Values that are not JSON become strings. Too large: None, and the server treats
    the fields as missing (rules with on_missing="match" still apply).
    """
    if not isinstance(value, dict):
        return None
    try:
        text = json.dumps(value, default=str, ensure_ascii=False, allow_nan=False)
    except (TypeError, ValueError):
        return None
    if len(text) > MAX_ARGS_JSON:
        return None
    data = json.loads(text)
    return data if isinstance(data, dict) else None


def _describe(value: Any) -> str:
    try:
        text = json.dumps(value, default=str, ensure_ascii=False, sort_keys=True)
    except (TypeError, ValueError):
        text = repr(value)
    return text if len(text) <= MAX_PAYLOAD else text[: MAX_PAYLOAD - 14] + "...[truncated]"


def _bound_arguments(fn: Callable[..., Any], args: tuple, kwargs: dict) -> dict[str, Any]:
    try:
        bound = inspect.signature(fn).bind_partial(*args, **kwargs)
        bound.apply_defaults()
        data = dict(bound.arguments)
    except (TypeError, ValueError):
        data = {"args": list(args), **kwargs}
    data.pop("self", None)
    data.pop("cls", None)
    return data


def _resolve(spec: Union[str, Callable[..., str], None], arguments: dict[str, Any], default: str) -> str:
    if spec is None:
        return default
    if callable(spec):
        return str(spec(**arguments))
    try:
        return spec.format(**arguments)
    except (KeyError, IndexError, ValueError):
        return spec


class Guard:
    """Client for the AgentOps guard API."""

    def __init__(
        self,
        base_url: str,
        api_key: str,
        *,
        agent_id: str,
        transport: Optional[Transport] = None,
        source: str = "sdk",
        target_region: Optional[str] = None,
        approval_timeout: float = 300.0,
        poll_interval: float = 2.0,
        fail_open: bool = False,
        timeout_seconds: float = 15.0,
    ) -> None:
        if not api_key:
            raise ValueError("An AgentOps API key is required (create one with scripts/create_api_key.py).")
        self._transport = transport or HttpxTransport(base_url, timeout_seconds=timeout_seconds)
        self._api_key = api_key
        self.agent_id = agent_id
        self.source = source
        self.target_region = target_region
        self.approval_timeout = approval_timeout
        self.poll_interval = poll_interval
        self.fail_open = fail_open
        # Set by start_run()/delegate(): every check then counts against that agent run.
        self.run_id: Optional[str] = None

    @classmethod
    def from_env(cls, *, agent_id: Optional[str] = None, **kwargs: Any) -> "Guard":
        """Build from AGENTOPS_URL, AGENTOPS_API_KEY and (optionally) AGENTOPS_AGENT_ID."""
        return cls(
            os.getenv("AGENTOPS_URL", "http://127.0.0.1:8010"),
            os.getenv("AGENTOPS_API_KEY", ""),
            agent_id=agent_id or os.getenv("AGENTOPS_AGENT_ID", "agent"),
            **kwargs,
        )

    def with_source(self, source: str) -> "Guard":
        """Same guard, labelled with another source (e.g. 'langchain') in the dashboard."""
        clone = object.__new__(Guard)
        clone.__dict__.update(self.__dict__)
        clone.source = source
        return clone

    def with_agent(self, agent_id: str) -> "Guard":
        """Same guard, acting for another agent or signed-in user (used by the remote MCP gateway)."""
        clone = self.with_source(self.source)
        clone.agent_id = agent_id
        return clone

    # ------------------------------------------------------------------
    # HTTP
    # ------------------------------------------------------------------
    def _call(self, method: str, path: str, body: Optional[dict[str, Any]] = None) -> dict[str, Any]:
        headers = {"Authorization": f"Bearer {self._api_key}", "Content-Type": "application/json"}
        _trace_headers(headers)
        try:
            resp = self._transport.request(method, path, json=body, headers=headers)
        except Exception as exc:  # network errors, timeouts
            raise GuardUnavailable(f"AgentOps is unreachable: {exc.__class__.__name__}: {exc}") from exc
        if not 200 <= resp.status_code < 300:
            detail = resp.body.get("detail") if isinstance(resp.body, dict) else resp.body
            raise GuardUnavailable(
                f"AgentOps answered HTTP {resp.status_code}: {detail}", status_code=resp.status_code, body=resp.body
            )
        if not isinstance(resp.body, dict):
            raise GuardUnavailable("AgentOps sent an unexpected response.", status_code=resp.status_code, body=resp.body)
        return resp.body

    # ------------------------------------------------------------------
    # Core API
    # ------------------------------------------------------------------
    def check(
        self,
        action: str,
        resource: str = "",
        payload: Any = "",
        *,
        risk: Risk = "normal",
        estimated_tokens: int = 500,
        target_region: Optional[str] = None,
        records: Optional[int] = None,
    ) -> GuardDecision:
        """Ask once. Returns allow, deny or pending; does not wait.

        `records`: how many records (customers, rows, files) the action reads, exports or
        sends; counts toward the tenant's daily data limit.
        """
        text = payload if isinstance(payload, str) else _describe(payload)
        body = {
            "agent_id": self.agent_id,
            "action": action,
            "resource": resource[:200],
            "payload": text[:MAX_PAYLOAD],
            "risk": risk,
            "estimated_tokens": estimated_tokens,
            "source": self.source,
        }
        if self.run_id:
            body["run_id"] = self.run_id
        if records is not None:
            body["records"] = records
        args = _structured_args(payload)
        if args is not None:
            body["args"] = args
        region = target_region or self.target_region
        if region:
            body["target_region"] = region
        try:
            return GuardDecision.from_body(self._call("POST", "/api/v1/guard/check", body))
        except GuardUnavailable as exc:
            if not self.fail_open or exc.status_code in (400, 401, 403, 404, 422):
                raise
            _log.warning("AgentOps unavailable, continuing without governance (fail_open): %s", exc)
            return GuardDecision(None, UNVERIFIED, str(exc), action=action)

    def get(self, decision_id: str) -> GuardDecision:
        return GuardDecision.from_body(self._call("GET", f"/api/v1/guard/decisions/{decision_id}"))

    # ------------------------------------------------------------------
    # Agent runs: limits, loop detection, scope, plans, sub-agents
    # ------------------------------------------------------------------
    def _run_body(
        self,
        goal: str,
        max_steps: Optional[int],
        max_tokens: Optional[int],
        max_seconds: Optional[int],
        max_repeats: Optional[int],
        allowed_actions: Optional[list[str]],
        require_plan: bool,
        run_id: Optional[str],
    ) -> dict[str, Any]:
        body: dict[str, Any] = {
            "goal": goal[:500],
            "limits": {"max_steps": max_steps, "max_tokens": max_tokens, "max_seconds": max_seconds,
                       "max_repeats": max_repeats},
            "allowed_actions": list(allowed_actions or []),
            "require_plan": require_plan,
        }
        if run_id:
            body["run_id"] = run_id
        return body

    def start_run(
        self,
        goal: str = "",
        *,
        max_steps: Optional[int] = None,
        max_tokens: Optional[int] = None,
        max_seconds: Optional[int] = None,
        max_repeats: Optional[int] = None,
        allowed_actions: Optional[list[str]] = None,
        require_plan: bool = False,
        run_id: Optional[str] = None,
    ) -> "Guard":
        """Start an agent run and return a guard whose checks all count against it."""
        body = self._run_body(goal, max_steps, max_tokens, max_seconds, max_repeats, allowed_actions, require_plan, run_id)
        body["agent_id"] = self.agent_id
        created = self._call("POST", "/api/v1/guard/runs", body)
        clone = self.with_source(self.source)
        clone.run_id = created["run_id"]
        return clone

    def delegate(
        self,
        agent_id: str,
        goal: str = "",
        *,
        max_steps: Optional[int] = None,
        max_tokens: Optional[int] = None,
        max_seconds: Optional[int] = None,
        max_repeats: Optional[int] = None,
        allowed_actions: Optional[list[str]] = None,
        require_plan: bool = False,
        run_id: Optional[str] = None,
    ) -> "Guard":
        """Hand a task to a sub-agent: a child run that can only narrow this run's scope and budget."""
        if not self.run_id:
            raise ValueError("delegate() needs a guard from start_run().")
        body = self._run_body(goal, max_steps, max_tokens, max_seconds, max_repeats, allowed_actions, require_plan, run_id)
        body.update(agent_id=agent_id, parent_run_id=self.run_id)
        created = self._call("POST", "/api/v1/guard/runs", body)
        clone = self.with_agent(agent_id)
        clone.run_id = created["run_id"]
        return clone

    def submit_plan(self, steps: list[dict[str, Any]]) -> dict[str, Any]:
        """Steps: {"action": "k8s:restart", "resource": "deploy://api", "max_times": 1}. Reviewers approve it once."""
        if not self.run_id:
            raise ValueError("submit_plan() needs a guard from start_run().")
        return self._call(
            "POST", f"/api/v1/guard/runs/{self.run_id}/plan", {"agent_id": self.agent_id, "steps": steps}
        )

    def run_state(self) -> dict[str, Any]:
        if not self.run_id:
            raise ValueError("run_state() needs a guard from start_run().")
        return self._call("GET", f"/api/v1/guard/runs/{self.run_id}")

    def wait_for_plan(self, timeout: Optional[float] = None) -> dict[str, Any]:
        """Poll until reviewers approve or reject the plan. Raises ApprovalTimeout-like GuardError on timeout."""
        deadline = time.monotonic() + (self.approval_timeout if timeout is None else timeout)
        while True:
            state = self.run_state()
            if state.get("plan_status") in ("approved", "rejected"):
                return state
            if time.monotonic() >= deadline:
                raise GuardError(f"Plan for run {self.run_id} is still waiting for approval.")
            time.sleep(self.poll_interval)

    def finish_run(self, status: str = "completed") -> dict[str, Any]:
        if not self.run_id:
            raise ValueError("finish_run() needs a guard from start_run().")
        return self._call(
            "POST", f"/api/v1/guard/runs/{self.run_id}/finish", {"agent_id": self.agent_id, "status": status}
        )

    def wait_for_approval(self, decision: GuardDecision, timeout: Optional[float] = None) -> GuardDecision:
        """Poll a pending decision until reviewers decide or the timeout passes."""
        deadline = time.monotonic() + (self.approval_timeout if timeout is None else timeout)
        while decision.pending and decision.decision_id:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise ApprovalTimeout(
                    GuardDecision(
                        decision.decision_id,
                        PENDING,
                        f"Still waiting for approval {decision.approval_id} after "
                        f"{self.approval_timeout if timeout is None else timeout:.0f}s.",
                        action=decision.action,
                        approval_id=decision.approval_id,
                        raw=decision.raw,
                    )
                )
            time.sleep(min(self.poll_interval, max(remaining, 0.01)))
            decision = self.get(decision.decision_id)
        return decision

    def authorize(
        self,
        action: str,
        resource: str = "",
        payload: Any = "",
        *,
        risk: Risk = "normal",
        estimated_tokens: int = 500,
        approval_timeout: Optional[float] = None,
        records: Optional[int] = None,
    ) -> GuardDecision:
        """Check, wait for approval if needed, and raise ActionBlocked unless allowed."""
        decision = self.check(
            action, resource, payload, risk=risk, estimated_tokens=estimated_tokens, records=records
        )
        if decision.pending:
            decision = self.wait_for_approval(decision, approval_timeout)
        if not decision.allowed:
            raise ActionBlocked(decision)
        return decision

    def grant(self, decision: Union[GuardDecision, str], audience: str, *, ttl_seconds: int = 60) -> str:
        """A short-lived signed grant for an allowed decision, for the service named `audience`.

        The receiving service verifies it (agentops_client.grants.GrantVerifier) and redeems it,
        so it works once. Raises GuardUnavailable if AgentOps refuses or cannot be reached.
        """
        decision_id = decision if isinstance(decision, str) else decision.decision_id
        if not decision_id:
            raise GuardUnavailable("This decision has no id (AgentOps was unreachable), so it has no grant.")
        body = self._call(
            "POST",
            f"/api/v1/guard/decisions/{decision_id}/grant",
            {"audience": audience, "ttl_seconds": ttl_seconds},
        )
        token = body.get("grant")
        if not isinstance(token, str) or not token:
            raise GuardUnavailable("AgentOps sent no grant.", body=body)
        return token

    def report(
        self,
        decision: GuardDecision,
        *,
        ok: bool,
        output: Any = "",
        error: Any = "",
        duration_ms: Optional[float] = None,
        usage: Optional[dict[str, Any]] = None,
    ) -> None:
        """Tell AgentOps how an allowed action went. Never raises: the action already ran.

        usage: optional LLM usage behind the action, e.g.
        {"model": "claude-sonnet-5-6", "input_tokens": 1200, "output_tokens": 300, "cost_usd": 0.0081}.
        It shows on the agent report card and in Langfuse / Phoenix traces.
        """
        if not decision.decision_id or decision.status != ALLOW:
            return
        body = {
            "status": "succeeded" if ok else "failed",
            "output": output if isinstance(output, str) else _describe(output),
            "error": error if isinstance(error, str) else _describe(error),
        }
        body["output"] = body["output"][:20_000]
        body["error"] = body["error"][:20_000]
        if duration_ms is not None:
            body["duration_ms"] = round(max(duration_ms, 0.0), 3)
        if usage:
            body["usage"] = {k: usage[k] for k in ("model", "input_tokens", "output_tokens", "cost_usd") if usage.get(k) is not None}
        try:
            self._call("POST", f"/api/v1/guard/decisions/{decision.decision_id}/result", body)
        except GuardUnavailable as exc:
            _log.warning("Could not report result for %s: %s", decision.decision_id, exc)

    def check_grounding(
        self,
        question: str,
        answer: str,
        contexts: Sequence[str],
        *,
        reference: str = "",
        threshold: float = 0.8,
        engine: str = "lexical",
    ) -> dict[str, Any]:
        """Is `answer` backed by `contexts`? Returns verdict ("grounded" / "ungrounded"), reason,
        metrics (faithfulness, answer_relevancy, context_precision, context_recall) and the
        unsupported claims. Raises GuardUnavailable if AgentOps can't be reached.
        """
        return self._call(
            "POST",
            "/api/v1/guard/grounding",
            {"question": question, "answer": answer, "contexts": list(contexts), "reference": reference,
             "threshold": threshold, "engine": engine},
        )

    def record_block(
        self,
        action: str,
        resource: str = "",
        payload: Any = "",
        *,
        reason: str,
        blocked_by: str,
        findings: Optional[list[str]] = None,
    ) -> Optional[GuardDecision]:
        """Put something this client refused on its own into the audit trail. Never raises."""
        text = payload if isinstance(payload, str) else _describe(payload)
        body = {
            "agent_id": self.agent_id,
            "action": action,
            "resource": resource[:200],
            "payload": text[:MAX_PAYLOAD],
            "reason": reason[:500],
            "blocked_by": blocked_by,
            "findings": [str(f)[:80] for f in (findings or [])][:20],
            "source": self.source,
        }
        try:
            return GuardDecision.from_body(self._call("POST", "/api/v1/guard/blocked", body))
        except GuardUnavailable as exc:
            _log.warning("Could not record a block of %s: %s", action, exc)
            return None

    # ------------------------------------------------------------------
    # Ways to wrap code
    # ------------------------------------------------------------------
    @contextlib.contextmanager
    def action(
        self,
        action: str,
        resource: str = "",
        payload: Any = "",
        *,
        risk: Risk = "normal",
        estimated_tokens: int = 500,
        grant_audience: Optional[str] = None,
        records: Optional[int] = None,
    ) -> Iterator[GuardDecision]:
        """`with guard.action("db:migrate", "postgres://prod"):` runs the block only if allowed.

        With `grant_audience`, a grant for that service is fetched first; read it with current_grant().
        """
        decision = self.authorize(
            action, resource, payload, risk=risk, estimated_tokens=estimated_tokens, records=records
        )
        token = _CURRENT_GRANT.set(self.grant(decision, grant_audience)) if grant_audience else None
        started = time.perf_counter()
        try:
            yield decision
        except BaseException as exc:
            self.report(decision, ok=False, error=f"{exc.__class__.__name__}: {exc}",
                        duration_ms=(time.perf_counter() - started) * 1000)
            raise
        finally:
            if token is not None:
                _CURRENT_GRANT.reset(token)
        self.report(decision, ok=True, duration_ms=(time.perf_counter() - started) * 1000)

    def protect(
        self,
        action: Optional[str] = None,
        resource: Union[str, Callable[..., str], None] = None,
        *,
        risk: Risk = "normal",
        estimated_tokens: int = 500,
        payload: Optional[Callable[..., Any]] = None,
        grant_audience: Optional[str] = None,
    ) -> Callable[[F], F]:
        """
        Decorator. `action` defaults to "tool:<function name>". `resource` may be a format
        string using the function's arguments ("svc://{name}") or a callable taking them.
        `payload` may be a callable returning what to send instead of all arguments
        (useful to leave out large or private values). With `grant_audience`, an action grant
        for that service is fetched once the call is allowed; the function reads it with
        agentops_client.current_grant() and passes it on.
        """

        def decorate(fn: F) -> F:
            act = action or f"tool:{fn.__name__}"

            def prepare(args: tuple, kwargs: dict) -> tuple[str, Any]:
                arguments = _bound_arguments(fn, args, kwargs)
                res = _resolve(resource, arguments, f"fn://{fn.__module__}.{fn.__qualname__}")
                body = payload(**arguments) if payload else arguments
                return res, body

            if inspect.iscoroutinefunction(fn):

                @functools.wraps(fn)
                async def async_wrapper(*args: Any, **kwargs: Any) -> Any:
                    res, body = prepare(args, kwargs)
                    decision = await asyncio.to_thread(
                        self.authorize, act, res, body, risk=risk, estimated_tokens=estimated_tokens
                    )
                    grant = (
                        await asyncio.to_thread(self.grant, decision, grant_audience) if grant_audience else None
                    )
                    started = time.perf_counter()
                    token = _CURRENT_GRANT.set(grant) if grant else None
                    try:
                        result = await fn(*args, **kwargs)
                    except BaseException as exc:
                        await asyncio.to_thread(
                            self.report, decision, ok=False, error=f"{exc.__class__.__name__}: {exc}",
                            duration_ms=(time.perf_counter() - started) * 1000,
                        )
                        raise
                    finally:
                        if token is not None:
                            _CURRENT_GRANT.reset(token)
                    await asyncio.to_thread(
                        self.report, decision, ok=True, output=result,
                        duration_ms=(time.perf_counter() - started) * 1000,
                    )
                    return result

                return async_wrapper  # type: ignore[return-value]

            @functools.wraps(fn)
            def wrapper(*args: Any, **kwargs: Any) -> Any:
                res, body = prepare(args, kwargs)
                decision = self.authorize(act, res, body, risk=risk, estimated_tokens=estimated_tokens)
                grant = self.grant(decision, grant_audience) if grant_audience else None
                started = time.perf_counter()
                token = _CURRENT_GRANT.set(grant) if grant else None
                try:
                    result = fn(*args, **kwargs)
                except BaseException as exc:
                    self.report(decision, ok=False, error=f"{exc.__class__.__name__}: {exc}",
                                duration_ms=(time.perf_counter() - started) * 1000)
                    raise
                finally:
                    if token is not None:
                        _CURRENT_GRANT.reset(token)
                self.report(decision, ok=True, output=result, duration_ms=(time.perf_counter() - started) * 1000)
                return result

            return wrapper  # type: ignore[return-value]

        return decorate
