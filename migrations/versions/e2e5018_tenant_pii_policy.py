"""tenant_guard_policies.pii_policy (additive)

ADDITIVE ONLY. One nullable jsonb column holding the tenant's personal-data policy
({"mode", "kinds", "allow_actions"}, see app/guard/pii.py). NULL means the env default
(AGENTOPS_GUARD_PII_*) applies. Existing RLS policies and grants on the table cover it.

Revision ID: e2e5018
Revises: e2e5017
Create Date: 2026-12-18

"""
from typing import Sequence, Union

from alembic import op


revision: str = "e2e5018"
down_revision: Union[str, Sequence[str], None] = "e2e5017"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute("ALTER TABLE public.tenant_guard_policies ADD COLUMN pii_policy jsonb")
    op.execute(
        """
        ALTER TABLE public.tenant_guard_policies
        ADD CONSTRAINT tenant_guard_policies_pii_policy_is_object
        CHECK (pii_policy IS NULL OR jsonb_typeof(pii_policy) = 'object')
        """
    )


def downgrade() -> None:
    op.execute("ALTER TABLE public.tenant_guard_policies DROP COLUMN IF EXISTS pii_policy")
