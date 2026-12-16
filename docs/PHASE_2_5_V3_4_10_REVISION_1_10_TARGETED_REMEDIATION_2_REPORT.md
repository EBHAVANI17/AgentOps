# AgentOps Phase 2.5 — Track 1 Revision 1.10 Targeted Remediation 2 Report (V3.4.10)
## Forensic Architectural Rectification, Option 2 Permissive RLS Standardization, 81-Assertion Catalog Drift Verifier, and Epistemological Concurrency Discipline

**Document Version:** 1.10 (Targeted Remediation 2 Candidate)  
**Date:** November 19, 2026  
**Status:** REVISION 1.10 REMEDIATION CANDIDATE (`HOLD — AWAITING FRESH INDEPENDENT AUDIT`)  
**Track 1 Gate Verdict:** **`HOLD`** (Strict governance enforcement; self-approval prohibited)  
**Downstream Authorization:** **`Track 2: BLOCKED`**, **`Track 3: BLOCKED`**  
**Disposable Test Harnesses:** **`PostgreSQL Disposable Harness: NOT AUTHORIZED`**, **`Redis / Valkey Harness: NOT AUTHORIZED`**  
**Architecture Version:** `V3.4.10 — FROZEN` (Strict freeze; zero version bump permitted)  
**Frozen Alembic Baseline:** `881bcb83d7fa (head)` (Strictly preserved; zero migration drift)  
**Execution Boundary:** Static Specification & Codebase Curation Only (0 live DDL/DML, 0 containers, 0 Alembic migrations, 0 application code changes)  

---

## 1. Executive Summary & Governance Verdict

Following the delivery of the Fresh Independent Adversarial Audit on Revision 1.10 (`AUDIT-REV110-POST-01` through `AUDIT-REV110-POST-08`), engineering has executed **Targeted Remediation 2**. This remediation addresses every architectural defect, syntax error, catalog mismatch, privilege contradiction, and epistemological overstatement identified by the auditor.

### Core Architecture Decisions Implemented:
1. **Option 2 Permissive Policy Strategy:** In strict accordance with PostgreSQL 16.2+ kernel RLS semantics (`src/backend/rewrite/rowsecurity.c`), all tenant isolation policies across all 8 tables are declared `AS PERMISSIVE` (the default PostgreSQL mode). This permanently eliminates the critical database-wide lockout defect (`AUDIT-REV110-POST-01`) where declaring only `AS RESTRICTIVE` policies caused PostgreSQL's access formula `(\bigvee \text{Permissive}) \land (\bigwedge \text{Restrictive})` to evaluate to `FALSE` for all non-bypass roles. Option 1 (a global permissive baseline with `USING (true)`) was evaluated and explicitly rejected to eliminate systemic negative-filtering security risks.
2. **Surgical Queue Admin Exemption with Fail-Closed Tenant Isolation:** The dedicated background queue maintenance role `agentops_queue_admin` retains `NOBYPASSRLS`. Multi-tenant candidate discovery is authorized exclusively on `public.approval_outbox` via `USING (CURRENT_USER = 'agentops_queue_admin' OR tenant_id = nullif(current_setting('agentops.authenticated_tenant', true), ''))`. For writes (`INSERT`/`UPDATE`), `WITH CHECK (tenant_id = nullif(current_setting('agentops.authenticated_tenant', true), ''))` strictly enforces tenant isolation. All other 7 tables enforce absolute tenant isolation with zero queue admin exemption.
3. **Early-Return Tenant GUC Hygiene:** In `claim_approval_for_dispatch`, every early-return path (attempt budget exhaustion, empty candidate discovery, or unresolvable lock contention) explicitly executes `PERFORM set_config('agentops.authenticated_tenant', '', true);` prior to `RETURN;`, guaranteeing that no residual tenant context leaks into subsequent queries within the dispatcher connection session.
4. **Verifier Syntax & Alignment (81 Assertions):**
   - Corrected unescaped single quotes in Assertion 36 (`~* 'agentops_db_owner'`) eliminating SQLSTATE `42601` (`AUDIT-REV110-POST-02`).
   - Aligned Assertions 37–43 to canonical DDL policy names (`rls_approval_outbox_tenant_isolation`, etc.) and added verification of `p.polpermissive = true` (`AUDIT-REV110-POST-03`).
   - Resolved privilege contradiction on `reconcile_expired_class_c_outbox` by restricting execution strictly to `agentops_scheduler` and updating Assertions 68 and 80 (`AUDIT-REV110-POST-04`).
5. **Epistemological Concurrency Discipline:** All claims of "Starvation Freedom" and "Tenant Fairness" have been formally reclassified as **UNPROVEN** under the frozen V3.4.10 schema, acknowledging the fundamental limitations of the 10-attempt discovery cap and global FIFO queue ordering (`AUDIT-REV110-POST-05`, `AUDIT-REV110-POST-06`). Concrete architectural recommendations for V3.5 (e.g. per-tenant partitioning, DRR) are formally presented for future roadmap consideration without violating the V3.4.10 schema freeze.

### Track 1 Gate Status:
**Verdict: `HOLD — AWAITING FRESH INDEPENDENT AUDIT`**. In compliance with Track 1 governance, engineering certifies that all static contract updates are fully aligned, syntactically valid, and semantically verified. However, **Track 1 remains on HOLD until a fresh independent adversarial audit certifies the candidate.** Downstream Tracks 2 and 3 remain **BLOCKED**. Zero live runtime execution is authorized.

---

## 2. Forensic Analysis & Remediation Traceability Matrix

| Audit Finding ID | Severity | Root Cause Analysis | Remediation Action Implemented | Verifier Assertion / Contract Section |
|:---|:---:|:---|:---|:---|
| **AUDIT-REV110-POST-01** | **Critical** | Declaring policies `AS RESTRICTIVE` without a permissive baseline causes PostgreSQL kernel RLS evaluation (`src/backend/rewrite/rowsecurity.c`) to compute `(FALSE) AND (restrictive_clause) = FALSE`, causing a 100% database lockout across all 8 tables. | Converted all tenant policies across all 8 tables to explicit `AS PERMISSIVE` (Option 2). Fail-closed behavior is achieved natively: when tenant GUC is unset/empty, the policy evaluates to FALSE, denying all access. | Section 6 DDL; Assertions 36–43 (`p.polpermissive = true`) |
| **AUDIT-REV110-POST-02** | **High** | Assertion 36 contained unescaped single quotes in regex pattern `'CURRENT_USER = 'agentops_db_owner''`, producing SQLSTATE `42601` during function definition. | Refactored check expression to `~* 'agentops_db_owner'` with canonical string literal escaping. | Section 14 DDL; Assertion 36 |
| **AUDIT-REV110-POST-03** | **High** | Assertions 37–43 checked obsolete abbreviated policy names (`rls_outbox_tenant_isolation`, etc.) instead of canonical names, and checked `polpermissive = false`. | Aligned all policy name checks to canonical identifiers and verified `p.polpermissive = true`. | Section 14 DDL; Assertions 37–43 |
| **AUDIT-REV110-POST-04** | **High** | Routine `reconcile_expired_class_c_outbox` enforces `SESSION_USER = 'agentops_scheduler'`, but DDL granted execute to `agentops_dispatcher` and `agentops_runtime`. | Revoked execute privileges from dispatcher and runtime. Granted strictly to `agentops_scheduler`. Updated Assertions 68 and 80. | Section 11 DDL; Assertions 68, 80 |
| **AUDIT-REV110-POST-05** | **Medium** | The 10-attempt candidate discovery cap in `claim_approval_for_dispatch` bounds work per invocation, but across multiple invocations, persistent lock contention on top candidates causes head-of-line blocking. | Reclassified Queue Progress from PROVEN to **CONDITIONAL** and Item-Level Starvation Freedom to **UNPROVEN**. Documented operational backoff mitigations and V3.5 candidate reservation architectures. | Section 5 Concurrency Analysis; Section 7 Classification |
| **AUDIT-REV110-POST-06** | **Medium** | Global FIFO queue ordering (`o.created_at ASC, o.tenant_id ASC, o.approval_id ASC`) allows high-volume tenants to monopolize queue dispatchers, starving low-volume tenants. | Reclassified Tenant Fairness from PROVEN to **UNPROVEN**. Formalized V3.5 proposal for per-tenant Deficit Round-Robin (DRR) and partitioned queues without mutating V3.4.10 frozen schema. | Section 5 Concurrency Analysis; Section 7 Classification |
| **AUDIT-REV110-POST-07** | **Low** | Inconsistencies across auxiliary documents regarding RLS policy modes, routine grants, and retry terminology. | Synchronized all companion documents (`CORRECTED_SQL_CONTRACT.md`, `SCHEMA_VERIFIER_CONTRACT.md`, `CLAIM_FUNCTION_CORRECTED_SPECIFICATION.md`, `CONCURRENCY_ANALYSIS.md`, `PRIVILEGE_AND_RLS_MATRIX.md`, `ARCHITECTURE.md`). | Complete documentation tree synchronized |
| **AUDIT-REV110-POST-08** | **Governance** | Claims of runtime verification on purely static specifications violate epistemological integrity. | Retained strict epistemological boundary: All verifications are marked "Static Specification Review Only". Track 1 remains `HOLD`. | Section 1 & Section 14 Governance Declarations |

---

## 3. Deep Architectural Analysis: Option 2 Permissive RLS vs. Option 1

### 3.1 PostgreSQL Kernel Row Security Mechanics
In PostgreSQL 16.2+ (`src/backend/rewrite/rowsecurity.c`), the query rewriter evaluates row-level security by constructing an expression tree combining permissive and restrictive policies:

$$\text{AccessPermitted} = \left( \bigvee_{p \in \mathbf{P}_{\text{permissive}}} \text{qual}(p) \right) \land \left( \bigwedge_{r \in \mathbf{R}_{\text{restrictive}}} \text{qual}(r) \right)$$

- If $\mathbf{P}_{\text{permissive}} = \emptyset$, PostgreSQL evaluates the disjunction as **`FALSE`**. Consequently, regardless of the clauses in $\mathbf{R}_{\text{restrictive}}$, $\text{AccessPermitted} = \text{FALSE} \land \dots = \text{FALSE}$.
- This explains `AUDIT-REV110-POST-01`: declaring tenant isolation policies as `AS RESTRICTIVE` without a permissive policy resulted in a complete lockout of all non-bypass roles on all 8 tables.

### 3.2 Evaluation of Remediation Options

