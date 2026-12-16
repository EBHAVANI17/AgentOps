"""Plan catalog for AgentOps hosted/self-host billing."""

from __future__ import annotations

import os
from dataclasses import dataclass
from typing import Optional


@dataclass(frozen=True)
class Plan:
    code: str
    name: str
    monthly_decision_limit: int
    price_usd: Optional[int]  # None = custom / contact
    stripe_price_env: Optional[str] = None  # env var holding Stripe price id

    def stripe_price_id(self) -> Optional[str]:
        if not self.stripe_price_env:
            return None
        return os.getenv(self.stripe_price_env, "").strip() or None


PLAN_CATALOG: dict[str, Plan] = {
    "developer": Plan(
        code="developer",
        name="Developer",
        monthly_decision_limit=10_000,
        price_usd=0,
    ),
    "pilot": Plan(
        code="pilot",
        name="Pilot",
        monthly_decision_limit=100_000,
        price_usd=99,
        stripe_price_env="STRIPE_PRICE_PILOT",
    ),
    "enterprise": Plan(
        code="enterprise",
        name="Enterprise",
        monthly_decision_limit=1_000_000,
        price_usd=None,
        stripe_price_env="STRIPE_PRICE_ENTERPRISE",
    ),
}


def get_plan(code: str) -> Plan:
    key = (code or "developer").strip().casefold()
    return PLAN_CATALOG.get(key, PLAN_CATALOG["developer"])


def list_plans() -> list[dict]:
    out = []
    for p in PLAN_CATALOG.values():
        out.append(
            {
                "code": p.code,
                "name": p.name,
                "monthly_decision_limit": p.monthly_decision_limit,
                "price_usd": p.price_usd,
                "stripe_configured": bool(p.stripe_price_id()),
            }
        )
    return out
