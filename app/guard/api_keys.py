"""
API keys for agents that call the guard API (SDK, framework plug-ins, MCP gateway).

Keys come from:
  - AGENTOPS_API_KEYS env (label:tenant_id:sha256[:roles]), and/or
  - public.agent_api_keys (migration e2e5009) for production self-service.

The server stores only the SHA-256 of each key. Tenant and roles come from the
key record, never from the request body.
"""

from __future__ import annotations

import hashlib
import hmac
import logging
import os
import re
import secrets
from dataclasses import dataclass
from typing import Optional

from fastapi import HTTPException, Request, status

logger = logging.getLogger("agentops.guard.api_keys")

KEY_PREFIX = "aops_"
_NAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,63}$")
_HEX_RE = re.compile(r"^[0-9a-f]{64}$")
DEFAULT_ROLES = ("agent",)


@dataclass(frozen=True)
class ApiKey:
    label: str
    tenant_id: str
    key_hash: str
    roles: tuple[str, ...] = DEFAULT_ROLES
    source: str = "env"  # env | db
    key_id: Optional[str] = None


def hash_key(key: str) -> str:
    return hashlib.sha256(key.encode("utf-8")).hexdigest()


def generate_key() -> str:
    return KEY_PREFIX + secrets.token_urlsafe(32)


def valid_name(value: str) -> bool:
    return bool(_NAME_RE.match(value or ""))


def config_entry(label: str, tenant_id: str, key: str, roles: tuple[str, ...] = DEFAULT_ROLES) -> str:
    """The AGENTOPS_API_KEYS entry for a key (holds only its hash)."""
    entry = f"{label}:{tenant_id}:{hash_key(key)}"
    if tuple(roles) != DEFAULT_ROLES:
        entry += ":" + "|".join(roles)
    return entry


def parse_keys(raw: Optional[str]) -> list[ApiKey]:
    """Parse AGENTOPS_API_KEYS. Malformed entries are skipped, never half-trusted."""
    keys: list[ApiKey] = []
    for chunk in (raw or "").split(","):
        parts = chunk.strip().split(":")
        if len(parts) not in (3, 4):
            continue
        label, tenant, digest = parts[0].strip(), parts[1].strip(), parts[2].strip().lower()
        if not (valid_name(label) and valid_name(tenant) and _HEX_RE.match(digest)):
            continue
        roles = DEFAULT_ROLES
        if len(parts) == 4:
            roles = tuple(r.strip() for r in parts[3].split("|") if valid_name(r.strip())) or DEFAULT_ROLES
        keys.append(ApiKey(label=label, tenant_id=tenant, key_hash=digest, roles=roles, source="env"))
    return keys


def _lookup_db_key(key_hash: str) -> Optional[ApiKey]:
    import sqlalchemy as sa

    from app.db.session import get_default_session_factory

    try:
        session = get_default_session_factory()()
        try:
            with session.begin():
                row = session.execute(
                    sa.text("SELECT * FROM public.fn_lookup_agent_api_key(:h)"),
                    {"h": key_hash},
                ).mappings().one_or_none()
        finally:
            session.close()
    except Exception:  # noqa: BLE001 — table may not exist yet
        logger.debug("db api key lookup unavailable", exc_info=True)
        return None
    if row is None:
        return None
    roles = tuple(row["roles"] or DEFAULT_ROLES)
    return ApiKey(
        label=str(row["label"]),
        tenant_id=str(row["tenant_id"]),
        key_hash=str(row["key_hash"]),
        roles=roles if roles else DEFAULT_ROLES,
        source="db",
        key_id=str(row["key_id"]),
    )


def list_db_keys(tenant_id: str) -> list[ApiKey]:
    import sqlalchemy as sa

    from app.db.session import tenant_session

    try:
        with tenant_session(tenant_id) as session:
            rows = session.execute(
                sa.text(
                    """
                    SELECT key_id, tenant_id, label, key_hash, roles, revoked_at
                    FROM public.agent_api_keys
                    WHERE tenant_id = :t AND revoked_at IS NULL
                    ORDER BY created_at DESC
                    """
                ),
                {"t": tenant_id},
            ).mappings().all()
    except Exception:  # noqa: BLE001
        logger.debug("list_db_keys unavailable", exc_info=True)
        return []
    out: list[ApiKey] = []
    for row in rows:
        roles = tuple(row["roles"] or DEFAULT_ROLES)
        out.append(
            ApiKey(
                label=str(row["label"]),
                tenant_id=str(row["tenant_id"]),
                key_hash=str(row["key_hash"]),
                roles=roles if roles else DEFAULT_ROLES,
                source="db",
                key_id=str(row["key_id"]),
            )
        )
    return out


