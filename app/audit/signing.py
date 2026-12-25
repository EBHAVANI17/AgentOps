"""
Server signatures for audit records: approval attestations and chain checkpoints.

Every message is domain-separated ("agentops-<purpose>-v1" + newline + RFC 8785 JSON),
so a signature made for one purpose can never be replayed as another, or as an action
grant made with the same key.

Key, in order of preference:
  AGENTOPS_GRANT_SIGNING_KEY   Ed25519, the action-grant key. Its public half (and those in
                               AGENTOPS_GRANT_PREVIOUS_KEYS, after a rotation) is published at
                               /.well-known/jwks.json, so anyone can verify ("EdDSA").
  AGENTOPS_APPROVAL_SECRET     fallback: HMAC-SHA256 ("HS256"). Only this server can verify.
With none of them, records are stored unsigned ("none") and verification says so.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import logging
import os
from typing import Any, Optional

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric import ed25519

from agentops_client.canonical import canonicalize_json_rfc8785

logger = logging.getLogger("agentops.audit.signing")

def message(purpose: str, claims: dict[str, Any]) -> bytes:
    return f"agentops-{purpose}-v1\n".encode() + canonicalize_json_rfc8785(claims)


def b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def unb64(text: str) -> bytes:
    text = (text or "").strip()
    padded = text + "=" * (-len(text) % 4)
    if "+" in text or "/" in text:
        return base64.b64decode(padded, validate=True)
    return base64.urlsafe_b64decode(padded)


def _ed25519_key() -> Optional[ed25519.Ed25519PrivateKey]:
    from app.guard.grants import signing_key

    key = signing_key()
    return key.private if key is not None else None


def _hmac_secret() -> Optional[bytes]:
    raw = os.getenv("AGENTOPS_APPROVAL_SECRET", "").strip()
    return raw.encode() if raw else None


def _public_keys() -> dict[str, ed25519.Ed25519PublicKey]:
    from app.guard import grants

    return grants.public_keys()


def _hmac_kid(secret: bytes) -> str:
    return "hs-" + hashlib.sha256(b"agentops-kid\n" + secret).hexdigest()[:12]


def sign(purpose: str, claims: dict[str, Any]) -> dict[str, str]:
    """{"alg", "kid", "sig"} over the domain-separated canonical claims."""
    msg = message(purpose, claims)
    key = _ed25519_key()
    if key is not None:
        from app.guard.grants import key_id

        return {"alg": "EdDSA", "kid": key_id(key.public_key()), "sig": b64(key.sign(msg))}
    secret = _hmac_secret()
    if secret is not None:
        return {
            "alg": "HS256",
            "kid": _hmac_kid(secret),
            "sig": b64(hmac.new(secret, msg, hashlib.sha256).digest()),
        }
    return {"alg": "none", "kid": "", "sig": ""}


def verify(purpose: str, claims: dict[str, Any], signature: Any) -> str:
    """Returns "valid", "invalid", "unsigned" or "unknown_key"."""
    if not isinstance(signature, dict):
        return "invalid"
    alg = signature.get("alg")
    if alg == "none":
        return "unsigned"
    msg = message(purpose, claims)
    try:
        sig = unb64(str(signature.get("sig") or ""))
    except (ValueError, TypeError):
        return "invalid"
    kid = str(signature.get("kid") or "")
    if alg == "EdDSA":
        pub = _public_keys().get(kid)
        if pub is None:
            return "unknown_key"
        try:
            pub.verify(sig, msg)
        except InvalidSignature:
            return "invalid"
        return "valid"
    if alg == "HS256":
        secret = _hmac_secret()
        if secret is None or _hmac_kid(secret) != kid:
            return "unknown_key"
        expected = hmac.new(secret, msg, hashlib.sha256).digest()
        return "valid" if hmac.compare_digest(expected, sig) else "invalid"
    return "invalid"


def mode() -> str:
    if _ed25519_key() is not None:
        return "EdDSA"
    if _hmac_secret() is not None:
        return "HS256"
    return "none"
