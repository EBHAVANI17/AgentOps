"""Print a new Ed25519 signing key for action grants, as one env line.

    python scripts/generate_grant_key.py
    -> AGENTOPS_GRANT_SIGNING_KEY=<base64 of the private key PEM>

Put the line in your secrets (Render: Environment, not render.yaml). On rotation, move the old
key's public half (printed second) to AGENTOPS_GRANT_PREVIOUS_KEYS until its grants expire.
"""

from __future__ import annotations

import base64

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ed25519


def main() -> None:
    private = ed25519.Ed25519PrivateKey.generate()
    pem = private.private_bytes(
        serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()
    )
    public = private.public_key().public_bytes(
        serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo
    )
    print(f"AGENTOPS_GRANT_SIGNING_KEY={base64.b64encode(pem).decode()}")
    print(f"# public key, for AGENTOPS_GRANT_PREVIOUS_KEYS after a rotation: {base64.b64encode(public).decode()}")


if __name__ == "__main__":
    main()
