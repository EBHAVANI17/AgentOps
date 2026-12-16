"""
Run an AgentOps background worker for one tenant.

Without a running worker, tasks accepted by ``POST /api/v1/tasks/dispatch``
stay QUEUED / pending_claim forever. This process:

- claims durable ``public.tasks`` rows with monotonic fencing tokens
  (``FencingTaskWorker``);
- claims ``public.approval_outbox`` rows via ``claim_approval_for_dispatch`` and
  executes them through the governed ``ToolExecutor`` (``TaskWorker``), using
  the trusted built-in tool registry;
- wakes on PostgreSQL ``LISTEN agent_dispatch`` and also polls, because the
  durable tables (not the NOTIFY) are the source of truth.

Workers are tenant-scoped (row-level security), so run one process per tenant.

Usage:
    python scripts/run_worker.py --tenant-id tenant-acme --agent-id worker-agent
    python scripts/run_worker.py --tenant-id tenant-acme --agent-id worker-agent --once

Requires AGENTOPS_DB_RUNTIME_PASSWORD (and optionally AGENTOPS_DB_RUNTIME_USER,
AGENTOPS_DB_HOST, AGENTOPS_DB_PORT, AGENTOPS_DB_NAME) in the environment or .env.
"""

from __future__ import annotations

import argparse
import asyncio
import logging
import selectors
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

DEFAULT_PERMISSIONS = "kubernetes:read,tools:execute"


def _parse_args(argv: list[str] | None) -> argparse.Namespace:
    p = argparse.ArgumentParser(description="Run an AgentOps tenant worker (fencing + governed tool execution).")
    p.add_argument("--tenant-id", required=True, help="Tenant whose queue this worker drains.")
    p.add_argument("--agent-id", required=True, help="Agent identity the worker executes tools as.")
    p.add_argument(
        "--permissions",
        default=DEFAULT_PERMISSIONS,
        help=f"Comma-separated permissions granted to the worker identity (default: {DEFAULT_PERMISSIONS}).",
    )
    p.add_argument("--worker-id", default="worker-01", help="Worker/dispatch id recorded on claims.")
    p.add_argument("--poll-seconds", type=float, default=5.0, help="Poll interval when no NOTIFY arrives.")
    p.add_argument("--lease-seconds", type=int, default=60, help="Claim lease duration.")
    p.add_argument("--tool-class", default="class_c", help="approval_outbox tool_class to claim.")
    p.add_argument("--max-items", type=int, default=1_000_000, help="Stop after processing this many items.")
    p.add_argument("--once", action="store_true", help="Drain available work once and exit.")
    p.add_argument("-v", "--verbose", action="store_true", help="Debug logging.")
    return p.parse_args(argv)


def _runtime_dsn() -> str:
    from app.db.config import build_runtime_database_url

    # psycopg (not SQLAlchemy) needs a plain libpq URL.
    url = build_runtime_database_url().set(drivername="postgresql")
    return url.render_as_string(hide_password=False)


def build_listener(args: argparse.Namespace):
    from app.db.config import create_runtime_engine
    from app.db.session import create_session_factory, validate_tenant_id
    from app.orchestration.fencing_worker import FencingTaskWorker
    from app.orchestration.listen_worker import ListeningWorker
    from app.orchestration.sandbox_runner import build_builtin_executor
    from app.orchestration.worker import TaskWorker
    from app.security.identity import AgentIdentity
    from app.security.settings import trusted_issuer

    tenant_id = validate_tenant_id(args.tenant_id)
    permissions = frozenset(p.strip() for p in args.permissions.split(",") if p.strip())
    session_factory = create_session_factory(create_runtime_engine())
    identity = AgentIdentity(
        agent_id=args.agent_id,
        tenant_id=tenant_id,
        issuer=trusted_issuer(),
        subject_type="service",
        permissions=permissions,
    )
    fencing = FencingTaskWorker(
        session_factory=session_factory,
        tenant_id=tenant_id,
        agent_id=args.agent_id,
        worker_id=args.worker_id,
        lease_seconds=args.lease_seconds,
    )
    tool_worker = TaskWorker(
        executor=build_builtin_executor(),
        session_factory=session_factory,
        identity=identity,
        dispatch_id=args.worker_id,
        lease_seconds=args.lease_seconds,
        tool_class=args.tool_class,
    )
    return ListeningWorker(
        worker=tool_worker,
        dsn=_runtime_dsn(),
        poll_seconds=args.poll_seconds,
        fencing_worker=fencing,
    )


async def _run(args: argparse.Namespace) -> int:
    from app.observability.event_relay import start_event_relay, stop_event_relay

    listener = build_listener(args)
    log = logging.getLogger("agentops.run_worker")
    # Send this worker's task events (claimed, completed, failed) to the API servers' SSE streams.
    start_event_relay(receive=False)
    try:
        if args.once:
            n = await listener.drain_async(max_items=args.max_items)
            log.info("Drained %d item(s).", n)
            return n
        log.info("Worker %s listening for tenant %s (Ctrl+C to stop).", args.worker_id, args.tenant_id)
        return await listener.run(max_items=args.max_items)
    finally:
        stop_event_relay()


def main(argv: list[str] | None = None) -> int:
    args = _parse_args(argv)
    logging.basicConfig(
        level=logging.DEBUG if args.verbose else logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    log = logging.getLogger("agentops.run_worker")
    # psycopg async needs a selector event loop (the Windows default proactor loop is unsupported).
    loop_factory = lambda: asyncio.SelectorEventLoop(selectors.SelectSelector())  # noqa: E731
    try:
        processed = asyncio.run(_run(args), loop_factory=loop_factory)
    except KeyboardInterrupt:
        log.info("Stopped by user.")
        return 0
    except RuntimeError as exc:
        # e.g. missing DB credentials from app.db.config
        log.error("Worker could not start: %s", exc)
        return 2
    except Exception as exc:  # connection refused/timeouts etc.
        log.error("Worker stopped with error: %s: %s", type(exc).__name__, exc)
        if args.verbose:
            log.exception("Details")
        return 1
    log.info("Processed %d item(s) in total.", processed)
    return 0


if __name__ == "__main__":
    sys.exit(main())
