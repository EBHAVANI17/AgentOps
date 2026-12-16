"""
Create a tenant invite token (needs migrated DB e2e5013+).

    python scripts/create_invite.py --tenant tenant-local --role reviewer
    python scripts/create_invite.py --tenant tenant-acme --role admin --email alice@example.com

Prints the one-time token. Recipients accept with:

    python scripts/accept_invite.py --token <token> --username bob
  or POST /api/v1/console/invites/accept
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.security.invites import create_invite  # noqa: E402
from app.security.tenancy import ROLES  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--tenant", required=True)
    parser.add_argument("--role", default="reviewer", choices=sorted(ROLES))
    parser.add_argument("--email", default=None)
    parser.add_argument("--ttl-hours", type=int, default=72)
    parser.add_argument("--created-by", default="cli")
    args = parser.parse_args()
    try:
        inv = create_invite(
            args.tenant,
            role=args.role,
            email=args.email,
            created_by=args.created_by,
            ttl_hours=args.ttl_hours,
        )
    except Exception as exc:  # noqa: BLE001
        print(str(exc), file=sys.stderr)
        return 1
    print(f"invite_id={inv.invite_id}")
    print(f"tenant_id={inv.tenant_id}")
    print(f"role={inv.role}")
    print(f"expires_at={inv.expires_at.isoformat()}")
    print(f"token={inv.token}")
    print("Store the token now; it is not recoverable.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
