"""
AgentOps Platform — Append-Only Audit Write-Ahead Log (WAL) Buffer.
Architecture Version: V3.4.10 (FROZEN) | SQL Contract Revision 1.10 (FROZEN)
Master Specification: ADR-09 Cryptographic Audit WAL & S3 Micro-Anchoring

Maintains an immutable sequence-ordered WAL with cryptographic HMAC-SHA256 chaining.
Enforces sequence monotonicity and tamper detection.
"""

import hashlib
import hmac
import json
import threading
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional


@dataclass(frozen=True)
class WALEntry:
    sequence_number: int
    timestamp_iso: str
    tenant_id: str
    event_type: str
    payload: Dict[str, Any]
    prev_hmac: str
    current_hmac: str


class AuditWALBuffer:
    """
    Append-only in-memory and local disk WAL buffer with cryptographic hash chaining.
    """

    GENESIS_PREV_HMAC = "0" * 64

    def __init__(self, hmac_key: bytes | str = b"agentops-audit-wal-chain-key-v1") -> None:
        self._key = hmac_key.encode("utf-8") if isinstance(hmac_key, str) else hmac_key
        self._entries: List[WALEntry] = []
        self._current_sequence = 0
        self._last_hmac = self.GENESIS_PREV_HMAC
        self._lock = threading.Lock()

    def append(self, tenant_id: str, event_type: str, payload: Dict[str, Any]) -> WALEntry:
        """
        Append a new entry to the WAL, calculating the next HMAC chain link.
        """
        with self._lock:
            self._current_sequence += 1
            seq = self._current_sequence
            now_iso = datetime.now(timezone.utc).isoformat()
            prev_h = self._last_hmac

            # Canonical message for HMAC calculation
            msg = f"{seq}|{now_iso}|{tenant_id}|{event_type}|{json.dumps(payload, sort_keys=True)}|{prev_h}".encode("utf-8")
            cur_h = hmac.new(self._key, msg, hashlib.sha256).hexdigest()

            entry = WALEntry(
                sequence_number=seq,
                timestamp_iso=now_iso,
                tenant_id=tenant_id,
                event_type=event_type,
                payload=payload,
                prev_hmac=prev_h,
                current_hmac=cur_h,
            )
            self._entries.append(entry)
            self._last_hmac = cur_h
            return entry

    def verify_integrity(self) -> bool:
        """
        Verify complete cryptographic chain across all WAL entries.
        Returns False if any sequence gap, tampered payload, or broken link is found.
        """
        with self._lock:
            expected_prev = self.GENESIS_PREV_HMAC
            expected_seq = 1

            for entry in self._entries:
                if entry.sequence_number != expected_seq:
                    return False
                if entry.prev_hmac != expected_prev:
                    return False

                msg = f"{entry.sequence_number}|{entry.timestamp_iso}|{entry.tenant_id}|{entry.event_type}|{json.dumps(entry.payload, sort_keys=True)}|{entry.prev_hmac}".encode("utf-8")
                computed_h = hmac.new(self._key, msg, hashlib.sha256).hexdigest()
                if not hmac.compare_digest(entry.current_hmac, computed_h):
                    return False

                expected_prev = entry.current_hmac
                expected_seq += 1

            return True

    def get_entries(self) -> List[WALEntry]:
        with self._lock:
            return list(self._entries)
