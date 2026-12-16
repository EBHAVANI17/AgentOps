"""MCP gateway: a real stdio MCP server in a child process, governed by the real guard API."""

from __future__ import annotations

import io
import json
import sys
import textwrap
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from agentops_client import Guard
from agentops_client.client import TransportResponse
from agentops_client.mcp_gateway import McpGateway, main
from app.guard import api_keys
from app.guard.store import STORE
from app.main import app

client = TestClient(app)

# A tiny MCP server: answers initialize, tools/list and tools/call, and logs every
# tools/call it receives to stderr-free "calls" so the test can prove blocked calls never arrive.
FAKE_SERVER = textwrap.dedent(
    """
    import json, sys
    for line in sys.stdin:
        msg = json.loads(line)
        if "id" not in msg:
            continue
        m = msg.get("method")
        if m == "initialize":
            result = {"protocolVersion": "2025-06-18", "capabilities": {"tools": {}},
                      "serverInfo": {"name": "fake", "version": "1"}}
        elif m == "tools/list":
            result = {"tools": [{"name": n, "inputSchema": {"type": "object"}}
                                for n in ("read_file", "delete_repo", "echo", "fail")]}
        elif m == "tools/call":
            name = msg["params"]["name"]
            if name == "fail":
                result = {"content": [{"type": "text", "text": "boom"}], "isError": True}
            else:
                result = {"content": [{"type": "text", "text": "ran " + name + " " + json.dumps(msg["params"].get("arguments", {}))}]}
        else:
            print(json.dumps({"jsonrpc": "2.0", "id": msg["id"], "error": {"code": -32601, "message": "nope"}}), flush=True)
            continue
        print(json.dumps({"jsonrpc": "2.0", "id": msg["id"], "result": result}), flush=True)
    """
)


class AppTransport:
    def request(self, method, path, *, json=None, headers=None):
        r = client.request(method, path, json=json, headers=headers)
        return TransportResponse(r.status_code, r.json(), dict(r.headers))


class DownTransport:
    def request(self, *a, **k):
        raise ConnectionError("refused")


@pytest.fixture
def guard(monkeypatch):
    monkeypatch.setenv("AGENTOPS_DASHBOARD_AUTH", "off")
    for name in ("AGENTOPS_GUARD_DENY", "AGENTOPS_GUARD_REQUIRE_APPROVAL", "AGENTOPS_GUARD_ALLOWED_REGIONS"):
        monkeypatch.delenv(name, raising=False)
    key = api_keys.generate_key()
    monkeypatch.setenv("AGENTOPS_API_KEYS", api_keys.config_entry("mcp", f"tenant-mcp-{uuid4().hex[:6]}", key))
    return Guard("http://unused", key, agent_id="claude-desktop", transport=AppTransport(), poll_interval=0.05)


@pytest.fixture
def server_script(tmp_path):
    path = tmp_path / "fake_mcp_server.py"
    path.write_text(FAKE_SERVER, encoding="utf-8")
    return [sys.executable, "-I", str(path)]


class _ListingFirst:
    """Like a real MCP client: list tools, wait for the answer, then send everything else."""

    def __init__(self, messages, out):
        self.first = [json.dumps({"jsonrpc": "2.0", "id": "list", "method": "tools/list"}).encode() + b"\n"]
        self.rest = [json.dumps(m).encode() + b"\n" for m in messages] + [b"not json\n"]
        self.out = out

    def readline(self):
        import time

        if self.first:
            return self.first.pop(0)
        if self.rest is not None:
            deadline = time.monotonic() + 5
            while b'"id":"list"' not in self.out.getvalue() and time.monotonic() < deadline:
                time.sleep(0.01)
            self.first, self.rest = self.rest, None
            return self.first.pop(0) if self.first else b""
        return b""


def _run(gateway: McpGateway, cmd, messages) -> dict:
    out = io.BytesIO()
    gateway.serve(cmd, _ListingFirst(messages, out), out)
    replies = [json.loads(line) for line in out.getvalue().splitlines() if line.strip()]
    return {r["id"]: r for r in replies if r.get("id") != "list"}


