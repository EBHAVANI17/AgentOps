"""
AgentOps Platform — Multi-Model Domestic Sovereignty Router.
Architecture Version: V3.4.10 (FROZEN) | SQL Contract Revision 1.10 (FROZEN)
Master Specification: ADR-05 Domestic Sovereignty & Provider Failover

Enforces tenant data residency zones (e.g. EU, US, IN) during LLM provider routing.
Permits failover ONLY among providers within the exact same residency zone.
Fails closed (503 Service Unavailable) if no compliant provider is available.
"""

from dataclasses import dataclass
from typing import Dict, List, Optional


class SovereigntyViolationError(Exception):
    """Raised when routing violates tenant data residency boundaries."""
    pass


class NoCompliantProviderError(Exception):
    """Raised when all compliant providers in the residency zone are down."""
    pass


@dataclass
class ModelProviderEndpoint:
    provider_id: str
    model_id: str
    residency_region: str
    is_healthy: bool = True
    priority: int = 1


class MultiModelRouter:
    """
    Domestic sovereignty router with region-confined failover.
    """

    def __init__(self) -> None:
        self._endpoints: List[ModelProviderEndpoint] = []

    def register_endpoint(self, endpoint: ModelProviderEndpoint) -> None:
        self._endpoints.append(endpoint)

    def route_request(
        self,
        tenant_residency_region: str,
        requested_model_tier: str = "general",
    ) -> ModelProviderEndpoint:
        """
        Route request to the highest-priority healthy provider within the tenant's residency zone.
        Fails closed if no domestic provider is healthy.
        """
        candidates = [
            ep for ep in self._endpoints
            if ep.residency_region == tenant_residency_region and ep.is_healthy
        ]

        if not candidates:
            # Check if there are candidate endpoints at all in the region
            region_endpoints = [
                ep for ep in self._endpoints if ep.residency_region == tenant_residency_region
            ]
            if not region_endpoints:
                raise SovereigntyViolationError(
                    f"No provider endpoints registered in tenant residency zone '{tenant_residency_region}'."
                )
            raise NoCompliantProviderError(
                f"All providers in residency zone '{tenant_residency_region}' are unhealthy. Failover across borders forbidden."
            )

        # Sort by priority (ascending: 1 is primary, 2 is fallback)
        candidates.sort(key=lambda ep: ep.priority)
        return candidates[0]
