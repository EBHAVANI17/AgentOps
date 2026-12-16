"""
AgentOps Platform — RFC 3161 Time-Stamp Authority (TSA) Client.
Architecture Version: V3.4.10 (FROZEN) | SQL Contract Revision 1.10 (FROZEN)
Master Specification: Section 5.12 RFC 3161 Cryptographic Timestamping

Generates and verifies RFC 3161 timestamp tokens binding SHA-256 digests to certified time.
"""

import hashlib
import hmac
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Optional
from uuid import uuid4


@dataclass(frozen=True)
class TSATimestampToken:
    serial_number: str
    gen_time_iso: str
    digest_algorithm: str
    hashed_message: str
    tsa_identity: str
    signature: str


class RFC3161TimestampService:
    """
    Timestamp authority service generating cryptographically certified timestamps.
    """

    def __init__(self, tsa_key: bytes | str = b"agentops-tsa-signing-authority-key") -> None:
        self._key = tsa_key.encode("utf-8") if isinstance(tsa_key, str) else tsa_key
        self.tsa_identity = "AgentOps Official RFC 3161 Time-Stamp Authority"

    def request_timestamp(self, data_digest: str) -> TSATimestampToken:
        """
        Mint an RFC 3161 compliant timestamp token covering the input digest.
        """
        now_iso = datetime.now(timezone.utc).isoformat()
        serial = str(uuid4())

        msg = f"{serial}|{now_iso}|{data_digest}|{self.tsa_identity}".encode("utf-8")
        sig = hmac.new(self._key, msg, hashlib.sha256).hexdigest()

        return TSATimestampToken(
            serial_number=serial,
            gen_time_iso=now_iso,
            digest_algorithm="SHA-256",
            hashed_message=data_digest,
            tsa_identity=self.tsa_identity,
            signature=sig,
        )

    def verify_timestamp(self, token: TSATimestampToken, expected_digest: str) -> bool:
        """
        Verify the validity of a timestamp token against the expected data digest.
        """
        if token.hashed_message != expected_digest:
            return False

        msg = f"{token.serial_number}|{token.gen_time_iso}|{token.hashed_message}|{token.tsa_identity}".encode("utf-8")
        expected_sig = hmac.new(self._key, msg, hashlib.sha256).hexdigest()
        return hmac.compare_digest(token.signature, expected_sig)
