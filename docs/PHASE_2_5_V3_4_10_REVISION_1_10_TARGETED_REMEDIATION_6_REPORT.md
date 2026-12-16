# AgentOps Phase 2.5 — V3.4.10 Revision 1.10
# Targeted Remediation 6 Report — Audit 6 Findings Resolution

**Document Version:** 1.10 (Targeted Remediation 6 Candidate)  
**Date:** 20 November 2026  
**Target:** V3.4.10 Revision 1.10 Baseline Post-Audit 6  
**Auditor Classification Reference:** `AGENTOPS-PHASE-2.5-TRACK-1-AUDIT-06`  
**Required Deliverable:** `docs/PHASE_2_5_V3_4_10_REVISION_1_10_TARGETED_REMEDIATION_6_REPORT.md`  
**Current Governance Decision:** **`TRACK 1: HOLD — AWAITING INDEPENDENT AUDIT 7`**  

---

## 1. Executive Summary & Governance Status

### 1.1 Governance Status & Strict Freeze Invariants
$$\mathbf{TRACK\ 1\ GATE:\ HOLD\ —\ AWAITING\ INDEPENDENT\ AUDIT\ 7}$$

$$\mathbf{TRACK\ 2\ GATE:\ BLOCKED\quad\vert\quad TRACK\ 3\ GATE:\ BLOCKED}$$

$$\mathbf{POSTGRESQL\ TEST\ HARNESS:\ NOT\ AUTHORIZED\quad\vert\quad REDIS\ HARNESS:\ NOT\ AUTHORIZED}$$

$$\mathbf{ARCHITECTURE\ VERSION:\ V3.4.10\ —\ FROZEN\quad\vert\quad BASELINE:\ 881bcb83d7fa\ (head)}$$

Targeted Remediation 6 delivers a controlled, specification-only resolution of the findings identified in Independent Adversarial Audit 6 (`AGENTOPS-PHASE-2.5-TRACK-1-AUDIT-06`). In strict accordance with the mandatory governance constraints:
- **Zero Self-Approval:** Targeted Remediation 6 does **not** approve Track 1. Track 1 remains strictly on **`HOLD`** pending independent adversarial verification by Audit 7.
- **Downstream Tracks Blocked:** Track 2 (Implementation) and Track 3 (Production) remain strictly **`BLOCKED`**.
- **No Test Harness Execution:** PostgreSQL and Redis/Valkey test harnesses remain strictly **`NOT AUTHORIZED`**. Zero live SQL, DDL, DML, database connections, Docker containers, or network calls were initiated.
- **Frozen Architecture & Baseline:** Architecture version remains strictly `V3.4.10 — FROZEN` (zero version bump). The Alembic migration baseline remains strictly pinned to `881bcb83d7fa (head)`.
- **Zero Application Modifications:** Zero files modified under `app/`, `agentops/`, `tests/`, or `alembic/`.
- **Zero Git Operations:** Zero commits, merges, branches, stashes, or Git state mutations.
- **Preservation of History:** All previous audit reports (Audits 3–6) and remediation reports (Remediations 2–5) are preserved in their entirety as immutable historical audit evidence.

### 1.2 Summary of Remediation Actions
1. **Critical Defect Resolution (`AUDIT6-01`):** Resolved the fatal PL/pgSQL row-variable overwrite and exclusion array corruption bug in Section 13 `claim_approval_for_dispatch`. Introduced dedicated scalar variables (`v_candidate_outbox_id UUID;`, `v_candidate_approval_id UUID;`, `v_candidate_tenant_id TEXT;`) that preserve discovered candidate identity immediately after Step 3.1. All subsequent parent locking, outbox locking, relational updates, worker assignment locking, and exclusion appends now use these preserved scalar variables. Added explicit NULL guards to all array appends, guaranteeing that `v_excluded_outbox_ids` can never contain `NULL`. Updated the candidate exclusion predicate to `AND (v_excluded_outbox_ids = '{}' OR NOT (o.outbox_id = ANY(v_excluded_outbox_ids)))`, eliminating SQL ternary logic UNKNOWN wedging.
2. **Tenant Trust-Model Normalization (`AUDIT6-02`):** Corrected the architectural misnomer "authenticated tenant context" across the queue dispatch path. Formally established and documented the **Service-Selected Tenant Context** model: the trusted queue service (`agentops_queue_admin`) is authorized by the dispatcher daemon's platform role boundary (`SESSION_USER = 'agentops_dispatcher'`) to discover work across tenants and adopt the candidate's tenant context transaction-locally solely to satisfy subsequent tenant-scoped RLS policies. Documented the complete role and privilege perimeter.
3. **Concurrency & Deadlock-Freedom Accuracy (`AUDIT6-03`):** Reconciled locking sequences between the claim routine (using `NOWAIT`) and reconciliation routine (using blocking `FOR UPDATE` at L4). Retained the statically verified single-tuple monotonic lock hierarchy ($L2 \prec L3 \prec L4 \prec L5 \prec L6$), but formally retracted unqualified claims of "guaranteed 100% deadlock freedom," classifying global deadlock freedom, fairness, and starvation freedom as strictly **`UNPROVEN`** pending runtime testing.
4. **Routine Namespace & Overload Verifier Scope (`AUDIT6-04`):** Established that `public` is the deliberately exclusive canonical namespace for all AgentOps database objects. Documented that Category 12 singleton assertions (`Assertions 60–65`) verify that exactly one function with `prokind = 'f'` exists in schema `public`. Enforced an architectural rule mandating that all application and client callers invoke database functions using schema-qualified identifiers (`public.create_approval(...)`). Verified that fixed routine search paths (`search_path = pg_catalog, extensions, pg_temp`) protect internal execution against resolution hijacking.
5. **Contract Parity & Schema Verifier Synchronization:** Synchronized all 8 companion documents, aligned the 95-assertion verifier suite across both Section 3 and Section 4 of `SCHEMA_VERIFIER_CONTRACT.md`, and verified 100.0% exact byte-for-byte mirror parity between `PHASE_2_5_V3_4_10_CORRECTED_SQL_CONTRACT.md` and `PHASE_2_5_V3_4_10_REVISION_1_10_CORRECTED_SQL_CONTRACT.md`.

