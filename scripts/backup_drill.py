#!/usr/bin/env python3
"""Self-host Postgres backup drill (HOSTED plan step 6 leftover).

Default is dry-run: prints the commands. Pass --execute to run pg_dump via Docker.

Examples:
  python scripts/backup_drill.py
  python scripts/backup_drill.py --execute --out backups/agentops.sql
"""

from __future__ import annotations

import argparse
import shutil
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path


DEFAULT_CONTAINER = "agentops-postgres"
DEFAULT_USER = "agentops_app"
DEFAULT_DB = "agentops"


def _stamp() -> str:
    return datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")


def build_commands(
    *,
    container: str,
    user: str,
    database: str,
    out_path: Path,
) -> list[str]:
    dump = (
        f'docker exec {container} pg_dump -U {user} -d {database} '
        f'--no-owner --no-acl'
    )
    return [
        f"{dump} > {out_path.as_posix()}",
        "alembic current",
        "curl -sf http://127.0.0.1:8010/health/ready",
    ]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--container", default=DEFAULT_CONTAINER)
    parser.add_argument("--user", default=DEFAULT_USER)
    parser.add_argument("--database", default=DEFAULT_DB)
    parser.add_argument(
        "--out",
        type=Path,
        default=Path("backups") / f"agentops-{_stamp()}.sql",
        help="Destination SQL file (created on --execute)",
    )
    parser.add_argument(
        "--execute",
        action="store_true",
        help="Run pg_dump via docker exec (otherwise print the drill only)",
    )
    args = parser.parse_args(argv)

    cmds = build_commands(
        container=args.container,
        user=args.user,
        database=args.database,
        out_path=args.out,
    )
    print("Self-host backup drill")
    print("----------------------")
    for i, cmd in enumerate(cmds, 1):
        print(f"{i}. {cmd}")
    print()
    print("After restore into a scratch DB: alembic current + GET /health/ready")
    print("Keep at least one off-box copy; rotate weekly.")

    if not args.execute:
        return 0

    if shutil.which("docker") is None:
        print("docker not found on PATH", file=sys.stderr)
        return 2

    args.out.parent.mkdir(parents=True, exist_ok=True)
    dump_cmd = [
        "docker",
        "exec",
        args.container,
        "pg_dump",
        "-U",
        args.user,
        "-d",
        args.database,
        "--no-owner",
        "--no-acl",
    ]
    print(f"\nRunning: {' '.join(dump_cmd)} > {args.out}")
    try:
        proc = subprocess.run(dump_cmd, check=False, capture_output=True)
    except OSError as exc:
        print(f"failed to spawn docker: {exc}", file=sys.stderr)
        return 2
    if proc.returncode != 0:
        err = proc.stderr.decode("utf-8", errors="replace")[:500]
        print(f"pg_dump failed ({proc.returncode}): {err}", file=sys.stderr)
        return proc.returncode
    args.out.write_bytes(proc.stdout)
    size = args.out.stat().st_size
    print(f"Wrote {args.out} ({size} bytes)")
    if size < 64:
        print("warning: dump looks empty", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
