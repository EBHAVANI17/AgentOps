"""Python SDK (Guard) and framework plug-ins, run against the real guard API in-process."""

from __future__ import annotations

import asyncio
import threading
import time
from dataclasses import dataclass
from typing import Any, Awaitable, Callable, Optional
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from pydantic import BaseModel

from agentops_client import ActionBlocked, ApprovalTimeout, Guard, GuardUnavailable
from agentops_client.client import TransportResponse
from agentops_client.integrations import guard_tool, guard_tools
from app.guard import api_keys
from app.guard.store import STORE
from app.main import app

client = TestClient(app)


class AppTransport:
    """SDK transport that calls the FastAPI app in-process."""

    def request(self, method, path, *, json=None, headers=None):
        r = client.request(method, path, json=json, headers=headers)
        try:
            body = r.json()
        except ValueError:
            body = r.text
        return TransportResponse(r.status_code, body, dict(r.headers))


class DownTransport:
    def request(self, *a, **k):
        raise ConnectionError("connection refused")


@pytest.fixture
def guard(monkeypatch) -> Guard:
    monkeypatch.setenv("AGENTOPS_DASHBOARD_AUTH", "off")
    monkeypatch.setenv("AGENTOPS_GUARD_DURABLE", "off")
    for name in ("AGENTOPS_GUARD_DENY", "AGENTOPS_GUARD_REQUIRE_APPROVAL", "AGENTOPS_GUARD_ALLOWED_REGIONS"):
        monkeypatch.delenv(name, raising=False)
    key = api_keys.generate_key()
    monkeypatch.setenv("AGENTOPS_API_KEYS", api_keys.config_entry("sdk-test", f"tenant-sdk-{uuid4().hex[:6]}", key))
    return Guard("http://unused", key, agent_id="ops-bot", transport=AppTransport(), poll_interval=0.05)


def _stored(decision_id: str):
    return STORE.get(decision_id)


def _approve_when_pending(action: str, signers=("alice", "bob"), reject: bool = False) -> threading.Thread:
    def run():
        deadline = time.monotonic() + 10
        while time.monotonic() < deadline:
            for a in client.get("/api/v1/live/approvals").json()["approvals"]:
                if a["action"] == action:
                    if reject:
                        client.post(f"/api/v1/live/approvals/{a['approval_id']}/reject",
                                    json={"approver_id": signers[0], "reason": "no"})
                    else:
                        for who in signers:
                            client.post(f"/api/v1/live/approvals/{a['approval_id']}/sign", json={"approver_id": who})
                    return
            time.sleep(0.05)

    t = threading.Thread(target=run, daemon=True)
    t.start()
    return t


# ---------------------------------------------------------------- Guard
def test_protect_allows_runs_and_reports(guard):
    calls = []

    @guard.protect(action="data:summarize", resource="dataset://{name}")
    def summarize(name: str, rows: int = 10) -> str:
        calls.append(name)
        return f"summary of {name}"

    assert summarize("sales") == "summary of sales"
    assert summarize.__name__ == "summarize" and calls == ["sales"]
    d = STORE.recent(None, 1)[0]
    assert d.action == "data:summarize" and d.resource == "dataset://sales"
    assert '"rows": 10' in d.payload
    assert d.result["status"] == "succeeded" and "summary of sales" in d.result["output"]


def test_protect_blocks_without_calling(guard):
    called = []

    @guard.protect(action="critical:drop_table")
    def drop(table: str) -> None:
        called.append(table)

    with pytest.raises(ActionBlocked) as err:
        drop("ledger")
    assert called == []
    assert err.value.decision.status == "deny"
    assert "admin" in str(err.value)


def test_failure_is_reported_and_reraised(guard):
    @guard.protect()
    def flaky() -> None:
        raise RuntimeError("disk full")

    with pytest.raises(RuntimeError):
        flaky()
    d = STORE.recent(None, 1)[0]
    assert d.action == "tool:flaky"
    assert d.result["status"] == "failed" and "disk full" in d.result["error"]


