"""
agentops-client — AgentOps Client SDK (Phase 3.5).

Standalone client package for the AgentOps runtime platform:
- Ed25519 key generation / PEM loading
- EdDSA JWT issuance (compatible with app.security.jwt.JwtVerifier)
- RFC 8785 canonicalization + parameter digests
- CryptographicApprovalGrant signing & verification
- Authenticated gateway client (transport-agnostic; httpx + in-memory)
- Guard: ask AgentOps before an agent acts (@guard.protect, guard.action, authorize)
- integrations: govern LangChain, CrewAI and OpenAI Agents SDK tools (guard_tool)
- mcp_gateway: governance proxy in front of any stdio MCP server

See tests/e2e for the 23-step mock-based end-to-end demonstration suite.
"""

from __future__ import annotations

from agentops_client.approvals import (
    GRANT_SCHEMA_VERSION,
    ApprovalGrantPayload,
    ApprovalGrantVerificationError,
    CryptographicApprovalGrant,
    compute_tool_arguments_digest,
    sign_approval_grant,
    verify_approval_grant,
)
from agentops_client.canonical import canonicalize_json, compute_params_hash, sha256_hex
from agentops_client.client import (
    AgentOpsClient,
    AgentOpsClientError,
    DispatchResult,
    HttpxTransport,
    InMemoryTransport,
    TaskStatus,
    Transport,
    TransportResponse,
)
from agentops_client.decision_models import DecisionAnswerView, DecisionModels, DecisionResult
from agentops_client.grants import (
    GrantAlreadyUsed,
    GrantVerificationError,
    GrantVerifier,
    VerifiedGrant,
    grant_args_digest,
    verify_grant,
)
from agentops_client.guard import (
    ActionBlocked,
    ApprovalTimeout,
    Guard,
    GuardDecision,
    GuardError,
    GuardUnavailable,
    current_grant,
)
from agentops_client.keys import (
    Ed25519KeyPair,
    generate_ed25519_keypair,
    load_private_key_pem,
    load_public_key_pem,
    public_key_pem_from_private_pem,
    public_key_to_pem,
    private_key_to_pem,
)
from agentops_client.token import ALGORITHM, DEFAULT_AUDIENCE, DEFAULT_ISSUER, issue_agent_jwt

__version__ = "0.3.0"

__all__ = [
    "__version__",
    # action grants
    "current_grant",
    "GrantAlreadyUsed",
    "GrantVerificationError",
    "GrantVerifier",
    "VerifiedGrant",
    "grant_args_digest",
    "verify_grant",
    # keys
    "Ed25519KeyPair",
    "generate_ed25519_keypair",
    "load_private_key_pem",
    "load_public_key_pem",
    "public_key_pem_from_private_pem",
    "public_key_to_pem",
    "private_key_to_pem",
    # token
    "ALGORITHM",
    "DEFAULT_ISSUER",
    "DEFAULT_AUDIENCE",
    "issue_agent_jwt",
    # canonical
    "canonicalize_json",
    "compute_params_hash",
    "sha256_hex",
    # approvals
    "GRANT_SCHEMA_VERSION",
    "ApprovalGrantPayload",
    "ApprovalGrantVerificationError",
    "CryptographicApprovalGrant",
    "compute_tool_arguments_digest",
    "sign_approval_grant",
    "verify_approval_grant",
    # client
    "AgentOpsClient",
    "AgentOpsClientError",
    "DispatchResult",
    "TaskStatus",
    "Transport",
    "TransportResponse",
    "InMemoryTransport",
    "HttpxTransport",
    # guard
    "Guard",
    "GuardDecision",
    "GuardError",
    "GuardUnavailable",
    "ActionBlocked",
    "ApprovalTimeout",
    # decision models
    "DecisionModels",
    "DecisionResult",
    "DecisionAnswerView",
]