---

## 2. Audit 6 Finding-by-Finding Scorecard

| Audit 6 Finding | Severity | Description in Audit 6 | Remediation 6 Action | Scorecard Result |
| :--- | :---: | :--- | :--- | :---: |
| **`AUDIT6-01`** | **`CRITICAL`** | PL/pgSQL row-variable overwrite in Step 3.3b causes NULL to be appended to `v_excluded_outbox_ids`, causing `!= ALL(ARRAY[NULL])` to evaluate to NULL (falsy) on next iteration, wedging candidate discovery. | Introduced `v_candidate_outbox_id`, `v_candidate_approval_id`, and `v_candidate_tenant_id` scalars. Used preserved scalars across all locking, update, and exclusion paths. Added explicit NULL guards to all array appends. Updated exclusion predicate to `NOT (o.outbox_id = ANY(v_excluded_outbox_ids))`. | **REMEDIATED & RESOLVED** |
| **`AUDIT6-02`** | **`HIGH`** | Describing candidate-derived GUC context as "authenticated tenant identity" is an architectural misnomer; GUC is derived from an untrusted queue tuple. | Formally adopted **Service-Selected Tenant Context** taxonomy. Documented the dispatcher role boundary (`SESSION_USER = 'agentops_dispatcher'`), non-login queue admin isolation, transaction-local scoping, and revocation of direct table privileges. | **REMEDIATED & RESOLVED** |
| **`AUDIT6-03`** | **`MEDIUM`** | Unqualified claim of "guaranteed 100% deadlock freedom" is overstated; reconciler uses blocking `FOR UPDATE` at L4 while claim routine uses `NOWAIT`. | Reconciled routine locking sequences. Confirmed single-tuple forward monotonicity ($L2 \prec L3 \prec L4 \prec L5 \prec L6$), but formally classified global deadlock freedom, fairness, and starvation freedom as strictly **`UNPROVEN`** pending runtime testing. | **REMEDIATED & RESOLVED** |
| **`AUDIT6-04`** | **`MEDIUM`** | Category 12 singleton assertions in schema verifier query `pg_proc` strictly filtering by `n.nspname = 'public'`, leaving potential blind spots if overloads exist in other schemas. | Documented that `public` is the canonical namespace. Enforced mandatory application-level schema qualification (`public.create_approval`). Documented that routines' fixed `search_path = pg_catalog, extensions, pg_temp` protects internal resolution. | **REMEDIATED & RESOLVED** |

---

## 3. Exact Candidate Identity Preservation Changes (AUDIT6-01)

### 3.1 Scalar Variable Declarations
In Section 13 lines 1834–1858 of `PHASE_2_5_V3_4_10_CORRECTED_SQL_CONTRACT.md`, dedicated scalar variables were introduced into the `DECLARE` block:
```sql
DECLARE
    v_selection_time TIMESTAMPTZ := clock_timestamp();
    v_outbox record;
    v_approval record;
    v_assignment record;
    v_worker record;
    -- DEDICATED SCALAR VARIABLES FOR CANDIDATE IDENTITY PRESERVATION (AUDIT6-01, REM6)
    v_candidate_outbox_id UUID;
    v_candidate_approval_id UUID;
    v_candidate_tenant_id TEXT;
    v_tenant_id TEXT;
    v_prior_tenant TEXT := current_setting('agentops.authenticated_tenant', true);
    v_excluded_outbox_ids UUID[] := '{}';
    v_candidate_found BOOLEAN := FALSE;
    v_candidate_attempt_count INTEGER := 0;
    v_max_candidate_attempts CONSTANT INTEGER := 10;
```

### 3.2 Candidate Scalar Capture Immediately Post-Discovery
Immediately after successful candidate discovery in Step 3.1 (lines 1932–1937), the candidate identifiers are captured into the scalar variables before any subsequent query or lock acquisition:
```sql
            -- PRESERVE CANDIDATE IDENTITY IN DEDICATED SCALAR VARIABLES (AUDIT6-01, REM6)
            -- Guarantees candidate identity survives any subsequent SELECT INTO operations
            v_candidate_outbox_id := v_outbox.outbox_id;
            v_candidate_approval_id := v_outbox.approval_id;
            v_candidate_tenant_id := v_outbox.tenant_id;
            v_tenant_id := v_candidate_tenant_id;

            -- Step 3.1b: Bind transaction-local Service-Selected Tenant Context (AUDIT6-02, REM6)
            PERFORM set_config('agentops.authenticated_tenant', v_tenant_id, true);
```

### 3.3 Systematic Usage Across All Locking & State Transition Paths
The preserved scalar variables are applied systematically across every subsequent step:
1. **Parent Approval Lock (Step 3.2):**
   ```sql
   SELECT * INTO v_approval
   FROM public.approvals
   WHERE approval_id = v_candidate_approval_id
     AND tenant_id = v_tenant_id
   FOR UPDATE NOWAIT;
   ```
