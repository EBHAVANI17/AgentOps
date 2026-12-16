"""
AgentOps MCP gateway: governance for any MCP tool server, with no code changes.

It sits between an MCP client (Claude Desktop, Claude Code, Cursor, your own agent) and
an MCP server that speaks stdio. Everything passes straight through except tool calls:
before a `tools/call` reaches the server, the gateway asks AgentOps. Blocked calls never
reach the server; the client gets a tool error explaining why. Allowed calls run, and the
result is reported back to AgentOps for the audit trail.

Use it by putting the gateway in front of the server command in your MCP client config:

    {
      "mcpServers": {
        "github": {
          "command": "python",
          "args": ["-m", "agentops_client.mcp_gateway", "--name", "github",
                   "--approve", "delete_*", "--approve", "merge_*",
                   "--", "npx", "-y", "some-github-mcp-server"],
          "env": {"AGENTOPS_URL": "http://127.0.0.1:8010",
                  "AGENTOPS_API_KEY": "aops_...", "AGENTOPS_AGENT_ID": "claude-desktop"}
        }
      }
    }

Options:
  --name NAME        label for the server; actions are "mcp:NAME:TOOL"
  --approve PATTERN  tools needing two reviewers (glob, repeatable), e.g. "delete_*"
  --allow PATTERN    read-only tools to pass without a check (glob, repeatable)
  --approval-timeout SECONDS  how long a call waits for reviewers (default 120)
Tool security (see agentops_client.mcp_security):
  --tool-scan block|warn|off    poisoned tool definitions (default block)
  --output-scan block|warn|off  instructions hidden in tool results (default warn)
  --pins PATH        approved tool fingerprints (default ~/.agentops/mcp-pins.json)
  --no-pins          do not fingerprint tools
  --trust-changes    accept changed tool definitions automatically (development only)

Fails closed: if AgentOps is unreachable, tool calls are refused.
This gateway speaks stdio. For MCP servers reached over HTTP, and to share one governed
server with a whole team, use agentops_client.mcp_http_gateway.
"""

from __future__ import annotations

import argparse
import fnmatch
import json
import subprocess
import sys
import threading
from pathlib import Path
from typing import IO, Any, Callable, Optional, Sequence, Union

from agentops_client.guard import ActionBlocked, Guard, GuardDecision, GuardUnavailable
from agentops_client.mcp_security import PinStore, ToolSecurity, default_pin_path

__all__ = ["McpGateway", "McpGovernor", "add_policy_arguments", "governor_from_args", "main"]


def _log(msg: str) -> None:
    # stdout carries the protocol, so diagnostics go to stderr.
    print(f"[agentops-mcp-gateway] {msg}", file=sys.stderr, flush=True)


def tool_error(msg_id: Any, text: str) -> dict[str, Any]:
    return {"jsonrpc": "2.0", "id": msg_id, "result": {"content": [{"type": "text", "text": text}], "isError": True}}


