
from datetime import timezone
from typing import Any
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import AuditEventRecord
from app.tools.audit import AuditEvent, AuditEventType

# Keys strictly forbidden from audit metadata to prevent data leakage
FORBIDDEN_METADATA_KEYS = frozenset({
    "args",
    "arguments",
    "raw_args",
    "raw_arguments",
    "output",
    "raw_output",
    "result",
    "token",
    "secret",
    "password",
    "authorization",
    "credentials",
})


def sanitize_audit_metadata(
    metadata: tuple[tuple[str, str | int | float | bool | None], ...] | dict[str, Any]
) -> dict[str, str | int | float | bool | None]:
    """
    Validate and convert audit event metadata to a safe dictionary.

    Rejects nested structures and sensitive keys.
    """
    items = metadata.items() if isinstance(metadata, dict) else metadata
    sanitized: dict[str, str | int | float | bool | None] = {}

    for key, value in items:
        if not isinstance(key, str):
            raise TypeError("Metadata keys must be strings.")

        lower_key = key.lower()
        if lower_key in FORBIDDEN_METADATA_KEYS or any(
            frag in lower_key for frag in ("secret", "password", "token", "credential")
        ):
            raise ValueError(
                f"Sensitive key '{key}' is forbidden in audit metadata."
            )

        if value is not None and not isinstance(value, (str, int, float, bool)):
            raise TypeError(
                f"Metadata value for '{key}' must be a primitive (str, int, float, bool, None); "
                f"got {type(value).__name__}."
            )

        sanitized[key] = value

    return sanitized


def event_to_record(event: AuditEvent) -> AuditEventRecord:
    """
    Map an immutable domain AuditEvent to a SQLAlchemy AuditEventRecord.
    """
    if not isinstance(event, AuditEvent):
        raise TypeError(f"Expected AuditEvent, got {type(event).__name__}")

    sanitized_meta = sanitize_audit_metadata(event.metadata)

    return AuditEventRecord(
        event_type=event.event_type.value if hasattr(event.event_type, "value") else str(event.event_type),
        occurred_at=event.occurred_at,
        execution_id=event.execution_id,
        correlation_id=event.correlation_id,
        tenant_id=event.tenant_id,
        agent_id=event.agent_id,
        tool_name=event.tool_name,
        tool_version=event.tool_version,
        duration_ms=event.duration_ms,
        error_code=event.error_code,
        event_metadata=sanitized_meta,
    )


def record_to_event(record: AuditEventRecord) -> AuditEvent:
    """
    Map a SQLAlchemy AuditEventRecord back to a domain AuditEvent.
    """
    occurred_at = record.occurred_at
    if occurred_at.tzinfo is None:
        occurred_at = occurred_at.replace(tzinfo=timezone.utc)

    metadata_tuples = tuple(
        sorted(
            (str(k), v)
            for k, v in (record.event_metadata or {}).items()
        )
    )

    return AuditEvent(
        event_type=AuditEventType(record.event_type),
        occurred_at=occurred_at,
        execution_id=record.execution_id,
        correlation_id=record.correlation_id,
        tenant_id=record.tenant_id,
        agent_id=record.agent_id,
        tool_name=record.tool_name,
        tool_version=record.tool_version,
        duration_ms=record.duration_ms,
        error_code=record.error_code,
        metadata=metadata_tuples,
    )


class AuditRepository:
    """
    Tenant-scoped repository for AuditEvent persistence.

    All database operations execute against the provided Session, which must
    be initialized within an active transaction and have tenant context set
    (e.g., via tenant_session).
    """

    def __init__(self, session: Session) -> None:
        if session is None:
            raise ValueError("session cannot be None.")
        self._session = session

    @property
    def session(self) -> Session:
        return self._session

    def record_event(self, event: AuditEvent) -> AuditEventRecord:
        """
        Persist an audit event.

        Flushes to the database within the current session/transaction so that
        any PostgreSQL RLS check or constraint violation fails immediately.
        """
        record = event_to_record(event)
        self._session.add(record)
        self._session.flush()
        return record

    def get_by_id(self, event_id: UUID | str) -> AuditEventRecord | None:
        """
        Retrieve an audit event record by primary key id.
        Scoped to the active tenant by PostgreSQL RLS.
        """
        stmt = select(AuditEventRecord).where(AuditEventRecord.id == event_id)
        return self._session.execute(stmt).scalar_one_or_none()

    def list_by_execution(self, execution_id: str) -> list[AuditEventRecord]:
        """
        Retrieve all audit events for a specific execution_id in chronological order.
        Scoped to the active tenant by PostgreSQL RLS.
        """
        stmt = (
            select(AuditEventRecord)
            .where(AuditEventRecord.execution_id == execution_id)
            .order_by(AuditEventRecord.occurred_at.asc())
        )
        return list(self._session.execute(stmt).scalars().all())

    def list_by_agent(
        self,
        agent_id: str,
        limit: int = 100,
        offset: int = 0,
    ) -> list[AuditEventRecord]:
        """
        Retrieve audit events for a specific agent_id in reverse chronological order.
        Scoped to the active tenant by PostgreSQL RLS.
        """
        if limit <= 0:
            raise ValueError("limit must be positive.")
        if offset < 0:
            raise ValueError("offset cannot be negative.")

        stmt = (
            select(AuditEventRecord)
            .where(AuditEventRecord.agent_id == agent_id)
            .order_by(AuditEventRecord.occurred_at.desc())
            .limit(limit)
            .offset(offset)
        )
        return list(self._session.execute(stmt).scalars().all())

    def list_events(
        self,
        limit: int = 100,
        offset: int = 0,
    ) -> list[AuditEventRecord]:
        """
        Retrieve audit events for the active tenant in reverse chronological order.
        Scoped to the active tenant by PostgreSQL RLS.
        """
        if limit <= 0:
            raise ValueError("limit must be positive.")
        if offset < 0:
            raise ValueError("offset cannot be negative.")

        stmt = (
            select(AuditEventRecord)
            .order_by(AuditEventRecord.occurred_at.desc())
            .limit(limit)
            .offset(offset)
        )
        return list(self._session.execute(stmt).scalars().all())
