"""Public self-service sign-up (tenant + admin). Off by default."""

from __future__ import annotations

import logging
import os
import re
import secrets
from typing import Any, Optional

from app.security.operator_auth import MIN_PASSWORD_LENGTH, hash_password
from app.security.tenancy import (
    _valid_tenant,
    _valid_username,
    create_tenant,
    insert_console_user,
    owner_transaction,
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


def new_workspace_id(company_name: str) -> str:
    """An id from the company name, with a random end so two companies can share a name."""
    return f"{_slug_tenant(company_name)[:120]}-{secrets.token_hex(3)}"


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

    tid = _valid_tenant(tenant_id) if tenant_id and tenant_id.strip() else _slug_tenant(display)
    hashed = hash_password(password)
    with owner_transaction() as conn:
        create_tenant(conn, tid, display)
        if insert_console_user(conn, name, hashed, tenant_id=tid, role="admin") is None:
            raise ValueError("That username is already taken.")
    logger.info("public sign-up: user=%s tenant=%s", name, tid)
    return {
        "username": name,
        "tenant_id": tid,
        "role": "admin",
        "company_name": display,
        "status": "created",
    }
