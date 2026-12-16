"""
Workers: run every dataset example through the real pipeline, one clean runtime per example,
and keep the full trace for every run (including the ones that pass).
"""

from __future__ import annotations

from typing import Any, Dict, List

from app.evals.dataset import EvalExample
from app.evals.judges import run_judges
from app.live_ops import PipelineConfig, PipelineRuntime, run_pipeline


def run_example(example: EvalExample, config: PipelineConfig) -> Dict[str, Any]:
    runtime = PipelineRuntime.fresh(config)  # new quota buckets, approvals, pending store; no dashboard history
    try:
        resp = run_pipeline(example.request, runtime)
        trace = resp.model_dump(mode="json")
        error = None
    except Exception as exc:  # a crash is a failed run, not a crashed experiment
        trace = {"final_state": "ERROR", "final_output": {"status": "WORKER_ERROR"}, "steps": [], "audit_events": []}
        error = f"{type(exc).__name__}: {exc}"

    passed, judge_results = run_judges(example.expect, trace)
    return {
        "example_id": example.id,
        "title": example.title,
        "passed": passed,
        "judges": [j.model_dump() for j in judge_results],
        "final_state": trace.get("final_state"),
        "output_status": (trace.get("final_output") or {}).get("status"),
        "error": error,
        "trace": trace,
    }


def run_dataset(examples: List[EvalExample], config: PipelineConfig) -> List[Dict[str, Any]]:
    return [run_example(ex, config) for ex in examples]
