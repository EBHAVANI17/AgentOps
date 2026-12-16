# audit10_baseline_fidelity_deep_check.py
import os
import re

workspace = os.path.abspath("agentops-platform")
m1_path = os.path.join(workspace, "migrations/versions/6df26d689931_create_audit_events_table.py")
m2_path = os.path.join(workspace, "migrations/versions/820852a2184e_secure_audit_events_with_rls_and_append_.py")
m3_path = os.path.join(workspace, "migrations/versions/f8477d88a64a_create_agents_and_credentials_tables_.py")
m4_path = os.path.join(workspace, "migrations/versions/881bcb83d7fa_add_preauth_credential_lookup_function.py")
boot_path = os.path.join(workspace, "tests/db/bootstrap_test_db.py")

with open(m1_path, "r", encoding="utf-8") as f: m1 = f.read()
with open(m2_path, "r", encoding="utf-8") as f: m2 = f.read()
with open(m3_path, "r", encoding="utf-8") as f: m3 = f.read()
with open(m4_path, "r", encoding="utf-8") as f: m4 = f.read()
with open(boot_path, "r", encoding="utf-8") as f: boot = f.read()

# Extract BOOTSTRAP_ALEMBIC_BASELINE_SQL
boot_sql = re.search(r'BOOTSTRAP_ALEMBIC_BASELINE_SQL\s*=\s*"""(.*?)"""', boot, re.DOTALL).group(1)

print("=== CHECKING OBJECTS ACROSS MIGRATIONS AND BOOTSTRAP ===")

# 1. audit_events columns
m1_cols = [
    ("id", "UUID", "NOT NULL", "PK"),
    ("event_type", "VARCHAR(32)", "NOT NULL"),
    ("occurred_at", "TIMESTAMPTZ", "NOT NULL"),
    ("execution_id", "VARCHAR(128)", "NOT NULL"),
    ("correlation_id", "VARCHAR(128)", "NOT NULL"),
    ("tenant_id", "VARCHAR(128)", "NOT NULL"),
    ("agent_id", "VARCHAR(128)", "NOT NULL"),
    ("tool_name", "VARCHAR(128)", "NOT NULL"),
    ("tool_version", "VARCHAR(32)", "NULL"),
    ("duration_ms", "FLOAT", "NULL"),
    ("error_code", "VARCHAR(128)", "NULL"),
    ("metadata", "JSONB", "NOT NULL")
]
print("1. audit_events columns check:")
for col, typ, nullab, *extra in m1_cols:
    pattern = rf"{col}\s+{typ}"
    found = re.search(pattern, boot_sql, re.IGNORECASE)
    print(f"  {col} ({typ}): {'FOUND' if found else 'MISSING'}")

# 2. constraints & indexes on audit_events
print("\n2. audit_events constraints & indexes:")
for item in [
    "ck_audit_events_event_type",
    "ck_audit_events_duration_nonnegative",
    "ix_audit_events_tenant_agent",
    "ix_audit_events_tenant_execution",
    "ix_audit_events_tenant_occurred"
]:
    print(f"  {item}: {'FOUND' if item in boot_sql else 'MISSING'}")

# 3. RLS, Triggers & Grants on audit_events
print("\n3. audit_events RLS & triggers:")
for item in [
    "ENABLE ROW LEVEL SECURITY",
    "FORCE ROW LEVEL SECURITY",
    "audit_events_tenant_select",
    "audit_events_tenant_insert",
    "reject_audit_event_mutation",
    "trg_audit_events_no_update_delete",
    "trg_audit_events_no_truncate",
    "GRANT SELECT, INSERT ON TABLE public.audit_events TO agentops_runtime"
]:
    print(f"  {item}: {'FOUND' if item in boot_sql else 'MISSING'}")

# 4. agents columns & constraints
print("\n4. agents table check:")
for item in [
    "tenant_id VARCHAR(128) NOT NULL",
    "agent_id VARCHAR(128) NOT NULL",
    "name VARCHAR(256) NOT NULL",
    "status VARCHAR(32) NOT NULL",
    "created_at TIMESTAMPTZ NOT NULL",
    "updated_at TIMESTAMPTZ NOT NULL",
    "ck_agents_status",
    "PRIMARY KEY (agent_id, tenant_id)",
    "uq_agents_tenant_agent",
    "ix_agents_tenant_agent",
    "ix_agents_tenant_status",
    "agents_admin_all",
    "agents_tenant_select"
]:
    print(f"  {item}: {'FOUND' if item in boot_sql else 'MISSING'}")

# 5. agent_credentials columns & constraints
print("\n5. agent_credentials table check:")
for item in [
    "credential_id UUID PRIMARY KEY",
    "tenant_id VARCHAR(128) NOT NULL",
    "agent_id VARCHAR(128) NOT NULL",
    "issuer VARCHAR(256) NOT NULL",
    "kid VARCHAR(128) NOT NULL",
    "algorithm VARCHAR(32) NOT NULL",
    "public_key_pem TEXT NOT NULL",
    "status VARCHAR(32) NOT NULL",
    "not_before TIMESTAMPTZ NOT NULL",
    "expires_at TIMESTAMPTZ NOT NULL",
    "created_at TIMESTAMPTZ NOT NULL",
    "revoked_at TIMESTAMPTZ",
    "rotation_group VARCHAR(128)",
    "ck_agent_credentials_algorithm",
    "ck_agent_credentials_status",
    "ck_agent_credentials_expiry_after_nbf",
    "uq_agent_credentials_issuer_kid",
    "ix_agent_credentials_kid",
    "ix_agent_credentials_tenant_agent",
    "ix_agent_credentials_tenant_status",
    "agent_credentials_admin_all",
    "agent_credentials_tenant_select"
]:
    print(f"  {item}: {'FOUND' if item in boot_sql else 'MISSING'}")

# 6. lookup_public_credential function
print("\n6. lookup_public_credential check:")
for item in [
    "FUNCTION public.lookup_public_credential",
    "p_issuer varchar(256)",
    "p_kid varchar(128)",
    "SECURITY DEFINER",
    "SET search_path = public, pg_temp",
    "OWNER TO agentops_db_owner",
    "REVOKE ALL ON FUNCTION public.lookup_public_credential(varchar(256), varchar(128)) FROM PUBLIC",
    "GRANT EXECUTE ON FUNCTION public.lookup_public_credential(varchar(256), varchar(128)) TO agentops_runtime"
]:
    print(f"  {item}: {'FOUND' if item in boot_sql else 'MISSING'}")

# 7. alembic_version table
print("\n7. alembic_version check:")
for item in [
    "public.alembic_version",
    "version_num VARCHAR(32)",
    "881bcb83d7fa"
]:
    print(f"  {item}: {'FOUND' if item in boot_sql else 'MISSING'}")
