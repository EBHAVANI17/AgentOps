"""Exception hierarchy for the AgentOps client SDK."""

from __future__ import annotations

from agentops_client.approvals import ApprovalGrantVerificationError
from agentops_client.client import AgentOpsClientError

__all__ = [
    "AgentOpsClientError",
    "ApprovalGrantVerificationError",
]
