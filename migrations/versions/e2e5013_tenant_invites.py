"""tenant_invites (additive; hosted plan invites MVP)

ADDITIVE ONLY. Admin-created invite tokens for joining a tenant with a role.
Accept path uses SECURITY DEFINER lookup (no tenant GUC yet).

Revision ID: e2e5013
Revises: e2e5012
Create Date: 2026-12-14

"""
from typing import Sequence, Union

from alembic import op


revision: str = "e2e5013"
down_revision: Union[str, Sequence[str], None] = "e2e5012"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE public.tenant_invites (
            invite_id    uuid PRIMARY KEY DEFAULT gen_random_uuid(),
            tenant_id    varchar(128) NOT NULL REFERENCES public.tenants(tenant_id),
            role         varchar(32) NOT NULL DEFAULT 'reviewer',
            email        varchar(320),
            token_hash   char(64) NOT NULL,
            created_by   varchar(64),
            created_at   timestamp with time zone NOT NULL DEFAULT now(),
            expires_at   timestamp with time zone NOT NULL,
            accepted_at  timestamp with time zone,
            revoked_at   timestamp with time zone,
            accepted_username varchar(64),
            CONSTRAINT uq_tenant_invites_token UNIQUE (token_hash),
            CONSTRAINT ck_tenant_invites_role
                CHECK (role IN ('admin', 'reviewer', 'viewer')),
            CONSTRAINT ck_tenant_invites_hash CHECK (token_hash ~ '^[0-9a-f]{64}$')
        )
        """
    )
    op.execute(
        "CREATE INDEX ix_tenant_invites_tenant_open "
        "ON public.tenant_invites (tenant_id, created_at DESC) "
        "WHERE accepted_at IS NULL AND revoked_at IS NULL"
    )
    op.execute("ALTER TABLE public.tenant_invites OWNER TO agentops_db_owner")
    op.execute("ALTER TABLE public.tenant_invites ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE public.tenant_invites FORCE ROW LEVEL SECURITY")
    op.execute(
        """
        CREATE POLICY tenant_invites_admin_all
        ON public.tenant_invites FOR ALL TO agentops_db_owner
        USING (true) WITH CHECK (true)
        """
    )
    op.execute(
        """
        CREATE POLICY tenant_isolation ON public.tenant_invites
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
        "GRANT SELECT, INSERT, UPDATE ON public.tenant_invites TO agentops_runtime"
    )
    op.execute("REVOKE DELETE ON public.tenant_invites FROM agentops_runtime")

    op.execute(
        """
        CREATE OR REPLACE FUNCTION public.fn_lookup_tenant_invite(p_token_hash text)
        RETURNS TABLE (
            invite_id uuid,
            tenant_id varchar,
            role varchar,
            email varchar,
            expires_at timestamptz,
            accepted_at timestamptz,
            revoked_at timestamptz,
            tenant_status varchar
        )
        LANGUAGE sql
        STABLE
        SECURITY DEFINER
        SET search_path = public, pg_temp
        AS $$
            SELECT i.invite_id, i.tenant_id, i.role, i.email, i.expires_at,
                   i.accepted_at, i.revoked_at, t.status
            FROM public.tenant_invites i
            JOIN public.tenants t ON t.tenant_id = i.tenant_id
            WHERE i.token_hash = lower(p_token_hash)
            LIMIT 1;
        $$
        """
    )
    op.execute(
        "ALTER FUNCTION public.fn_lookup_tenant_invite(text) OWNER TO agentops_db_owner"
    )
    op.execute(
        "REVOKE ALL ON FUNCTION public.fn_lookup_tenant_invite(text) FROM PUBLIC"
    )
    op.execute(
        "GRANT EXECUTE ON FUNCTION public.fn_lookup_tenant_invite(text) TO agentops_runtime"
    )


def downgrade() -> None:
    op.execute("DROP FUNCTION IF EXISTS public.fn_lookup_tenant_invite(text)")
    op.execute("DROP TABLE IF EXISTS public.tenant_invites")
