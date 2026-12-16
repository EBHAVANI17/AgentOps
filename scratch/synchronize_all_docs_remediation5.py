import os
import re
import hashlib

print("Starting synchronization of companion documents for Targeted Remediation 5...")

# 1. Update SCHEMA_VERIFIER_CONTRACT.md
sql_contract_path = r"c:\Users\Bhavani\Agent Op\agentops-platform\docs\PHASE_2_5_V3_4_10_CORRECTED_SQL_CONTRACT.md"
verifier_contract_path = r"c:\Users\Bhavani\Agent Op\agentops-platform\docs\PHASE_2_5_V3_4_10_REVISION_1_10_SCHEMA_VERIFIER_CONTRACT.md"

with open(sql_contract_path, "r", encoding="utf-8") as f:
    sql = f.read()

# Extract all 95 assertions from Section 14
p_start = sql.find("WITH assertions_suite AS (")
marker = ")\n    SELECT aid, atype, aobj, adrift, arem"
p_suite_end = sql.find(marker, p_start)
if p_suite_end == -1:
    marker = ")\r\n    SELECT aid, atype, aobj, adrift, arem"
    p_suite_end = sql.find(marker, p_start)

suite_body = sql[p_start + len("WITH assertions_suite AS ("):p_suite_end].strip()
parts = re.split(r'\s+UNION\s+ALL\s+', suite_body)
print(f"Extracted {len(parts)} assertions from SQL contract.")

# Build table rows for SCHEMA_VERIFIER_CONTRACT.md
table_rows = []
category_descs = {
    'TABLE': "Verifies existence of base table `{obj}` in `information_schema.tables` where `table_schema = 'public'` and `table_type = 'BASE TABLE'`.",
    'COLUMN': "Verifies `{obj}` column exists with `is_nullable = 'NO'`.",
    'CONSTRAINT_CHECK': "Verifies `{obj}` check constraint is validated and enforces domain enums.",
    'CONSTRAINT_UNIQUE': "Verifies `{obj}` unique constraint is validated and non-deferrable.",
    'CONSTRAINT_FK': "Verifies `{obj}` foreign key constraint is validated with `ON DELETE RESTRICT`.",
    'INDEX': "Verifies `{obj}` partial index exists, is valid, and matches canonical predicate.",
    'RLS_FORCE': "Verifies Row-Level Security is both enabled and forced (`relforcerowsecurity = true`) on `{obj}`.",
    'RLS_POLICY': "Verifies `{obj}` policy matches exact canonical command, role, and AST expressions.",
    'RLS_POLICY_COUNT': "Verifies `{obj}` has exactly expected number of total policies (detects rogue policies).",
    'TRIGGER': "Verifies `{obj}` trigger is active on table.",
    'TRIGGER_FUNC': "Verifies `{obj}` trigger function is compiled with security settings.",
    'PROCEDURE_SIGNATURE': "Verifies canonical signature of routine `{obj}` (parameters, return type, and `prokind = 'f'`).",
    'ROUTINE_SINGLETON': "Verifies exactly 1 function named `public.{obj}` exists with `prokind = 'f'` (detects rogue overloads).",
    'ROUTINE_SECURITY': "Verifies routine `{obj}` enforces `SECURITY DEFINER` and immutable `search_path`.",
    'ROUTINE_OWNER': "Verifies routine `{obj}` is owned by designated administrative role.",
    'ROUTINE_GRANT_EXECUTE': "Verifies designated authorized role holds EXECUTE privilege on routine `{obj}`.",
    'ROUTINE_REVOKE_PUBLIC': "Verifies routine `{obj}` has been explicitly revoked from PUBLIC across all overloads.",
    'ROUTINE_RESTRICT_UNAUTHORIZED': "Verifies unauthorized application roles have 0 execute rights on routine `{obj}` across all overloads."
}

for idx, p in enumerate(parts):
    m = re.search(r'SELECT\s+(\d+)\s+AS\s+aid,\s+\'([^\']+)\'::TEXT\s+AS\s+atype,\s+\'([^\']+)\'::TEXT\s+AS\s+aobj,', p)
    assert m, f"Failed to parse part {idx}"
    aid = int(m.group(1))
    atype = m.group(2)
    aobj = m.group(3)
    desc = category_descs.get(atype, "Verifies `{obj}` catalog integrity.").format(obj=aobj)
    table_rows.append(f"| {aid} | `{atype}` | `{aobj}` | {desc} |")

table_text = "\n".join(table_rows)

with open(verifier_contract_path, "r", encoding="utf-8") as f:
    vc = f.read()

# Replace table in SCHEMA_VERIFIER_CONTRACT.md
p_table_start = vc.find("| Assertion ID | Category | Object Identifier | Deep Catalog Validation Logic & Remediation |")
assert p_table_start != -1
p_table_header_end = vc.find("\n", vc.find("\n", p_table_start) + 1) + 1
p_table_end = vc.find("\n\n---", p_table_header_end)
assert p_table_end != -1

