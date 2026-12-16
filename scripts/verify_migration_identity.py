
import sys
from pathlib import Path
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from sqlalchemy import create_engine, text
from sqlalchemy.exc import DBAPIError

from app.db.config import build_runtime_database_url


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
                    text("SELECT COUNT(*) FROM public.audit_events")
                ).scalar_one()

                assert count == 0, (
                    f"Expected no rows without tenant context, got {count}"
                )

            print("PASS: No tenant context exposes no rows.")

            # Test 2: Insert a tenant A event.
            with connection.begin():
                connection.execute(
                    text("""
                        SELECT set_config(
                            'app.tenant_id',
                            :tenant_id,
                            true
                        )
                    """),
                    {"tenant_id": tenant_a},
                )

                connection.execute(
                    text("""
                        INSERT INTO public.audit_events (
                            id,
                            event_type,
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
                        "tenant_id": tenant_a,
                    },
                )

            print("PASS: Tenant A can insert its own event.")

            # Test 3: Tenant A can read its own event.
            with connection.begin():
                connection.execute(
                    text("""
                        SELECT set_config(
                            'app.tenant_id',
                            :tenant_id,
                            true
                        )
                    """),
                    {"tenant_id": tenant_a},
                )

                count = connection.execute(
                    text("""
                        SELECT COUNT(*)
                        FROM public.audit_events
                        WHERE id = :event_id
                    """),
                    {"event_id": event_id},
                ).scalar_one()

                assert count == 1

            print("PASS: Tenant A can read its own event.")

            # Test 4: Tenant B cannot read Tenant A's event.
            with connection.begin():
                connection.execute(
                    text("""
                        SELECT set_config(
                            'app.tenant_id',
                            :tenant_id,
                            true
                        )
                    """),
                    {"tenant_id": tenant_b},
                )

                count = connection.execute(
                    text("""
                        SELECT COUNT(*)
                        FROM public.audit_events
                        WHERE id = :event_id
                    """),
                    {"event_id": event_id},
                ).scalar_one()

                assert count == 0

            print("PASS: Tenant B cannot read Tenant A's event.")

            # Test 5: Tenant B cannot insert an event labelled Tenant A.
            try:
                with connection.begin():
                    connection.execute(
                        text("""
                            SELECT set_config(
                                'app.tenant_id',
                                :tenant_id,
                                true
                            )
                        """),
                        {"tenant_id": tenant_b},
                    )

                    connection.execute(
                        text("""
                            INSERT INTO public.audit_events (
                                id,
                                event_type,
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
                                :execution_id,
                                :correlation_id,
                                :tenant_id,
                                'security-test-agent',
                                'deployment.status',
                                CAST('{}' AS jsonb)
                            )
                        """),
                        {
                            "id": str(uuid4()),
                            "execution_id": f"exec-{uuid4()}",
                            "correlation_id": f"corr-{uuid4()}",
                            "tenant_id": tenant_a,
                        },
                    )

                raise AssertionError(
                    "Cross-tenant insert unexpectedly succeeded."
                )

            except DBAPIError:
                print(
                    "PASS: Cross-tenant insert rejected by PostgreSQL RLS."
                )

            # Test 6: Runtime cannot UPDATE.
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

                raise AssertionError("UPDATE unexpectedly succeeded.")

            except DBAPIError:
                print("PASS: Runtime UPDATE is denied.")

            # Test 7: Runtime cannot DELETE.
            try:
                with connection.begin():
                    connection.execute(
                        text("""
                            DELETE FROM public.audit_events
                            WHERE id = :event_id
                        """),
                        {"event_id": event_id},
                    )

                raise AssertionError("DELETE unexpectedly succeeded.")

            except DBAPIError:
                print("PASS: Runtime DELETE is denied.")

            # Test 8: Tenant context must not leak between transactions.
            with connection.begin():
                count = connection.execute(
                    text("SELECT COUNT(*) FROM public.audit_events")
                ).scalar_one()

                assert count == 0

            print("PASS: Tenant context does not leak between transactions.")

        print("\nALL AUDIT SECURITY CHECKS PASSED.")

    finally:
        engine.dispose()


if __name__ == "__main__":
    main()
