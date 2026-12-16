"""password_reset_tokens (additive; console password reset MVP)

ADDITIVE ONLY. One-time tokens for DB console users. Env dashboard users
are not covered (change AGENTOPS_DASHBOARD_USERS instead).

Revision ID: e2e5014
Revises: e2e5013
Create Date: 2026-12-14

"""
from typing import Sequence, Union

from alembic import op


revision: str = "e2e5014"
down_revision: Union[str, Sequence[str], None] = "e2e5013"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE public.password_reset_tokens (
            reset_id     uuid PRIMARY KEY DEFAULT gen_random_uuid(),
            user_id      uuid NOT NULL REFERENCES public.console_users(user_id) ON DELETE CASCADE,
            username     varchar(64) NOT NULL,
            token_hash   char(64) NOT NULL,
            created_at   timestamp with time zone NOT NULL DEFAULT now(),
            expires_at   timestamp with time zone NOT NULL,
            used_at      timestamp with time zone,
            CONSTRAINT uq_password_reset_token UNIQUE (token_hash),
            CONSTRAINT ck_password_reset_hash CHECK (token_hash ~ '^[0-9a-f]{64}$')
        )
        """
    )
    op.execute(
        "CREATE INDEX ix_password_reset_user_open "
        "ON public.password_reset_tokens (user_id) "
        "WHERE used_at IS NULL"
    )
    op.execute("ALTER TABLE public.password_reset_tokens OWNER TO agentops_db_owner")
    # No tenant column — accessed via SECURITY DEFINER / owner only.
    op.execute(
        "REVOKE ALL ON public.password_reset_tokens FROM PUBLIC, agentops_runtime"
    )
    op.execute(
        "GRANT SELECT, INSERT, UPDATE ON public.password_reset_tokens TO agentops_db_owner"
    )

    op.execute(
        """
        CREATE OR REPLACE FUNCTION public.fn_lookup_password_reset(p_token_hash text)
        RETURNS TABLE (
            reset_id uuid,
            user_id uuid,
            username varchar,
            expires_at timestamptz,
            used_at timestamptz
        )
        LANGUAGE sql
        STABLE
        SECURITY DEFINER
        SET search_path = public, pg_temp
        AS $$
            SELECT r.reset_id, r.user_id, r.username, r.expires_at, r.used_at
            FROM public.password_reset_tokens r
            WHERE r.token_hash = lower(p_token_hash)
            LIMIT 1;
        $$
        """
    )
    op.execute(
        "ALTER FUNCTION public.fn_lookup_password_reset(text) OWNER TO agentops_db_owner"
    )
    op.execute(
        "REVOKE ALL ON FUNCTION public.fn_lookup_password_reset(text) FROM PUBLIC"
    )
    op.execute(
        "GRANT EXECUTE ON FUNCTION public.fn_lookup_password_reset(text) TO agentops_runtime"
    )


def downgrade() -> None:
    op.execute("DROP FUNCTION IF EXISTS public.fn_lookup_password_reset(text)")
    op.execute("DROP TABLE IF EXISTS public.password_reset_tokens")
