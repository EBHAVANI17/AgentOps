"""
"Continue with Google" for the console (OpenID Connect, authorization-code flow with PKCE).

Off until AGENTOPS_GOOGLE_CLIENT_ID and AGENTOPS_GOOGLE_CLIENT_SECRET are set.

Who a Google account signs in as, in order:
  1. AGENTOPS_GOOGLE_USERS ("me@gmail.com=alice"): an account from AGENTOPS_DASHBOARD_USERS.
  2. A database account connected to it (Settings > Google sign-in, or created with Google).
  3. Nobody yet: with public sign-up on, the person names a workspace and gets a new account.
     With sign-up off they are refused. An existing account is never matched by email or
     username, because that would let whoever controls the address take the account over.

Accounts are tied to Google's permanent id ("sub"), not the email, which can change hands.
Google's tokens are used once to read who signed in and are never stored.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import logging
import os
import re
import secrets
import threading
import time
from dataclasses import dataclass
from typing import Any, Optional
from urllib.parse import urlencode, urlsplit

import httpx
import jwt

from app.security import operator_auth

logger = logging.getLogger("agentops.security.google_login")

PROVIDER = "google"
AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
TOKEN_URL = "https://oauth2.googleapis.com/token"
CERTS_URL = "https://www.googleapis.com/oauth2/v3/certs"
ISSUERS = ["https://accounts.google.com", "accounts.google.com"]

COOKIE_PATH = "/api/v1/console/google"
STATE_COOKIE = "agentops_google_state"
PENDING_COOKIE = "agentops_google_pending"
STATE_SECONDS = 600
PENDING_SECONDS = 900
_CERTS_SECONDS = 3600


class GoogleLoginError(Exception):
    """code is shown to the browser as /login?google=<code>; the text goes to the log only."""

    def __init__(self, code: str, detail: str = "") -> None:
        super().__init__(detail or code)
        self.code = code


@dataclass(frozen=True)
class GoogleIdentity:
    subject: str
    email: str
    # Google vouches for who owns the address: Gmail, or a Workspace domain ("hd").
    email_authoritative: bool = False


# ----------------------------------------------------------------- configuration
def _client() -> tuple[str, str]:
    return (
        os.getenv("AGENTOPS_GOOGLE_CLIENT_ID", "").strip(),
        os.getenv("AGENTOPS_GOOGLE_CLIENT_SECRET", "").strip(),
    )


def _base_url() -> str:
    """Our own address, from settings only: the Host header is not trusted for this."""
    value = os.getenv("AGENTOPS_PUBLIC_URL", "").strip() or os.getenv("RENDER_EXTERNAL_URL", "").strip()
    value = value.rstrip("/")
    parts = urlsplit(value)
    local = parts.hostname in {"localhost", "127.0.0.1"}
    if parts.scheme == "https" or (parts.scheme == "http" and local):
        return value
    return ""


def redirect_uri() -> str:
    return f"{_base_url()}{COOKIE_PATH}/callback"


def enabled() -> bool:
    return operator_auth.auth_enabled() and all(_client()) and bool(_base_url())


def _env_user_for(email: str) -> Optional[str]:
    for entry in os.getenv("AGENTOPS_GOOGLE_USERS", "").split(","):
        address, sep, name = entry.partition("=")
        if sep and address.strip().casefold() == email and name.strip():
            return name.strip().casefold()
    return None


# ----------------------------------------------------------------- signed short-lived cookies
def _mac(purpose: str, body: str) -> str:
    # The purpose is part of the signature: one kind of cookie can't be used as another.
    message = f"google-login:{purpose}:{body}".encode("utf-8")
    digest = hmac.new(operator_auth._session_secret(), message, hashlib.sha256).digest()  # noqa: SLF001
    return operator_auth._b64(digest)  # noqa: SLF001


def seal(purpose: str, data: dict[str, Any], seconds: int) -> str:
    raw = json.dumps({**data, "exp": int(time.time()) + seconds}, separators=(",", ":"))
    body = operator_auth._b64(raw.encode("utf-8"))  # noqa: SLF001
    return f"{body}.{_mac(purpose, body)}"


def unseal(purpose: str, token: Optional[str]) -> Optional[dict[str, Any]]:
    body, sep, mac = (token or "").partition(".")
    if not sep or not hmac.compare_digest(mac.encode("utf-8"), _mac(purpose, body).encode("utf-8")):
        return None
    try:
        data = json.loads(operator_auth._unb64(body))  # noqa: SLF001
    except ValueError:
        return None
    return data if data.get("exp", 0) >= time.time() else None


# ----------------------------------------------------------------- the flow
def begin(*, next_path: str, link_user: Optional[str] = None, invite: Optional[str] = None) -> tuple[str, str]:
    """(Google URL to open, value for the state cookie)."""
    state, nonce, verifier = (secrets.token_urlsafe(32) for _ in range(3))
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
    query = {
        "client_id": _client()[0],
        "redirect_uri": redirect_uri(),
        "response_type": "code",
        "scope": "openid email",
        "state": state,
        "nonce": nonce,
        "code_challenge": challenge,
        "code_challenge_method": "S256",
        "prompt": "select_account",
    }
    saved = {"s": state, "n": nonce, "v": verifier, "next": next_path, "link": link_user, "invite": invite}
    cookie = seal("state", saved, STATE_SECONDS)
    return f"{AUTH_URL}?{urlencode(query)}", cookie


def finish(*, code: str, state: str, cookie: Optional[str]) -> tuple[GoogleIdentity, dict[str, Any]]:
    """Check the answer from Google. Returns who signed in and the saved state."""
    saved = unseal("state", cookie)
    if not saved or not state or not hmac.compare_digest(str(saved["s"]).encode(), state.encode()):
        raise GoogleLoginError("expired", "state missing, expired or different")
    if not code:
        raise GoogleLoginError("failed", "no code")
    return _verify(_exchange(code, saved["v"]), saved["n"]), saved


def _exchange(code: str, verifier: str) -> str:
    client_id, client_secret = _client()
    try:
        r = httpx.post(
            TOKEN_URL,
            data={
                "grant_type": "authorization_code",
                "code": code,
                "client_id": client_id,
                "client_secret": client_secret,
                "redirect_uri": redirect_uri(),
                "code_verifier": verifier,
            },
            timeout=10,
        )
        body = r.json()
    except (httpx.HTTPError, ValueError) as exc:
        raise GoogleLoginError("failed", f"token request: {type(exc).__name__}") from exc
    if r.status_code != 200 or not body.get("id_token"):
        # Google's error code only ("invalid_client", "invalid_grant"); never the body.
        raise GoogleLoginError("failed", f"token request: HTTP {r.status_code} {str(body.get('error'))[:60]}")
    return str(body["id_token"])


_certs: dict[str, Any] = {"at": 0.0, "keys": {}}
_certs_lock = threading.Lock()


def _signing_key(kid: str) -> Any:
    with _certs_lock:
        age = time.time() - _certs["at"]
        # An unknown key id means Google rotated its keys; refetch, at most every 30 seconds.
        if age > _CERTS_SECONDS or (kid not in _certs["keys"] and age > 30):
            try:
                r = httpx.get(CERTS_URL, timeout=10)
                r.raise_for_status()
                found = {k["kid"]: jwt.PyJWK(k, algorithm="RS256").key for k in r.json()["keys"]}
            except (httpx.HTTPError, ValueError, KeyError, jwt.PyJWTError) as exc:
                raise GoogleLoginError("failed", f"certs: {type(exc).__name__}") from exc
            _certs.update(at=time.time(), keys=found)
        key = _certs["keys"].get(kid)
    if key is None:
        raise GoogleLoginError("failed", "unknown signing key")
    return key


def _verify(id_token: str, nonce: str) -> GoogleIdentity:
    try:
        key = _signing_key(str(jwt.get_unverified_header(id_token).get("kid") or ""))
        claims = jwt.decode(
            id_token, key, algorithms=["RS256"], audience=_client()[0], issuer=ISSUERS, leeway=30,
            options={"require": ["exp", "iat", "aud", "iss", "sub"]},
        )
    except jwt.PyJWTError as exc:
        raise GoogleLoginError("failed", f"id token: {type(exc).__name__}") from exc
    if not hmac.compare_digest(str(claims.get("nonce", "")).encode(), nonce.encode()):
        raise GoogleLoginError("failed", "id token: wrong nonce")
    email = str(claims.get("email") or "").strip().casefold()
    if not email or claims.get("email_verified") is not True:
        raise GoogleLoginError("unverified", "email not verified")
    authoritative = email.endswith("@gmail.com") or bool(claims.get("hd"))
    return GoogleIdentity(str(claims["sub"]), email[:320], authoritative)


# ----------------------------------------------------------------- accounts
def resolve(identity: GoogleIdentity) -> Optional[operator_auth.LoginResult]:
    """The console account this Google account signs in as, or None."""
    name = _env_user_for(identity.email) if identity.email_authoritative else None
    if name:
        hashed = operator_auth.configured_users().get(name)
        if hashed:
            from app.security.tenancy import env_user_tenant

            tenant_id = env_user_tenant(name)
            return operator_auth.LoginResult(
                name, tenant_id=tenant_id, role="admin" if tenant_id else None, source="env", password_hash=hashed
            )
        logger.warning("AGENTOPS_GOOGLE_USERS names %r, which is not in AGENTOPS_DASHBOARD_USERS.", name[:64])
    return _db_account(identity.subject)


def _db_account(subject: str) -> Optional[operator_auth.LoginResult]:
    import sqlalchemy as sa
    from sqlalchemy.exc import SQLAlchemyError

    from app.db.session import get_default_session_factory

    try:
        session = get_default_session_factory()()
        try:
            with session.begin():
                row = session.execute(
                    sa.text("SELECT * FROM public.fn_lookup_console_identity(:p, :s)"),
                    {"p": PROVIDER, "s": subject},
                ).mappings().one_or_none()
        finally:
            session.close()
    except (SQLAlchemyError, RuntimeError, ValueError) as exc:
        # Not "no account": that would send an existing user off to sign up again.
        raise GoogleLoginError("failed", f"account lookup: {type(exc).__name__}") from exc
    if row is None:
        return None
    return operator_auth.LoginResult(
        str(row["username"]), tenant_id=str(row["tenant_id"]), role=str(row["role"]),
        source="db", password_hash=str(row["password_hash"]),
    )


def _attach(conn: Any, user_id: Any, subject: str, email: str, *, created_account: bool) -> None:
    import sqlalchemy as sa

    added = conn.execute(
        sa.text(
            """
            INSERT INTO public.console_identities (provider, subject, user_id, email, created_account)
            VALUES (:p, :s, :u, :e, :c)
            ON CONFLICT DO NOTHING
            RETURNING subject
            """
        ),
        {"p": PROVIDER, "s": subject, "u": user_id, "e": email, "c": created_account},
    ).scalar()
    if added is None:
        raise ValueError("That Google account is already connected to an AgentOps account.")


def link(username: str, identity: GoogleIdentity) -> None:
    """Connect a Google account to a signed-in database user (replaces an earlier one)."""
    import sqlalchemy as sa

    from app.security.tenancy import owner_transaction

    with owner_transaction() as conn:
        user_id = conn.execute(
            sa.text("SELECT user_id FROM public.console_users WHERE username = :u FOR UPDATE"), {"u": username}
        ).scalar()
        if user_id is None:
            raise ValueError("Account not found.")
        created = conn.execute(
            sa.text(
                "DELETE FROM public.console_identities WHERE user_id = :u AND provider = :p RETURNING created_account"
            ),
            {"u": user_id, "p": PROVIDER},
        ).scalar()
        _attach(conn, user_id, identity.subject, identity.email, created_account=bool(created))
    logger.info("Google sign-in connected for %r.", username)


def linked(username: str) -> Optional[dict[str, Any]]:
    import sqlalchemy as sa

    from app.security.tenancy import owner_transaction

    with owner_transaction() as conn:
        row = conn.execute(
            sa.text(
                """
                SELECT i.email, i.created_account FROM public.console_identities i
                JOIN public.console_users u ON u.user_id = i.user_id
                WHERE u.username = :u AND i.provider = :p
                """
            ),
            {"u": username, "p": PROVIDER},
        ).mappings().one_or_none()
    return dict(row) if row else None


def unlink(username: str) -> bool:
    """False when Google is this account's way in (it was created with Google)."""
    import sqlalchemy as sa

    from app.security.tenancy import owner_transaction

    current = linked(username)
    if current is None:
        return True
    if current["created_account"]:
        return False
    with owner_transaction() as conn:
        conn.execute(
            sa.text(
                """
                DELETE FROM public.console_identities i USING public.console_users u
                WHERE u.user_id = i.user_id AND u.username = :u AND i.provider = :p AND NOT i.created_account
                """
            ),
            {"u": username, "p": PROVIDER},
        )
    logger.info("Google sign-in disconnected for %r.", username)
    return True