class McpGovernor:
    """
    The transport-independent part of an MCP gateway: decides tools/call requests with
    AgentOps, filters tools/list answers and checks tool results. Both the stdio gateway
    and the HTTP gateway use it; `guard` can be swapped per call (one per signed-in user).
    """

    def __init__(
        self,
        guard: Guard,
        *,
        name: str,
        approve: Sequence[str] = (),
        allow: Sequence[str] = (),
        approval_timeout: float = 120.0,
        security: Union[ToolSecurity, bool, None] = True,
    ) -> None:
        if security is True:  # default: scan tools and results, pin tools for this process only
            security = ToolSecurity(name, pins=PinStore(None), log=_log)
        elif security is False:
            security = None
        self.guard = guard.with_source("mcp")
        self.name = name
        self.approve = list(approve)
        self.allow = list(allow)
        self.approval_timeout = approval_timeout
        self.security = security
        if security is not None and security.on_event is None:
            security.on_event = self._record_security_event

    def _matches(self, tool: str, patterns: Sequence[str]) -> bool:
        return any(fnmatch.fnmatchcase(tool, p) for p in patterns)

    def action_for(self, tool: str) -> str:
        from agentops_client.integrations import action_name

        return f"mcp:{action_name(self.name)}:{action_name(tool) if tool else 'unknown'}"

    def _record_security_event(self, kind: str, tool: str, reason: str, findings: list[str]) -> None:
        threading.Thread(
            target=self.guard.record_block,
            args=(self.action_for(tool), f"mcp://{self.name}/{tool}", ""),
            kwargs={"reason": f"Tool hidden from the agent: {reason}.", "blocked_by": f"mcp-tool-{kind}",
                    "findings": findings},
            daemon=True,
        ).start()

    def decide(self, params: Any, guard: Optional[Guard] = None) -> tuple[Optional[GuardDecision], Optional[str]]:
        """
        Decide one tools/call. Returns (decision, None) when the call may go ahead (decision
        is None for allow-listed tools) or (None, message) when it must be refused.
        """
        guard = (guard or self.guard).with_source("mcp")
        params = params if isinstance(params, dict) else {}
        tool = str(params.get("name") or "")
        arguments = params.get("arguments") if isinstance(params.get("arguments"), dict) else {}
        action = self.action_for(tool)
        resource = f"mcp://{self.name}/{tool}"
        if self.security is not None and tool:
            reason = self.security.call_block_reason(tool)
            if reason:
                kind = "changed" if "changed since" in reason else "poisoned" if "poisoned" in reason else "unlisted"
                threading.Thread(
                    target=guard.record_block,
                    args=(action, resource, arguments),
                    kwargs={"reason": f"Tool call refused: {reason}.", "blocked_by": f"mcp-tool-{kind}"},
                    daemon=True,
                ).start()
                return None, f"Blocked by AgentOps: {reason}."
        if tool and self._matches(tool, self.allow) and not self._matches(tool, self.approve):
            return None, None
        try:
            decision = guard.authorize(
                action,
                resource,
                arguments,
                risk="high" if self._matches(tool, self.approve) else "normal",
                approval_timeout=self.approval_timeout,
            )
        except ActionBlocked as exc:
            d = exc.decision
            where = f" Approval id: {d.approval_id}." if d.approval_id and d.status != "deny" else ""
            return None, f"Blocked by AgentOps: {d.reason or d.status}.{where}"
        except GuardUnavailable as exc:
            _log(f"refusing {action}: {exc}")
            return None, f"Blocked: AgentOps governance is unavailable ({exc})."
        except Exception as exc:  # never let a gateway bug turn into an unchecked call
            _log(f"refusing {action}: unexpected {exc!r}")
            return None, "Blocked: the AgentOps gateway hit an internal error."
        return decision, None

    def on_response(
        self, message: Any, method: Optional[str], decision: Optional[GuardDecision], guard: Optional[Guard] = None
    ) -> Any:
        """Check the server's answer to a request this governor saw, before the client gets it."""
        if not isinstance(message, dict) or "method" in message:
            return message
        if method == "tools/list" and self.security is not None and isinstance(message.get("result"), dict):
            return {**message, "result": self.security.review_list_result(message["result"])}
        if method != "tools/call":
            return message
        findings: list[str] = []
        if self.security is not None and isinstance(message.get("result"), dict):
            result, findings = self.security.review_call_result(message["result"])
            message = {**message, "result": result}
        if decision is not None:
            result = message.get("result") if isinstance(message.get("result"), dict) else {}
            failed = "error" in message or bool(result.get("isError"))
            text = " ".join(
                str(c.get("text", "")) for c in result.get("content", []) if isinstance(c, dict)
            ) or json.dumps(message.get("error") or result)[:4000]
            if findings:
                text = f"[AgentOps flagged this result: {', '.join(findings)}] {text}"
            threading.Thread(
                target=(guard or self.guard).with_source("mcp").report,
                args=(decision,),
                kwargs={"ok": not failed, "output": "" if failed else text, "error": text if failed else ""},
                daemon=True,
            ).start()
        return message


