"""durable public.tenant_quota_buckets (additive; hosted plan step 1 quotas)

ADDITIVE ONLY. Persists token-bucket quota state per tenant so restarts and
multiple API servers share remaining budget. Does NOT modify frozen V3.4.10.

Revision ID: e2e5007
Revises: e2e5006
Create Date: 2026-12-14

"""
from typing import Sequence, Union

from alembic import op


revision: str = "e2e5007"
down_revision: Union[str, Sequence[str], None] = "e2e5006"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE public.tenant_quota_buckets (
            tenant_id          varchar(128) PRIMARY KEY,
            capacity           integer NOT NULL,
            fill_rate_per_sec  double precision NOT NULL,
            current_tokens     double precision NOT NULL,
            last_update        timestamp with time zone NOT NULL,
            updated_at         timestamp with time zone NOT NULL DEFAULT now(),
            CONSTRAINT ck_tenant_quota_capacity CHECK (capacity > 0),
            CONSTRAINT ck_tenant_quota_fill CHECK (fill_rate_per_sec >= 0),
            CONSTRAINT ck_tenant_quota_tokens CHECK (current_tokens >= 0)
        )
        """
    )
    op.execute("ALTER TABLE public.tenant_quota_buckets OWNER TO agentops_db_owner")
    op.execute("ALTER TABLE public.tenant_quota_buckets ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE public.tenant_quota_buckets FORCE ROW LEVEL SECURITY")
    op.execute(
        """
        CREATE POLICY tenant_quota_admin_all
        ON public.tenant_quota_buckets
        FOR ALL
        TO agentops_db_owner
        USING (true)
        WITH CHECK (true)
        """
    )
    op.execute(
        """
        CREATE POLICY tenant_isolation ON public.tenant_quota_buckets
        FOR ALL
        TO agentops_runtime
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
        "GRANT SELECT, INSERT, UPDATE ON public.tenant_quota_buckets TO agentops_runtime"
    )
    op.execute("REVOKE DELETE ON public.tenant_quota_buckets FROM agentops_runtime")


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS public.tenant_quota_buckets")
