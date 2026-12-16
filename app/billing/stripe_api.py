"""Minimal Stripe REST helpers via httpx (no stripe SDK dependency)."""

from __future__ import annotations

import hashlib
import hmac
import logging
import os
import time
from typing import Any
from urllib.parse import urlencode

import httpx

logger = logging.getLogger("agentops.billing.stripe")

STRIPE_API = "https://api.stripe.com/v1"


def _secret() -> str:
    key = os.getenv("STRIPE_SECRET_KEY", "").strip()
    if not key:
        raise RuntimeError("STRIPE_SECRET_KEY is not set")
    return key


def create_checkout_session(
    *,
    tenant_id: str,
    price_id: str,
    success_url: str,
    cancel_url: str,
    plan_code: str,
) -> dict[str, Any]:
    data = {
        "mode": "subscription",
        "success_url": success_url,
        "cancel_url": cancel_url,
        "line_items[0][price]": price_id,
        "line_items[0][quantity]": "1",
        "client_reference_id": tenant_id,
        "metadata[tenant_id]": tenant_id,
        "metadata[plan_code]": plan_code,
        "subscription_data[metadata][tenant_id]": tenant_id,
        "subscription_data[metadata][plan_code]": plan_code,
    }
    with httpx.Client(timeout=30.0) as client:
        resp = client.post(
            f"{STRIPE_API}/checkout/sessions",
            content=urlencode(data),
            headers={
                "Authorization": f"Bearer {_secret()}",
                "Content-Type": "application/x-www-form-urlencoded",
            },
        )
    if resp.status_code >= 400:
        logger.error("Stripe checkout error: %s %s", resp.status_code, resp.text[:500])
        raise RuntimeError(f"Stripe checkout failed ({resp.status_code})")
    body = resp.json()
    return {"id": body["id"], "url": body["url"]}


def verify_webhook_signature(payload: bytes, sig_header: str) -> bool:
    secret = os.getenv("STRIPE_WEBHOOK_SECRET", "").strip()
    if not secret:
        # Reject if webhook secret not configured (safer than accepting all).
        return False
    try:
        parts = dict(p.split("=", 1) for p in sig_header.split(",") if "=" in p)
        timestamp = parts.get("t", "")
        signatures = [v for k, v in parts.items() if k == "v1"]
        if not timestamp or not signatures:
            return False
        if abs(time.time() - int(timestamp)) > 300:
            return False
        signed = f"{timestamp}.".encode("utf-8") + payload
        expected = hmac.new(secret.encode("utf-8"), signed, hashlib.sha256).hexdigest()
        return any(hmac.compare_digest(expected, s) for s in signatures)
    except Exception:  # noqa: BLE001
        return False


def handle_checkout_completed(event: dict[str, Any]) -> dict[str, Any] | None:
    from app.billing.service import assign_plan

    obj = (event.get("data") or {}).get("object") or {}
    tenant_id = (obj.get("client_reference_id") or (obj.get("metadata") or {}).get("tenant_id") or "").strip()
    plan_code = ((obj.get("metadata") or {}).get("plan_code") or "pilot").strip()
    if not tenant_id:
        logger.warning("Stripe checkout.session.completed missing tenant_id")
        return None
    return assign_plan(
        tenant_id,
        plan_code,
        provider="stripe",
        status="active",
        stripe_customer_id=obj.get("customer"),
        stripe_subscription_id=obj.get("subscription"),
    )


def handle_subscription_updated(event: dict[str, Any]) -> dict[str, Any] | None:
    from app.billing.service import assign_plan

    obj = (event.get("data") or {}).get("object") or {}
    meta = obj.get("metadata") or {}
    tenant_id = (meta.get("tenant_id") or "").strip()
    plan_code = (meta.get("plan_code") or "pilot").strip()
    if not tenant_id:
        return None
    status_map = {
        "active": "active",
        "trialing": "trialing",
        "past_due": "past_due",
        "canceled": "canceled",
        "unpaid": "past_due",
        "incomplete": "incomplete",
    }
    st = status_map.get(str(obj.get("status") or ""), "active")
    period_end = None
    if obj.get("current_period_end"):
        from datetime import datetime, timezone

        period_end = datetime.fromtimestamp(int(obj["current_period_end"]), tz=timezone.utc)
    return assign_plan(
        tenant_id,
        plan_code if st != "canceled" else "developer",
        provider="stripe",
        status=st if st != "canceled" else "canceled",
        stripe_customer_id=obj.get("customer"),
        stripe_subscription_id=obj.get("id"),
        current_period_end=period_end,
    )
