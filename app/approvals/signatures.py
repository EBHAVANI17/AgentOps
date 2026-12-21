"""
Approval signatures: what a reviewer's "approve" is bound to, and proof of who gave it.

Before, a signature was the fixed text "sig-verified-rsa-pss" that proved nothing. Now each
approval records a signed statement covering exactly what was approved:

    claims = {v, approval_id, tenant_id, tool_name, tool_version, risk_tier,
              args_digest, nonce, approver_id}

Two layers:
1. Server attestation (always). The server signs claims + channel + time + the reviewer's
   own signature, if any, with AGENTOPS_GRANT_SIGNING_KEY (Ed25519; verifiable by anyone
   from /.well-known/jwks.json), else HMAC with AGENTOPS_APPROVAL_SECRET. It proves this
   server accepted that signed-in reviewer's approval of these exact arguments.
2. Reviewer keys (optional, per reviewer). AGENTOPS_REVIEWER_KEYS maps reviewer ids to
   Ed25519 public keys. A reviewer with a key must send their own signature over
   "agentops-approval-v1\\n" + RFC 8785(claims) (GET .../signing-payload gives the exact
   text; scripts/reviewer_sign.py signs it). Then even the server can't forge their approval.
   AGENTOPS_REVIEWER_KEYS_REQUIRED=true refuses approvals from reviewers without a key
   (which includes Slack buttons: chat apps can't hold the reviewer's private key).

The record is stored as compact JSON in the approval's signatures map and copied into the
tamper-evident audit chain (app/audit/chain.py), which re-verifies it.
"""

from __future__ import annotations

import base64
import json
import logging
import os
from datetime import datetime, timezone
from typing import Any, Optional

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ed25519

from app.audit import signing

logger = logging.getLogger("agentops.approvals.signatures")

PURPOSE = "approval"
ATTESTATION = "approval-attestation"


class SignatureError(Exception):
    def __init__(self, status_code: int, detail: str) -> None:
        super().__init__(detail)
        self.status_code = status_code
        self.detail = detail


def claims_for(req: Any, approver_id: str) -> dict[str, Any]:
    """`req` is a QuorumApprovalRequest (or anything with the same fields)."""
    return {
        "v": 1,
        "approval_id": str(req.approval_id),
        "tenant_id": str(req.tenant_id),
        "tool_name": str(req.tool_name),
        "tool_version": str(req.tool_version),
        "risk_tier": str(req.risk_tier),
        "args_digest": str(req.args_digest),
        "nonce": str(req.nonce),
        "approver_id": approver_id.strip().casefold(),
    }


def signing_text(claims: dict[str, Any]) -> str:
    return signing.message(PURPOSE, claims).decode("utf-8")


# ----------------------------------------------------------------------
# Reviewer keys
# ----------------------------------------------------------------------
def _load_public(value: str) -> ed25519.Ed25519PublicKey:
    text = value.strip().replace("\\n", "\n")
    if "-----BEGIN" in text:
        key = serialization.load_pem_public_key(text.encode())
    else:
        raw = signing.unb64(text)
        if len(raw) == 32:
            return ed25519.Ed25519PublicKey.from_public_bytes(raw)
        key = serialization.load_pem_public_key(raw)
    if not isinstance(key, ed25519.Ed25519PublicKey):
        raise ValueError("not an Ed25519 public key")
    return key


def reviewer_keys() -> dict[str, ed25519.Ed25519PublicKey]:
    raw = os.getenv("AGENTOPS_REVIEWER_KEYS", "").strip()
    if not raw:
        return {}
    try:
        mapping = json.loads(raw)
    except ValueError:
        logger.error("AGENTOPS_REVIEWER_KEYS is not a JSON object; no reviewer keys loaded")
        return {}
    keys: dict[str, ed25519.Ed25519PublicKey] = {}
    for name, value in (mapping.items() if isinstance(mapping, dict) else []):
        try:
            keys[str(name).strip().casefold()] = _load_public(str(value))
        except (ValueError, TypeError):
            logger.error("AGENTOPS_REVIEWER_KEYS: the key for %r cannot be read; ignored", name)
    return keys