def test_async_functions(guard):
    @guard.protect(action="mail:send")
    async def send(to: str) -> str:
        await asyncio.sleep(0)
        return f"sent to {to}"

    assert asyncio.run(send("team")) == "sent to team"
    assert STORE.recent(None, 1)[0].result["status"] == "succeeded"


def test_high_risk_waits_for_approval(guard):
    t = _approve_when_pending("k8s:restart")

    @guard.protect(action="k8s:restart", resource="svc://{name}", risk="high")
    def restart(name: str) -> str:
        return "restarted"

    assert restart("payments-api") == "restarted"
    t.join(2)
    d = next(d for d in STORE.recent(None, 20) if d.action == "k8s:restart")
    assert d.status == "allow" and sorted(d.approvers) == ["alice", "bob"]


def test_rejection_raises(guard):
    t = _approve_when_pending("k8s:delete", signers=("carol",), reject=True)
    with pytest.raises(ActionBlocked) as err:
        guard.authorize("k8s:delete", "ns://prod", {"ns": "prod"}, risk="high")
    t.join(2)
    assert err.value.decision.status == "deny"


def test_approval_timeout(guard):
    with pytest.raises(ApprovalTimeout) as err:
        guard.authorize("k8s:cordon", risk="high", approval_timeout=0.2)
    assert err.value.decision.approval_id


def test_context_manager(guard):
    with guard.action("db:migrate", "postgres://staging", {"version": 42}) as decision:
        assert decision.allowed
    assert _stored(decision.decision_id).result["status"] == "succeeded"


def test_fail_closed_and_fail_open():
    closed = Guard("http://x", "aops_k", agent_id="a", transport=DownTransport())
    with pytest.raises(GuardUnavailable):
        closed.authorize("data:read")

    opened = Guard("http://x", "aops_k", agent_id="a", transport=DownTransport(), fail_open=True)
    ran = []

    @opened.protect()
    def work() -> str:
        ran.append(1)
        return "ok"

    assert work() == "ok" and ran == [1]


def test_bad_key_never_fails_open(guard):
    bad = Guard("http://x", "aops_wrong", agent_id="a", transport=AppTransport(), fail_open=True)
    with pytest.raises(GuardUnavailable) as err:
        bad.check("data:read")
    assert err.value.status_code == 401


def test_large_payload_is_truncated(guard):
    d = guard.check("data:analyze", "r", {"blob": "x" * 10_000})
    assert d.allowed
    assert len(STORE.get(d.decision_id).payload) <= 2000


def test_from_env_requires_key(monkeypatch):
    monkeypatch.delenv("AGENTOPS_API_KEY", raising=False)
    with pytest.raises(ValueError):
        Guard.from_env(agent_id="a")


# ---------------------------------------------------------------- plug-ins (shapes of the real frameworks)
class FakeLangChainTool(BaseModel):  # like langchain_core.tools.StructuredTool
    name: str
    description: str = ""
    func: Optional[Callable[..., Any]] = None
    coroutine: Optional[Callable[..., Awaitable[Any]]] = None

    def invoke(self, args: dict) -> Any:
        return self.func(**args)

    async def ainvoke(self, args: dict) -> Any:
        return await self.coroutine(**args)


@dataclass
class FakeFunctionTool:  # like agents.FunctionTool (OpenAI Agents SDK)
    name: str
    on_invoke_tool: Callable[[Any, str], Awaitable[Any]]


class FakeBaseTool(BaseModel):  # like a crewai/langchain BaseTool subclass
    name: str = "lookup"

    def _run(self, query: str) -> str:
        return f"found {query}"

    def run(self, **kwargs: Any) -> str:
        return self._run(**kwargs)


def test_langchain_style_tool(guard):
    async def acall(city: str) -> str:
        return f"async weather {city}"

    tool = FakeLangChainTool(name="weather", func=lambda city: f"weather {city}", coroutine=acall)
    governed = guard_tool(tool, guard)
    assert governed is not tool and tool.func("x") == "weather x"
    assert governed.invoke({"city": "Pune"}) == "weather Pune"
    d = STORE.recent(None, 1)[0]
    assert d.action == "tool:weather" and d.source == "langchain" and "Pune" in d.payload
    assert asyncio.run(governed.ainvoke({"city": "Oslo"})) == "async weather Oslo"


