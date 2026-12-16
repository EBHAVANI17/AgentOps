"""
AgentOps remote MCP gateway: one governed MCP endpoint for a whole team.

    MCP clients (Claude, Cursor, agents)  --HTTPS + sign-in-->  this gateway  -->  MCP server (HTTP)
                                                                    |
                                                                AgentOps

It speaks MCP's Streamable HTTP transport on both sides, so any MCP client that can reach
a remote server can use it, and it can front any remote MCP server. Compared with the stdio
gateway it adds:

  * Sign-in. Every request needs a bearer token: either an OAuth access token from the
    company's identity provider (Okta, Entra ID, Auth0, Keycloak...), checked against the
    provider's signing keys, issuer, audience and expiry; or a team token from
    AGENTOPS_MCP_TOKENS. Unauthenticated clients get a 401 that points them at
    /.well-known/oauth-protected-resource, so MCP clients that support OAuth can start the
    sign-in themselves.
  * Per-person governance. Each tool call is checked with AgentOps as the signed-in user
    (the token's subject), so the audit trail and the approval inbox show who asked.
  * No token passthrough. The caller's token never reaches the MCP server; the gateway uses
    its own upstream credential (AGENTOPS_MCP_UPSTREAM_AUTHORIZATION).
  * Session binding. An MCP session belongs to the user who opened it; another user who
    presents the same session id gets "session not found".
  * Origin checks against DNS-rebinding attacks from browsers.

Tool calls, tool lists and tool results are governed exactly as in the stdio gateway
(AgentOps policy and approvals, tool-poisoning scan, pinning, output scan).

    pip install "agentops-client[remote]"
    agentops-mcp-remote --name github --upstream https://mcp.example.com/mcp \\
        --public-url https://mcp-gateway.acme.internal/mcp \\
        --issuer https://acme.okta.com/oauth2/default \\
        --jwks-url https://acme.okta.com/oauth2/default/v1/keys \\
        --auth-server https://acme.okta.com/oauth2/default \\
        --approve "delete_*"

Run it behind HTTPS (a load balancer or reverse proxy) whenever it is reachable from
other machines. It listens on 127.0.0.1 unless told otherwise.
"""

from __future__ import annotations

import argparse
import contextlib
import hashlib
import hmac
import json
import os
import re
import secrets
import sys
from collections import OrderedDict
from dataclasses import dataclass
from typing import Any, AsyncIterator, Callable, Optional, Sequence
from urllib.parse import urlsplit

import anyio
import httpx

from agentops_client.guard import Guard, GuardDecision
from agentops_client.mcp_gateway import McpGovernor, _log, add_policy_arguments, governor_from_args, tool_error

try:  # optional extra: pip install "agentops-client[remote]"
    from starlette.applications import Starlette
    from starlette.requests import Request
    from starlette.responses import JSONResponse, Response, StreamingResponse
    from starlette.routing import Route
except ImportError:  # pragma: no cover - exercised only without the extra
    Starlette = None  # type: ignore[assignment,misc]

__all__ = ["JwtAuth", "Principal", "RemoteGateway", "TokenAuth", "hash_token", "main", "new_token"]

MAX_BODY = 4 * 1024 * 1024
MAX_TRACKED = 10_000
FORWARD_HEADERS = ("content-type", "accept", "mcp-session-id", "mcp-protocol-version", "last-event-id")
RETURN_HEADERS = ("mcp-session-id", "mcp-protocol-version")
_AGENT_RE = re.compile(r"[^A-Za-z0-9_.:@\-]")


class AuthError(Exception):
    def __init__(self, description: str, *, error: str = "invalid_token", status: int = 401) -> None:
        super().__init__(description)
        self.description = description
        self.error = error
        self.status = status


@dataclass(frozen=True)
class Principal:
    subject: str
    scopes: frozenset[str]
    method: str  # "oauth" or "token"

    @property
    def agent_id(self) -> str:
        agent = _AGENT_RE.sub("-", self.subject)[:100]
        return agent if agent[:1].isalnum() else ("u" + agent)[:100]


