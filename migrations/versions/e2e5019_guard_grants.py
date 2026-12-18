"""guard_decisions.args_sha256 + guard_grants (additive)

ADDITIVE ONLY.
- guard_decisions.args_sha256: SHA-256 of the canonical (RFC 8785) arguments the agent asked
  about, so a grant can be bound to exactly those arguments. fn_get_guard_decision returns it.
- guard_grants: short-lived action grants (see app/guard/grants.py). One row per grant issued;
  consumed_at is set when the receiving service redeems it. A partial unique index allows at
  most one consumed grant per decision, so an approved action runs once, however many grants
  were issued for it (retries).
- Same RLS as guard_decisions: the runtime role sees its tenant only; no DELETE.

Revision ID: e2e5019
Revises: e2e5018
Create Date: 2026-12-18

"""
from typing import Sequence, Union

from alembic import op


revision: str = "e2e5019"
down_revision: Union[str, Sequence[str], None] = "e2e5018"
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
            result jsonb{extra}
"""
_FN_SELECT = """
                d.decision_id, d.tenant_id, d.key_label, d.agent_id, d.source,
                d.action, d.resource, d.payload, d.redacted, d.status, d.reason,
                d.trace_id, d.created_at, d.decided_at, d.approval_id,
                d.required_quorum, d.approvers, d.rejected_by, d.blocked_by,
                d.violations, d.result{extra}
"""


def _create_lookup_fn(with_args: bool) -> None:
    columns = _FN_COLUMNS.format(extra=",\n            args_sha256 varchar" if with_args else "")
    select = _FN_SELECT.format(extra=", d.args_sha256" if with_args else "")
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
    op.execute("ALTER TABLE public.guard_decisions ADD COLUMN args_sha256 varchar(64)")
    _create_lookup_fn(with_args=True)

    op.execute(
        """
        CREATE TABLE public.guard_grants (
            jti           uuid PRIMARY KEY,
            tenant_id     varchar(128) NOT NULL,
            decision_id   text NOT NULL,
            agent_id      varchar(128) NOT NULL,
            action        varchar(120) NOT NULL,
            audience      varchar(128) NOT NULL,
            args_sha256   varchar(64),
            issued_at     timestamp with time zone NOT NULL DEFAULT now(),
            expires_at    timestamp with time zone NOT NULL,
            consumed_at   timestamp with time zone,
            CONSTRAINT ck_guard_grants_expiry CHECK (expires_at > issued_at)
        )
        """
    )
    op.execute(
        "CREATE INDEX ix_guard_grants_tenant_decision ON public.guard_grants (tenant_id, decision_id)"
    )
    op.execute(
        "CREATE UNIQUE INDEX ux_guard_grants_one_use_per_decision "
        "ON public.guard_grants (decision_id) WHERE consumed_at IS NOT NULL"
    )
    op.execute("ALTER TABLE public.guard_grants OWNER TO agentops_db_owner")
    op.execute("ALTER TABLE public.guard_grants ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE public.guard_grants FORCE ROW LEVEL SECURITY")
    op.execute(
        """
        CREATE POLICY guard_grants_admin_all ON public.guard_grants
        FOR ALL TO agentops_db_owner USING (true) WITH CHECK (true)
        """
    )
    op.execute(
        """
        CREATE POLICY tenant_isolation ON public.guard_grants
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
    op.execute("GRANT SELECT, INSERT, UPDATE ON public.guard_grants TO agentops_runtime")
    op.execute("REVOKE DELETE ON public.guard_grants FROM agentops_runtime")


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS public.guard_grants")
    _create_lookup_fn(with_args=False)
    op.execute("ALTER TABLE public.guard_decisions DROP COLUMN IF EXISTS args_sha256")
