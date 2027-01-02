"""Tenant invites: create, list, revoke, accept (hosted plan MVP)."""

from __future__ import annotations

import hashlib
import logging
import secrets
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Any, Optional
from uuid import UUID

from app.security.operator_auth import MIN_PASSWORD_LENGTH, hash_password
from app.security.tenancy import ROLES, _valid_role, _valid_username, insert_console_user, owner_transaction

logger = logging.getLogger("agentops.security.invites")

DEFAULT_TTL_HOURS = 72


def _token_hash(raw: str) -> str:
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def join_path(token: str) -> str:
    """The page an invited person opens. The token sits after '#', which browsers never send to
    a server, so it stays out of access logs and referrers."""
    return f"/join#{token}"


def claim_invite(conn: Any, token: str, username: Optional[str] = None) -> Any:
    """Use up an open invite inside the caller's transaction; the caller then adds the account."""
    import sqlalchemy as sa

    invite = conn.execute(
        sa.text(
            """
            UPDATE public.tenant_invites
            SET accepted_at = now(), accepted_username = :u
            WHERE token_hash = :th
              AND accepted_at IS NULL AND revoked_at IS NULL
              AND expires_at > now()
            RETURNING invite_id, tenant_id, role
            """
        ),
        {"th": _token_hash(token.strip()), "u": username},
    ).mappings().one_or_none()
    if invite is None:
        raise LookupError("Invite could not be accepted (already used or expired).")
    return invite


def _row_public(row: Any, *, include_token: bool = False, token: Optional[str] = None) -> dict[str, Any]:
    out = {
        "invite_id": str(row["invite_id"]),
        "tenant_id": str(row["tenant_id"]),
        "role": str(row["role"]),
        "email": row.get("email"),
        "created_by": row.get("created_by"),
        "created_at": row["created_at"].isoformat() if hasattr(row["created_at"], "isoformat") else row.get("created_at"),
        "expires_at": row["expires_at"].isoformat() if hasattr(row["expires_at"], "isoformat") else row.get("expires_at"),
        "accepted_at": (
            row["accepted_at"].isoformat()
            if row.get("accepted_at") is not None and hasattr(row["accepted_at"], "isoformat")
            else row.get("accepted_at")
        ),
        "revoked_at": (
            row["revoked_at"].isoformat()
            if row.get("revoked_at") is not None and hasattr(row["revoked_at"], "isoformat")
            else row.get("revoked_at")
        ),
        "accepted_username": row.get("accepted_username"),
        "status": _status(row),
    }
    if include_token and token:
        out["token"] = token
        out["note"] = "Store this token now; it is not shown again."
    return out


def _status(row: Any) -> str:
    if row.get("revoked_at") is not None:
        return "revoked"
    if row.get("accepted_at") is not None:
        return "accepted"
    exp = row.get("expires_at")
    if exp is not None:
        now = datetime.now(timezone.utc)
        if hasattr(exp, "tzinfo") and exp.tzinfo is None:
            exp = exp.replace(tzinfo=timezone.utc)
        if exp < now:
            return "expired"
    return "open"


@dataclass(frozen=True)
class CreatedInvite:
    invite_id: UUID
    tenant_id: str
    role: str
    token: str
    expires_at: datetime
    email: Optional[str]


def create_invite(
    tenant_id: str,
    *,
    role: str = "reviewer",
    email: Optional[str] = None,
    created_by: Optional[str] = None,
    ttl_hours: int = DEFAULT_TTL_HOURS,
) -> CreatedInvite:
    import sqlalchemy as sa

    from app.db.session import tenant_session
    from app.security.tenancy import ensure_tenant

    tid = ensure_tenant(tenant_id)
    role_v = _valid_role(role)
    hours = max(1, min(int(ttl_hours), 24 * 30))
    raw = secrets.token_urlsafe(32)
    th = _token_hash(raw)
    expires = datetime.now(timezone.utc) + timedelta(hours=hours)
    email_v = (email or "").strip()[:320] or None

    with tenant_session(tid) as session:
        row = session.execute(
            sa.text(
                """
                INSERT INTO public.tenant_invites (
                    tenant_id, role, email, token_hash, created_by, expires_at
                ) VALUES (:t, :role, :email, :th, :by, :exp)
                RETURNING invite_id, tenant_id, role, email, expires_at
                """
            ),
            {
                "t": tid,
                "role": role_v,
                "email": email_v,
                "th": th,
                "by": (created_by or "")[:64] or None,
                "exp": expires,
            },
        ).mappings().one()

    created = CreatedInvite(
        invite_id=UUID(str(row["invite_id"])),
        tenant_id=str(row["tenant_id"]),
        role=str(row["role"]),
        token=raw,
        expires_at=expires,
        email=email_v,
    )
    if email_v:
        try:
            from app.notify.email import public_base_url, send_email

            base = public_base_url()
            send_email(
                email_v,
                f"You're invited to AgentOps ({tid})",
                (
                    f"You were invited to the AgentOps workspace '{tid}' as {role_v}.\n\n"
                    f"Open this link to choose your sign-in:\n{base}{join_path(raw)}\n\n"
                    f"It works once and expires on {expires:%d %B %Y at %H:%M} UTC.\n"
                    "If you didn't expect this, ignore this email.\n"
                ),
            )
        except Exception:  # noqa: BLE001
            logger.exception("invite email failed")
    return created


