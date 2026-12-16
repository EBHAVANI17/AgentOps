"""tenant_subscriptions (additive; hosted plan step 5 billing MVP)

ADDITIVE ONLY. Tracks plan subscription state per tenant. Stripe ids optional;
local stub upgrades work without a payment provider.

Revision ID: e2e5015
Revises: e2e5014
Create Date: 2026-12-14

"""
from typing import Sequence, Union

from alembic import op


revision: str = "e2e5015"
down_revision: Union[str, Sequence[str], None] = "e2e5014"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE public.tenant_subscriptions (
            tenant_id              varchar(128) PRIMARY KEY
                REFERENCES public.tenants(tenant_id) ON DELETE CASCADE,
            plan_code              varchar(64) NOT NULL DEFAULT 'developer',
            status                 varchar(32) NOT NULL DEFAULT 'active',
            provider               varchar(32) NOT NULL DEFAULT 'stub',
            stripe_customer_id     varchar(128),
            stripe_subscription_id varchar(128),
            stripe_price_id        varchar(128),
            current_period_end     timestamp with time zone,
            updated_at             timestamp with time zone NOT NULL DEFAULT now(),
            created_at             timestamp with time zone NOT NULL DEFAULT now(),
            CONSTRAINT ck_tenant_subscriptions_status
                CHECK (status IN ('active', 'trialing', 'past_due', 'canceled', 'incomplete'))
        )
        """
    )
    op.execute("ALTER TABLE public.tenant_subscriptions OWNER TO agentops_db_owner")
    op.execute("ALTER TABLE public.tenant_subscriptions ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE public.tenant_subscriptions FORCE ROW LEVEL SECURITY")
    op.execute(
        """
        CREATE POLICY tenant_subscriptions_admin_all
        ON public.tenant_subscriptions FOR ALL TO agentops_db_owner
        USING (true) WITH CHECK (true)
        """
    )
    op.execute(
        """
        CREATE POLICY tenant_isolation ON public.tenant_subscriptions
        FOR ALL TO agentops_runtime
        USING (
            tenant_id = current_setting('app.tenant_id', true)
            AND tenant_id = current_setting('agentops.authenticated_tenant', true)
        )
        WITH CHECK (
            tenant_id = current_setting('app.tenant_id', true)
            AND tenant_id = current_setting('agentops.authenticated_tenant', true)
        )
        """
    )
    op.execute(
        "GRANT SELECT, INSERT, UPDATE ON public.tenant_subscriptions TO agentops_runtime"
    )
    op.execute("REVOKE DELETE ON public.tenant_subscriptions FROM agentops_runtime")


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS public.tenant_subscriptions")