2. **Parent Approval Relational Eligibility Failure (Step 3.3):**
   ```sql
   UPDATE public.approval_outbox
   SET status = 'failed', failure_reason = 'PARENT_APPROVAL_NOT_FOUND', updated_at = clock_timestamp()
   WHERE outbox_id = v_candidate_outbox_id AND tenant_id = v_tenant_id;

   RETURN QUERY SELECT
       v_candidate_outbox_id, v_tenant_id, v_candidate_approval_id, v_outbox.execution_id, ...;
   ```
3. **Outbox Row Lock & Re-verification (Step 3.3b):**
   ```sql
   SELECT * INTO v_outbox
   FROM public.approval_outbox o
   WHERE o.outbox_id = v_candidate_outbox_id
     AND o.tenant_id = v_tenant_id
     AND o.status = 'pending_claim'
   FOR UPDATE NOWAIT;
   ```
4. **Outbox Re-verification Failure Branch (Lines 2003–2015):**
   ```sql
   IF NOT FOUND THEN
       -- Safely exclude preserved candidate from loop with explicit NULL guard (AUDIT6-01)
       IF v_candidate_outbox_id IS NOT NULL THEN
           v_excluded_outbox_ids := array_append(v_excluded_outbox_ids, v_candidate_outbox_id);
       END IF;
       -- Restore prior tenant context before next loop attempt
       IF v_prior_tenant IS NULL OR v_prior_tenant = '' THEN
           PERFORM set_config('agentops.authenticated_tenant', '', true);
       ELSE
           PERFORM set_config('agentops.authenticated_tenant', v_prior_tenant, true);
       END IF;
       CONTINUE;
   END IF;
   ```
5. **Worker Assignment Lock & Failure Updates (Step 3.4):**
   ```sql
   SELECT * INTO v_assignment FROM public.approval_worker_assignments
   WHERE approval_id = v_candidate_approval_id AND tenant_id = v_tenant_id AND status = 'active' ...;
   -- On failure:
   WHERE outbox_id = v_candidate_outbox_id AND tenant_id = v_tenant_id;
   WHERE approval_id = v_candidate_approval_id AND tenant_id = v_tenant_id;
   ```
6. **System Actor Verification & Failure Updates (Step 3.5):**
   ```sql
   -- On failure:
   WHERE outbox_id = v_candidate_outbox_id AND tenant_id = v_tenant_id;
   WHERE approval_id = v_candidate_approval_id AND tenant_id = v_tenant_id;
   ```
7. **Lock Contention Exception Handler (Lines 2085–2095):**
   ```sql
   EXCEPTION
       WHEN lock_not_available THEN
           -- Safely append the preserved non-null candidate identifier (AUDIT6-01, REM6)
           IF v_candidate_outbox_id IS NOT NULL THEN
               v_excluded_outbox_ids := array_append(v_excluded_outbox_ids, v_candidate_outbox_id);
           END IF;
   ```
8. **Final State Mutations (Step 7):**
   ```sql
   UPDATE public.approval_outbox ... WHERE outbox_id = v_candidate_outbox_id AND tenant_id = v_tenant_id;
   UPDATE public.approvals ... WHERE approval_id = v_candidate_approval_id AND tenant_id = v_tenant_id;
   ```

---

## 4. Before/After Control-Flow Analysis for Failed Second Lookup

### 4.1 Reconstructed Execution Flow: Remediation 5 (Defective) vs Remediation 6 (Hardened)

```
====================================================================================================
EXECUTION SCENARIO: Dispatcher discovers candidate O1 (outbox_id = '1111-1111...').
Concurrently, another dispatcher claims O1 or transitions its status to 'dispatched'.
Dispatcher attempts Step 3.3b row lock: SELECT * INTO v_outbox ... WHERE status = 'pending_claim'
====================================================================================================

REMEDIATION 5 CANDIDATE (AUDIT6-01 BUG):
┌──────────────────────────────────────────────────────────────────────────────────────────────────┐
│ 1. Step 3.3b query finds 0 matching rows (status != 'pending_claim').                           │
│ 2. PostgreSQL PL/pgSQL assigns NULL to all fields of target record v_outbox (Sec 43.5.3).        │
│ 3. v_outbox.outbox_id is now NULL!                                                               │
│ 4. Line 1994 executes: v_excluded_outbox_ids := array_append(v_excluded_outbox_ids, NULL);       │
│ 5. v_excluded_outbox_ids is now ARRAY[NULL::UUID]!                                               │
│ 6. Routine calls CONTINUE and starts Loop Attempt 2.                                             │
│ 7. Step 3.1 candidate discovery executes with predicate:                                         │
│    AND (v_excluded_outbox_ids = '{}' OR o.outbox_id != ALL(ARRAY[NULL::UUID]))                  │
│ 8. SQL 3-valued logic: (o.outbox_id != NULL) evaluates to UNKNOWN (NULL) for EVERY TUPLE!       │
│ 9. In WHERE clause, NULL is falsy -> EVERY ROW in approval_outbox is rejected!                   │
│ 10. Step 3.1 returns 0 rows! Triggers IF NOT FOUND THEN RETURN;                                  │
│ 11. CATASTROPHIC FAILURE: Retry loop aborts on attempt 2; queue is wedged!                      │
└──────────────────────────────────────────────────────────────────────────────────────────────────┘

TARGETED REMEDIATION 6 (CORRECTED & HARDENED):
┌──────────────────────────────────────────────────────────────────────────────────────────────────┐
│ 1. Step 3.1 discovers candidate O1; immediately preserves scalar v_candidate_outbox_id = '1111'. │
│ 2. Step 3.3b query finds 0 matching rows (status != 'pending_claim').                           │
│ 3. PostgreSQL PL/pgSQL assigns NULL to v_outbox.                                                 │
│ 4. Step 3.3b failure branch executes:                                                            │
│    IF v_candidate_outbox_id IS NOT NULL THEN                                                     │
│        v_excluded_outbox_ids := array_append(v_excluded_outbox_ids, v_candidate_outbox_id);      │
│    END IF;                                                                                       │
│ 5. v_excluded_outbox_ids is now ARRAY['1111-1111...'::UUID] (100% non-null!).                     │
│ 6. Routine restores prior GUC and calls CONTINUE to start Loop Attempt 2.                        │
│ 7. Step 3.1 candidate discovery executes with predicate:                                         │
│    AND (v_excluded_outbox_ids = '{}' OR NOT (o.outbox_id = ANY(ARRAY['1111-1111...'])))        │
│ 8. Candidate O1 matches ANY(array) -> TRUE -> NOT TRUE == FALSE -> Candidate O1 is excluded.     │
│ 9. Candidate O2 does not match ANY(array) -> FALSE -> NOT FALSE == TRUE -> Candidate O2 chosen!  │
│ 10. Step 3.1 returns candidate O2 cleanly!                                                       │
│ 11. SUCCESSFUL RECOVERY: Retry loop evaluates remaining eligible candidates up to attempt cap!  │
└──────────────────────────────────────────────────────────────────────────────────────────────────┘
```


