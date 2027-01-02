"""Team members of a tenant: list, change role, remove; and changing your own password.

Role changes and removals work at once: operator_auth reads a database user's role and tenant
on every request, not from the session cookie. Each change is written to the audit log.

You can't change or remove yourself, so a workspace always keeps the admin who made the change.
An admin can't set someone else's password either: that would let one person sign in as a second
reviewer and approve alone. Someone locked out is removed and invited again.
"""

from __future__ import annotations

import logging
from typing import Any

from app.security import operator_auth
from app.security.tenancy import _valid_role, env_user_tenant, lookup_operator, owner_transaction

logger = logging.getLogger("agentops.security.team")


def members(tenant_id: str) -> list[dict[str, Any]]:
    import sqlalchemy as sa

    with owner_transaction() as conn:
        rows = conn.execute(
            sa.text(
                """
                SELECT u.username, m.role, m.created_at, f.confirmed_at IS NOT NULL AS two_step
                FROM public.tenant_memberships m
                JOIN public.console_users u ON u.user_id = m.user_id
                LEFT JOIN public.console_mfa f ON f.user_id = u.user_id
                WHERE m.tenant_id = :t
                ORDER BY m.created_at, u.username
                """
            ),
            {"t": tenant_id},
        ).mappings().all()
    out = [
        {"username": r["username"], "role": r["role"], "since": r["created_at"].isoformat(),
         "two_step": r["two_step"], "editable": True}
        for r in rows
    ]
    # Accounts from AGENTOPS_DASHBOARD_USERS: shown so nobody is hidden, changed only on the server.
    taken = {m["username"] for m in out}
    for name in operator_auth.configured_users():
        if env_user_tenant(name) == tenant_id and name not in taken:
            out.insert(0, {"username": name, "role": "admin", "since": None, "two_step": False, "editable": False})
    return out


def _lock_member(conn: Any, tenant_id: str, username: str, actor: operator_auth.OperatorSession) -> Any:
    """The member's row, with the tenant locked so two admins can't remove each other at once."""
    import sqlalchemy as sa

    if actor.source == "db" and username == actor.username:
        raise ValueError("You can't change your own access. Ask another admin.")
    conn.execute(sa.text("SELECT 1 FROM public.tenants WHERE tenant_id = :t FOR UPDATE"), {"t": tenant_id})
    find = sa.text(
        """
        SELECT m.membership_id, m.user_id, m.role FROM public.tenant_memberships m
        JOIN public.console_users u ON u.user_id = m.user_id
        WHERE m.tenant_id = :t AND u.username = :u
        """
    )
    if actor.source == "db":
        me = conn.execute(find, {"t": tenant_id, "u": actor.username}).mappings().one_or_none()
        if me is None or me["role"] != "admin":
            raise PermissionError("Admin role required.")
    row = conn.execute(find, {"t": tenant_id, "u": username}).mappings().one_or_none()
    if row is None:
        raise LookupError("No such team member.")
    return row


def _record(tenant_id: str, event: str, username: str, data: dict[str, Any]) -> None:
    from app.audit import chain

    chain.append(tenant_id, event, username, data)


def set_role(tenant_id: str, username: str, role: str, actor: operator_auth.OperatorSession) -> dict[str, Any]:
    import sqlalchemy as sa

    role = _valid_role(role)
    name = username.strip().casefold()
    with owner_transaction() as conn:
        row = _lock_member(conn, tenant_id, name, actor)
        conn.execute(
            sa.text("UPDATE public.tenant_memberships SET role = :r WHERE membership_id = :m"),
            {"r": role, "m": row["membership_id"]},
        )
    if row["role"] != role:
        _record(tenant_id, "team.role_changed", name, {"by": actor.username, "from": row["role"], "to": role})
    return {"username": name, "role": role}


def remove(tenant_id: str, username: str, actor: operator_auth.OperatorSession) -> dict[str, Any]:
    """Take away access to this tenant. The account goes too, unless it belongs to another tenant."""
    import sqlalchemy as sa

    name = username.strip().casefold()
    with owner_transaction() as conn:
        row = _lock_member(conn, tenant_id, name, actor)
        conn.execute(
            sa.text("DELETE FROM public.tenant_memberships WHERE membership_id = :m"), {"m": row["membership_id"]}
        )
        conn.execute(
            sa.text(
                """
                DELETE FROM public.console_users u WHERE u.user_id = :u
                AND NOT EXISTS (SELECT 1 FROM public.tenant_memberships m WHERE m.user_id = u.user_id)
                """
            ),
            {"u": row["user_id"]},
        )
    _record(tenant_id, "team.member_removed", name, {"by": actor.username, "role": row["role"]})
    return {"username": name, "removed": True}


def change_password(
    session: operator_auth.OperatorSession, current: str, new: str, client_ip: str
) -> operator_auth.LoginResult:
    """Checks the current password (with the login page's lockout), then sets the new one.
    Every other session of this user ends, because sessions are tied to the password."""
    import sqlalchemy as sa

    op = lookup_operator(session.username) if session.source == "db" else None
    if op is None:
        raise LookupError("This account's password is set on the server.")
    key = f"{op.username}|{client_ip}"
    if operator_auth._locked_out(key):  # noqa: SLF001
        raise PermissionError("Too many wrong passwords. Try again in 15 minutes.")
    if not operator_auth.verify_password(current, op.password_hash):
        operator_auth._record_failure(key)  # noqa: SLF001
        raise ValueError("The current password is wrong.")
    hashed = operator_auth.hash_password(new)
    with owner_transaction() as conn:
        changed = conn.execute(
            sa.text(
                """
                UPDATE public.console_users SET password_hash = :h, updated_at = now()
                WHERE user_id = :u AND password_hash = :old RETURNING user_id
                """
            ),
            {"h": hashed, "u": op.user_id, "old": op.password_hash},
        ).scalar()
    if changed is None:
        raise ValueError("The password was just changed somewhere else. Sign in again.")
    operator_auth._clear_failures(key)  # noqa: SLF001
    logger.info("Password changed by %r.", op.username)
    return operator_auth.LoginResult(
        op.username, tenant_id=op.tenant_id, role=op.role, source="db", password_hash=hashed
    )
