"""
Experiment log + Advisor state.

Thread-safe: memory + JSON file, with optional Postgres write-through when
AGENTOPS_GUARD_DURABLE is on/auto (public.eval_* via e2e5016).
Every experiment records each example's result and how it changed versus the previous
experiment (fixed / broke / same / new), not just the average.
"""

from __future__ import annotations

import json
import logging
import os
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional
from uuid import uuid4

from app.evals.dataset import EvalExample, builtin_configs, seed_examples
from app.evals.runner import run_dataset
from app.live_ops import PipelineConfig

logger = logging.getLogger("agentops.evals.store")

DEFAULT_STORE_PATH = Path(__file__).resolve().parents[2] / "data" / "evals" / "store.json"


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


class EvalStore:
    def __init__(self, path: Optional[Path] = None) -> None:
        self._lock = threading.RLock()
        self.path = Path(path) if path else Path(os.getenv("AGENTOPS_EVAL_STORE_PATH", DEFAULT_STORE_PATH))
        self._dataset: Dict[str, EvalExample] = {}
        self._dataset_version = 1
        self._configs: Dict[str, PipelineConfig] = {}
        self._experiments: List[Dict[str, Any]] = []
        self._load()

    # ------------------------------------------------------------------ persistence
    def _seed(self) -> None:
        self._dataset = {ex.id: ex for ex in seed_examples()}
        self._dataset_version = 1
        self._configs = {c.name: c for c in builtin_configs()}
        self._experiments = []

    def _apply_raw(self, raw: Dict[str, Any]) -> None:
        self._dataset = {e["id"]: EvalExample.model_validate(e) for e in raw.get("dataset", [])}
        self._dataset_version = int(raw.get("dataset_version", 1))
        self._configs = {c["name"]: PipelineConfig.model_validate(c) for c in raw.get("configs", [])}
        self._experiments = list(raw.get("experiments", []))
        for c in builtin_configs():
            self._configs.setdefault(c.name, c)

    def _snapshot(self) -> Dict[str, Any]:
        return {
            "dataset_version": self._dataset_version,
            "dataset": [e.model_dump(mode="json") for e in self._dataset.values()],
            "configs": [c.model_dump(mode="json") for c in self._configs.values()],
            "experiments": self._experiments,
        }

    def _load(self) -> None:
        with self._lock:
            try:
                from app.evals import durable as eval_durable

                db_raw = eval_durable.load_snapshot()
                if db_raw is not None and (
                    db_raw.get("dataset") or db_raw.get("configs") or db_raw.get("experiments")
                ):
                    self._apply_raw(db_raw)
                    return
            except Exception:  # noqa: BLE001
                logger.debug("durable eval load skipped", exc_info=True)

            if not self.path.exists():
                self._seed()
                return
            try:
                raw = json.loads(self.path.read_text(encoding="utf-8"))
                self._apply_raw(raw)
            except Exception:
                logger.error(
                    "Eval store at %s is unreadable; starting from the seed dataset.",
                    self.path,
                    exc_info=True,
                )
                self._seed()

    def _save(self) -> None:
        data = self._snapshot()
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps(data, indent=1), encoding="utf-8")
        os.replace(tmp, self.path)
        try:
            from app.evals import durable as eval_durable

            eval_durable.save_snapshot(data)
        except Exception:  # noqa: BLE001
            logger.debug("durable eval save skipped", exc_info=True)

    def reset(self) -> None:
        with self._lock:
            self._seed()
            self._save()

    # ------------------------------------------------------------------ dataset (Orchestrator)
    @property
    def dataset_version(self) -> int:
        return self._dataset_version

    def list_examples(self) -> List[EvalExample]:
        with self._lock:
            return list(self._dataset.values())

    def add_example(self, example: EvalExample) -> EvalExample:
        with self._lock:
            if example.id in self._dataset:
                raise ValueError(f"An example with id '{example.id}' already exists.")
            self._dataset[example.id] = example
            self._dataset_version += 1
            self._save()
            return example

    def remove_example(self, example_id: str) -> None:
        with self._lock:
            if self._dataset.pop(example_id, None) is None:
                raise KeyError(example_id)
            self._dataset_version += 1
            self._save()

    # ------------------------------------------------------------------ configs
    def list_configs(self) -> List[PipelineConfig]:
        with self._lock:
            return list(self._configs.values())

    def get_config(self, name: str) -> PipelineConfig:
        with self._lock:
            if name not in self._configs:
                raise KeyError(name)
            return self._configs[name]

    def save_config(self, config: PipelineConfig) -> PipelineConfig:
        with self._lock:
            self._configs[config.name] = config
            self._save()
            return config

    # ------------------------------------------------------------------ experiments (Workers + Judges)
    def run_experiment(self, config: PipelineConfig) -> Dict[str, Any]:
        with self._lock:
            examples = list(self._dataset.values())
            version = self._dataset_version
            previous = self._experiments[-1] if self._experiments else None
        if not examples:
            raise ValueError("The dataset is empty: add at least one example first.")

        results = run_dataset(examples, config)  # outside the lock: runs can take a moment

        prev_by_id = {r["example_id"]: r["passed"] for r in (previous or {}).get("results", [])}
        counts = {"fixed": 0, "broke": 0, "same": 0, "new": 0}
        for r in results:
            if r["example_id"] not in prev_by_id:
                r["change"] = "new"
            elif r["passed"] and not prev_by_id[r["example_id"]]:
                r["change"] = "fixed"
            elif not r["passed"] and prev_by_id[r["example_id"]]:
                r["change"] = "broke"
            else:
                r["change"] = "same"
            counts[r["change"]] += 1
            r["review"] = None

        with self._lock:
            experiment = {
                "id": f"exp-{uuid4().hex[:8]}",
                "number": len(self._experiments) + 1,
                "created_at": _now(),
                "config": config.model_dump(mode="json"),
                "dataset_version": version,
                "total": len(results),
                "passed": sum(1 for r in results if r["passed"]),
                "previous_experiment_id": previous["id"] if previous else None,
                "previous_passed": previous["passed"] if previous else None,
                "changes": counts,
                "results": results,
            }
            self._experiments.append(experiment)
            self._save()
            return experiment

    def list_experiments(self) -> List[Dict[str, Any]]:
        with self._lock:
            return [{k: v for k, v in e.items() if k != "results"} for e in self._experiments]

    def get_experiment(self, experiment_id: str) -> Dict[str, Any]:
        with self._lock:
            for e in self._experiments:
                if e["id"] == experiment_id:
                    return e
        raise KeyError(experiment_id)

    # ------------------------------------------------------------------ Advisor
    def review(
        self, experiment_id: str, example_id: str, human_verdict: str, note: str, flagged: bool, reviewer: Optional[str] = None
    ) -> Dict[str, Any]:
        with self._lock:
            exp = self.get_experiment(experiment_id)
            for r in exp["results"]:
                if r["example_id"] == example_id:
                    r["review"] = {
                        "human_verdict": human_verdict,
                        "note": note,
                        "flagged": flagged,
                        "reviewer": reviewer,
                        "agrees_with_judges": (human_verdict == "pass") == bool(r["passed"]),
                        "reviewed_at": _now(),
                    }
                    self._save()
                    return r
        raise KeyError(example_id)

    def judge_agreement(self) -> Dict[str, Any]:
        with self._lock:
            reviewed = [
                (e, r) for e in self._experiments for r in e["results"] if r.get("review")
            ]
            flagged = [
                {"experiment_id": e["id"], "example_id": r["example_id"], "note": r["review"]["note"]}
                for e, r in reviewed if r["review"].get("flagged")
            ]
            disagreements = [
                {
                    "experiment_id": e["id"],
                    "example_id": r["example_id"],
                    "judges_said": "pass" if r["passed"] else "fail",
                    "human_said": r["review"]["human_verdict"],
                    "note": r["review"]["note"],
                }
                for e, r in reviewed if not r["review"]["agrees_with_judges"]
            ]
            last = max((r["review"]["reviewed_at"] for _, r in reviewed), default=None)
        n = len(reviewed)
        return {
            "reviewed": n,
            "agreements": n - len(disagreements),
            "agreement_rate": round((n - len(disagreements)) / n, 3) if n else None,
            "disagreements": disagreements,
            "flagged": flagged,
            "last_human_check": last,
        }


_STORE: Optional[EvalStore] = None
_STORE_LOCK = threading.Lock()


def get_store() -> EvalStore:
    global _STORE
    with _STORE_LOCK:
        if _STORE is None:
            _STORE = EvalStore()
        return _STORE


def set_store(store: Optional[EvalStore]) -> None:
    """Swap the process-wide store (used by tests)."""
    global _STORE
    with _STORE_LOCK:
        _STORE = store