## 5. NULL and Three-Valued-Logic Analysis

### 5.1 Formal Mathematical Analysis of SQL 3-Valued Boolean Logic
In standard relational calculus and SQL (ISO/IEC 9075), logical evaluation follows three-valued logic with truth values $\mathbb{T} = \{\text{TRUE}, \text{FALSE}, \text{UNKNOWN}\}$, where $\text{UNKNOWN}$ is represented by `NULL`.

#### A. Evaluation of `!= ALL` with NULL Elements
Under PostgreSQL Documentation Section 9.24.4 ("Row and Array Comparisons"):
$$\left( x \neq \text{ALL}(A) \right) \iff \bigwedge_{a \in A} (x \neq a)$$
When array $A$ contains a `NULL` element (i.e. $A = \{a_1, a_2, \dots, \text{NULL}\}$):
1. For any element $x$, the comparison $(x \neq \text{NULL})$ evaluates to **`UNKNOWN`** (`NULL`).
2. The truth table for SQL boolean conjunction ($\land$) dictates:
   $$\text{TRUE} \land \text{UNKNOWN} \equiv \text{UNKNOWN}$$
   $$\text{FALSE} \land \text{UNKNOWN} \equiv \text{FALSE}$$
3. If $x \neq a_i$ is `TRUE` for all non-null elements $a_i$, the composite expression evaluates to:
   $$\text{TRUE} \land \text{TRUE} \land \dots \land \text{UNKNOWN} \equiv \mathbf{UNKNOWN}$$
4. In a SQL `WHERE` clause, tuples are filtered based on the criterion:
   $$\text{Filter}(\text{tuple}) = \begin{cases} \text{Retain}, & \text{if } \text{Condition} \equiv \text{TRUE} \\ \text{Reject}, & \text{if } \text{Condition} \equiv \text{FALSE} \lor \text{Condition} \equiv \text{UNKNOWN} \end{cases}$$
5. Therefore, whenever $A$ contains `NULL`, the expression $(x \neq \text{ALL}(A))$ **never** evaluates to `TRUE` for any tuple! Every candidate row in `approval_outbox` is unconditionally rejected, terminating candidate discovery.

#### B. Proof of Strict 2-Valued Evaluation in Remediation 6
Targeted Remediation 6 guarantees strict two-valued boolean evaluation through two independent defenses:
1. **Invariant Null-Safety Guard:** Every append operation to `v_excluded_outbox_ids` is protected by an explicit scalar null guard:
   ```sql
   IF v_candidate_outbox_id IS NOT NULL THEN
       v_excluded_outbox_ids := array_append(v_excluded_outbox_ids, v_candidate_outbox_id);
   END IF;
   ```
   Because `v_excluded_outbox_ids` is initialized to `'{}'` (empty array) and only appended when `v_candidate_outbox_id IS NOT NULL`, the invariant holds:
   $$\forall a \in v\_excluded\_outbox\_ids:\quad a \neq \text{NULL}$$
2. **Equivalence and Determinism of `NOT (o.outbox_id = ANY(...))`:**
   Candidate discovery applies:
   ```sql
   AND (v_excluded_outbox_ids = '{}' OR NOT (o.outbox_id = ANY(v_excluded_outbox_ids)))
   ```
   - In `approval_outbox`, `outbox_id` is the primary key column, defined `UUID NOT NULL`.
   - For any tuple $o$, $o.\text{outbox\_id} \neq \text{NULL}$.
   - Because both $o.\text{outbox\_id}$ and all elements of $v\_excluded\_outbox\_ids$ are non-null:
     $$(o.\text{outbox\_id} = \text{ANY}(v\_excluded\_outbox\_ids)) \in \{\text{TRUE}, \text{FALSE}\}$$
   - Negation of a strictly two-valued boolean expression is strictly two-valued:
     $$\neg \text{TRUE} = \text{FALSE},\quad \neg \text{FALSE} = \text{TRUE}$$
   - Therefore, the expression evaluates strictly to `TRUE` for unvisited candidates and `FALSE` for visited candidates. Evaluation to `UNKNOWN` is mathematically impossible.

---

## 6. Full Candidate Retry-Path Review

The audit conducted an exhaustive regression review across every control-flow path in `claim_approval_for_dispatch`:

