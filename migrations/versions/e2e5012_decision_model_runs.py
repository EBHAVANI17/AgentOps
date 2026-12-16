"""durable public.decision_model_runs (additive; decision models)

ADDITIVE ONLY. Persists structured Choice/Noul/Score decision-model runs
for audit and multi-instance history.

Revision ID: e2e5012
Revises: e2e5011
Create Date: 2026-12-14

"""
from typing import Sequence, Union

from alembic import op


revision: str = "e2e5012"
down_revision: Union[str, Sequence[str], None] = "e2e5011"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE public.decision_model_runs (
            run_id       uuid PRIMARY KEY DEFAULT gen_random_uuid(),
            tenant_id    varchar(128) NOT NULL,
            provider     varchar(32) NOT NULL DEFAULT 'local',
            latency_ms   double precision NOT NULL DEFAULT 0,
            state        jsonb NOT NULL,
            questions    jsonb NOT NULL,
            answers      jsonb NOT NULL,
            notes        jsonb NOT NULL DEFAULT '{}'::jsonb,
            created_at   timestamp with time zone NOT NULL DEFAULT now()
        )
        """
    )
    op.execute(
        "CREATE INDEX ix_decision_model_runs_tenant_created "
        "ON public.decision_model_runs (tenant_id, created_at DESC)"
    )
    op.execute("ALTER TABLE public.decision_model_runs OWNER TO agentops_db_owner")
    op.execute("ALTER TABLE public.decision_model_runs ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE public.decision_model_runs FORCE ROW LEVEL SECURITY")
    op.execute(
        """
        CREATE POLICY decision_model_runs_admin_all
        ON public.decision_model_runs FOR ALL TO agentops_db_owner
        USING (true) WITH CHECK (true)
        """
    )
    op.execute(
        """
        CREATE POLICY tenant_isolation ON public.decision_model_runs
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
        "GRANT SELECT, INSERT ON public.decision_model_runs TO agentops_runtime"
    )
    op.execute("REVOKE UPDATE, DELETE ON public.decision_model_runs FROM agentops_runtime")


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS public.decision_model_runs")
