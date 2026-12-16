"""
Slice B — sandboxed external worker (parent).

Claims durable `public.approval_outbox`, then executes the tool in a REAL
separate child OS process (`python -m app.orchestration.sandbox_runner`),
then (and only then) commits outbox + task + checkpoint + audit. The child
gets no DB credentials / no keys. `subprocess` (no shell), `timeout` -> kill.

HONESTY NOTE: `no_db_in_child`, no external sandbox runtime (gVisor/
Firecracker/nsjail), partial Windows containment; real process boundary +
containment pre-flight + profile + timeout + minimal env. Frozen unchanged.
"""

from __future__ import annotations

import json
import logging
import os
import subprocess
import sys
from typing import Any

import sqlalchemy as sa

from app.agents.runtime import OSContainmentSupervisor, compute_params_hash
from app.db.repository import AuditRepository
from app.db.session import set_tenant_context, tenant_session
from app.observability.events import EVENT_BUS
from app.orchestration.worker import _checkpoint
from app.sandboxes.profiles import WorkloadTrustProfileManager
from app.tools.audit import AuditEvent, AuditEventType

logger = logging.getLogger("agentops.sandbox_worker")

CLAIM_SQL = sa.text("SELECT * FROM public.claim_approval_for_dispatch(:dispatch_id, :lease_seconds, :tool_class)")

# Child error types reported after the tool handler started (or the child was killed mid-run).
_MAY_HAVE_RUN = frozenset({
    "ToolExecutionFailed", "ToolOutputValidationError", "AuditPersistenceFailureAfterExecution",
    "SandboxTimeout", "SandboxBadOutput",
})


def _builtin_contract(tool_name, tool_version):
    if not tool_name:
        return None
    from app.orchestration.sandbox_runner import build_builtin_executor

    return build_builtin_executor().contract_for(tool_name, tool_version)


# minimal env passed to child (no secrets, no DB)
_MINIMAL_ENV_KEYS = ("PATH", "SYSTEMROOT", "PYTHONPATH", "LANG", "LC_ALL", "TZ")


