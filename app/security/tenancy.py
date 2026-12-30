"""
Tenants, console users, and memberships (hosted plan step 2).

Additive tables from migration e2e5008. Env-based dashboard users still work;
DB operators bind a session to one tenant + role for console scoping.
"""

from __future__ import annotations

import logging
import re
from contextlib import contextmanager
from dataclasses import dataclass
from typing import Any, Iterator, Optional
from uuid import UUID

logger = logging.getLogger("agentops.security.tenancy")

_USERNAME = re.compile(r"^[a-z0-9][a-z0-9._-]{1,63}$")
_TENANT = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.:-]{0,127}$")
ROLES = frozenset({"admin", "reviewer", "viewer"})


@dataclass(frozen=True)
class ConsoleOperator:
    user_id: UUID
    username: str
    password_hash: str
    tenant_id: str
    role: str
    tenant_status: str = "active"


def _valid_username(username: str) -> str:
    name = username.strip().casefold()
    if not _USERNAME.match(name):
        raise ValueError("username must be 2-64 chars: lower-case letters, digits, '.', '_' or '-'")
    return name


def _valid_tenant(tenant_id: str) -> str:
    tid = tenant_id.strip()
    if not _TENANT.match(tid):
        raise ValueError("tenant_id must be 1-128 chars: letters, digits, '_', '.', ':', '-'")
    return tid


def _valid_role(role: str) -> str:
    r = role.strip().casefold()
    if r not in ROLES:
        raise ValueError(f"role must be one of {sorted(ROLES)}")
    return r


def lookup_operator(username: str) -> Optional[ConsoleOperator]:
    """Pre-auth lookup via SECURITY DEFINER. Returns None if table/user missing."""
    import sqlalchemy as sa

    from app.db.session import get_default_session_factory

    name = username.strip().casefold()
    if not name:
        return None
    try:
        session = get_default_session_factory()()
        try:
            with session.begin():
                row = session.execute(
                    sa.text("SELECT * FROM public.fn_lookup_console_operator(:u)"),
                    {"u": name},
                ).mappings().one_or_none()
        finally:
            session.close()
    except Exception:  # noqa: BLE001 — env-only installs have no table yet
        logger.debug("console operator lookup unavailable", exc_info=True)
        return None
    if row is None:
        return None
    return ConsoleOperator(
        user_id=UUID(str(row["user_id"])),
        username=str(row["username"]),
        password_hash=str(row["password_hash"]),
        tenant_id=str(row["tenant_id"]),
        role=str(row["role"]),
        tenant_status=str(row.get("tenant_status") or "active"),
    )


def ensure_tenant(tenant_id: str, name: Optional[str] = None) -> str:
    import sqlalchemy as sa

    from app.db.config import create_migrator_engine

    tid = _valid_tenant(tenant_id)
    display = (name or tid).strip()[:200] or tid
    engine = create_migrator_engine()
    from app.db.session import set_owner_role

    with engine.begin() as conn:
        set_owner_role(conn)
        conn.execute(
            sa.text(
                """
                INSERT INTO public.tenants (tenant_id, name)
                VALUES (:id, :name)
                ON CONFLICT (tenant_id) DO UPDATE SET name = EXCLUDED.name
                """
            ),
            {"id": tid, "name": display},
        )
    return tid


@contextmanager
def owner_transaction() -> Iterator[Any]:
    """One transaction as the table owner (accounts are written before any tenant is known)."""
    from app.db.config import create_migrator_engine
    from app.db.session import set_owner_role

    engine = create_migrator_engine()
    try:
        with engine.begin() as conn:
            set_owner_role(conn)
            yield conn
    finally:
        engine.dispose()


def create_tenant(conn: Any, tenant_id: str, name: str) -> None:
    """Create a new tenant; refuses an id that exists, so nobody signs up into another's workspace."""
    import sqlalchemy as sa

    added = conn.execute(
        sa.text(
            """
            INSERT INTO public.tenants (tenant_id, name) VALUES (:id, :name)
            ON CONFLICT (tenant_id) DO NOTHING RETURNING tenant_id
            """
        ),
        {"id": _valid_tenant(tenant_id), "name": name},
    ).scalar()
    if added is None:
        raise ValueError("That tenant id is already taken.")


def insert_console_user(
    conn: Any, username: str, password_hash: str, *, tenant_id: str, role: str
) -> Optional[UUID]:
    """Add a NEW user and membership. None if the username exists: an existing account is never
    changed here. Use this for anything a member of the public can reach."""
    import sqlalchemy as sa

    user_id = conn.execute(
        sa.text(
            """
            INSERT INTO public.console_users (username, password_hash) VALUES (:u, :h)
            ON CONFLICT (username) DO NOTHING RETURNING user_id
            """
        ),
        {"u": _valid_username(username), "h": password_hash},
    ).scalar()
    if user_id is None:
        return None
    conn.execute(
        sa.text("INSERT INTO public.tenant_memberships (tenant_id, user_id, role) VALUES (:t, :u, :r)"),
        {"t": tenant_id, "u": user_id, "r": _valid_role(role)},
    )
    return UUID(str(user_id))


def upsert_console_user(
    username: str,
    password_hash: str,
    *,
    tenant_id: str,
    role: str = "admin",
    tenant_name: Optional[str] = None,
) -> ConsoleOperator:
    """Create/update a console user and membership (operator scripts only: it replaces the
    password of an existing user, so public routes use insert_console_user)."""
    import sqlalchemy as sa

    from app.db.config import create_migrator_engine

    name = _valid_username(username)
    tid = ensure_tenant(tenant_id, tenant_name)
    role_v = _valid_role(role)
    if not password_hash.startswith("scrypt$"):
        raise ValueError("password_hash must be an scrypt$... digest")

    engine = create_migrator_engine()
    from app.db.session import set_owner_role

    with engine.begin() as conn:
        set_owner_role(conn)
        row = conn.execute(
            sa.text(
                """
                INSERT INTO public.console_users (username, password_hash)
                VALUES (:u, :h)
                ON CONFLICT (username) DO UPDATE
                  SET password_hash = EXCLUDED.password_hash, updated_at = now()
                RETURNING user_id, username, password_hash
                """
            ),
            {"u": name, "h": password_hash},
        ).mappings().one()
        user_id = row["user_id"]
        conn.execute(
            sa.text(
                """
                INSERT INTO public.tenant_memberships (tenant_id, user_id, role)
                VALUES (:t, :uid, :role)
                ON CONFLICT (tenant_id, user_id) DO UPDATE SET role = EXCLUDED.role
                """
            ),
            {"t": tid, "uid": user_id, "role": role_v},
        )
    return ConsoleOperator(
        user_id=UUID(str(user_id)),
        username=name,
        password_hash=password_hash,
        tenant_id=tid,
        role=role_v,
    )


def env_user_tenant(username: str) -> Optional[str]:
    """Optional map AGENTOPS_DASHBOARD_USER_TENANTS=alice:tenant-acme,bob:tenant-b."""
    import os

    raw = os.getenv("AGENTOPS_DASHBOARD_USER_TENANTS", "")
    user = username.strip().casefold()
    for entry in (e.strip() for e in raw.split(",")):
        if not entry:
            continue
        name, sep, tid = entry.partition(":")
        if not sep:
            continue
        if name.strip().casefold() == user and tid.strip():
            return tid.strip()
    return None
