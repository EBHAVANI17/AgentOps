"""Durable eval store (e2e5016) roundtrip + JSON fallback."""

from __future__ import annotations

from pathlib import Path

import pytest

from app.evals import durable as eval_durable
from app.evals.store import EvalStore
from app.live_ops import PipelineConfig


def test_save_snapshot_noop_when_durable_off(monkeypatch, tmp_path):
    monkeypatch.setenv("AGENTOPS_GUARD_DURABLE", "off")
    eval_durable.reset_ready_flag()
    store = EvalStore(tmp_path / "store.json")
    store.save_config(PipelineConfig(name="custom-x", description="x"))
    assert (tmp_path / "store.json").exists()
    assert eval_durable.load_snapshot() is None


def test_eval_durable_persist_roundtrip(monkeypatch, tmp_path):
    monkeypatch.setenv("AGENTOPS_GUARD_DURABLE", "auto")
    eval_durable.reset_ready_flag()
    try:
        from sqlalchemy import text

        from app.db.config import create_runtime_engine

        engine = create_runtime_engine()
        with engine.connect() as conn:
            conn.execute(text("SELECT 1 FROM public.eval_examples WHERE false"))
    except Exception as exc:  # noqa: BLE001
        pytest.skip(f"eval_examples not available: {exc}")

    # Isolate away from shared operator scope by writing through save_snapshot API
    # after forcing enabled() true (table exists).
    assert eval_durable.enabled() is True

    snap = {
        "dataset_version": 42,
        "dataset": [
            {
                "id": "durable-ex-1",
                "title": "Durable example",
                "source": "manual",
                "request": {
                    "agent_id": "a1",
                    "tenant_id": "t1",
                    "roles": ["analyst"],
                    "action": "report:generate",
                    "resource": "dataset://x",
                    "target_region": "us-east-1",
                    "payload": "hi",
                },
                "expect": {"final_state": "COMPLETED"},
            }
        ],
        "configs": [{"name": "durable-cfg", "description": "d"}],
        "experiments": [
            {
                "id": "exp-durable1",
                "number": 1,
                "passed": 1,
                "total": 1,
                "results": [],
            }
        ],
    }
    eval_durable.save_snapshot(snap)
    loaded = eval_durable.load_snapshot()
    assert loaded is not None
    assert loaded["dataset_version"] == 42
    assert any(e["id"] == "durable-ex-1" for e in loaded["dataset"])
    assert any(c["name"] == "durable-cfg" for c in loaded["configs"])
    assert any(e["id"] == "exp-durable1" for e in loaded["experiments"])

    # EvalStore prefers durable snapshot on load
    store = EvalStore(tmp_path / "unused.json")
    ids = {e.id for e in store.list_examples()}
    assert "durable-ex-1" in ids
