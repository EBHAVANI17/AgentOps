"""create_approval_outbox (additive; Phase 3.5 production gateway)

ADDITIVE ONLY. Does NOT modify any frozen architecture or SQL Revision 1.10
object. SQL Rev 1.10 `public.approval_outbox` + `claim_approval_for_dispatch`
remain the authoritative frozen contract; this app-level migration provides a
minimal, compatible-semantics table + claim procedure so the production
gateway can run, because app migrations do not apply standalone Rev 1.10.

Revision ID: e2e5001
Revises: 881bcb83d7fa
Create Date: 2026-11-30

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "e2e5001"
down_revision: Union[str, Sequence[str], None] = "881bcb83d7fa"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute("""
        CREATE TABLE public.approval_outbox (
            outbox_id            uuid PRIMARY KEY DEFAULT gen_random_uuid(),
            approval_id          uuid NOT NULL,
            tenant_id            varchar(128) NOT NULL,
            execution_id         varchar(128) NOT NULL,
            task_id              varchar(128) NOT NULL,
            principal_id         varchar(128),
            agent_id             varchar(128),
            tool_name            varchar(128),
            tool_version         varchar(128),
            risk_tier            varchar(32),
            tool_arguments_digest varchar(64),
            payload_snapshot     jsonb NOT NULL DEFAULT '{}'::jsonb,
            status               varchar(32) NOT NULL DEFAULT 'pending_claim',
            claim_lease_expires_at timestamp with time zone,
            claimed_by           varchar(128),
            assignment_generation integer NOT NULL DEFAULT 0,
            attempt_count        integer NOT NULL DEFAULT 0,
            tool_class           varchar(32) NOT NULL DEFAULT 'class_c',
            created_at           timestamp with time zone NOT NULL DEFAULT now(),
            updated_at           timestamp with time zone NOT NULL DEFAULT now(),
            CONSTRAINT ck_approval_outbox_status CHECK (status IN ('pending_claim','claimed','dispatched_complete'))
        )
    """)

    op.execute("CREATE INDEX ix_approval_outbox_tenant_status ON public.approval_outbox (tenant_id, status)")
    op.execute("CREATE INDEX ix_approval_outbox_claimable ON public.approval_outbox (status, claim_lease_expires_at, created_at)")
    op.execute("CREATE UNIQUE INDEX uq_approval_outbox_task ON public.approval_outbox (tenant_id, task_id)")

    # Row-Level Security (fail-closed dual-GUC tenant scope, matching app.db.session.set_tenant_context)
    op.execute("ALTER TABLE public.approval_outbox ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE public.approval_outbox FORCE ROW LEVEL SECURITY")
    op.execute("""
        CREATE POLICY tenant_isolation ON public.approval_outbox
        USING (
            tenant_id = current_setting('app.tenant_id', true)
            AND tenant_id = current_setting('agentops.authenticated_tenant', true)
        )
        WITH CHECK (
            tenant_id = current_setting('app.tenant_id', true)
            AND tenant_id = current_setting('agentops.authenticated_tenant', true)
        )
    """)

    op.execute("ALTER TABLE public.approval_outbox OWNER TO agentops_db_owner")
    op.execute("GRANT SELECT, INSERT, UPDATE ON public.approval_outbox TO agentops_runtime")
    op.execute("REVOKE DELETE ON public.approval_outbox FROM agentops_runtime")

    # Atomic claim (FOR UPDATE SKIP LOCKED + monotonic assignment_generation).
    # SECURITY DEFINER owned by agentops_db_owner; scoped by explicit tenant arg.
    op.execute("""
        CREATE OR REPLACE FUNCTION public.claim_approval_for_dispatch(
            p_dispatch_id text,
            p_lease_seconds integer DEFAULT 60,
            p_tool_class text DEFAULT 'class_c'
        )
        RETURNS SETOF public.approval_outbox
        LANGUAGE plpgsql
        SECURITY DEFINER
        SET search_path = public, pg_temp
        AS $$
        DECLARE
            v_tenant text := current_setting('agentops.authenticated_tenant', true);
            v_row public.approval_outbox;
        BEGIN
            SELECT * INTO v_row
            FROM public.approval_outbox
            WHERE tool_class = p_tool_class
              AND tenant_id = v_tenant
              AND (
                    status = 'pending_claim'
                    OR (status = 'claimed' AND claim_lease_expires_at < now())
              )
            ORDER BY created_at ASC
            FOR UPDATE SKIP LOCKED
            LIMIT 1;

            IF NOT FOUND THEN
                RETURN;
            END IF;

            UPDATE public.approval_outbox
            SET status = 'claimed',
                claimed_by = p_dispatch_id,
                claim_lease_expires_at = now() + make_interval(secs => p_lease_seconds),
                assignment_generation = assignment_generation + 1,
                attempt_count = attempt_count + 1,
                updated_at = now()
            WHERE outbox_id = v_row.outbox_id
            RETURNING * INTO v_row;

            RETURN NEXT v_row;
            RETURN;
        END;
        $$;
    """)
    op.execute("ALTER FUNCTION public.claim_approval_for_dispatch(text, integer, text) OWNER TO agentops_db_owner")
    op.execute("REVOKE ALL ON FUNCTION public.claim_approval_for_dispatch(text, integer, text) FROM PUBLIC")
    op.execute("GRANT EXECUTE ON FUNCTION public.claim_approval_for_dispatch(text, integer, text) TO agentops_runtime")


def downgrade() -> None:
    op.execute("DROP FUNCTION IF EXISTS public.claim_approval_for_dispatch(text, integer, text)")
    op.execute("DROP TABLE IF EXISTS public.approval_outbox")
