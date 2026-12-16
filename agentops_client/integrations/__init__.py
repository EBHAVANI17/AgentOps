"""
Put AgentOps in front of the tools of popular agent frameworks.

    from agentops_client import Guard
    from agentops_client.integrations import guard_tool, guard_tools

    guard = Guard.from_env(agent_id="support-bot")
    tools = guard_tools([search_tool, refund_tool], guard, risk={"refund": "high"})

guard_tool returns a copy of the tool whose calls go through AgentOps first. It works
by duck typing, so the frameworks are not dependencies of this package:

  * LangChain   StructuredTool / Tool / @tool    (wraps .func and .coroutine)
  * CrewAI      Tool / @tool                     (wraps .func)
  * LangChain or CrewAI BaseTool subclasses      (wraps ._run / ._arun)
  * OpenAI Agents SDK  FunctionTool / @function_tool  (wraps .on_invoke_tool)

You can also decorate the plain function with @guard.protect(...) before handing it to
the framework's own @tool decorator: functools.wraps keeps its signature and docstring.

When AgentOps blocks a call, the tool returns a short "Blocked by AgentOps: ..." message
by default so the model can explain or choose another path. Pass on_block="raise" to raise
ActionBlocked instead.
"""

from __future__ import annotations

import asyncio
import copy
import functools
import inspect
import json
import re
import time
from typing import Any, Callable, Iterable, Literal, Mapping, Optional, Union

from agentops_client.guard import ActionBlocked, Guard, GuardDecision, GuardUnavailable, Risk

__all__ = ["guard_tool", "guard_tools", "blocked_message", "action_name"]

OnBlock = Literal["message", "raise"]
RiskSpec = Union[Risk, Mapping[str, Risk]]


def blocked_message(exc: Exception) -> str:
    if isinstance(exc, ActionBlocked):
        d = exc.decision
        extra = f" (approval {d.approval_id})" if d.approval_id and d.status != "deny" else ""
        return f"Blocked by AgentOps: {d.reason or d.status}{extra}. Do not retry this action unchanged."
    return f"Blocked by AgentOps: governance service unavailable ({exc}). The action was not run."


def _tool_name(tool: Any) -> str:
    return str(getattr(tool, "name", None) or getattr(tool, "__name__", None) or type(tool).__name__)


def action_name(name: str) -> str:
    """A tool name as a valid AgentOps action segment ("Export report" -> "export_report")."""
    slug = re.sub(r"[^A-Za-z0-9_.\-]+", "_", name.strip()).strip("_").lower()
    return slug[:100] or "tool"


def _framework(tool: Any) -> str:
    """'crewai' or 'langchain', from the tool's class hierarchy (user subclasses live elsewhere)."""
    modules = {c.__module__.split(".")[0] for c in type(tool).__mro__}
    return "crewai" if "crewai" in modules else "langchain"


def _risk_for(name: str, risk: RiskSpec) -> Risk:
    if isinstance(risk, str):
        return risk
    return risk.get(name, risk.get("*", "normal"))  # type: ignore[return-value]


def _copy(tool: Any) -> Any:
    if hasattr(tool, "model_copy"):  # pydantic v2 (LangChain, CrewAI)
        return tool.model_copy()
    if hasattr(tool, "copy") and hasattr(tool, "__fields__"):  # pydantic v1
        return tool.copy()
    return copy.copy(tool)


def _set(obj: Any, name: str, value: Any) -> None:
    try:
        setattr(obj, name, value)
    except (AttributeError, TypeError, ValueError):
        object.__setattr__(obj, name, value)  # frozen/validated models


class _Governed:
    """Shared call logic: authorize, run, report; turn blocks into messages or errors."""

    def __init__(self, guard: Guard, action: str, resource: str, risk: Risk, on_block: OnBlock) -> None:
        self.guard, self.action, self.resource, self.risk, self.on_block = guard, action, resource, risk, on_block

    def _resource(self, arguments: Any) -> str:
        if isinstance(arguments, dict):
            try:
                return self.resource.format(**arguments)
            except (KeyError, IndexError, ValueError):
                pass
        return self.resource

    def authorize(self, arguments: Any) -> Union[GuardDecision, str]:
        try:
            return self.guard.authorize(self.action, self._resource(arguments), arguments, risk=self.risk)
        except (ActionBlocked, GuardUnavailable) as exc:
            if self.on_block == "raise":
                raise
            return blocked_message(exc)

    def run(self, fn: Callable[..., Any], arguments: Any, *args: Any, **kwargs: Any) -> Any:
        decision = self.authorize(arguments)
        if isinstance(decision, str):
            return decision
        started = time.perf_counter()
        try:
            result = fn(*args, **kwargs)
        except BaseException as exc:
            self.guard.report(decision, ok=False, error=f"{exc.__class__.__name__}: {exc}",
                              duration_ms=(time.perf_counter() - started) * 1000)
            raise
        self.guard.report(decision, ok=True, output=result, duration_ms=(time.perf_counter() - started) * 1000)
        return result

    async def arun(self, fn: Callable[..., Any], arguments: Any, *args: Any, **kwargs: Any) -> Any:
        decision = await asyncio.to_thread(self.authorize, arguments)
        if isinstance(decision, str):
            return decision
        started = time.perf_counter()
        try:
            result = await fn(*args, **kwargs)
        except BaseException as exc:
            await asyncio.to_thread(self.guard.report, decision, ok=False, error=f"{exc.__class__.__name__}: {exc}",
                                    duration_ms=(time.perf_counter() - started) * 1000)
            raise
        await asyncio.to_thread(self.guard.report, decision, ok=True, output=result,
                                duration_ms=(time.perf_counter() - started) * 1000)
        return result


