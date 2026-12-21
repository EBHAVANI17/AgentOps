"""Verify an exported AgentOps audit chain without trusting the server.

Export the entries (all pages of GET /api/v1/guard/audit/entries) and, ideally, a checkpoint
you saved earlier (GET /api/v1/guard/audit/checkpoint), then:

    python scripts/verify_audit_chain.py --url https://agentops.example.com --key $AGENTOPS_KEY \\
        [--checkpoint saved-checkpoint.json]
or, fully offline:
    python scripts/verify_audit_chain.py --entries entries.json [--checkpoint saved-checkpoint.json]

Recomputes every hash and link. With a checkpoint, also confirms the chain still contains the
checkpointed entry unchanged, so entries cut from the end or a rewritten chain are caught.
Exit code 0 = intact, 1 = broken, 2 = usage error.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
import urllib.request
from pathlib import Path
from typing import Any, Optional

GENESIS = "0" * 64


def entry_hash(e: dict[str, Any]) -> str:
    text = "\n".join(
        [
            "agentops-audit-v1", e["prev_hash"], e["tenant_id"], str(e["seq"]),
            e["event_type"], e["subject"], e["recorded_at"], e["body"],
        ]
    )
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def verify(entries: list[dict[str, Any]], checkpoint: Optional[dict[str, Any]] = None) -> tuple[bool, str]:
    prev = GENESIS
    expected = 1
    by_seq: dict[int, str] = {}
    for e in sorted(entries, key=lambda x: int(x["seq"])):
        seq = int(e["seq"])
        if seq != expected:
            return False, f"entry {expected} is missing (next present is {seq})"
        if e["prev_hash"] != prev:
            return False, f"entry {seq}: previous-hash link broken"
        if entry_hash(e) != e["entry_hash"]:
            return False, f"entry {seq}: content does not match its hash (edited)"
        by_seq[seq] = e["entry_hash"]
        prev = e["entry_hash"]
        expected = seq + 1
    head = expected - 1
    if checkpoint is not None:
        cp_seq = int(checkpoint["seq"])
        if cp_seq > head:
            return False, f"checkpoint entry {cp_seq} is gone: the chain was cut back to {head}"
        if cp_seq and by_seq.get(cp_seq) != checkpoint["entry_hash"]:
            return False, f"entry {cp_seq} differs from the checkpoint (rewritten)"
    return True, f"{head} entries, head {prev}"


def fetch(url: str, key: str) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    after = 0
    while True:
        req = urllib.request.Request(
            f"{url.rstrip('/')}/api/v1/guard/audit/entries?after_seq={after}&limit=1000",
            headers={"Authorization": f"Bearer {key}"},
        )
        with urllib.request.urlopen(req, timeout=30) as resp:
            page = json.load(resp)
        out.extend(page["entries"])
        if not page.get("next_after_seq"):
            return out
        after = page["next_after_seq"]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--entries", type=Path, help="JSON file: a list of entries, or a page/merge of pages")
    parser.add_argument("--url")
    parser.add_argument("--key")
    parser.add_argument("--checkpoint", type=Path)
    args = parser.parse_args(argv)
    if args.entries:
        data = json.loads(args.entries.read_text())
        entries = data["entries"] if isinstance(data, dict) else data
    elif args.url and args.key:
        entries = fetch(args.url, args.key)
    else:
        parser.print_usage(sys.stderr)
        return 2
    checkpoint = json.loads(args.checkpoint.read_text()) if args.checkpoint else None
    ok, message = verify(entries, checkpoint)
    print(("INTACT: " if ok else "BROKEN: ") + message)
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
