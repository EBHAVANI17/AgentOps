"""
Eval loop HTTP API (/api/v1/evals). Same exposure rules as the live dashboard:
operator login required (app/security/operator_auth.py), disabled entirely when AGENTOPS_ENABLE_LIVE_DASHBOARD=false.
"""

from __future__ import annotations

from typing import Any, Dict, List, Literal, Optional

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel, Field, ValidationError

from app.evals.dataset import EvalExample, EvalExpectation
from app.evals.judges import llm_judge_enabled
from app.evals.store import get_store
from app.security.operator_auth import current_operator
from app.live_ops import LiveRunRequest, PipelineConfig, _require_live_dashboard_enabled, get_run_request

router = APIRouter(
    prefix="/api/v1/evals",
    tags=["Eval Loop"],
    dependencies=[Depends(_require_live_dashboard_enabled)],
)


class ExperimentRequest(BaseModel):
    config_name: Optional[str] = Field(default=None, description="Run a saved config by name...")
    config: Optional[PipelineConfig] = Field(default=None, description="...or an inline config (saved under its name).")


class ReviewRequest(BaseModel):
    human_verdict: Literal["pass", "fail"]
    note: str = Field(default="", max_length=1000)
    flagged: bool = False


class FromRunRequest(BaseModel):
    run_id: str = Field(min_length=1, max_length=64)
    example_id: str
    title: str
    expect: EvalExpectation


def _not_found(what: str) -> HTTPException:
    return HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"{what} not found.")


# ---------------------------------------------------------------- Orchestrator: dataset + configs
@router.get("/dataset", summary="List the eval dataset")
def list_dataset() -> Dict[str, Any]:
    store = get_store()
    return {"version": store.dataset_version, "examples": [e.model_dump(mode="json") for e in store.list_examples()]}


@router.post("/dataset", status_code=status.HTTP_201_CREATED, summary="Add an example")
def add_example(example: EvalExample) -> Dict[str, Any]:
    try:
        added = get_store().add_example(example.model_copy(update={"source": example.source or "manual"}))
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
    return added.model_dump(mode="json")


@router.delete("/dataset/{example_id}", status_code=status.HTTP_204_NO_CONTENT, summary="Remove an example")
def remove_example(example_id: str) -> None:
    try:
        get_store().remove_example(example_id)
    except KeyError as exc:
        raise _not_found("Example") from exc


@router.post("/dataset/reset", summary="Reset dataset, configs and experiment log to the seed state")
def reset_dataset() -> Dict[str, Any]:
    get_store().reset()
    return list_dataset()


@router.post("/dataset/from-run", status_code=status.HTTP_201_CREATED, summary="Turn a dashboard run into an example")
def add_example_from_run(body: FromRunRequest) -> Dict[str, Any]:
    raw = get_run_request(body.run_id)
    if raw is None:
        raise _not_found("Run (it may have aged out of the dashboard history)")
    try:
        example = EvalExample(
            id=body.example_id, title=body.title, request=LiveRunRequest(**raw), expect=body.expect, source="production-run"
        )
    except ValidationError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=exc.errors()[0]["msg"]) from exc
    return add_example(example)


@router.get("/configs", summary="List pipeline configs")
def list_configs() -> Dict[str, Any]:
    return {"configs": [c.model_dump(mode="json") for c in get_store().list_configs()]}


@router.post("/configs", status_code=status.HTTP_201_CREATED, summary="Save a pipeline config")
def save_config(config: PipelineConfig) -> Dict[str, Any]:
    return get_store().save_config(config).model_dump(mode="json")


# ---------------------------------------------------------------- Workers + Judges: experiments
@router.post("/experiments", status_code=status.HTTP_201_CREATED, summary="Run every example under a config and judge it")
def run_experiment(body: ExperimentRequest) -> Dict[str, Any]:
    store = get_store()
    if body.config is not None:
        config = store.save_config(body.config)
    elif body.config_name:
        try:
            config = store.get_config(body.config_name)
        except KeyError as exc:
            raise _not_found(f"Config '{body.config_name}'") from exc
    else:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Give config_name or config.")
    try:
        return store.run_experiment(config)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc


@router.get("/experiments", summary="Experiment log (summaries)")
def list_experiments() -> Dict[str, Any]:
    from app.llm import judge

    st = judge.status()
    return {
        "experiments": get_store().list_experiments(),
        "llm_judge_enabled": llm_judge_enabled(),
        "llm_judge": {"provider": st["provider"], "model": st["model"], "switched_on": st["switched_on"], "missing": st["missing"]},
    }


@router.get("/experiments/{experiment_id}", summary="One experiment with per-example results and traces")
def get_experiment(experiment_id: str) -> Dict[str, Any]:
    try:
        return get_store().get_experiment(experiment_id)
    except KeyError as exc:
        raise _not_found("Experiment") from exc


# ---------------------------------------------------------------- Advisor
@router.post("/experiments/{experiment_id}/reviews/{example_id}", summary="Human review of one judged run")
def review_result(experiment_id: str, example_id: str, body: ReviewRequest, request: Request) -> Dict[str, Any]:
    try:
        result = get_store().review(
            experiment_id, example_id, body.human_verdict, body.note, body.flagged, reviewer=current_operator(request)
        )
    except KeyError as exc:
        raise _not_found("Experiment or example") from exc
    return {"example_id": example_id, "review": result["review"], "passed": result["passed"]}


@router.get("/judge-agreement", summary="How often humans agree with the judges")
def judge_agreement() -> Dict[str, Any]:
    return get_store().judge_agreement()