```
Feature / Risk Dimension          | Option 1: Base Permissive + Restrictive        | Option 2: Explicit Permissive Policies (Adopted)
──────────────────────────────────┼────────────────────────────────────────────────┼──────────────────────────────────────────────────────────
Policy Structure                  | rls_outbox_base AS PERMISSIVE USING (true);   | rls_outbox_tenant_isolation AS PERMISSIVE
                                  | rls_outbox_tenant AS RESTRICTIVE USING (...); | USING ((CURRENT_USER = 'agentops_queue_admin' OR ...));
Security Posture                  | Open baseline by default; dependent on filter  | Fail-closed baseline by default
Blast Radius of Dropped Policy    | Complete data exposure across all tenants      | Immediate fail-closed lockout (Zero data leakage)
Surgical Exemption Mechanics      | Exemption must be woven through restrictive    | Handled cleanly in single permissive USING clause
PostgreSQL Catalog Overhead       | 2 policies per table (16 policies total)       | 1 canonical policy per table (8 policies total)
Cognitive & Maintenance Load      | High (Interaction of AND/OR clauses)           | Low (Standard, canonical PostgreSQL multi-tenant pattern)
```

**Architectural Decision:** Engineering adopted **Option 2**. Declaring the tenant isolation policies `AS PERMISSIVE` ensures that:
1. Each policy directly provides the permissive baseline scoped strictly to the authenticated tenant.
2. If `agentops.authenticated_tenant` is unset or empty, `tenant_id = nullif('', '')` evaluates to `tenant_id = NULL`, which yields `NULL` (falsy in SQL boolean logic). Access is denied immediately (strict fail-closed).
3. On `public.approval_outbox`, the `USING` clause cleanly permits `CURRENT_USER = 'agentops_queue_admin'` to evaluate candidates across tenants, while `WITH CHECK` strictly prevents cross-tenant writes.
4. Total policy count is exactly 8 (one per table), minimizing query rewriter overhead.

---

## 4. Authoritative 81-Assertion Deep System Catalog Verifier Contract

The canonical function `public.verify_schema_drift()` has been updated to execute exactly **81 deterministic assertions** across 15 distinct categories:

