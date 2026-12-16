
"""create audit events table

Revision ID: 6df26d689931
Revises:
Create Date: 2026-11-17 00:02:44.914715
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


# Revision identifiers
revision: str = "6df26d689931"
down_revision: Union[str, Sequence[str], None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Create the audit events table and supporting indexes."""

    op.create_table(
        "audit_events",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("event_type", sa.String(length=32), nullable=False),
        sa.Column(
            "occurred_at",
            sa.DateTime(timezone=True),
            nullable=False,
        ),
        sa.Column("execution_id", sa.String(length=128), nullable=False),
        sa.Column("correlation_id", sa.String(length=128), nullable=False),
        sa.Column("tenant_id", sa.String(length=128), nullable=False),
        sa.Column("agent_id", sa.String(length=128), nullable=False),
        sa.Column("tool_name", sa.String(length=128), nullable=False),
        sa.Column("tool_version", sa.String(length=32), nullable=True),
        sa.Column("duration_ms", sa.Float(), nullable=True),
        sa.Column("error_code", sa.String(length=128), nullable=True),
        sa.Column(
            "metadata",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
        ),
        sa.CheckConstraint(
            "event_type IN ("
            "'execution_requested', "
            "'execution_denied', "
            "'execution_started', "
            "'execution_succeeded', "
            "'execution_failed'"
            ")",
            name="ck_audit_events_event_type",
        ),
        sa.CheckConstraint(
            "duration_ms IS NULL OR duration_ms >= 0",
            name="ck_audit_events_duration_nonnegative",
        ),
        sa.PrimaryKeyConstraint("id"),
    )

    op.create_index(
        "ix_audit_events_tenant_agent",
        "audit_events",
        ["tenant_id", "agent_id", "occurred_at"],
        unique=False,
    )

    op.create_index(
        "ix_audit_events_tenant_execution",
        "audit_events",
        ["tenant_id", "execution_id", "occurred_at"],
        unique=False,
    )

    op.create_index(
        "ix_audit_events_tenant_occurred",
        "audit_events",
        ["tenant_id", "occurred_at"],
        unique=False,
    )


def downgrade() -> None:
    """Remove the audit events table."""

    op.drop_index(
        "ix_audit_events_tenant_occurred",
        table_name="audit_events",
    )

    op.drop_index(
        "ix_audit_events_tenant_execution",
        table_name="audit_events",
    )

    op.drop_index(
        "ix_audit_events_tenant_agent",
        table_name="audit_events",
    )

    op.drop_table("audit_events")
