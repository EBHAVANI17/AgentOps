"""
AgentOps Platform — SPIFFE Workload Identity Engine.
Architecture Version: V3.4.10 (FROZEN) | SQL Contract Revision 1.10 (FROZEN)
Master Specification: ADR-06 Zero-Trust Workload Identity

Validates and mints SPIFFE IDs for agents and microservices:
Format: spiffe://agentops.internal/ns/{tenant_id}/sa/{agent_id}
"""

import re
from dataclasses import dataclass
from typing import Optional


SPIFFE_ID_PATTERN = re.compile(
    r"^spiffe://(?P<trust_domain>[a-zA-Z0-9_\-\.]+)/ns/(?P<tenant_id>[a-zA-Z0-9_\-]+)/sa/(?P<agent_id>[a-zA-Z0-9_\-]+)$"
)


@dataclass(frozen=True)
class SpiffeId:
    trust_domain: str
    tenant_id: str
    agent_id: str
    raw_uri: str


class SpiffeIdentityEngine:
    """
    SPIFFE Workload Identity Parser, Minting, and Validation Engine.
    """

    def __init__(self, expected_trust_domain: str = "agentops.internal") -> None:
        self._expected_trust_domain = expected_trust_domain

    def parse_spiffe_id(self, uri: str) -> SpiffeId:
        """
        Parse and validate a SPIFFE ID URI.
        Raises ValueError if URI is malformed or trust domain is invalid.
        """
        match = SPIFFE_ID_PATTERN.match(uri)
        if not match:
            raise ValueError(f"Invalid SPIFFE ID URI format: '{uri}'")

        trust_domain = match.group("trust_domain")
        tenant_id = match.group("tenant_id")
        agent_id = match.group("agent_id")

        if trust_domain != self._expected_trust_domain:
            raise ValueError(
                f"SPIFFE trust domain mismatch: expected '{self._expected_trust_domain}', got '{trust_domain}'"
            )

        return SpiffeId(
            trust_domain=trust_domain,
            tenant_id=tenant_id,
            agent_id=agent_id,
            raw_uri=uri,
        )

    def mint_spiffe_id(self, tenant_id: str, agent_id: str) -> str:
        """
        Mint a canonical SPIFFE ID URI for an agent in a tenant.
        """
        cleaned_tenant = tenant_id.strip()
        cleaned_agent = agent_id.strip()
        if not cleaned_tenant or not cleaned_agent:
            raise ValueError("tenant_id and agent_id must be non-empty strings.")
        return f"spiffe://{self._expected_trust_domain}/ns/{cleaned_tenant}/sa/{cleaned_agent}"
