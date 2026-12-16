"""durable public.guard_decisions (additive; hosted plan step 1 slice)

ADDITIVE ONLY. Persists Guard API decisions so restarts and multiple API
servers share the same history. Does NOT modify frozen V3.4.10 / SQL Rev 1.10.
Pending-run state in live_ops remains in-process (honest follow-up).

Revision ID: e2e5005
Revises: e2e5004
Create Date: 2026-12-14

"""
from typing import Sequence, Union

from alembic import op


revision: str = "e2e5005"
down_revision: Union[str, Sequence[str], None] = "e2e5004"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE public.guard_decisions (
            decision_id       text PRIMARY KEY,
            tenant_id         varchar(128) NOT NULL,
            key_label         varchar(128) NOT NULL,
            agent_id          varchar(128) NOT NULL,
            source            varchar(32) NOT NULL DEFAULT 'api',
            action            varchar(120) NOT NULL,
            resource          varchar(200) NOT NULL DEFAULT '',
            payload           text NOT NULL DEFAULT '',
            redacted          boolean NOT NULL DEFAULT false,
            status            varchar(16) NOT NULL,
            reason            text NOT NULL DEFAULT '',
            trace_id          varchar(64) NOT NULL DEFAULT '',
            created_at        timestamp with time zone NOT NULL DEFAULT now(),
            decided_at        timestamp with time zone,
            approval_id       text,
            required_quorum   integer NOT NULL DEFAULT 0,
            approvers         jsonb NOT NULL DEFAULT '[]'::jsonb,
            rejected_by       varchar(128),
            blocked_by        varchar(128),
            violations        jsonb NOT NULL DEFAULT '[]'::jsonb,
            result            jsonb,
            CONSTRAINT ck_guard_decisions_status
                CHECK (status IN ('allow', 'deny', 'pending', 'expired'))
        )
        """
    )
    op.execute(
        "CREATE INDEX ix_guard_decisions_tenant_created "
        "ON public.guard_decisions (tenant_id, created_at DESC)"
    )
    op.execute(
        "CREATE INDEX ix_guard_decisions_tenant_status "
        "ON public.guard_decisions (tenant_id, status)"
    )
    op.execute("ALTER TABLE public.guard_decisions OWNER TO agentops_db_owner")
    op.execute("ALTER TABLE public.guard_decisions ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE public.guard_decisions FORCE ROW LEVEL SECURITY")
    # Owner policy so SECURITY DEFINER lookups (fn_get_guard_decision) can resolve
    # a decision_id without a tenant GUC. Runtime still uses tenant_isolation only.
    op.execute(
        """
        CREATE POLICY guard_decisions_admin_all
        ON public.guard_decisions
        FOR ALL
        TO agentops_db_owner
        USING (true)
        WITH CHECK (true)
        """
    )
    op.execute(
        """
        CREATE POLICY tenant_isolation ON public.guard_decisions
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
        "GRANT SELECT, INSERT, UPDATE ON public.guard_decisions TO agentops_runtime"
    )
    op.execute("REVOKE DELETE ON public.guard_decisions FROM agentops_runtime")

    # Lookup by decision_id without a tenant GUC (listener / cross-process get).
    # Returns at most one row; callers must still enforce tenant match for API keys.
    op.execute(
        """
        CREATE OR REPLACE FUNCTION public.fn_get_guard_decision(p_decision_id text)
        RETURNS TABLE (
            decision_id text,
            tenant_id varchar,
            key_label varchar,
            agent_id varchar,
            source varchar,
            action varchar,
            resource varchar,
            payload text,
            redacted boolean,
            status varchar,
            reason text,
            trace_id varchar,
            created_at timestamptz,
            decided_at timestamptz,
            approval_id text,
            required_quorum integer,
            approvers jsonb,
            rejected_by varchar,
            blocked_by varchar,
            violations jsonb,
            result jsonb
        )
        LANGUAGE sql
        STABLE
        SECURITY DEFINER
        SET search_path = public, pg_temp
        AS $$
            SELECT
                d.decision_id, d.tenant_id, d.key_label, d.agent_id, d.source,
                d.action, d.resource, d.payload, d.redacted, d.status, d.reason,
                d.trace_id, d.created_at, d.decided_at, d.approval_id,
                d.required_quorum, d.approvers, d.rejected_by, d.blocked_by,
                d.violations, d.result
            FROM public.guard_decisions d
            WHERE d.decision_id = p_decision_id
            LIMIT 1;
        $$
        """
    )
    op.execute("ALTER FUNCTION public.fn_get_guard_decision(text) OWNER TO agentops_db_owner")
    op.execute("REVOKE ALL ON FUNCTION public.fn_get_guard_decision(text) FROM PUBLIC")
    op.execute(
        "GRANT EXECUTE ON FUNCTION public.fn_get_guard_decision(text) TO agentops_runtime"
    )


def downgrade() -> None:
    op.execute("DROP FUNCTION IF EXISTS public.fn_get_guard_decision(text)")
    op.execute("DROP TABLE IF EXISTS public.guard_decisions")