# ----------------------------------------------------------------------
# Team tokens
# ----------------------------------------------------------------------
def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def new_token() -> str:
    return "aopsmcp_" + secrets.token_urlsafe(32)


class TokenAuth:
    """Static team tokens, stored only as SHA-256 hashes: AGENTOPS_MCP_TOKENS="alice:<sha256>,ci-bot:<sha256>"."""

    def __init__(self, entries: dict[str, str]) -> None:
        self._entries = dict(entries)  # label -> sha256 hex

    @classmethod
    def from_env(cls, value: Optional[str] = None) -> "TokenAuth":
        raw = os.getenv("AGENTOPS_MCP_TOKENS", "") if value is None else value
        entries: dict[str, str] = {}
        for part in raw.split(","):
            part = part.strip()
            if not part:
                continue
            label, _, digest = part.partition(":")
            if not label or not re.fullmatch(r"[0-9a-f]{64}", digest.strip().lower()):
                raise ValueError(f"AGENTOPS_MCP_TOKENS entry '{label or part[:12]}' must be label:<sha256 hex>.")
            entries[label.strip()] = digest.strip().lower()
        return cls(entries)

    def __bool__(self) -> bool:
        return bool(self._entries)

    def authenticate(self, token: str) -> Optional[Principal]:
        digest = hash_token(token)
        match = None
        for label, expected in self._entries.items():  # compare against every entry, in constant time
            if hmac.compare_digest(digest, expected):
                match = label
        return Principal(match, frozenset(), "token") if match else None


# ----------------------------------------------------------------------
# OAuth access tokens (JWT) from the company identity provider
# ----------------------------------------------------------------------
class JwtAuth:
    """Checks signature (keys from the provider's JWKS), issuer, audience, expiry and subject."""

    ALGORITHMS = ("RS256", "RS384", "RS512", "PS256", "ES256", "ES384", "EdDSA")  # never "none" or HMAC

    def __init__(
        self,
        *,
        issuer: str,
        audience: str,
        jwks_url: Optional[str] = None,
        key_resolver: Optional[Callable[[str], Any]] = None,
        leeway: int = 30,
    ) -> None:
        import jwt  # pyjwt[crypto], a dependency of agentops-client

        if not issuer or not audience:
            raise ValueError("OAuth sign-in needs both an issuer and an audience.")
        if key_resolver is None:
            if not jwks_url:
                raise ValueError("OAuth sign-in needs --jwks-url (the identity provider's signing keys).")
            client = jwt.PyJWKClient(jwks_url, cache_keys=True, lifespan=600)
            key_resolver = lambda token: client.get_signing_key_from_jwt(token).key  # noqa: E731
        self._jwt = jwt
        self.issuer = issuer
        self.audience = audience
        self._key = key_resolver
        self.leeway = leeway

    def authenticate(self, token: str) -> Principal:
        jwt = self._jwt
        try:
            key = self._key(token)
            claims = jwt.decode(
                token,
                key,
                algorithms=list(self.ALGORITHMS),
                audience=self.audience,
                issuer=self.issuer,
                leeway=self.leeway,
                options={"require": ["exp", "iss", "aud", "sub"]},
            )
        except jwt.ExpiredSignatureError as exc:
            raise AuthError("The access token has expired.") from exc
        except jwt.InvalidAudienceError as exc:
            raise AuthError("The access token was issued for a different resource.") from exc
        except jwt.InvalidIssuerError as exc:
            raise AuthError("The access token comes from an untrusted issuer.") from exc
        except (jwt.PyJWTError, ValueError, KeyError) as exc:
            raise AuthError("The access token is not valid.") from exc
        raw_scopes = claims.get("scope", claims.get("scp", ""))
        scopes = raw_scopes.split() if isinstance(raw_scopes, str) else [str(s) for s in raw_scopes or []]
        return Principal(str(claims["sub"]), frozenset(scopes), "oauth")


