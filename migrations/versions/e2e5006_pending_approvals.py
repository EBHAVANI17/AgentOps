"""durable public.pending_approvals (additive; hosted plan step 1 remainder)

ADDITIVE ONLY. Persists paused live/guard approval runs (quorum + resume
snapshot) so restarts and multiple API servers share the inbox. Does NOT
modify frozen V3.4.10 / SQL Rev 1.10. Quotas remain in-memory.

Revision ID: e2e5006
Revises: e2e5005
Create Date: 2026-12-14

"""
from typing import Sequence, Union

from alembic import op


revision: str = "e2e5006"
down_revision: Union[str, Sequence[str], None] = "e2e5005"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE public.pending_approvals (
            approval_id       text PRIMARY KEY,
            tenant_id         varchar(128) NOT NULL,
            run_id            varchar(64) NOT NULL,
            agent_id          varchar(128) NOT NULL,
            action            varchar(120) NOT NULL,
            resource          varchar(200) NOT NULL DEFAULT '',
            tool_name         varchar(128) NOT NULL,
            tool_version      varchar(32) NOT NULL DEFAULT '1.0.0',
            risk_tier         varchar(32) NOT NULL DEFAULT 'HIGH',
            args_digest       varchar(64) NOT NULL,
            nonce             varchar(64) NOT NULL,
            required_quorum   integer NOT NULL DEFAULT 2,
            status            varchar(16) NOT NULL DEFAULT 'PENDING',
            signatures        jsonb NOT NULL DEFAULT '{}'::jsonb,
            rejected_by       varchar(128),
            scrubbed_payload  text NOT NULL DEFAULT '',
            snapshot          jsonb NOT NULL DEFAULT '{}'::jsonb,
            created_at        timestamp with time zone NOT NULL DEFAULT now(),
            expires_at        timestamp with time zone NOT NULL,
            updated_at        timestamp with time zone NOT NULL DEFAULT now(),
            CONSTRAINT ck_pending_approvals_status
                CHECK (status IN ('PENDING', 'APPROVED', 'REJECTED', 'EXPIRED')),
            CONSTRAINT uq_pending_approvals_tenant_nonce UNIQUE (tenant_id, nonce)
        )
        """
    )
    op.execute(
        "CREATE INDEX ix_pending_approvals_tenant_status "
        "ON public.pending_approvals (tenant_id, status)"
    )
    op.execute(
        "CREATE INDEX ix_pending_approvals_expires "
        "ON public.pending_approvals (expires_at)"
    )
    op.execute("ALTER TABLE public.pending_approvals OWNER TO agentops_db_owner")
    op.execute("ALTER TABLE public.pending_approvals ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE public.pending_approvals FORCE ROW LEVEL SECURITY")
    op.execute(
        """
        CREATE POLICY pending_approvals_admin_all
        ON public.pending_approvals
        FOR ALL
        TO agentops_db_owner
        USING (true)
        WITH CHECK (true)
        """
    )
    op.execute(
        """
        CREATE POLICY tenant_isolation ON public.pending_approvals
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
        "GRANT SELECT, INSERT, UPDATE, DELETE ON public.pending_approvals TO agentops_runtime"
    )

    op.execute(
        """
        CREATE OR REPLACE FUNCTION public.fn_get_pending_approval(p_approval_id text)
        RETURNS SETOF public.pending_approvals
        LANGUAGE sql
        STABLE
        SECURITY DEFINER
        SET search_path = public, pg_temp
        AS $$
            SELECT * FROM public.pending_approvals
            WHERE approval_id = p_approval_id
            LIMIT 1;
        $$
        """
    )
    op.execute(
        "ALTER FUNCTION public.fn_get_pending_approval(text) OWNER TO agentops_db_owner"
    )
    op.execute(
        "REVOKE ALL ON FUNCTION public.fn_get_pending_approval(text) FROM PUBLIC"
    )
    op.execute(
        "GRANT EXECUTE ON FUNCTION public.fn_get_pending_approval(text) TO agentops_runtime"
    )


def downgrade() -> None:
    op.execute("DROP FUNCTION IF EXISTS public.fn_get_pending_approval(text)")
    op.execute("DROP TABLE IF EXISTS public.pending_approvals")
