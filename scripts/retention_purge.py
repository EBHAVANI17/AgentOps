#!/usr/bin/env python3
"""Remove decisions, grants, finished runs and run history older than the retention period.

The API servers already do this hourly when AGENTOPS_RETENTION_DAYS is set; this script is for
a one-off run or a cron job. Needs the migrator database settings (as for `alembic upgrade`).

Examples:
  python scripts/retention_purge.py --dry-run            # count only, uses AGENTOPS_RETENTION_DAYS
  python scripts/retention_purge.py --days 365
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


def main(argv: list[str] | None = None) -> int:
    from app import retention

    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--days", type=int, help="defaults to AGENTOPS_RETENTION_DAYS")
    parser.add_argument("--dry-run", action="store_true", help="count what would be removed")
    args = parser.parse_args(argv)
    days = args.days or retention.retention_days()
    if not days:
        print("Set --days or AGENTOPS_RETENTION_DAYS (30 to 3650).", file=sys.stderr)
        return 2
    try:
        result = retention.purge(days, dry_run=args.dry_run)
    except ValueError as exc:
        print(str(exc), file=sys.stderr)
        return 2
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