def _username_base(email: str) -> str:
    base = re.sub(r"[^a-z0-9._-]+", "", email.partition("@")[0].casefold()).lstrip("._-")[:40]
    return base if len(base) >= 2 else f"user-{base}".rstrip("-")


def _new_user(conn: Any, email: str, *, tenant_id: str, role: str) -> tuple[Any, str, str]:
    """A new account named after the email. Returns (user_id, username, password_hash)."""
    from app.security import demo
    from app.security.tenancy import insert_console_user

    # No one knows this password; the account signs in with Google.
    hashed = operator_auth.hash_password(secrets.token_urlsafe(48))
    base = _username_base(email)
    reserved = {*operator_auth.configured_users(), demo.DEMO_USER}
    for name in (base, *(f"{base}-{secrets.token_hex(3)}" for _ in range(4))):
        if name in reserved:
            continue
        user_id = insert_console_user(conn, name, hashed, tenant_id=tenant_id, role=role)
        if user_id is not None:
            return user_id, name, hashed
    raise ValueError("Couldn't pick a username. Try again.")


def join(token: str, identity: GoogleIdentity) -> operator_auth.LoginResult:
    """Accept a team invite with a Google account that has no AgentOps account yet."""
    import sqlalchemy as sa

    from app.security.invites import claim_invite, preview_invite
    from app.security.tenancy import owner_transaction

    preview_invite(token)  # also refuses a workspace that is suspended
    with owner_transaction() as conn:
        invite = claim_invite(conn, token)
        tenant_id, role = str(invite["tenant_id"]), str(invite["role"])
        user_id, name, hashed = _new_user(conn, identity.email, tenant_id=tenant_id, role=role)
        _attach(conn, user_id, identity.subject, identity.email, created_account=True)
        conn.execute(
            sa.text("UPDATE public.tenant_invites SET accepted_username = :u WHERE invite_id = :i"),
            {"u": name, "i": invite["invite_id"]},
        )
    logger.info("Google sign-in joined by invite: user=%s tenant=%s", name, tenant_id)
    return operator_auth.LoginResult(name, tenant_id=tenant_id, role=role, source="db", password_hash=hashed)


def register(*, subject: str, email: str, company_name: str) -> operator_auth.LoginResult:
    """New workspace and admin account for a Google account that has none."""
    from app.security.signup import new_workspace_id, signup_enabled
    from app.security.tenancy import create_tenant, owner_transaction

    if not signup_enabled():
        raise PermissionError("Public sign-up is disabled.")
    display = company_name.strip()[:200]
    if len(display) < 2:
        raise ValueError("Company name must be at least 2 characters.")
    tenant_id = new_workspace_id(display)
    with owner_transaction() as conn:
        create_tenant(conn, tenant_id, display)
        user_id, name, hashed = _new_user(conn, email, tenant_id=tenant_id, role="admin")
        _attach(conn, user_id, subject, email, created_account=True)
    logger.info("Google sign-up: user=%s tenant=%s", name, tenant_id)
    return operator_auth.LoginResult(name, tenant_id=tenant_id, role="admin", source="db", password_hash=hashed)
