"""
Two-step sign-in: a 6-digit code from an authenticator app (TOTP, RFC 6238), for database users.

After the password (or Google) is accepted, a user with two-step on gets a short-lived signed
cookie instead of a session, and a session only once the code is right.

* A code works once: the last used time step is stored, and only a later one is accepted.
* Five wrong codes lock the user's second step for 15 minutes, whatever address they come from.
* The app secret is encrypted with a key derived from AGENTOPS_DASHBOARD_SESSION_SECRET. Changing
  that setting makes authenticator codes stop working; recovery codes still do.
* Ten recovery codes, each good once, are shown when two-step is turned on and stored as hashes.
* If the check can't run (database down), sign-in is refused, never waved through.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import logging
import os
import re
import secrets
import struct
import time
from typing import Any, Optional
from urllib.parse import quote

from app.security import operator_auth
from app.security.google_login import seal, unseal
from app.security.tenancy import ConsoleOperator, lookup_operator, owner_transaction

logger = logging.getLogger("agentops.security.mfa")

COOKIE = "agentops_mfa"
COOKIE_PATH = "/api/v1/console/mfa"
PENDING_SECONDS = 300
STEP = 30
RECOVERY_CODES = 10


class MfaLocked(Exception):
    """Too many wrong codes."""


# ----------------------------------------------------------------- codes
def code_at(secret: bytes, step: int) -> str:
    digest = hmac.new(secret, struct.pack(">Q", step), hashlib.sha1).digest()
    offset = digest[-1] & 15
    return f"{(struct.unpack('>I', digest[offset:offset + 4])[0] & 0x7FFFFFFF) % 1_000_000:06d}"


def _matching_step(secret: bytes, code: str, last_step: int) -> Optional[int]:
    """The time step this code belongs to (now, or one either side for clock drift), if unused."""
    now = int(time.time()) // STEP
    found = None
    for step in (now - 1, now, now + 1):
        if hmac.compare_digest(code_at(secret, step), code) and step > last_step:
            found = step
    return found


def _recovery_hash(code: str) -> str:
    return hashlib.sha256(re.sub(r"[^A-Z2-7]", "", code.upper()).encode("ascii")).hexdigest()


def _new_recovery_codes() -> list[str]:
    raw = (base64.b32encode(secrets.token_bytes(10)).decode()[:12] for _ in range(RECOVERY_CODES))
    return [f"{c[:4]}-{c[4:8]}-{c[8:]}" for c in raw]


# ----------------------------------------------------------------- secret storage
def available() -> bool:
    """Needs a fixed session secret: with a random one, a restart would lock people out."""
    return len(os.getenv("AGENTOPS_DASHBOARD_SESSION_SECRET", "").strip()) >= 32


def _fernet() -> Any:
    from cryptography.fernet import Fernet
    from cryptography.hazmat.primitives.hashes import SHA256
    from cryptography.hazmat.primitives.kdf.hkdf import HKDF

    key = HKDF(algorithm=SHA256(), length=32, salt=None, info=b"agentops-console-mfa-v1").derive(
        operator_auth._session_secret()  # noqa: SLF001
    )
    return Fernet(base64.urlsafe_b64encode(key))


def _decrypt(stored: str) -> Optional[bytes]:
    from cryptography.fernet import InvalidToken

    try:
        return _fernet().decrypt(stored.encode("ascii"))
    except InvalidToken:
        logger.error("Two-step secret can't be read: was AGENTOPS_DASHBOARD_SESSION_SECRET changed?")
        return None


# ----------------------------------------------------------------- state
def _row(conn: Any, user_id: Any, *, lock: bool = False) -> Any:
    import sqlalchemy as sa

    return conn.execute(
        sa.text("SELECT * FROM public.console_mfa WHERE user_id = :u" + (" FOR UPDATE" if lock else "")),
        {"u": user_id},
    ).mappings().one_or_none()


def _user(username: str) -> ConsoleOperator:
    op = lookup_operator(username)
    if op is None:
        raise LookupError("Account not found.")
    return op


def state(username: str) -> dict[str, Any]:
    with owner_transaction() as conn:
        row = _row(conn, _user(username).user_id)
    on = bool(row and row["confirmed_at"])
    return {"enabled": on, "recovery_left": len(row["recovery_hashes"]) if on else 0}


def required(result: operator_auth.LoginResult) -> bool:
    return result.source == "db" and state(result.username or "")["enabled"]


def _check(op: ConsoleOperator, code: str) -> bool:
    """Use up a code (authenticator or recovery) for a user whose two-step is on."""
    import sqlalchemy as sa

    key = f"mfa|{op.username}"
    if operator_auth._locked_out(key):  # noqa: SLF001
        raise MfaLocked("Too many wrong codes. Try again in 15 minutes.")
    digits = re.sub(r"\s", "", code)
    good = False
    with owner_transaction() as conn:
        row = _row(conn, op.user_id, lock=True)
        if row is not None and row["confirmed_at"]:
            if re.fullmatch(r"[0-9]{6}", digits):
                secret = _decrypt(row["secret_enc"])
                step = _matching_step(secret, digits, row["last_step"]) if secret else None
                if step is not None:
                    conn.execute(
                        sa.text("UPDATE public.console_mfa SET last_step = :s WHERE user_id = :u"),
                        {"s": step, "u": op.user_id},
                    )
                    good = True
            elif (hashed := _recovery_hash(digits)) in row["recovery_hashes"]:
                conn.execute(
                    sa.text(
                        "UPDATE public.console_mfa SET recovery_hashes = array_remove(recovery_hashes, :h) "
                        "WHERE user_id = :u"
                    ),
                    {"h": hashed, "u": op.user_id},
                )
                logger.warning("Recovery code used by %r.", op.username)
                good = True
    if good:
        operator_auth._clear_failures(key)  # noqa: SLF001
    else:
        operator_auth._record_failure(key)  # noqa: SLF001
    return good


# ----------------------------------------------------------------- signing in
def pending_cookie(result: operator_auth.LoginResult) -> str:
    """Proof that the first step was passed, tied to the current password."""
    fingerprint = operator_auth._fingerprint(result.password_hash or "")  # noqa: SLF001
    return seal("mfa", {"u": result.username, "fp": fingerprint}, PENDING_SECONDS)


def finish_sign_in(cookie: Optional[str], code: str) -> operator_auth.LoginResult:
    data = unseal("mfa", cookie)
    op = lookup_operator(str(data["u"])) if data else None
    if (
        not data
        or op is None
        or not hmac.compare_digest(str(data["fp"]), operator_auth._fingerprint(op.password_hash))  # noqa: SLF001
    ):
        raise LookupError("That took too long. Sign in again.")
    if not _check(op, code):
        raise ValueError("That code isn't right. Use the newest one from your app.")
    return operator_auth.LoginResult(
        op.username, tenant_id=op.tenant_id, role=op.role, source="db", password_hash=op.password_hash
    )


# ----------------------------------------------------------------- turning it on and off
def needs_password(username: str) -> bool:
    """False for accounts made with Google, which have no password anyone knows."""
    from app.security import google_login

    found = google_login.linked(username)
    return not (found and found["created_account"])


def setup(username: str, password: str, client_ip: str) -> dict[str, str]:
    """Start: a new secret, as text and as a QR code. Nothing changes until enable()."""
    import segno
    import sqlalchemy as sa

    if not available():
        raise LookupError("Two-step sign-in needs AGENTOPS_DASHBOARD_SESSION_SECRET (32+ characters) on the server.")
    op = _user(username)
    if needs_password(op.username):
        key = f"{op.username}|{client_ip}"
        if operator_auth._locked_out(key):  # noqa: SLF001
            raise MfaLocked("Too many wrong passwords. Try again in 15 minutes.")
        if not operator_auth.verify_password(password, op.password_hash):
            operator_auth._record_failure(key)  # noqa: SLF001
            raise ValueError("The password is wrong.")
    secret = secrets.token_bytes(20)
    with owner_transaction() as conn:
        saved = conn.execute(
            sa.text(
                """
                INSERT INTO public.console_mfa (user_id, secret_enc) VALUES (:u, :s)
                ON CONFLICT (user_id) DO UPDATE SET secret_enc = EXCLUDED.secret_enc, created_at = now()
                  WHERE console_mfa.confirmed_at IS NULL
                RETURNING user_id
                """
            ),
            {"u": op.user_id, "s": _fernet().encrypt(secret).decode("ascii")},
        ).scalar()
    if saved is None:
        raise ValueError("Two-step sign-in is already on.")
    text = base64.b32encode(secret).decode("ascii")
    uri = f"otpauth://totp/AgentOps:{quote(op.username)}?secret={text}&issuer=AgentOps"
    qr = segno.make(uri, error="m", micro=False).svg_data_uri(scale=5, border=3, dark="#0b2545", light="#ffffff")
    return {"secret": " ".join(text[i:i + 4] for i in range(0, len(text), 4)), "qr": qr}


def enable(username: str, code: str) -> list[str]:
    """Finish: a right code proves the app is set up. Returns the recovery codes, shown once."""
    import sqlalchemy as sa

    op = _user(username)
    key = f"mfa|{op.username}"
    if operator_auth._locked_out(key):  # noqa: SLF001
        raise MfaLocked("Too many wrong codes. Try again in 15 minutes.")
    codes = _new_recovery_codes()
    with owner_transaction() as conn:
        row = _row(conn, op.user_id, lock=True)
        if row is None:
            raise LookupError("Start the set-up again.")
        if row["confirmed_at"]:
            raise LookupError("Two-step sign-in is already on.")
        secret = _decrypt(row["secret_enc"])
        step = _matching_step(secret, re.sub(r"\s", "", code), 0) if secret else None
        if step is not None:
            conn.execute(
                sa.text(
                    """
                    UPDATE public.console_mfa
                    SET confirmed_at = now(), last_step = :s, recovery_hashes = :r WHERE user_id = :u
                    """
                ),
                {"s": step, "r": [_recovery_hash(c) for c in codes], "u": op.user_id},
            )
    if step is None:
        operator_auth._record_failure(key)  # noqa: SLF001
        raise ValueError("That code isn't right. Check your phone's clock, then use the newest code.")
    operator_auth._clear_failures(key)  # noqa: SLF001
    _record(op, "team.two_step_on")
    return codes


def disable(username: str, code: str) -> None:
    """Turning it off takes a code too, so an unlocked computer isn't enough."""
    import sqlalchemy as sa

    op = _user(username)
    if not _check(op, code):
        raise ValueError("That code isn't right.")
    with owner_transaction() as conn:
        conn.execute(sa.text("DELETE FROM public.console_mfa WHERE user_id = :u"), {"u": op.user_id})
    _record(op, "team.two_step_off")


def _record(op: ConsoleOperator, event: str) -> None:
    from app.audit import chain

    chain.append(op.tenant_id, event, op.username, {"by": op.username})