def test_blocked_tool_returns_message_or_raises(guard):
    tool = FakeLangChainTool(name="drop_db", func=lambda name: "dropped")
    governed = guard_tool(tool, guard, action="critical:drop_db")
    msg = governed.invoke({"name": "prod"})
    assert msg.startswith("Blocked by AgentOps:") and "admin" in msg

    strict = guard_tool(tool, guard, action="critical:drop_db", on_block="raise")
    with pytest.raises(ActionBlocked):
        strict.invoke({"name": "prod"})


def test_openai_agents_style_tool(guard):
    async def invoke(ctx: Any, input_json: str) -> str:
        return f"ok {input_json}"

    tool = FakeFunctionTool(name="create_ticket", on_invoke_tool=invoke)
    governed = guard_tool(tool, guard, resource="jira://{project}")
    out = asyncio.run(governed.on_invoke_tool(None, '{"project": "OPS", "title": "x"}'))
    assert out.startswith("ok ")
    d = STORE.recent(None, 1)[0]
    assert d.source == "openai-agents" and d.resource == "jira://OPS" and d.result["status"] == "succeeded"
    assert tool.on_invoke_tool is invoke


def test_basetool_subclass_and_plain_function(guard):
    governed = guard_tool(FakeBaseTool(), guard)
    assert governed.run(query="invoices") == "found invoices"
    assert STORE.recent(None, 1)[0].action == "tool:lookup"

    def ping(host: str) -> str:
        return f"pong {host}"

    assert guard_tool(ping, guard)("db1") == "pong db1"


def test_guard_tools_with_per_tool_risk(guard):
    # refund needs approval; a short timeout turns the wait into a block message
    guard.approval_timeout = 0.2
    tools = guard_tools(
        [FakeLangChainTool(name="search", func=lambda q: q), FakeLangChainTool(name="refund", func=lambda amount: "refunded")],
        guard,
        risk={"refund": "high"},
    )
    assert tools[0].invoke({"q": "hello"}) == "hello"
    msg = tools[1].invoke({"amount": 10})
    assert msg.startswith("Blocked by AgentOps:") and "approval" in msg.lower()


def test_unknown_object_is_rejected(guard):
    with pytest.raises(TypeError):
        guard_tool(object(), guard)


def test_tool_names_with_spaces_become_valid_actions(guard):
    # CrewAI's @tool("Export report") gives names with spaces; the server only accepts [A-Za-z0-9_.:/-*].
    from agentops_client.integrations import action_name

    assert action_name("Export report") == "export_report"
    assert action_name("  weird/Name!! ") == "weird_name"
    tool = FakeLangChainTool(name="Export report", func=lambda region: f"exported {region}")
    assert guard_tools([tool], guard)[0].invoke({"region": "eu"}) == "exported eu"
    assert STORE.recent(None, 1)[0].action == "tool:export_report"


def test_framework_detected_from_class_hierarchy(guard):
    # A user's subclass lives in their own module; the framework is found through its bases.
    Base = type("BaseTool", (BaseModel,), {"__module__": "crewai.tools.base_tool"})

    class MyCrewTool(Base):  # defined in this test module, like a user's tool
        name: str = "search docs"

        def _run(self, query: str) -> str:
            return query

        def run(self, **kw):
            return self._run(**kw)

    assert guard_tool(MyCrewTool(), guard).run(query="q") == "q"
    d = STORE.recent(None, 1)[0]
    assert d.source == "crewai" and d.action == "tool:search_docs"


def test_report_sends_llm_usage(guard):
    d = guard.check("llm:answer", resource="ticket://42")
    guard.report(d, ok=True, output="done",
                 usage={"model": "claude-sonnet-5-6", "input_tokens": 900, "output_tokens": 120, "cost_usd": 0.004, "junk": 1})
    stored = STORE.recent(None, 1)[0]
    assert stored.result["usage"] == {"model": "claude-sonnet-5-6", "input_tokens": 900, "output_tokens": 120, "cost_usd": 0.004}
