"""usage_daily_counters + tenant plan fields (additive; hosted plan step 4)

ADDITIVE ONLY. Per-tenant per-day decision meters for plan limits and billing
prep. Env AGENTOPS_DEFAULT_MONTHLY_DECISIONS remains the default allowance.

Revision ID: e2e5011
Revises: e2e5010
Create Date: 2026-12-14

"""
from typing import Sequence, Union

from alembic import op


revision: str = "e2e5011"
down_revision: Union[str, Sequence[str], None] = "e2e5010"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute(
        """
        ALTER TABLE public.tenants
            ADD COLUMN IF NOT EXISTS plan_code varchar(64) NOT NULL DEFAULT 'developer',
            ADD COLUMN IF NOT EXISTS monthly_decision_limit integer
        """
    )
    op.execute(
        """
        ALTER TABLE public.tenants
            DROP CONSTRAINT IF EXISTS ck_tenants_monthly_decision_limit
        """
    )
    op.execute(
        """
        ALTER TABLE public.tenants
            ADD CONSTRAINT ck_tenants_monthly_decision_limit
            CHECK (monthly_decision_limit IS NULL OR monthly_decision_limit >= 0)
        """
    )

    op.execute(
        """
        CREATE TABLE public.usage_daily_counters (
            tenant_id       varchar(128) NOT NULL,
            usage_day       date NOT NULL,
            decision_count  integer NOT NULL DEFAULT 0,
            allow_count     integer NOT NULL DEFAULT 0,
            deny_count      integer NOT NULL DEFAULT 0,
            pending_count   integer NOT NULL DEFAULT 0,
            updated_at      timestamp with time zone NOT NULL DEFAULT now(),
            PRIMARY KEY (tenant_id, usage_day),
            CONSTRAINT ck_usage_daily_nonneg CHECK (
                decision_count >= 0
                AND allow_count >= 0
                AND deny_count >= 0
                AND pending_count >= 0
            )
        )
        """
    )
    op.execute(
        "CREATE INDEX ix_usage_daily_tenant_day "
        "ON public.usage_daily_counters (tenant_id, usage_day DESC)"
    )
    op.execute("ALTER TABLE public.usage_daily_counters OWNER TO agentops_db_owner")
    op.execute("ALTER TABLE public.usage_daily_counters ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE public.usage_daily_counters FORCE ROW LEVEL SECURITY")
    op.execute(
        """
        CREATE POLICY usage_daily_counters_admin_all
        ON public.usage_daily_counters FOR ALL TO agentops_db_owner
        USING (true) WITH CHECK (true)
        """
    )
    op.execute(
        """
        CREATE POLICY tenant_isolation ON public.usage_daily_counters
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
        "GRANT SELECT, INSERT, UPDATE ON public.usage_daily_counters TO agentops_runtime"
    )
    op.execute("REVOKE DELETE ON public.usage_daily_counters FROM agentops_runtime")


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS public.usage_daily_counters")
    op.execute(
        "ALTER TABLE public.tenants DROP CONSTRAINT IF EXISTS ck_tenants_monthly_decision_limit"
    )
    op.execute("ALTER TABLE public.tenants DROP COLUMN IF EXISTS monthly_decision_limit")
    op.execute("ALTER TABLE public.tenants DROP COLUMN IF EXISTS plan_code")
