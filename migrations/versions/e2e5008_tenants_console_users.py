"""tenants + console_users + tenant_memberships (additive; hosted plan step 2)

ADDITIVE ONLY. Enables multi-tenant console operators with roles, without
changing frozen V3.4.10. Env-based AGENTOPS_DASHBOARD_USERS still works.

Revision ID: e2e5008
Revises: e2e5007
Create Date: 2026-12-14

"""
from typing import Sequence, Union

from alembic import op


revision: str = "e2e5008"
down_revision: Union[str, Sequence[str], None] = "e2e5007"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE public.tenants (
            tenant_id   varchar(128) PRIMARY KEY,
            name        varchar(200) NOT NULL,
            status      varchar(32) NOT NULL DEFAULT 'active',
            created_at  timestamp with time zone NOT NULL DEFAULT now(),
            CONSTRAINT ck_tenants_status CHECK (status IN ('active', 'suspended', 'deleted'))
        )
        """
    )
    op.execute("ALTER TABLE public.tenants OWNER TO agentops_db_owner")
    op.execute("GRANT SELECT, INSERT, UPDATE ON public.tenants TO agentops_runtime")

    op.execute(
        """
        CREATE TABLE public.console_users (
            user_id         uuid PRIMARY KEY DEFAULT gen_random_uuid(),
            username        varchar(64) NOT NULL,
            password_hash   text NOT NULL,
            created_at      timestamp with time zone NOT NULL DEFAULT now(),
            updated_at      timestamp with time zone NOT NULL DEFAULT now(),
            CONSTRAINT uq_console_users_username UNIQUE (username),
            CONSTRAINT ck_console_users_username CHECK (username = lower(username))
        )
        """
    )
    op.execute("ALTER TABLE public.console_users OWNER TO agentops_db_owner")
    op.execute("GRANT SELECT, INSERT, UPDATE ON public.console_users TO agentops_runtime")

    op.execute(
        """
        CREATE TABLE public.tenant_memberships (
            membership_id   uuid PRIMARY KEY DEFAULT gen_random_uuid(),
            tenant_id       varchar(128) NOT NULL REFERENCES public.tenants(tenant_id) ON DELETE CASCADE,
            user_id         uuid NOT NULL REFERENCES public.console_users(user_id) ON DELETE CASCADE,
            role            varchar(32) NOT NULL DEFAULT 'reviewer',
            created_at      timestamp with time zone NOT NULL DEFAULT now(),
            CONSTRAINT uq_tenant_memberships_tenant_user UNIQUE (tenant_id, user_id),
            CONSTRAINT ck_tenant_memberships_role
                CHECK (role IN ('admin', 'reviewer', 'viewer'))
        )
        """
    )
    op.execute(
        "CREATE INDEX ix_tenant_memberships_user ON public.tenant_memberships (user_id)"
    )
    op.execute("ALTER TABLE public.tenant_memberships OWNER TO agentops_db_owner")
    op.execute("ALTER TABLE public.tenant_memberships ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE public.tenant_memberships FORCE ROW LEVEL SECURITY")
    op.execute(
        """
        CREATE POLICY tenant_memberships_admin_all
        ON public.tenant_memberships
        FOR ALL
        TO agentops_db_owner
        USING (true)
        WITH CHECK (true)
        """
    )
    op.execute(
        """
        CREATE POLICY tenant_isolation ON public.tenant_memberships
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
        "GRANT SELECT, INSERT, UPDATE, DELETE ON public.tenant_memberships TO agentops_runtime"
    )

    # Pre-auth login lookup: username -> user + one membership (preferred tenant).
    op.execute(
        """
        CREATE OR REPLACE FUNCTION public.fn_lookup_console_operator(p_username text)
        RETURNS TABLE (
            user_id uuid,
            username varchar,
            password_hash text,
            tenant_id varchar,
            role varchar,
            tenant_status varchar
        )
        LANGUAGE sql
        STABLE
        SECURITY DEFINER
        SET search_path = public, pg_temp
        AS $$
            SELECT
                u.user_id,
                u.username,
                u.password_hash,
                m.tenant_id,
                m.role,
                t.status
            FROM public.console_users u
            JOIN public.tenant_memberships m ON m.user_id = u.user_id
            JOIN public.tenants t ON t.tenant_id = m.tenant_id
            WHERE u.username = lower(p_username)
              AND t.status = 'active'
            ORDER BY
                CASE m.role WHEN 'admin' THEN 0 WHEN 'reviewer' THEN 1 ELSE 2 END,
                m.created_at ASC
            LIMIT 1;
        $$
        """
    )
    op.execute(
        "ALTER FUNCTION public.fn_lookup_console_operator(text) OWNER TO agentops_db_owner"
    )
    op.execute(
        "REVOKE ALL ON FUNCTION public.fn_lookup_console_operator(text) FROM PUBLIC"
    )
    op.execute(
        "GRANT EXECUTE ON FUNCTION public.fn_lookup_console_operator(text) TO agentops_runtime"
    )


def downgrade() -> None:
    op.execute("DROP FUNCTION IF EXISTS public.fn_lookup_console_operator(text)")
    op.execute("DROP TABLE IF EXISTS public.tenant_memberships")
    op.execute("DROP TABLE IF EXISTS public.console_users")
    op.execute("DROP TABLE IF EXISTS public.tenants")
