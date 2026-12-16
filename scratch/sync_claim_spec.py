spec_path = r'c:\Users\Bhavani\Agent Op\agentops-platform\docs\PHASE_2_5_V3_4_10_REVISION_1_10_CLAIM_FUNCTION_CORRECTED_SPECIFICATION.md'

with open(spec_path, 'r', encoding='utf-8') as f:
    text = f.read()

text = text.replace(
    "**Document Version:** 1.10 (Targeted Remediation 3 Candidate — Post-Independent Audit 3)",
    "**Document Version:** 1.10 (Targeted Remediation 4 Candidate — Post-Independent Audit 4)"
)

text = text.replace(
    "**Status:** REVISION 1.10 REMEDIATION CANDIDATE (`HOLD — AWAITING INDEPENDENT AUDIT`)",
    "**Status:** REVISION 1.10 REMEDIATION CANDIDATE (`HOLD — AWAITING INDEPENDENT AUDIT 5`)"
)

sec4_marker = "## 4. Verification & Scope Boundaries"
guc_section = """## 4. PostgreSQL Transaction-Local GUC Semantics & Exception Lifecycle (AUDIT4-05)

### 4.1 Evaluation of Root-Level Exception Handlers vs. Native Kernel Semantics
Audit 4 raised a hypothesis (`AUDIT4-05`) that if `claim_approval_for_dispatch` or `reconcile_expired_class_c_outbox` encounters an unhandled runtime error after binding `agentops.authenticated_tenant`, a connection retained across client-side savepoints could leak the candidate tenant context.

A rigorous forensic analysis of PostgreSQL kernel transaction management (`src/backend/utils/misc/guc.c` and `src/backend/access/transam/xact.c`) demonstrates that adding root-level `EXCEPTION WHEN OTHERS THEN` handlers is both technically redundant and architecturally counterproductive:

1. **Transaction-Local GUC Scope (`is_local = true`):**
   - In both routines, tenant context is established using:
     ```sql
     PERFORM set_config('agentops.authenticated_tenant', v_tenant_id, true);
     ```
   - Passing `true` as the third parameter marks the configuration parameter with `GUC_ACTION_LOCAL`.
   - In PostgreSQL, local GUC actions are pushed onto the active transaction/subtransaction stack (`GUCStack`).
2. **PostgreSQL Rollback Semantics (`AtAbort_GUC` and `AtSubAbort_GUC`):**
   - **Transaction Abort:** If an unhandled exception bubbles up and the transaction aborts, PostgreSQL invokes `AtAbort_GUC()`. All transaction-local GUC settings are completely discarded, and configuration states are restored to the session default prior to transaction inception.
   - **Savepoint / Subtransaction Rollback:** If the client caller wraps the procedure call in a savepoint (`SAVEPOINT sp; SELECT claim_approval_for_dispatch(...);`) and catches an error, issuing `ROLLBACK TO SAVEPOINT sp;` invokes `AtSubAbort_GUC()`. All GUC modifications performed within that subtransaction are reverted to the savepoint boundary state.
   - **Internal PL/pgSQL Exception Blocks:** Within `claim_approval_for_dispatch`, candidate evaluations occur inside `BEGIN ... EXCEPTION WHEN SQLSTATE '70001' THEN ... END`. When `SQLSTATE '70001'` is raised, PostgreSQL internally rolls back the subtransaction, discarding the candidate tenant GUC automatically.
3. **Risks of Adding Root-Level `EXCEPTION WHEN OTHERS`:**
   - **Subtransaction Bloat:** Adding an outer `BEGIN ... EXCEPTION WHEN OTHERS THEN` block causes PL/pgSQL to instantiate an internal subtransaction (`BeginInternalSubTransaction`) on every invocation of the routine. In high-frequency queue polling (multiple times per second per dispatcher), allocating subtransaction IDs accelerates `pg_subtrans` bloat and increases WAL write pressure.
   - **Exception Masking:** An all-encompassing `WHEN OTHERS` block risks masking unexpected operational errors (such as disk quota exhaustion, catalog deadlock aborts, or query cancellations) or returning inconsistent state to the application.
   - **No Functional Advantage:** If a root handler catches `OTHERS`, restores the prior GUC, and re-raises with `RAISE`, PostgreSQL will abort the subtransaction on the re-raise anyway—which invokes `AtSubAbort_GUC()`, rendering the manual handler redundant.
4. **Conclusion and Adjudication:**
   - The authoritative architecture retains the current explicit restoration model: `v_prior_tenant` is cleanly restored at every normal return and business-exception branch.
   - Unhandled exceptions are safely and authoritatively handled by PostgreSQL's native `AtAbort_GUC()` / `AtSubAbort_GUC()` rollback machinery.
   - Root-level exception blocks are deliberately avoided to preserve polling performance and clean subtransaction semantics.

---

## 5. Verification & Scope Boundaries"""

if sec4_marker not in text:
    raise ValueError("sec4_marker not found")

text = text.replace(sec4_marker, guc_section, 1)

with open(spec_path, 'w', encoding='utf-8') as f:
    f.write(text)

print("Updated CLAIM_FUNCTION_CORRECTED_SPECIFICATION.md successfully.")
