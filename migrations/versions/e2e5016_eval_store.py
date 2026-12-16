"""durable eval store tables (additive; hosted plan row 6)

ADDITIVE ONLY. Persists eval dataset, pipeline configs, and experiment log so
the eval console survives restarts and multi-instance deploys. JSON file
(AGENTOPS_EVAL_STORE_PATH) remains as fallback/cache. Scope uses sentinel
tenant_id '__evals__' (operator-global today; RLS-ready for later tenancy).

Revision ID: e2e5016
Revises: e2e5015
Create Date: 2026-12-15

"""
from typing import Sequence, Union

from alembic import op


revision: str = "e2e5016"
down_revision: Union[str, Sequence[str], None] = "e2e5015"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_SCOPE_NOTE = "Operator-global eval scope sentinel"


def _rls(table: str) -> None:
    op.execute(f"ALTER TABLE public.{table} OWNER TO agentops_db_owner")
    op.execute(f"ALTER TABLE public.{table} ENABLE ROW LEVEL SECURITY")
    op.execute(f"ALTER TABLE public.{table} FORCE ROW LEVEL SECURITY")
    op.execute(
        f"""
        CREATE POLICY {table}_admin_all
        ON public.{table} FOR ALL TO agentops_db_owner
        USING (true) WITH CHECK (true)
        """
    )
    op.execute(
        f"""
        CREATE POLICY tenant_isolation ON public.{table}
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


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE public.eval_meta (
            tenant_id        varchar(128) NOT NULL,
            meta_key         varchar(64) NOT NULL,
            meta_value       jsonb NOT NULL,
            updated_at       timestamp with time zone NOT NULL DEFAULT now(),
            PRIMARY KEY (tenant_id, meta_key)
        )
        """
    )
    _rls("eval_meta")
    op.execute(
        "GRANT SELECT, INSERT, UPDATE, DELETE ON public.eval_meta TO agentops_runtime"
    )

    op.execute(
        """
        CREATE TABLE public.eval_examples (
            tenant_id        varchar(128) NOT NULL,
            example_id       text NOT NULL,
            payload          jsonb NOT NULL,
            updated_at       timestamp with time zone NOT NULL DEFAULT now(),
            PRIMARY KEY (tenant_id, example_id)
        )
        """
    )
    _rls("eval_examples")
    op.execute(
        "GRANT SELECT, INSERT, UPDATE, DELETE ON public.eval_examples TO agentops_runtime"
    )

    op.execute(
        """
        CREATE TABLE public.eval_configs (
            tenant_id        varchar(128) NOT NULL,
            config_name      text NOT NULL,
            payload          jsonb NOT NULL,
            updated_at       timestamp with time zone NOT NULL DEFAULT now(),
            PRIMARY KEY (tenant_id, config_name)
        )
        """
    )
    _rls("eval_configs")
    op.execute(
        "GRANT SELECT, INSERT, UPDATE, DELETE ON public.eval_configs TO agentops_runtime"
    )

    op.execute(
        """
        CREATE TABLE public.eval_experiments (
            tenant_id        varchar(128) NOT NULL,
            experiment_id    text NOT NULL,
            number           integer NOT NULL,
            payload          jsonb NOT NULL,
            created_at       timestamp with time zone NOT NULL DEFAULT now(),
            PRIMARY KEY (tenant_id, experiment_id)
        )
        """
    )
    op.execute(
        "CREATE INDEX ix_eval_experiments_tenant_number "
        "ON public.eval_experiments (tenant_id, number DESC)"
    )
    _rls("eval_experiments")
    op.execute(
        "GRANT SELECT, INSERT, UPDATE, DELETE ON public.eval_experiments TO agentops_runtime"
    )


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS public.eval_experiments")
    op.execute("DROP TABLE IF EXISTS public.eval_configs")
    op.execute("DROP TABLE IF EXISTS public.eval_examples")
    op.execute("DROP TABLE IF EXISTS public.eval_meta")