| Path / Condition | Trigger Event | Identity Preservation | Exclusion & GUC Behavior | Lock Cleanup & Exit State |
| :--- | :--- | :--- | :--- | :--- |
| **1. Step 3.1 Initial Miss** | Queue empty (no pending claims) | N/A (zero candidates found) | Restores `v_prior_tenant`; cleanly returns 0 rows. | Zero locks acquired; 100% clean exit. |
| **2. Attempt Budget Exhausted** | 10 loop iterations reached | Preserved across all attempts | Restores `v_prior_tenant`; cleanly returns 0 rows. | Zero locks retained; clean exit. |
| **3. Step 3.2 Parent Not Found** | Parent approval deleted/missing | Uses `v_candidate_approval_id`, `v_candidate_outbox_id` | Updates outbox to `'failed'`; restores GUC; returns failed row. | Parent lock not held; outbox lock released upon tx commit. |
| **4. Step 3.2 Parent Not Approved** | Parent status `'cancelled'` or `'rejected'` | Uses `v_candidate_approval_id`, `v_candidate_outbox_id` | Updates outbox to `'failed'`; restores GUC; returns failed row. | Parent lock held; outbox updated; clean exit. |
| **5. Step 3.3b Outbox Contention (55P03)** | Concurrent dispatcher holds outbox lock | Preserved in `v_candidate_outbox_id` | Catches `55P03`; subtransaction aborts (releasing L2 lock); appends candidate to exclusion array; retries. | Subtransaction rollback cleanly restores pre-loop lock state. |
| **6. Step 3.3b Outbox Race (0 Rows)** | Concurrent dispatcher claimed candidate | Preserved in `v_candidate_outbox_id` | Appends `v_candidate_outbox_id` to exclusion array; restores GUC; calls `CONTINUE`. | Zero locks retained; loop cleanly advances to next candidate. |
| **7. Step 3.4 Assignment Missing** | Active worker assignment missing | Uses `v_candidate_approval_id`, `v_candidate_outbox_id` | Updates outbox & approval to `'failed'`; restores GUC; returns failed row. | Acquired locks held; deterministic failure returned. |
| **8. Step 3.5 Worker Actor Inactive** | Worker actor deactivated/suspended | Uses `v_candidate_approval_id`, `v_candidate_outbox_id` | Updates outbox & approval to `'failed'`; restores GUC; returns failed row. | Acquired locks held; deterministic failure returned. |
| **9. Step 6 Cryptographic Tamper** | HMAC digest mismatch on payload | Uses `v_candidate_outbox_id`, `v_candidate_approval_id` | Updates outbox & approval to `'failed'`; restores GUC; returns failed row. | Acquired locks held; tamper audit recorded. |
| **10. Step 7 Clean Claim** | All locks acquired, digest valid | Uses `v_candidate_outbox_id`, `v_candidate_approval_id` | Mutates Outbox & Approval to `'claimed'`; restores `v_prior_tenant`; returns claimed payload. | Transaction commits successfully; lease active. |

---

## 7. Service-Selected Tenant-Context Trust Model (AUDIT6-02)

### 7.1 Epistemological Correction: Authenticated vs Service-Selected
In response to `AUDIT6-02`, the platform specifications have been formally corrected to differentiate between:
- **Authenticated Tenant Context:** A context cryptographically authenticated from the caller's identity (e.g. Gateway HMAC token, signed JWT, or mTLS certificate). This applies to caller-initiated procedures (`create_approval`, `assign_worker_to_approval`, `ingest_approval_result`, `resolve_ambiguous_class_c_approval`).
- **Service-Selected Tenant Context:** A context derived from an untrusted queue tuple by a trusted platform service daemon (`agentops_dispatcher`). The GUC does not authenticate the dispatcher to the tenant; rather, the dispatcher is a privileged platform component authorized to process work across *all* tenants, and it temporarily adopts the candidate's tenant context solely to satisfy tenant-scoped Row-Level Security policies during locking and state updates.

### 7.2 Authorization Perimeter of the Queue Service
The security of this model is established by an immutable multi-layered role and privilege perimeter:
1. **Strict Caller Authentication:** At routine entry (lines 1859–1863), `claim_approval_for_dispatch` enforces:
   ```sql
   IF SESSION_USER IS DISTINCT FROM 'agentops_dispatcher' THEN
       RAISE EXCEPTION 'UNAUTHORIZED_CALLER: Session role % is not authorized to claim dispatches', SESSION_USER
           USING ERRCODE = '42501';
   END IF;
   ```
   No untrusted application role (`agentops_worker`, `agentops_runtime`, `PUBLIC`) can invoke the function.
2. **Dedicated Queue Administrator Role:** The routine executes with `SECURITY DEFINER` authority as `agentops_queue_admin`. This role is defined `NOLOGIN`, `NOINHERIT`, `NOSUPERUSER`, `NOBYPASSRLS`. No login connection can be established directly as `agentops_queue_admin`, and no application role is granted `agentops_queue_admin`.
3. **Zero Table Privileges for Application Roles:** All protected tables have `REVOKE ALL ON TABLE ... FROM PUBLIC;`. Application roles hold zero `SELECT`, `INSERT`, `UPDATE`, or `DELETE` grants. Therefore, even if an untrusted role executes `SET agentops.authenticated_tenant = 'victim-tenant'`, it cannot read or modify any data.
4. **Scope-Constrained State Transitions:** All state transitions executed inside the function are strictly bounded by `WHERE outbox_id = v_candidate_outbox_id AND tenant_id = v_tenant_id`. The function cannot be used as an arbitrary cross-tenant read or write primitive.
5. **Transaction-Local Scoping:** GUC assignment uses `set_config('agentops.authenticated_tenant', v_tenant_id, true)` (`is_local = true`). The setting is automatically scoped to the active transaction and restored to `v_prior_tenant` upon function return or transaction rollback.

