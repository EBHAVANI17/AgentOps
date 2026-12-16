"""
List and resolve dispatch items that a worker parked instead of retrying.

A worker parks an item when a non-idempotent tool may already have run (crash or
failure mid-run: "reconciliation-required"), or after too many failed attempts
("dead-letter"). Check the downstream system, then record what happened:

    python scripts/resolve_parked_tasks.py --tenant-id tenant-acme list
    python scripts/resolve_parked_tasks.py --tenant-id tenant-acme resolve <outbox_id> done   --by alice --note "restart seen in k8s"
    python scripts/resolve_parked_tasks.py --tenant-id tenant-acme resolve <outbox_id> retry  --by alice
    python scripts/resolve_parked_tasks.py --tenant-id tenant-acme resolve <outbox_id> failed --by alice

Uses the runtime database role (AGENTOPS_DB_RUNTIME_PASSWORD etc. from the environment or .env).
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--tenant-id", required=True)
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("list", help="show parked items")
    r = sub.add_parser("resolve", help="record a decision for one parked item")
    r.add_argument("outbox_id")
    r.add_argument("resolution", choices=["done", "retry", "failed"])
    r.add_argument("--by", required=True, help="who checked the downstream system")
    r.add_argument("--note", default="")
    args = p.parse_args(argv)

    from app.db.config import create_runtime_engine
    from app.db.session import create_session_factory, tenant_session
    from app.orchestration.dispatch import list_parked, resolve_parked

    factory = create_session_factory(create_runtime_engine())
    with tenant_session(args.tenant_id, session_factory=factory) as session:
        if args.cmd == "list":
            items = list_parked(session, args.tenant_id)
            if not items:
                print("Nothing parked.")
            for it in items:
                print(f"{it['outbox_id']}  task={it['task_id']}  tool={it['tool_name']}  {it['parked_as']}  "
                      f"attempts={it['attempts']}  since={it['since']:%Y-%m-%d %H:%M}  reason={it['reason']}")
            return 0
        try:
            resolve_parked(session, args.tenant_id, args.outbox_id, args.resolution, resolved_by=args.by, note=args.note)
        except KeyError as exc:
            print(str(exc), file=sys.stderr)
            return 1
    print(f"Resolved {args.outbox_id} as {args.resolution}.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
