"""
Unit Test Suite for Phase 4.5 Reliability, Outbox & Reconciler.
Architecture Baseline: V3.4.10 (FROZEN) | SQL Contract Revision 1.10 (FROZEN)

Covers:
1. Transactional Outbox publisher with DLQ poison-message isolation (DAY5-CC-10)
2. Transactional Inbox consumer deduplication
3. Downstream 5-Step Atomic Fencing Token Protocol (DAY5-CC-07, ADR-10)
4. Automated SideEffectReconciler resolving UNKNOWN mutations
"""

from uuid import uuid4
import pytest

from app.reliability.outbox import (
    OutboxEventStatus,
    TransactionalOutboxPublisher,
)
from app.reliability.inbox import TransactionalInboxDeduplicator
from app.reliability.fencing_protocol import (
    DownstreamFencingProtocolHandler,
    FencingProtocolStatus,
    PayloadCollisionError,
    StaleFencingTokenError,
)
from app.daemons.reconciler import (
    ReconciledStatus,
    SideEffectReconciler,
    UnresolvedSideEffect,
)


class TestPhase45TransactionalOutbox:
    def test_successful_outbox_publish(self):
        delivered = []
        publisher = TransactionalOutboxPublisher(publish_transport=lambda t, p: delivered.append((t, p)) or True)
        msg = publisher.enqueue("tenant-1", "events.agent.completed", {"task_id": "123"})
        assert msg.status == OutboxEventStatus.PENDING

        stats = publisher.process_pending_batch()
        assert stats["published"] == 1
        assert msg.status == OutboxEventStatus.PUBLISHED
        assert len(delivered) == 1

    def test_poison_message_isolation_to_dlq(self):
        """DAY5-CC-10: Messages failing max retries must isolate to DLQ without blocking queue."""
        def failing_transport(topic, payload):
            raise ConnectionResetError("Broker unreachable")

        publisher = TransactionalOutboxPublisher(publish_transport=failing_transport, max_retries=3)
        msg = publisher.enqueue("tenant-1", "events.fatal", {"data": "poison"})

        # Process 3 retry attempts
        publisher.process_pending_batch()
        assert msg.retry_count == 1
        assert msg.status == OutboxEventStatus.FAILED_RETRYABLE

        publisher.process_pending_batch()
        assert msg.retry_count == 2
        assert msg.status == OutboxEventStatus.FAILED_RETRYABLE

        stats3 = publisher.process_pending_batch()
        assert msg.retry_count == 3
        assert msg.status == OutboxEventStatus.DEAD_LETTERED
        assert msg.is_poison is True
        assert stats3["dead_lettered"] == 1
        assert len(publisher.get_dead_letter_messages()) == 1


class TestPhase45TransactionalInbox:
    def test_inbox_deduplication(self):
        inbox = TransactionalInboxDeduplicator()
        assert not inbox.is_duplicate("tenant-1", "msg-101")

        inbox.mark_processed("tenant-1", "msg-101")
        assert inbox.is_duplicate("tenant-1", "msg-101")

        # Duplicate processing raises ValueError
        with pytest.raises(ValueError, match="already processed"):
            inbox.mark_processed("tenant-1", "msg-101")

        # Different tenant with same message ID is isolated
        assert not inbox.is_duplicate("tenant-2", "msg-101")


class TestPhase45FencingProtocol:
    def test_five_step_downstream_fencing_protocol(self):
        handler = DownstreamFencingProtocolHandler()
        execution_count = 0

        def executor(p):
            nonlocal execution_count
            execution_count += 1
            return {"transferred": p["amount"]}

        resource_id = "account-12345"

        # Step A: Monotonic Advance (token=1) -> First execution
        status, res = handler.evaluate_and_execute(resource_id, 1, {"amount": 100}, executor)
        assert status == FencingProtocolStatus.EXECUTED
        assert res["transferred"] == 100
        assert execution_count == 1

        # Step B: Identical Replay (token=1, identical payload) -> 200 OK Cached Replay (zero re-execution)
        status, res = handler.evaluate_and_execute(resource_id, 1, {"amount": 100}, executor)
        assert status == FencingProtocolStatus.CACHED_REPLAY
        assert res["transferred"] == 100
        assert execution_count == 1  # Execution count unchanged!

        # Step C: Payload Collision (token=1, different payload) -> 409 Conflict
        with pytest.raises(PayloadCollisionError, match="PAYLOAD_COLLISION"):
            handler.evaluate_and_execute(resource_id, 1, {"amount": 999}, executor)

        # Step D: Monotonic Advance (token=2) -> Second execution
        status, res = handler.evaluate_and_execute(resource_id, 2, {"amount": 250}, executor)
        assert status == FencingProtocolStatus.EXECUTED
        assert execution_count == 2

        # Step E: Stale Token (token=1 < current_token=2) -> 412 Precondition Failed
        with pytest.raises(StaleFencingTokenError, match="STALE_FENCING_TOKEN"):
            handler.evaluate_and_execute(resource_id, 1, {"amount": 50}, executor)


class TestPhase45SideEffectReconciler:
    def test_reconciler_resolves_unknown_mutations(self):
        # Mock external probe confirming first op succeeded, second op did not execute
        def mock_probe(tenant_id, op_id):
            if op_id == "op-confirmed":
                return True
            if op_id == "op-never-reached":
                return False
            return None

        reconciler = SideEffectReconciler(downstream_probe_fn=mock_probe)
        effect1 = UnresolvedSideEffect(uuid4(), "t1", "op-confirmed", "ext-tx-1")
        effect2 = UnresolvedSideEffect(uuid4(), "t1", "op-never-reached", None)
        effect3 = UnresolvedSideEffect(uuid4(), "t1", "op-unreachable-api", None)

        reconciler.register_unresolved(effect1)
        reconciler.register_unresolved(effect2)
        reconciler.register_unresolved(effect3)

        stats = reconciler.reconcile_batch()
        assert stats["committed"] == 1
        assert stats["rejected"] == 1
        assert stats["still_unknown"] == 1

        assert effect1.resolution == ReconciledStatus.COMMITTED
        assert effect2.resolution == ReconciledStatus.REJECTED
        assert effect3.resolution == ReconciledStatus.STILL_UNKNOWN