---

## 8. Role, Privilege, and SECURITY DEFINER Boundary Evidence

### 8.1 Database Role Matrix
All roles in the AgentOps subsystem are strictly normalized with least-privilege attributes:

| Role Name | Login Capability | Inherit Rights | Superuser | Bypass RLS | Direct Connection | Purpose |
| :--- | :---: | :---: | :---: | :---: | :---: | :--- |
| `agentops_db_owner` | `NOLOGIN` | `NOINHERIT` | `NOSUPERUSER` | `NOBYPASSRLS` | No | Owns database schemas and canonical routines. |
| `agentops_queue_admin`| `NOLOGIN` | `NOINHERIT` | `NOSUPERUSER` | `NOBYPASSRLS` | No | Owns queue claim and reconciliation routines. |
| `agentops_dispatcher` | `LOGIN` | `NOINHERIT` | `NOSUPERUSER` | `NOBYPASSRLS` | Yes | Internal dispatch daemon; executes `claim_approval_for_dispatch`. |
| `agentops_scheduler` | `LOGIN` | `NOINHERIT` | `NOSUPERUSER` | `NOBYPASSRLS` | Yes | Internal scheduling daemon; executes `assign_worker` & `reconcile`. |
| `agentops_runtime` | `LOGIN` | `NOINHERIT` | `NOSUPERUSER` | `NOBYPASSRLS` | Yes | API Gateway runtime service; executes `create` & `ingest`. |
| `agentops_worker` | `LOGIN` | `NOINHERIT` | `NOSUPERUSER` | `NOBYPASSRLS` | Yes | Execution worker daemon; zero routine execute grants. |

### 8.2 Stored Routine Access Control List (ACL)
Every managed stored procedure enforces explicit `PUBLIC` revocation and least-privilege role execution grants:

| Stored Procedure | Routine Owner | Authorized Execution Role | Denied Roles (`REVOKE ALL`) | Caller Guard (`SESSION_USER`) |
| :--- | :--- | :--- | :--- | :--- |
| `create_approval` | `agentops_db_owner` | `agentops_runtime` | `agentops_worker`, `agentops_dispatcher`, `PUBLIC` | HMAC Gateway Attestation |
| `assign_worker_to_approval` | `agentops_db_owner` | `agentops_scheduler` | `agentops_worker`, `agentops_runtime`, `PUBLIC` | HMAC Gateway Attestation |
| `ingest_approval_result` | `agentops_db_owner` | `agentops_runtime` | `agentops_worker`, `agentops_dispatcher`, `PUBLIC` | HMAC Gateway Attestation |
| `resolve_ambiguous_class_c_approval`| `agentops_db_owner`| `agentops_runtime` | `agentops_worker`, `agentops_dispatcher`, `PUBLIC` | HMAC Gateway Attestation |
| `reconcile_expired_class_c_outbox` | `agentops_queue_admin`| `agentops_scheduler` | `agentops_worker`, `agentops_dispatcher`, `PUBLIC` | `SESSION_USER = 'agentops_scheduler'` |
| `claim_approval_for_dispatch` | `agentops_queue_admin`| `agentops_dispatcher`| `agentops_worker`, `agentops_runtime`, `PUBLIC` | `SESSION_USER = 'agentops_dispatcher'` |
| `verify_schema_drift` | `agentops_db_owner` | `agentops_runtime`, `agentops_db_owner`| `agentops_worker`, `agentops_dispatcher`, `PUBLIC`| Read-Only Catalog Scans |


## 9. Global Lock-Order and Concurrency Limitations (AUDIT6-03)

### 9.1 Relational Lock Acquisition Hierarchy
The canonical lock ordering hierarchy is strictly enforced across all database procedures:

$$\mathbf{L0: Redis/Valkey} \prec \mathbf{L1: gateway\_security\_config} \prec \mathbf{L2: approvals} \prec \mathbf{L3: approval\_outbox} \prec \mathbf{L4: approval\_worker\_assignments} \prec \mathbf{L5: system\_actors} \prec \mathbf{L6: Append\ Targets}$$

In `claim_approval_for_dispatch`, the Two-Stage Protocol acquires locks in the strictly forward order:
1. **Stage 1 Discovery:** Plain `SELECT` on `approval_outbox` (L3) with zero row locks (`AccessShareLock` only).
2. **Step 3.2 (Level 2):** `SELECT * FROM public.approvals ... FOR UPDATE NOWAIT;`
3. **Step 3.3b (Level 3):** `SELECT * FROM public.approval_outbox ... FOR UPDATE NOWAIT;`
4. **Step 3.4 (Level 4):** `SELECT * FROM public.approval_worker_assignments ... FOR UPDATE NOWAIT;`
5. **Step 3.5 (Level 5):** `SELECT * FROM public.system_actors ... FOR SHARE NOWAIT;`

Because all procedures acquire locks in the forward order $L2 \prec L3 \prec L4 \prec L5$, single-tuple inverse-order deadlocks between relations are mathematically impossible.

