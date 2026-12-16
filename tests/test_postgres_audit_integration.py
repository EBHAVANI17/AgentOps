
from datetime import datetime, timezone
from uuid import uuid4
import pytest
from pydantic import BaseModel
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from app.db.config import build_runtime_database_url, create_runtime_engine
from app.db.session import create_session_factory, tenant_session
from app.security.authorization import AuthorizationPolicy
from app.security.identity import AgentIdentity
from app.tools.audit import AuditEvent, AuditEventType
from app.tools.contracts import ToolContract, ToolRiskLevel
from app.tools.executor import (
    ToolArgumentValidationError,
    ToolExecutionFailed,
    ToolExecutor,
    ToolInvocationRequest,
)
from app.tools.postgres_audit import AuditPersistenceError, PostgresAuditSink
from app.tools.registry import ToolRegistry


class StatusArgs(BaseModel):
    service: str


def make_identity(tenant_id: str, permissions=None) -> AgentIdentity:
    return AgentIdentity(
        agent_id="test-agent",
        tenant_id=tenant_id,
        issuer="agentops-auth",
        subject_type="service",
        permissions=permissions if permissions is not None else frozenset({"tools:read"}),
    )


def make_contract() -> ToolContract:
    return ToolContract(
        name="status.checker",
        version="1.0.0",
        description="Check status",
        args_schema=StatusArgs,
        risk_level=ToolRiskLevel.LOW,
        required_permissions=frozenset({"tools:read"}),
        requires_approval=False,
    )


@pytest.fixture
def runtime_engine():
    engine = create_runtime_engine()
    yield engine
    engine.dispose()


@pytest.fixture
def session_factory(runtime_engine):
    return create_session_factory(runtime_engine)


@pytest.fixture
def postgres_sink(session_factory):
    return PostgresAuditSink(session_factory=session_factory)


def test_postgres_audit_sink_lifecycle_with_executor(postgres_sink):
    registry = ToolRegistry()

    def handler(args: StatusArgs):
        return {"service": args.service, "healthy": True}

    registry.register(make_contract(), handler)

    executor = ToolExecutor(
        registry=registry,
        authorization_policy=AuthorizationPolicy(),
        audit_sink=postgres_sink,
    )

    tenant_id = f"test-tenant-{uuid4()}"
    exec_id = f"exec-{uuid4()}"

    request = ToolInvocationRequest(
        tool_name="status.checker",
        tool_version="1.0.0",
        execution_id=exec_id,
        arguments={"service": "payment-api"},
        identity=make_identity(tenant_id),
    )

    result = executor.execute(request)
    assert result.output == {"service": "payment-api", "healthy": True}

    # Verify audit trail in PostgreSQL
    events = postgres_sink.find_by_execution(tenant_id, exec_id)
    assert len(events) == 3

    assert events[0].event_type == AuditEventType.EXECUTION_REQUESTED
    assert events[0].tool_name == "status.checker"
    assert events[0].tenant_id == tenant_id

    assert events[1].event_type == AuditEventType.EXECUTION_STARTED
    assert events[1].tool_name == "status.checker"

    assert events[2].event_type == AuditEventType.EXECUTION_SUCCEEDED
    assert events[2].tool_name == "status.checker"
    assert events[2].duration_ms is not None and events[2].duration_ms >= 0


def test_postgres_audit_tenant_isolation(postgres_sink):
    tenant_a = f"tenant-a-{uuid4()}"
    tenant_b = f"tenant-b-{uuid4()}"
    exec_id = f"exec-{uuid4()}"

    now = datetime.now(timezone.utc)
    event_a = AuditEvent(
        event_type=AuditEventType.EXECUTION_REQUESTED,
        occurred_at=now,
        execution_id=exec_id,
        correlation_id=f"corr-{uuid4()}",
        tenant_id=tenant_a,
        agent_id="agent-a",
        tool_name="status.checker",
    )

    postgres_sink.append(event_a)

    # Tenant A sees it
    events_a = postgres_sink.find_by_execution(tenant_a, exec_id)
    assert len(events_a) == 1
    assert events_a[0].execution_id == exec_id

    # Tenant B sees nothing
    events_b = postgres_sink.find_by_execution(tenant_b, exec_id)
    assert len(events_b) == 0

    all_b = postgres_sink.list_events(tenant_b)
    assert not any(e.execution_id == exec_id for e in all_b)