def _kwargs_view(fn: Callable[..., Any], args: tuple, kwargs: dict) -> dict[str, Any]:
    try:
        bound = inspect.signature(fn).bind_partial(*args, **kwargs)
        data = dict(bound.arguments)
    except (TypeError, ValueError):
        data = {"args": list(args), **kwargs}
    for skip in ("self", "run_manager", "callbacks", "config"):
        data.pop(skip, None)
    return data


def _wrap_sync(gov: _Governed, fn: Callable[..., Any]) -> Callable[..., Any]:
    @functools.wraps(fn)
    def wrapper(*args: Any, **kwargs: Any) -> Any:
        return gov.run(fn, _kwargs_view(fn, args, kwargs), *args, **kwargs)

    return wrapper


def _wrap_async(gov: _Governed, fn: Callable[..., Any]) -> Callable[..., Any]:
    @functools.wraps(fn)
    async def wrapper(*args: Any, **kwargs: Any) -> Any:
        return await gov.arun(fn, _kwargs_view(fn, args, kwargs), *args, **kwargs)

    return wrapper


def guard_tool(
    tool: Any,
    guard: Guard,
    *,
    action: Optional[str] = None,
    resource: Optional[str] = None,
    risk: RiskSpec = "normal",
    on_block: OnBlock = "message",
) -> Any:
    """Return a governed copy of `tool`. The original is not changed."""
    name = _tool_name(tool)
    gov = _Governed(
        guard,
        action or f"tool:{action_name(name)}",
        resource or f"tool://{action_name(name)}",
        _risk_for(name, risk),
        on_block,
    )

    # OpenAI Agents SDK: FunctionTool(name, ..., on_invoke_tool(ctx, input_json) -> awaitable)
    invoke = getattr(tool, "on_invoke_tool", None)
    if callable(invoke):
        governed_guard = guard.with_source("openai-agents")
        gov.guard = governed_guard

        async def on_invoke_tool(ctx: Any, input_json: str) -> Any:
            try:
                arguments = json.loads(input_json) if input_json else {}
            except (TypeError, ValueError):
                arguments = {"raw_input": str(input_json)[:2000]}
            return await gov.arun(invoke, arguments, ctx, input_json)

        new = _copy(tool)
        _set(new, "on_invoke_tool", on_invoke_tool)
        return new

    func = getattr(tool, "func", None)
    coroutine = getattr(tool, "coroutine", None)
    if callable(func) or callable(coroutine):  # LangChain Tool/StructuredTool, CrewAI Tool
        gov.guard = guard.with_source(_framework(tool))
        new = _copy(tool)
        if callable(func):
            _set(new, "func", _wrap_sync(gov, func))
        if callable(coroutine):
            _set(new, "coroutine", _wrap_async(gov, coroutine))
        return new

    run = getattr(tool, "_run", None)
    if callable(run):  # BaseTool subclasses
        gov.guard = guard.with_source(_framework(tool))
        new = _copy(tool)
        object.__setattr__(new, "_run", _wrap_sync(gov, run))
        arun = getattr(tool, "_arun", None)
        if callable(arun) and inspect.iscoroutinefunction(arun):
            object.__setattr__(new, "_arun", _wrap_async(gov, arun))
        return new

    if callable(tool):  # a plain function
        return guard.protect(gov.action, gov.resource, risk=gov.risk)(tool)

    raise TypeError(
        f"Don't know how to guard {type(tool).__name__}: expected a LangChain, CrewAI or "
        "OpenAI Agents tool, or a function."
    )


def guard_tools(
    tools: Iterable[Any],
    guard: Guard,
    *,
    risk: RiskSpec = "normal",
    on_block: OnBlock = "message",
    action_prefix: str = "tool:",
) -> list[Any]:
    """guard_tool for a list. `risk` may map tool names to levels ({"refund": "high", "*": "normal"})."""
    out = []
    for tool in tools:
        name = _tool_name(tool)
        out.append(guard_tool(tool, guard, action=f"{action_prefix}{action_name(name)}", risk=risk, on_block=on_block))
    return out
