"""Transactional email via SMTP (optional). Logs when not configured."""

from __future__ import annotations

import logging
import os
import smtplib
from email.message import EmailMessage
from typing import Optional

logger = logging.getLogger("agentops.notify.email")


def email_configured() -> bool:
    return bool(os.getenv("AGENTOPS_SMTP_HOST", "").strip())


def _from_addr() -> str:
    return os.getenv("AGENTOPS_SMTP_FROM", "noreply@agentops.local").strip()


def send_email(
    to: str,
    subject: str,
    body_text: str,
    *,
    body_html: Optional[str] = None,
) -> dict[str, str]:
    to_addr = (to or "").strip()
    if not to_addr or "@" not in to_addr:
        return {"status": "skipped", "reason": "invalid_recipient"}

    if not email_configured():
        logger.info(
            "email stub to=%s subject=%r body=%s",
            to_addr,
            subject,
            body_text[:500],
        )
        return {"status": "stubbed", "to": to_addr}

    host = os.getenv("AGENTOPS_SMTP_HOST", "").strip()
    port = int(os.getenv("AGENTOPS_SMTP_PORT", "587") or 587)
    user = os.getenv("AGENTOPS_SMTP_USER", "").strip()
    password = os.getenv("AGENTOPS_SMTP_PASSWORD", "")
    use_tls = os.getenv("AGENTOPS_SMTP_TLS", "on").strip().lower() not in {
        "0",
        "false",
        "no",
        "off",
    }

    msg = EmailMessage()
    msg["From"] = _from_addr()
    msg["To"] = to_addr
    msg["Subject"] = subject
    msg.set_content(body_text)
    if body_html:
        msg.add_alternative(body_html, subtype="html")

    try:
        with smtplib.SMTP(host, port, timeout=20) as smtp:
            if use_tls:
                smtp.starttls()
            if user:
                smtp.login(user, password)
            smtp.send_message(msg)
        logger.info("email sent to=%s subject=%r", to_addr, subject)
        return {"status": "sent", "to": to_addr}
    except Exception as exc:  # noqa: BLE001
        logger.exception("email send failed to=%s", to_addr)
        return {"status": "error", "to": to_addr, "detail": type(exc).__name__}


def public_base_url() -> str:
    # Render supplies RENDER_EXTERNAL_URL itself. An empty setting counts as unset.
    value = os.getenv("AGENTOPS_PUBLIC_URL", "").strip() or os.getenv("RENDER_EXTERNAL_URL", "").strip()
    return (value or "http://127.0.0.1:8010").rstrip("/")
