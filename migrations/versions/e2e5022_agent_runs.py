"""agent_runs + guard_decisions.run_id: govern whole agent runs, not only single actions (additive)

ADDITIVE ONLY.
- agent_runs: one row per agent run (app/guard/runs.py). It holds the run's limits
  (steps, tokens, time, repeated calls), its action scope, the parent run that delegated
  it, and an optional plan that reviewers approve once. Tenant RLS, like guard_grants.
  The runtime role may SELECT, INSERT and UPDATE; never DELETE.
- guard_decisions.run_id: which run a decision belonged to. fn_get_guard_decision
  returns it too.

Revision ID: e2e5022
Revises: e2e5021
Create Date: 2026-12-24

"""
from typing import Sequence, Union

from alembic import op


revision: str = "e2e5022"
down_revision: Union[str, Sequence[str], None] = "e2e5021"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_FN_COLUMNS = """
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
            result jsonb,
            args_sha256 varchar{extra}
"""
_FN_SELECT = """
                d.decision_id, d.tenant_id, d.key_label, d.agent_id, d.source,
                d.action, d.resource, d.payload, d.redacted, d.status, d.reason,
                d.trace_id, d.created_at, d.decided_at, d.approval_id,
                d.required_quorum, d.approvers, d.rejected_by, d.blocked_by,
                d.violations, d.result, d.args_sha256{extra}
"""


def _create_lookup_fn(with_run: bool) -> None:
    columns = _FN_COLUMNS.format(extra=",\n            run_id varchar" if with_run else "")
    select = _FN_SELECT.format(extra=", d.run_id" if with_run else "")
    op.execute("DROP FUNCTION IF EXISTS public.fn_get_guard_decision(text)")
    op.execute(
        f"""
        CREATE FUNCTION public.fn_get_guard_decision(p_decision_id text)
        RETURNS TABLE ({columns})
        LANGUAGE sql
        STABLE
        SECURITY DEFINER
        SET search_path = public, pg_temp
        AS $$
            SELECT {select}
            FROM public.guard_decisions d
            WHERE d.decision_id = p_decision_id
            LIMIT 1;
        $$
        """
    )
    op.execute("ALTER FUNCTION public.fn_get_guard_decision(text) OWNER TO agentops_db_owner")
    op.execute("REVOKE ALL ON FUNCTION public.fn_get_guard_decision(text) FROM PUBLIC")
    op.execute("GRANT EXECUTE ON FUNCTION public.fn_get_guard_decision(text) TO agentops_runtime")


def upgrade() -> None:
    op.execute("ALTER TABLE public.guard_decisions ADD COLUMN run_id varchar(128)")
    op.execute(
        "CREATE INDEX ix_guard_decisions_tenant_run ON public.guard_decisions (tenant_id, run_id) "
        "WHERE run_id IS NOT NULL"
    )
    _create_lookup_fn(with_run=True)

    op.execute(
        """
        CREATE TABLE public.agent_runs (
            tenant_id      varchar(128) NOT NULL,
            run_id         varchar(128) NOT NULL,
            parent_run_id  varchar(128),
            root_run_id    varchar(128) NOT NULL,
            depth          integer NOT NULL DEFAULT 0,
            agent_id       varchar(100) NOT NULL,
            status         varchar(16) NOT NULL,
            state          jsonb NOT NULL,
            created_at     timestamp with time zone NOT NULL DEFAULT now(),
            updated_at     timestamp with time zone NOT NULL DEFAULT now(),
            PRIMARY KEY (tenant_id, run_id),
            CONSTRAINT ck_agent_runs_status CHECK (status IN ('active', 'stopped', 'completed', 'failed')),
            CONSTRAINT ck_agent_runs_depth CHECK (depth BETWEEN 0 AND 10)
        )
        """
    )
    op.execute("CREATE INDEX ix_agent_runs_tenant_created ON public.agent_runs (tenant_id, created_at DESC)")
    op.execute("CREATE INDEX ix_agent_runs_tenant_parent ON public.agent_runs (tenant_id, parent_run_id)")
    op.execute("ALTER TABLE public.agent_runs OWNER TO agentops_db_owner")
    op.execute("ALTER TABLE public.agent_runs ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE public.agent_runs FORCE ROW LEVEL SECURITY")
    op.execute(
        """
        CREATE POLICY agent_runs_admin_all ON public.agent_runs
        FOR ALL TO agentops_db_owner USING (true) WITH CHECK (true)
        """
    )
    op.execute(
        """
        CREATE POLICY tenant_isolation ON public.agent_runs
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
    op.execute("GRANT SELECT, INSERT, UPDATE ON public.agent_runs TO agentops_runtime")
    op.execute("REVOKE DELETE ON public.agent_runs FROM agentops_runtime")


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS public.agent_runs")
    _create_lookup_fn(with_run=False)
    op.execute("DROP INDEX IF EXISTS public.ix_guard_decisions_tenant_run")
    op.execute("ALTER TABLE public.guard_decisions DROP COLUMN IF EXISTS run_id")
