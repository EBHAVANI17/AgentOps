"""
Ed25519 key management helpers for the AgentOps client SDK.

AgentOps accepts only asymmetric JWT algorithms (EdDSA / ES256); symmetric
"HS*" and "none" are forbidden. This module creates and loads Ed25519 keys
and serializes them as PKCS#8 / SubjectPublicKeyInfo PEM.
"""

from __future__ import annotations

from dataclasses import dataclass

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ed25519

__all__ = [
    "Ed25519KeyPair",
    "generate_ed25519_keypair",
    "load_private_key_pem",
    "load_public_key_pem",
    "private_key_to_pem",
    "public_key_to_pem",
    "public_key_pem_from_private_pem",
]


@dataclass(frozen=True, slots=True)
class Ed25519KeyPair:
    """PEM-encoded Ed25519 key material."""

    private_key_pem: str
    public_key_pem: str


def generate_ed25519_keypair() -> Ed25519KeyPair:
    """Generate a fresh Ed25519 keypair and return PEM-encoded material."""
    private_key = ed25519.Ed25519PrivateKey.generate()
    return Ed25519KeyPair(
        private_key_pem=private_key_to_pem(private_key),
        public_key_pem=public_key_to_pem(private_key.public_key()),
    )


def private_key_to_pem(private_key: ed25519.Ed25519PrivateKey) -> str:
    pem = private_key.private_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PrivateFormat.PKCS8,
        encryption_algorithm=serialization.NoEncryption(),
    )
    return pem.decode("utf-8")


def public_key_to_pem(public_key: ed25519.Ed25519PublicKey) -> str:
    pem = public_key.public_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PublicFormat.SubjectPublicKeyInfo,
    )
    return pem.decode("utf-8")


def load_private_key_pem(pem: str | bytes) -> ed25519.Ed25519PrivateKey:
    """Load an Ed25519 private key from PEM."""
    data = pem.encode("utf-8") if isinstance(pem, str) else pem
    key = serialization.load_pem_private_key(data, password=None)
    if not isinstance(key, ed25519.Ed25519PrivateKey):
        raise ValueError(f"Unsupported private key type: {type(key).__name__}. Only Ed25519 is supported.")
    return key


def load_public_key_pem(pem: str | bytes) -> ed25519.Ed25519PublicKey:
    """Load an Ed25519 public key from PEM."""
    data = pem.encode("utf-8") if isinstance(pem, str) else pem
    key = serialization.load_pem_public_key(data)
    if not isinstance(key, ed25519.Ed25519PublicKey):
        raise ValueError(f"Unsupported public key type: {type(key).__name__}. Only Ed25519 is supported.")
    return key


def public_key_pem_from_private_pem(private_key_pem: str | bytes) -> str:
    """Derive the PEM public key from a PEM private key."""
    return public_key_to_pem(load_private_key_pem(private_key_pem).public_key())