new_vc = vc[:p_table_header_end] + table_text + vc[p_table_end:]
# Update title and text to reflect 95 assertions and 17 categories
new_vc = re.sub(r'\(1 Through \d+\)', '(1 Through 95)', new_vc)
new_vc = re.sub(r'\b90\b(?= assertions)', '95', new_vc)
new_vc = re.sub(r'\b16\b(?= distinct catalog categories)', '17', new_vc)

with open(verifier_contract_path, "w", encoding="utf-8") as f:
    f.write(new_vc)
print("SCHEMA_VERIFIER_CONTRACT.md updated with 95 assertions.")

# 2. Update ARCHITECTURE.md
arch_path = r"c:\Users\Bhavani\Agent Op\agentops-platform\docs\PHASE_2_5_V3_4_10_ARCHITECTURE.md"
with open(arch_path, "r", encoding="utf-8") as f:
    arch = f.read()

# Replace Section 5.9 partial index
old_arch_59 = """CREATE INDEX IF NOT EXISTS idx_approval_outbox_queue
    ON public.approval_outbox (created_at, tenant_id, approval_id)
    WHERE status = 'pending_claim';

CREATE INDEX IF NOT EXISTS idx_operator_reconciliation_unresolved
    ON public.operator_reconciliation_records (tenant_id, created_at)
    WHERE resolution_decision = 'pending_manual_investigation';"""

new_arch_59 = """CREATE INDEX IF NOT EXISTS idx_approval_outbox_queue
    ON public.approval_outbox (created_at, tenant_id, approval_id)
    WHERE status = 'pending_claim';"""

if old_arch_59 in arch:
    arch = arch.replace(old_arch_59, new_arch_59)
    print("ARCHITECTURE.md Section 5.9 updated.")

# Update Section 14 assertion count and references
arch = re.sub(r'\b90\b(?= assertions)', '95', arch)
arch = re.sub(r'\(1 Through \d+\)', '(1 Through 95)', arch)

# Add Data Retention & Lifecycle Invariant Section if not present
if "## Data Retention & Archival Invariant" not in arch:
    retention_section = """
## Data Retention & Archival Invariant (AUDIT5-02, REM5-02)

### Permanent Undeletability Invariant
Under the Phase 2.5 relational schema contract:
1. `public.operator_reconciliation_records` enforces trigger `trg_reconciliation_append_only`, which raises exception `42501` (`MUTATION_DISALLOWED`) on any `UPDATE`, `DELETE`, or `TRUNCATE` statement.
2. `public.approvals` defines foreign key constraint `fk_reconciliation_composite` with `ON DELETE RESTRICT` referencing parent approvals.
3. Consequently, once an approval has an associated record in `operator_reconciliation_records`, **neither the reconciliation audit record nor the parent approval record can ever be deleted via standard SQL DML**.
4. Child execution entities (`approval_outbox`, `approval_worker_assignments`) similarly enforce `ON DELETE RESTRICT` to parent approvals, preventing silent cascade deletion of active or historical queue work.

### Unresolved Production Governance Decisions
The platform architecture explicitly records the following lifecycle governance decisions as **production-readiness dependencies** rather than imposing ad-hoc policies:
- **Retention Horizon:** Formal data retention period (e.g. regulatory 7-year or contractual horizon) must be defined by legal and compliance governance.
- **Legal Hold Protocol:** Mechanism for freezing records subject to litigation hold.
- **Tenant Offboarding & Right-to-Erasure:** Controlled administrative offboarding procedures (e.g. partition detachment or maintenance-window archival by `agentops_db_owner`) without weakening runtime DML triggers.
- **Cold Archival Target:** Secure off-database archival destination and cryptographic verification protocol.
"""
    arch = arch + retention_section
    print("ARCHITECTURE.md Data Retention section added.")

with open(arch_path, "w", encoding="utf-8") as f:
    f.write(arch)

# 3. Update CONCURRENCY_ANALYSIS.md
conc_path = r"c:\Users\Bhavani\Agent Op\agentops-platform\docs\PHASE_2_5_V3_4_10_REVISION_1_10_CONCURRENCY_ANALYSIS.md"
with open(conc_path, "r", encoding="utf-8") as f:
    conc = f.read()

conc = re.sub(r'idx_operator_reconciliation_unresolved[^\n]*', 'idx_approval_outbox_queue (only canonical partial index)', conc)
conc = re.sub(r'\b90\b(?= assertions)', '95', conc)