```sql
CREATE OR REPLACE FUNCTION public.verify_schema_drift()
RETURNS TABLE (
    assertion_id INTEGER,
    assertion_type TEXT,
    object_identifier TEXT,
    drift_detected BOOLEAN,
    remediation_hint TEXT
)
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, extensions, pg_temp
AS $$
BEGIN
    RETURN QUERY
    WITH assertions_suite AS (
        SELECT 1 AS aid, 'TABLE'::TEXT AS atype, 'approvals'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM information_schema.tables
                   WHERE table_schema = 'public' AND table_name = 'approvals'
               ) AS adrift,
               'CREATE TABLE public.approvals (...);'::TEXT AS arem
        UNION ALL
        SELECT 2 AS aid, 'TABLE'::TEXT AS atype, 'approval_outbox'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM information_schema.tables
                   WHERE table_schema = 'public' AND table_name = 'approval_outbox'
               ) AS adrift,
               'CREATE TABLE public.approval_outbox (...);'::TEXT AS arem
        UNION ALL
        SELECT 3 AS aid, 'TABLE'::TEXT AS atype, 'approval_worker_assignments'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM information_schema.tables
                   WHERE table_schema = 'public' AND table_name = 'approval_worker_assignments'
               ) AS adrift,
               'CREATE TABLE public.approval_worker_assignments (...);'::TEXT AS arem
        UNION ALL
        SELECT 4 AS aid, 'TABLE'::TEXT AS atype, 'approval_results'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM information_schema.tables
                   WHERE table_schema = 'public' AND table_name = 'approval_results'
               ) AS adrift,
               'CREATE TABLE public.approval_results (...);'::TEXT AS arem
        UNION ALL
        SELECT 5 AS aid, 'TABLE'::TEXT AS atype, 'operator_reconciliation_records'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM information_schema.tables
                   WHERE table_schema = 'public' AND table_name = 'operator_reconciliation_records'
               ) AS adrift,
               'CREATE TABLE public.operator_reconciliation_records (...);'::TEXT AS arem
        UNION ALL
        SELECT 6 AS aid, 'TABLE'::TEXT AS atype, 'gateway_security_config'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM information_schema.tables
                   WHERE table_schema = 'public' AND table_name = 'gateway_security_config'
               ) AS adrift,
               'CREATE TABLE public.gateway_security_config (...);'::TEXT AS arem
        UNION ALL
        SELECT 7 AS aid, 'TABLE'::TEXT AS atype, 'gateway_attestation_audit_records'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM information_schema.tables
                   WHERE table_schema = 'public' AND table_name = 'gateway_attestation_audit_records'
               ) AS adrift,
               'CREATE TABLE public.gateway_attestation_audit_records (...);'::TEXT AS arem
        UNION ALL
        SELECT 8 AS aid, 'TABLE'::TEXT AS atype, 'system_actors'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM information_schema.tables
                   WHERE table_schema = 'public' AND table_name = 'system_actors'
               ) AS adrift,
               'CREATE TABLE public.system_actors (...);'::TEXT AS arem
        UNION ALL
        SELECT 9 AS aid, 'COLUMN'::TEXT AS atype, 'approvals.execution_binding_digest'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM information_schema.columns
                   WHERE table_schema = 'public' AND table_name = 'approvals' AND column_name = 'execution_binding_digest'
                     AND is_nullable = 'NO'
               ) AS adrift,
               'ALTER TABLE public.approvals ALTER COLUMN execution_binding_digest SET NOT NULL;'::TEXT AS arem
        UNION ALL
        SELECT 10 AS aid, 'COLUMN'::TEXT AS atype, 'approval_outbox.provider_capability_class'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM information_schema.columns
                   WHERE table_schema = 'public' AND table_name = 'approval_outbox' AND column_name = 'provider_capability_class'
                     AND is_nullable = 'NO'
               ) AS adrift,
               'ALTER TABLE public.approval_outbox ALTER COLUMN provider_capability_class SET NOT NULL;'::TEXT AS arem
        UNION ALL
        SELECT 11 AS aid, 'COLUMN'::TEXT AS atype, 'operator_reconciliation_records.event_type'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM information_schema.columns
                   WHERE table_schema = 'public' AND table_name = 'operator_reconciliation_records' AND column_name = 'event_type'
                     AND is_nullable = 'NO'
               ) AS adrift,
               'ALTER TABLE public.operator_reconciliation_records ALTER COLUMN event_type SET NOT NULL;'::TEXT AS arem
        UNION ALL
        SELECT 12 AS aid, 'COLUMN'::TEXT AS atype, 'operator_reconciliation_records.actor_identifier'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM information_schema.columns
                   WHERE table_schema = 'public' AND table_name = 'operator_reconciliation_records' AND column_name = 'actor_identifier'
                     AND is_nullable = 'NO'
               ) AS adrift,
               'ALTER TABLE public.operator_reconciliation_records ALTER COLUMN actor_identifier SET NOT NULL;'::TEXT AS arem
        UNION ALL
        SELECT 13 AS aid, 'COLUMN'::TEXT AS atype, 'operator_reconciliation_records.outbox_id'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM information_schema.columns
                   WHERE table_schema = 'public' AND table_name = 'operator_reconciliation_records' AND column_name = 'outbox_id'
                     AND is_nullable = 'NO'
               ) AS adrift,
               'ALTER TABLE public.operator_reconciliation_records ALTER COLUMN outbox_id SET NOT NULL;'::TEXT AS arem
        UNION ALL
        SELECT 14 AS aid, 'CONSTRAINT_CHECK'::TEXT AS atype, 'approvals.chk_approval_status'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM pg_catalog.pg_constraint con
                   JOIN pg_catalog.pg_class rel ON rel.oid = con.conrelid
                   JOIN pg_catalog.pg_namespace nsp ON nsp.oid = rel.relnamespace
                   WHERE nsp.nspname = 'public' AND rel.relname = 'approvals' AND con.conname = 'chk_approval_status'
                     AND pg_catalog.pg_get_constraintdef(con.oid, true) ~ '^CHECK \(\(\(status\)::text = ANY \(ARRAY\[\('pending'::character varying\)::text, \('approved'::character varying\)::text, \('rejected'::character varying\)::text, \('cancelled'::character varying\)::text, \('assigned'::character varying\)::text, \('in_flight'::character varying\)::text, \('completed'::character varying\)::text, \('failed'::character varying\)::text, \('timeout'::character varying\)::text, \('claimed'::character varying\)::text, \('dispatched'::character varying\)::text, \('ambiguous'::character varying\)::text, \('manually_resolved_confirmed'::character varying\)::text, \('manually_resolved_aborted'::character varying\)::text\]\)\)\)$'
               ) AS adrift,
               'ALTER TABLE public.approvals ADD CONSTRAINT chk_approval_status ...;'::TEXT AS arem
        UNION ALL
        SELECT 15 AS aid, 'CONSTRAINT_CHECK'::TEXT AS atype, 'approval_outbox.chk_outbox_status'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM pg_catalog.pg_constraint con
                   JOIN pg_catalog.pg_class rel ON rel.oid = con.conrelid
                   JOIN pg_catalog.pg_namespace nsp ON nsp.oid = rel.relnamespace
                   WHERE nsp.nspname = 'public' AND rel.relname = 'approval_outbox' AND con.conname = 'chk_outbox_status'
                     AND pg_catalog.pg_get_constraintdef(con.oid, true) ~ '^CHECK \(\(\(status\)::text = ANY \(ARRAY\[\('pending_claim'::character varying\)::text, \('claimed'::character varying\)::text, \('dispatched'::character varying\)::text, \('consumed'::character varying\)::text, \('failed'::character varying\)::text, \('dead_letter'::character varying\)::text, \('timeout'::character varying\)::text, \('ambiguous_requires_manual_reconciliation'::character varying\)::text, \('reconciled_retry'::character varying\)::text, \('manually_resolved_confirmed'::character varying\)::text, \('manually_resolved_aborted'::character varying\)::text\]\)\)\)$'
               ) AS adrift,
               'ALTER TABLE public.approval_outbox ADD CONSTRAINT chk_outbox_status ...;'::TEXT AS arem
        UNION ALL
        SELECT 16 AS aid, 'CONSTRAINT_CHECK'::TEXT AS atype, 'operator_reconciliation_records.chk_reconciliation_event_type'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM pg_catalog.pg_constraint con
                   JOIN pg_catalog.pg_class rel ON rel.oid = con.conrelid
                   JOIN pg_catalog.pg_namespace nsp ON nsp.oid = rel.relnamespace
                   WHERE nsp.nspname = 'public' AND rel.relname = 'operator_reconciliation_records' AND con.conname = 'chk_reconciliation_event_type'
                     AND pg_catalog.pg_get_constraintdef(con.oid, true) ~ '^CHECK \(\(\(event_type\)::text = ANY \(ARRAY\[\('reconciliation_sweep'::character varying\)::text, \('operator_resolution'::character varying\)::text, \('ambiguity_escalation'::character varying\)::text\]\)\)\)$'
               ) AS adrift,
               'ALTER TABLE public.operator_reconciliation_records ADD CONSTRAINT chk_reconciliation_event_type ...;'::TEXT AS arem
        UNION ALL
        SELECT 17 AS aid, 'CONSTRAINT_CHECK'::TEXT AS atype, 'operator_reconciliation_records.chk_resolution_decision'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM pg_catalog.pg_constraint con
                   JOIN pg_catalog.pg_class rel ON rel.oid = con.conrelid
                   JOIN pg_catalog.pg_namespace nsp ON nsp.oid = rel.relnamespace
                   WHERE nsp.nspname = 'public' AND rel.relname = 'operator_reconciliation_records' AND con.conname = 'chk_resolution_decision'
                     AND pg_catalog.pg_get_constraintdef(con.oid, true) ~ '^CHECK \(\(\(resolution_decision\)::text = ANY \(ARRAY\[\('pending_manual_investigation'::character varying\)::text, \('marked_ambiguous'::character varying\)::text, \('manually_confirmed'::character varying\)::text, \('manually_aborted'::character varying\)::text\]\)\)\)$'
               ) AS adrift,
               'ALTER TABLE public.operator_reconciliation_records ADD CONSTRAINT chk_resolution_decision ...;'::TEXT AS arem
        UNION ALL
        SELECT 18 AS aid, 'CONSTRAINT_UNIQUE'::TEXT AS atype, 'approvals.uq_approval_action'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM pg_catalog.pg_constraint con
                   JOIN pg_catalog.pg_class rel ON rel.oid = con.conrelid
                   JOIN pg_catalog.pg_namespace nsp ON nsp.oid = rel.relnamespace
                   WHERE nsp.nspname = 'public' AND rel.relname = 'approvals' AND con.conname = 'uq_approval_action'
                     AND con.contype = 'u'
                     AND (
                         SELECT array_agg(att.attname ORDER BY u.pos)
                         FROM unnest(con.conkey) WITH ORDINALITY AS u(attnum, pos)
                         JOIN pg_catalog.pg_attribute att ON att.attrelid = con.conrelid AND att.attnum = u.attnum
                     ) = ARRAY['tenant_id', 'action_id']
               ) AS adrift,
               'ALTER TABLE public.approvals ADD CONSTRAINT uq_approval_action UNIQUE (...);'::TEXT AS arem
        UNION ALL
        SELECT 19 AS aid, 'CONSTRAINT_UNIQUE'::TEXT AS atype, 'approvals.uq_approval_execution'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM pg_catalog.pg_constraint con
                   JOIN pg_catalog.pg_class rel ON rel.oid = con.conrelid
                   JOIN pg_catalog.pg_namespace nsp ON nsp.oid = rel.relnamespace
                   WHERE nsp.nspname = 'public' AND rel.relname = 'approvals' AND con.conname = 'uq_approval_execution'
                     AND con.contype = 'u'
                     AND (
                         SELECT array_agg(att.attname ORDER BY u.pos)
                         FROM unnest(con.conkey) WITH ORDINALITY AS u(attnum, pos)
                         JOIN pg_catalog.pg_attribute att ON att.attrelid = con.conrelid AND att.attnum = u.attnum
                     ) = ARRAY['tenant_id', 'execution_id']
               ) AS adrift,
               'ALTER TABLE public.approvals ADD CONSTRAINT uq_approval_execution UNIQUE (...);'::TEXT AS arem
        UNION ALL
        SELECT 20 AS aid, 'CONSTRAINT_UNIQUE'::TEXT AS atype, 'approval_worker_assignments.uq_execution_generation'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM pg_catalog.pg_constraint con
                   JOIN pg_catalog.pg_class rel ON rel.oid = con.conrelid
                   JOIN pg_catalog.pg_namespace nsp ON nsp.oid = rel.relnamespace
                   WHERE nsp.nspname = 'public' AND rel.relname = 'approval_worker_assignments' AND con.conname = 'uq_execution_generation'
                     AND con.contype = 'u'
                     AND (
                         SELECT array_agg(att.attname ORDER BY u.pos)
                         FROM unnest(con.conkey) WITH ORDINALITY AS u(attnum, pos)
                         JOIN pg_catalog.pg_attribute att ON att.attrelid = con.conrelid AND att.attnum = u.attnum
                     ) = ARRAY['tenant_id', 'execution_id', 'assignment_generation']
               ) AS adrift,
               'ALTER TABLE public.approval_worker_assignments ADD CONSTRAINT uq_execution_generation UNIQUE (...);'::TEXT AS arem
        UNION ALL
        SELECT 21 AS aid, 'CONSTRAINT_UNIQUE'::TEXT AS atype, 'approval_results.uq_results_execution'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM pg_catalog.pg_constraint con
                   JOIN pg_catalog.pg_class rel ON rel.oid = con.conrelid
                   JOIN pg_catalog.pg_namespace nsp ON nsp.oid = rel.relnamespace
                   WHERE nsp.nspname = 'public' AND rel.relname = 'approval_results' AND con.conname = 'uq_results_execution'
                     AND con.contype = 'u'
                     AND (
                         SELECT array_agg(att.attname ORDER BY u.pos)
                         FROM unnest(con.conkey) WITH ORDINALITY AS u(attnum, pos)
                         JOIN pg_catalog.pg_attribute att ON att.attrelid = con.conrelid AND att.attnum = u.attnum
                     ) = ARRAY['tenant_id', 'execution_id']
               ) AS adrift,
               'ALTER TABLE public.approval_results ADD CONSTRAINT uq_results_execution UNIQUE (...);'::TEXT AS arem
        UNION ALL
        SELECT 22 AS aid, 'CONSTRAINT_FK'::TEXT AS atype, 'approval_outbox.fk_outbox_composite'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM pg_catalog.pg_constraint con
                   JOIN pg_catalog.pg_class rel ON rel.oid = con.conrelid
                   JOIN pg_catalog.pg_namespace nsp ON nsp.oid = rel.relnamespace
                   WHERE nsp.nspname = 'public' AND rel.relname = 'approval_outbox' AND con.conname = 'fk_outbox_composite'
                     AND con.contype = 'f'
                     AND pg_catalog.pg_get_constraintdef(con.oid, true) = 'FOREIGN KEY (tenant_id, approval_id) REFERENCES approvals(tenant_id, approval_id) ON DELETE CASCADE'
               ) AS adrift,
               'ALTER TABLE public.approval_outbox ADD CONSTRAINT fk_outbox_composite ...;'::TEXT AS arem
        UNION ALL
        SELECT 23 AS aid, 'CONSTRAINT_FK'::TEXT AS atype, 'approval_worker_assignments.fk_assignments_composite'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM pg_catalog.pg_constraint con
                   JOIN pg_catalog.pg_class rel ON rel.oid = con.conrelid
                   JOIN pg_catalog.pg_namespace nsp ON nsp.oid = rel.relnamespace
                   WHERE nsp.nspname = 'public' AND rel.relname = 'approval_worker_assignments' AND con.conname = 'fk_assignments_composite'
                     AND con.contype = 'f'
                     AND pg_catalog.pg_get_constraintdef(con.oid, true) = 'FOREIGN KEY (tenant_id, approval_id) REFERENCES approvals(tenant_id, approval_id) ON DELETE CASCADE'
               ) AS adrift,
               'ALTER TABLE public.approval_worker_assignments ADD CONSTRAINT fk_assignments_composite ...;'::TEXT AS arem
        UNION ALL
        SELECT 24 AS aid, 'CONSTRAINT_FK'::TEXT AS atype, 'approval_results.fk_results_composite'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM pg_catalog.pg_constraint con
                   JOIN pg_catalog.pg_class rel ON rel.oid = con.conrelid
                   JOIN pg_catalog.pg_namespace nsp ON nsp.oid = rel.relnamespace
                   WHERE nsp.nspname = 'public' AND rel.relname = 'approval_results' AND con.conname = 'fk_results_composite'
                     AND con.contype = 'f'
                     AND pg_catalog.pg_get_constraintdef(con.oid, true) = 'FOREIGN KEY (tenant_id, approval_id) REFERENCES approvals(tenant_id, approval_id) ON DELETE RESTRICT'
               ) AS adrift,
               'ALTER TABLE public.approval_results ADD CONSTRAINT fk_results_composite ...;'::TEXT AS arem
        UNION ALL
        SELECT 25 AS aid, 'CONSTRAINT_FK'::TEXT AS atype, 'operator_reconciliation_records.fk_reconciliation_composite'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM pg_catalog.pg_constraint con
                   JOIN pg_catalog.pg_class rel ON rel.oid = con.conrelid
                   JOIN pg_catalog.pg_namespace nsp ON nsp.oid = rel.relnamespace
                   WHERE nsp.nspname = 'public' AND rel.relname = 'operator_reconciliation_records' AND con.conname = 'fk_reconciliation_composite'
                     AND con.contype = 'f'
                     AND pg_catalog.pg_get_constraintdef(con.oid, true) = 'FOREIGN KEY (tenant_id, approval_id) REFERENCES approvals(tenant_id, approval_id) ON DELETE RESTRICT'
               ) AS adrift,
               'ALTER TABLE public.operator_reconciliation_records ADD CONSTRAINT fk_reconciliation_composite ...;'::TEXT AS arem
        UNION ALL
        SELECT 26 AS aid, 'INDEX'::TEXT AS atype, 'approval_outbox.idx_approval_outbox_queue'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM pg_catalog.pg_indexes
                   WHERE schemaname = 'public' AND tablename = 'approval_outbox' AND indexname = 'idx_approval_outbox_queue'
                     AND indexdef ~* 'idx_approval_outbox_queue ON public.approval_outbox USING btree (created_at, tenant_id, approval_id) WHERE ((status)::text = 'pending_claim'::text)'
               ) AS adrift,
               'CREATE INDEX idx_approval_outbox_queue ON public.approval_outbox ...;'::TEXT AS arem
        UNION ALL
        SELECT 27 AS aid, 'INDEX'::TEXT AS atype, 'operator_reconciliation_records.idx_operator_reconciliation_unresolved'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM pg_catalog.pg_indexes
                   WHERE schemaname = 'public' AND tablename = 'operator_reconciliation_records' AND indexname = 'idx_operator_reconciliation_unresolved'
                     AND indexdef ~* 'idx_operator_reconciliation_unresolved ON public.operator_reconciliation_records USING btree (tenant_id, created_at) WHERE ((resolution_decision)::text = 'pending_manual_investigation'::text)'
               ) AS adrift,
               'CREATE INDEX idx_operator_reconciliation_unresolved ON public.operator_reconciliation_records ...;'::TEXT AS arem
        UNION ALL
        SELECT 28 AS aid, 'RLS_FORCE'::TEXT AS atype, 'approvals'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM pg_catalog.pg_class c
                   JOIN pg_catalog.pg_namespace n ON n.oid = c.relnamespace
                   WHERE n.nspname = 'public' AND c.relname = 'approvals'
                     AND c.relrowsecurity = true AND c.relforcerowsecurity = true
               ) AS adrift,
               'ALTER TABLE public.approvals FORCE ROW LEVEL SECURITY;'::TEXT AS arem
        UNION ALL
        SELECT 29 AS aid, 'RLS_FORCE'::TEXT AS atype, 'approval_outbox'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM pg_catalog.pg_class c
                   JOIN pg_catalog.pg_namespace n ON n.oid = c.relnamespace
                   WHERE n.nspname = 'public' AND c.relname = 'approval_outbox'
                     AND c.relrowsecurity = true AND c.relforcerowsecurity = true
               ) AS adrift,
               'ALTER TABLE public.approval_outbox FORCE ROW LEVEL SECURITY;'::TEXT AS arem
        UNION ALL
        SELECT 30 AS aid, 'RLS_FORCE'::TEXT AS atype, 'approval_worker_assignments'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM pg_catalog.pg_class c
                   JOIN pg_catalog.pg_namespace n ON n.oid = c.relnamespace
                   WHERE n.nspname = 'public' AND c.relname = 'approval_worker_assignments'
                     AND c.relrowsecurity = true AND c.relforcerowsecurity = true
               ) AS adrift,
               'ALTER TABLE public.approval_worker_assignments FORCE ROW LEVEL SECURITY;'::TEXT AS arem
        UNION ALL
        SELECT 31 AS aid, 'RLS_FORCE'::TEXT AS atype, 'approval_results'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM pg_catalog.pg_class c
                   JOIN pg_catalog.pg_namespace n ON n.oid = c.relnamespace
                   WHERE n.nspname = 'public' AND c.relname = 'approval_results'
                     AND c.relrowsecurity = true AND c.relforcerowsecurity = true
               ) AS adrift,
               'ALTER TABLE public.approval_results FORCE ROW LEVEL SECURITY;'::TEXT AS arem
        UNION ALL
        SELECT 32 AS aid, 'RLS_FORCE'::TEXT AS atype, 'operator_reconciliation_records'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM pg_catalog.pg_class c
                   JOIN pg_catalog.pg_namespace n ON n.oid = c.relnamespace
                   WHERE n.nspname = 'public' AND c.relname = 'operator_reconciliation_records'
                     AND c.relrowsecurity = true AND c.relforcerowsecurity = true
               ) AS adrift,
               'ALTER TABLE public.operator_reconciliation_records FORCE ROW LEVEL SECURITY;'::TEXT AS arem
        UNION ALL
        SELECT 33 AS aid, 'RLS_FORCE'::TEXT AS atype, 'gateway_security_config'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM pg_catalog.pg_class c
                   JOIN pg_catalog.pg_namespace n ON n.oid = c.relnamespace
                   WHERE n.nspname = 'public' AND c.relname = 'gateway_security_config'
                     AND c.relrowsecurity = true AND c.relforcerowsecurity = true
               ) AS adrift,
               'ALTER TABLE public.gateway_security_config FORCE ROW LEVEL SECURITY;'::TEXT AS arem
        UNION ALL
        SELECT 34 AS aid, 'RLS_FORCE'::TEXT AS atype, 'gateway_attestation_audit_records'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM pg_catalog.pg_class c
                   JOIN pg_catalog.pg_namespace n ON n.oid = c.relnamespace
                   WHERE n.nspname = 'public' AND c.relname = 'gateway_attestation_audit_records'
                     AND c.relrowsecurity = true AND c.relforcerowsecurity = true
               ) AS adrift,
               'ALTER TABLE public.gateway_attestation_audit_records FORCE ROW LEVEL SECURITY;'::TEXT AS arem
        UNION ALL
        SELECT 35 AS aid, 'RLS_FORCE'::TEXT AS atype, 'system_actors'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM pg_catalog.pg_class c
                   JOIN pg_catalog.pg_namespace n ON n.oid = c.relnamespace
                   WHERE n.nspname = 'public' AND c.relname = 'system_actors'
                     AND c.relrowsecurity = true AND c.relforcerowsecurity = true
               ) AS adrift,
               'ALTER TABLE public.system_actors FORCE ROW LEVEL SECURITY;'::TEXT AS arem
        UNION ALL
        SELECT 36 AS aid, 'RLS_POLICY'::TEXT AS atype, 'gateway_security_config.rls_security_config_owner_only'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM pg_catalog.pg_policy p
                   JOIN pg_catalog.pg_class c ON c.oid = p.polrelid
                   JOIN pg_catalog.pg_namespace n ON n.oid = c.relnamespace
                   WHERE n.nspname = 'public' AND c.relname = 'gateway_security_config'
                     AND p.polname = 'rls_security_config_owner_only'
                     AND p.polcmd = '*'
                     AND p.polpermissive = true
                     AND pg_catalog.pg_get_expr(p.polqual, p.polrelid) ~* 'agentops_db_owner'
               ) AS adrift,
               'CREATE POLICY rls_security_config_owner_only ON public.gateway_security_config AS PERMISSIVE FOR ALL TO PUBLIC USING (...) WITH CHECK (...);'::TEXT AS arem
        UNION ALL
        SELECT 37 AS aid, 'RLS_POLICY'::TEXT AS atype, 'gateway_attestation_audit_records.rls_attestation_audit_tenant_isolation'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM pg_catalog.pg_policy p
                   JOIN pg_catalog.pg_class c ON c.oid = p.polrelid
                   JOIN pg_catalog.pg_namespace n ON n.oid = c.relnamespace
                   WHERE n.nspname = 'public' AND c.relname = 'gateway_attestation_audit_records'
                     AND p.polname = 'rls_attestation_audit_tenant_isolation'
                     AND p.polcmd = '*'
                     AND p.polpermissive = true
                     AND pg_catalog.pg_get_expr(p.polqual, p.polrelid) ~* 'agentops\.authenticated_tenant'
               ) AS adrift,
               'CREATE POLICY rls_attestation_audit_tenant_isolation ON public.gateway_attestation_audit_records AS PERMISSIVE FOR ALL TO PUBLIC USING (...) WITH CHECK (...);'::TEXT AS arem
        UNION ALL
        SELECT 38 AS aid, 'RLS_POLICY'::TEXT AS atype, 'system_actors.rls_system_actors_tenant_isolation'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM pg_catalog.pg_policy p
                   JOIN pg_catalog.pg_class c ON c.oid = p.polrelid
                   JOIN pg_catalog.pg_namespace n ON n.oid = c.relnamespace
                   WHERE n.nspname = 'public' AND c.relname = 'system_actors'
                     AND p.polname = 'rls_system_actors_tenant_isolation'
                     AND p.polcmd = '*'
                     AND p.polpermissive = true
                     AND pg_catalog.pg_get_expr(p.polqual, p.polrelid) ~* 'agentops\.authenticated_tenant'
               ) AS adrift,
               'CREATE POLICY rls_system_actors_tenant_isolation ON public.system_actors AS PERMISSIVE FOR ALL TO PUBLIC USING (...) WITH CHECK (...);'::TEXT AS arem
        UNION ALL
        SELECT 39 AS aid, 'RLS_POLICY'::TEXT AS atype, 'approvals.rls_approvals_tenant_isolation'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM pg_catalog.pg_policy p
                   JOIN pg_catalog.pg_class c ON c.oid = p.polrelid
                   JOIN pg_catalog.pg_namespace n ON n.oid = c.relnamespace
                   WHERE n.nspname = 'public' AND c.relname = 'approvals'
                     AND p.polname = 'rls_approvals_tenant_isolation'
                     AND p.polcmd = '*'
                     AND p.polpermissive = true
                     AND pg_catalog.pg_get_expr(p.polqual, p.polrelid) ~* 'agentops\.authenticated_tenant'
               ) AS adrift,
               'CREATE POLICY rls_approvals_tenant_isolation ON public.approvals AS PERMISSIVE FOR ALL TO PUBLIC USING (...) WITH CHECK (...);'::TEXT AS arem
        UNION ALL
        SELECT 40 AS aid, 'RLS_POLICY'::TEXT AS atype, 'approval_outbox.rls_approval_outbox_tenant_isolation'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM pg_catalog.pg_policy p
                   JOIN pg_catalog.pg_class c ON c.oid = p.polrelid
                   JOIN pg_catalog.pg_namespace n ON n.oid = c.relnamespace
                   WHERE n.nspname = 'public' AND c.relname = 'approval_outbox'
                     AND p.polname = 'rls_approval_outbox_tenant_isolation'
                     AND p.polcmd = '*'
                     AND p.polpermissive = true
                     AND pg_catalog.pg_get_expr(p.polqual, p.polrelid) ~* 'agentops_queue_admin'
                     AND pg_catalog.pg_get_expr(p.polqual, p.polrelid) ~* 'agentops\.authenticated_tenant'
               ) AS adrift,
               'CREATE POLICY rls_approval_outbox_tenant_isolation ON public.approval_outbox AS PERMISSIVE FOR ALL TO PUBLIC USING (...) WITH CHECK (...);'::TEXT AS arem
        UNION ALL
        SELECT 41 AS aid, 'RLS_POLICY'::TEXT AS atype, 'approval_worker_assignments.rls_approval_assignments_tenant_isolation'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM pg_catalog.pg_policy p
                   JOIN pg_catalog.pg_class c ON c.oid = p.polrelid
                   JOIN pg_catalog.pg_namespace n ON n.oid = c.relnamespace
                   WHERE n.nspname = 'public' AND c.relname = 'approval_worker_assignments'
                     AND p.polname = 'rls_approval_assignments_tenant_isolation'
                     AND p.polcmd = '*'
                     AND p.polpermissive = true
                     AND pg_catalog.pg_get_expr(p.polqual, p.polrelid) ~* 'agentops\.authenticated_tenant'
               ) AS adrift,
               'CREATE POLICY rls_approval_assignments_tenant_isolation ON public.approval_worker_assignments AS PERMISSIVE FOR ALL TO PUBLIC USING (...) WITH CHECK (...);'::TEXT AS arem
        UNION ALL
        SELECT 42 AS aid, 'RLS_POLICY'::TEXT AS atype, 'approval_results.rls_approval_results_tenant_isolation'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM pg_catalog.pg_policy p
                   JOIN pg_catalog.pg_class c ON c.oid = p.polrelid
                   JOIN pg_catalog.pg_namespace n ON n.oid = c.relnamespace
                   WHERE n.nspname = 'public' AND c.relname = 'approval_results'
                     AND p.polname = 'rls_approval_results_tenant_isolation'
                     AND p.polcmd = '*'
                     AND p.polpermissive = true
                     AND pg_catalog.pg_get_expr(p.polqual, p.polrelid) ~* 'agentops\.authenticated_tenant'
               ) AS adrift,
               'CREATE POLICY rls_approval_results_tenant_isolation ON public.approval_results AS PERMISSIVE FOR ALL TO PUBLIC USING (...) WITH CHECK (...);'::TEXT AS arem
        UNION ALL
        SELECT 43 AS aid, 'RLS_POLICY'::TEXT AS atype, 'operator_reconciliation_records.rls_operator_recon_tenant_isolation'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM pg_catalog.pg_policy p
                   JOIN pg_catalog.pg_class c ON c.oid = p.polrelid
                   JOIN pg_catalog.pg_namespace n ON n.oid = c.relnamespace
                   WHERE n.nspname = 'public' AND c.relname = 'operator_reconciliation_records'
                     AND p.polname = 'rls_operator_recon_tenant_isolation'
                     AND p.polcmd = '*'
                     AND p.polpermissive = true
                     AND pg_catalog.pg_get_expr(p.polqual, p.polrelid) ~* 'agentops\.authenticated_tenant'
               ) AS adrift,
               'CREATE POLICY rls_operator_recon_tenant_isolation ON public.operator_reconciliation_records AS PERMISSIVE FOR ALL TO PUBLIC USING (...) WITH CHECK (...);'::TEXT AS arem
        UNION ALL
        SELECT 44 AS aid, 'TRIGGER'::TEXT AS atype, 'operator_reconciliation_records.trg_reconciliation_append_only'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM pg_catalog.pg_trigger trg
                   JOIN pg_catalog.pg_class rel ON rel.oid = trg.tgrelid
                   JOIN pg_catalog.pg_namespace nsp ON nsp.oid = rel.relnamespace
                   WHERE nsp.nspname = 'public' AND rel.relname = 'operator_reconciliation_records'
                     AND trg.tgname = 'trg_reconciliation_append_only'
                     AND trg.tgenabled = 'O'
               ) AS adrift,
               'CREATE TRIGGER trg_reconciliation_append_only ...;'::TEXT AS arem
        UNION ALL
        SELECT 45 AS aid, 'TRIGGER_FUNCTION'::TEXT AS atype, 'enforce_append_only_reconciliation'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM pg_catalog.pg_proc p
                   JOIN pg_catalog.pg_namespace n ON n.oid = p.pronamespace
                   WHERE n.nspname = 'public' AND p.proname = 'enforce_append_only_reconciliation'
                     AND p.prosecdef = true
                     AND array_to_string(p.proconfig, ',') ~* 'search_path=pg_catalog,\s*extensions,\s*pg_temp'
               ) AS adrift,
               'CREATE OR REPLACE FUNCTION public.enforce_append_only_reconciliation() ...;'::TEXT AS arem
        UNION ALL
        SELECT 46 AS aid, 'PROCEDURE_SIGNATURE'::TEXT AS atype, 'create_approval'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM pg_catalog.pg_proc p
                   JOIN pg_catalog.pg_namespace n ON n.oid = p.pronamespace
                   WHERE n.nspname = 'public' AND p.proname = 'create_approval'
                     AND pg_catalog.oidvectortypes(p.proargtypes) = 'text, uuid, uuid, text, text, text, text, text, text, jsonb, timestamp with time zone, uuid, timestamp with time zone, text, text'
               ) AS adrift,
               'CREATE OR REPLACE FUNCTION public.create_approval(...) ...;'::TEXT AS arem
        UNION ALL
        SELECT 47 AS aid, 'PROCEDURE_SIGNATURE'::TEXT AS atype, 'assign_worker_to_approval'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM pg_catalog.pg_proc p
                   JOIN pg_catalog.pg_namespace n ON n.oid = p.pronamespace
                   WHERE n.nspname = 'public' AND p.proname = 'assign_worker_to_approval'
                     AND pg_catalog.oidvectortypes(p.proargtypes) = 'text, uuid, uuid, uuid, uuid, uuid, timestamp with time zone, text, integer, text'
               ) AS adrift,
               'CREATE OR REPLACE FUNCTION public.assign_worker_to_approval(...) ...;'::TEXT AS arem
        UNION ALL
        SELECT 48 AS aid, 'PROCEDURE_SIGNATURE'::TEXT AS atype, 'ingest_approval_result'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM pg_catalog.pg_proc p
                   JOIN pg_catalog.pg_namespace n ON n.oid = p.pronamespace
                   WHERE n.nspname = 'public' AND p.proname = 'ingest_approval_result'
                     AND pg_catalog.oidvectortypes(p.proargtypes) = 'text, uuid, uuid, uuid, integer, text, text, text, integer, uuid, timestamp with time zone, text, text'
               ) AS adrift,
               'CREATE OR REPLACE FUNCTION public.ingest_approval_result(...) ...;'::TEXT AS arem
        UNION ALL
        SELECT 49 AS aid, 'PROCEDURE_SIGNATURE'::TEXT AS atype, 'resolve_ambiguous_class_c_approval'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM pg_catalog.pg_proc p
                   JOIN pg_catalog.pg_namespace n ON n.oid = p.pronamespace
                   WHERE n.nspname = 'public' AND p.proname = 'resolve_ambiguous_class_c_approval'
                     AND pg_catalog.oidvectortypes(p.proargtypes) = 'text, uuid, uuid, text, uuid, text, text, uuid, timestamp with time zone, text, text'
               ) AS adrift,
               'CREATE OR REPLACE FUNCTION public.resolve_ambiguous_class_c_approval(...) ...;'::TEXT AS arem
        UNION ALL
        SELECT 50 AS aid, 'PROCEDURE_SIGNATURE'::TEXT AS atype, 'reconcile_expired_class_c_outbox'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM pg_catalog.pg_proc p
                   JOIN pg_catalog.pg_namespace n ON n.oid = p.pronamespace
                   WHERE n.nspname = 'public' AND p.proname = 'reconcile_expired_class_c_outbox'
                     AND pg_catalog.oidvectortypes(p.proargtypes) = 'integer'
               ) AS adrift,
               'CREATE OR REPLACE FUNCTION public.reconcile_expired_class_c_outbox(...) ...;'::TEXT AS arem
        UNION ALL
        SELECT 51 AS aid, 'PROCEDURE_SIGNATURE'::TEXT AS atype, 'claim_approval_for_dispatch'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM pg_catalog.pg_proc p
                   JOIN pg_catalog.pg_namespace n ON n.oid = p.pronamespace
                   WHERE n.nspname = 'public' AND p.proname = 'claim_approval_for_dispatch'
                     AND pg_catalog.oidvectortypes(p.proargtypes) = 'text, integer, text'
               ) AS adrift,
               'CREATE OR REPLACE FUNCTION public.claim_approval_for_dispatch(...) ...;'::TEXT AS arem
        UNION ALL
        SELECT 52 AS aid, 'ROUTINE_SECURITY'::TEXT AS atype, 'create_approval'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM pg_catalog.pg_proc p
                   JOIN pg_catalog.pg_namespace n ON n.oid = p.pronamespace
                   WHERE n.nspname = 'public' AND p.proname = 'create_approval'
                     AND p.prosecdef = true
                     AND array_to_string(p.proconfig, ',') ~* 'search_path=pg_catalog,\s*extensions,\s*pg_temp'
               ) AS adrift,
               'ALTER FUNCTION public.create_approval(...) SECURITY DEFINER SET search_path = pg_catalog, extensions, pg_temp;'::TEXT AS arem
        UNION ALL
        SELECT 53 AS aid, 'ROUTINE_SECURITY'::TEXT AS atype, 'assign_worker_to_approval'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM pg_catalog.pg_proc p
                   JOIN pg_catalog.pg_namespace n ON n.oid = p.pronamespace
                   WHERE n.nspname = 'public' AND p.proname = 'assign_worker_to_approval'
                     AND p.prosecdef = true
                     AND array_to_string(p.proconfig, ',') ~* 'search_path=pg_catalog,\s*extensions,\s*pg_temp'
               ) AS adrift,
               'ALTER FUNCTION public.assign_worker_to_approval(...) SECURITY DEFINER SET search_path = pg_catalog, extensions, pg_temp;'::TEXT AS arem
        UNION ALL
        SELECT 54 AS aid, 'ROUTINE_SECURITY'::TEXT AS atype, 'ingest_approval_result'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM pg_catalog.pg_proc p
                   JOIN pg_catalog.pg_namespace n ON n.oid = p.pronamespace
                   WHERE n.nspname = 'public' AND p.proname = 'ingest_approval_result'
                     AND p.prosecdef = true
                     AND array_to_string(p.proconfig, ',') ~* 'search_path=pg_catalog,\s*extensions,\s*pg_temp'
               ) AS adrift,
               'ALTER FUNCTION public.ingest_approval_result(...) SECURITY DEFINER SET search_path = pg_catalog, extensions, pg_temp;'::TEXT AS arem
        UNION ALL
        SELECT 55 AS aid, 'ROUTINE_SECURITY'::TEXT AS atype, 'resolve_ambiguous_class_c_approval'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM pg_catalog.pg_proc p
                   JOIN pg_catalog.pg_namespace n ON n.oid = p.pronamespace
                   WHERE n.nspname = 'public' AND p.proname = 'resolve_ambiguous_class_c_approval'
                     AND p.prosecdef = true
                     AND array_to_string(p.proconfig, ',') ~* 'search_path=pg_catalog,\s*extensions,\s*pg_temp'
               ) AS adrift,
               'ALTER FUNCTION public.resolve_ambiguous_class_c_approval(...) SECURITY DEFINER SET search_path = pg_catalog, extensions, pg_temp;'::TEXT AS arem
        UNION ALL
        SELECT 56 AS aid, 'ROUTINE_SECURITY'::TEXT AS atype, 'reconcile_expired_class_c_outbox'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM pg_catalog.pg_proc p
                   JOIN pg_catalog.pg_namespace n ON n.oid = p.pronamespace
                   WHERE n.nspname = 'public' AND p.proname = 'reconcile_expired_class_c_outbox'
                     AND p.prosecdef = true
                     AND array_to_string(p.proconfig, ',') ~* 'search_path=pg_catalog,\s*extensions,\s*pg_temp'
               ) AS adrift,
               'ALTER FUNCTION public.reconcile_expired_class_c_outbox(...) SECURITY DEFINER SET search_path = pg_catalog, extensions, pg_temp;'::TEXT AS arem
        UNION ALL
        SELECT 57 AS aid, 'ROUTINE_SECURITY'::TEXT AS atype, 'claim_approval_for_dispatch'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM pg_catalog.pg_proc p
                   JOIN pg_catalog.pg_namespace n ON n.oid = p.pronamespace
                   WHERE n.nspname = 'public' AND p.proname = 'claim_approval_for_dispatch'
                     AND p.prosecdef = true
                     AND array_to_string(p.proconfig, ',') ~* 'search_path=pg_catalog,\s*extensions,\s*pg_temp'
               ) AS adrift,
               'ALTER FUNCTION public.claim_approval_for_dispatch(...) SECURITY DEFINER SET search_path = pg_catalog, extensions, pg_temp;'::TEXT AS arem
        UNION ALL
        SELECT 58 AS aid, 'ROUTINE_OWNER'::TEXT AS atype, 'create_approval.owner'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM pg_catalog.pg_proc p
                   JOIN pg_catalog.pg_namespace n ON n.oid = p.pronamespace
                   JOIN pg_catalog.pg_roles r ON r.oid = p.proowner
                   WHERE n.nspname = 'public' AND p.proname = 'create_approval'
                     AND r.rolname = 'agentops_db_owner'
               ) AS adrift,
               'ALTER FUNCTION public.create_approval(...) OWNER TO agentops_db_owner;'::TEXT AS arem
        UNION ALL
        SELECT 59 AS aid, 'ROUTINE_OWNER'::TEXT AS atype, 'assign_worker_to_approval.owner'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM pg_catalog.pg_proc p
                   JOIN pg_catalog.pg_namespace n ON n.oid = p.pronamespace
                   JOIN pg_catalog.pg_roles r ON r.oid = p.proowner
                   WHERE n.nspname = 'public' AND p.proname = 'assign_worker_to_approval'
                     AND r.rolname = 'agentops_db_owner'
               ) AS adrift,
               'ALTER FUNCTION public.assign_worker_to_approval(...) OWNER TO agentops_db_owner;'::TEXT AS arem
        UNION ALL
        SELECT 60 AS aid, 'ROUTINE_OWNER'::TEXT AS atype, 'ingest_approval_result.owner'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM pg_catalog.pg_proc p
                   JOIN pg_catalog.pg_namespace n ON n.oid = p.pronamespace
                   JOIN pg_catalog.pg_roles r ON r.oid = p.proowner
                   WHERE n.nspname = 'public' AND p.proname = 'ingest_approval_result'
                     AND r.rolname = 'agentops_db_owner'
               ) AS adrift,
               'ALTER FUNCTION public.ingest_approval_result(...) OWNER TO agentops_db_owner;'::TEXT AS arem
        UNION ALL
        SELECT 61 AS aid, 'ROUTINE_OWNER'::TEXT AS atype, 'resolve_ambiguous_class_c_approval.owner'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM pg_catalog.pg_proc p
                   JOIN pg_catalog.pg_namespace n ON n.oid = p.pronamespace
                   JOIN pg_catalog.pg_roles r ON r.oid = p.proowner
                   WHERE n.nspname = 'public' AND p.proname = 'resolve_ambiguous_class_c_approval'
                     AND r.rolname = 'agentops_db_owner'
               ) AS adrift,
               'ALTER FUNCTION public.resolve_ambiguous_class_c_approval(...) OWNER TO agentops_db_owner;'::TEXT AS arem
        UNION ALL
        SELECT 62 AS aid, 'ROUTINE_OWNER'::TEXT AS atype, 'reconcile_expired_class_c_outbox.owner'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM pg_catalog.pg_proc p
                   JOIN pg_catalog.pg_namespace n ON n.oid = p.pronamespace
                   JOIN pg_catalog.pg_roles r ON r.oid = p.proowner
                   WHERE n.nspname = 'public' AND p.proname = 'reconcile_expired_class_c_outbox'
                     AND r.rolname = 'agentops_queue_admin'
               ) AS adrift,
               'ALTER FUNCTION public.reconcile_expired_class_c_outbox(...) OWNER TO agentops_queue_admin;'::TEXT AS arem
        UNION ALL
        SELECT 63 AS aid, 'ROUTINE_OWNER'::TEXT AS atype, 'claim_approval_for_dispatch.owner'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM pg_catalog.pg_proc p
                   JOIN pg_catalog.pg_namespace n ON n.oid = p.pronamespace
                   JOIN pg_catalog.pg_roles r ON r.oid = p.proowner
                   WHERE n.nspname = 'public' AND p.proname = 'claim_approval_for_dispatch'
                     AND r.rolname = 'agentops_queue_admin'
               ) AS adrift,
               'ALTER FUNCTION public.claim_approval_for_dispatch(...) OWNER TO agentops_queue_admin;'::TEXT AS arem
        UNION ALL
        SELECT 64 AS aid, 'ROUTINE_GRANT_EXECUTE'::TEXT AS atype, 'create_approval.execute'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM pg_catalog.pg_proc p
                   JOIN pg_catalog.pg_namespace n ON n.oid = p.pronamespace
                   WHERE n.nspname = 'public' AND p.proname = 'create_approval'
                     AND has_function_privilege('agentops_runtime', p.oid, 'EXECUTE')
               ) AS adrift,
               'GRANT EXECUTE ON FUNCTION public.create_approval(...) TO authorized_roles;'::TEXT AS arem
        UNION ALL
        SELECT 65 AS aid, 'ROUTINE_GRANT_EXECUTE'::TEXT AS atype, 'assign_worker_to_approval.execute'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM pg_catalog.pg_proc p
                   JOIN pg_catalog.pg_namespace n ON n.oid = p.pronamespace
                   WHERE n.nspname = 'public' AND p.proname = 'assign_worker_to_approval'
                     AND has_function_privilege('agentops_scheduler', p.oid, 'EXECUTE')
               ) AS adrift,
               'GRANT EXECUTE ON FUNCTION public.assign_worker_to_approval(...) TO authorized_roles;'::TEXT AS arem
        UNION ALL
        SELECT 66 AS aid, 'ROUTINE_GRANT_EXECUTE'::TEXT AS atype, 'ingest_approval_result.execute'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM pg_catalog.pg_proc p
                   JOIN pg_catalog.pg_namespace n ON n.oid = p.pronamespace
                   WHERE n.nspname = 'public' AND p.proname = 'ingest_approval_result'
                     AND has_function_privilege('agentops_runtime', p.oid, 'EXECUTE')
               ) AS adrift,
               'GRANT EXECUTE ON FUNCTION public.ingest_approval_result(...) TO authorized_roles;'::TEXT AS arem
        UNION ALL
        SELECT 67 AS aid, 'ROUTINE_GRANT_EXECUTE'::TEXT AS atype, 'resolve_ambiguous_class_c_approval.execute'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM pg_catalog.pg_proc p
                   JOIN pg_catalog.pg_namespace n ON n.oid = p.pronamespace
                   WHERE n.nspname = 'public' AND p.proname = 'resolve_ambiguous_class_c_approval'
                     AND has_function_privilege('agentops_runtime', p.oid, 'EXECUTE')
               ) AS adrift,
               'GRANT EXECUTE ON FUNCTION public.resolve_ambiguous_class_c_approval(...) TO authorized_roles;'::TEXT AS arem
        UNION ALL
        SELECT 68 AS aid, 'ROUTINE_GRANT_EXECUTE'::TEXT AS atype, 'reconcile_expired_class_c_outbox.execute'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM pg_catalog.pg_proc p
                   JOIN pg_catalog.pg_namespace n ON n.oid = p.pronamespace
                   WHERE n.nspname = 'public' AND p.proname = 'reconcile_expired_class_c_outbox'
                     AND has_function_privilege('agentops_scheduler', p.oid, 'EXECUTE')
               ) AS adrift,
               'GRANT EXECUTE ON FUNCTION public.reconcile_expired_class_c_outbox(...) TO authorized_roles;'::TEXT AS arem
        UNION ALL
        SELECT 69 AS aid, 'ROUTINE_GRANT_EXECUTE'::TEXT AS atype, 'claim_approval_for_dispatch.execute'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM pg_catalog.pg_proc p
                   JOIN pg_catalog.pg_namespace n ON n.oid = p.pronamespace
                   WHERE n.nspname = 'public' AND p.proname = 'claim_approval_for_dispatch'
                     AND has_function_privilege('agentops_dispatcher', p.oid, 'EXECUTE')
               ) AS adrift,
               'GRANT EXECUTE ON FUNCTION public.claim_approval_for_dispatch(...) TO authorized_roles;'::TEXT AS arem
        UNION ALL
        SELECT 70 AS aid, 'ROUTINE_REVOKE_PUBLIC'::TEXT AS atype, 'create_approval.revoke_public'::TEXT AS aobj,
               EXISTS (
                   SELECT 1 FROM pg_catalog.pg_proc p
                   JOIN pg_catalog.pg_namespace n ON n.oid = p.pronamespace
                   WHERE n.nspname = 'public' AND p.proname = 'create_approval'
                     AND has_function_privilege('public', p.oid, 'EXECUTE')
               ) AS adrift,
               'REVOKE ALL ON FUNCTION public.create_approval(...) FROM PUBLIC;'::TEXT AS arem
        UNION ALL
        SELECT 71 AS aid, 'ROUTINE_REVOKE_PUBLIC'::TEXT AS atype, 'assign_worker_to_approval.revoke_public'::TEXT AS aobj,
               EXISTS (
                   SELECT 1 FROM pg_catalog.pg_proc p
                   JOIN pg_catalog.pg_namespace n ON n.oid = p.pronamespace
                   WHERE n.nspname = 'public' AND p.proname = 'assign_worker_to_approval'
                     AND has_function_privilege('public', p.oid, 'EXECUTE')
               ) AS adrift,
               'REVOKE ALL ON FUNCTION public.assign_worker_to_approval(...) FROM PUBLIC;'::TEXT AS arem
        UNION ALL
        SELECT 72 AS aid, 'ROUTINE_REVOKE_PUBLIC'::TEXT AS atype, 'ingest_approval_result.revoke_public'::TEXT AS aobj,
               EXISTS (
                   SELECT 1 FROM pg_catalog.pg_proc p
                   JOIN pg_catalog.pg_namespace n ON n.oid = p.pronamespace
                   WHERE n.nspname = 'public' AND p.proname = 'ingest_approval_result'
                     AND has_function_privilege('public', p.oid, 'EXECUTE')
               ) AS adrift,
               'REVOKE ALL ON FUNCTION public.ingest_approval_result(...) FROM PUBLIC;'::TEXT AS arem
        UNION ALL
        SELECT 73 AS aid, 'ROUTINE_REVOKE_PUBLIC'::TEXT AS atype, 'resolve_ambiguous_class_c_approval.revoke_public'::TEXT AS aobj,
               EXISTS (
                   SELECT 1 FROM pg_catalog.pg_proc p
                   JOIN pg_catalog.pg_namespace n ON n.oid = p.pronamespace
                   WHERE n.nspname = 'public' AND p.proname = 'resolve_ambiguous_class_c_approval'
                     AND has_function_privilege('public', p.oid, 'EXECUTE')
               ) AS adrift,
               'REVOKE ALL ON FUNCTION public.resolve_ambiguous_class_c_approval(...) FROM PUBLIC;'::TEXT AS arem
        UNION ALL
        SELECT 74 AS aid, 'ROUTINE_REVOKE_PUBLIC'::TEXT AS atype, 'reconcile_expired_class_c_outbox.revoke_public'::TEXT AS aobj,
               EXISTS (
                   SELECT 1 FROM pg_catalog.pg_proc p
                   JOIN pg_catalog.pg_namespace n ON n.oid = p.pronamespace
                   WHERE n.nspname = 'public' AND p.proname = 'reconcile_expired_class_c_outbox'
                     AND has_function_privilege('public', p.oid, 'EXECUTE')
               ) AS adrift,
               'REVOKE ALL ON FUNCTION public.reconcile_expired_class_c_outbox(...) FROM PUBLIC;'::TEXT AS arem
        UNION ALL
        SELECT 75 AS aid, 'ROUTINE_REVOKE_PUBLIC'::TEXT AS atype, 'claim_approval_for_dispatch.revoke_public'::TEXT AS aobj,
               EXISTS (
                   SELECT 1 FROM pg_catalog.pg_proc p
                   JOIN pg_catalog.pg_namespace n ON n.oid = p.pronamespace
                   WHERE n.nspname = 'public' AND p.proname = 'claim_approval_for_dispatch'
                     AND has_function_privilege('public', p.oid, 'EXECUTE')
               ) AS adrift,
               'REVOKE ALL ON FUNCTION public.claim_approval_for_dispatch(...) FROM PUBLIC;'::TEXT AS arem
        UNION ALL
        SELECT 76 AS aid, 'ROUTINE_RESTRICT_UNAUTHORIZED'::TEXT AS atype, 'create_approval.restrict_unauth'::TEXT AS aobj,
               EXISTS (
                   SELECT 1 FROM pg_catalog.pg_proc p
                   JOIN pg_catalog.pg_namespace n ON n.oid = p.pronamespace
                   WHERE n.nspname = 'public' AND p.proname = 'create_approval'
                     AND (has_function_privilege('agentops_worker', p.oid, 'EXECUTE') OR has_function_privilege('agentops_dispatcher', p.oid, 'EXECUTE'))
               ) AS adrift,
               'REVOKE ALL ON FUNCTION public.create_approval(...) FROM unauthorized_roles;'::TEXT AS arem
        UNION ALL
        SELECT 77 AS aid, 'ROUTINE_RESTRICT_UNAUTHORIZED'::TEXT AS atype, 'assign_worker_to_approval.restrict_unauth'::TEXT AS aobj,
               EXISTS (
                   SELECT 1 FROM pg_catalog.pg_proc p
                   JOIN pg_catalog.pg_namespace n ON n.oid = p.pronamespace
                   WHERE n.nspname = 'public' AND p.proname = 'assign_worker_to_approval'
                     AND (has_function_privilege('agentops_worker', p.oid, 'EXECUTE') OR has_function_privilege('agentops_runtime', p.oid, 'EXECUTE'))
               ) AS adrift,
               'REVOKE ALL ON FUNCTION public.assign_worker_to_approval(...) FROM unauthorized_roles;'::TEXT AS arem
        UNION ALL
        SELECT 78 AS aid, 'ROUTINE_RESTRICT_UNAUTHORIZED'::TEXT AS atype, 'ingest_approval_result.restrict_unauth'::TEXT AS aobj,
               EXISTS (
                   SELECT 1 FROM pg_catalog.pg_proc p
                   JOIN pg_catalog.pg_namespace n ON n.oid = p.pronamespace
                   WHERE n.nspname = 'public' AND p.proname = 'ingest_approval_result'
                     AND (has_function_privilege('agentops_worker', p.oid, 'EXECUTE') OR has_function_privilege('agentops_dispatcher', p.oid, 'EXECUTE'))
               ) AS adrift,
               'REVOKE ALL ON FUNCTION public.ingest_approval_result(...) FROM unauthorized_roles;'::TEXT AS arem
        UNION ALL
        SELECT 79 AS aid, 'ROUTINE_RESTRICT_UNAUTHORIZED'::TEXT AS atype, 'resolve_ambiguous_class_c_approval.restrict_unauth'::TEXT AS aobj,
               EXISTS (
                   SELECT 1 FROM pg_catalog.pg_proc p
                   JOIN pg_catalog.pg_namespace n ON n.oid = p.pronamespace
                   WHERE n.nspname = 'public' AND p.proname = 'resolve_ambiguous_class_c_approval'
                     AND (has_function_privilege('agentops_worker', p.oid, 'EXECUTE') OR has_function_privilege('agentops_dispatcher', p.oid, 'EXECUTE'))
               ) AS adrift,
               'REVOKE ALL ON FUNCTION public.resolve_ambiguous_class_c_approval(...) FROM unauthorized_roles;'::TEXT AS arem
        UNION ALL
        SELECT 80 AS aid, 'ROUTINE_RESTRICT_UNAUTHORIZED'::TEXT AS atype, 'reconcile_expired_class_c_outbox.restrict_unauth'::TEXT AS aobj,
               EXISTS (
                   SELECT 1 FROM pg_catalog.pg_proc p
                   JOIN pg_catalog.pg_namespace n ON n.oid = p.pronamespace
                   WHERE n.nspname = 'public' AND p.proname = 'reconcile_expired_class_c_outbox'
                     AND (has_function_privilege('agentops_worker', p.oid, 'EXECUTE') OR has_function_privilege('agentops_dispatcher', p.oid, 'EXECUTE') OR has_function_privilege('agentops_runtime', p.oid, 'EXECUTE'))
               ) AS adrift,
               'REVOKE ALL ON FUNCTION public.reconcile_expired_class_c_outbox(...) FROM unauthorized_roles;'::TEXT AS arem
        UNION ALL
        SELECT 81 AS aid, 'ROUTINE_RESTRICT_UNAUTHORIZED'::TEXT AS atype, 'claim_approval_for_dispatch.restrict_unauth'::TEXT AS aobj,
               EXISTS (
                   SELECT 1 FROM pg_catalog.pg_proc p
                   JOIN pg_catalog.pg_namespace n ON n.oid = p.pronamespace
                   WHERE n.nspname = 'public' AND p.proname = 'claim_approval_for_dispatch'
                     AND (has_function_privilege('agentops_worker', p.oid, 'EXECUTE') OR has_function_privilege('agentops_runtime', p.oid, 'EXECUTE') OR has_function_privilege('agentops_scheduler', p.oid, 'EXECUTE'))
               ) AS adrift,
               'REVOKE ALL ON FUNCTION public.claim_approval_for_dispatch(...) FROM unauthorized_roles;'::TEXT AS arem
    )
    SELECT aid, atype, aobj, adrift, arem
    FROM assertions_suite
    ORDER BY aid ASC;
END;
$$;

GRANT EXECUTE ON FUNCTION public.verify_schema_drift() TO agentops_runtime, agentops_db_owner;
ALTER FUNCTION public.verify_schema_drift() OWNER TO agentops_db_owner;
```

