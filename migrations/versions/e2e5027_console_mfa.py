"""Two-step sign-in: console_mfa (additive)

ADDITIVE ONLY. One row per console user who set up an authenticator app. Only the owner role can
read or write it. The app's secret is encrypted by the application; recovery codes are hashes.

Revision ID: e2e5027
Revises: e2e5026
Create Date: 2027-01-02

"""
from typing import Sequence, Union

from alembic import op


revision: str = "e2e5027"
down_revision: Union[str, Sequence[str], None] = "e2e5026"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE public.console_mfa (
            user_id         uuid PRIMARY KEY REFERENCES public.console_users(user_id) ON DELETE CASCADE,
            secret_enc      text NOT NULL,
            last_step       bigint NOT NULL DEFAULT 0,
            recovery_hashes text[] NOT NULL DEFAULT '{}',
            created_at      timestamp with time zone NOT NULL DEFAULT now(),
            confirmed_at    timestamp with time zone
        )
        """
    )
    op.execute("ALTER TABLE public.console_mfa OWNER TO agentops_db_owner")
    op.execute("REVOKE ALL ON public.console_mfa FROM PUBLIC")


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS public.console_mfa")
