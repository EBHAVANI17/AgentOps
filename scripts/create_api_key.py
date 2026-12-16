"""
Create an API key for an agent that uses the AgentOps guard API.

    python scripts/create_api_key.py --label billing-bot --tenant tenant-acme
    python scripts/create_api_key.py --label ops-bot --tenant tenant-acme --roles agent,admin

Prints two things:
  1. the key itself: give it to the agent (AGENTOPS_API_KEY). It is shown once only.
  2. the AGENTOPS_API_KEYS entry: add it to the server's environment (comma-separate
     several). The entry holds only a hash of the key.

This script never reads or writes .env.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.guard.api_keys import DEFAULT_ROLES, config_entry, generate_key, valid_name  # noqa: E402


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--label", required=True, help="Name for this key, e.g. the agent or team (letters, digits, - _ .)")
    parser.add_argument("--tenant", required=True, help="Tenant the key acts for, e.g. tenant-acme")
    parser.add_argument(
        "--roles",
        default=",".join(DEFAULT_ROLES),
        help="Comma-separated roles the policy engine sees (default: agent). 'admin' unlocks critical:* actions.",
    )
    parser.add_argument(
        "--persist",
        action="store_true",
        help="Store the key hash in Postgres (e2e5009+); no AGENTOPS_API_KEYS entry needed.",
    )
    args = parser.parse_args(argv)

    roles = tuple(r.strip() for r in args.roles.split(",") if r.strip())
    bad = [v for v in (args.label, args.tenant, *roles) if not valid_name(v)]
    if bad or not roles:
        print(f"Invalid name(s): {bad or 'no roles'}. Use letters, digits, '-', '_' or '.'.", file=sys.stderr)
        return 2

    if args.persist:
        from app.guard.api_keys import create_db_key
        from app.security.tenancy import ensure_tenant

        try:
            ensure_tenant(args.tenant)
            key, meta = create_db_key(tenant_id=args.tenant, label=args.label, roles=roles, created_by="cli")
        except Exception as exc:  # noqa: BLE001
            print(str(exc), file=sys.stderr)
            return 1
        print("API key (give this to the agent as AGENTOPS_API_KEY; it is not shown again):")
        print(f"  {key}")
        print()
        print(f"Stored in Postgres for tenant {meta.tenant_id!r} label {meta.label!r} (source=db).")
        return 0

    key = generate_key()
    print("API key (give this to the agent as AGENTOPS_API_KEY; it is not shown again):")
    print(f"  {key}")
    print()
    print("Server entry (add to AGENTOPS_API_KEYS, comma-separated):")
    print(f"  {config_entry(args.label, args.tenant, key, roles)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