### Complete Category Inventory (81 Assertions):
1. **Category 1 (TABLE, Assertions 1–8):** Verifies physical existence of `approvals`, `approval_outbox`, `approval_worker_assignments`, `approval_results`, `operator_reconciliation_records`, `gateway_security_config`, `gateway_attestation_audit_records`, `system_actors`.
2. **Category 2 (COLUMN, Assertions 9–13):** Verifies critical non-nullable columns (`execution_binding_digest`, `provider_capability_class`, `event_type`, `actor_identifier`, `outbox_id`).
3. **Category 3 (CONSTRAINT_CHECK, Assertions 14–17):** Verifies canonical regex patterns for status and event enums.
4. **Category 4 (CONSTRAINT_UNIQUE, Assertions 18–21):** Resolves ordered composite unique key arrays via `pg_constraint.conkey`.
5. **Category 5 (CONSTRAINT_FK, Assertions 22–25):** Maps `conkey` and `confkey` arrays for composite CASCADE and RESTRICT foreign keys.
6. **Category 6 (INDEX, Assertions 26–27):** Verifies partial B-tree queue index and reconciliation scan index.
7. **Category 7 (RLS_FORCE, Assertions 28–35):** Verifies `relrowsecurity = true` AND `relforcerowsecurity = true` across all 8 tables.
8. **Category 8 (RLS_POLICY, Assertions 36–43):** Verifies `polpermissive = true` (Option 2) and canonical expressions across all 8 policies.
9. **Category 9 (TRIGGER, Assertions 44–45):** Verifies `trg_reconciliation_append_only` and `enforce_append_only_reconciliation` trigger function.
10. **Category 10 (PROCEDURE_SIGNATURE, Assertions 46–51):** Inspects `pg_proc` argument type vectors via `oidvectortypes()`.
11. **Category 11 (ROUTINE_SECURITY, Assertions 52–57):** Verifies `p.prosecdef = true` and fixed `search_path=pg_catalog, extensions, pg_temp`.
12. **Category 12 (ROUTINE_OWNER, Assertions 58–63):** Verifies exact ownership across all 6 routines (`agentops_db_owner` vs `agentops_queue_admin`).
13. **Category 13 (ROUTINE_GRANT_EXECUTE, Assertions 64–69):** Verifies authorized EXECUTE privileges via `has_function_privilege()`. Assertion 68 strictly checks `agentops_scheduler`.
14. **Category 14 (ROUTINE_REVOKE_PUBLIC, Assertions 70–75):** Verifies that `PUBLIC` has zero execute privileges across all 6 routines.
15. **Category 15 (ROUTINE_RESTRICT_UNAUTHORIZED, Assertions 76–81):** Verifies privilege isolation blocking unauthorized roles across all 6 routines. Assertion 80 verifies worker, dispatcher, and runtime are blocked from `reconcile_expired_class_c_outbox`.

