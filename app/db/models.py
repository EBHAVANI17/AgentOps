
from datetime import datetime, timezone
from uuid import UUID, uuid4

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    Float,
    Index,
    String,
    Text,
    UniqueConstraint,
    Uuid,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class AuditEventRecord(Base):
    """
    Persistent representation of an AgentOps audit event.

    Stores safe audit metadata only.

    Never persist raw tool arguments, tool outputs, credentials,
    approval tokens, or sensitive personal information here.
    """

    __tablename__ = "audit_events"

    __table_args__ = (
        CheckConstraint(
            "event_type IN ("
            "'execution_requested', "
            "'execution_denied', "
            "'execution_started', "
            "'execution_succeeded', "
            "'execution_failed'"
            ")",
            name="ck_audit_events_event_type",
        ),
        CheckConstraint(
            "duration_ms IS NULL OR duration_ms >= 0",
            name="ck_audit_events_duration_nonnegative",
        ),
        Index(
            "ix_audit_events_tenant_occurred",
            "tenant_id",
            "occurred_at",
        ),
        Index(
            "ix_audit_events_tenant_execution",
            "tenant_id",
            "execution_id",
            "occurred_at",
        ),
        Index(
            "ix_audit_events_tenant_agent",
            "tenant_id",
            "agent_id",
            "occurred_at",
        ),
    )

    id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        default=uuid4,
    )

    event_type: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
    )

    occurred_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
    )

    execution_id: Mapped[str] = mapped_column(
        String(128),
        nullable=False,
    )

    correlation_id: Mapped[str] = mapped_column(
        String(128),
        nullable=False,
    )

    tenant_id: Mapped[str] = mapped_column(
        String(128),
        nullable=False,
    )

    agent_id: Mapped[str] = mapped_column(
        String(128),
        nullable=False,
    )

    tool_name: Mapped[str] = mapped_column(
        String(128),
        nullable=False,
    )

    tool_version: Mapped[str | None] = mapped_column(
        String(32),
        nullable=True,
    )

    duration_ms: Mapped[float | None] = mapped_column(
        Float,
        nullable=True,
    )

    error_code: Mapped[str | None] = mapped_column(
        String(128),
        nullable=True,
    )

    event_metadata: Mapped[dict] = mapped_column(
        "metadata",
        JSONB,
        nullable=False,
        default=dict,
    )


class AgentRecord(Base):
    """
    Persistent representation of an authorized AgentOps agent.

    Stores authoritative agent identity metadata, lifecycle status,
    and baseline permissions.
    """

    __tablename__ = "agents"

    __table_args__ = (
        CheckConstraint(
            "status IN ('active', 'suspended', 'decommissioned')",
            name="ck_agents_status",
        ),
        CheckConstraint(
            "subject_type IN ('service', 'user')",
            name="ck_agents_subject_type",
        ),
        UniqueConstraint(
            "tenant_id",
            "agent_id",
            name="uq_agents_tenant_agent",
        ),
        Index("ix_agents_tenant_status", "tenant_id", "status"),
        Index("ix_agents_tenant_agent", "tenant_id", "agent_id"),
    )

    id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        default=uuid4,
    )

    agent_id: Mapped[str] = mapped_column(
        String(128),
        nullable=False,
    )

    tenant_id: Mapped[str] = mapped_column(
        String(128),
        nullable=False,
    )

    issuer: Mapped[str] = mapped_column(
        String(256),
        nullable=False,
    )

    subject_type: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default="service",
    )

    status: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default="active",
    )

    display_name: Mapped[str] = mapped_column(
        String(256),
        nullable=False,
    )

    baseline_permissions: Mapped[list] = mapped_column(
        JSONB,
        nullable=False,
        default=list,
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
    )

    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
    )

    suspended_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    decommissioned_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )


class AgentCredentialRecord(Base):
    """
    Persistent representation of an agent's registered public signing key.

    Stores public key material only. Never store private keys here.
    """

    __tablename__ = "agent_credentials"

    __table_args__ = (
        CheckConstraint(
            "algorithm IN ('EdDSA', 'ES256')",
            name="ck_agent_credentials_algorithm",
        ),
        CheckConstraint(
            "status IN ('active', 'retired', 'revoked', 'expired')",
            name="ck_agent_credentials_status",
        ),
        CheckConstraint(
            "expires_at > not_before",
            name="ck_agent_credentials_expiry_after_nbf",
        ),
        UniqueConstraint(
            "issuer",
            "kid",
            name="uq_agent_credentials_issuer_kid",
        ),
        Index("ix_agent_credentials_tenant_agent", "tenant_id", "agent_id"),
        Index("ix_agent_credentials_kid", "kid"),
        Index("ix_agent_credentials_tenant_status", "tenant_id", "status"),
    )

    credential_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        default=uuid4,
    )

    tenant_id: Mapped[str] = mapped_column(
        String(128),
        nullable=False,
    )

    agent_id: Mapped[str] = mapped_column(
        String(128),
        nullable=False,
    )

    issuer: Mapped[str] = mapped_column(
        String(256),
        nullable=False,
    )

    kid: Mapped[str] = mapped_column(
        String(128),
        nullable=False,
    )

    algorithm: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
    )

    public_key_pem: Mapped[str] = mapped_column(
        Text,
        nullable=False,
    )

    status: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default="active",
    )

    not_before: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
    )

    expires_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
    )

    revoked_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    rotation_group: Mapped[str | None] = mapped_column(
        String(128),
        nullable=True,
    )
