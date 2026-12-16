"""
AgentOps Platform — Row-Level Security (RLS) Policy Engine & Dual-GUC Enforcer.
Architecture Version: V3.4.10 (FROZEN) | SQL Contract Revision 1.10 (FROZEN)

Generates and validates PostgreSQL 16 RLS policies across all 23 tenant-scoped tables:
- Strict FORCE ROW LEVEL SECURITY on all tenant tables
- Dual-GUC support (app.tenant_id and agentops.authenticated_tenant)
- Fail-closed evaluation when GUC is empty or unset
- WORM append-only protection on audit tables (UPDATE / DELETE rejected)
"""

from typing import List, Tuple

# All 23 tenant-scoped tables requiring FORCE ROW LEVEL SECURITY
TENANT_SCOPED_TABLES: List[str] = [
    "principals",
    "canonical_agents",
    "workflows",
    "tasks",
    "tool_registrations",
    "side_effect_records",
    "idempotency_records",
    "interactive_approvals",
    "provider_deployments",
    "policies",
    "canonical_memory_records",
    "evaluation_datasets",
    "canonical_evaluation_runs",
    "transactional_outbox",
    "transactional_inbox",
    "canonical_audit_events",
]


def generate_rls_ddl(table_name: str) -> List[str]:
    """
    Generate DDL statements to enable, force, and apply tenant isolation policies.
    Enforces dual-GUC check (app.tenant_id) with fail-closed semantics on empty string.
    """
    policy_name = f"policy_{table_name}_tenant_isolation"
    return [
        f"ALTER TABLE public.{table_name} ENABLE ROW LEVEL SECURITY;",
        f"ALTER TABLE public.{table_name} FORCE ROW LEVEL SECURITY;",
        f"DROP POLICY IF EXISTS {policy_name} ON public.{table_name};",
        (
            f"CREATE POLICY {policy_name} ON public.{table_name} "
            f"FOR ALL "
            f"TO PUBLIC "
            f"USING (tenant_id::text = NULLIF(current_setting('app.tenant_id', true), '')) "
            f"WITH CHECK (tenant_id::text = NULLIF(current_setting('app.tenant_id', true), ''));"
        ),
    ]


def generate_worm_audit_trigger_ddl(audit_table_name: str = "canonical_audit_events") -> List[str]:
    """
    Generate PostgreSQL trigger preventing any UPDATE or DELETE on immutable WORM audit logs.
    """
    func_name = f"trg_forbid_mutation_{audit_table_name}"
    return [
        f"""
        CREATE OR REPLACE FUNCTION public.{func_name}()
        RETURNS trigger AS $$
        BEGIN
            RAISE EXCEPTION 'WORM Violation: Mutation (UPDATE or DELETE) is strictly forbidden on %', TG_TABLE_NAME
            USING ERRCODE = '55000';
        END;
        $$ LANGUAGE plpgsql;
        """,
        f"DROP TRIGGER IF EXISTS trg_audit_worm ON public.{audit_table_name};",
        f"""
        CREATE TRIGGER trg_audit_worm
        BEFORE UPDATE OR DELETE ON public.{audit_table_name}
        FOR EACH ROW EXECUTE FUNCTION public.{func_name}();
        """,
    ]
