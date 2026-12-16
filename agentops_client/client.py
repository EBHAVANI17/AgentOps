"""
AgentOps client SDK (``agentops-client``).

Thin, transport-agnostic client for the AgentOps gateway.

Phase 3.5 endpoints (per frozen Phase 3.1/3.5 E2E specification):
- ``GET  /health``
- ``GET  /api/v1/auth/me``
- ``POST /api/v1/tasks/dispatch``           -> HTTP 202 + task_id
- ``GET  /api/v1/tasks/{task_id}``
- ``GET  /api/v1/tasks/{task_id}/stream``   -> SSE event stream (mock in Tier-2 E2E)
- ``POST /api/v1/tasks/{task_id}/approve``

All of these routes are served by the FastAPI app (``app/router/tasks.py``): dispatch
writes a task and outbox row under row-level security, workers run it, and the stream
relays its events. The offline Tier-2 E2E suite also drives this client against an
in-memory mock gateway (``InMemoryTransport``). The SDK makes no security decisions;
all verification happens server-side.

For governing actions an agent runs itself (rather than dispatching tasks), use
``agentops_client.Guard`` with an API key instead.

The client authenticates with a freshly-issued Ed25519 JWT per request.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Protocol, runtime_checkable
from uuid import uuid4

from agentops_client.approvals import CryptographicApprovalGrant
from agentops_client.token import DEFAULT_AUDIENCE, DEFAULT_ISSUER, issue_agent_jwt

__all__ = [
    "Transport",
    "TransportResponse",
    "InMemoryTransport",
    "HttpxTransport",
    "AgentOpsClient",
    "AgentOpsClientError",
    "DispatchResult",
    "TaskStatus",
]


class AgentOpsClientError(Exception):
    """Raised when the gateway returns a non-2xx response or transport fails."""

    def __init__(self, message: str, *, status_code: int | None = None, body: Any = None) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.body = body


@dataclass(frozen=True, slots=True)
class TransportResponse:
    status_code: int
    body: Any
    headers: dict[str, str] = field(default_factory=dict)


@runtime_checkable
class Transport(Protocol):
    """Synchronous request transport."""

    def request(
        self,
        method: str,
        path: str,
        *,
        json: Any | None = None,
        headers: dict[str, str] | None = None,
    ) -> TransportResponse: ...


class InMemoryTransport:
    """
    In-memory transport for Tier-2 mock-based E2E.

    Routes requests to a ``handler(method, path, json, headers) -> TransportResponse``
    callable (e.g. a MockGateway). No network, no real HTTP.
    """

    def __init__(self, handler) -> None:
        self._handler = handler

    def request(
        self,
        method: str,
        path: str,
        *,
        json: Any | None = None,
        headers: dict[str, str] | None = None,
    ) -> TransportResponse:
        return self._handler(method.upper(), path, json, headers or {})


class HttpxTransport:
    """Real HTTP transport backed by httpx (requires a live server)."""

    def __init__(self, base_url: str, timeout_seconds: float = 30.0) -> None:
        self._base_url = base_url.rstrip("/")
        self._timeout = timeout_seconds

    def request(
        self,
        method: str,
        path: str,
        *,
        json: Any | None = None,
        headers: dict[str, str] | None = None,
    ) -> TransportResponse:
        import httpx

        response = httpx.request(
            method.upper(),
            f"{self._base_url}{path}",
            json=json,
            headers=headers,
            timeout=self._timeout,
        )
        try:
            body = response.json()
        except Exception:
            body = response.text
        return TransportResponse(
            status_code=response.status_code,
            body=body,
            headers=dict(response.headers),
        )


@dataclass(frozen=True, slots=True)
class DispatchResult:
    task_id: str
    status_code: int
    execution_id: str | None = None
    approval_id: str | None = None
    raw: Any = None


@dataclass(frozen=True, slots=True)
class TaskStatus:
    task_id: str
    status: str
    raw: Any = None


class AgentOpsClient:
    """Authenticated AgentOps gateway client."""

    def __init__(
        self,
        transport: Transport,
        *,
        private_key_pem: str | bytes,
        kid: str,
        tenant_id: str,
        agent_id: str,
        issuer: str = DEFAULT_ISSUER,
        audience: str = DEFAULT_AUDIENCE,
        token_ttl_seconds: int = 3600,
    ) -> None:
        self._transport = transport
        self._private_key_pem = private_key_pem
        self._kid = kid
        self._tenant_id = tenant_id
        self._agent_id = agent_id
        self._issuer = issuer
        self._audience = audience
        self._token_ttl_seconds = token_ttl_seconds

    # ------------------------------------------------------------------
    # Authentication
    # ------------------------------------------------------------------
    def issue_token(self, *, extra_claims: dict[str, Any] | None = None) -> str:
        """Issue a fresh Ed25519 JWT for this client identity."""
        return issue_agent_jwt(
            self._private_key_pem,
            kid=self._kid,
            tenant_id=self._tenant_id,
            agent_id=self._agent_id,
            issuer=self._issuer,
            audience=self._audience,
            expires_in_seconds=self._token_ttl_seconds,
            extra_claims=extra_claims,
        )

    def _auth_headers(self) -> dict[str, str]:
        return {"Authorization": f"Bearer {self.issue_token()}", "Content-Type": "application/json"}

    # ------------------------------------------------------------------
    # Requests
    # ------------------------------------------------------------------
    def _request(self, method: str, path: str, *, json: Any | None = None) -> Any:
        response = self._transport.request(method, path, json=json, headers=self._auth_headers())
        if not 200 <= response.status_code < 300:
            raise AgentOpsClientError(
                f"{method} {path} failed with HTTP {response.status_code}.",
                status_code=response.status_code,
                body=response.body,
            )
        return response.body

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------
    def health(self) -> Any:
        """Unauthenticated health check."""
        response = self._transport.request("GET", "/health", json=None, headers={})
        if not 200 <= response.status_code < 300:
            raise AgentOpsClientError("Health check failed.", status_code=response.status_code, body=response.body)
        return response.body

    def whoami(self) -> Any:
        """GET /api/v1/auth/me — verified agent profile."""
        return self._request("GET", "/api/v1/auth/me")

    def dispatch_task(
        self,
        prompt: str,
        *,
        agent_id: str | None = None,
        parameters: dict[str, Any] | None = None,
        idempotency_key: str | None = None,
    ) -> DispatchResult:
        """POST /api/v1/tasks/dispatch — returns HTTP 202 + task_id."""
        body = {
            "prompt": prompt,
            "agent_id": agent_id or self._agent_id,
            "parameters": parameters or {},
        }
        # merge extra header
        response = self._transport.request(
            "POST",
            "/api/v1/tasks/dispatch",
            json={**body, **({"idempotency_key": idempotency_key} if idempotency_key else {})},
            headers={**self._auth_headers(), **({"Idempotency-Key": idempotency_key} if idempotency_key else {})},
        )
        if not 200 <= response.status_code < 300:
            raise AgentOpsClientError(
                f"dispatch_task failed with HTTP {response.status_code}.",
                status_code=response.status_code,
                body=response.body,
            )
        payload = response.body if isinstance(response.body, dict) else {}
        task_id = payload.get("task_id") or payload.get("taskId")
        if not task_id:
            raise AgentOpsClientError("dispatch response missing task_id.", status_code=response.status_code, body=response.body)
        return DispatchResult(
            task_id=str(task_id),
            status_code=response.status_code,
            execution_id=payload.get("execution_id"),
            approval_id=payload.get("approval_id"),
            raw=response.body,
        )

    def get_task(self, task_id: str) -> TaskStatus:
        """GET /api/v1/tasks/{task_id}."""
        payload = self._request("GET", f"/api/v1/tasks/{task_id}")
        status = payload.get("status") if isinstance(payload, dict) else None
        return TaskStatus(task_id=task_id, status=str(status), raw=payload)

    def stream_events(self, task_id: str) -> list[dict[str, Any]]:
        """GET /api/v1/tasks/{task_id}/stream — collect emitted events."""
        payload = self._request("GET", f"/api/v1/tasks/{task_id}/stream")
        if isinstance(payload, dict) and "events" in payload:
            return list(payload["events"])
        if isinstance(payload, list):
            return list(payload)
        return []

    def approve(self, task_id: str, grant: CryptographicApprovalGrant) -> Any:
        """POST /api/v1/tasks/{task_id}/approve with a signed CryptographicApprovalGrant."""
        return self._request("POST", f"/api/v1/tasks/{task_id}/approve", json=grant.to_dict())

    # ------------------------------------------------------------------
    # Convenience
    # ------------------------------------------------------------------
    @staticmethod
    def new_idempotency_key() -> str:
        return str(uuid4())