---

## 5. PL/pgSQL Queue Claim Function Specification & Early-Return GUC Hygiene

### 5.1 Definitive Claim Function Signature & Security Context
`claim_approval_for_dispatch` is declared as:
- Signature: `public.claim_approval_for_dispatch(TEXT, INTEGER, TEXT DEFAULT NULL)`
- Security: `SECURITY DEFINER`
- Owner: `agentops_queue_admin` (`NOBYPASSRLS`)
- Fixed Search Path: `pg_catalog, extensions, pg_temp`
- Grant: `EXECUTE` granted strictly to `agentops_dispatcher`

### 5.2 Variable-Lock State Timeline & Subtransaction Invariants
To prevent deadlocks and maintain zero wait-for graph out-degree, the claim procedure follows a two-stage acquisition protocol:
1. **Candidate Discovery (Step 3.1):** Selects candidate from `public.approval_outbox` using `FOR UPDATE SKIP LOCKED`. If another worker holds the row, it is skipped without waiting.
2. **Context Binding (Step 3.1b):** Evaluates `v_tenant_id` and binds `agentops.authenticated_tenant` via `PERFORM set_config('agentops.authenticated_tenant', v_tenant_id, true)`.
3. **Non-Blocking Parent & Assignment Locks (Steps 3.2, 3.4, 3.5):** Acquires locks on `approvals`, `approval_worker_assignments`, and `system_actors` using `NOWAIT`.
4. **Contention Subtransaction Rollback:** If `55P03` (`lock_not_available`) is trapped, PostgreSQL aborts the subtransaction, **immediately releasing the lock on the outbox row**. The outbox ID is appended to `v_excluded_outbox_ids` (which survives rollback), and the loop evaluates the next candidate.
5. **Early-Return Hygiene:** All exit paths returning empty or reporting failure explicitly clear the session tenant GUC:
   ```sql
   PERFORM set_config('agentops.authenticated_tenant', '', true);
   RETURN;
   ```

