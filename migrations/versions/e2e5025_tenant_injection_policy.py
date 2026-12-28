"""Per-tenant prompt-injection setting: tenant_guard_policies.injection_policy (additive)

ADDITIVE ONLY. Nullable jsonb holding {"mode", "threshold", "allow_actions", "shadow"} (see
app/guard/injection.py). NULL means the env default (AGENTOPS_GUARD_INJECTION_*) applies.
Existing RLS policies and grants cover it.

Revision ID: e2e5025
Revises: e2e5024
Create Date: 2026-12-28

"""
from typing import Sequence, Union

from alembic import op


revision: str = "e2e5025"
down_revision: Union[str, Sequence[str], None] = "e2e5024"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute("ALTER TABLE public.tenant_guard_policies ADD COLUMN injection_policy jsonb")
    op.execute(
        """
        ALTER TABLE public.tenant_guard_policies
        ADD CONSTRAINT tenant_guard_policies_injection_policy_is_object
        CHECK (injection_policy IS NULL OR jsonb_typeof(injection_policy) = 'object')
        """
    )


def downgrade() -> None:
    op.execute("ALTER TABLE public.tenant_guard_policies DROP COLUMN IF EXISTS injection_policy")
