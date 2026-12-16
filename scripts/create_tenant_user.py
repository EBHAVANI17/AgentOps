"""
Create a tenant + console operator in Postgres (hosted plan step 2).

    python scripts/create_tenant_user.py --tenant tenant-acme --username alice --role admin
    python scripts/create_tenant_user.py --tenant tenant-acme --username bob --role reviewer --name "Acme Corp"

Requires migrated DB (e2e5008+) and AGENTOPS_DB_MIGRATOR_* in .env.
The password is read without echo; only the scrypt hash is stored.
"""

from __future__ import annotations

import argparse
import getpass
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.security.operator_auth import MIN_PASSWORD_LENGTH, hash_password  # noqa: E402
from app.security.tenancy import ROLES, upsert_console_user  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--tenant", required=True, help="tenant id, e.g. tenant-acme")
    parser.add_argument("--username", required=True, help="console login name")
    parser.add_argument("--role", default="admin", choices=sorted(ROLES))
    parser.add_argument("--name", default=None, help="optional display name for the tenant")
    parser.add_argument("--password", default=None, help="password (prefer interactive prompt)")
    args = parser.parse_args()

    password = args.password
    if not password:
        password = getpass.getpass(f"Password for {args.username} (min {MIN_PASSWORD_LENGTH} characters): ")
        if password != getpass.getpass("Repeat password: "):
            print("Passwords do not match.", file=sys.stderr)
            return 1
    try:
        hashed = hash_password(password)
        op = upsert_console_user(
            args.username,
            hashed,
            tenant_id=args.tenant,
            role=args.role,
            tenant_name=args.name,
        )
    except Exception as exc:  # noqa: BLE001
        print(str(exc), file=sys.stderr)
        return 1

    print(
        f"Created/updated console user {op.username!r} "
        f"on tenant {op.tenant_id!r} with role {op.role!r}."
    )
    print("Sign in at /login — no AGENTOPS_DASHBOARD_USERS entry required for this account.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