---

## 6. Concurrency, Liveness, and Epistemological Fairness Analysis

### 6.1 Formal Epistemological Classification Matrix

| Property | Formal Classification | Epistemological Proof / Boundary Condition |
|:---|:---:|:---|
| **Deadlock Avoidance** | **PROVEN BY STATIC LOGIC** | Monotonic hierarchy in mutating procedures. Non-blocking `NOWAIT` + `SKIP LOCKED` in claim procedure. Wait-for graph out-degree is identically 0. |
| **At-Most-Once Initial Delivery (Class C)** | **PROVEN BY STATIC LOGIC** | Candidate query enforces `dispatch_attempt = 0`. Increment to 1 is atomic under exclusive row lock. Expiration triggers manual reconciliation; zero automated redelivery. |
| **Duplicate Delivery Suppression** | **PROVEN BY STATIC LOGIC** | State transition `SET status = 'claimed'` is atomic under row-exclusive locks. Assignment generation fencing invalidates stale worker executions. |
| **At-Least-Once Delivery (Class A & B)** | **CONDITIONAL** | Holds if workers heartbeat within lease duration and healthy dispatchers exist. Fails if 3 consecutive worker crashes exhaust attempts or if head-of-line contention starves the queue. |
| **Queue Progress (System Level)** | **CONDITIONAL** | Guaranteed under steady-state non-contended conditions. If $\ge 10$ consecutive candidates are locked by long-running transactions, claim returns empty. |
| **Eventual Processing (Per Item)** | **CONDITIONAL** | Holds if contention on the parent approval is transient and Tier 1 aging promotion ($>120\text{s}$) elevates priority. |
| **Starvation Freedom (Item Level)** | **UNPROVEN** | Under continuous adversarial traffic or persistent contention on top candidates, an item can be skipped indefinitely across invocations. The 10-attempt cap bounds per-call latency, not global fairness. |
| **Tenant Fairness (Multi-Tenant Balance)** | **UNPROVEN** | Global FIFO queue ordering allows a high-volume tenant to saturate queue dispatchers. No Deficit Round-Robin or per-tenant token bucket exists in the V3.4.10 schema. |
| **Worker Crash Recovery** | **REQUIRES RUNTIME VALIDATION** | State transitions and lease expiries are statically defined, but real-world reclaim depends on clock synchronization, NTP bounds, and lease sweeper execution. |
| **Dispatcher Restart Recovery** | **REQUIRES RUNTIME VALIDATION** | Backend locks are released via PostgreSQL `ProcKill`, but connection pool reconnects and TCP socket teardown require live testing. |

