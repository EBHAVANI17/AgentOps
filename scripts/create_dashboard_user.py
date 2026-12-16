"""
Create an operator account entry for the AgentOps consoles.

    python scripts/create_dashboard_user.py alice
    python scripts/create_dashboard_user.py --session-secret

Prints a line to add to AGENTOPS_DASHBOARD_USERS in your .env (entries are
comma-separated). The password is read without echo and only its scrypt hash
is printed. This script never reads or writes .env itself.
"""

from __future__ import annotations

import argparse
import getpass
import re
import secrets
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.security.operator_auth import MIN_PASSWORD_LENGTH, hash_password  # noqa: E402

_NAME = re.compile(r"^[a-z0-9][a-z0-9._-]{1,63}$")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("username", nargs="?", help="lower-case letters, digits, '.', '_' or '-'")
    parser.add_argument("--session-secret", action="store_true", help="print a new AGENTOPS_DASHBOARD_SESSION_SECRET")
    args = parser.parse_args()

    if args.session_secret:
        print(f"AGENTOPS_DASHBOARD_SESSION_SECRET={secrets.token_urlsafe(48)}")
        if not args.username:
            return 0
    if not args.username:
        parser.error("give a username, or --session-secret")

    username = args.username.strip().casefold()
    if not _NAME.match(username):
        parser.error("username must be 2-64 characters: lower-case letters, digits, '.', '_' or '-'")

    password = getpass.getpass(f"Password for {username} (min {MIN_PASSWORD_LENGTH} characters): ")
    if password != getpass.getpass("Repeat password: "):
        print("Passwords do not match.", file=sys.stderr)
        return 1
    try:
        entry = f"{username}:{hash_password(password)}"
    except ValueError as exc:
        print(str(exc), file=sys.stderr)
        return 1

    print("\nAdd this entry to AGENTOPS_DASHBOARD_USERS in .env (comma-separate several users):\n")
    print(entry)
    print("\nExample with one user:\nAGENTOPS_DASHBOARD_USERS=" + entry)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