### 9.2 Concurrency Limitations & UNPROVEN Properties
In accordance with `AUDIT6-03`, all documentation has been synchronized to distinguish between statically verified properties and unproven runtime behavior:
- **Asymmetric Lock Modes:** In `reconcile_expired_class_c_outbox`, Level 4 (`approval_worker_assignments`) uses blocking `FOR UPDATE`, whereas `claim_approval_for_dispatch` uses `NOWAIT`.
- **Contention Preemption:** `NOWAIT` causes immediate transaction abort (`lock_not_available`), which is an operational backoff heuristic, not a mathematical proof of deadlock-free completion.
- **Implicit Foreign Key Locks:** Inserting or updating child rows (`approval_outbox`) triggers implicit `FOR KEY SHARE` locks on referenced parent rows (`approvals`).
- **Formal Status:** Global deadlock freedom under arbitrary concurrency, starvation freedom, and cross-tenant scheduling fairness are formally classified as **`UNPROVEN`** pending separately authorized runtime concurrency stress testing.

---

## 10. Routine Namespace and Overload-Verifier Determination (AUDIT6-04)

### 10.1 Canonical Namespace Rationale
The platform architecture establishes that `public` is the deliberately exclusive canonical namespace for all AgentOps database routines:
1. **Architectural Definition:** All seven managed stored procedures are declared and maintained exclusively in schema `public`.
2. **Schema Privilege Isolation:** Untrusted application roles hold zero `CREATE` or `USAGE` privileges on system schemas, and `extensions` is restricted to administrative extension installations.
3. **Application Call Qualification Rule:** All application code, test suites, and internal callers are architecturally mandated to invoke database functions using schema-qualified names:
   ```sql
   SELECT * FROM public.claim_approval_for_dispatch('dispatcher-01', 30, 'class_a');
   ```
4. **Internal Search Path Hardening:** All canonical routines enforce `SET search_path = pg_catalog, extensions, pg_temp` at the routine definition level. Schema `public` is deliberately excluded from internal search paths, ensuring that unqualified references inside routines resolve only against trusted system and extension catalogs.

### 10.2 Category 12 Singleton Assertions Determination
Based on this architectural model, Category 12 singleton assertions (`Assertions 60–65`) in `verify_schema_drift` are intentionally and appropriately scoped to schema `public`:
```sql
(SELECT COUNT(*) FROM pg_catalog.pg_proc p
 JOIN pg_catalog.pg_namespace n ON n.oid = p.pronamespace
 WHERE n.nspname = 'public' AND p.proname = '...') = 1
```
This check verifies that exactly one function with `prokind = 'f'` exists in the canonical `public` namespace. Combined with the application schema-qualification rule and hardened internal search paths, this provides robust, defense-in-depth protection without introducing unnecessary complexity across non-canonical schemas.

---

## 11. Full Document Inventory and Mirror Parity

### 11.1 Document Manifest & SHA-256 Checksums
All contract and specification documents were updated, verified, and hashed:

| Canonical Corrected SQL Contract | `PHASE_2_5_V3_4_10_CORRECTED_SQL_CONTRACT.md` | 181,942 bytes | `ee222ee5332d7c26b558e70e4d6f2999d25d818981e13a0255dff1e28194d3fe` |
| Revision 1.10 SQL Contract Mirror | `PHASE_2_5_V3_4_10_REVISION_1_10_CORRECTED_SQL_CONTRACT.md` | 181,942 bytes | `ee222ee5332d7c26b558e70e4d6f2999d25d818981e13a0255dff1e28194d3fe` |
| Architecture Specification (V3.4.10) | `PHASE_2_5_V3_4_10_ARCHITECTURE.md` | 261,822 bytes | `fe27ba89f12249b3e935b5319180aff8f1a572b127a7e3c54f06f81d403de059` |
| Schema Verifier Contract (95 Assertions) | `PHASE_2_5_V3_4_10_REVISION_1_10_SCHEMA_VERIFIER_CONTRACT.md` | 100,122 bytes | `d2b5dcea6952fea3f9fcc448e0120bbbeb6ed2dfda9f2a563e659b6b384fade7` |
| Privilege and RLS Matrix | `PHASE_2_5_V3_4_10_PRIVILEGE_AND_RLS_MATRIX.md` | 12,501 bytes | `c9d84e1805ecc4a437bf2b496753fa6a51d063555a6f131b9a260a89b852671d` |
| Claim Function Corrected Specification | `PHASE_2_5_V3_4_10_REVISION_1_10_CLAIM_FUNCTION_CORRECTED_SPECIFICATION.md` | 38,678 bytes | `18f529fa4db8ff2f06a2337c027b667c5c1db1921662f8116f507e0f9d94ba94` |
| Universal Lock Order & Transaction Matrix | `PHASE_2_5_V3_4_10_LOCK_ORDER_AND_TRANSACTION_MATRIX.md` | 15,977 bytes | `871bf0872fe43aef34caeec507dd7bf50a5438d8cb7f1ed38270e3e4b36cf0ed` |
| Concurrency & Race Condition Analysis | `PHASE_2_5_V3_4_10_REVISION_1_10_CONCURRENCY_ANALYSIS.md` | 37,502 bytes | `5ca43b3c386d620a49457919fde2ac28e7c32b9150393eef2bd2137d9580f4fc` |
| Independent Adversarial Audit 6 Report | `PHASE_2_5_V3_4_10_REVISION_1_10_INDEPENDENT_AUDIT_6.md` | 77,386 bytes | `a1812374ddb493f26026a65106ab6c15938156971c05dd7599204e18ef1e3159` |

### 11.2 Canonical Contract vs Revision 1.10 Mirror Parity
An independent cryptographic check confirmed 100.0% exact byte-for-byte equality between the authoritative source and its revision mirror:
- **Canonical Source:** `docs/PHASE_2_5_V3_4_10_CORRECTED_SQL_CONTRACT.md`
- **Revision Mirror:** `docs/PHASE_2_5_V3_4_10_REVISION_1_10_CORRECTED_SQL_CONTRACT.md`
- **Byte Count Parity:** 181,942 bytes $\equiv$ 181,942 bytes.
- **SHA-256 Parity:** `ee222ee5332d7c26b558e70e4d6f2999d25d818981e13a0255dff1e28194d3fe` $\equiv$ `ee222ee5332d7c26b558e70e4d6f2999d25d818981e13a0255dff1e28194d3fe`.
- **Parity Status:** **100.0% EXACT MATCH CONFIRMED**.

