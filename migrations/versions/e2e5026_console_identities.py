"""Google sign-in: console_identities (additive)

ADDITIVE ONLY. Links an outside sign-in (provider + the provider's permanent account id) to a
console user. Only the owner role can read or write the table; the runtime role gets one
SECURITY DEFINER lookup, like fn_lookup_console_operator.

Revision ID: e2e5026
Revises: e2e5025
Create Date: 2026-12-28

"""
from typing import Sequence, Union

from alembic import op


revision: str = "e2e5026"
down_revision: Union[str, Sequence[str], None] = "e2e5025"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE public.console_identities (
            provider        varchar(32) NOT NULL,
            subject         varchar(255) NOT NULL,
            user_id         uuid NOT NULL REFERENCES public.console_users(user_id) ON DELETE CASCADE,
            email           varchar(320) NOT NULL,
            created_account boolean NOT NULL DEFAULT false,
            created_at      timestamp with time zone NOT NULL DEFAULT now(),
            PRIMARY KEY (provider, subject),
            CONSTRAINT uq_console_identities_user UNIQUE (user_id, provider)
        )
        """
    )
    op.execute("ALTER TABLE public.console_identities OWNER TO agentops_db_owner")
    op.execute("REVOKE ALL ON public.console_identities FROM PUBLIC")
    op.execute(
        """
        CREATE FUNCTION public.fn_lookup_console_identity(p_provider text, p_subject text)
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
            SELECT o.user_id, o.username, o.password_hash, o.tenant_id, o.role, o.tenant_status
            FROM public.console_identities i
            JOIN public.console_users u ON u.user_id = i.user_id
            CROSS JOIN LATERAL public.fn_lookup_console_operator(u.username) o
            WHERE i.provider = p_provider AND i.subject = p_subject
        $$
        """
    )
    op.execute("ALTER FUNCTION public.fn_lookup_console_identity(text, text) OWNER TO agentops_db_owner")
    op.execute("REVOKE ALL ON FUNCTION public.fn_lookup_console_identity(text, text) FROM PUBLIC")
    op.execute("GRANT EXECUTE ON FUNCTION public.fn_lookup_console_identity(text, text) TO agentops_runtime")


def downgrade() -> None:
    op.execute("DROP FUNCTION IF EXISTS public.fn_lookup_console_identity(text, text)")
    op.execute("DROP TABLE IF EXISTS public.console_identities")
