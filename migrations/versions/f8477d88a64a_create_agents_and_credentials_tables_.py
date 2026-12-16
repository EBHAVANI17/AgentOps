"""create_agents_and_credentials_tables_with_rls

Revision ID: f8477d88a64a
Revises: 820852a2184e
Create Date: 2026-11-17 11:42:25.357311

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


# revision identifiers, used by Alembic.
revision: str = "f8477d88a64a"
down_revision: Union[str, Sequence[str], None] = "820852a2184e"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # 1. Create public.agents table
    op.create_table(
        "agents",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("agent_id", sa.String(length=128), nullable=False),
        sa.Column("tenant_id", sa.String(length=128), nullable=False),
        sa.Column("issuer", sa.String(length=256), nullable=False),
        sa.Column("subject_type", sa.String(length=32), server_default="service", nullable=False),
        sa.Column("status", sa.String(length=32), server_default="active", nullable=False),
        sa.Column("display_name", sa.String(length=256), nullable=False),
        sa.Column("baseline_permissions", postgresql.JSONB(astext_type=sa.Text()), server_default="[]", nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("suspended_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("decommissioned_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint("status IN ('active', 'suspended', 'decommissioned')", name="ck_agents_status"),
        sa.CheckConstraint("subject_type IN ('service', 'user')", name="ck_agents_subject_type"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("tenant_id", "agent_id", name="uq_agents_tenant_agent"),
    )
    op.create_index("ix_agents_tenant_agent", "agents", ["tenant_id", "agent_id"], unique=False)
    op.create_index("ix_agents_tenant_status", "agents", ["tenant_id", "status"], unique=False)

    # 2. Create public.agent_credentials table
    op.create_table(
        "agent_credentials",
        sa.Column("credential_id", sa.Uuid(), nullable=False),
        sa.Column("tenant_id", sa.String(length=128), nullable=False),
        sa.Column("agent_id", sa.String(length=128), nullable=False),
        sa.Column("issuer", sa.String(length=256), nullable=False),
        sa.Column("kid", sa.String(length=128), nullable=False),
        sa.Column("algorithm", sa.String(length=32), nullable=False),
        sa.Column("public_key_pem", sa.Text(), nullable=False),
        sa.Column("status", sa.String(length=32), server_default="active", nullable=False),
        sa.Column("not_before", sa.DateTime(timezone=True), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("rotation_group", sa.String(length=128), nullable=True),
        sa.CheckConstraint("algorithm IN ('EdDSA', 'ES256')", name="ck_agent_credentials_algorithm"),
        sa.CheckConstraint("status IN ('active', 'retired', 'revoked', 'expired')", name="ck_agent_credentials_status"),
        sa.CheckConstraint("expires_at > not_before", name="ck_agent_credentials_expiry_after_nbf"),
        sa.PrimaryKeyConstraint("credential_id"),
        sa.UniqueConstraint("issuer", "kid", name="uq_agent_credentials_issuer_kid"),
    )
    op.create_index("ix_agent_credentials_kid", "agent_credentials", ["kid"], unique=False)
    op.create_index("ix_agent_credentials_tenant_agent", "agent_credentials", ["tenant_id", "agent_id"], unique=False)
    op.create_index("ix_agent_credentials_tenant_status", "agent_credentials", ["tenant_id", "status"], unique=False)

    # 3. Row-Level Security for public.agents
    op.execute("ALTER TABLE public.agents ENABLE ROW LEVEL SECURITY;")
    op.execute("ALTER TABLE public.agents FORCE ROW LEVEL SECURITY;")

    # Admin policy for agentops_db_owner
    op.execute("""
        CREATE POLICY agents_admin_all
        ON public.agents
        FOR ALL
        TO agentops_db_owner
        USING (true)
        WITH CHECK (true);
    """)

    # Tenant SELECT policy for runtime
    op.execute("""
        CREATE POLICY agents_tenant_select
        ON public.agents
        FOR SELECT
        TO agentops_runtime
        USING (
            tenant_id = NULLIF(
                current_setting('app.tenant_id', true),
                ''
            )
        );
    """)

    # 4. Row-Level Security for public.agent_credentials
    op.execute("ALTER TABLE public.agent_credentials ENABLE ROW LEVEL SECURITY;")
    op.execute("ALTER TABLE public.agent_credentials FORCE ROW LEVEL SECURITY;")

    # Admin policy for agentops_db_owner
    op.execute("""
        CREATE POLICY agent_credentials_admin_all
        ON public.agent_credentials
        FOR ALL
        TO agentops_db_owner
        USING (true)
        WITH CHECK (true);
    """)

    # Tenant SELECT policy for runtime
    op.execute("""
        CREATE POLICY agent_credentials_tenant_select
        ON public.agent_credentials
        FOR SELECT
        TO agentops_runtime
        USING (
            tenant_id = NULLIF(
                current_setting('app.tenant_id', true),
                ''
            )
        );
    """)

    # 5. Grant runtime read permissions ONLY (least-privilege)
    op.execute("""
        GRANT SELECT
        ON TABLE public.agents, public.agent_credentials
        TO agentops_runtime;
    """)


def downgrade() -> None:
    # 1. Revoke runtime permissions
    op.execute("""
        REVOKE ALL PRIVILEGES
        ON TABLE public.agent_credentials, public.agents
        FROM agentops_runtime;
    """)

    # 2. Drop RLS policies
    op.execute("DROP POLICY IF EXISTS agent_credentials_tenant_select ON public.agent_credentials;")
    op.execute("DROP POLICY IF EXISTS agent_credentials_admin_all ON public.agent_credentials;")
    op.execute("DROP POLICY IF EXISTS agents_tenant_select ON public.agents;")
    op.execute("DROP POLICY IF EXISTS agents_admin_all ON public.agents;")

    # 3. Drop tables
    op.drop_table("agent_credentials")
    op.drop_table("agents")
