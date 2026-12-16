
from datetime import datetime, timezone
from enum import StrEnum
from threading import RLock
from typing import Protocol

from pydantic import BaseModel, ConfigDict, Field


class AuditEventType(StrEnum):
    EXECUTION_REQUESTED = "execution_requested"
    EXECUTION_DENIED = "execution_denied"
    EXECUTION_STARTED = "execution_started"
    EXECUTION_SUCCEEDED = "execution_succeeded"
    EXECUTION_FAILED = "execution_failed"


class AuditEvent(BaseModel):
    """
    Immutable metadata describing one tool-execution lifecycle event.

    Never place raw tool arguments, handler outputs, credentials,
    approval grants, or exception messages in this model.
    """

    model_config = ConfigDict(
        frozen=True,
        extra="forbid",
    )

    event_type: AuditEventType

    occurred_at: datetime = Field(
        default_factory=lambda: datetime.now(timezone.utc)
    )

    execution_id: str = Field(min_length=1, max_length=128)
    correlation_id: str = Field(min_length=1, max_length=128)

    tenant_id: str = Field(min_length=1, max_length=128)
    agent_id: str = Field(min_length=1, max_length=128)

    tool_name: str = Field(min_length=3, max_length=128)
    tool_version: str | None = None

    duration_ms: float | None = Field(
        default=None,
        ge=0,
    )

    error_code: str | None = Field(
        default=None,
        max_length=128,
    )

    metadata: tuple[
        tuple[str, str | int | float | bool | None], ...
    ] = ()

    def __init__(self, **data):
        super().__init__(**data)

        if (
            self.occurred_at.tzinfo is None
            or self.occurred_at.utcoffset() is None
        ):
            raise ValueError(
                "Audit timestamps must be timezone-aware."
            )


class AuditSink(Protocol):
    """
    Contract for an audit event destination.

    Implementations may write to memory, a database, or a
    durable event store.
    """

    def append(self, event: AuditEvent) -> None:
        ...


class InMemoryAuditSink:
    """
    Thread-safe in-memory audit sink.

    Intended for development and deterministic tests.

    This implementation is not durable:
    events disappear when the process exits.
    """

    def __init__(self) -> None:
        self._events: list[AuditEvent] = []
        self._lock = RLock()

    def append(self, event: AuditEvent) -> None:

        if not isinstance(event, AuditEvent):
            raise TypeError(
                "Only AuditEvent instances can be recorded."
            )

        with self._lock:
            self._events.append(event)

    def list_events(self) -> tuple[AuditEvent, ...]:
        """
        Return an immutable snapshot of recorded events.
        """

        with self._lock:
            return tuple(self._events)

    def find_by_execution(
        self,
        execution_id: str,
    ) -> tuple[AuditEvent, ...]:

        with self._lock:
            return tuple(
                event
                for event in self._events
                if event.execution_id == execution_id
            )

    def clear(self) -> None:
        """
        Clear events. Intended for isolated tests only.
        """

        with self._lock:
            self._events.clear()

    def __len__(self) -> int:
        with self._lock:
            return len(self._events)
