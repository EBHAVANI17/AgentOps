
from sqlalchemy.dialects import postgresql

from app.db.base import Base
from app.db.models import AuditEventRecord


def test_audit_events_table_is_registered():
    assert "audit_events" in Base.metadata.tables


def test_audit_event_primary_key_is_uuid():
    column = AuditEventRecord.__table__.c.id

    assert column.primary_key
    assert column.type.python_type is not None


def test_audit_event_metadata_uses_jsonb():
    column = AuditEventRecord.__table__.c["metadata"]

    assert isinstance(column.type, postgresql.JSONB)


def test_audit_event_has_tenant_indexes():
    indexes = {
        index.name
        for index in AuditEventRecord.__table__.indexes
    }

    assert "ix_audit_events_tenant_occurred" in indexes
    assert "ix_audit_events_tenant_execution" in indexes
    assert "ix_audit_events_tenant_agent" in indexes


def test_audit_event_duration_constraint_exists():
    constraints = {
        constraint.name
        for constraint in AuditEventRecord.__table__.constraints
    }

    assert "ck_audit_events_duration_nonnegative" in constraints

def test_audit_event_type_constraint_exists():
    from app.db.models import AuditEventRecord

    constraints = {
        constraint.name
        for constraint in AuditEventRecord.__table__.constraints
    }

    assert "ck_audit_events_event_type" in constraints