def list_invites(tenant_id: str, *, include_closed: bool = False) -> list[dict[str, Any]]:
    import sqlalchemy as sa

    from app.db.session import tenant_session

    sql = """
        SELECT invite_id, tenant_id, role, email, created_by, created_at,
               expires_at, accepted_at, revoked_at, accepted_username
        FROM public.tenant_invites
        WHERE tenant_id = :t
    """
    if not include_closed:
        sql += " AND accepted_at IS NULL AND revoked_at IS NULL AND expires_at > now()"
    sql += " ORDER BY created_at DESC LIMIT 200"

    with tenant_session(tenant_id) as session:
        rows = session.execute(sa.text(sql), {"t": tenant_id}).mappings().all()
    return [_row_public(r) for r in rows]


def revoke_invite(tenant_id: str, invite_id: str) -> bool:
    import sqlalchemy as sa

    from app.db.session import tenant_session

    with tenant_session(tenant_id) as session:
        result = session.execute(
            sa.text(
                """
                UPDATE public.tenant_invites
                SET revoked_at = now()
                WHERE tenant_id = :t AND invite_id = CAST(:id AS uuid)
                  AND accepted_at IS NULL AND revoked_at IS NULL
                """
            ),
            {"t": tenant_id, "id": invite_id},
        )
        return int(result.rowcount or 0) > 0


def preview_invite(token: str) -> dict[str, Any]:
    """Public: show tenant + role if token is still open (no secrets)."""
    import sqlalchemy as sa

    from app.db.session import get_default_session_factory

    th = _token_hash(token.strip())
    session = get_default_session_factory()()
    try:
        with session.begin():
            row = session.execute(
                sa.text("SELECT * FROM public.fn_lookup_tenant_invite(:h)"),
                {"h": th},
            ).mappings().one_or_none()
    finally:
        session.close()
    if row is None:
        raise LookupError("Invite not found.")
    status = _status(row)
    if status != "open":
        raise LookupError(f"Invite is {status}.")
    if str(row.get("tenant_status") or "") != "active":
        raise LookupError("Tenant is not active.")
    return {
        "tenant_id": str(row["tenant_id"]),
        "role": str(row["role"]),
        "email": row.get("email"),
        "expires_at": row["expires_at"].isoformat()
        if hasattr(row["expires_at"], "isoformat")
        else row.get("expires_at"),
        "status": "open",
    }


def accept_invite(token: str, username: str, password: str) -> dict[str, Any]:
    """Consume an open invite and create a NEW console user in its tenant."""
    if len(password) < MIN_PASSWORD_LENGTH:
        raise ValueError(f"Password must be at least {MIN_PASSWORD_LENGTH} characters.")
    name = _valid_username(username)
    preview = preview_invite(token)
    hashed = hash_password(password)

    # One transaction: the invite is used up only if the account is created, and an existing
    # username is refused (an invite must never reset someone else's password).
    with owner_transaction() as conn:
        invite = claim_invite(conn, token, name)
        if insert_console_user(conn, name, hashed, tenant_id=invite["tenant_id"], role=invite["role"]) is None:
            raise ValueError("That username is already taken.")

    return {
        "username": name,
        "tenant_id": preview["tenant_id"],
        "role": preview["role"],
        "invite_id": str(invite["invite_id"]),
        "status": "accepted",
    }
