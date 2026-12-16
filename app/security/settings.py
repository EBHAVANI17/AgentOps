"""
Shared security configuration read from the environment.

Single source of truth for settings that several modules need, so that the
JWT verifier and the approval-key lookup can never disagree on defaults.
"""

from __future__ import annotations

import os

__all__ = [
    "DEFAULT_TRUSTED_ISSUER",
    "DEFAULT_AUDIENCE",
    "trusted_issuer",
    "expected_audience",
]

# Matches agentops_client.token.DEFAULT_ISSUER / DEFAULT_AUDIENCE so SDK-issued
# tokens verify against an unconfigured server.
DEFAULT_TRUSTED_ISSUER = "agentops-client"
DEFAULT_AUDIENCE = "agentops-runtime"


def trusted_issuer() -> str:
    """Issuer accepted for agent JWTs and operator approval keys."""
    value = os.getenv("AGENTOPS_TRUSTED_ISSUER", "").strip()
    return value or DEFAULT_TRUSTED_ISSUER


def expected_audience() -> str:
    """Audience required in agent JWTs."""
    value = os.getenv("AGENTOPS_AUDIENCE", "").strip()
    return value or DEFAULT_AUDIENCE
