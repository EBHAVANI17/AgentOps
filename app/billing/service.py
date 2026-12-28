"""Assign plans, read subscription summary, start checkout."""

from __future__ import annotations

import logging
import os
from datetime import datetime, timedelta, timezone
from typing import Any, Optional

from app.billing.plans import get_plan, list_plans

logger = logging.getLogger("agentops.billing")


def stub_enabled() -> bool:
    """Free, immediate plan changes without Stripe: local development and pilots only."""
    return os.getenv("AGENTOPS_BILLING_STUB", "off").strip().lower() in {"1", "true", "yes", "on"}


def stripe_configured() -> bool:
    return bool(os.getenv("STRIPE_SECRET_KEY", "").strip())


def _owner_tx():
    from contextlib import contextmanager
    import sqlalchemy as sa
    from app.db.config import create_migrator_engine

    @contextmanager
    def _cm():
        from app.db.session import set_owner_role

        engine = create_migrator_engine()
        with engine.begin() as conn:
            set_owner_role(conn)
            yield conn

    return _cm()


def assign_plan(
    tenant_id: str,
    plan_code: str,
    *,
    provider: str = "stub",
    status: str = "active",
    stripe_customer_id: Optional[str] = None,
    stripe_subscription_id: Optional[str] = None,
    stripe_price_id: Optional[str] = None,
    current_period_end: Optional[datetime] = None,
) -> dict[str, Any]:
    """Update tenants.plan_code/limit and upsert tenant_subscriptions."""
    import sqlalchemy as sa

    from app.security.tenancy import ensure_tenant

    plan = get_plan(plan_code)
    tid = ensure_tenant(tenant_id)
    period_end = current_period_end or (datetime.now(timezone.utc) + timedelta(days=30))

    with _owner_tx() as conn:
        conn.execute(
            sa.text(
                """
                UPDATE public.tenants
                SET plan_code = :plan, monthly_decision_limit = :lim
                WHERE tenant_id = :t
                """
            ),
            {"plan": plan.code, "lim": plan.monthly_decision_limit, "t": tid},
        )
        conn.execute(
            sa.text(
                """
                INSERT INTO public.tenant_subscriptions (
                    tenant_id, plan_code, status, provider,
                    stripe_customer_id, stripe_subscription_id, stripe_price_id,
                    current_period_end, updated_at
                ) VALUES (
                    :t, :plan, :status, :provider,
                    :cust, :sub, :price, :period, now()
                )
                ON CONFLICT (tenant_id) DO UPDATE SET
                    plan_code = EXCLUDED.plan_code,
                    status = EXCLUDED.status,
                    provider = EXCLUDED.provider,
                    stripe_customer_id = COALESCE(EXCLUDED.stripe_customer_id, public.tenant_subscriptions.stripe_customer_id),
                    stripe_subscription_id = COALESCE(EXCLUDED.stripe_subscription_id, public.tenant_subscriptions.stripe_subscription_id),
                    stripe_price_id = COALESCE(EXCLUDED.stripe_price_id, public.tenant_subscriptions.stripe_price_id),
                    current_period_end = EXCLUDED.current_period_end,
                    updated_at = now()
                """
            ),
            {
                "t": tid,
                "plan": plan.code,
                "status": status,
                "provider": provider,
                "cust": stripe_customer_id,
                "sub": stripe_subscription_id,
                "price": stripe_price_id or plan.stripe_price_id(),
                "period": period_end,
            },
        )
    return get_billing_summary(tid)


def get_billing_summary(tenant_id: str) -> dict[str, Any]:
    import sqlalchemy as sa

    from app.db.session import tenant_session
    from app.usage.meter import month_summary

    plan_code = "developer"
    sub: dict[str, Any] = {
        "plan_code": plan_code,
        "status": "active",
        "provider": "none",
        "stripe_customer_id": None,
        "stripe_subscription_id": None,
        "current_period_end": None,
    }
    try:
        with tenant_session(tenant_id) as session:
            row = session.execute(
                sa.text(
                    """
                    SELECT plan_code, status, provider, stripe_customer_id,
                           stripe_subscription_id, stripe_price_id, current_period_end
                    FROM public.tenant_subscriptions WHERE tenant_id = :t
                    """
                ),
                {"t": tenant_id},
            ).mappings().one_or_none()
            if row:
                sub = {
                    "plan_code": str(row["plan_code"]),
                    "status": str(row["status"]),
                    "provider": str(row["provider"]),
                    "stripe_customer_id": row.get("stripe_customer_id"),
                    "stripe_subscription_id": row.get("stripe_subscription_id"),
                    "stripe_price_id": row.get("stripe_price_id"),
                    "current_period_end": row["current_period_end"].isoformat()
                    if row.get("current_period_end") is not None
                    and hasattr(row["current_period_end"], "isoformat")
                    else row.get("current_period_end"),
                }
                plan_code = sub["plan_code"]
            else:
                trow = session.execute(
                    sa.text("SELECT plan_code FROM public.tenants WHERE tenant_id = :t"),
                    {"t": tenant_id},
                ).mappings().one_or_none()
                if trow and trow.get("plan_code"):
                    plan_code = str(trow["plan_code"])
                    sub["plan_code"] = plan_code
    except Exception:  # noqa: BLE001
        logger.debug("billing summary fallback for %s", tenant_id, exc_info=True)

    plan = get_plan(plan_code)
    usage = month_summary(tenant_id).public()
    return {
        "tenant_id": tenant_id,
        "plan": {
            "code": plan.code,
            "name": plan.name,
            "monthly_decision_limit": plan.monthly_decision_limit,
            "price_usd": plan.price_usd,
        },
        "subscription": sub,
        "usage": usage,
        "plans": list_plans(),
        "stripe_configured": stripe_configured(),
    }


def start_checkout(
    tenant_id: str,
    plan_code: str,
    *,
    success_url: str,
    cancel_url: str,
    created_by: Optional[str] = None,
) -> dict[str, Any]:
    plan = get_plan(plan_code)
    if plan.code == "developer":
        return assign_plan(tenant_id, "developer", provider="stub")

    if not stripe_configured() or not plan.stripe_price_id():
        if not stub_enabled():
            # Without this, any tenant admin could give themselves a paid plan for free.
            raise RuntimeError("Billing is not set up yet. Contact us to change plans.")
        # Local / pilot path: immediate stub upgrade.
        summary = assign_plan(tenant_id, plan.code, provider="stub")
        summary["checkout"] = {
            "mode": "stub",
            "note": "Stripe not configured; plan applied immediately for self-host/pilot.",
            "created_by": created_by,
        }
        return summary

    from app.billing.stripe_api import create_checkout_session

    session = create_checkout_session(
        tenant_id=tenant_id,
        price_id=plan.stripe_price_id() or "",
        success_url=success_url,
        cancel_url=cancel_url,
        plan_code=plan.code,
    )
    return {
        "tenant_id": tenant_id,
        "checkout": {
            "mode": "stripe",
            "url": session["url"],
            "session_id": session["id"],
        },
        "plan": {"code": plan.code, "name": plan.name},
    }
