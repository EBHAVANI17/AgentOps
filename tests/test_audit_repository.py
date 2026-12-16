
from datetime import datetime, timezone
import pytest
from unittest.mock import MagicMock

from app.db.models import AuditEventRecord
from app.db.repository import (
    AuditRepository,
    event_to_record,
    record_to_event,
    sanitize_audit_metadata,
)
from app.tools.audit import AuditEvent, AuditEventType


def test_sanitize_audit_metadata_valid():
    raw = (
        ("risk_level", "low"),
        ("approval_required", False),
        ("retry_count", 3),
        ("latency", 42.5),
        ("extra_note", None),
    )
    result = sanitize_audit_metadata(raw)
    assert result == {
        "risk_level": "low",
        "approval_required": False,
        "retry_count": 3,
        "latency": 42.5,
        "extra_note": None,
    }


@pytest.mark.parametrize(
    "forbidden_key",
    [
        "arguments",
        "raw_args",
        "output",
        "raw_output",
        "token",
        "secret",
        "password",
        "authorization",
        "user_secret_key",
        "api_password",
    ],
)
def test_sanitize_audit_metadata_rejects_sensitive_keys(forbidden_key):
    with pytest.raises(ValueError, match="forbidden"):
        sanitize_audit_metadata(((forbidden_key, "data"),))


def test_sanitize_audit_metadata_rejects_non_primitive_values():
    with pytest.raises(TypeError, match="primitive"):
        sanitize_audit_metadata((("payload", {"nested": "dict"}),))

    with pytest.raises(TypeError, match="primitive"):
        sanitize_audit_metadata((("items", [1, 2, 3]),))


def test_event_to_record_mapping():
    now = datetime.now(timezone.utc)
    event = AuditEvent(
        event_type=AuditEventType.EXECUTION_SUCCEEDED,
        occurred_at=now,
        execution_id="exec-123",
        correlation_id="corr-456",
        tenant_id="tenant-abc",
        agent_id="agent-007",
        tool_name="status_checker",
        tool_version="1.0.0",
        duration_ms=12.34,
        error_code=None,
        metadata=(("risk_level", "low"),),
    )

    record = event_to_record(event)

    assert record.event_type == "execution_succeeded"
    assert record.occurred_at == now
    assert record.execution_id == "exec-123"
    assert record.correlation_id == "corr-456"
    assert record.tenant_id == "tenant-abc"
    assert record.agent_id == "agent-007"
    assert record.tool_name == "status_checker"
    assert record.tool_version == "1.0.0"
    assert record.duration_ms == 12.34
    assert record.error_code is None
    assert record.event_metadata == {"risk_level": "low"}


def test_record_to_event_roundtrip():
    now = datetime.now(timezone.utc)
    event = AuditEvent(
        event_type=AuditEventType.EXECUTION_FAILED,
        occurred_at=now,
        execution_id="exec-999",
        correlation_id="corr-888",
        tenant_id="tenant-xyz",
        agent_id="agent-1",
        tool_name="deployer",
        tool_version="2.1.0",
        duration_ms=45.67,
        error_code="TIMEOUT",
        metadata=(("reason", "upstream_timeout"),),
    )

    record = event_to_record(event)
    restored = record_to_event(record)

    assert restored.event_type == event.event_type
    assert restored.occurred_at == event.occurred_at
    assert restored.execution_id == event.execution_id
    assert restored.correlation_id == event.correlation_id
    assert restored.tenant_id == event.tenant_id
    assert restored.agent_id == event.agent_id
    assert restored.tool_name == event.tool_name
    assert restored.tool_version == event.tool_version
    assert restored.duration_ms == event.duration_ms
    assert restored.error_code == event.error_code
    assert restored.metadata == event.metadata


def test_audit_repository_record_event():
    mock_session = MagicMock()
    repo = AuditRepository(mock_session)

    now = datetime.now(timezone.utc)
    event = AuditEvent(
        event_type=AuditEventType.EXECUTION_REQUESTED,
        occurred_at=now,
        execution_id="exec-1",
        correlation_id="corr-1",
        tenant_id="tenant-1",
        agent_id="agent-1",
        tool_name="tool_a",
    )

    rec = repo.record_event(event)

    mock_session.add.assert_called_once_with(rec)
    mock_session.flush.assert_called_once()
    assert rec.execution_id == "exec-1"
