"""add_preauth_credential_lookup_function

Revision ID: 881bcb83d7fa
Revises: f8477d88a64a
Create Date: 2026-11-17 12:04:51.018732

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '881bcb83d7fa'
down_revision: Union[str, Sequence[str], None] = 'f8477d88a64a'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # 1. Create security definer function for safe pre-auth public key lookup
    # Operates under agentops_db_owner to resolve asymmetric public keys by (issuer, kid)
    # without trusting unverified tenant_id claims from incoming JWTs.
    op.execute("""
        CREATE OR REPLACE FUNCTION public.lookup_public_credential(
            p_issuer varchar(256),
            p_kid varchar(128)
        )
        RETURNS TABLE (
            credential_id uuid,
            tenant_id varchar(128),
            agent_id varchar(128),
            issuer varchar(256),
            kid varchar(128),
            algorithm varchar(32),
            public_key_pem text,
            status varchar(32),
            not_before timestamp with time zone,
            expires_at timestamp with time zone,
            created_at timestamp with time zone,
            revoked_at timestamp with time zone,
            rotation_group varchar(128)
        )
        LANGUAGE sql
        STABLE
        SECURITY DEFINER
        SET search_path = public, pg_temp
        AS $$
            SELECT
                c.credential_id,
                c.tenant_id,
                c.agent_id,
                c.issuer,
                c.kid,
                c.algorithm,
                c.public_key_pem,
                c.status,
                c.not_before,
                c.expires_at,
                c.created_at,
                c.revoked_at,
                c.rotation_group
            FROM public.agent_credentials c
            WHERE c.issuer = p_issuer
              AND c.kid = p_kid
            LIMIT 1;
        $$;
    """)

    op.execute("""
        ALTER FUNCTION public.lookup_public_credential(varchar(256), varchar(128)) OWNER TO agentops_db_owner;
    """)

    op.execute("""
        REVOKE ALL ON FUNCTION public.lookup_public_credential(varchar(256), varchar(128)) FROM PUBLIC;
    """)

    op.execute("""
        GRANT EXECUTE ON FUNCTION public.lookup_public_credential(varchar(256), varchar(128)) TO agentops_runtime;
    """)


def downgrade() -> None:
    op.execute("""
        REVOKE ALL ON FUNCTION public.lookup_public_credential(varchar(256), varchar(128)) FROM agentops_runtime;
    """)
    op.execute("""
        DROP FUNCTION IF EXISTS public.lookup_public_credential(varchar(256), varchar(128));
    """)
