
"""Secure audit events with RLS and append-only enforcement.

Revision ID: 820852a2184e
Revises: 6df26d689931
"""

from alembic import op


revision = "820852a2184e"
down_revision = "6df26d689931"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # 1. Remove any implicit or previously granted table permissions.
    op.execute("""
        REVOKE ALL PRIVILEGES
        ON TABLE public.audit_events
        FROM PUBLIC, agentops_runtime;
    """)

    # 2. Enable and force Row-Level Security.
    op.execute("""
        ALTER TABLE public.audit_events
        ENABLE ROW LEVEL SECURITY;
    """)

    op.execute("""
        ALTER TABLE public.audit_events
        FORCE ROW LEVEL SECURITY;
    """)

    # 3. Tenant-scoped SELECT policy.
    # Missing tenant context means no rows are visible.
    op.execute("""
        CREATE POLICY audit_events_tenant_select
        ON public.audit_events
        FOR SELECT
        TO agentops_runtime
        USING (
            tenant_id = NULLIF(
                current_setting('app.tenant_id', true),
                ''
            )
        );
    """)

    # 4. Tenant-scoped INSERT policy.
    # The inserted row must belong to the active tenant.
    op.execute("""
        CREATE POLICY audit_events_tenant_insert
        ON public.audit_events
        FOR INSERT
        TO agentops_runtime
        WITH CHECK (
            tenant_id = NULLIF(
                current_setting('app.tenant_id', true),
                ''
            )
        );
    """)

    # 5. Create a database trigger function that rejects mutations.
    op.execute("""
        CREATE FUNCTION public.reject_audit_event_mutation()
        RETURNS trigger
        LANGUAGE plpgsql
        SET search_path = pg_catalog, public
        AS $$
        BEGIN
            RAISE EXCEPTION
                'audit_events is append-only; mutation rejected'
                USING ERRCODE = '55000';
        END;
        $$;
    """)

    # 6. Prevent UPDATE and DELETE operations.
    op.execute("""
        CREATE TRIGGER trg_audit_events_no_update_delete
        BEFORE UPDATE OR DELETE
        ON public.audit_events
        FOR EACH ROW
        EXECUTE FUNCTION public.reject_audit_event_mutation();
    """)

    # 7. Prevent TRUNCATE operations.
    op.execute("""
        CREATE TRIGGER trg_audit_events_no_truncate
        BEFORE TRUNCATE
        ON public.audit_events
        FOR EACH STATEMENT
        EXECUTE FUNCTION public.reject_audit_event_mutation();
    """)

    # 8. Restrict direct execution of the trigger function.
    op.execute("""
        REVOKE ALL
        ON FUNCTION public.reject_audit_event_mutation()
        FROM PUBLIC;
    """)

    # 9. Grant only the permissions required by the runtime.
    op.execute("""
        GRANT SELECT, INSERT
        ON TABLE public.audit_events
        TO agentops_runtime;
    """)


def downgrade() -> None:
    # Remove runtime permissions.
    op.execute("""
        REVOKE ALL PRIVILEGES
        ON TABLE public.audit_events
        FROM agentops_runtime;
    """)

    # Remove append-only triggers.
    op.execute("""
        DROP TRIGGER IF EXISTS trg_audit_events_no_truncate
        ON public.audit_events;
    """)

    op.execute("""
        DROP TRIGGER IF EXISTS trg_audit_events_no_update_delete
        ON public.audit_events;
    """)

    op.execute("""
        DROP FUNCTION IF EXISTS
        public.reject_audit_event_mutation();
    """)

    # Remove tenant policies.
    op.execute("""
        DROP POLICY IF EXISTS audit_events_tenant_insert
        ON public.audit_events;
    """)

    op.execute("""
        DROP POLICY IF EXISTS audit_events_tenant_select
        ON public.audit_events;
    """)

    # Restore the table's pre-RLS behavior.
    op.execute("""
        ALTER TABLE public.audit_events
        NO FORCE ROW LEVEL SECURITY;
    """)

    op.execute("""
        ALTER TABLE public.audit_events
        DISABLE ROW LEVEL SECURITY;
    """)