def test_postgres_cross_tenant_insert_denied(session_factory):
    tenant_a = f"tenant-a-{uuid4()}"
    tenant_b = f"tenant-b-{uuid4()}"

    sink_b = PostgresAuditSink(session_factory=session_factory)

    # Trying to insert an event claiming tenant_a via a session bound to tenant_b
    event_a = AuditEvent(
        event_type=AuditEventType.EXECUTION_REQUESTED,
        occurred_at=datetime.now(timezone.utc),
        execution_id=f"exec-{uuid4()}",
        correlation_id=f"corr-{uuid4()}",
        tenant_id=tenant_a,
        agent_id="attacker-agent",
        tool_name="status.checker",
    )

    # In tenant_session(tenant_b), RLS should reject inserting tenant_a
    with pytest.raises(DBAPIError):
        with tenant_session(tenant_b, session_factory=session_factory) as session:
            session.execute(
                text("""
                    INSERT INTO public.audit_events (
                        id, event_type, occurred_at, execution_id, correlation_id,
                        tenant_id, agent_id, tool_name, metadata
                    ) VALUES (
                        gen_random_uuid(), 'execution_requested', CURRENT_TIMESTAMP,
                        'exec-test', 'corr-test', :tenant_a, 'agent-1', 'tool-1', '{}'::jsonb
                    )
                """),
                {"tenant_a": tenant_a},
            )


def test_postgres_audit_persistence_across_process_restarts():
    tenant_id = f"tenant-restart-{uuid4()}"
    exec_id = f"exec-restart-{uuid4()}"

    # Process 1: Write an event
    engine1 = create_runtime_engine()
    factory1 = create_session_factory(engine1)
    sink1 = PostgresAuditSink(session_factory=factory1)

    event = AuditEvent(
        event_type=AuditEventType.EXECUTION_SUCCEEDED,
        occurred_at=datetime.now(timezone.utc),
        execution_id=exec_id,
        correlation_id=f"corr-{uuid4()}",
        tenant_id=tenant_id,
        agent_id="worker-1",
        tool_name="status.checker",
        tool_version="1.0.0",
        duration_ms=25.5,
        metadata=(("risk_level", "low"),),
    )
    sink1.append(event)

    # Dispose Process 1 completely
    engine1.dispose()

    # Process 2: Fresh engine, fresh session factory, fresh sink
    engine2 = create_runtime_engine()
    factory2 = create_session_factory(engine2)
    sink2 = PostgresAuditSink(session_factory=factory2)

    try:
        events = sink2.find_by_execution(tenant_id, exec_id)
        assert len(events) == 1
        restored = events[0]
        assert restored.execution_id == exec_id
        assert restored.agent_id == "worker-1"
        assert restored.duration_ms == 25.5
        assert restored.metadata == (("risk_level", "low"),)
    finally:
        engine2.dispose()


