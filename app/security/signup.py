"""Public self-service sign-up (tenant + admin). Off by default."""

from __future__ import annotations

import logging
import os
import re
from typing import Any, Optional

from app.security.operator_auth import MIN_PASSWORD_LENGTH, hash_password
from app.security.tenancy import (
    _valid_tenant,
    _valid_username,
    ensure_tenant,
    lookup_operator,
    upsert_console_user,
)

logger = logging.getLogger("agentops.security.signup")

_SLUG = re.compile(r"[^a-z0-9]+")


def signup_enabled() -> bool:
    return os.getenv("AGENTOPS_PUBLIC_SIGNUP", "off").strip().lower() in {
        "1",
        "true",
        "yes",
        "on",
    }


def _slug_tenant(name: str) -> str:
    base = _SLUG.sub("-", name.strip().casefold()).strip("-") or "tenant"
    base = base[:100]
    if not base[0].isalnum():
        base = f"t-{base}"
    return f"tenant-{base}"[:128]


def _tenant_exists(tenant_id: str) -> bool:
    import sqlalchemy as sa

    from app.db.config import create_migrator_engine

    engine = create_migrator_engine()
    from app.db.session import set_owner_role

    with engine.begin() as conn:
        set_owner_role(conn)
        row = conn.execute(
            sa.text("SELECT 1 FROM public.tenants WHERE tenant_id = :t"),
            {"t": tenant_id},
        ).scalar()
    return row is not None


def register(
    *,
    username: str,
    password: str,
    company_name: str,
    tenant_id: Optional[str] = None,
) -> dict[str, Any]:
    if not signup_enabled():
        raise PermissionError("Public sign-up is disabled.")
    if len(password) < MIN_PASSWORD_LENGTH:
        raise ValueError(f"Password must be at least {MIN_PASSWORD_LENGTH} characters.")

    name = _valid_username(username)
    display = (company_name or "").strip()[:200]
    if len(display) < 2:
        raise ValueError("company_name must be at least 2 characters.")

    if lookup_operator(name) is not None:
        raise ValueError("That username is already taken.")

    tid = _valid_tenant(tenant_id) if tenant_id and tenant_id.strip() else _slug_tenant(display)
    if _tenant_exists(tid):
        raise ValueError("That tenant id is already taken.")

    ensure_tenant(tid, display)
    hashed = hash_password(password)
    op = upsert_console_user(name, hashed, tenant_id=tid, role="admin", tenant_name=display)
    logger.info("public sign-up: user=%s tenant=%s", op.username, op.tenant_id)
    return {
        "username": op.username,
        "tenant_id": op.tenant_id,
        "role": op.role,
        "company_name": display,
        "status": "created",
    }