class SandboxedSubprocessWorker:
    def __init__(
        self,
        *,
        session_factory,
        identity,
        dispatch_id: str = "sandbox-01",
        lease_seconds: int = 60,
        tool_class: str = "class_c",
        timeout_seconds: float = 30.0,
        project_root: str | None = None,
    ) -> None:
        self._session_factory = session_factory
        self._identity = identity
        self._dispatch_id = dispatch_id
        self._lease_seconds = lease_seconds
        self._tool_class = tool_class
        self._timeout = timeout_seconds
        self._project_root = project_root or os.getcwd()

    def process_one(self) -> dict[str, Any] | None:
        """Claim one item and run its tool in a child process, with the same fenced,
        crash-safe steps as TaskWorker (app/orchestration/dispatch.py)."""
        from dataclasses import replace

        from app.orchestration import dispatch

        with tenant_session(self._identity.tenant_id, session_factory=self._session_factory) as session:
            row = session.execute(CLAIM_SQL, {"dispatch_id": self._dispatch_id, "lease_seconds": self._lease_seconds, "tool_class": self._tool_class}).mappings().one_or_none()
        if row is None:
            return None
        row = dict(row)
        tenant_id = row["tenant_id"]
        task_id = row["task_id"]
        execution_id = row["execution_id"]
        outbox_id = row["outbox_id"]
        tool_name = row.get("tool_name")
        tool_version = row.get("tool_version") or "1.0.0"
        approval_id = str(row["approval_id"]) if row.get("approval_id") else None
        summary = {"task_id": task_id, "execution_id": execution_id, "outbox_id": str(outbox_id)}

        # pending args (approval_outbox OR latest checkpoint) + post-approval invariance
        snapshot = row.get("payload_snapshot") or {}
        args = (snapshot.get("pending_tool_call") or snapshot.get("parameters") or {}) if isinstance(snapshot, dict) else {}
        if not args:
            args = self._pending_from_checkpoint(tenant_id, task_id)
        ref = replace(dispatch.ClaimRef.from_row(row, self._dispatch_id), args=args if isinstance(args, dict) else {})
        contract = _builtin_contract(tool_name, tool_version)
        rerun_safe = contract is None or contract.idempotent

        def fail(error_type: str, message: str, *, may_have_run: bool) -> None:
            with tenant_session(tenant_id, session_factory=self._session_factory) as session:
                if may_have_run and not rerun_safe:
                    parked = dispatch.park_for_reconciliation(
                        session, ref, agent_id=self._identity.agent_id, tool_name=tool_name, tool_version=tool_version,
                        reason=f"sandboxed tool failed after it started ({error_type})",
                    )
                    outcome = "reconciliation_required" if parked else "lease_lost"
                else:
                    outcome = dispatch.release_after_failure(session, ref, error_type)
            EVENT_BUS.publish(task_id, "execution_failed", {"outcome": outcome, "error_type": error_type, "sandboxed": True})
            raise dispatch.DispatchItemFailed(f"{error_type}: {message}", outcome=outcome, task_id=task_id)

        digest = row.get("tool_arguments_digest")
        if digest and compute_params_hash(ref.args) != digest:
            fail("args_digest_mismatch", "POST_APPROVAL_INVARIANCE: recomputed args digest != approval digest.", may_have_run=False)

        EVENT_BUS.publish(task_id, "worker_claimed", {"worker_id": self._dispatch_id, "sandboxed": True})

        with tenant_session(tenant_id, session_factory=self._session_factory) as session:
            set_tenant_context(session, tenant_id)
            unfinished = dispatch.unfinished_previous_attempt(session, ref)
        if unfinished and not rerun_safe:
            with tenant_session(tenant_id, session_factory=self._session_factory) as session:
                parked = dispatch.park_for_reconciliation(
                    session, ref, agent_id=self._identity.agent_id, tool_name=tool_name, tool_version=tool_version,
                    reason="previous attempt started a non-idempotent tool and did not finish",
                )
            status_ = "reconciliation_required" if parked else "lease_lost"
            EVENT_BUS.publish(task_id, status_, {"execution_id": execution_id, "sandboxed": True})
            return {**summary, "status": status_, "output": None}

        # REAL containment pre-flight + sandbox profile (parent)
        containment_supported, containment_desc = OSContainmentSupervisor.validate_host_containment()
        sandbox_cfg = WorkloadTrustProfileManager.evaluate_profile(requested_gpu=False, is_user_code=True)

        # optional app-level approval hand-off (fields only; Ed25519 verified upstream)
        approval_payload = self._approval_payload(tenant_id, approval_id, row, execution_id)

        try:
            with tenant_session(tenant_id, session_factory=self._session_factory) as session:
                dispatch.begin_execution(session, ref, tool_name)
        except dispatch.LeaseLostError as exc:
            logger.warning("%s", exc)
            EVENT_BUS.publish(task_id, "lease_lost", {"worker_id": self._dispatch_id, "sandboxed": True})
            return {**summary, "status": "lease_lost", "output": None}

        child_request = {
            "tool_name": tool_name,
            "tool_version": tool_version,
            "execution_id": execution_id,
            "correlation_id": task_id,
            "arguments": ref.args,
            "identity": {
                "agent_id": self._identity.agent_id, "tenant_id": tenant_id, "issuer": self._identity.issuer,
                "subject_type": self._identity.subject_type, "permissions": sorted(self._identity.permissions),
            },
            "approval": approval_payload,
        }

        result = self._run_child_sandboxed(child_request)

        if not result.get("ok"):
            error_type = str(result.get("error_type", "sandbox_error"))
            fail(error_type, str(result.get("error")), may_have_run=error_type in _MAY_HAVE_RUN)

        output = result.get("output")

        try:
            with tenant_session(tenant_id, session_factory=self._session_factory) as session:
                dispatch.complete_execution(
                    session, ref, tool_name=tool_name, tool_version=tool_version, agent_id=self._identity.agent_id, output=output,
                    extra_checkpoint={"sandboxed": True},
                    audit_metadata=(("sandbox", sandbox_cfg.profile.value), ("containment", bool(containment_supported))),
                )
        except dispatch.LeaseLostError as exc:
            logger.error("%s", exc)
            EVENT_BUS.publish(task_id, "lease_lost", {"worker_id": self._dispatch_id, "sandboxed": True})
            return {**summary, "status": "lease_lost", "output": output}

        EVENT_BUS.publish(task_id, "execution_completed", {"status": "COMPLETED", "sandboxed": True})
        return {**summary, "status": "dispatched_complete", "output": output, "sandbox_profile": sandbox_cfg.profile.value, "containment_supported": containment_supported}

    def _run_child_sandboxed(self, child_request: dict) -> dict:
        """Spawn real child OS process; timeout->kill; minimal env; no shell; no DB/keys."""
        env = {k: v for k, v in os.environ.items() if k in _MINIMAL_ENV_KEYS}
        env["PYTHONPATH"] = self._project_root + os.pathsep + env.get("PYTHONPATH", "")
        payload = json.dumps(child_request).encode("utf-8")
        proc = subprocess.Popen(
            [sys.executable, "-m", "app.orchestration.sandbox_runner"],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            cwd=self._project_root, env=env, shell=False,
        )
        try:
            out, err = proc.communicate(payload, timeout=self._timeout)
        except subprocess.TimeoutExpired:
            proc.kill()
            try:
                proc.communicate(timeout=5)
            except Exception:
                pass
            return {"ok": False, "error_type": "SandboxTimeout", "error": f"child killed after {self._timeout}s"}
        try:
            return json.loads(out.decode("utf-8") or "{}")
        except Exception:
            return {"ok": False, "error_type": "SandboxBadOutput", "error": (err or out).decode("utf-8", "replace")[:500]}

    def _approval_payload(self, tenant_id, approval_id, row, execution_id):
        # pick up app-level grant handed off by production /approve
        if not approval_id:
            return None
        try:
            from app.security.approval_store import APPROVAL_GRANT_STORE, PersistentApprovalGrantStore

            g = APPROVAL_GRANT_STORE.get(approval_id)  # in-memory (single-process)
            if g is None:
                # durable read (multi-worker safe)
                g = PersistentApprovalGrantStore(self._session_factory).get(tenant_id, approval_id)  # consumed at completion
            if g is not None:
                return {
                    "approval_id": g.approval_id, "tenant_id": g.tenant_id, "agent_id": g.agent_id, "tool_name": g.tool_name,
                    "tool_version": g.tool_version, "execution_id": g.execution_id, "approved_by": g.approved_by,
                    "expires_at": g.expires_at.isoformat(),
                }
        except Exception:
            logger.warning("Approval grant lookup failed (approval_id=%s); continuing without grant.", approval_id, exc_info=True)
        return None

    def _pending_from_checkpoint(self, tenant_id, task_id) -> dict:
        try:
            with tenant_session(tenant_id, session_factory=self._session_factory) as session:
                cp = session.execute(sa.text("SELECT snapshot_state FROM public.task_checkpoints WHERE task_id=:t ORDER BY checkpoint_sequence DESC LIMIT 1"), {"t": task_id}).scalar_one_or_none()
            if isinstance(cp, dict):
                call = cp.get("pending_tool_call")
                if isinstance(call, dict):
                    return call
        except Exception:
            logger.warning("Checkpoint read failed (task_id=%s); no pending tool call recovered.", task_id, exc_info=True)
        return {}

    def drain(self, max_items: int = 100) -> int:
        """Process up to `max_items`; a failed item is logged and skipped. Returns items handled."""
        from app.orchestration.dispatch import drain_items

        return drain_items(self.process_one, max_items, logger)