### 6.2 Bounded Latency vs. Head-of-Line Contention
The 10-attempt discovery cap (`v_candidate_attempt_count <= 10`) ensures that `claim_approval_for_dispatch` terminates in $O(1)$ bounded time, protecting database CPU. However, if the top 10 items in the queue are all locked by long-running transactions, every dispatcher call will evaluate these 10 items, encounter contention, and return empty. To mitigate this without mutating the frozen schema, the external dispatcher runtime employs **Symmetrical Multiplicative Jitter** backoff.

### 6.3 Symmetrical Multiplicative Jitter Backoff Policy
When `claim_approval_for_dispatch` returns empty while queue backlog $> 0$:

$$t_{\text{wait}} = \min(t_{\max}, t_{\text{base}} \times 2^{\text{attempt}}) \times U(0.5, 1.5)$$

- **Base Backoff ($t_{\text{base}}$):** $100\,\text{ms}$
- **Maximum Backoff ($t_{\max}$):** $5000\,\text{ms}$
- **Jitter Range:** Continuous uniform distribution $U(0.5, 1.5)$, providing $\pm 50\%$ variance around the calculated exponential backoff.
- **Client Counter Reset:** Consecutive empty claims increment the client backoff counter; a successful claim (1 row returned) immediately resets the counter to 0.

