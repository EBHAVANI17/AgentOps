"""HTTP API for decision models."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, status

from app.decision_models.engine import decide
from app.decision_models.schema import DecisionRequest, DecisionResponse
from app.guard.api_keys import ApiKey, require_api_key

router = APIRouter(prefix="/api/v1/decision-models", tags=["Decision Models"])


@router.post(
    "/decide",
    response_model=DecisionResponse,
    summary="Run structured decision questions against a shared state",
)
def decide_endpoint(
    body: DecisionRequest, key: ApiKey = Depends(require_api_key)
) -> dict[str, Any]:
    """
    Jev-style interface: one state, many atomic questions (choice / noul / score).
    Returns typed answers with probability distributions and confidence scores.
    Low-confidence answers can be flagged via escalate_below for human/LLM handoff.
    """
    try:
        result = decide(body, tenant_id=key.tenant_id)
    except RuntimeError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc)
        ) from exc
    payload = result.model_dump()
    payload["tenant_id"] = key.tenant_id
    return payload
