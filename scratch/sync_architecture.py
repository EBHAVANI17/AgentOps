sql_contract_path = r'c:\Users\Bhavani\Agent Op\agentops-platform\docs\PHASE_2_5_V3_4_10_CORRECTED_SQL_CONTRACT.md'
arch_path = r'c:\Users\Bhavani\Agent Op\agentops-platform\docs\PHASE_2_5_V3_4_10_ARCHITECTURE.md'

with open(sql_contract_path, 'r', encoding='utf-8') as f:
    sql_text = f.read()

with open(arch_path, 'r', encoding='utf-8') as f:
    arch_text = f.read()

# 1. Update Section 5 in arch_text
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

if s5_target not in arch_text:
    raise ValueError("s5_target not found in ARCHITECTURE.md")

arch_text = arch_text.replace(s5_target, s5_replacement, 1)
print("Section 5 updated in ARCHITECTURE.md.")

# 2. Update Section 14 in arch_text with verify_schema_drift
s14_start = sql_text.find('CREATE OR REPLACE FUNCTION public.verify_schema_drift()')
s14_end = sql_text.find('ALTER FUNCTION public.verify_schema_drift() OWNER TO agentops_db_owner;', s14_start) + len('ALTER FUNCTION public.verify_schema_drift() OWNER TO agentops_db_owner;')
sql_func = sql_text[s14_start:s14_end].strip()

sec14_marker = "## 14. Complete Schema Drift Detection Verification Function (Item 38, AUDIT-10-14, NEW-10-06)\n\n```\n\n## 3. Authoritative Worker Assignment"
sec14_replacement = f"## 14. Complete Schema Drift Detection Verification Function (Item 38, AUDIT-10-14, NEW-10-06)\n\n```sql\n{sql_func}\n```\n\n---\n\n## 3. Authoritative Worker Assignment"

if sec14_marker not in arch_text:
    raise ValueError("sec14_marker not found in ARCHITECTURE.md")

arch_text = arch_text.replace(sec14_marker, sec14_replacement, 1)
print("Section 14 updated in ARCHITECTURE.md.")

with open(arch_path, 'w', encoding='utf-8') as f:
    f.write(arch_text)

print("ARCHITECTURE.md synchronized successfully.")
