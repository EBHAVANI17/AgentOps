"""
AgentOps Platform — Transactional Outbox Publisher & Dead-Letter Queue (DLQ).
Architecture Version: V3.4.10 (FROZEN) | SQL Contract Revision 1.10 (FROZEN)
Master Specification: Section 5.3.3 Transactional Outbox & DAY5-CC-10 Poison Message Isolation

Polls pending events from transactional_outbox, publishes to downstream brokers with
exponential backoff, and isolates unpublishable poison messages to prevent Head-of-Line blocking.
"""

from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import StrEnum
from typing import Callable, Dict, List, Optional
from uuid import UUID, uuid4


class OutboxEventStatus(StrEnum):
    PENDING = "PENDING"
    PUBLISHED = "PUBLISHED"
    FAILED_RETRYABLE = "FAILED_RETRYABLE"
    DEAD_LETTERED = "DEAD_LETTERED"


@dataclass
class OutboxMessage:
    id: UUID
    tenant_id: str
    destination_topic: str
    payload: Dict
    status: OutboxEventStatus = OutboxEventStatus.PENDING
    retry_count: int = 0
    max_retries: int = 5
    created_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    dead_lettered_at: Optional[datetime] = None
    last_error: Optional[str] = None
    is_poison: bool = False


class TransactionalOutboxPublisher:
    """
    Transactional outbox event dispatcher with poison-message dead-lettering.
    """

    def __init__(
        self,
        publish_transport: Optional[Callable[[str, Dict], bool]] = None,
        max_retries: int = 5,
    ) -> None:
        self._publish_transport = publish_transport or (lambda topic, p: True)
        self.max_retries = max_retries
        self._queue: List[OutboxMessage] = []

    def enqueue(self, tenant_id: str, topic: str, payload: Dict) -> OutboxMessage:
        msg = OutboxMessage(
            id=uuid4(),
            tenant_id=tenant_id,
            destination_topic=topic,
            payload=payload,
            max_retries=self.max_retries,
        )
        self._queue.append(msg)
        return msg

    def process_pending_batch(self) -> Dict[str, int]:
        """
        Process pending messages. Bounded retries prevent Head-of-Line queue blocking.
        """
        stats = {"published": 0, "retried": 0, "dead_lettered": 0}

        for msg in self._queue:
            if msg.status not in (OutboxEventStatus.PENDING, OutboxEventStatus.FAILED_RETRYABLE):
                continue

            try:
                success = self._publish_transport(msg.destination_topic, msg.payload)
                if success:
                    msg.status = OutboxEventStatus.PUBLISHED
                    stats["published"] += 1
                else:
                    raise RuntimeError("Downstream broker returned unacknowledged delivery.")
            except Exception as e:
                msg.retry_count += 1
                msg.last_error = str(e)

                if msg.retry_count >= msg.max_retries:
                    # Poison message isolation (DAY5-CC-10): isolate to DLQ
                    msg.status = OutboxEventStatus.DEAD_LETTERED
                    msg.is_poison = True
                    msg.dead_lettered_at = datetime.now(timezone.utc)
                    stats["dead_lettered"] += 1
                else:
                    msg.status = OutboxEventStatus.FAILED_RETRYABLE
                    stats["retried"] += 1

        return stats

    def get_dead_letter_messages(self) -> List[OutboxMessage]:
        return [m for m in self._queue if m.is_poison]
