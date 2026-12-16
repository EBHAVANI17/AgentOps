
import sys
from pathlib import Path
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from sqlalchemy import create_engine, text
from sqlalchemy.exc import DBAPIError

from app.db.config import build_runtime_database_url


def set_tenant_context(connection, tenant_id: str) -> None:
    """Set tenant context for the current transaction only."""
    connection.execute(
        text("""
            SELECT set_config(
                'app.tenant_id',
                :tenant_id,
                true
            )
        """),
        {"tenant_id": tenant_id},
    )


def insert_audit_event(
    connection,
    *,
    event_id: str,
    tenant_id: str,
) -> None:
    """Insert a minimal valid audit event."""
    connection.execute(
        text("""
            INSERT INTO public.audit_events (
                id,
                event_type,
                occurred_at,
                execution_id,
                correlation_id,
                tenant_id,
                agent_id,
                tool_name,
                metadata
            )
            VALUES (
                :id,
                'execution_requested',
                CURRENT_TIMESTAMP,
                :execution_id,
                :correlation_id,
                :tenant_id,
                'security-test-agent',
                'deployment.status',
                CAST('{}' AS jsonb)
            )
        """),
        {
            "id": event_id,
            "execution_id": f"exec-{uuid4()}",
            "correlation_id": f"corr-{uuid4()}",
            "tenant_id": tenant_id,
        },
    )


def main():
    engine = create_engine(
        build_runtime_database_url(),
        pool_pre_ping=True,
    )

    tenant_a = f"security-test-a-{uuid4()}"
    tenant_b = f"security-test-b-{uuid4()}"
    event_id = str(uuid4())

    try:
        with engine.connect() as connection:

            # Test 1: No tenant context must expose no rows.
            with connection.begin():
                count = connection.execute(
                    text("""
                        SELECT COUNT(*)
                        FROM public.audit_events
                    """)
                ).scalar_one()

                assert count == 0, (
                    f"Expected no rows without tenant context, got {count}"
                )

            print("PASS: No tenant context exposes no rows.")

            # Test 2: Tenant A can insert its own event.
            with connection.begin():
                set_tenant_context(connection, tenant_a)

                insert_audit_event(
                    connection,
                    event_id=event_id,
                    tenant_id=tenant_a,
                )

            print("PASS: Tenant A can insert its own event.")

            # Test 3: Tenant A can read its own event.
            with connection.begin():
                set_tenant_context(connection, tenant_a)

                count = connection.execute(
                    text("""
                        SELECT COUNT(*)
                        FROM public.audit_events
                        WHERE id = :event_id
                    """),
                    {"event_id": event_id},
                ).scalar_one()

                assert count == 1, (
                    f"Expected Tenant A to see one event, got {count}"
                )

            print("PASS: Tenant A can read its own event.")

            # Test 4: Tenant B cannot read Tenant A's event.
            with connection.begin():
                set_tenant_context(connection, tenant_b)

                count = connection.execute(
                    text("""
                        SELECT COUNT(*)
                        FROM public.audit_events
                        WHERE id = :event_id
                    """),
                    {"event_id": event_id},
                ).scalar_one()

                assert count == 0, (
                    "Tenant B unexpectedly accessed Tenant A's event."
                )

            print("PASS: Tenant B cannot read Tenant A's event.")

            # Test 5: Tenant B cannot insert an event belonging to Tenant A.
            try:
                with connection.begin():
                    set_tenant_context(connection, tenant_b)

                    insert_audit_event(
                        connection,
                        event_id=str(uuid4()),
                        tenant_id=tenant_a,
                    )

                raise AssertionError(
                    "Cross-tenant insert unexpectedly succeeded."
                )

            except DBAPIError:
                print(
                    "PASS: Cross-tenant insert rejected by PostgreSQL RLS."
                )

            # Test 6: Runtime cannot UPDATE audit records.
            try:
                with connection.begin():
                    connection.execute(
                        text("""
                            UPDATE public.audit_events
                            SET agent_id = 'tampered'
                            WHERE id = :event_id
                        """),
                        {"event_id": event_id},
                    )

                raise AssertionError(
                    "UPDATE unexpectedly succeeded."
                )

            except DBAPIError:
                print("PASS: Runtime UPDATE is denied.")

            # Test 7: Runtime cannot DELETE audit records.
            try:
                with connection.begin():
                    connection.execute(
                        text("""
                            DELETE FROM public.audit_events
                            WHERE id = :event_id
                        """),
                        {"event_id": event_id},
                    )

                raise AssertionError(
                    "DELETE unexpectedly succeeded."
                )

            except DBAPIError:
                print("PASS: Runtime DELETE is denied.")

            # Test 8: Runtime cannot TRUNCATE audit records.
            try:
                with connection.begin():
                    connection.execute(
                        text("TRUNCATE TABLE public.audit_events")
                    )

                raise AssertionError(
                    "TRUNCATE unexpectedly succeeded."
                )

            except DBAPIError:
                print("PASS: Runtime TRUNCATE is denied.")

            # Test 9: Transaction-local tenant context must not leak on same connection.
            with connection.begin():
                count = connection.execute(
                    text("""
                        SELECT COUNT(*)
                        FROM public.audit_events
                    """)
                ).scalar_one()

                assert count == 0, (
                    "Tenant context leaked into a subsequent transaction."
                )

            print(
                "PASS: Tenant context does not leak between transactions."
            )

        # Test 10: Connection-pool tenant context isolation across checkouts
        with engine.connect() as conn1:
            with conn1.begin():
                set_tenant_context(conn1, tenant_a)
                count1 = conn1.execute(
                    text("""
                        SELECT COUNT(*)
                        FROM public.audit_events
                        WHERE id = :event_id
                    """),
                    {"event_id": event_id},
                ).scalar_one()
                assert count1 == 1

        with engine.connect() as conn2:
            with conn2.begin():
                setting = conn2.execute(
                    text("SELECT current_setting('app.tenant_id', true)")
                ).scalar()
                assert setting is None or setting == "", (
                    f"Leaked tenant_id in pooled connection: {setting}"
                )
                count2 = conn2.execute(
                    text("SELECT COUNT(*) FROM public.audit_events")
                ).scalar_one()
                assert count2 == 0, (
                    f"Pooled connection checkout exposed {count2} rows"
                )

        # Also verify that a rolled back transaction does not leak tenant context
        with engine.connect() as conn3:
            try:
                with conn3.begin():
                    set_tenant_context(conn3, tenant_a)
                    raise RuntimeError("Simulated transaction failure")
            except RuntimeError:
                pass

        with engine.connect() as conn4:
            with conn4.begin():
                setting = conn4.execute(
                    text("SELECT current_setting('app.tenant_id', true)")
                ).scalar()
                assert setting is None or setting == "", (
                    f"Leaked tenant_id after rollback: {setting}"
                )
                count4 = conn4.execute(
                    text("SELECT COUNT(*) FROM public.audit_events")
                ).scalar_one()
                assert count4 == 0, (
                    f"Pooled connection after rollback exposed {count4} rows"
                )

        print("PASS: Connection pool isolates tenant context across checkouts and rollbacks.")

        print("\nALL 10 AUDIT SECURITY CHECKS PASSED.")

    finally:
        engine.dispose()


if __name__ == "__main__":
    main()
