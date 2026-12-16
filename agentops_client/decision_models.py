"""Client for AgentOps decision models (Choice / Noul / Score)."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from typing import Any, Optional

from agentops_client.client import HttpxTransport, Transport
from agentops_client.guard import GuardUnavailable


@dataclass
class DecisionAnswerView:
    id: str
    type: str
    selected: Optional[str] = None
    probabilities: dict[str, float] = field(default_factory=dict)
    confidence: float = 0.0
    p_true: Optional[float] = None
    score: Optional[float] = None
    escalate: bool = False
    provider: str = "local"

    @classmethod
    def from_body(cls, body: dict[str, Any]) -> "DecisionAnswerView":
        return cls(
            id=str(body.get("id") or ""),
            type=str(body.get("type") or ""),
            selected=body.get("selected"),
            probabilities=dict(body.get("probabilities") or {}),
            confidence=float(body.get("confidence") or 0.0),
            p_true=body.get("p_true"),
            score=body.get("score"),
            escalate=bool(body.get("escalate")),
            provider=str(body.get("provider") or "local"),
        )


@dataclass
class DecisionResult:
    answers: list[DecisionAnswerView]
    provider: str
    latency_ms: float
    notes: dict[str, Any] = field(default_factory=dict)
    tenant_id: Optional[str] = None
    raw: dict[str, Any] = field(default_factory=dict)

    @classmethod
    def from_body(cls, body: dict[str, Any]) -> "DecisionResult":
        answers = [DecisionAnswerView.from_body(a) for a in (body.get("answers") or [])]
        return cls(
            answers=answers,
            provider=str(body.get("provider") or ""),
            latency_ms=float(body.get("latency_ms") or 0.0),
            notes=dict(body.get("notes") or {}),
            tenant_id=body.get("tenant_id"),
            raw=body,
        )

    def by_id(self, question_id: str) -> Optional[DecisionAnswerView]:
        for a in self.answers:
            if a.id == question_id:
                return a
        return None


class DecisionModels:
    """Call POST /api/v1/decision-models/decide."""

    def __init__(
        self,
        base_url: str,
        api_key: str,
        *,
        transport: Optional[Transport] = None,
        timeout_seconds: float = 30.0,
    ) -> None:
        if not api_key:
            raise ValueError("An AgentOps API key is required.")
        self._transport = transport or HttpxTransport(base_url, timeout_seconds=timeout_seconds)
        self._api_key = api_key

    @classmethod
    def from_env(cls, **kwargs: Any) -> "DecisionModels":
        return cls(
            os.getenv("AGENTOPS_URL", "http://127.0.0.1:8010"),
            os.getenv("AGENTOPS_API_KEY", ""),
            **kwargs,
        )

    def decide(
        self,
        state: Any,
        questions: list[dict[str, Any]],
        *,
        temperature: float = 1.0,
        escalate_below: Optional[float] = 0.55,
        provider: str = "auto",
    ) -> DecisionResult:
        body: dict[str, Any] = {
            "state": state,
            "questions": questions,
            "temperature": temperature,
            "provider": provider,
        }
        if escalate_below is not None:
            body["escalate_below"] = escalate_below
        headers = {
            "Authorization": f"Bearer {self._api_key}",
            "Content-Type": "application/json",
        }
        try:
            resp = self._transport.request(
                "POST", "/api/v1/decision-models/decide", json=body, headers=headers
            )
        except Exception as exc:  # noqa: BLE001
            raise GuardUnavailable(
                f"AgentOps is unreachable: {exc.__class__.__name__}: {exc}"
            ) from exc
        if not 200 <= resp.status_code < 300:
            detail = resp.body.get("detail") if isinstance(resp.body, dict) else resp.body
            raise GuardUnavailable(
                f"AgentOps answered HTTP {resp.status_code}: {detail}",
                status_code=resp.status_code,
                body=resp.body,
            )
        if not isinstance(resp.body, dict):
            raise GuardUnavailable(
                "AgentOps sent an unexpected response.",
                status_code=resp.status_code,
                body=resp.body,
            )
        return DecisionResult.from_body(resp.body)