class McpGateway:
    """Governs one stdio MCP server for one MCP client."""

    def __init__(
        self,
        guard: Guard,
        *,
        name: str,
        approve: Sequence[str] = (),
        allow: Sequence[str] = (),
        approval_timeout: float = 120.0,
        security: Union[ToolSecurity, bool, None] = True,
        governor: Optional[McpGovernor] = None,
    ) -> None:
        self.governor = governor or McpGovernor(
            guard, name=name, approve=approve, allow=allow, approval_timeout=approval_timeout, security=security
        )
        approval_timeout = self.governor.approval_timeout
        self.guard = self.governor.guard
        self.name = name
        self.approval_timeout = approval_timeout
        self._out_lock = threading.Lock()
        self._in_lock = threading.Lock()
        # request id -> (method, decision) for requests whose answers need checking
        self._inflight: dict[str, tuple[str, Optional[GuardDecision]]] = {}
        self._inflight_lock = threading.Lock()
        self._client_out: Optional[IO[bytes]] = None
        self._upstream_in: Optional[IO[bytes]] = None
        self._workers: list[threading.Thread] = []

    # ------------------------------------------------------------------
    # Writing
    # ------------------------------------------------------------------
    def _write(self, stream: IO[bytes], lock: threading.Lock, line: bytes) -> None:
        with lock:
            stream.write(line if line.endswith(b"\n") else line + b"\n")
            stream.flush()

    def to_client(self, message: Any) -> None:
        assert self._client_out is not None
        self._write(self._client_out, self._out_lock, json.dumps(message, separators=(",", ":")).encode("utf-8"))

    def to_upstream(self, message: Any) -> None:
        assert self._upstream_in is not None
        self._write(self._upstream_in, self._in_lock, json.dumps(message, separators=(",", ":")).encode("utf-8"))

    def _track(self, msg_id: Any, method: str, decision: Optional[GuardDecision]) -> None:
        if msg_id is None:
            return
        with self._inflight_lock:
            self._inflight[json.dumps(msg_id)] = (method, decision)

    def govern_call(self, message: dict[str, Any]) -> None:
        """Decide one tools/call, then forward it or answer it with an error."""
        msg_id = message.get("id")
        decision, refusal = self.governor.decide(message.get("params"))
        if refusal is not None:
            self.to_client(tool_error(msg_id, refusal))
            return
        self._track(msg_id, "tools/call", decision)
        self.to_upstream(message)

    # ------------------------------------------------------------------
    # Pumps
    # ------------------------------------------------------------------
    def handle_client_line(self, raw: bytes) -> None:
        if not raw.strip():
            return
        try:
            parsed = json.loads(raw)
        except ValueError:
            _log("dropped a line from the client that is not JSON")
            return
        for message in parsed if isinstance(parsed, list) else [parsed]:
            if isinstance(message, dict) and message.get("method") == "tools/list" and "id" in message:
                self._track(message.get("id"), "tools/list", None)
                self.to_upstream(message)
            elif isinstance(message, dict) and message.get("method") == "tools/call":
                if "id" not in message:  # a notification can't carry a result back; refuse it silently
                    _log("dropped a tools/call sent as a notification")
                    continue
                worker = threading.Thread(target=self.govern_call, args=(message,), daemon=True)
                self._workers = [w for w in self._workers if w.is_alive()] + [worker]
                worker.start()
            else:
                self.to_upstream(message)

    def handle_upstream_line(self, raw: bytes) -> None:
        if not raw.strip():
            return
        try:
            message = json.loads(raw)
        except ValueError:
            _log("dropped a line from the server that is not JSON")
            return
        if isinstance(message, dict) and "method" not in message and "id" in message:
            with self._inflight_lock:
                tracked = self._inflight.pop(json.dumps(message.get("id")), None)
            if tracked is not None:
                message = self.governor.on_response(message, tracked[0], tracked[1])
        self.to_client(message)

    def serve(
        self,
        upstream_cmd: Sequence[str],
        client_in: IO[bytes],
        client_out: IO[bytes],
        popen: Callable[..., subprocess.Popen] = subprocess.Popen,
    ) -> int:
        proc = popen(list(upstream_cmd), stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=None)
        self._client_out = client_out
        self._upstream_in = proc.stdin

        def pump_upstream() -> None:
            assert proc.stdout is not None
            for line in iter(proc.stdout.readline, b""):
                try:
                    self.handle_upstream_line(line)
                except Exception as exc:
                    _log(f"error relaying server output: {exc!r}")

        reader = threading.Thread(target=pump_upstream, daemon=True)
        reader.start()
        try:
            for line in iter(client_in.readline, b""):
                self.handle_client_line(line)
        except (BrokenPipeError, OSError) as exc:
            _log(f"stopped: {exc}")
        finally:
            # Let calls that are still being checked finish before closing the server's input.
            for worker in list(self._workers):
                worker.join(timeout=self.approval_timeout + 15)
            try:
                if proc.stdin:
                    proc.stdin.close()
            except OSError:
                pass
            try:
                code = proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                proc.terminate()
                code = proc.wait(timeout=5)
            reader.join(timeout=2)
        return code or 0