# ----------------------------------------------------------------------
# The gateway
# ----------------------------------------------------------------------
def _rpc_error(msg_id: Any, code: int, message: str) -> dict[str, Any]:
    return {"jsonrpc": "2.0", "id": msg_id, "error": {"code": code, "message": message}}


class RemoteGateway:
    def __init__(
        self,
        governor: McpGovernor,
        upstream_url: str,
        *,
        public_url: str,
        token_auth: Optional[TokenAuth] = None,
        jwt_auth: Optional[JwtAuth] = None,
        authorization_servers: Sequence[str] = (),
        required_scopes: Sequence[str] = (),
        allowed_origins: Sequence[str] = (),
        upstream_headers: Optional[dict[str, str]] = None,
        http_client: Optional[httpx.AsyncClient] = None,
    ) -> None:
        if Starlette is None:
            raise RuntimeError('The remote gateway needs the "remote" extra: pip install "agentops-client[remote]"')
        if not token_auth and jwt_auth is None:
            raise ValueError("The remote gateway needs sign-in: configure OAuth (--issuer/--jwks-url) or AGENTOPS_MCP_TOKENS.")
        self.governor = governor
        self.upstream_url = upstream_url
        self.public_url = public_url.rstrip("/")
        parts = urlsplit(self.public_url)
        self.public_origin = f"{parts.scheme}://{parts.netloc}"
        self.path = parts.path or "/mcp"
        self.metadata_url = f"{self.public_origin}/.well-known/oauth-protected-resource{self.path}"
        self.token_auth = token_auth
        self.jwt_auth = jwt_auth
        self.authorization_servers = list(authorization_servers)
        self.required_scopes = list(required_scopes)
        self.allowed_origins = {o.rstrip("/") for o in allowed_origins} | {self.public_origin}
        self.upstream_headers = dict(upstream_headers or {})
        self._client = http_client
        self._own_client = http_client is None
        self.sessions: dict[str, str] = {}  # MCP session id -> subject that opened it
        # (subject, session, request id) -> (method, decision, guard) for answers that need checking
        self._pending: "OrderedDict[tuple[str, str, str], tuple[str, Optional[GuardDecision], Guard]]" = OrderedDict()
        self.app = Starlette(
            routes=[
                Route(self.path, self.handle_post, methods=["POST"]),
                Route(self.path, self.handle_get, methods=["GET"]),
                Route(self.path, self.handle_delete, methods=["DELETE"]),
                Route("/.well-known/oauth-protected-resource", self.metadata, methods=["GET"]),
                Route(f"/.well-known/oauth-protected-resource{self.path}", self.metadata, methods=["GET"]),
                Route("/healthz", self.health, methods=["GET"]),
            ],
            lifespan=self._lifespan,
        )

    # -- lifecycle ------------------------------------------------------
    @contextlib.asynccontextmanager
    async def _lifespan(self, app: Any) -> AsyncIterator[None]:
        try:
            yield
        finally:
            if self._own_client and self._client is not None:
                await self._client.aclose()
                self._client = None

    @property
    def client(self) -> httpx.AsyncClient:
        if self._client is None:
            self._client = httpx.AsyncClient(timeout=httpx.Timeout(30.0, read=None))
        return self._client

    # -- small endpoints ------------------------------------------------
    async def metadata(self, request: "Request") -> "Response":
        body: dict[str, Any] = {
            "resource": self.public_url,
            "authorization_servers": self.authorization_servers,
            "bearer_methods_supported": ["header"],
            "resource_name": f"AgentOps gateway for {self.governor.name}",
        }
        if self.required_scopes:
            body["scopes_supported"] = self.required_scopes
        return JSONResponse(body)

    async def health(self, request: "Request") -> "Response":
        return JSONResponse({"status": "ok"})

    # -- checks ---------------------------------------------------------
    def _origin_error(self, request: "Request") -> Optional["Response"]:
        origin = request.headers.get("origin")
        if origin and origin.rstrip("/") not in self.allowed_origins:
            return JSONResponse(_rpc_error(None, -32000, "Origin not allowed."), status_code=403)
        return None

    def _challenge(self, exc: AuthError, with_error: bool) -> "Response":
        params = [f'resource_metadata="{self.metadata_url}"']
        if with_error:
            params.insert(0, f'error="{exc.error}", error_description="{exc.description}"')
        if exc.error == "insufficient_scope" and self.required_scopes:
            params.insert(1, f'scope="{" ".join(self.required_scopes)}"')
        return JSONResponse(
            {"error": exc.error, "error_description": exc.description},
            status_code=exc.status,
            headers={"WWW-Authenticate": "Bearer " + ", ".join(params)},
        )

    async def _authenticate(self, request: "Request") -> tuple[Optional[Principal], Optional["Response"]]:
        header = request.headers.get("authorization", "")
        scheme, _, token = header.partition(" ")
        token = token.strip()
        if scheme.lower() != "bearer" or not token:
            return None, self._challenge(AuthError("Sign in to use this MCP server."), with_error=False)
        try:
            principal: Optional[Principal] = None
            if self.token_auth:
                principal = self.token_auth.authenticate(token)
            if principal is None and self.jwt_auth is not None and token.count(".") == 2:
                principal = await anyio.to_thread.run_sync(self.jwt_auth.authenticate, token)
            if principal is None:
                raise AuthError("The access token is not valid.")
            missing = [s for s in self.required_scopes if principal.method == "oauth" and s not in principal.scopes]
            if missing:
                raise AuthError(f"The access token lacks the scope {' '.join(missing)}.",
                                error="insufficient_scope", status=403)
        except AuthError as exc:
            return None, self._challenge(exc, with_error=True)
        return principal, None

    def _session_error(self, sid: Optional[str], principal: Principal) -> Optional["Response"]:
        if sid and self.sessions.get(sid) not in (None, principal.subject):
            return JSONResponse(_rpc_error(None, -32001, "Session not found."), status_code=404)
        return None

    async def _gate(self, request: "Request") -> tuple[Optional[Principal], Optional["Response"]]:
        error = self._origin_error(request)
        if error is not None:
            return None, error
        principal, error = await self._authenticate(request)
        if error is not None or principal is None:
            return None, error
        return principal, self._session_error(request.headers.get("mcp-session-id"), principal)

    # -- tracking answers -----------------------------------------------
    def _track(self, principal: Principal, sid: str, msg_id: Any, method: str,
               decision: Optional[GuardDecision], guard: Guard) -> None:
        key = (principal.subject, sid, json.dumps(msg_id, sort_keys=True))
        self._pending[key] = (method, decision, guard)
        while len(self._pending) > MAX_TRACKED:
            self._pending.popitem(last=False)

    def _check_message(self, principal: Principal, sid: str, message: Any) -> Any:
        if isinstance(message, list):
            return [self._check_message(principal, sid, m) for m in message]
        if not isinstance(message, dict) or "method" in message or "id" not in message:
            return message
        tracked = self._pending.pop((principal.subject, sid, json.dumps(message.get("id"), sort_keys=True)), None)
        if tracked is None:
            return message
        method, decision, guard = tracked
        return self.governor.on_response(message, method, decision, guard)

    def _render_event(self, lines: list[str], principal: Principal, sid: str) -> bytes:
        data = [line[5:][1:] if line[5:].startswith(" ") else line[5:] for line in lines if line.startswith("data:")]
        out = [line for line in lines if not line.startswith("data:")]
        if data:
            payload = "\n".join(data)
            try:
                payload = json.dumps(self._check_message(principal, sid, json.loads(payload)), separators=(",", ":"))
            except ValueError:
                pass
            out += ["data: " + part for part in payload.split("\n")]
        return ("\n".join(out) + "\n\n").encode("utf-8")

    async def _sse(self, resp: httpx.Response, principal: Principal, sid: str) -> AsyncIterator[bytes]:
        try:
            block: list[str] = []
            async for line in resp.aiter_lines():
                if line == "":
                    if block:
                        yield self._render_event(block, principal, sid)
                        block = []
                    continue
                block.append(line)
            if block:
                yield self._render_event(block, principal, sid)
        finally:
            await resp.aclose()

    # -- forwarding -----------------------------------------------------
    async def _forward(self, request: "Request", principal: Principal, method: str,
                       content: Optional[bytes] = None) -> "Response":
        sid = request.headers.get("mcp-session-id") or ""
        headers = {h: request.headers[h] for h in FORWARD_HEADERS if h in request.headers}
        headers.update(self.upstream_headers)  # the caller's own token is never forwarded
        try:
            upstream = await self.client.send(
                self.client.build_request(method, self.upstream_url, content=content, headers=headers), stream=True
            )
        except httpx.HTTPError as exc:
            _log(f"upstream unreachable: {exc!r}")
            return JSONResponse(_rpc_error(None, -32002, "The MCP server behind the gateway is unreachable."),
                                status_code=502)
        out_headers = {h: upstream.headers[h] for h in RETURN_HEADERS if h in upstream.headers}
        new_sid = upstream.headers.get("mcp-session-id")
        if new_sid:
            owner = self.sessions.setdefault(new_sid, principal.subject)
            if owner != principal.subject:
                await upstream.aclose()
                return JSONResponse(_rpc_error(None, -32001, "Session conflict."), status_code=502)
        if upstream.status_code == 404 and sid:
            self.sessions.pop(sid, None)
        ctype = upstream.headers.get("content-type", "")
        if ctype.startswith("text/event-stream"):
            out_headers["cache-control"] = "no-cache"
            return StreamingResponse(self._sse(upstream, principal, sid), status_code=upstream.status_code,
                                     media_type="text/event-stream", headers=out_headers)
        body = await upstream.aread()
        await upstream.aclose()
        if ctype.startswith("application/json") and body:
            try:
                parsed = json.loads(body)
            except ValueError:
                pass
            else:
                return JSONResponse(self._check_message(principal, sid, parsed),
                                    status_code=upstream.status_code, headers=out_headers)
        return Response(body, status_code=upstream.status_code, media_type=ctype or None, headers=out_headers)

    # -- MCP endpoint ---------------------------------------------------
    async def handle_post(self, request: "Request") -> "Response":
        principal, error = await self._gate(request)
        if error is not None or principal is None:
            return error  # type: ignore[return-value]
        raw = await request.body()
        if len(raw) > MAX_BODY:
            return JSONResponse(_rpc_error(None, -32600, "Request too large."), status_code=413)
        try:
            parsed = json.loads(raw)
        except ValueError:
            return JSONResponse(_rpc_error(None, -32700, "Parse error."), status_code=400)
        messages = parsed if isinstance(parsed, list) else [parsed]
        calls = [m for m in messages if isinstance(m, dict) and m.get("method") == "tools/call"]
        if calls and isinstance(parsed, list):
            return JSONResponse(_rpc_error(None, -32600, "Send tool calls one at a time, not in a batch."),
                                status_code=400)
        sid = request.headers.get("mcp-session-id") or ""
        guard = self.governor.guard.with_agent(principal.agent_id)
        if calls:
            call = calls[0]
            if "id" not in call:  # a notification cannot carry a result back; refuse it quietly
                return Response(status_code=202)
            decision, refusal = await anyio.to_thread.run_sync(self.governor.decide, call.get("params"), guard)
            if refusal is not None:
                return JSONResponse(tool_error(call["id"], refusal))
            self._track(principal, sid, call["id"], "tools/call", decision, guard)
        for m in messages:
            if isinstance(m, dict) and m.get("method") == "tools/list" and "id" in m:
                self._track(principal, sid, m["id"], "tools/list", None, guard)
        return await self._forward(request, principal, "POST", raw)

    async def handle_get(self, request: "Request") -> "Response":
        principal, error = await self._gate(request)
        if error is not None or principal is None:
            return error  # type: ignore[return-value]
        return await self._forward(request, principal, "GET")

    async def handle_delete(self, request: "Request") -> "Response":
        principal, error = await self._gate(request)
        if error is not None or principal is None:
            return error  # type: ignore[return-value]
        response = await self._forward(request, principal, "DELETE")
        sid = request.headers.get("mcp-session-id")
        if sid and 200 <= response.status_code < 300:
            self.sessions.pop(sid, None)
        return response


