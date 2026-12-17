"""tenant_guard_policies.arg_rules + fn_any_active_agent_api_key (additive)

ADDITIVE ONLY.
- One jsonb column holding the tenant's argument rules (see app/guard/arg_rules.py).
  Existing RLS policies and grants on the table cover it.
- fn_any_active_agent_api_key(): whether any non-revoked agent key exists, in any tenant.
  The runtime role cannot count keys itself (RLS hides rows outside its tenant), which made
  the guard answer "no API keys are configured" when only console-created keys existed.
  SECURITY DEFINER like fn_lookup_agent_api_key; it returns one boolean and nothing else.

Revision ID: e2e5017
Revises: e2e5016
Create Date: 2026-12-17

"""
from typing import Sequence, Union

from alembic import op


revision: str = "e2e5017"
down_revision: Union[str, Sequence[str], None] = "e2e5016"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute(
        """
        ALTER TABLE public.tenant_guard_policies
        ADD COLUMN arg_rules jsonb NOT NULL DEFAULT '[]'::jsonb
        """
    )
    op.execute(
        """
        ALTER TABLE public.tenant_guard_policies
        ADD CONSTRAINT tenant_guard_policies_arg_rules_is_array
        CHECK (jsonb_typeof(arg_rules) = 'array')
        """
    )
    op.execute(
        """
        CREATE OR REPLACE FUNCTION public.fn_any_active_agent_api_key()
        RETURNS boolean
        LANGUAGE sql
        STABLE
        SECURITY DEFINER
        SET search_path = public, pg_temp
        AS $$
            SELECT EXISTS (SELECT 1 FROM public.agent_api_keys WHERE revoked_at IS NULL);
        $$
        """
    )
    op.execute("ALTER FUNCTION public.fn_any_active_agent_api_key() OWNER TO agentops_db_owner")
    op.execute("REVOKE ALL ON FUNCTION public.fn_any_active_agent_api_key() FROM PUBLIC")
    op.execute("GRANT EXECUTE ON FUNCTION public.fn_any_active_agent_api_key() TO agentops_runtime")


def downgrade() -> None:
    op.execute("DROP FUNCTION IF EXISTS public.fn_any_active_agent_api_key()")
    op.execute("ALTER TABLE public.tenant_guard_policies DROP COLUMN IF EXISTS arg_rules")