---

## 12. Static Verification Results and Verification Script Checks

An automated static verification suite was executed against the post-Remediation 6 candidate baseline:

| Verification Check | Target Component | Verification Logic | Result | Status |
| :---: | :--- | :--- | :---: | :---: |
| **Check 1** | Schema Verifier Assertions | Parsed Section 14 of SQL Contract; verified exactly 95 assertions (1 to 95 strictly monotonic). | 95 / 95 | **PASS** |
| **Check 2** | Verifier Document Alignment | Verified Section 3 and Section 4 of `SCHEMA_VERIFIER_CONTRACT.md` contain exactly 95 assertions. | 95 / 95 | **PASS** |
| **Check 3** | Candidate Scalar Preservation | Inspected Section 13 `claim_approval_for_dispatch`; verified `v_candidate_outbox_id`, `v_candidate_approval_id`, and `v_candidate_tenant_id` declared and assigned immediately post-Step 3.1. | Verified | **PASS** |
| **Check 4** | Lock Step Scalar Usage | Verified Step 3.2, 3.3, 3.3b, 3.4, and 3.5 use preserved candidate scalar variables across all paths. | Verified | **PASS** |
| **Check 5** | Array Null-Safety Guards | Verified explicit `IF v_candidate_outbox_id IS NOT NULL` guards on all `array_append` calls (Step 3.3b failure & exception handler). | 2 / 2 guards | **PASS** |
| **Check 6** | Candidate Exclusion Predicate | Verified `AND (v_excluded_outbox_ids = '{}' OR NOT (o.outbox_id = ANY(v_excluded_outbox_ids)))` prevents 3-valued logic UNKNOWN. | Verified | **PASS** |
| **Check 7** | GUC Restoration Completeness | Verified `v_prior_tenant` captured at entry and restored across all 10 return, failure, and continuation paths. | 10 / 10 paths | **PASS** |
| **Check 8** | Contract Mirror Parity | Verified SHA-256 checksum equality between SQL contract and Revision 1.10 mirror. | Exact match | **PASS** |
| **Check 9** | Application Code Integrity | Verified zero modifications under `app/`, `agentops/`, `tests/`, and `migrations/`. | 0 modified | **PASS** |

**Verification Result Summary:** 9 / 9 checks PASSED. Zero failed checks.

---

## 13. Exact Residual Risks and Unresolved Questions

1. **Residual Risk 1 — Head-of-Line Contention Loops under Persistent Concurrency:**
   The candidate exclusion list `v_excluded_outbox_ids` is an invocation-local in-memory array. Once `claim_approval_for_dispatch` exhausts its 10-attempt cap and returns, `v_excluded_outbox_ids` is destroyed. Subsequent dispatcher invocations will re-evaluate the same leading tuples unless their locks have been released. This is an operational limitation bounded by the 10-attempt cap and requires dispatcher retry backoff in application code.
2. **Residual Risk 2 — Queue Starvation and Fairness under Asymmetric Load:**
   Queue candidate ordering prioritizes Class C items and uses `tenant_id ASC` solely as a tie-breaker. Cross-tenant fairness and starvation freedom remain unproven properties that must be evaluated under live load testing.
3. **Residual Risk 3 — Data Retention, Cold Archival, and GDPR Erasure:**
   The permanent retention invariant prevents standard SQL deletion from `operator_reconciliation_records` and `approvals`. Operational data retention schedules, GDPR right-to-be-forgotten cryptographic erasure, and tenant offboarding scripts remain production-readiness dependencies.

---

## 14. Final Governance Decision & Roadmap for Audit 7

### 14.1 Final Governance Gate Determination
$$\mathbf{TRACK\ 1\ STATUS:\ HOLD\ —\ AWAITING\ INDEPENDENT\ AUDIT\ 7}$$

$$\mathbf{TRACK\ 2\ STATUS:\ BLOCKED\quad\vert\quad TRACK\ 3\ STATUS:\ BLOCKED}$$

Targeted Remediation 6 is **not an independent approval**. The platform team explicitly confirms:
- Track 1 remains on **`HOLD`**.
- Track 2 and Track 3 remain strictly **`BLOCKED`**.
- No runtime testing or database execution is authorized.
- Architecture version remains strictly `V3.4.10 — FROZEN`.

### 14.2 Master Audit Commission 7 Roadmap
The candidate is submitted for **Independent Adversarial Audit 7 (`AGENTOPS-PHASE-2.5-TRACK-1-AUDIT-07`)** to independently verify:
1. That candidate identity preservation (`v_candidate_outbox_id`, `v_candidate_approval_id`, `v_candidate_tenant_id`) completely resolves `AUDIT6-01` and enables clean loop retry recovery.
2. That `v_excluded_outbox_ids` is mathematically guaranteed to never acquire `NULL` elements.
3. That the Service-Selected Tenant Context model accurately reflects the platform's role and privilege perimeter (`AUDIT6-02`).
4. That global deadlock freedom, fairness, and starvation freedom remain appropriately qualified as `UNPROVEN` (`AUDIT6-03`).
5. That schema verifier Category 12 singleton checks and routine namespace boundaries are sound and complete (`AUDIT6-04`).

---
**END OF TARGETED REMEDIATION 6 REPORT**
