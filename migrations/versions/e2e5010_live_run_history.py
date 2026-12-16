"""durable public.live_run_history (additive; production run history)

ADDITIVE ONLY. Persists dashboard/guard live pipeline runs so history survives
restarts and is shared across API servers. Env/memory remain as a hot cache.

Revision ID: e2e5010
Revises: e2e5009
Create Date: 2026-12-14

"""
from typing import Sequence, Union

from alembic import op


revision: str = "e2e5010"
down_revision: Union[str, Sequence[str], None] = "e2e5009"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE public.live_run_history (
            run_id       text PRIMARY KEY,
            tenant_id    varchar(128) NOT NULL,
            final_state  varchar(64) NOT NULL DEFAULT '',
            payload      jsonb NOT NULL,
            created_at   timestamp with time zone NOT NULL DEFAULT now(),
            updated_at   timestamp with time zone NOT NULL DEFAULT now()
        )
        """
    )
    op.execute(
        "CREATE INDEX ix_live_run_history_tenant_created "
        "ON public.live_run_history (tenant_id, created_at DESC)"
    )
    op.execute("ALTER TABLE public.live_run_history OWNER TO agentops_db_owner")
    op.execute("ALTER TABLE public.live_run_history ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE public.live_run_history FORCE ROW LEVEL SECURITY")
    op.execute(
        """
        CREATE POLICY live_run_history_admin_all
        ON public.live_run_history FOR ALL TO agentops_db_owner
        USING (true) WITH CHECK (true)
        """
    )
    op.execute(
        """
        CREATE POLICY tenant_isolation ON public.live_run_history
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
        "GRANT SELECT, INSERT, UPDATE ON public.live_run_history TO agentops_runtime"
    )
    op.execute("REVOKE DELETE ON public.live_run_history FROM agentops_runtime")


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS public.live_run_history")