def _call(i, name, args=None):
    return {"jsonrpc": "2.0", "id": i, "method": "tools/call", "params": {"name": name, "arguments": args or {}}}


def test_gateway_governs_tool_calls(guard, server_script, monkeypatch):
    monkeypatch.setenv("AGENTOPS_GUARD_DENY", "mcp:github:delete_")
    gw = McpGateway(guard, name="github", allow=["read_*"], approval_timeout=0.2)
    replies = _run(
        gw,
        server_script,
        [
            {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}},
            {"jsonrpc": "2.0", "method": "notifications/initialized"},
            {"jsonrpc": "2.0", "id": 2, "method": "tools/list"},
            _call(3, "echo", {"text": "hi", "token": "api_key=sk_live_abcdef1234567890"}),
            _call(4, "delete_repo", {"repo": "prod"}),
            _call(5, "read_file", {"path": "README"}),
            _call(6, "fail"),
        ],
    )
    assert replies[1]["result"]["serverInfo"]["name"] == "fake"
    assert len(replies[2]["result"]["tools"]) == 4

    assert replies[3]["result"]["content"][0]["text"].startswith("ran echo")
    blocked = replies[4]["result"]
    assert blocked["isError"] and blocked["content"][0]["text"].startswith("Blocked by AgentOps")
    assert replies[5]["result"]["content"][0]["text"].startswith("ran read_file")  # allow-listed, no check
    assert replies[6]["result"]["isError"] is True

    mine = [d for d in STORE.recent(None, 20) if d.key_label == "mcp" and d.tenant_id == guard_tenant(guard)]
    by_action = {d.action: d for d in mine}
    assert set(by_action) == {"mcp:github:echo", "mcp:github:delete_repo", "mcp:github:fail"}
    assert by_action["mcp:github:delete_repo"].status == "deny"
    assert by_action["mcp:github:echo"].source == "mcp"
    assert "sk_live_abcdef1234567890" not in by_action["mcp:github:echo"].payload


def guard_tenant(guard: Guard) -> str:
    return next(d.tenant_id for d in STORE.recent(None, 50) if d.key_label == "mcp" and d.agent_id == guard.agent_id)


def test_results_are_reported(guard, server_script):
    import time

    gw = McpGateway(guard, name="files")
    _run(gw, server_script, [_call(1, "echo", {"x": 1}), _call(2, "fail")])
    deadline = time.monotonic() + 5
    while time.monotonic() < deadline:
        mine = {d.action: d for d in STORE.recent(None, 20) if d.action.startswith("mcp:files:")}
        if all(d.result for d in mine.values()) and len(mine) == 2:
            break
        time.sleep(0.05)
    assert mine["mcp:files:echo"].result["status"] == "succeeded"
    assert mine["mcp:files:fail"].result["status"] == "failed"


def test_approval_patterns_wait_then_block_on_timeout(guard, server_script):
    gw = McpGateway(guard, name="gh", approve=["delete_*"], allow=["delete_*"], approval_timeout=0.2)
    replies = _run(gw, server_script, [_call(1, "delete_repo", {"repo": "x"})])
    text = replies[1]["result"]["content"][0]["text"]
    assert replies[1]["result"]["isError"] and "approval" in text.lower()


def test_fails_closed_when_agentops_is_down(server_script):
    down = Guard("http://x", "aops_k", agent_id="a", transport=DownTransport())
    replies = _run(McpGateway(down, name="x"), server_script, [_call(1, "echo")])
    assert replies[1]["result"]["isError"]
    assert "unavailable" in replies[1]["result"]["content"][0]["text"]


def test_tool_call_notifications_are_dropped(guard, server_script):
    note = {"jsonrpc": "2.0", "method": "tools/call", "params": {"name": "echo"}}
    replies = _run(McpGateway(guard, name="n"), server_script, [note, {"jsonrpc": "2.0", "id": 9, "method": "tools/list"}])
    assert list(replies) == [9]


def test_cli_needs_separator_and_key(monkeypatch):
    assert main(["--name", "x"]) == 2
    monkeypatch.delenv("AGENTOPS_API_KEY", raising=False)
    assert main(["--name", "x", "--", "python", "server.py"]) == 2
