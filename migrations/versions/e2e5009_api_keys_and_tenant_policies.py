"""agent_api_keys + tenant_guard_policies (additive; hosted plan step 3)

ADDITIVE ONLY. Self-service agent keys and per-tenant guard policy for
production. Env AGENTOPS_API_KEYS / AGENTOPS_GUARD_* remain as fallback.

Revision ID: e2e5009
Revises: e2e5008
Create Date: 2026-12-14

"""
from typing import Sequence, Union

from alembic import op


revision: str = "e2e5009"
down_revision: Union[str, Sequence[str], None] = "e2e5008"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE public.agent_api_keys (
            key_id       uuid PRIMARY KEY DEFAULT gen_random_uuid(),
            tenant_id    varchar(128) NOT NULL,
            label        varchar(64) NOT NULL,
            key_hash     char(64) NOT NULL,
            roles        text[] NOT NULL DEFAULT ARRAY['agent']::text[],
            created_by   varchar(64),
            created_at   timestamp with time zone NOT NULL DEFAULT now(),
            revoked_at   timestamp with time zone,
            CONSTRAINT uq_agent_api_keys_hash UNIQUE (key_hash),
            CONSTRAINT uq_agent_api_keys_tenant_label UNIQUE (tenant_id, label),
            CONSTRAINT ck_agent_api_keys_hash CHECK (key_hash ~ '^[0-9a-f]{64}$')
        )
        """
    )
    op.execute(
        "CREATE INDEX ix_agent_api_keys_tenant_active "
        "ON public.agent_api_keys (tenant_id) WHERE revoked_at IS NULL"
    )
    op.execute("ALTER TABLE public.agent_api_keys OWNER TO agentops_db_owner")
    op.execute("ALTER TABLE public.agent_api_keys ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE public.agent_api_keys FORCE ROW LEVEL SECURITY")
    op.execute(
        """
        CREATE POLICY agent_api_keys_admin_all
        ON public.agent_api_keys FOR ALL TO agentops_db_owner
        USING (true) WITH CHECK (true)
        """
    )
    op.execute(
        """
        CREATE POLICY tenant_isolation ON public.agent_api_keys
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
        "GRANT SELECT, INSERT, UPDATE ON public.agent_api_keys TO agentops_runtime"
    )
    op.execute("REVOKE DELETE ON public.agent_api_keys FROM agentops_runtime")

    # Pre-auth key lookup by hash (no tenant GUC yet).
    op.execute(
        """
        CREATE OR REPLACE FUNCTION public.fn_lookup_agent_api_key(p_key_hash text)
        RETURNS TABLE (
            key_id uuid,
            tenant_id varchar,
            label varchar,
            key_hash char,
            roles text[],
            revoked_at timestamptz
        )
        LANGUAGE sql
        STABLE
        SECURITY DEFINER
        SET search_path = public, pg_temp
        AS $$
            SELECT k.key_id, k.tenant_id, k.label, k.key_hash, k.roles, k.revoked_at
            FROM public.agent_api_keys k
            WHERE k.key_hash = lower(p_key_hash)
              AND k.revoked_at IS NULL
            LIMIT 1;
        $$
        """
    )
    op.execute(
        "ALTER FUNCTION public.fn_lookup_agent_api_key(text) OWNER TO agentops_db_owner"
    )
    op.execute(
        "REVOKE ALL ON FUNCTION public.fn_lookup_agent_api_key(text) FROM PUBLIC"
    )
    op.execute(
        "GRANT EXECUTE ON FUNCTION public.fn_lookup_agent_api_key(text) TO agentops_runtime"
    )

    op.execute(
        """
        CREATE TABLE public.tenant_guard_policies (
            tenant_id                 varchar(128) PRIMARY KEY,
            deny_prefixes             text[] NOT NULL DEFAULT ARRAY[]::text[],
            approval_required_prefixes text[] NOT NULL DEFAULT ARRAY['critical:']::text[],
            allowed_regions           text[] NOT NULL DEFAULT ARRAY['us-east-1','eu-central-1']::text[],
            updated_by                varchar(64),
            updated_at                timestamp with time zone NOT NULL DEFAULT now()
        )
        """
    )
    op.execute("ALTER TABLE public.tenant_guard_policies OWNER TO agentops_db_owner")
    op.execute("ALTER TABLE public.tenant_guard_policies ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE public.tenant_guard_policies FORCE ROW LEVEL SECURITY")
    op.execute(
        """
        CREATE POLICY tenant_guard_policies_admin_all
        ON public.tenant_guard_policies FOR ALL TO agentops_db_owner
        USING (true) WITH CHECK (true)
        """
    )
    op.execute(
        """
        CREATE POLICY tenant_isolation ON public.tenant_guard_policies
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
        "GRANT SELECT, INSERT, UPDATE ON public.tenant_guard_policies TO agentops_runtime"
    )
    op.execute("REVOKE DELETE ON public.tenant_guard_policies FROM agentops_runtime")


def downgrade() -> None:
    op.execute("DROP FUNCTION IF EXISTS public.fn_lookup_agent_api_key(text)")
    op.execute("DROP TABLE IF EXISTS public.tenant_guard_policies")
    op.execute("DROP TABLE IF EXISTS public.agent_api_keys")
