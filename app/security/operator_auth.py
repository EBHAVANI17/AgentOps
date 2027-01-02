"""
Operator login for the browser consoles (/, /evals, /architecture and their
/api/v1/live/* and /api/v1/evals/* APIs).

Agents authenticate with signed JWTs (app/security/dependencies.py). People who
run the consoles sign in with a username and password and get a short-lived
signed session cookie.

Accounts come from:
  - AGENTOPS_DASHBOARD_USERS (env; optional AGENTOPS_DASHBOARD_USER_TENANTS map), or
  - public.console_users + tenant_memberships (migration e2e5008).

DB operators always get a tenant_id + role on the session so console APIs can
scope activity to that tenant. Env users without a tenant map keep the legacy
all-tenant view (self-host single-operator demos).

Environment:
  AGENTOPS_DASHBOARD_AUTH            "on" (default) or "off" (local demos only).
  AGENTOPS_DASHBOARD_USERS           "alice:scrypt$...,bob:scrypt$..."; create entries
                                     with scripts/create_dashboard_user.py.
  AGENTOPS_DASHBOARD_USER_TENANTS    optional "alice:tenant-acme,bob:tenant-b".
  AGENTOPS_DASHBOARD_SESSION_SECRET  32+ characters. If unset, a random secret is used
                                     and every restart signs everyone out.
  AGENTOPS_DASHBOARD_SESSION_HOURS   Session lifetime, default 8.
  AGENTOPS_DASHBOARD_COOKIE_SECURE   "true" behind HTTPS so the cookie is never sent over HTTP.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import logging
import math
import os
import secrets
import threading
import time
from dataclasses import dataclass
from typing import Dict, List, Optional, Tuple
from urllib.parse import urlsplit

from fastapi import HTTPException, Request, status

logger = logging.getLogger("agentops.security.operator_auth")

SESSION_COOKIE = "agentops_session"
_SCRYPT_N, _SCRYPT_R, _SCRYPT_P, _SCRYPT_LEN = 2**14, 8, 1, 32
MIN_PASSWORD_LENGTH = 12
MAX_FAILURES = 5
LOCKOUT_SECONDS = 15 * 60

_TRUE = {"1", "true", "yes", "on"}
_FALSE = {"0", "false", "no", "off"}


@dataclass(frozen=True)
class OperatorSession:
    """Signed-in console operator. tenant_id None = legacy unscoped env user."""

    username: str
    tenant_id: Optional[str] = None
    role: Optional[str] = None
    source: str = "env"  # env | db


# ----------------------------------------------------------------- configuration
def auth_enabled() -> bool:
    return os.getenv("AGENTOPS_DASHBOARD_AUTH", "on").strip().lower() not in _FALSE


def session_hours() -> float:
    try:
        value = float(os.getenv("AGENTOPS_DASHBOARD_SESSION_HOURS", "8"))
    except ValueError:
        value = 8.0
    return min(max(value, 0.25), 24 * 7)


def cookie_secure() -> bool:
    return os.getenv("AGENTOPS_DASHBOARD_COOKIE_SECURE", "").strip().lower() in _TRUE


_FALLBACK_SECRET = secrets.token_bytes(32)
_warned_secret = False


def _session_secret() -> bytes:
    global _warned_secret
    value = os.getenv("AGENTOPS_DASHBOARD_SESSION_SECRET", "").strip()
    if len(value) >= 32:
        return value.encode("utf-8")
    if not _warned_secret:
        logger.warning(
            "AGENTOPS_DASHBOARD_SESSION_SECRET is unset or shorter than 32 characters; "
            "using a random per-process secret (sessions end on restart)."
        )
        _warned_secret = True
    return _FALLBACK_SECRET


def configured_users() -> Dict[str, str]:
    """username (case-folded) -> password hash. Malformed entries are skipped with a warning."""
    users: Dict[str, str] = {}
    raw = os.getenv("AGENTOPS_DASHBOARD_USERS", "")
    for entry in (e.strip() for e in raw.split(",")):
        if not entry:
            continue
        name, sep, hashed = entry.partition(":")
        name = name.strip().casefold()
        if not sep or not name or not hashed.startswith("scrypt$"):
            logger.warning("Ignoring malformed AGENTOPS_DASHBOARD_USERS entry for %r.", name or "?")
            continue
        users[name] = hashed.strip()
    return users


# ----------------------------------------------------------------- password hashing
def _b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _unb64(text: str) -> bytes:
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


def hash_password(password: str) -> str:
    if len(password) < MIN_PASSWORD_LENGTH:
        raise ValueError(f"Password must be at least {MIN_PASSWORD_LENGTH} characters.")
    salt = secrets.token_bytes(16)
    digest = hashlib.scrypt(password.encode("utf-8"), salt=salt, n=_SCRYPT_N, r=_SCRYPT_R, p=_SCRYPT_P, dklen=_SCRYPT_LEN)
    return f"scrypt${_SCRYPT_N}${_SCRYPT_R}${_SCRYPT_P}${_b64(salt)}${_b64(digest)}"


def verify_password(password: str, hashed: str) -> bool:
    try:
        _, n, r, p, salt, digest = hashed.split("$")
        n_i, r_i, p_i = int(n), int(r), int(p)
        if n_i > 2**20 or r_i > 32 or p_i > 16:
            return False
        expected = _unb64(digest)
        actual = hashlib.scrypt(
            password.encode("utf-8"), salt=_unb64(salt), n=n_i, r=r_i, p=p_i,
            dklen=len(expected), maxmem=256 * 1024 * 1024,
        )
    except (ValueError, TypeError):
        return False
    return hmac.compare_digest(actual, expected)


# Verified against when the username is unknown, so response time does not reveal which names exist.
_DUMMY_HASH = hash_password(secrets.token_urlsafe(24))


# ----------------------------------------------------------------- login throttling
# Counted in app/shared_state.py: in Postgres when configured, so a lockout holds on
# every API server, not just the one that saw the failures.
_THROTTLE_KEYS: set[str] = set()
_THROTTLE_LOCK = threading.Lock()


def _throttle_key(key: str) -> str:
    with _THROTTLE_LOCK:
        _THROTTLE_KEYS.add(key)
    return f"login:{key}"


def _locked_out(key: str) -> bool:
    from app import shared_state

    hit = shared_state.hit(_throttle_key(key), LOCKOUT_SECONDS, record=False)
    # Round up so failures that straddle a window boundary still count in full.
    return math.ceil(hit.estimate - 1e-9) >= MAX_FAILURES


def _record_failure(key: str) -> None:
    from app import shared_state

    shared_state.hit(_throttle_key(key), LOCKOUT_SECONDS)


def _clear_failures(key: str) -> None:
    from app import shared_state

    shared_state.clear(_throttle_key(key))


def reset_login_throttle() -> None:
    """Tests only."""
    with _THROTTLE_LOCK:
        keys = list(_THROTTLE_KEYS)
        _THROTTLE_KEYS.clear()
    from app import shared_state

    for key in keys:
        shared_state.clear(f"login:{key}")


# ----------------------------------------------------------------- sessions
def _fingerprint(hashed: str) -> str:
    """Ties a session to the current password hash: changing the password ends old sessions."""
    return hmac.new(_session_secret(), hashed.encode("utf-8"), hashlib.sha256).hexdigest()[:16]


def _sign(payload: bytes) -> str:
    return _b64(hmac.new(_session_secret(), payload, hashlib.sha256).digest())


def issue_session(
    username: str,
    *,
    password_hash: str,
    tenant_id: Optional[str] = None,
    role: Optional[str] = None,
    source: str = "env",
    max_age: Optional[int] = None,
) -> Tuple[str, int]:
    user = username.casefold()
    now = int(time.time())
    max_age = int(max_age if max_age is not None else session_hours() * 3600)
    body: dict = {
        "u": user,
        "iat": now,
        "exp": now + max_age,
        "fp": _fingerprint(password_hash),
        "src": source,
    }
    if tenant_id:
        body["t"] = tenant_id
    if role:
        body["r"] = role
    payload = json.dumps(body, separators=(",", ":")).encode("utf-8")
    return f"{_b64(payload)}.{_sign(payload)}", max_age


def _password_hash_for_session(data: dict) -> Optional[str]:
    """For env and demo users. Database users are looked up in read_operator_session."""
    user = data.get("u") or ""
    source = str(data.get("src") or "env")
    if source == "demo":
        from app.security import demo

        return demo.session_marker() if user == demo.DEMO_USER else None
    if source == "db":
        return None
    return configured_users().get(user)


def read_session(token: Optional[str]) -> Optional[str]:
    session = read_operator_session(token)
    return session.username if session else None


def read_operator_session(token: Optional[str]) -> Optional[OperatorSession]:
    if not token or token.count(".") != 1:
        return None
    body, sig = token.split(".")
    try:
        payload = _unb64(body)
    except (ValueError, TypeError):
        return None
    if not hmac.compare_digest(sig, _sign(payload)):
        return None
    try:
        data = json.loads(payload)
    except ValueError:
        return None
    user = data.get("u")
    op = None
    if data.get("src") == "db":
        from app.security.tenancy import lookup_operator

        op = lookup_operator(str(user or ""))
    hashed = op.password_hash if op is not None else _password_hash_for_session(data)
    if not user or not hashed or int(data.get("exp", 0)) < time.time():
        return None
    if not hmac.compare_digest(str(data.get("fp", "")), _fingerprint(hashed)):
        return None
    tenant_id = data.get("t")
    role = data.get("r")
    source = str(data.get("src") or "env")
    if source == "db":
        # The cookie's role and tenant are from sign-in time. Use today's, so removing someone
        # or changing their role works on their next click.
        if op is None or op.tenant_id != tenant_id:
            return None
        role = op.role
    if source == "env" and not tenant_id:
        from app.security.tenancy import env_user_tenant

        tenant_id = env_user_tenant(str(user))
    return OperatorSession(
        username=str(user),
        tenant_id=str(tenant_id) if tenant_id else None,
        role=str(role) if role else None,
        source=source,
    )


@dataclass(frozen=True)
class LoginResult:
    username: Optional[str]
    locked: bool = False
    tenant_id: Optional[str] = None
    role: Optional[str] = None
    source: str = "env"
    password_hash: Optional[str] = None


def accounts_configured() -> bool:
    """True when at least one env user exists, or at least one DB console user exists."""
    if configured_users():
        return True
    try:
        from app.db.session import get_default_session_factory
        import sqlalchemy as sa

        session = get_default_session_factory()()
        try:
            with session.begin():
                count = session.execute(sa.text("SELECT count(*) FROM public.console_users")).scalar()
            return int(count or 0) > 0
        finally:
            session.close()
    except Exception:  # noqa: BLE001
        return False


def authenticate(username: str, password: str, client_ip: str) -> LoginResult:
    user = (username or "").strip().casefold()
    key = f"{user}|{client_ip}"
    if _locked_out(key):
        return LoginResult(None, locked=True)

    # Prefer env users when present (local demos), else DB operators.
    hashed = configured_users().get(user)
    if hashed is not None:
        ok = verify_password(password or "", hashed)
        if not ok:
            _record_failure(key)
            logger.warning("Dashboard login failed for %r from %s.", user[:64], client_ip)
            return LoginResult(None, locked=_locked_out(key))
        _clear_failures(key)
        from app.security.tenancy import env_user_tenant

        tenant_id = env_user_tenant(user)
        logger.info("Dashboard login for %r from %s (env).", user, client_ip)
        return LoginResult(user, tenant_id=tenant_id, role="admin" if tenant_id else None, source="env", password_hash=hashed)

    from app.security.tenancy import lookup_operator

    op = lookup_operator(user)
    ok = verify_password(password or "", op.password_hash if op else _DUMMY_HASH) and op is not None
    if not ok or op is None:
        _record_failure(key)
        logger.warning("Dashboard login failed for %r from %s.", user[:64], client_ip)
        return LoginResult(None, locked=_locked_out(key))
    _clear_failures(key)
    logger.info("Dashboard login for %r from %s (db tenant=%s).", user, client_ip, op.tenant_id)
    return LoginResult(
        op.username,
        tenant_id=op.tenant_id,
        role=op.role,
        source="db",
        password_hash=op.password_hash,
    )


# ----------------------------------------------------------------- request helpers
def current_operator(request: Request) -> Optional[str]:
    """The signed-in operator username, or None (also None when auth is off)."""
    session = current_operator_session(request)
    return session.username if session else None


def current_operator_session(request: Request) -> Optional[OperatorSession]:
    if not auth_enabled():
        return None
    return read_operator_session(request.cookies.get(SESSION_COOKIE))


def current_tenant_id(request: Request) -> Optional[str]:
    """Tenant bound to the console session, if any."""
    session = current_operator_session(request)
    return session.tenant_id if session else None


def _same_origin(request: Request) -> bool:
    origin = request.headers.get("origin") or request.headers.get("referer")
    if not origin:
        return True  # non-browser clients (curl, tests) send neither
    host = request.headers.get("host", "")
    return urlsplit(origin).netloc.lower() == host.lower()


# What a viewer may POST: checks that change nothing, and their own Google connection.
_VIEWER_POSTS = frozenset(
    {
        "/api/v1/console/google/disconnect",
        "/api/v1/console/password",
        *(f"/api/v1/console/mfa/{step}" for step in ("setup", "enable", "disable")),
        *(
            f"/api/v1/guard/console/{path}"
            for path in (
                "redteam", "grounding/run", "grounding/export", "audit/verify", "policy/what-if",
                "policy/injection/test", "policy/pii/test", "policy/arg-rules/test",
            )
        ),
    }
)


def require_operator(request: Request) -> Optional[str]:
    """Dependency for console APIs: 401 without a valid session, 403 for cross-site writes."""
    if not auth_enabled():
        return None
    if request.method not in {"GET", "HEAD", "OPTIONS"} and not _same_origin(request):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Cross-site request refused.")
    session = current_operator_session(request)
    if session is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Sign in to the AgentOps console.")
    if session.source == "demo" and request.method not in {"GET", "HEAD", "OPTIONS"}:
        # Only the playground is open to demo visitors; its runs are forced into the demo tenant.
        # Neither changes the tenant: a sandboxed sample run, and a rules test that records nothing.
        if request.url.path not in ("/api/v1/live/run", "/api/v1/guard/console/redteam"):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="This is the read-only demo. Create an account to approve, reject or change settings.",
            )
    if (
        session.role == "viewer"
        and session.source != "demo"
        and request.method not in {"GET", "HEAD", "OPTIONS"}
        and request.url.path not in _VIEWER_POSTS
    ):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Your role is viewer: you can look, but not approve, reject or change anything.",
        )
    return session.username
