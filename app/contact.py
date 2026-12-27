"""The landing page's "Talk to us" form.

Off until the owner says where messages go:
  AGENTOPS_CONTACT_EMAIL        one or more addresses (comma-separated). Needs AGENTOPS_SMTP_HOST.
  AGENTOPS_CONTACT_WEBHOOK_URL  POSTs the message as JSON (a CRM, Slack incoming webhook, Zapier).

Nothing is stored. Limits: 5 messages an hour per IP and 200 a day overall. A hidden field
catches simple bots: when it is filled in, the reply looks the same but nothing is sent.
"""

from __future__ import annotations

import logging
import os
import re
from typing import Any

from pydantic import BaseModel, Field, field_validator

logger = logging.getLogger("agentops.contact")

PER_IP_PER_HOUR = 5
PER_DAY = 200
_EMAIL_RE = re.compile(r"^[^@\s<>]+@[^@\s<>]+\.[^@\s<>]+$")


class ContactRequest(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    email: str = Field(min_length=3, max_length=200)
    company: str = Field(default="", max_length=200)
    message: str = Field(default="", max_length=2000)
    website: str = Field(default="", max_length=200)  # hidden: people leave it empty

    @field_validator("email")
    @classmethod
    def _email(cls, value: str) -> str:
        value = value.strip()
        if not _EMAIL_RE.match(value):
            raise ValueError("Enter a valid email address.")
        return value

    @field_validator("name", "company", "message")
    @classmethod
    def _strip(cls, value: str) -> str:
        return value.strip()


def recipients() -> list[str]:
    raw = os.getenv("AGENTOPS_CONTACT_EMAIL", "")
    return [a.strip() for a in raw.split(",") if _EMAIL_RE.match(a.strip())]


def webhook_url() -> str:
    return os.getenv("AGENTOPS_CONTACT_WEBHOOK_URL", "").strip()


def enabled() -> bool:
    from app.notify.email import email_configured

    return bool(webhook_url()) or (bool(recipients()) and email_configured())


def _one_line(text: str) -> str:
    return " ".join(text.split())


def submit(req: ContactRequest) -> dict[str, Any]:
    """Sends the message. Returns {"ok": True}; raises RuntimeError when nothing could be sent."""
    if req.website.strip():
        logger.info("contact form: hidden field filled in; dropped")
        return {"ok": True}
    name, company = _one_line(req.name), _one_line(req.company)
    sent = False
    if recipients():
        from app.notify.email import send_email

        subject = f"AgentOps enquiry from {name}" + (f" ({company})" if company else "")
        body = (
            f"Name:    {name}\nEmail:   {req.email}\nCompany: {company or '-'}\n\n"
            f"{req.message or '(no message)'}\n\n"
            "Sent from the AgentOps website contact form. Reply to the address above."
        )
        results = [send_email(to, subject, body).get("status") for to in recipients()]
        sent = sent or any(r in {"sent", "stubbed"} for r in results)
    url = webhook_url()
    if url:
        import httpx

        payload = {"event": "contact.submitted", "name": name, "email": req.email,
                   "company": company, "message": req.message,
                   "text": f"New AgentOps enquiry: {name} <{req.email}>" + (f", {company}" if company else "")}
        try:
            with httpx.Client(timeout=10.0, follow_redirects=False) as client:
                resp = client.post(url, json=payload)
            sent = sent or resp.is_success
            if not resp.is_success:
                logger.warning("contact webhook HTTP %s", resp.status_code)
        except Exception as exc:  # noqa: BLE001
            logger.warning("contact webhook failed: %s", type(exc).__name__)
    if not sent:
        raise RuntimeError("The message could not be sent. Please email us instead.")
    return {"ok": True}
