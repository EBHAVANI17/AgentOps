"""
Eval-driven loop for the AgentOps governance pipeline.

Roles (see README "Eval loop"):
- Orchestrator (dataset.py): defines a scorable dataset and pipeline configs.
- Workers (runner.py): run every example from a clean state, keeping full traces.
- Judges (judges.py): score every run with code, end-state and optional LLM-rubric checks.
- Advisor (store.py + router.py): a human reviews flagged traces, audits the judges,
  and turns real runs into new dataset examples.
"""