def add_policy_arguments(parser: argparse.ArgumentParser) -> None:
    """Options shared by the stdio and HTTP gateways."""
    parser.add_argument("--name", default="mcp", help="label for this server; actions are mcp:NAME:TOOL")
    parser.add_argument("--approve", action="append", default=[], help="glob of tools needing 2 approvals")
    parser.add_argument("--allow", action="append", default=[], help="glob of tools to pass without a check")
    parser.add_argument("--approval-timeout", type=float, default=120.0)
    parser.add_argument("--agent-id", default=None, help="defaults to AGENTOPS_AGENT_ID or mcp-client")
    parser.add_argument("--tool-scan", choices=("block", "warn", "off"), default="block",
                        help="what to do with tools whose definition looks poisoned (default block)")
    parser.add_argument("--output-scan", choices=("block", "warn", "off"), default="warn",
                        help="what to do with tool results that look like instructions to the AI (default warn)")
    parser.add_argument("--pins", default=None, help=f"pin file for approved tools (default {default_pin_path()})")
    parser.add_argument("--no-pins", action="store_true", help="do not fingerprint tools")
    parser.add_argument("--trust-changes", action="store_true",
                        help="accept changed tool definitions automatically (development only)")


def governor_from_args(opts: argparse.Namespace) -> Optional[McpGovernor]:
    """Build the guard and governor from parsed options; None (after logging why) on a setup error."""
    try:
        guard = Guard.from_env(agent_id=opts.agent_id or None)
    except ValueError as exc:
        _log(str(exc) + " Set AGENTOPS_API_KEY.")
        return None
    if guard.agent_id == "agent" and not opts.agent_id:
        guard.agent_id = "mcp-client"
    try:
        pins = None if opts.no_pins else PinStore(Path(opts.pins).expanduser() if opts.pins else default_pin_path())
    except ValueError as exc:
        _log(str(exc))
        return None
    security = ToolSecurity(
        opts.name,
        pins=pins,
        tool_scan=opts.tool_scan,
        output_scan=opts.output_scan,
        trust_changes=opts.trust_changes,
        log=_log,
    )
    return McpGovernor(guard, name=opts.name, approve=opts.approve, allow=opts.allow,
                       approval_timeout=opts.approval_timeout, security=security)


def main(argv: Optional[Sequence[str]] = None) -> int:
    args_list = list(sys.argv[1:] if argv is None else argv)
    if "--" not in args_list:
        print("usage: python -m agentops_client.mcp_gateway [options] -- <mcp server command...>", file=sys.stderr)
        return 2
    split = args_list.index("--")
    own, upstream = args_list[:split], args_list[split + 1 :]
    parser = argparse.ArgumentParser(prog="agentops-mcp-gateway", description="AgentOps governance for MCP tools.")
    add_policy_arguments(parser)
    opts = parser.parse_args(own)
    if not upstream:
        parser.error("give the MCP server command after --")
    governor = governor_from_args(opts)
    if governor is None:
        return 2
    gateway = McpGateway(governor.guard, name=opts.name, governor=governor)
    _log(f"governing '{opts.name}' -> {' '.join(upstream)}")
    return gateway.serve(upstream, sys.stdin.buffer, sys.stdout.buffer)


if __name__ == "__main__":
    raise SystemExit(main())