# Add Two-Stage Decoupled Protocol and Liveness note to CONCURRENCY_ANALYSIS.md
if "### Two-Stage Queue Claim Protocol" not in conc:
    claim_conc_section = """
### Two-Stage Queue Claim Protocol & Monotonic Lock Ordering (REM5-CRIT)
In Revision 1.10 following Targeted Remediation 5, `claim_approval_for_dispatch` implements the Two-Stage Decoupled Claim Protocol:
1. **Candidate Discovery (Read-Only Scan):** Executes plain `SELECT ... LIMIT 1` under `rls_approval_outbox_queue_read` (`USING (true)`). No row locks are held, completely bypassing PostgreSQL's `SELECT FOR UPDATE` UPDATE-policy qualification check while the tenant GUC is unset.
2. **Tenant Authentication:** Binds `agentops.authenticated_tenant` to the candidate's `tenant_id`.
3. **Monotonic Forward Row Locking:**
   - Level 2: Parent `approvals` row locked with `FOR UPDATE NOWAIT`.
   - Level 3: Child `approval_outbox` row locked with `FOR UPDATE NOWAIT`.
   - Level 4: Child `approval_worker_assignments` row locked with `FOR UPDATE NOWAIT`.
   - Level 5: `system_actors` row locked with `FOR SHARE NOWAIT`.
This strictly respects the canonical lock order ($L2 \\prec L3 \\prec L4 \\prec L5$), guarantees deadlock freedom, and ensures all row locks and mutations occur under the candidate's authenticated tenant context.

### Liveness and Contention Limitations (AUDIT5-04, REM5-04)
The following concurrency properties remain formally **UNPROVEN**:
- **Starvation Freedom:** Unproven under high dispatcher contention and skewed tenant submission volume.
- **Tenant Fairness:** Unproven; scheduling is FIFO within capability bands.
- **Contention Reset:** The exclusion array `v_excluded_outbox_ids` is call-local. If 10 candidate attempts are exhausted, subsequent polling calls re-examine the same leading head candidates until blocking transactions resolve.
"""
    conc = conc + claim_conc_section
    print("CONCURRENCY_ANALYSIS.md updated.")

with open(conc_path, "w", encoding="utf-8") as f:
    f.write(conc)

# 4. Update PRIVILEGE_AND_RLS_MATRIX.md
priv_path = r"c:\Users\Bhavani\Agent Op\agentops-platform\docs\PHASE_2_5_V3_4_10_PRIVILEGE_AND_RLS_MATRIX.md"
with open(priv_path, "r", encoding="utf-8") as f:
    priv = f.read()

priv = re.sub(r'\b90\b(?= assertions)', '95', priv)
priv = re.sub(r'\b16\b(?= categories)', '17', priv)
with open(priv_path, "w", encoding="utf-8") as f:
    f.write(priv)
print("PRIVILEGE_AND_RLS_MATRIX.md updated.")

# 5. Update CLAIM_FUNCTION_CORRECTED_SPECIFICATION.md
claim_spec_path = r"c:\Users\Bhavani\Agent Op\agentops-platform\docs\PHASE_2_5_V3_4_10_REVISION_1_10_CLAIM_FUNCTION_CORRECTED_SPECIFICATION.md"
with open(claim_spec_path, "r", encoding="utf-8") as f:
    cs = f.read()

if "## Two-Stage Queue Claim Protocol" not in cs:
    cs_section = """
## Two-Stage Queue Claim Protocol (REM5-CRIT)
To resolve the critical PostgreSQL RLS row-locking defect where UPDATE policies filter candidate rows when the tenant GUC is unset, `claim_approval_for_dispatch` decouples candidate discovery from row locking:
- **Stage 1 (Discovery):** Plain `SELECT` under `rls_approval_outbox_queue_read` (`USING (true)`). No locks held.
- **Stage 2 (Tenant Binding):** `PERFORM set_config('agentops.authenticated_tenant', v_tenant_id, true)`.
- **Stage 3 (Locking):** Strictly monotonic forward row locking: Level 2 Approvals (`FOR UPDATE NOWAIT`) $\\prec$ Level 3 Outbox (`FOR UPDATE NOWAIT`) under the authenticated tenant context.
"""
    cs = cs + cs_section
    print("CLAIM_FUNCTION_CORRECTED_SPECIFICATION.md updated.")

with open(claim_spec_path, "w", encoding="utf-8") as f:
    f.write(cs)

# 6. Update LOCK_ORDER_AND_TRANSACTION_MATRIX.md
lock_matrix_path = r"c:\Users\Bhavani\Agent Op\agentops-platform\docs\PHASE_2_5_V3_4_10_LOCK_ORDER_AND_TRANSACTION_MATRIX.md"
with open(lock_matrix_path, "r", encoding="utf-8") as f:
    lm = f.read()

# Update claim row to show L2 before L3
lm = lm.replace(
    "`claim_approval_for_dispatch` | — | — | `FOR UPDATE NOWAIT` (L2) | `FOR UPDATE SKIP LOCKED` (L3)| `FOR UPDATE NOWAIT` (L4) | `FOR SHARE NOWAIT` (L5) | In-place L2/L3/L4 `UPDATE` |",
    "`claim_approval_for_dispatch` | — | — | `FOR UPDATE NOWAIT` (L2, Step 3.2) | `FOR UPDATE NOWAIT` (L3, Step 3.3b)| `FOR UPDATE NOWAIT` (L4, Step 3.4) | `FOR SHARE NOWAIT` (L5, Step 5) | In-place L2/L3/L4 `UPDATE` |"
)
with open(lock_matrix_path, "w", encoding="utf-8") as f:
    f.write(lm)
print("LOCK_ORDER_AND_TRANSACTION_MATRIX.md updated.")

print("All companion documents synchronized successfully.")