def keys_required() -> bool:
    return os.getenv("AGENTOPS_REVIEWER_KEYS_REQUIRED", "").strip().lower() in {"1", "true", "yes", "on"}


def reviewer_key_id(public: ed25519.Ed25519PublicKey) -> str:
    from app.guard.grants import key_id

    return key_id(public)


def _decode_sig(value: str) -> bytes:
    try:
        sig = signing.unb64(value)
    except (ValueError, TypeError) as exc:
        raise SignatureError(400, "signature must be base64 of a 64-byte Ed25519 signature") from exc
    if len(sig) != 64:
        raise SignatureError(400, "signature must be base64 of a 64-byte Ed25519 signature")
    return sig


# ----------------------------------------------------------------------
# Sign / verify
# ----------------------------------------------------------------------
def attest(req: Any, approver_id: str, channel: str, reviewer_signature: Optional[str] = None) -> tuple[dict[str, Any], str]:
    """Check the reviewer's own signature (when they have a key) and return
    (claims, record_json). Raises SignatureError."""
    claims = claims_for(req, approver_id)
    public = reviewer_keys().get(claims["approver_id"])
    reviewer_sig: Optional[str] = None
    reviewer_kid: Optional[str] = None
    if public is not None:
        if not reviewer_signature:
            raise SignatureError(
                400,
                f"Reviewer '{claims['approver_id']}' has a registered key: sign the approval's "
                "signing payload and send it as 'signature'.",
            )
        try:
            public.verify(_decode_sig(reviewer_signature), signing.message(PURPOSE, claims))
        except InvalidSignature as exc:
            raise SignatureError(403, "The reviewer signature does not match this approval.") from exc
        reviewer_sig = signing.b64(signing.unb64(reviewer_signature))
        reviewer_kid = reviewer_key_id(public)
    elif keys_required():
        raise SignatureError(
            403,
            f"Reviewer '{claims['approver_id']}' has no registered signing key "
            "(AGENTOPS_REVIEWER_KEYS_REQUIRED is on).",
        )
    attestation = {
        "claims": claims,
        "channel": channel,
        "signed_at": datetime.now(timezone.utc).isoformat(),
        "reviewer_sig": reviewer_sig,
        "reviewer_kid": reviewer_kid,
    }
    record = {
        "v": 1,
        "channel": channel,
        "signed_at": attestation["signed_at"],
        "reviewer_sig": reviewer_sig,
        "reviewer_kid": reviewer_kid,
        "server": signing.sign(ATTESTATION, attestation),
    }
    return claims, json.dumps(record, separators=(",", ":"), sort_keys=True)


def verify_record(claims: dict[str, Any], record: Any) -> dict[str, str]:
    """{"server": valid|invalid|unsigned|unknown_key, "reviewer": valid|invalid|none|unknown_key}."""
    if isinstance(record, str):
        try:
            record = json.loads(record)
        except ValueError:
            return {"server": "invalid", "reviewer": "invalid"}
    if not isinstance(record, dict):
        return {"server": "invalid", "reviewer": "invalid"}
    attestation = {
        "claims": claims,
        "channel": record.get("channel"),
        "signed_at": record.get("signed_at"),
        "reviewer_sig": record.get("reviewer_sig"),
        "reviewer_kid": record.get("reviewer_kid"),
    }
    server = signing.verify(ATTESTATION, attestation, record.get("server"))
    reviewer = "none"
    if record.get("reviewer_sig"):
        public = reviewer_keys().get(str(claims.get("approver_id")))
        if public is None or reviewer_key_id(public) != record.get("reviewer_kid"):
            reviewer = "unknown_key"
        else:
            try:
                public.verify(signing.unb64(str(record["reviewer_sig"])), signing.message(PURPOSE, claims))
                reviewer = "valid"
            except (InvalidSignature, ValueError):
                reviewer = "invalid"
    return {"server": server, "reviewer": reviewer}


def public_key_b64(public: ed25519.Ed25519PublicKey) -> str:
    raw = public.public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)
    return base64.b64encode(raw).decode()
