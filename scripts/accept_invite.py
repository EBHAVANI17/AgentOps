"""
Accept a tenant invite and create a console user.

    python scripts/accept_invite.py --token <token> --username bob
"""

from __future__ import annotations

import argparse
import getpass
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.security.invites import accept_invite, preview_invite  # noqa: E402
from app.security.operator_auth import MIN_PASSWORD_LENGTH  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--token", required=True)
    parser.add_argument("--username", required=True)
    parser.add_argument("--password", default=None)
    args = parser.parse_args()
    try:
        preview = preview_invite(args.token)
        print(f"Invite for tenant={preview['tenant_id']} role={preview['role']}")
        password = args.password
        if not password:
            password = getpass.getpass(f"Password for {args.username} (min {MIN_PASSWORD_LENGTH}): ")
            if password != getpass.getpass("Repeat password: "):
                print("Passwords do not match.", file=sys.stderr)
                return 1
        result = accept_invite(args.token, args.username, password)
    except Exception as exc:  # noqa: BLE001
        print(str(exc), file=sys.stderr)
        return 1
    print(
        f"Accepted: user={result['username']!r} tenant={result['tenant_id']!r} "
        f"role={result['role']!r}. Sign in at /login."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
