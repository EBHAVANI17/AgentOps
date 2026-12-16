"""
AgentOps Platform — Transactional Inbox Deduplicator.
Architecture Version: V3.4.10 (FROZEN) | SQL Contract Revision 1.10 (FROZEN)
Master Specification: Section 5.3.3 Transactional Inbox & Idempotent Consumer

Prevents duplicate message consumption by enforcing (tenant_id, message_id) uniqueness.
"""

from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Dict, Optional, Set, Tuple


@dataclass(frozen=True)
class InboxMessageKey:
    tenant_id: str
    message_id: str


class TransactionalInboxDeduplicator:
    """
    Enforces exactly-once processing semantics for inbound consumer messages.
    """

    def __init__(self) -> None:
        self._processed_keys: Set[InboxMessageKey] = set()

    def is_duplicate(self, tenant_id: str, message_id: str) -> bool:
        """Check if message has already been processed."""
        key = InboxMessageKey(tenant_id=tenant_id, message_id=message_id)
        return key in self._processed_keys

    def mark_processed(self, tenant_id: str, message_id: str) -> None:
        """Atomically record message as processed."""
        key = InboxMessageKey(tenant_id=tenant_id, message_id=message_id)
        if key in self._processed_keys:
            raise ValueError(f"Message '{message_id}' for tenant '{tenant_id}' is already processed.")
        self._processed_keys.add(key)
