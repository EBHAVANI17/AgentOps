import re

sql_contract_path = r'c:\Users\Bhavani\Agent Op\agentops-platform\docs\PHASE_2_5_V3_4_10_CORRECTED_SQL_CONTRACT.md'
with open(sql_contract_path, 'r', encoding='utf-8') as f:
    text = f.read()

# 1. Update Section 5: Add Canonical Partial Indexes
s5_target = """ALTER TABLE public.operator_reconciliation_records OWNER TO agentops_db_owner;
```"""

s5_replacement = """ALTER TABLE public.operator_reconciliation_records OWNER TO agentops_db_owner;

-- 5.9 Canonical Partial Indexes for Queue Operations & Reconciliation (AUDIT4-04)
CREATE INDEX IF NOT EXISTS idx_approval_outbox_queue
    ON public.approval_outbox (created_at, tenant_id, approval_id)
    WHERE status = 'pending_claim';

CREATE INDEX IF NOT EXISTS idx_operator_reconciliation_unresolved
    ON public.operator_reconciliation_records (tenant_id, created_at)
    WHERE resolution_decision = 'pending_manual_investigation';
```"""

if s5_target not in text:
    raise ValueError("s5_target not found in text")

text = text.replace(s5_target, s5_replacement, 1)
print("Section 5 updated successfully with canonical indexes.")

# 2. Update Assertions 1-8 (AUDIT4-08): Add AND table_type = 'BASE TABLE'
for tbl in [
    'approvals',
    'approval_outbox',
    'approval_worker_assignments',
    'approval_results',
    'operator_reconciliation_records',
    'gateway_security_config',
    'gateway_attestation_audit_records',
    'system_actors'
]:
    old_clause = f"WHERE table_schema = 'public' AND table_name = '{tbl}'\n               ) AS adrift"
    new_clause = f"WHERE table_schema = 'public' AND table_name = '{tbl}'\n                     AND table_type = 'BASE TABLE'\n               ) AS adrift"
    if old_clause not in text:
        raise ValueError(f"Table clause for {tbl} not found")
    text = text.replace(old_clause, new_clause, 1)

print("Assertions 1-8 updated with table_type = 'BASE TABLE'.")

# 3. Update Assertion 16 & 17 (AUDIT4-03)
old_a16 = """AND pg_catalog.pg_get_constraintdef(con.oid, true) ~ '^CHECK \\(\\(\\(event_type\\)::text = ANY \\(ARRAY\\[\\('reconciliation_sweep'::character varying\\)::text, \\('operator_resolution'::character varying\\)::text, \\('ambiguity_escalation'::character varying\\)::text\\]\\)\\)\\)$'"""
new_a16 = """AND pg_catalog.pg_get_constraintdef(con.oid, true) ~ '^CHECK \\(\\(\\(event_type\\)::text = ANY \\(ARRAY\\[\\('operator_resolution'::character varying\\)::text, \\('routine_dispatch_claim'::character varying\\)::text, \\('automatic_class_c_reconciliation'::character varying\\)::text\\]\\)\\)\\)$'"""

if old_a16 not in text:
    raise ValueError("old_a16 not found")
text = text.replace(old_a16, new_a16, 1)

old_a17 = """AND pg_catalog.pg_get_constraintdef(con.oid, true) ~ '^CHECK \\(\\(\\(resolution_decision\\)::text = ANY \\(ARRAY\\[\\('pending_manual_investigation'::character varying\\)::text, \\('marked_ambiguous'::character varying\\)::text, \\('manually_confirmed'::character varying\\)::text, \\('manually_aborted'::character varying\\)::text\\]\\)\\)\\)$'"""
new_a17 = """AND pg_catalog.pg_get_constraintdef(con.oid, true) ~ '^CHECK \\(\\(\\(resolution_decision\\)::text = ANY \\(ARRAY\\[\\('manually_confirmed'::character varying\\)::text, \\('manually_aborted'::character varying\\)::text, \\('claimed'::character varying\\)::text, \\('reconciled_expired'::character varying\\)::text\\]\\)\\)\\)$'"""

if old_a17 not in text:
    raise ValueError("old_a17 not found")
text = text.replace(old_a17, new_a17, 1)
print("Assertions 16 and 17 updated with canonical check constraint regex.")

# 4. Update Assertion 22 & 23 (AUDIT4-02): Change ON DELETE CASCADE to ON DELETE RESTRICT
old_a22 = "AND pg_catalog.pg_get_constraintdef(con.oid, true) = 'FOREIGN KEY (tenant_id, approval_id) REFERENCES approvals(tenant_id, approval_id) ON DELETE CASCADE'"
new_a22 = "AND pg_catalog.pg_get_constraintdef(con.oid, true) = 'FOREIGN KEY (tenant_id, approval_id) REFERENCES approvals(tenant_id, approval_id) ON DELETE RESTRICT'"

count_fk = text.count(old_a22)
if count_fk != 2:
    raise ValueError(f"Expected 2 occurrences of old_a22, found {count_fk}")
text = text.replace(old_a22, new_a22)
print(f"Assertions 22 and 23 updated to ON DELETE RESTRICT (replaced {count_fk} occurrences).")

# 5. Update Assertions 45-52 (AUDIT4-06): Remove AND p.polpermissive = true and update arem
for tbl, exp_cnt in [
    ('approvals', 1),
    ('approval_outbox', 2),
    ('approval_worker_assignments', 1),
    ('approval_results', 1),
    ('operator_reconciliation_records', 1),
    ('gateway_security_config', 1),
    ('gateway_attestation_audit_records', 1),
    ('system_actors', 1)
]:
    old_block = f"""WHERE n.nspname = 'public' AND c.relname = '{tbl}' AND p.polpermissive = true
               ) != {exp_cnt} AS adrift,
               'Ensure exactly {exp_cnt} permissive policy exists on public.{tbl}; drop any unauthorized policies.'::TEXT AS arem"""
    new_block = f"""WHERE n.nspname = 'public' AND c.relname = '{tbl}'
               ) != {exp_cnt} AS adrift,
               'Ensure exactly {exp_cnt} policies exist on public.{tbl}; drop any unauthorized policies.'::TEXT AS arem"""
    if old_block not in text:
        raise ValueError(f"Policy count block for {tbl} not found")
    text = text.replace(old_block, new_block, 1)

print("Assertions 45-52 updated to count all policies (permissive and restrictive).")

# 6. Update Assertions 79-84 (AUDIT4-01): Replace has_function_privilege('public', p.oid, 'EXECUTE')
old_acl = "has_function_privilege('public', p.oid, 'EXECUTE')"
new_acl = """(p.proacl IS NULL OR EXISTS (
                          SELECT 1 FROM pg_catalog.aclexplode(p.proacl)
                          WHERE grantee = 0 AND privilege_type = 'EXECUTE'
                      ))"""

count_acl = text.count(old_acl)
if count_acl != 6:
    raise ValueError(f"Expected 6 occurrences of old_acl, found {count_acl}")
text = text.replace(old_acl, new_acl)
print(f"Assertions 79-84 updated with aclexplode check (replaced {count_acl} occurrences).")

# Write updated text back to both files
with open(sql_contract_path, 'w', encoding='utf-8') as f:
    f.write(text)

mirror_contract_path = r'c:\Users\Bhavani\Agent Op\agentops-platform\docs\PHASE_2_5_V3_4_10_REVISION_1_10_CORRECTED_SQL_CONTRACT.md'
with open(mirror_contract_path, 'w', encoding='utf-8') as f:
    f.write(text)

print("Both SQL contract files written successfully.")
