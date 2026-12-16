"""Run a decision-model request: shared state, independent questions, confidence."""

from __future__ import annotations

import time
from typing import Any, Optional

from app.decision_models.providers import resolve_provider
from app.decision_models.schema import DecisionRequest, DecisionResponse


def decide(
    req: DecisionRequest, *, tenant_id: Optional[str] = None
) -> DecisionResponse:
    provider = resolve_provider(req.provider)
    started = time.perf_counter()
    answers = provider.answer_all(req.state, list(req.questions), temperature=req.temperature)
    if req.escalate_below is not None:
        thr = float(req.escalate_below)
        for a in answers:
            a.escalate = a.confidence < thr
    latency_ms = (time.perf_counter() - started) * 1000.0
    notes: dict[str, Any] = {
        "question_count": len(answers),
        "escalated": sum(1 for a in answers if a.escalate),
    }
    run_id = None
    if tenant_id:
        try:
            from app.decision_models.store import record_run

            run_id = record_run(
                tenant_id,
                provider=provider.name,
                latency_ms=latency_ms,
                state=req.state,
                questions=[q.model_dump() for q in req.questions],
                answers=[a.model_dump() for a in answers],
                notes=notes,
            )
        except Exception:  # noqa: BLE001
            pass
    if run_id:
        notes["run_id"] = run_id
    return DecisionResponse(
        answers=answers,
        provider=provider.name,
        latency_ms=round(latency_ms, 2),
        notes=notes,
    )


def decide_dict(
    state,
    questions: list[dict],
    *,
    temperature: float = 1.0,
    escalate_below: Optional[float] = None,
    provider: Optional[str] = "auto",
    tenant_id: Optional[str] = None,
) -> DecisionResponse:
    req = DecisionRequest(
        state=state,
        questions=questions,  # type: ignore[arg-type]
        temperature=temperature,
        escalate_below=escalate_below,
        provider=provider,  # type: ignore[arg-type]
    )
    return decide(req, tenant_id=tenant_id)