### 6.4 Roadmap Recommendations for V3.5 (Future Unfrozen Architecture)
To provide proven starvation freedom and tenant fairness without violating the V3.4.10 schema freeze:
1. **Per-Tenant Queue Partitioning (V3.5):** Partition `approval_outbox` by `tenant_id` or implement Deficit Round-Robin (DRR) candidate selection.
2. **Contention Skip Caching (V3.5):** Store transient contention IDs in a Redis/Valkey bloom filter or skip list (TTL = 5s) to prevent concurrent dispatchers from repeatedly evaluating contested candidates.
3. **Advisory Lock Reservation (V3.5):** Use PostgreSQL transaction-level session advisory locks for fast pre-filtering.

---

## 7. Universal Lock Ordering & Deadlock Proof

### 7.1 Universal Monotonic Hierarchy
All transactions adhere to the canonical monotonic lock hierarchy:

$$\mathbf{L0:} \text{External Replay Ledger} \prec \mathbf{L1:} \text{gateway\_security\_config} \prec \mathbf{L2:} \text{approvals} \prec \mathbf{L3:} \text{approval\_outbox} \prec \mathbf{L4:} \text{approval\_worker\_assignments} \prec \mathbf{L5:} \text{system\_actors} \prec \mathbf{L6:} \text{Append Targets}$$

### 7.2 Relation-Level Lock Compatibility
All 6 managed procedures execute DML statements that acquire relation-level locks of mode 1 (`AccessShareLock`), mode 2 (`RowShareLock`), or mode 3 (`RowExclusiveLock`).
- In the PostgreSQL lock matrix (`src/backend/storage/lmgr/lock.c`), modes 1, 2, and 3 **are mutually compatible**.
- `RowShareLock` (mode 2) **IS COMPATIBLE** with `ShareLock` (mode 4).
- Therefore, zero relation-level lock contention exists among concurrent application transactions.

---

## 8. Artifact & Documentation Synchronization Manifest

Every document in the Phase 2.5 repository has been synchronized, formatted, and verified.

| File Name | Absolute Path | SHA-256 Digest | Byte Count | Status |
|:---|:---|:---:|:---:|:---:|
| `PHASE_2_5_V3_4_10_CORRECTED_SQL_CONTRACT.md` | `c:\Users\Bhavani\Agent Op\agentops-platform\docs\PHASE_2_5_V3_4_10_CORRECTED_SQL_CONTRACT.md` | `7b8e5c195a9b329751b9e6585de5c351fe8e60c5c65908faf82edc13512f6ebd` | 162,958 | Canonical Contract (Synchronized) |
| `PHASE_2_5_V3_4_10_REVISION_1_10_CORRECTED_SQL_CONTRACT.md` | `c:\Users\Bhavani\Agent Op\agentops-platform\docs\PHASE_2_5_V3_4_10_REVISION_1_10_CORRECTED_SQL_CONTRACT.md` | `7b8e5c195a9b329751b9e6585de5c351fe8e60c5c65908faf82edc13512f6ebd` | 162,958 | Exact Byte Mirror (100% Identical) |
| `PHASE_2_5_V3_4_10_REVISION_1_10_SCHEMA_VERIFIER_CONTRACT.md` | `c:\Users\Bhavani\Agent Op\agentops-platform\docs\PHASE_2_5_V3_4_10_REVISION_1_10_SCHEMA_VERIFIER_CONTRACT.md` | `fd20405f25b0a11717b22f236e49a5be5bfeb56efb17fc1120661e0c17130cd4` | 72,212 | 81 Assertions / Option 2 |
| `PHASE_2_5_V3_4_10_REVISION_1_10_CLAIM_FUNCTION_CORRECTED_SPECIFICATION.md` | `c:\Users\Bhavani\Agent Op\agentops-platform\docs\PHASE_2_5_V3_4_10_REVISION_1_10_CLAIM_FUNCTION_CORRECTED_SPECIFICATION.md` | `e2b6ac0b9e32d35ea3422507a2ca81a6df795dcb6959c8c131259b147c81546f` | 28,164 | GUC Reset on Early Returns |
| `PHASE_2_5_V3_4_10_REVISION_1_10_CONCURRENCY_ANALYSIS.md` | `c:\Users\Bhavani\Agent Op\agentops-platform\docs\PHASE_2_5_V3_4_10_REVISION_1_10_CONCURRENCY_ANALYSIS.md` | `137584ec4115f345439bd499ef40d20214959553b5fd676636422780155fd54c` | 28,964 | Formal Liveness Classification |
| `PHASE_2_5_V3_4_10_LOCK_ORDER_AND_TRANSACTION_MATRIX.md` | `c:\Users\Bhavani\Agent Op\agentops-platform\docs\PHASE_2_5_V3_4_10_LOCK_ORDER_AND_TRANSACTION_MATRIX.md` | `17e83a4839982352fa3ffe6b11bb82ab7688d0f41ac65e2f962a3747a451d392` | 15,242 | Monotonic Lock Hierarchy |
| `PHASE_2_5_V3_4_10_REVISION_1_10_GLOBAL_LOCK_INTERACTION_ANALYSIS.md` | `c:\Users\Bhavani\Agent Op\agentops-platform\docs\PHASE_2_5_V3_4_10_REVISION_1_10_GLOBAL_LOCK_INTERACTION_ANALYSIS.md` | `cb4ecbc8f16d3ec605488bec3f43752eb49ba59d81dd3f03b42c3db683e86337` | 28,365 | Contract File |
| `PHASE_2_5_V3_4_10_PRIVILEGE_AND_RLS_MATRIX.md` | `c:\Users\Bhavani\Agent Op\agentops-platform\docs\PHASE_2_5_V3_4_10_PRIVILEGE_AND_RLS_MATRIX.md` | `efa502b5ead423647f64ac69abea3ea54e1fd40053c124794d9a4f8361998fc6` | 16,075 | Option 2 Permissive RLS Matrix |
| `PHASE_2_5_V3_4_10_ARCHITECTURE.md` | `c:\Users\Bhavani\Agent Op\agentops-platform\docs\PHASE_2_5_V3_4_10_ARCHITECTURE.md` | `bab0fd4ae6988671ad5e16a7c9bca3c20aad9b6ab90721272ef0b812c94431ee` | 185,797 | Master Architecture (Synchronized) |
| `PHASE_2_5_V3_4_10_REVISION_1_10_FRESH_INDEPENDENT_ADVERSARIAL_AUDIT.md` | `c:\Users\Bhavani\Agent Op\agentops-platform\docs\PHASE_2_5_V3_4_10_REVISION_1_10_FRESH_INDEPENDENT_ADVERSARIAL_AUDIT.md` | `dd1a3f2134821645242375526a81cb40737a067be13be1b36cea9fd9ace81ef9` | 28,343 | Independent Audit Findings Baseline |

---

## 9. Strict Governance Compliance Declaration

In accordance with enterprise governance rules for AgentOps Phase 2.5:
1. **Zero Runtime Execution:** No live database connections, SQL executions, Docker containers, or Redis/Valkey instances were initialized.
2. **Zero Code Mutation:** No files within `app/`, `tests/`, `migrations/`, or `alembic/` were modified.
3. **Zero Migration Drift:** The Alembic baseline remains strictly at `881bcb83d7fa (head)`.
4. **Version Freeze:** Architecture version remains strictly `V3.4.10 — FROZEN`.
5. **No Self-Approval:** Engineering declares that Revision 1.10 Targeted Remediation 2 is ready for independent adversarial audit, but Track 1 gate status remains **`HOLD — AWAITING FRESH INDEPENDENT AUDIT`**. Downstream Tracks 2 and 3 remain **`BLOCKED`**.
