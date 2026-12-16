"""persistent public.approval_grants (additive; slice persistent ApprovalGrantStore)

ADDITIVE ONLY. Stores verified app-level VerifiedApprovalGrant hand-off
between production /approve and workers (multi-worker safe). NOT frozen.

Revision ID: e2e5004
Revises: e2e5002
Create Date: 2026-11-30

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "e2e5004"
down_revision: Union[str, Sequence[str], None] = "e2e5002"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute("""
        CREATE TABLE public.approval_grants (
            approval_id   text PRIMARY KEY,
            tenant_id     varchar(128) NOT NULL,
            agent_id      varchar(128) NOT NULL,
            tool_name     varchar(128) NOT NULL,
            tool_version  varchar(128) NOT NULL,
            execution_id  varchar(128) NOT NULL,
            approved_by   varchar(128) NOT NULL,
            expires_at    timestamp with time zone NOT NULL,
            consumed      boolean NOT NULL DEFAULT false,
            created_at    timestamp with time zone NOT NULL DEFAULT now()
        )
    """)
    op.execute("CREATE INDEX ix_approval_grants_tenant ON public.approval_grants (tenant_id)")
    op.execute("ALTER TABLE public.approval_grants ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE public.approval_grants FORCE ROW LEVEL SECURITY")
    op.execute("""
        CREATE POLICY tenant_isolation ON public.approval_grants
        USING (tenant_id = current_setting('app.tenant_id', true) AND tenant_id = current_setting('agentops.authenticated_tenant', true))
        WITH CHECK (tenant_id = current_setting('app.tenant_id', true) AND tenant_id = current_setting('agentops.authenticated_tenant', true))
    """)
    op.execute("ALTER TABLE public.approval_grants OWNER TO agentops_db_owner")
    op.execute("GRANT SELECT, INSERT, UPDATE ON public.approval_grants TO agentops_runtime")


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS public.approval_grants")

