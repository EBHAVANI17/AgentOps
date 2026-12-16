
from typing import Any
from uuid import UUID

from sqlalchemy.exc import DBAPIError, SQLAlchemyError
from sqlalchemy.orm import Session, sessionmaker

from app.db.repository import AuditRepository, record_to_event
from app.db.session import get_default_session_factory, tenant_session
from app.tools.audit import AuditEvent, AuditSink


class AuditPersistenceError(Exception):
    """Raised when an audit event fails to persist to the database."""

    def __init__(self, message: str, original_exception: Exception | None = None) -> None:
        super().__init__(message)
        self.original_exception = original_exception


class PostgresAuditSink:
    """
    Durable PostgreSQL implementation of the AuditSink protocol.

    Every audit event is persisted within a transaction-local tenant context
    enforced by PostgreSQL Row-Level Security.

    Persistence failures are never silently swallowed; they raise
    AuditPersistenceError to allow upstream caller to fail-closed or reconcile.
    """

    def __init__(
        self,
        session_factory: sessionmaker[Session] | None = None,
    ) -> None:
        self._session_factory = (
            session_factory
            if session_factory is not None
            else get_default_session_factory()
        )

    def append(self, event: AuditEvent) -> None:
        """
        Persist an AuditEvent into PostgreSQL under the event's tenant context.
        """
        if not isinstance(event, AuditEvent):
            raise TypeError("Only AuditEvent instances can be recorded.")

        try:
            with tenant_session(
                tenant_id=event.tenant_id,
                session_factory=self._session_factory,
            ) as session:
                repo = AuditRepository(session)
                repo.record_event(event)

        except (SQLAlchemyError, DBAPIError, ValueError, TypeError) as exc:
            raise AuditPersistenceError(
                f"Failed to persist audit event '{event.event_type}' for "
                f"execution '{event.execution_id}' and tenant '{event.tenant_id}': {exc}",
                original_exception=exc,
            ) from exc

    def find_by_execution(
        self,
        tenant_id: str,
        execution_id: str,
    ) -> tuple[AuditEvent, ...]:
        """
        Retrieve all audit events for a given execution_id within tenant context.
        """
        with tenant_session(
            tenant_id=tenant_id,
            session_factory=self._session_factory,
        ) as session:
            repo = AuditRepository(session)
            records = repo.list_by_execution(execution_id)
            return tuple(record_to_event(r) for r in records)

    def list_events(
        self,
        tenant_id: str,
        limit: int = 100,
        offset: int = 0,
    ) -> tuple[AuditEvent, ...]:
        """
        Retrieve recent audit events for a given tenant in reverse chronological order.
        """
        with tenant_session(
            tenant_id=tenant_id,
            session_factory=self._session_factory,
        ) as session:
            repo = AuditRepository(session)
            records = repo.list_events(limit=limit, offset=offset)
            return tuple(record_to_event(r) for r in records)

    def get_by_id(
        self,
        tenant_id: str,
        event_id: UUID | str,
    ) -> AuditEvent | None:
        """
        Retrieve an audit event by primary key within tenant context.
        """
        with tenant_session(
            tenant_id=tenant_id,
            session_factory=self._session_factory,
        ) as session:
            repo = AuditRepository(session)
            record = repo.get_by_id(event_id)
            return record_to_event(record) if record is not None else None
