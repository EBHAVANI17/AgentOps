"""Reviewer signing keys: make one, and sign an approval with it.

Make a key (once per reviewer; keep the private file on the reviewer's machine):
    python scripts/reviewer_sign.py keygen --out alice.pem --reviewer alice
    -> writes alice.pem and prints the public key, e.g.  "alice": "MCowBQYDK2VwAyEA..."
    Add that pair to AGENTOPS_REVIEWER_KEYS on the server: {"alice": "<public key>", ...}

Sign an approval:
    1. GET /api/v1/live/approvals/<id>/signing-payload   (signed in as alice)
       -> {"signing_text_b64": "...", ...}
    2. python scripts/reviewer_sign.py sign --key alice.pem --payload-b64 <signing_text_b64>
       -> prints the signature
    3. POST /api/v1/live/approvals/<id>/sign {"signature": "<signature>"}

The private key never leaves the reviewer's machine, so the server cannot forge an approval
from a reviewer who has a key.
"""

from __future__ import annotations

import argparse
import base64
import os
import sys
from pathlib import Path

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ed25519


def keygen(out: Path, reviewer: str) -> int:
    if out.exists():
        print(f"{out} already exists; not overwriting it.", file=sys.stderr)
        return 1
    private = ed25519.Ed25519PrivateKey.generate()
    pem = private.private_bytes(
        serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()
    )
    fd = os.open(out, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "wb") as fh:
        fh.write(pem)
    raw = private.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)
    print(f"Private key written to {out} (keep it secret).")
    print("Add this entry to AGENTOPS_REVIEWER_KEYS on the server:")
    print(f'  "{reviewer}": "{base64.b64encode(raw).decode()}"')
    return 0


def sign(key_path: Path, payload_b64: str) -> int:
    private = serialization.load_pem_private_key(key_path.read_bytes(), password=None)
    if not isinstance(private, ed25519.Ed25519PrivateKey):
        print("Not an Ed25519 private key.", file=sys.stderr)
        return 1
    text = base64.b64decode(payload_b64.strip(), validate=True)
    if not text.startswith(b"agentops-approval-v1\n"):
        print("That is not an AgentOps approval signing payload; refusing to sign it.", file=sys.stderr)
        return 1
    print(base64.urlsafe_b64encode(private.sign(text)).rstrip(b"=").decode())
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="cmd", required=True)
    kg = sub.add_parser("keygen", help="make a reviewer key pair")
    kg.add_argument("--out", type=Path, required=True)
    kg.add_argument("--reviewer", required=True)
    sg = sub.add_parser("sign", help="sign an approval's signing payload")
    sg.add_argument("--key", type=Path, required=True)
    sg.add_argument("--payload-b64", required=True)
    args = parser.parse_args(argv)
    if args.cmd == "keygen":
        return keygen(args.out, args.reviewer)
    return sign(args.key, args.payload_b64)


if __name__ == "__main__":
    raise SystemExit(main())
