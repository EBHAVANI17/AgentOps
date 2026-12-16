p3 = """---

## 8. Audit D — Tenant GUC Lifecycle Trace & Isolation Analysis

### 8.1 Trace of `claim_approval_for_dispatch` Execution Paths

We traced `agentops.authenticated_tenant` from invocation through every single exit path:

```
Step / Line | Engine Operation / State Transition     | GUC State Before Step   | GUC State After Step    | Cleanup Status / Risk
────────────┼─────────────────────────────────────────┼─────────────────────────┼─────────────────────────┼──────────────────────────────────────────
Entry (L41) | Function entered by agentops_dispatcher | NULL / Unset            | NULL / Unset            | Initial state
L67         | Attempt count > 10 (Budget exhausted)   | NULL / Unset            | Set to ''               | Explicit cleanup performed
L121        | Candidate SELECT returns NOT FOUND      | NULL / Unset            | Set to ''               | Explicit cleanup performed
L125-126    | Candidate acquired; v_tenant_id bound   | NULL / Unset            | Set to v_tenant_id      | Context bound to candidate tenant!
L148        | Step 3.3 Parent approval NOT FOUND      | Equal to v_tenant_id    | Equal to v_tenant_id    | LEAK! GUC NOT RESET BEFORE RETURN!
L161        | Step 3.3 Parent status != 'approved'    | Equal to v_tenant_id    | Equal to v_tenant_id    | LEAK! GUC NOT RESET BEFORE RETURN!
L186        | Step 3.4 Worker assignment NOT FOUND    | Equal to v_tenant_id    | Equal to v_tenant_id    | LEAK! GUC NOT RESET BEFORE RETURN!
L211        | Step 3.5 System worker NOT FOUND        | Equal to v_tenant_id    | Equal to v_tenant_id    | LEAK! GUC NOT RESET BEFORE RETURN!
L219-224    | Subxact caught 55P03 lock contention    | Equal to v_tenant_id    | Reverted to NULL        | Kernel AtSubAbort_GUC() reverts subxact
L230        | Post-loop: v_candidate_found = FALSE    | NULL / Unset            | Set to ''               | Explicit cleanup performed
L263        | Step 6 Cryptographic tamper detected    | Equal to v_tenant_id    | Equal to v_tenant_id    | LEAK! GUC NOT RESET BEFORE RETURN!
L298        | Final Step 7: Successful claim return   | Equal to v_tenant_id    | Equal to v_tenant_id    | LEAK! GUC NOT RESET BEFORE RETURN!
```

### 8.2 Forensic Analysis of Finding `AUDIT3-02`
1. **Cosmetic Nature of Remediation 2 Cleanup:**
   Remediation 2 placed `PERFORM set_config('agentops.authenticated_tenant', '', true);` at lines 67, 121, and 230. However:
   - At line 67, no candidate has been acquired; `authenticated_tenant` was never set.
   - At line 121, candidate query returned `NOT FOUND`; `authenticated_tenant` was never set.
   - At line 230, candidate loop exited without acquiring a valid candidate; any subtransactions were aborted, so `authenticated_tenant` was already reverted by PostgreSQL kernel rollback.
2. **Post-Binding Exit Paths Left Completely Uncleaned:**
   - Once Step 3.1b executes (`PERFORM set_config('agentops.authenticated_tenant', v_tenant_id, true);`), the subtransaction commits, promoting the GUC assignment to the outer transaction!
   - If any validation failure occurs subsequently (parent approval missing, worker assignment expired, worker revoked, or cryptographic HMAC mismatch), the function records failure in the database, returns a failure record to the dispatcher, and executes `RETURN;` at lines 148, 161, 186, 211, or 263.
   - **In not one of these five paths is `set_config` called!**
   - Even on a **successful claim** (line 298), the function executes `RETURN QUERY SELECT ...` and exits **without resetting the GUC**!
3. **Trace of `reconcile_expired_class_c_outbox`:**
   In `reconcile_expired_class_c_outbox`, the procedure iterates through expired Class C outbox items across multiple tenants. Inside the loop, it executes `PERFORM set_config('agentops.authenticated_tenant', r.tenant_id, true);`. When the loop finishes, **it exits with zero GUC cleanup.** The caller session (`agentops_scheduler`) is left with `agentops.authenticated_tenant` bound to whichever tenant was processed in the final iteration!

### 8.3 Custom GUCs, Transaction Isolation, and Authorization Identity
- **Transaction-Local vs. Session-Level:**
  The third argument to `set_config('param', 'val', is_local)` controls whether the parameter applies to the current transaction (`is_local = true`) or persists across the entire connection session (`is_local = false`). In all six routines, `is_local = true` is correctly supplied.
  - When the calling client transaction commits or rolls back, PostgreSQL's transaction manager (`AtEOXact_GUC()`) automatically restores all transaction-local parameters to their pre-transaction values.
  - **However, if the client connection pool executes `claim_approval_for_dispatch` within an explicit transaction block (`BEGIN; ... COMMIT;`), any statements executed *after* the claim function within that same transaction block inherit `agentops.authenticated_tenant = v_tenant_id`.**
- **Authorization Identity Fallacy:**
  A GUC parameter is **configuration state, not an authenticated security principal.** Any role with connection access can issue `SET agentops.authenticated_tenant = 'victim_tenant';`. If database security relied solely on the caller setting this parameter truthfully, an attacker could spoof any tenant.
  - In Phase 2.5, **authorization is verified cryptographically at the Gateway TCB** via HMAC attestation digests (`p_gateway_attestation_hmac`), not by trusting the GUC.
  - The GUC acts solely as a transaction-local *filter parameter* for PostgreSQL RLS rewriter expressions (`tenant_id = nullif(current_setting(...))`).
  - Nonetheless, failing to reset this filter parameter creates session cross-contamination risks when connections are reused across tasks.

---

## 9. Audit E — All-81-Assertion Verifier Coverage Matrix & Adversarial Mutation Analysis

### 9.1 All-81-Assertion Deep Catalog Interrogation Matrix

| ID Range | Category Name | Assertions Count | Deep Catalog Table | Specific Catalog Fields Evaluated | Target Structural Invariant |
|:---:|:---|:---:|:---|:---|:---|
| **1–8** | `TABLE` | 8 | `information_schema.tables` | `table_schema = 'public'`, `table_name` | Physical presence of all 8 core tables |
| **9–13** | `COLUMN` | 5 | `information_schema.columns` | `column_name`, `is_nullable = 'NO'` | Critical non-nullable integrity columns |
| **14–17** | `CONSTRAINT_CHECK` | 4 | `pg_constraint`, `pg_class` | `contype = 'c'`, `pg_get_constraintdef()` | Canonical regex for status/event enums |
| **18–21** | `CONSTRAINT_UNIQUE` | 4 | `pg_constraint`, `pg_attribute` | `contype = 'u'`, unnested `conkey` arrays | Composite uniqueness boundaries |
| **22–25** | `CONSTRAINT_FK` | 4 | `pg_constraint`, `pg_class` | `contype = 'f'`, `pg_get_constraintdef()` | Composite CASCADE and RESTRICT foreign keys |
| **26–27** | `INDEX` | 2 | `pg_indexes` | `schemaname`, `tablename`, `indexdef` regex | Partial queue and reconciliation indexes |
| **28–35** | `RLS_FORCE` | 8 | `pg_class`, `pg_namespace` | `relrowsecurity = true`, `relforcerowsecurity = true` | Universal forced RLS across all 8 tables |
| **36–43** | `RLS_POLICY` | 8 | `pg_policy`, `pg_class` | `polname`, `polcmd = '*'`, `polpermissive = true`, `polqual` | Permissive tenant isolation & queue admin exemption |
| **44–45** | `TRIGGER` | 2 | `pg_trigger`, `pg_proc` | `tgname`, `tgenabled = 'O'`, `prosecdef = true`, `proconfig` | Append-only immutability trigger & handler |
| **46–51** | `PROCEDURE_SIGNATURE` | 6 | `pg_proc`, `pg_namespace` | `oidvectortypes(p.proargtypes)` | Exact argument type vectors for all 6 routines |
| **52–57** | `ROUTINE_SECURITY` | 6 | `pg_proc` | `prosecdef = true`, `proconfig` search_path | SECURITY DEFINER & fixed search_path lockdown |
| **58–63** | `ROUTINE_OWNER` | 6 | `pg_proc`, `pg_roles` | `proowner = r.oid`, `r.rolname` | Ownership verification for all 6 routines |
| **64–69** | `ROUTINE_GRANT_EXECUTE` | 6 | `pg_proc` | `has_function_privilege(role, p.oid, 'EXECUTE')` | Authorized execution grants for all 6 routines |
| **70–75** | `ROUTINE_REVOKE_PUBLIC` | 6 | `pg_proc` | `NOT has_function_privilege('public', p.oid, 'EXECUTE')` | Complete PUBLIC execute revocation |
| **76–81** | `ROUTINE_RESTRICT_UNAUTHORIZED` | 6 | `pg_proc` | `NOT has_function_privilege(unauth, p.oid, 'EXECUTE')` | Privilege isolation blocking unauthorized roles |

### 9.2 Adversarial Mutation Analysis (Paper Testing of Incorrect Catalog States)

We conducted a systematic adversarial mutation analysis across all 15 categories to identify incorrect database states that would successfully pass the verifier:

```
Category / Assertion Range   | Adversarial Mutation (Incorrect State)                       | Verifier Evaluation | Catalog Blind Spot Identified
─────────────────────────────┼──────────────────────────────────────────────────────────────┼─────────────────────┼──────────────────────────────────────────────────────────
Cat 1: TABLE (1..8)          | Table exists but has completely wrong columns, wrong types, | PASSES (adverse)    | Inspects only information_schema.tables; ignores column
                             | or is declared UNLOGGED (`relpersistence = 'u'`).            |                     | types, constraints, and persistence attributes.
─────────────────────────────┼──────────────────────────────────────────────────────────────┼─────────────────────┼──────────────────────────────────────────────────────────
Cat 2: COLUMN (9..13)        | Column exists and is NOT NULL, but datatype is INT instead   | PASSES (adverse)    | Checks only is_nullable = 'NO'; does not assert data_type
                             | of expected UUID or TEXT digest format.                      |                     | or udt_name.
─────────────────────────────┼──────────────────────────────────────────────────────────────┼─────────────────────┼──────────────────────────────────────────────────────────
Cat 3: CHECK (14..17)        | Check constraint was added with NOT VALID (`convalidated=f`),| PASSES (adverse)    | Does not check con.convalidated = true. An unvalidated
                             | allowing existing invalid rows in the table.                 |                     | constraint passes.
─────────────────────────────┼──────────────────────────────────────────────────────────────┼─────────────────────┼──────────────────────────────────────────────────────────
Cat 4: UNIQUE (18..21)       | Unique constraint is DEFERRABLE INITIALLY DEFERRED,          | PASSES (adverse)    | Does not check con.condeferrable or condeferred. A
                             | allowing intra-transaction unique violations.                |                     | deferrable constraint passes.
─────────────────────────────┼──────────────────────────────────────────────────────────────┼─────────────────────┼──────────────────────────────────────────────────────────
Cat 5: FK (22..25)           | Foreign key constraint is marked NOT VALID (`convalidated=f`)| PASSES (adverse)    | Checks pg_get_constraintdef() text, which matches even
                             | and is not enforced against existing rows.                   |                     | when convalidated = false!
─────────────────────────────┼──────────────────────────────────────────────────────────────┼─────────────────────┼──────────────────────────────────────────────────────────
Cat 6: INDEX (26..27)        | Index build failed during CREATE INDEX CONCURRENTLY, leaving | PASSES (adverse)    | Queries pg_indexes view, which omits pg_index.indisvalid!
                             | index corrupted and unusable (`indisvalid = false`).         |                     | An invalid index passes.
─────────────────────────────┼──────────────────────────────────────────────────────────────┼─────────────────────┼──────────────────────────────────────────────────────────
Cat 7: RLS_FORCE (28..35)    | FORCE RLS is set, but table has 0 policies attached.         | PASSES (adverse)    | Checks relforcerowsecurity in isolation; does not assert
                             |                                                              |                     | that valid policies actually exist on the table.
─────────────────────────────┼──────────────────────────────────────────────────────────────┼─────────────────────┼──────────────────────────────────────────────────────────
Cat 8: RLS_POLICY (36..43)   | (1) Assertion 36: USING (CURRENT_USER != 'agentops_db_owner')| PASSES (adverse)    | (1) Loose regex substring matching (~* 'agentops_db_owner')
                             | (2) Policy has WITH CHECK (true), allowing cross-tenant write| PASSES (adverse)    | (2) Checks only p.polqual; completely ignores polwithcheck!
                             | (3) Extra permissive bypass policy added to table.           | PASSES (adverse)    | (3) Checks expected policy exists; does not check count = 1.
─────────────────────────────┼──────────────────────────────────────────────────────────────┼─────────────────────┼──────────────────────────────────────────────────────────
Cat 9: TRIGGER (44..45)      | Trigger event modified from BEFORE UPDATE OR DELETE to       | PASSES (adverse)    | Checks only tgname and tgenabled='O'; does not verify
                             | AFTER INSERT, permitting mutations to succeed before firing! |                     | tgtype bits (BEFORE vs AFTER, UPDATE vs INSERT).
─────────────────────────────┼──────────────────────────────────────────────────────────────┼─────────────────────┼──────────────────────────────────────────────────────────
Cat 10: SIGNATURE (46..51)   | Function return type altered from TABLE (...) to VOID or INT.| PASSES (adverse)    | Checks only proargtypes via oidvectortypes(); completely
                             |                                                              |                     | ignores prorettype!
─────────────────────────────┼──────────────────────────────────────────────────────────────┼─────────────────────┼──────────────────────────────────────────────────────────
Cat 11: SECURITY (52..57)    | Routine is SECURITY DEFINER, but written in untrusted C      | PASSES (adverse)    | Checks prosecdef and search_path; ignores prolang (e.g.
                             | extension or Python instead of plpgsql.                      |                     | plpgsql vs c).
─────────────────────────────┼──────────────────────────────────────────────────────────────┼─────────────────────┼──────────────────────────────────────────────────────────
Cat 12: OWNER (58..63)       | Owner role agentops_queue_admin granted SUPERUSER or         | PASSES (adverse)    | Checks p.proowner role name; does not verify that the owner
                             | BYPASSRLS directly in pg_roles.                              |                     | role retains NOBYPASSRLS in pg_roles!
─────────────────────────────┼──────────────────────────────────────────────────────────────┼─────────────────────┼──────────────────────────────────────────────────────────
Cat 13: GRANTS (64..69)      | Role granted EXECUTE WITH GRANT OPTION, permitting it to     | PASSES (adverse)    | has_function_privilege() returns true regardless of
                             | delegate execute privileges to unauthorized roles.           |                     | whether grant option is held.
─────────────────────────────┼──────────────────────────────────────────────────────────────┼─────────────────────┼──────────────────────────────────────────────────────────
Cat 14: REVOKE (70..75)      | PUBLIC execute revoked, but an intermediate group role       | PASSES (adverse)    | Only checks pseudo-role 'public'.
                             | granted execute to all database users.                       |                     |
─────────────────────────────┼──────────────────────────────────────────────────────────────┼─────────────────────┼──────────────────────────────────────────────────────────
Cat 15: RESTRICT (76..81)    | New application role agentops_auditor created and granted    | PASSES (adverse)    | Hardcoded role list checks only 2 or 3 predefined roles;
                             | execute on claim_approval_for_dispatch.                      |                     | blind to newly added application roles.
```

### 9.3 Evaluation of Assertion 36
In Remediation 2, Assertion 36 was modified to:
```sql
AND pg_catalog.pg_get_expr(p.polqual, p.polrelid) ~* 'agentops_db_owner'
```
- **Auditor Evaluation:** This modification resolved the syntax error (`SQLSTATE 42601`).
- **Semantic Weakness:** However, searching for `'agentops_db_owner'` via case-insensitive regex substring matching is semantically fragile. A policy defined as `USING (CURRENT_USER = 'agentops_db_owner' OR true)` or `USING (CURRENT_USER != 'agentops_db_owner')` or `USING (false AND CURRENT_USER = 'agentops_db_owner')` matches `~* 'agentops_db_owner'` and passes. The verifier should normalize whitespace and assert the exact canonical expression `^CURRENT_USER = 'agentops_db_owner'$`.
"""

with open(r'c:\Users\Bhavani\Agent Op\agentops-platform\scratch\audit_part3.md', 'w', encoding='utf-8') as f:
    f.write(p3)
print("Wrote Part 3")