def create_db_key(
    *,
    tenant_id: str,
    label: str,
    roles: tuple[str, ...] = DEFAULT_ROLES,
    created_by: Optional[str] = None,
) -> tuple[str, ApiKey]:
    """Insert a new key. Returns (plaintext_once, ApiKey)."""
    import sqlalchemy as sa

    from app.db.session import tenant_session

    if not (valid_name(label) and valid_name(tenant_id)):
        raise ValueError("Invalid label or tenant_id.")
    role_tuple = tuple(r for r in roles if valid_name(r)) or DEFAULT_ROLES
    plaintext = generate_key()
    digest = hash_key(plaintext)
    with tenant_session(tenant_id) as session:
        row = session.execute(
            sa.text(
                """
                INSERT INTO public.agent_api_keys (tenant_id, label, key_hash, roles, created_by)
                VALUES (:t, :label, :h, :roles, :by)
                RETURNING key_id, tenant_id, label, key_hash, roles
                """
            ),
            {
                "t": tenant_id,
                "label": label,
                "h": digest,
                "roles": list(role_tuple),
                "by": created_by,
            },
        ).mappings().one()
    key = ApiKey(
        label=str(row["label"]),
        tenant_id=str(row["tenant_id"]),
        key_hash=str(row["key_hash"]),
        roles=tuple(row["roles"] or role_tuple),
        source="db",
        key_id=str(row["key_id"]),
    )
    return plaintext, key


def revoke_db_key(tenant_id: str, label: str) -> bool:
    import sqlalchemy as sa

    from app.db.session import tenant_session

    with tenant_session(tenant_id) as session:
        result = session.execute(
            sa.text(
                """
                UPDATE public.agent_api_keys
                SET revoked_at = now()
                WHERE tenant_id = :t AND label = :label AND revoked_at IS NULL
                """
            ),
            {"t": tenant_id, "label": label},
        )
        return (result.rowcount or 0) > 0


def configured_keys() -> list[ApiKey]:
    """Env keys (all tenants) — used for console listings when unscoped."""
    return parse_keys(os.getenv("AGENTOPS_API_KEYS"))


def all_keys_for_tenant(tenant_id: Optional[str] = None) -> list[ApiKey]:
    env = configured_keys()
    if tenant_id is None:
        return env
    env = [k for k in env if k.tenant_id == tenant_id]
    return env + list_db_keys(tenant_id)


def authenticate(presented: str, keys: list[ApiKey]) -> Optional[ApiKey]:
    digest = hash_key(presented)
    found: Optional[ApiKey] = None
    for key in keys:  # compare against every key so timing does not reveal which matched
        if hmac.compare_digest(digest, key.key_hash):
            found = key
    return found


def authenticate_any(presented: str) -> Optional[ApiKey]:
    """Check env keys first, then DB (SECURITY DEFINER lookup)."""
    env = configured_keys()
    found = authenticate(presented, env)
    if found is not None:
        return found
    return _lookup_db_key(hash_key(presented))


def _presented_key(request: Request) -> Optional[str]:
    auth = request.headers.get("authorization", "")
    if auth[:7].lower() == "bearer ":
        return auth[7:].strip() or None
    return (request.headers.get("x-agentops-key") or "").strip() or None


def any_active_db_key() -> Optional[bool]:
    """Whether any non-revoked DB key exists in any tenant. None when it can't be told.

    Uses fn_any_active_agent_api_key (e2e5017): a plain count by the runtime role sees no
    rows, because RLS limits it to the current tenant.
    """
    try:
        from app.db.session import get_default_session_factory
        import sqlalchemy as sa

        session = get_default_session_factory()()
        try:
            with session.begin():
                found = session.execute(sa.text("SELECT public.fn_any_active_agent_api_key()")).scalar()
        finally:
            session.close()
        return bool(found)
    except Exception:  # noqa: BLE001 - no DB, or migration e2e5017 not applied yet
        return None


def require_api_key(request: Request) -> ApiKey:
    """FastAPI dependency: 503 when no keys are set up, 401 for a missing or wrong key."""
    presented = _presented_key(request)
    key = authenticate_any(presented) if presented else None
    if key is None:
        # Only claim "nothing configured" when we know no DB key exists either.
        if not configured_keys() and any_active_db_key() is False:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail=(
                    "No API keys are configured. Run scripts/create_api_key.py "
                    "or create a key in the console."
                ),
            )
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing or invalid API key.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return key
