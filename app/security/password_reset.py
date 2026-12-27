"""Console password reset for DB operators (optional SMTP + token return)."""

from __future__ import annotations

import hashlib
import logging
import os
import secrets
from datetime import datetime, timedelta, timezone
from typing import Any, Optional

from app.security.operator_auth import MIN_PASSWORD_LENGTH, hash_password

logger = logging.getLogger("agentops.security.password_reset")

DEFAULT_TTL_MINUTES = 60


def _token_hash(raw: str) -> str:
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


# Per hour. Over the limit, the reply is the same generic text and no token is made.
MAX_PER_USER = 5
MAX_PER_IP = 20


def return_token_in_response() -> bool:
    """Local development only: return the reset token in the API body.

    Off by default. When on, anyone who knows a username can reset that account's password,
    so it must never be on in a deployment people can reach.
    """
    return os.getenv("AGENTOPS_PASSWORD_RESET_RETURN_TOKEN", "off").strip().lower() in {
        "1",
        "true",
        "yes",
        "on",
    }


def request_reset(
    username: str, *, ttl_minutes: int = DEFAULT_TTL_MINUTES, client_ip: str = "unknown"
) -> dict[str, Any]:
    """
    Always returns a generic ok payload. If the user exists in Postgres, a token
    is created. Token is included only when AGENTOPS_PASSWORD_RESET_RETURN_TOKEN is on.
    At most MAX_PER_USER requests per username and MAX_PER_IP per IP an hour make a token.
    """
    import sqlalchemy as sa

    from app.db.config import create_migrator_engine
    from app.security.tenancy import lookup_operator

    user = (username or "").strip().casefold()
    generic = {"ok": True, "detail": "If that account exists, a reset token was issued."}
    if not user:
        return generic

    from app import shared_state

    # Count before the lookup, so the limit says nothing about which usernames exist.
    ip_ok, _ = shared_state.throttle(f"pwreset-ip:{client_ip}", MAX_PER_IP, 3600)
    user_ok, _ = shared_state.throttle(f"pwreset-user:{user}", MAX_PER_USER, 3600)
    if not (ip_ok and user_ok):
        logger.warning("password reset throttled")
        return generic

    try:
        op = lookup_operator(user)
    except Exception as exc:  # noqa: BLE001 — no database: same reply, nothing to reset
        logger.warning("password reset lookup failed: %s", type(exc).__name__)
        return generic
    if op is None:
        return generic

    minutes = max(5, min(int(ttl_minutes), 24 * 60))
    raw = secrets.token_urlsafe(32)
    th = _token_hash(raw)
    expires = datetime.now(timezone.utc) + timedelta(minutes=minutes)

    engine = create_migrator_engine()
    from app.db.session import set_owner_role

    with engine.begin() as conn:
        set_owner_role(conn)
        # Invalidate prior open tokens for this user.
        conn.execute(
            sa.text(
                """
                UPDATE public.password_reset_tokens
                SET used_at = now()
                WHERE user_id = :uid AND used_at IS NULL
                """
            ),
            {"uid": str(op.user_id)},
        )
        conn.execute(
            sa.text(
                """
                INSERT INTO public.password_reset_tokens (
                    user_id, username, token_hash, expires_at
                ) VALUES (:uid, :u, :th, :exp)
                """
            ),
            {"uid": str(op.user_id), "u": op.username, "th": th, "exp": expires},
        )

    logger.info("password reset token issued for %s (expires %s)", op.username, expires.isoformat())

    email_status = None
    # Prefer optional email on invite-style accounts later; for now mail goes to
    # AGENTOPS_PASSWORD_RESET_EMAIL_<username> or a single AGENTOPS_PASSWORD_RESET_NOTIFY_EMAIL.
    notify_to = os.getenv(f"AGENTOPS_PASSWORD_RESET_EMAIL_{op.username.upper()}", "").strip()
    if not notify_to:
        notify_to = os.getenv("AGENTOPS_PASSWORD_RESET_NOTIFY_EMAIL", "").strip()
    if notify_to:
        from app.notify.email import public_base_url, send_email

        base = public_base_url()
        email_status = send_email(
            notify_to,
            "AgentOps password reset",
            (
                f"A password reset was requested for AgentOps console user '{op.username}'.\n\n"
                f"Set a new password here (the link works once, until {expires.isoformat()}):\n"
                f"{base}/login?reset={raw}\n\n"
                f"If you didn't ask for this, ignore this email; the password stays the same.\n"
            ),
        )

    if return_token_in_response():
        out = {
            **generic,
            "token": raw,
            "expires_at": expires.isoformat(),
            "username": op.username,
            "note": "Dev/self-host mode returned the token. Turn off "
            "AGENTOPS_PASSWORD_RESET_RETURN_TOKEN when email delivery is configured.",
        }
        if email_status:
            out["email"] = email_status
        return out
    if email_status:
        return {**generic, "email": email_status}
    return generic


def confirm_reset(token: str, new_password: str) -> dict[str, Any]:
    import sqlalchemy as sa

    from app.db.config import create_migrator_engine
    from app.db.session import get_default_session_factory

    if len(new_password) < MIN_PASSWORD_LENGTH:
        raise ValueError(f"Password must be at least {MIN_PASSWORD_LENGTH} characters.")

    th = _token_hash(token.strip())
    session = get_default_session_factory()()
    try:
        with session.begin():
            row = session.execute(
                sa.text("SELECT * FROM public.fn_lookup_password_reset(:h)"),
                {"h": th},
            ).mappings().one_or_none()
    finally:
        session.close()

    if row is None:
        raise LookupError("Reset token not found.")
    if row.get("used_at") is not None:
        raise LookupError("Reset token already used.")
    exp = row["expires_at"]
    if hasattr(exp, "tzinfo") and exp.tzinfo is None:
        exp = exp.replace(tzinfo=timezone.utc)
    if exp < datetime.now(timezone.utc):
        raise LookupError("Reset token expired.")

    hashed = hash_password(new_password)
    engine = create_migrator_engine()
    from app.db.session import set_owner_role

    with engine.begin() as conn:
        set_owner_role(conn)
        updated = conn.execute(
            sa.text(
                """
                UPDATE public.password_reset_tokens
                SET used_at = now()
                WHERE token_hash = :th AND used_at IS NULL AND expires_at > now()
                RETURNING user_id, username
                """
            ),
            {"th": th},
        ).mappings().one_or_none()
        if updated is None:
            raise LookupError("Reset token could not be consumed.")
        conn.execute(
            sa.text(
                """
                UPDATE public.console_users
                SET password_hash = :h, updated_at = now()
                WHERE user_id = :uid
                """
            ),
            {"h": hashed, "uid": str(updated["user_id"])},
        )

    return {"ok": True, "username": str(updated["username"]), "status": "password_updated"}