# ----------------------------------------------------------------------
# CLI: agentops-mcp-remote
# ----------------------------------------------------------------------
def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(prog="agentops-mcp-remote",
                                     description="A governed, signed-in MCP endpoint in front of a remote MCP server.")
    parser.add_argument("--new-token", metavar="LABEL",
                        help="print a new team token and its AGENTOPS_MCP_TOKENS entry, then exit")
    parser.add_argument("--upstream", help="URL of the MCP server to govern, e.g. https://mcp.example.com/mcp")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8020)
    parser.add_argument("--public-url", help="URL clients use to reach this gateway (default http://HOST:PORT/mcp)")
    parser.add_argument("--issuer", help="OAuth issuer of your identity provider")
    parser.add_argument("--audience", help="expected token audience (default: the public URL)")
    parser.add_argument("--jwks-url", help="your identity provider's signing keys (JWKS) URL")
    parser.add_argument("--auth-server", action="append", default=[],
                        help="authorization server advertised to MCP clients (repeatable)")
    parser.add_argument("--required-scope", action="append", default=[], help="OAuth scope every caller needs")
    parser.add_argument("--allow-origin", action="append", default=[], help="browser origin allowed to call (repeatable)")
    add_policy_arguments(parser)
    opts = parser.parse_args(argv)

    if opts.new_token:
        token = new_token()
        print(f"Token for {opts.new_token} (shown once; give it to that user or service):\n  {token}\n")
        print(f"Add to AGENTOPS_MCP_TOKENS (comma-separated):\n  {opts.new_token}:{hash_token(token)}")
        return 0
    if not opts.upstream:
        parser.error("--upstream is required")
    if Starlette is None:
        _log('the remote gateway needs the "remote" extra: pip install "agentops-client[remote]"')
        return 2
    public_url = opts.public_url or f"http://{opts.host}:{opts.port}/mcp"
    try:
        token_auth = TokenAuth.from_env()
        jwt_auth = None
        if opts.issuer or opts.jwks_url:
            jwt_auth = JwtAuth(issuer=opts.issuer or "", audience=opts.audience or public_url, jwks_url=opts.jwks_url)
    except ValueError as exc:
        _log(str(exc))
        return 2
    if not token_auth and jwt_auth is None:
        _log("no sign-in configured. Set up OAuth (--issuer, --jwks-url) or team tokens (AGENTOPS_MCP_TOKENS; "
             "create one with --new-token LABEL). The gateway does not run without sign-in.")
        return 2
    governor = governor_from_args(opts)
    if governor is None:
        return 2
    upstream_auth = os.getenv("AGENTOPS_MCP_UPSTREAM_AUTHORIZATION", "")
    gateway = RemoteGateway(
        governor,
        opts.upstream,
        public_url=public_url,
        token_auth=token_auth,
        jwt_auth=jwt_auth,
        authorization_servers=opts.auth_server or ([opts.issuer] if opts.issuer else []),
        required_scopes=opts.required_scope,
        allowed_origins=opts.allow_origin,
        upstream_headers={"authorization": upstream_auth} if upstream_auth else None,
    )
    if urlsplit(public_url).scheme != "https" and opts.host not in ("127.0.0.1", "localhost", "::1"):
        _log("warning: the gateway is reachable from other machines without HTTPS; put it behind a TLS proxy.")
    import uvicorn

    _log(f"governing '{opts.name}' -> {opts.upstream}; clients connect to {public_url}")
    uvicorn.run(gateway.app, host=opts.host, port=opts.port, log_level="warning")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