def test_postgres_audit_tamper_resistance(runtime_engine):
    tenant_id = f"tenant-tamper-{uuid4()}"
    event_id = str(uuid4())

    with runtime_engine.connect() as conn:
        with conn.begin():
            conn.execute(
                text("SELECT set_config('app.tenant_id', :tenant_id, true)"),
                {"tenant_id": tenant_id},
            )
            conn.execute(
                text("""
                    INSERT INTO public.audit_events (
                        id, event_type, occurred_at, execution_id, correlation_id,
                        tenant_id, agent_id, tool_name, metadata
                    ) VALUES (
                        CAST(:id AS uuid), 'execution_requested', CURRENT_TIMESTAMP,
                        'exec-tamper', 'corr-tamper', :tenant_id, 'agent-tamper', 'tool-tamper', '{}'::jsonb
                    )
                """),
                {"id": event_id, "tenant_id": tenant_id},
            )

        # Attempt UPDATE -> denied
        with pytest.raises(DBAPIError):
            with conn.begin():
                conn.execute(
                    text("SELECT set_config('app.tenant_id', :tenant_id, true)"),
                    {"tenant_id": tenant_id},
                )
                conn.execute(
                    text("UPDATE public.audit_events SET agent_id = 'hacked' WHERE id = CAST(:id AS uuid)"),
                    {"id": event_id},
                )

        # Attempt DELETE -> denied
        with pytest.raises(DBAPIError):
            with conn.begin():
                conn.execute(
                    text("SELECT set_config('app.tenant_id', :tenant_id, true)"),
                    {"tenant_id": tenant_id},
                )
                conn.execute(
                    text("DELETE FROM public.audit_events WHERE id = CAST(:id AS uuid)"),
                    {"id": event_id},
                )

        # Attempt TRUNCATE -> denied
        with pytest.raises(DBAPIError):
            with conn.begin():
                conn.execute(text("TRUNCATE TABLE public.audit_events"))


def test_postgres_audit_executor_denial_recorded(postgres_sink):
    registry = ToolRegistry()
    registry.register(make_contract(), lambda args: {"ok": True})

    executor = ToolExecutor(
        registry=registry,
        authorization_policy=AuthorizationPolicy(),
        audit_sink=postgres_sink,
    )

    tenant_id = f"tenant-denial-{uuid4()}"
    exec_id = f"exec-denial-{uuid4()}"

    # Agent with no permissions
    unauthorized_identity = make_identity(tenant_id, permissions=frozenset())

    request = ToolInvocationRequest(
        tool_name="status.checker",
        tool_version="1.0.0",
        execution_id=exec_id,
        arguments={"service": "auth-service"},
        identity=unauthorized_identity,
    )

    from app.security.authorization import AuthorizationDenied
    with pytest.raises(AuthorizationDenied):
        executor.execute(request)

    events = postgres_sink.find_by_execution(tenant_id, exec_id)
    assert len(events) == 2
    assert events[0].event_type == AuditEventType.EXECUTION_REQUESTED
    assert events[1].event_type == AuditEventType.EXECUTION_DENIED
    assert events[1].error_code == "AUTHORIZATION_DENIED"


def test_postgres_audit_executor_failure_recorded(postgres_sink):
    registry = ToolRegistry()

    def crashing_handler(args: StatusArgs):
        raise RuntimeError("Service crashed unexpectedly")

    registry.register(make_contract(), crashing_handler)

    executor = ToolExecutor(
        registry=registry,
        authorization_policy=AuthorizationPolicy(),
        audit_sink=postgres_sink,
    )

    tenant_id = f"tenant-crash-{uuid4()}"
    exec_id = f"exec-crash-{uuid4()}"

    request = ToolInvocationRequest(
        tool_name="status.checker",
        tool_version="1.0.0",
        execution_id=exec_id,
        arguments={"service": "broken-service"},
        identity=make_identity(tenant_id),
    )

    with pytest.raises(ToolExecutionFailed):
        executor.execute(request)

    events = postgres_sink.find_by_execution(tenant_id, exec_id)
    assert len(events) == 3
    assert events[0].event_type == AuditEventType.EXECUTION_REQUESTED
    assert events[1].event_type == AuditEventType.EXECUTION_STARTED
    assert events[2].event_type == AuditEventType.EXECUTION_FAILED
    assert events[2].error_code == "HANDLER_EXECUTION_FAILED"
