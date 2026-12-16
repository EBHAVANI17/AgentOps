"""
AgentOps Platform — Downstream Fencing Token Protocol Handler (Profile 1).
Architecture Version: V3.4.10 (FROZEN) | SQL Contract Revision 1.10 (FROZEN)
Master Specification: DAY5-CC-07 Downstream Fencing Token Verification Protocol (ADR-10)

Implements the 5-step atomic downstream fencing protocol:
1. Monotonic check: token < current_token -> 412 Precondition Failed (STALE_FENCING_TOKEN)
2. Replay check: token == current_token and hash matches -> 200 OK (CACHED_REPLAY)
3. Conflict check: token == current_token and hash differs -> 409 Conflict (PAYLOAD_COLLISION)
4. Monotonic advance: token > current_token -> advance token, execute, record result
"""

import hashlib
import json
from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any, Callable, Dict, Optional, Tuple


class FencingProtocolStatus(StrEnum):
    EXECUTED = "EXECUTED"
    CACHED_REPLAY = "CACHED_REPLAY"
    STALE_TOKEN = "STALE_TOKEN"
    PAYLOAD_CONFLICT = "PAYLOAD_CONFLICT"


class StaleFencingTokenError(Exception):
    """Raised when worker presents a stale fencing token (HTTP 412)."""
    pass


class PayloadCollisionError(Exception):
    """Raised when worker presents same token with different payload (HTTP 409)."""
    pass


@dataclass
class FencingLeaseRecord:
    target_resource_id: str
    current_token: int = 0
    last_payload_hash: Optional[str] = None
    cached_result: Optional[Any] = None


class DownstreamFencingProtocolHandler:
    """
    Downstream service fencing token evaluator enforcing the 5-step atomic protocol.
    """

    def __init__(self) -> None:
        self._records: Dict[str, FencingLeaseRecord] = {}

    def _hash_payload(self, payload: Dict[str, Any]) -> str:
        canonical = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
        return hashlib.sha256(canonical).hexdigest()

    def evaluate_and_execute(
        self,
        target_resource_id: str,
        incoming_token: int,
        payload: Dict[str, Any],
        executor: Callable[[Dict[str, Any]], Any],
    ) -> Tuple[FencingProtocolStatus, Any]:
        """
        Evaluate incoming token and payload against target resource.
        """
        if target_resource_id not in self._records:
            self._records[target_resource_id] = FencingLeaseRecord(target_resource_id=target_resource_id)

        rec = self._records[target_resource_id]
        payload_hash = self._hash_payload(payload)

        # Step 1: Reject Stale Token (< current_token) -> 412 Precondition Failed
        if incoming_token < rec.current_token:
            raise StaleFencingTokenError(
                f"STALE_FENCING_TOKEN: Incoming token {incoming_token} < active token {rec.current_token} (HTTP 412)."
            )

        # Step 2: Identical Replay (== current_token with matching payload) -> 200 Cached Replay
        if incoming_token == rec.current_token and rec.last_payload_hash == payload_hash:
            return FencingProtocolStatus.CACHED_REPLAY, rec.cached_result

        # Step 3: Payload Collision (== current_token with different payload) -> 409 Conflict
        if incoming_token == rec.current_token and rec.last_payload_hash != payload_hash:
            raise PayloadCollisionError(
                f"PAYLOAD_COLLISION: Token {incoming_token} already consumed with different arguments (HTTP 409)."
            )

        # Step 4 & 5: Monotonic Advance (> current_token) -> Execute and record
        result = executor(payload)
        rec.current_token = incoming_token
        rec.last_payload_hash = payload_hash
        rec.cached_result = result

        return FencingProtocolStatus.EXECUTED, result
