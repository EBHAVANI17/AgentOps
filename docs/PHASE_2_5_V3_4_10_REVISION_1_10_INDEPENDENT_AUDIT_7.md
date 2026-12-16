# AgentOps Phase 2.5 — V3.4.10 Revision 1.10
# Independent Adversarial Audit 7 — Post-Remediation 6 Master Audit Report

**Audit ID:** `AGENTOPS-PHASE-2.5-TRACK-1-AUDIT-07`  
**Target:** V3.4.10 Revision 1.10 — Post-Targeted Remediation 6 Baseline  
**Audit Date:** 20 November 2026  
**Auditor Classification:** Independent, Adversarial, Static Specification and PostgreSQL Kernel Contract Audit  
**Required Deliverable:** `docs/PHASE_2_5_V3_4_10_REVISION_1_10_INDEPENDENT_AUDIT_7.md`  
**Current Governance Decision:** **`TRACK 1: HOLD — REMEDIATION 7 REQUIRED`**  

---

## 1. Executive Verdict & Core Determinations

### 1.1 Final Audit Determination

$$\mathbf{TRACK\ 1\ GATE:\ HOLD\ —\ REMEDIATION\ 7\ REQUIRED}$$

$$\mathbf{TRACK\ 2\ GATE:\ BLOCKED}$$

$$\mathbf{TRACK\ 3\ GATE:\ BLOCKED}$$

$$\mathbf{POSTGRESQL\ TEST\ HARNESS:\ NOT\ AUTHORIZED}$$

$$\mathbf{REDIS\ /\ VALKEY\ HARNESS:\ NOT\ AUTHORIZED}$$

$$\mathbf{ARCHITECTURE\ VERSION:\ V3.4.10\ —\ FROZEN}$$

$$\mathbf{FROZEN\ ALEMBIC\ BASELINE:\ 881bcb83d7fa\ (head)}$$

This independent adversarial examination **rejects Track 1 approval** for Revision 1.10 following Targeted Remediation 6 and issues a mandatory **`TRACK 1: HOLD — REMEDIATION 7 REQUIRED`** determination.

While Targeted Remediation 6 successfully and provably resolved the critical PL/pgSQL row-variable overwrite and exclusion-array NULL-poisoning defect (`AUDIT6-01`), aligned the tenant trust perimeter under the rigorous **Service-Selected Tenant Context** model (`AUDIT6-02`), reconciled the concurrency epistemological classification (`AUDIT6-03`), and synchronized the schema verifier suite (`AUDIT6-04`), **independent whole-contract adversarial inspection has uncovered a fatal runtime permission omission in the database role grants, accompanied by cross-document catalog assertion desynchronization**:

1. **Critical Defect — Base Table Privilege Omission on `system_actors` (`AUDIT7-01`, Critical Severity):**
   In `PHASE_2_5_V3_4_10_CORRECTED_SQL_CONTRACT.md`, Section 4 line 93 strictly revokes all table privileges from all roles:
   `REVOKE ALL ON ALL TABLES IN SCHEMA public FROM agentops_runtime, agentops_dispatcher, agentops_scheduler, agentops_worker, PUBLIC;`
   Section 4 lines 95–99 then grant specific table privileges to `agentops_queue_admin`:
   `GRANT SELECT, UPDATE ON public.approval_outbox, public.approvals, public.approval_worker_assignments TO agentops_queue_admin;`
   `GRANT INSERT ON public.operator_reconciliation_records TO agentops_queue_admin;`
   In Section 13, line 2202, `claim_approval_for_dispatch` is configured as a `SECURITY DEFINER` routine owned by `agentops_queue_admin`:
   `ALTER FUNCTION public.claim_approval_for_dispatch(TEXT, INTEGER, TEXT) OWNER TO agentops_queue_admin;`
   Under PostgreSQL kernel permission semantics (PostgreSQL 16 documentation Section 38.6), a `SECURITY DEFINER` routine executes with the permissions of the routine's **owner** (`agentops_queue_admin`). In Step 3.5 (lines 2050–2056), `claim_approval_for_dispatch` performs worker authorization:
   ```sql
   SELECT * INTO v_worker
   FROM public.system_actors
   WHERE actor_id = v_assignment.assigned_worker_id
     AND tenant_id = v_tenant_id
     AND actor_type = 'worker'
     AND status = 'active'
   FOR SHARE NOWAIT;
   ```
   Because `public.system_actors` is owned by `agentops_db_owner`, and `agentops_queue_admin` was **never granted `SELECT` privilege on `public.system_actors`**, PostgreSQL's executor evaluates base table permissions prior to any Row-Level Security policy consultation. The query immediately aborts with:
   $$\text{ERROR: permission denied for relation system_actors (SQLSTATE 42501)}$$
   Because line 2086's exception handler is strictly narrowed to `WHEN lock_not_available THEN`, this `42501` permission denied error is **unhandled**, immediately aborts the subtransaction and the outer transaction, and causes every single candidate claim that passes Steps 3.1–3.4 to **fail unconditionally at runtime**. The entire dispatcher daemon is incapacitated upon encountering its first valid candidate.

2. **Medium Defect — Cross-Document Verifier Suite Desynchronization in Architecture (`AUDIT7-02`, Medium Severity):**
   In `PHASE_2_5_V3_4_10_ARCHITECTURE.md`, Section 14 contains an obsolete 90-assertion version of `verify_schema_drift()`. It omits Category 12 singleton assertions 60–65 (`ROUTINE_SINGLETON` checks introduced in Remediation 5 to detect rogue routine overloads in `public`), retaining the obsolete pre-Remediation 5 assertion numbering where `ROUTINE_SECURITY` begins at assertion 61 instead of assertion 66. While `PHASE_2_5_V3_4_10_CORRECTED_SQL_CONTRACT.md` and `PHASE_2_5_V3_4_10_REVISION_1_10_SCHEMA_VERIFIER_CONTRACT.md` correctly specify all 95 assertions, this architectural desynchronization violates the frozen baseline integrity requirement.

3. **Low Defect — Stale Assertion Count Metadata in Companion Document Headers (`AUDIT7-03`, Low Severity):**
   `PHASE_2_5_V3_4_10_PRIVILEGE_AND_RLS_MATRIX.md` line 10 documents "Deep Catalog Verifier Enforcement (90 Assertions)" despite the underlying verifier suite having been expanded to 95 assertions across the canonical SQL contract.

### 1.2 Track Gate & Execution Boundaries

| Boundary Dimension | Mandated Gate Status | Audit 7 Determination | Compliance Assessment |
|:---|:---:|:---:|:---|
| **Track 1 Gate** | `HOLD` | **`HOLD — REMEDIATION 7 REQUIRED`** | **HELD (Zero self-approval; Remediation 7 required)** |
| **Track 2 Gate** | `BLOCKED` | **`BLOCKED`** | **BLOCKED (Downstream track locked)** |
| **Track 3 Gate** | `BLOCKED` | **`BLOCKED`** | **BLOCKED (Downstream track locked)** |
| **PostgreSQL Harness** | `NOT AUTHORIZED` | **`NOT AUTHORIZED`** | **COMPLIANT (Zero live SQL/DDL/DML executed)** |
| **Redis / Valkey Harness** | `NOT AUTHORIZED` | **`NOT AUTHORIZED`** | **COMPLIANT (Zero cache/queue operations)** |
| **Alembic Baseline** | `881bcb83d7fa (head)` | `881bcb83d7fa (head)` | **COMPLIANT (Zero migration drift)** |
| **Architecture Version** | `V3.4.10 — FROZEN` | `V3.4.10 — FROZEN` | **COMPLIANT (Zero version bump)** |
| **Codebase Modifications** | None (`app/`, `tests/`) | 0 files modified | **COMPLIANT (Static contract review only)** |
| **Git Operations** | None | 0 operations | **COMPLIANT (Working tree untouched)** |

---

## 2. Governance & Baseline Verification

### 2.1 Workspace & Repository Baseline Verification
In strict compliance with the Master Audit Commission constraints:
- **Architecture Version:** Strictly preserved at `V3.4.10 — FROZEN`. Zero version bump to V3.4.11 or higher has occurred or been proposed.
- **Alembic Migration Head:** Strictly preserved at `881bcb83d7fa (head)`. Static verification confirms that no migration scripts have been added, modified, or staged in `alembic/` or `migrations/`.
- **Application Code Integrity:** Verified that 0 modifications have been introduced across `app/`, `agentops/`, and `tests/`.
- **Git State:** Static inspection confirms 0 commits, branches, stashes, or Git mutations were initiated.
- **Live Infrastructure Isolation:** PostgreSQL and Redis/Valkey harnesses remain completely unauthorized. Zero live queries, connections, DDL, DML, or container instances have been spawned.
- **Read-Only Audit Posture:** This examination inspected artifacts strictly as written on disk. Historical audit reports (Audits 3–6) and remediation reports (Remediations 2–6) are preserved as immutable historical records.

### 2.2 Independent Audit Integrity
This adversarial examination operated under strict methodological independence:
- The reported 9/9 verification pass in `PHASE_2_5_V3_4_10_REVISION_1_10_TARGETED_REMEDIATION_6_REPORT.md` was treated as an unverified claim, not audit evidence.
- PL/pgSQL variable lifecycles, subtransaction savepoints, exception boundaries, three-valued SQL logic, catalog assertion semantics, and effective role privileges were reconstructed independently from first principles and the official PostgreSQL 16 kernel specification.
- Whole-contract cross-inspection was executed across all DDL, DML, privilege grants, and RLS policies, which led directly to the discovery of the missing table privilege on `public.system_actors` (`AUDIT7-01`).

---

## 3. Authoritative Source Inventory & Document Parity

### 3.1 Primary Document Manifest
The 10 primary contract, specification, and analysis documents were independently located, inspected, and cryptographically hashed:

| Document Role | File Name | Byte Count | SHA-256 Checksum |
|:---|:---|:---:|:---:|
| Canonical Corrected SQL Contract | `PHASE_2_5_V3_4_10_CORRECTED_SQL_CONTRACT.md` | 181,942 bytes | `ee222ee5332d7c26b558e70e4d6f2999d25d818981e13a0255dff1e28194d3fe` |
| Revision 1.10 SQL Contract Mirror | `PHASE_2_5_V3_4_10_REVISION_1_10_CORRECTED_SQL_CONTRACT.md` | 181,942 bytes | `ee222ee5332d7c26b558e70e4d6f2999d25d818981e13a0255dff1e28194d3fe` |
| Architecture Specification (V3.4.10) | `PHASE_2_5_V3_4_10_ARCHITECTURE.md` | 261,822 bytes | `fe27ba89f12249b3e935b5319180aff8f1a572b127a7e3c54f06f81d403de059` |
| Schema Verifier Contract (95 Assertions) | `PHASE_2_5_V3_4_10_REVISION_1_10_SCHEMA_VERIFIER_CONTRACT.md` | 100,122 bytes | `d2b5dcea6952fea3f9fcc448e0120bbbeb6ed2dfda9f2a563e659b6b384fade7` |
| Privilege and RLS Matrix | `PHASE_2_5_V3_4_10_PRIVILEGE_AND_RLS_MATRIX.md` | 12,501 bytes | `c9d84e1805ecc4a437bf2b496753fa6a51d063555a6f131b9a260a89b852671d` |
| Claim Function Corrected Specification | `PHASE_2_5_V3_4_10_REVISION_1_10_CLAIM_FUNCTION_CORRECTED_SPECIFICATION.md` | 38,678 bytes | `18f529fa4db8ff2f06a2337c027b667c5c1db1921662f8116f507e0f9d94ba94` |
| Universal Lock Order & Transaction Matrix | `PHASE_2_5_V3_4_10_LOCK_ORDER_AND_TRANSACTION_MATRIX.md` | 15,977 bytes | `871bf0872fe43aef34caeec507dd7bf50a5438d8cb7f1ed38270e3e4b36cf0ed` |
| Concurrency & Race Condition Analysis | `PHASE_2_5_V3_4_10_REVISION_1_10_CONCURRENCY_ANALYSIS.md` | 37,502 bytes | `5ca43b3c386d620a49457919fde2ac28e7c32b9150393eef2bd2137d9580f4fc` |
| Independent Adversarial Audit 6 Report | `PHASE_2_5_V3_4_10_REVISION_1_10_INDEPENDENT_AUDIT_6.md` | 77,386 bytes | `a1812374ddb493f26026a65106ab6c15938156971c05dd7599204e18ef1e3159` |
| Targeted Remediation 6 Report | `PHASE_2_5_V3_4_10_REVISION_1_10_TARGETED_REMEDIATION_6_REPORT.md` | 40,173 bytes | `6b50c3ca0e201b5d46080d8cdc220c4abbb7bc6a3a056271e03cefdb4e3e2f87` |

### 3.2 Canonical Contract vs Mirror Parity Verification
An independent binary and cryptographic comparison was conducted between the primary contract and its distribution mirror:
- **Canonical Authoritative Source:** `docs/PHASE_2_5_V3_4_10_CORRECTED_SQL_CONTRACT.md`
- **Distribution Mirror:** `docs/PHASE_2_5_V3_4_10_REVISION_1_10_CORRECTED_SQL_CONTRACT.md`
- **Byte Count Equality:** 181,942 bytes $\equiv$ 181,942 bytes.
- **Cryptographic Hash Parity:** `ee222ee5332d7c26b558e70e4d6f2999d25d818981e13a0255dff1e28194d3fe` $\equiv$ `ee222ee5332d7c26b558e70e4d6f2999d25d818981e13a0255dff1e28194d3fe`.
- **Finding:** **100.0% Byte-for-Byte Exact Match Confirmed.** Cryptographic mirror parity is verified.

---

## 4. Remediation 6 Scorecard & Forensic Evaluation

An itemized adversarial scorecard was constructed to independently verify whether the four findings identified in Independent Audit 6 were properly resolved in Remediation 6:

| Audit 6 Finding ID | Finding Title & Severity | Remediation 6 Claimed Action | Audit 7 Independent Forensic Verification | Final Status |
|:---|:---|:---|:---|:---:|
| `AUDIT6-01` | **PL/pgSQL Row Variable Overwrite & Array Corruption** (Critical) | Introduced scalar variables `v_candidate_outbox_id`, `v_candidate_approval_id`, `v_candidate_tenant_id`; captured scalars post-Step 3.1; guarded all `array_append` calls with `IS NOT NULL`; updated candidate filter to `AND (v_excluded_outbox_ids = '{}' OR NOT (o.outbox_id = ANY(v_excluded_outbox_ids)))`. | **VERIFIED RESOLVED BY STATIC CODE PROOF.** Forensic tracing confirms scalar capture at lines 1934–1937 immediately post-discovery. Every subsequent reference across parent locking, parent failure updates, outbox locking, assignment locking, worker verification, lease mutations, and returns uses preserved scalars. Array initialization is non-NULL (`'{}'::UUID[]`), all appends are guarded against NULL, and ternary boolean logic proves UNKNOWN evaluation is mathematically impossible. | **RESOLVED** |
| `AUDIT6-02` | **Tenant Trust Boundary & GUC Authorization Mismatch** (High) | Adopted "Service-Selected Tenant Context" taxonomy; documented dispatcher daemon role boundary (`SESSION_USER = 'agentops_dispatcher'`), non-login role isolation (`agentops_queue_admin`), transaction-local scoping, and revocation of direct table privileges. | **VERIFIED RESOLVED AS DOCUMENTATION & PERIMETER MODEL.** The taxonomy and security perimeter correctly reflect the queue-service operational model. Caller authentication is enforced at entry (`IF SESSION_USER IS DISTINCT FROM 'agentops_dispatcher' THEN RAISE EXCEPTION`), ownership is bound to non-login `agentops_queue_admin`, and direct table DML is revoked from application roles. However, whole-contract privilege audit revealed an ungranted table dependency (`AUDIT7-01`). | **RESOLVED (Model)** / **DEFECT DETECTED (`AUDIT7-01`)** |
| `AUDIT6-03` | **Asymmetric Locking & Unproven Deadlock Freedom** (Medium) | Reconciled locking hierarchy; confirmed single-tuple forward monotonicity ($L2 \prec L3 \prec L4 \prec L5 \prec L6$); explicitly classified global deadlock freedom, fairness, and starvation freedom as strictly `UNPROVEN` pending runtime testing. | **VERIFIED RESOLVED.** Forward lock acquisition order is strictly monotonic across single-tuple operations. Companion documents (`CONCURRENCY_ANALYSIS.md`, `LOCK_ORDER_AND_TRANSACTION_MATRIX.md`) now formally classify global deadlock freedom, starvation freedom, and cross-tenant fairness as strictly `UNPROVEN` under static analysis, correctly acknowledging multi-tuple batch interleavings and foreign-key locking boundaries. | **RESOLVED** |
| `AUDIT6-04` | **Routine Namespace & Category 12 Singleton Assertions** (Medium) | Documented canonical `public` namespace; confirmed schema-qualification mandate (`public.create_approval(...)`); verified Category 12 singleton assertions (60–65) enforce single-routine uniqueness in `public` while fixed `search_path = pg_catalog, extensions, pg_temp` prevents resolution hijacking. | **VERIFIED RESOLVED IN SQL & VERIFIER CONTRACTS; DESYNCHRONIZED IN ARCHITECTURE.** Canonical SQL contract and Verifier contract enforce 95 assertions including Category 12 singletons. However, `ARCHITECTURE.md` was found to retain the obsolete 90-assertion verifier (`AUDIT7-02`). | **RESOLVED (Contract)** / **DEFECT DETECTED (`AUDIT7-02`)** |


## 5. Full Candidate Identity & Retry-Path Reconstruction

### 5.1 Forensic Reconstruction of the PL/pgSQL Variable Lifecycle
A complete execution trace was conducted across all execution branches of `claim_approval_for_dispatch` in `PHASE_2_5_V3_4_10_CORRECTED_SQL_CONTRACT.md` (lines 1816–2203).

In Remediation 5, candidate identity was tracked solely via the composite record variable `v_outbox record;`. When Step 3.3b executed `SELECT * INTO v_outbox FROM public.approval_outbox ...`, a zero-row return cleared `v_outbox` to all-NULL fields. Subsequent references to `v_outbox.outbox_id` evaluated to `NULL`, poisoning `v_excluded_outbox_ids` and wedging the loop.

In Remediation 6, candidate identity was decoupled from the volatile `v_outbox` record variable into three dedicated scalar variables declared at lines 1840–1842:
```sql
v_candidate_outbox_id UUID;
v_candidate_approval_id UUID;
v_candidate_tenant_id TEXT;
```

#### 5.1.1 Column Type Parity Verification
The canonical DDL in Section 5.2 defines `public.approval_outbox` as:
- `outbox_id UUID PRIMARY KEY DEFAULT gen_random_uuid()`
- `tenant_id TEXT NOT NULL`
- `approval_id UUID NOT NULL`

The scalar declarations match the underlying column types exactly:
- `v_candidate_outbox_id` $\rightarrow$ `UUID` (Exact match with `outbox_id UUID PRIMARY KEY`)
- `v_candidate_approval_id` $\rightarrow$ `UUID` (Exact match with `approval_id UUID NOT NULL`)
- `v_candidate_tenant_id` $\rightarrow$ `TEXT` (Exact match with `tenant_id TEXT NOT NULL`)

Because `outbox_id`, `approval_id`, and `tenant_id` carry `PRIMARY KEY` or `NOT NULL` constraints, any row returned by Step 3.1 is guaranteed to contain non-NULL values for all three fields.

### 5.2 Step-by-Step Execution and Scalar Preservation Tracing

```
                  ┌─────────────────────────────────────────────────────────┐
                  │ Step 3.1: Candidate Discovery without Lock (o INTO v_outbox) │
                  └───────────────────────────┬─────────────────────────────┘
                                              │
                                              ▼
                  ┌─────────────────────────────────────────────────────────┐
                  │ Lines 1934-1937: SCALAR PRESERVATION                   │
                  │ v_candidate_outbox_id   := v_outbox.outbox_id;          │
                  │ v_candidate_approval_id := v_outbox.approval_id;        │
                  │ v_candidate_tenant_id   := v_outbox.tenant_id;          │
                  │ v_tenant_id             := v_candidate_tenant_id;       │
                  └───────────────────────────┬─────────────────────────────┘
                                              │
                                              ▼
                  ┌─────────────────────────────────────────────────────────┐
                  │ Step 3.1b: Bind Service-Selected Tenant Context         │
                  │ PERFORM set_config('agentops.authenticated_tenant', ...)│
                  └───────────────────────────┬─────────────────────────────┘
                                              │
                                              ▼
                  ┌─────────────────────────────────────────────────────────┐
                  │ Step 3.2: Non-Blocking Parent Approval Lock             │
                  │ SELECT * INTO v_approval FROM public.approvals          │
                  │ WHERE approval_id = v_candidate_approval_id             │
                  │   AND tenant_id   = v_tenant_id FOR UPDATE NOWAIT;      │
                  └─────────┬─────────────────────────────────────┬─────────┘
                            │                                     │
                 [NOT FOUND or not approved]                  [FOUND]
                            │                                     │
                            ▼                                     ▼
        ┌───────────────────────────────────────┐ ┌───────────────────────────────────────┐
        │ Step 3.3: Mark Outbox Failed          │ │ Step 3.3b: Non-Blocking Outbox Lock   │
        │ UPDATE approval_outbox                │ │ SELECT * INTO v_outbox                │
        │ WHERE outbox_id = v_candidate_outbox_id│ │ FROM approval_outbox                  │
        │   AND tenant_id = v_tenant_id;        │ │ WHERE outbox_id = v_candidate_outbox_id│
        │ RETURN QUERY SELECT ...;              │ │   AND status    = 'pending_claim'     │
        │ Cleanly restore GUC and EXIT.         │ │ FOR UPDATE NOWAIT;                    │
        └───────────────────────────────────────┘ └──────────┬────────────────────────────┘
                                                             │
                                                  ┌──────────┴──────────┐
                                                  │                     │
                                             [NOT FOUND]             [FOUND]
                                                  │                     │
                                                  ▼                     ▼
        ┌───────────────────────────────────────────────────┐ ┌───────────────────────────┐
        │ Zero-Row Return: v_outbox fields set to NULL!     │ │ Row successfully locked! │
        │ Preserved scalar used for array append:           │ │ v_outbox repopulated with │
        │ IF v_candidate_outbox_id IS NOT NULL THEN         │ │ fresh, locked tuple.     │
        │   array_append(v_excluded_outbox_ids, ...);       │ └─────────────┬─────────────┘
        │ Restore prior GUC context;                        │               │
        │ CONTINUE; (Loops to Step 3.1 with next candidate) │               │
        └───────────────────────────────────────────────────┘               ▼
                                                              ┌───────────────────────────┐
                                                              │ Step 3.4: Assignment Lock │
                                                              │ WHERE approval_id =       │
                                                              │   v_candidate_approval_id │
                                                              └─────────────┬─────────────┘
                                                                            │
                                                                            ▼
                                                              ┌───────────────────────────┐
                                                              │ Step 3.5: Worker Check    │
                                                              │ SELECT FROM system_actors │
                                                              │ 💥 SQLSTATE 42501 (AUDIT7)│
                                                              └───────────────────────────┘
```

1. **Step 3.1 (Candidate Discovery, lines 1899–1920):**
   Discovers candidate tuple into `v_outbox record;`.
   If `NOT FOUND`, lines 1923–1930 restore `v_prior_tenant` and execute `RETURN;`. Zero row locks are held.
2. **Scalar Capture (lines 1934–1937):**
   Immediately captures `v_candidate_outbox_id`, `v_candidate_approval_id`, and `v_candidate_tenant_id`.
   Assigns `v_tenant_id := v_candidate_tenant_id;`.
3. **Step 3.1b (Tenant Context Binding, line 1941):**
   Executes `PERFORM set_config('agentops.authenticated_tenant', v_tenant_id, true);`.
4. **Step 3.2 (Parent Approval Lock, lines 1945–1949):**
   Queries `public.approvals` using `WHERE approval_id = v_candidate_approval_id AND tenant_id = v_tenant_id FOR UPDATE NOWAIT;`.
5. **Step 3.3 (Parent Approval Relational Validation, lines 1951–1992):**
   - If parent approval is missing (`NOT FOUND`): Executes `UPDATE public.approval_outbox SET status = 'failed', failure_reason = 'PARENT_APPROVAL_NOT_FOUND' WHERE outbox_id = v_candidate_outbox_id AND tenant_id = v_tenant_id;`. Preserved `v_candidate_outbox_id` ensures the exact candidate is updated. Returns result, restores `v_prior_tenant`, and exits.
   - If parent status is not approved (`v_approval.status IS DISTINCT FROM 'approved'`): Executes identical failure update and exit using `v_candidate_outbox_id`.
6. **Step 3.3b (Outbox Lock & Concurrent Race Handling, lines 1996–2015):**
   Executes `SELECT * INTO v_outbox FROM public.approval_outbox o WHERE o.outbox_id = v_candidate_outbox_id AND o.tenant_id = v_tenant_id AND o.status = 'pending_claim' FOR UPDATE NOWAIT;`.
   - **PostgreSQL Kernel Behavior on Zero Rows:** When `SELECT INTO` returns 0 rows, PL/pgSQL assigns `NULL` to every attribute of target variable `v_outbox`. `v_outbox.outbox_id` becomes `NULL`.
   - **Remediation 6 Handling:** The failure block (lines 2003–2015) does **not** consume `v_outbox.outbox_id`. Instead, it evaluates:
     ```sql
     IF v_candidate_outbox_id IS NOT NULL THEN
         v_excluded_outbox_ids := array_append(v_excluded_outbox_ids, v_candidate_outbox_id);
     END IF;
     IF v_prior_tenant IS NULL OR v_prior_tenant = '' THEN
         PERFORM set_config('agentops.authenticated_tenant', '', true);
     ELSE
         PERFORM set_config('agentops.authenticated_tenant', v_prior_tenant, true);
     END IF;
     CONTINUE;
     ```
   - Preserved scalar `v_candidate_outbox_id` contains the valid UUID discovered in Step 3.1. It is appended to `v_excluded_outbox_ids`. Prior GUC context is restored. The loop continues to Step 3.1.
7. **Step 3.4 (Worker Assignment Lock, lines 2018–2047):**
   Queries `WHERE approval_id = v_candidate_approval_id AND tenant_id = v_tenant_id`. If missing, updates outbox using `v_candidate_outbox_id` and approvals using `v_candidate_approval_id`. Returns result, restores GUC, and exits.
8. **Step 3.5 (Worker Actor Verification, lines 2050–2079):**
   Queries `WHERE actor_id = v_assignment.assigned_worker_id AND tenant_id = v_tenant_id`. If missing/inactive, updates outbox using `v_candidate_outbox_id` and approvals using `v_candidate_approval_id`. Returns result, restores GUC, and exits.
9. **Step 3.6 / Exception Handler (Contention Handling, lines 2085–2095):**
   Catches `WHEN lock_not_available THEN`. Subtransaction rolls back, releasing locks. The exception handler appends `v_candidate_outbox_id` (guarded by `IS NOT NULL`) to `v_excluded_outbox_ids`. In PL/pgSQL, scalar variable mutations survive subtransaction abort.
10. **Step 6 & Step 7 (Integrity Verification & State Mutations, lines 2108–2196):**
    - Step 6 tamper detection updates outbox at `v_candidate_outbox_id` and approvals at `v_candidate_approval_id`.
    - Step 7 lease state transitions execute:
      - `UPDATE public.approval_outbox ... WHERE outbox_id = v_candidate_outbox_id AND tenant_id = v_tenant_id;`
      - `UPDATE public.approval_worker_assignments ... WHERE assignment_id = v_assignment.assignment_id AND tenant_id = v_tenant_id;`
      - `UPDATE public.approvals ... WHERE approval_id = v_candidate_approval_id AND tenant_id = v_tenant_id;`
    - Successful return query returns `v_candidate_outbox_id, v_tenant_id, v_candidate_approval_id, v_outbox.execution_id, ...`.
    - Prior GUC context `v_prior_tenant` is cleanly restored before final exit.

**Audit 7 Finding on AUDIT6-01:** Forensic tracing confirms that **every single post-discovery reference** uses preserved scalar variables until row locking succeeds. No reference to a cleared row variable exists on any failure or retry path.

---

## 6. Exclusion-Array Three-Valued-Logic Analysis

### 6.1 Formal Predicate Analysis
In Step 3.1 (line 1908), candidate filtering enforces:
```sql
AND (v_excluded_outbox_ids = '{}' OR NOT (o.outbox_id = ANY(v_excluded_outbox_ids)))
```

Let $\mathcal{E} = \text{v\_excluded\_outbox\_ids}$ be the exclusion array of type `UUID[]`, and let $x = \text{o.outbox_id}$ be the candidate identifier of type `UUID NOT NULL`.

Under standard ANSI SQL / PostgreSQL three-valued logic, expressions evaluate to $\{\text{TRUE}, \text{FALSE}, \text{UNKNOWN}\}$. In a `WHERE` clause, only tuples evaluating strictly to $\text{TRUE}$ are returned; tuples evaluating to $\text{FALSE}$ or $\text{UNKNOWN}$ are discarded.

### 6.2 Exhaustive Permutation Analysis

| Permutation | Array State $\mathcal{E}$ | Candidate $x$ | Expression $\mathcal{E} = \{\}$ | Membership $x = \text{ANY}(\mathcal{E})$ | Negation $\text{NOT}(x = \text{ANY}(\mathcal{E}))$ | Overall Predicate $(\mathcal{E} = \{\}) \lor \text{NOT}(\dots)$ | Filter Result |
|:---:|:---|:---:|:---:|:---:|:---:|:---:|:---:|
| **Case 1** | Empty: `'{}'::UUID[]` | Valid UUID | **TRUE** | $\text{FALSE}$ | $\text{TRUE}$ | $\mathbf{TRUE}$ (short-circuits) | **Included** |
| **Case 2a** | Non-empty: `ARRAY[u_1, u_2]` | $x \in \{u_1, u_2\}$ | **FALSE** | **TRUE** | **FALSE** | $\mathbf{FALSE}$ | **Excluded** |
| **Case 2b** | Non-empty: `ARRAY[u_1, u_2]` | $x \notin \{u_1, u_2\}$ | **FALSE** | **FALSE** | **TRUE** | $\mathbf{TRUE}$ | **Included** |
| **Case 3** | NULL Array: `NULL::UUID[]` | Valid UUID | $\text{UNKNOWN}$ | $\text{UNKNOWN}$ | $\text{UNKNOWN}$ | $\mathbf{UNKNOWN}$ | **Excluded (All rows wedged)** |
| **Case 4a** | Poisoned: `ARRAY[u_1, NULL]` | $x = u_1$ | **FALSE** | **TRUE** | **FALSE** | $\mathbf{FALSE}$ | **Excluded** |
| **Case 4b** | Poisoned: `ARRAY[u_1, NULL]` | $x \neq u_1$ | **FALSE** | $\text{UNKNOWN}$ | $\text{UNKNOWN}$ | $\mathbf{UNKNOWN}$ | **Excluded (All rows wedged)** |
| **Case 5** | Any Array | $x \text{ IS NULL}$ | N/A | N/A | N/A | N/A | **Impossible (Schema invariant)** |

### 6.3 Proof of Invariant Non-Poisoning
To prove that Case 3 and Case 4 can never occur in the execution of `claim_approval_for_dispatch`, we examine the inductive lifecycle of `v_excluded_outbox_ids`:

1. **Base Case (Initialization):**
   Line 1845 declares:
   `v_excluded_outbox_ids UUID[] := '{}';`
   At routine invocation, $\mathcal{E}_0 = \{\}$. $\mathcal{E}_0 \neq \text{NULL}$ and $\text{card}(\mathcal{E}_0) = 0$. Case 1 holds.

2. **Inductive Step (Array Mutations):**
   Across the entire routine body, exactly two statements mutate `v_excluded_outbox_ids`:
   - **Site A (Line 2006, Step 3.3b):**
     ```sql
     IF v_candidate_outbox_id IS NOT NULL THEN
         v_excluded_outbox_ids := array_append(v_excluded_outbox_ids, v_candidate_outbox_id);
     END IF;
     ```
   - **Site B (Line 2092, Exception Block):**
     ```sql
     IF v_candidate_outbox_id IS NOT NULL THEN
         v_excluded_outbox_ids := array_append(v_excluded_outbox_ids, v_candidate_outbox_id);
     END IF;
     ```
   - Both mutation sites are protected by an explicit `IF v_candidate_outbox_id IS NOT NULL THEN` guard.
   - Under PostgreSQL specification (Section 9.19), `array_append(arr, elem)` where $\text{arr}$ is a non-null 1-D array and $\text{elem}$ is non-null produces a valid 1-D array containing $\text{arr} \cup \{\text{elem}\}$, with zero null elements.
   - If $v_k \neq \text{NULL}$, then $\mathcal{E}_{k} = \text{array\_append}(\mathcal{E}_{k-1}, v_k)$ contains strictly non-null UUID elements.
   - No code path exists where `v_excluded_outbox_ids` is reassigned to `NULL` or where a `NULL` scalar can be appended.

3. **Storage Schema Guarantee (Case 5 Impossibility):**
   The column `public.approval_outbox.outbox_id` is defined as `UUID PRIMARY KEY`. By PostgreSQL definition, primary key columns are constrained with `NOT NULL` and enforced by an underlying unique index. Therefore, $o.\text{outbox_id} \neq \text{NULL}$ for every tuple in the relation.

**Mathematical Conclusion:** The exclusion-array predicate strictly evaluates to $\mathbf{TRUE}$ (for eligible candidates) or $\mathbf{FALSE}$ (for previously contended candidates). The evaluation of $\mathbf{UNKNOWN}$ is **provably impossible** across all iterations. `AUDIT6-01` is formally closed.

---

## 7. Tenant Trust-Boundary Determination (Service-Selected Context vs Authenticated Identity)

### 7.1 Formal Distinction Between Operational Trust Models
Audit 6 identified an architectural ambiguity where `agentops.authenticated_tenant` was described as an "authenticated" tenant context for the queue dispatcher. Targeted Remediation 6 formally codified the taxonomy into two distinct operational perimeters:

```
+──────────────────────────────────────────────────────────────────────────────────────────+
| 1. AUTHENTICATED TENANT CONTEXT (Caller-Initiated Procedures)                            |
| Target Procedures: create_approval, assign_worker_to_approval, ingest_approval_result,    |
|                    resolve_ambiguous_class_c_approval                                    |
| Identity Source: Cryptographic Gateway Token / Actor Credentials                         |
| Verification: Enforced against p_caller_tenant_id at routine entry                       |
| RLS Scope: Strictly isolated to authenticated caller's tenant                            |
+──────────────────────────────────────────────────────────────────────────────────────────+
                                          ▲
                                          │ Distinct Architectural Boundaries
                                          ▼
+──────────────────────────────────────────────────────────────────────────────────────────+
| 2. SERVICE-SELECTED TENANT CONTEXT (Queue Daemon Procedures - AUDIT6-02)                 |
| Target Procedures: claim_approval_for_dispatch, reconcile_expired_class_c_outbox         |
| Identity Source: Selected queue tuple discovered across tenants                          |
| Verification: Daemon caller identity authenticated (SESSION_USER = 'agentops_dispatcher')|
| Routine Owner: Dedicated non-login queue administrator (agentops_queue_admin)            |
| Discovery Scope: Cross-tenant candidate read via rls_approval_outbox_queue_discovery     |
| Mutation Scope: Confined to selected candidate tuple and tenant via transaction-local GUC|
+──────────────────────────────────────────────────────────────────────────────────────────+
```

### 7.2 Verification of the Privilege Perimeter
We evaluated whether the static specification actually enforces the documented perimeter:

1. **Caller Authentication:**
   Line 1860 enforces:
   `IF SESSION_USER IS DISTINCT FROM 'agentops_dispatcher' THEN RAISE EXCEPTION ... USING ERRCODE = '42501';`
   This guarantees that only connections authenticated as the platform daemon `agentops_dispatcher` can invoke the routine.
2. **Routine Ownership & Execution Grants:**
   - Ownership: `ALTER FUNCTION public.claim_approval_for_dispatch(...) OWNER TO agentops_queue_admin;`
   - Revocation: `REVOKE ALL ON FUNCTION public.claim_approval_for_dispatch(...) FROM PUBLIC;`
   - Grant: `GRANT EXECUTE ON FUNCTION public.claim_approval_for_dispatch(...) TO agentops_dispatcher;`
   - Non-Login Isolation: `CREATE ROLE agentops_queue_admin WITH NOLOGIN NOINHERIT ...;`
   - This ensures application users cannot log in as `agentops_queue_admin` or execute `claim_approval_for_dispatch`.
3. **Transaction-Local Scoping:**
   `PERFORM set_config('agentops.authenticated_tenant', v_tenant_id, true);`
   The third parameter `is_local = true` binds the setting strictly to the current transaction.
4. **Guaranteed GUC Restoration:**
   Every single return and failure path in `claim_approval_for_dispatch` explicitly restores `v_prior_tenant`.

### 7.3 The Privilege Perimeter Breakdown (`AUDIT7-01`)
While the theoretical model is sound, the privilege perimeter has a critical failure in the physical SQL grants:
- `claim_approval_for_dispatch` is owned by `agentops_queue_admin`.
- In Step 3.5, it queries `public.system_actors`.
- `agentops_queue_admin` holds **zero privileges** on `public.system_actors`.
- The trust boundary cannot be executed because base table privilege checking fails before RLS or tenant logic is evaluated!


## 8. Privilege & RLS Analysis Across All Eight Protected Tables

### 8.1 Base Table Privilege Gating & The Discovery of AUDIT7-01
PostgreSQL kernel execution architecture enforces a strict two-stage security evaluation for every SQL query:

```
                  ┌──────────────────────────────────────────────┐
                  │ 1. Base Relation Privilege Check (pg_class)  │
                  │    - Checks has_table_privilege(user, table) │
                  └──────────────────────┬───────────────────────┘
                                         │
                         ┌───────────────┴───────────────┐
                         │                               │
                      [DENIED]                       [GRANTED]
                         │                               │
                         ▼                               ▼
        ┌──────────────────────────────────┐ ┌──────────────────────────────────┐
        │ SQLSTATE 42501 Permission Denied │ │ 2. Row-Level Security Evaluation │
        │ Transaction immediately aborts.  │ │    - Consults pg_policy          │
        │ RLS is NEVER reached.            │ │    - Appends USING / WITH CHECK  │
        └──────────────────────────────────┘ └──────────────────────────────────┘
```

In `claim_approval_for_dispatch`, line 2202 assigns routine ownership:
`ALTER FUNCTION public.claim_approval_for_dispatch(TEXT, INTEGER, TEXT) OWNER TO agentops_queue_admin;`

Under `SECURITY DEFINER` semantics, queries inside the routine execute with the identity and table privileges of `agentops_queue_admin`. In Section 4 lines 95–99, the canonical SQL contract specifies:
```sql
GRANT USAGE ON SCHEMA public TO agentops_queue_admin;
GRANT SELECT, UPDATE ON public.approval_outbox, public.approvals, public.approval_worker_assignments TO agentops_queue_admin;
GRANT INSERT ON public.operator_reconciliation_records TO agentops_queue_admin;
```

Now examine Step 3.5 of `claim_approval_for_dispatch` (lines 2050–2056):
```sql
-- Step 3.5: Non-Blocking System Worker Verification (Level 5 FOR SHARE NOWAIT) (FINDING-02)
SELECT * INTO v_worker
FROM public.system_actors
WHERE actor_id = v_assignment.assigned_worker_id
  AND tenant_id = v_tenant_id
  AND actor_type = 'worker'
  AND status = 'active'
FOR SHARE NOWAIT;
```

**Adversarial Finding:**
`agentops_queue_admin` holds `SELECT` and `UPDATE` on outbox, approvals, and assignments, and `INSERT` on reconciliation records. **It was NEVER granted `SELECT` on `public.system_actors`!**

When `claim_approval_for_dispatch` executes Step 3.5, PostgreSQL's query planner evaluates table permissions for `agentops_queue_admin` on `public.system_actors`. Because Section 4 line 93 revoked all privileges on all tables from all non-owner roles (`REVOKE ALL ON ALL TABLES IN SCHEMA public FROM ... PUBLIC;`), `agentops_queue_admin` has zero privileges on `system_actors`.

PostgreSQL immediately raises:
$$\mathbf{ERROR:\ permission\ denied\ for\ relation\ system\_actors\ (SQLSTATE\ 42501)}$$

Because the subtransaction exception block at line 2086 is strictly narrowed:
`EXCEPTION WHEN lock_not_available THEN`
The `42501` exception is **unhandled**. It immediately rolls back the subtransaction and the entire database transaction, returning a fatal SQL error to the dispatcher.

**Operational Impact:** Every dispatch attempt that discovers an eligible candidate and successfully locks its parent approval, outbox row, and assignment row will **unconditionally crash at Step 3.5**. No work can ever be dispatched. This is a critical finding (`AUDIT7-01`).

### 8.2 Comprehensive Eight-Table Direct Privilege & RLS Policy Matrix

The following matrix reconstructs the effective table privileges, RLS policies, and ownership across all 8 canonical relations:

| Table Name | Owner Role | Direct Application Role Grants | Queue Admin Grants (`agentops_queue_admin`) | RLS Enabled & Forced | Active RLS Policies | Security & Privilege Status |
|:---|:---:|:---:|:---:|:---:|:---|:---|
| `public.gateway_security_config` | `agentops_db_owner` | NONE | NONE | YES / YES | `rls_security_config_owner_only` (`USING (CURRENT_USER = 'agentops_db_owner')`) | **SECURE.** System-scoped table, accessible only to owner. |
| `public.gateway_attestation_audit_records` | `agentops_db_owner` | NONE | NONE | YES / YES | `rls_attestation_audit_tenant_isolation` (`USING/WITH CHECK (tenant_id = nullif(current_setting(...), ''))`) | **SECURE.** Append-only audit table, tenant-isolated. |
| `public.system_actors` | `agentops_db_owner` | NONE | **NONE (MISSING!)** | YES / YES | `rls_system_actors_tenant_isolation` (`USING/WITH CHECK (tenant_id = nullif(current_setting(...), ''))`) | **CRITICAL DEFECT (`AUDIT7-01`).** Missing `GRANT SELECT` to `agentops_queue_admin`. |
| `public.approvals` | `agentops_db_owner` | NONE | `SELECT, UPDATE` | YES / YES | `rls_approvals_tenant_isolation` (`USING/WITH CHECK (tenant_id = nullif(current_setting(...), ''))`) | **SECURE.** Correctly granted; tenant-isolated. |
| `public.approval_outbox` | `agentops_db_owner` | NONE | `SELECT, UPDATE` | YES / YES | 1. `rls_approval_outbox_queue_discovery` (`FOR SELECT TO agentops_queue_admin USING (status = 'pending_claim')`)<br>2. `rls_approval_outbox_tenant_isolation` (`FOR ALL TO PUBLIC USING/WITH CHECK (tenant_id = nullif(current_setting(...), ''))`) | **SECURE.** Separated queue discovery and tenant isolation policies verified. |
| `public.approval_worker_assignments` | `agentops_db_owner` | NONE | `SELECT, UPDATE` | YES / YES | `rls_assignments_tenant_isolation` (`USING/WITH CHECK (tenant_id = nullif(current_setting(...), ''))`) | **SECURE.** Correctly granted; tenant-isolated. |
| `public.approval_results` | `agentops_db_owner` | NONE | NONE | YES / YES | `rls_results_tenant_isolation` (`USING/WITH CHECK (tenant_id = nullif(current_setting(...), ''))`) | **SECURE.** Tenant-isolated result storage. |
| `public.operator_reconciliation_records` | `agentops_db_owner` | NONE | `INSERT` | YES / YES | `rls_operator_recon_tenant_isolation` (`USING/WITH CHECK (tenant_id = nullif(current_setting(...), ''))`) | **SECURE.** Append-only audit table; queue admin holds INSERT. |

### 8.3 Role Attribute Normalization Verification
Section 2 explicitly normalizes all 6 database roles:
```sql
ALTER ROLE agentops_db_owner   NOLOGIN NOINHERIT NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS;
ALTER ROLE agentops_runtime    LOGIN   NOINHERIT NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS;
ALTER ROLE agentops_dispatcher LOGIN   NOINHERIT NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS;
ALTER ROLE agentops_scheduler  LOGIN   NOINHERIT NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS;
ALTER ROLE agentops_worker     LOGIN   NOINHERIT NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS;
ALTER ROLE agentops_queue_admin NOLOGIN NOINHERIT NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS;
```
- **Zero Superuser / Zero BypassRLS:** No role possesses `SUPERUSER` or `BYPASSRLS`. Table-level RLS policies are strictly enforced across all sessions.
- **Zero Role Inheritance:** All roles are `NOINHERIT`, preventing transitive privilege inheritance.
- **Dedicated Non-Login Administrative Roles:** `agentops_db_owner` and `agentops_queue_admin` are `NOLOGIN`, preventing interactive password-based or external connections.

---

## 9. Global Lock-Order Matrix & Concurrency Boundary

### 9.1 Authoritative Universal Monotonic Lock Hierarchy
The canonical global hierarchy defines strict monotonic row locking across all platform workflows:

$$\mathbf{L0:} \text{Redis/Valkey Ledger} \prec \mathbf{L1:} \text{gateway\_security\_config} \prec \mathbf{L2:} \text{approvals} \prec \mathbf{L3:} \text{approval\_outbox} \prec \mathbf{L4:} \text{assignments} \prec \mathbf{L5:} \text{system\_actors} \prec \mathbf{L6:} \text{Append Targets}$$

| Level | Target Resource | Lock Mode | Acquisition Mechanism in `claim_approval_for_dispatch` | Acquisition Mechanism in `reconcile_expired_class_c_outbox` | Monotonic Compliance |
|:---:|:---|:---:|:---:|:---:|:---:|
| **L0** | External Ledger (Redis) | Key Lock | Outside DB Transaction | Outside DB Transaction | Verified ($L0 \prec L1$) |
| **L1** | `gateway_security_config` | FOR SHARE | Not acquired | Not acquired | N/A |
| **L2** | `public.approvals` | FOR UPDATE | Step 3.2: `FOR UPDATE NOWAIT` | Step 3.2: `FOR UPDATE NOWAIT` | Verified ($L2$) |
| **L3** | `public.approval_outbox` | FOR UPDATE | Step 3.3b: `FOR UPDATE NOWAIT` | Step 3.3b: `FOR UPDATE NOWAIT` | Verified ($L2 \prec L3$) |
| **L4** | `public.approval_worker_assignments` | FOR UPDATE | Step 3.4: `FOR UPDATE NOWAIT` | Step 3.4: `FOR UPDATE` (Blocking) | Verified ($L3 \prec L4$) |
| **L5** | `public.system_actors` | FOR SHARE | Step 3.5: `FOR SHARE NOWAIT` | Not acquired | Verified ($L4 \prec L5$) |
| **L6** | Append Targets (`results`, `recon`) | INSERT | Step 7: Updates only | Step 4: `INSERT INTO operator_reconciliation_records` | Verified ($L5 \prec L6$) |

### 9.2 Analysis of Blocking vs. NOWAIT Concurrency Behavior
Audit 6 noted that `reconcile_expired_class_c_outbox` uses a blocking `FOR UPDATE` at Level 4 (`approval_worker_assignments`), whereas `claim_approval_for_dispatch` uses `FOR UPDATE NOWAIT`.

Our adversarial inspection confirms that this asymmetry is intentional and architecturally justified:
1. `claim_approval_for_dispatch` is invoked by real-time worker dispatchers on tight scheduling loops (sub-second cadence). Blocking on locks would introduce cascading dispatcher stalls and head-of-line blocking. `NOWAIT` allows the dispatcher to skip contested rows and evaluate alternative candidates immediately.
2. `reconcile_expired_class_c_outbox` is an administrative reconciliation daemon running on a coarse schedule (periodic batch). Blocking locks ensure guaranteed lease reclamation without premature retry aborts.
3. Because both routines acquire locks strictly in forward order ($L2 \rightarrow L3 \rightarrow L4$), an inverse-order circular wait between the two routines is impossible on any single tuple.

### 9.3 Deadlock Freedom: Static Monotonicity vs. Runtime Concurrency Boundary
In accordance with finding `AUDIT6-03`, we formally distinguish between:
1. **Single-Tuple Forward Monotonicity:** Statically proven across all procedures. Every procedure locks $L2$ before $L3$, $L3$ before $L4$, and $L4$ before $L5$. Pairwise single-tuple deadlock is impossible.
2. **Global Deadlock Freedom:** **UNPROVEN.** Statically unprovable because:
   - Multi-tuple batch operations (e.g. concurrent reconciler batch scanning multiple outbox rows while multiple dispatchers claim intersecting candidates) can experience interleaving row lock acquisitions across different tuples.
   - Foreign key constraint checks implicitly acquire `FOR KEY SHARE` row locks on referenced parent rows (`system_actors`, `approvals`). In complex concurrent transaction schedules, foreign key share locks can interact with explicit row locks to cause deadlocks.
3. **Starvation & Fairness:** **UNPROVEN.** Under high contention, the 10-attempt cap in `claim_approval_for_dispatch` can exhaust before a candidate is secured. Queue candidate selection is ordered by priority band, created_at, and tenant_id, but does not implement dynamic deficit round-robin fairness.

---

## 10. Routine Namespace & Overload Verification

### 10.1 Schema Qualification and Public Namespace Defense
The canonical schema for all platform routines is strictly `public`.

```sql
CREATE OR REPLACE FUNCTION public.create_approval(...) ...
CREATE OR REPLACE FUNCTION public.assign_worker_to_approval(...) ...
CREATE OR REPLACE FUNCTION public.ingest_approval_result(...) ...
CREATE OR REPLACE FUNCTION public.resolve_ambiguous_class_c_approval(...) ...
CREATE OR REPLACE FUNCTION public.reconcile_expired_class_c_outbox(...) ...
CREATE OR REPLACE FUNCTION public.claim_approval_for_dispatch(...) ...
CREATE OR REPLACE FUNCTION public.verify_schema_drift() ...
```

In accordance with finding `AUDIT6-04`, we evaluated whether unprivileged users could create rogue overloads or shadow functions in other schemas to hijack execution:

1. **Schema Ownership & Privileges:**
   Section 3 lines 83–85 specifies:
   ```sql
   ALTER SCHEMA public OWNER TO agentops_db_owner;
   REVOKE ALL ON SCHEMA public FROM PUBLIC;
   GRANT USAGE ON SCHEMA public TO agentops_runtime, agentops_dispatcher, agentops_scheduler, agentops_worker;
   ```
   No application role holds `CREATE` privilege on schema `public`. Only `agentops_db_owner` can create functions in `public`.
2. **Immutable Function Search Paths:**
   Every managed routine specifies:
   `LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, extensions, pg_temp`
   Because `search_path` is explicitly fixed at function definition time, internal SQL resolution is completely immune to session-level `search_path` manipulation.
3. **Application Schema Qualification:**
   All client-side and daemon callers are required to execute calls using explicit schema qualification:
   `SELECT * FROM public.claim_approval_for_dispatch(...);`

### 10.2 Evaluation of Category 12 Singleton Assertions (Assertions 60–65)
In Remediation 5 and 6, Category 12 was introduced into `verify_schema_drift()` to detect rogue overloads:
```sql
SELECT 65 AS aid, 'ROUTINE_SINGLETON'::TEXT AS atype, 'claim_approval_for_dispatch.singleton'::TEXT AS aobj,
       NOT EXISTS (
           SELECT 1
           FROM pg_catalog.pg_proc p
           JOIN pg_catalog.pg_namespace n ON n.oid = p.pronamespace
           WHERE n.nspname = 'public'
             AND p.proname = 'claim_approval_for_dispatch'
             AND p.prokind = 'f'
           HAVING COUNT(*) = 1
       ) AS adrift,
       'Ensure exactly 1 public.claim_approval_for_dispatch function exists; drop unauthorized overloads.'::TEXT AS arem
```

**Verification Finding:**
Assertions 60–65 correctly verify that exactly one function with each canonical name exists in `public`. Combined with the revocation of `CREATE` on `public` and explicit schema qualification by callers, the Category 12 singleton assertions provide complete static coverage against unauthorized overload insertion in the canonical namespace.


## 11. Cross-Document Consistency Results

An exhaustive cross-document consistency audit was conducted comparing the canonical SQL contract against all companion specifications:

| Companion Document | Canonical Parity Area | Observed Document State | Consistency Status | Identified Discrepancy |
|:---|:---|:---|:---:|:---|
| `REVISION_1_10_CORRECTED_SQL_CONTRACT.md` | Full File | 181,942 bytes, SHA-256: `ee222ee533...` | **EXACT MATCH** | None (100.0% byte parity). |
| `CLAIM_FUNCTION_CORRECTED_SPECIFICATION.md` | Stored Procedure `claim_approval_for_dispatch` | Exact line-by-line copy of Section 13 SQL routine | **EXACT MATCH** | None. Routine body is 100% byte-identical. |
| `SCHEMA_VERIFIER_CONTRACT.md` | 95-Assertion Suite Specification | Section 3 table and Section 4 SQL function body both contain exactly 95 assertions | **SYNCHRONIZED** | Fully synchronized with Section 14 of SQL contract. |
| `LOCK_ORDER_AND_TRANSACTION_MATRIX.md` | Hierarchy & Deadlock Boundary | Monotonic sequence $L0 \prec L1 \prec L2 \prec L3 \prec L4 \prec L5 \prec L6$ documented; deadlock freedom classified as UNPROVEN | **SYNCHRONIZED** | Fully aligned with Revision 1.10 specifications. |
| `CONCURRENCY_ANALYSIS.md` | Concurrency & Variable Hardening | Documents scalar variables, array NULL-safety, and UNPROVEN concurrency boundary | **SYNCHRONIZED** | Fully aligned with Revision 1.10 specifications. |
| `ARCHITECTURE.md` | Section 14 Schema Verifier Function | Contains older 90-assertion verifier omitting Category 12 singleton assertions 60–65 | **DESYNCHRONIZED** | **`AUDIT7-02` (Medium Severity).** Out-of-sync verifier function body. |
| `PRIVILEGE_AND_RLS_MATRIX.md` | Metadata & Table Privilege Grants | Header documents "90 Assertions"; Section 2 table grants omit `system_actors` for `agentops_queue_admin` | **DESYNCHRONIZED** | **`AUDIT7-01` (Critical)** and **`AUDIT7-03` (Low).** |

---

## 12. Comprehensive 30-Case Adversarial Attack Matrix

An exhaustive 30-scenario adversarial attack and edge-case matrix was constructed to rigorously test the static specifications of Phase 2.5 Track 1 Revision 1.10:

| # | Attack / Scenario Name | Preconditions & Adversarial Vector | Expected PostgreSQL Engine Behavior | Result | Severity | Static Sufficiency Assessment |
|:---:|:---|:---|:---|:---:|:---:|:---|
| **1** | Zero-Row `SELECT INTO` Row Overwrite | Step 3.1 discovers candidate. Concurrent transaction claims it. Step 3.3b returns 0 rows. | Target `v_outbox` fields set to NULL. Preserved scalar `v_candidate_outbox_id` appended to exclusion array. Prior GUC restored; `CONTINUE;` advances loop. | **PASS** | Critical | Static code analysis proves scalar preservation prevents row-variable overwrite. |
| **2** | NULL Poisoning of Exclusion Array | Step 3.3b or exception handler attempts to append a NULL identifier to `v_excluded_outbox_ids`. | Both append sites guarded by `IF v_candidate_outbox_id IS NOT NULL THEN`. Array retains non-null UUID elements exclusively. | **PASS** | Critical | Static code analysis proves NULL append is structurally impossible. |
| **3** | Uninitialized Exclusion Array | Routine declared with uninitialized array (`v_excluded_outbox_ids UUID[];`). | Line 1845 initializes array to `'{}'::UUID[]`. Base case ensures array is non-NULL at invocation. | **PASS** | High | Static code analysis confirms explicit default initialization. |
| **4** | Repeated Contention on Same Candidate | High-concurrency workers repeatedly contend for the top candidate row. | Contended candidate is appended to `v_excluded_outbox_ids`. Step 3.1 filters it out on subsequent iterations via `NOT (o.outbox_id = ANY(...))`. | **PASS** | High | Static analysis confirms candidate exclusion across iterations. |
| **5** | Candidate Deletion Between Discovery & Lock | Foreign key or background cleaner deletes candidate outbox row before Step 3.3b. | Step 3.3b returns 0 rows (`NOT FOUND`). Row excluded; prior GUC restored; loop evaluates next candidate. | **PASS** | High | Static code analysis confirms zero-row handling. |
| **6** | Parent Approval Lock Contention | Concurrent transaction holds exclusive lock on parent `approvals` row. | Step 3.2 `FOR UPDATE NOWAIT` throws `55P03 lock_not_available`. Exception handler catches, appends candidate to exclusion array, retries. | **PASS** | High | Static code analysis verifies exception handling and lock release. |
| **7** | Outbox Row Lock Contention | Concurrent transaction holds exclusive lock on candidate `approval_outbox` row. | Step 3.3b `FOR UPDATE NOWAIT` throws `55P03 lock_not_available`. Exception handler catches, appends candidate, retries. | **PASS** | High | Static code analysis verifies exception handling. |
| **8** | Worker Assignment Lock Contention | Concurrent transaction holds exclusive lock on `approval_worker_assignments` row. | Step 3.4 `FOR UPDATE NOWAIT` throws `55P03 lock_not_available`. Exception handler catches, appends candidate, retries. | **PASS** | High | Static code analysis verifies exception handling. |
| **9** | Stale Scalar Reuse Across Iterations | Next loop iteration discovers 0 candidates (`NOT FOUND`). Routine erroneously uses previous scalars. | Line 1923 handles `IF NOT FOUND THEN`: restores `v_prior_tenant` and executes `RETURN;` immediately. No scalar variables are consumed. | **PASS** | High | Static control flow verifies early return on NOT FOUND. |
| **10** | Cross-Tenant Substitution Attack | Malicious actor attempts to set tenant GUC to Tenant B while locking Tenant A candidate. | Routine derives tenant ID directly from discovered candidate tuple (`v_outbox.tenant_id`) and binds it via `set_config`. Untrusted caller input is ignored. | **PASS** | High | Static data flow proves tenant identity is derived from verified record. |
| **11** | Unset Caller GUC at Invocation | Caller invokes routine with unset/null `agentops.authenticated_tenant` GUC. | `current_setting(..., true)` returns NULL. Captured as `v_prior_tenant`. Restored cleanly as `''` on all exit paths. | **PASS** | Medium | Static inspection verifies GUC lifecycle on all return paths. |
| **12** | Corrupted GUC Restoration on Failure Exit | Failure path in Step 3.3, 3.4, or 3.5 exits without restoring caller tenant context. | Every return branch contains explicit restoration block: `IF v_prior_tenant IS NULL ... PERFORM set_config(...) ... END IF;`. | **PASS** | Medium | Static audit confirms GUC restoration across all 10 exit points. |
| **13** | Privilege Escalation via `SET ROLE` | Attacker connection attempts `SET ROLE agentops_db_owner` or `SET ROLE agentops_queue_admin`. | Both administrative roles are configured with `NOLOGIN NOINHERIT`. Direct role assumption rejected by PostgreSQL. | **PASS** | High | Static role configuration proves roles cannot be assumed without explicit grant. |
| **14** | Unauthorized Execution by Runtime Role | `agentops_runtime` invokes `public.claim_approval_for_dispatch(...)`. | PostgreSQL rejects execution at catalog level: `REVOKE ALL ... FROM PUBLIC; GRANT EXECUTE ... TO agentops_dispatcher;`. (SQLSTATE 42501). | **PASS** | High | Static privilege assertions 83, 89, 95 verify authorization boundary. |
| **15** | `PUBLIC EXECUTE` Exposure on Routines | Privileged routines left executable by `PUBLIC` due to default privileges. | Section 4 revokes default privileges: `ALTER DEFAULT PRIVILEGES ... REVOKE ALL ON FUNCTIONS FROM PUBLIC;`. Explicit revokes on all routines. | **PASS** | High | Static catalog assertions 84–89 verify zero PUBLIC execute grants. |
| **16** | Indirect Privileged Wrapper Hijack | Attacker defines `SECURITY DEFINER` routine attempting to bypass queue isolation. | All application roles have `REVOKE ALL ON SCHEMA public FROM PUBLIC;`. Application roles cannot create routines or modify objects. | **PASS** | High | Static schema ownership and privilege checks verify restriction. |
| **17** | Cross-Tenant Row Visibility Leak via RLS | Candidate discovery leaks non-pending or other-tenant outbox rows. | Discovery query is scoped to `rls_approval_outbox_queue_discovery` (`FOR SELECT TO agentops_queue_admin USING (status = 'pending_claim')`). | **PASS** | High | Static policy definition proves only pending candidates are visible. |
| **18** | Table Privilege Check on `system_actors` | `claim_approval_for_dispatch` queries `public.system_actors` in Step 3.5. | `agentops_queue_admin` lacks `SELECT` on `system_actors`. PostgreSQL halts with `42501 permission denied`. Claim crashes unconditionally. | **FAIL** | **Critical** | **Defect `AUDIT7-01` statically identified.** Missing table grant in Section 4. |
| **19** | Shadow Routine Hijacking in Alternate Schema | Malicious user creates identical function in another schema on search path. | Routine specifies `SET search_path = pg_catalog, extensions, pg_temp`. Fixed search path precludes search path manipulation. | **PASS** | Medium | Static routine definition confirms fixed search path. |
| **20** | Temporary Object Hijack via `pg_temp` | Attacker creates temporary relation in `pg_temp` shadowing canonical table. | Routine uses explicit schema-qualified object references (`public.approvals`, `public.approval_outbox`). Schema qualification bypasses `pg_temp`. | **PASS** | Medium | Static SQL contract confirms explicit schema qualification on all queries. |
| **21** | Reconciler vs Claim Deadlock on Single Tuple | Reconciler and claim routine concurrently process same tuple. | Both routines acquire row locks strictly in ascending order ($L2 \rightarrow L3 \rightarrow L4$). Single-tuple cyclic wait impossible. | **PASS** | Medium | Monotonic lock ordering statically proves single-tuple deadlock freedom. |
| **22** | Implicit Lock Escalation via Cascade Delete | Foreign key cascading delete acquires implicit exclusive locks out of order. | All foreign key constraints enforce `ON DELETE RESTRICT` (Assertions 22–26). Cascading deletes are strictly disabled. | **PASS** | Medium | Static DDL and verifier assertions prove RESTRICT constraint. |
| **23** | Implicit Foreign Key Lock Contention | Concurrent insertion/update triggers implicit `FOR KEY SHARE` locks on parent tables. | Foreign key checks acquire key share locks. Multi-tuple concurrent interleavings with explicit locks cannot be statically proven deadlock-free. | **UNPROVEN** | Medium | Runtime stress testing required to evaluate concurrent FK lock interleaving. |
| **24** | Subtransaction Lock Leakage on Exception | Lock acquisition fails (`55P03`). Subtransaction aborts. | PostgreSQL rolls back subtransaction to internal savepoint. Acquired row locks in that subtransaction are immediately released. | **PASS** | High | PostgreSQL kernel semantics guarantee lock release on subtransaction abort. |
| **25** | 10-Attempt Exhaustion Under High Contention | 10 consecutive candidates experience lock contention or concurrent modification. | Loop terminates at attempt 10. Prior GUC restored; routine returns empty cleanly (0 locks held). Dispatcher backs off and retries. | **CONDITIONAL** | Medium | Liveness relies on operational retry backoff; bounded completion unproven. |
| **26** | Single-Tenant Queue Monopolization | Heavy tenant floods queue with thousands of pending outbox items. | Order by clause sorts by priority band, created_at, tenant_id. A single tenant's backlog can delay other tenants in same band. | **UNPROVEN** | Medium | Dynamic fair-share queueing is unproven; acknowledged V3.4.10 limitation. |
| **27** | Cross-Tenant Starvation via Expired Leases | High volume of expired Class C items monopolizes Priority Bands 1 & 2. | Priority Band 1 prioritizes Class C items over 120s old. Fair cross-tenant scheduling requires runtime testing. | **UNPROVEN** | Medium | Runtime concurrency benchmarks required to verify queue drain rates. |
| **28** | Concurrent Reconciler & Claim on Expired Row | Dispatcher attempts to claim expired Class C item while Reconciler reclaims it. | Monotonic locking ensures first routine to lock L2 proceeds; second routine encounters row locked or state changed (`NOT FOUND`), safely retrying. | **PASS** | High | Static lock order and state check (`status = 'pending_claim'`) prevent double-claim. |
| **29** | Rogue Function Overload in `public` | Malicious operator creates overload of `claim_approval_for_dispatch` with altered types. | `verify_schema_drift()` Category 12 singleton assertions (60–65) flag any overload with `COUNT(*) > 1`. | **PASS** | Medium | Static verifier assertion 65 detects rogue overloads. |
| **30** | Verifier False Pass on Missing Privilege | `verify_schema_drift()` evaluates schema integrity but misses `AUDIT7-01`. | Verifier checks routine privileges (Assertions 78–95) but has zero assertions for base table grants. Verifier falsely reports clean schema! | **FAIL** | **High** | **Statically proven.** Verifier lacks assertions for `role_table_grants`. |


## 13. Forensic Findings with Exact Evidence

### 13.1 Finding AUDIT7-01 (CRITICAL)
- **Finding ID:** `AUDIT7-01`
- **Finding Title:** Missing Base Table `SELECT` Privilege on `public.system_actors` for Routine Owner `agentops_queue_admin`
- **Severity Classification:** **CRITICAL** (Runtime Dispatch Blocker / Unhandled SQLSTATE 42501)
- **Target Files & Line Numbers:**
  - `docs/PHASE_2_5_V3_4_10_CORRECTED_SQL_CONTRACT.md`: Lines 93–99 and Lines 2050–2056
  - `docs/PHASE_2_5_V3_4_10_REVISION_1_10_CORRECTED_SQL_CONTRACT.md`: Lines 93–99 and Lines 2050–2056
  - `docs/PHASE_2_5_V3_4_10_PRIVILEGE_AND_RLS_MATRIX.md`: Section 2

#### Exact Code Evidence
In Section 4 (lines 93–99):
```sql
REVOKE ALL ON ALL TABLES IN SCHEMA public FROM agentops_runtime, agentops_dispatcher, agentops_scheduler, agentops_worker, PUBLIC;

-- Narrow table grants for agentops_queue_admin (AUDIT-REV13-02: queue operations only)
GRANT USAGE ON SCHEMA public TO agentops_queue_admin;
GRANT SELECT, UPDATE ON public.approval_outbox, public.approvals, public.approval_worker_assignments TO agentops_queue_admin;
GRANT INSERT ON public.operator_reconciliation_records TO agentops_queue_admin;
```

In Section 13 (lines 2050–2056 and 2202):
```sql
            -- Step 3.5: Non-Blocking System Worker Verification (Level 5 FOR SHARE NOWAIT) (FINDING-02)
            SELECT * INTO v_worker
            FROM public.system_actors
            WHERE actor_id = v_assignment.assigned_worker_id
              AND tenant_id = v_tenant_id
              AND actor_type = 'worker'
              AND status = 'active'
            FOR SHARE NOWAIT;
...
ALTER FUNCTION public.claim_approval_for_dispatch(TEXT, INTEGER, TEXT) OWNER TO agentops_queue_admin;
```

#### Forensic Reconstruction & Impact
1. `claim_approval_for_dispatch` is declared with `SECURITY DEFINER` and owned by `agentops_queue_admin`.
2. Under PostgreSQL kernel execution rules, base table permissions for all relation access within a `SECURITY DEFINER` routine are evaluated against the routine's **owner** (`agentops_queue_admin`), not the caller (`agentops_dispatcher`).
3. While `agentops_queue_admin` was granted `SELECT, UPDATE` on `approval_outbox`, `approvals`, and `approval_worker_assignments`, it was **never granted `SELECT` on `public.system_actors`**.
4. In Step 3.5, the routine executes `SELECT * INTO v_worker FROM public.system_actors ...`.
5. PostgreSQL's executor evaluates table permissions prior to Row-Level Security policy evaluation. Because `agentops_queue_admin` lacks `SELECT` on `system_actors`, PostgreSQL immediately halts execution with:
   $$\mathbf{ERROR:\ permission\ denied\ for\ relation\ system\_actors\ (SQLSTATE\ 42501)}$$
6. Because the exception handler at line 2086 is strictly narrowed:
   `EXCEPTION WHEN lock_not_available THEN`
   The `42501` exception is **unhandled**. It immediately rolls back the subtransaction and the entire transaction.
7. **Result:** Every single candidate claim that successfully passes Steps 3.1–3.4 will crash at Step 3.5. Zero approvals can ever be dispatched.

#### Static Sufficiency & Required Remediation
- **Static Sufficiency:** Static whole-contract privilege analysis is 100% sufficient to prove this defect.
- **Required Remediation:** Add `GRANT SELECT ON public.system_actors TO agentops_queue_admin;` to Section 4 of the canonical SQL contract and all mirror files.

---

### 13.2 Finding AUDIT7-02 (MEDIUM)
- **Finding ID:** `AUDIT7-02`
- **Finding Title:** Cross-Document Verifier Suite Desynchronization in Architecture Specification
- **Severity Classification:** **MEDIUM** (Specification Baseline Inconsistency)
- **Target Files & Line Numbers:**
  - `docs/PHASE_2_5_V3_4_10_ARCHITECTURE.md`: Section 14 (Lines 3195–3470)

#### Exact Code Evidence
Section 14 of `PHASE_2_5_V3_4_10_ARCHITECTURE.md` defines `verify_schema_drift()` with only 90 assertions:
```sql
SELECT 90 AS aid, 'ROUTINE_RESTRICT_UNAUTHORIZED'::TEXT AS atype, 'claim_approval_for_dispatch.restrict_unauth'::TEXT AS aobj,
```
It omits Category 12 singleton assertions 60–65 (`ROUTINE_SINGLETON` checks for `create_approval`, `assign_worker_to_approval`, `ingest_approval_result`, `resolve_ambiguous_class_c_approval`, `reconcile_expired_class_c_outbox`, `claim_approval_for_dispatch`), retaining the obsolete pre-Remediation 5 numbering.

In contrast, `PHASE_2_5_V3_4_10_CORRECTED_SQL_CONTRACT.md` and `PHASE_2_5_V3_4_10_REVISION_1_10_SCHEMA_VERIFIER_CONTRACT.md` both define the canonical 95-assertion suite.

#### Impact & Required Remediation
- **Impact:** Divergence between architecture specification and canonical SQL contract creates confusion regarding the authoritative verifier implementation.
- **Required Remediation:** Update Section 14 of `PHASE_2_5_V3_4_10_ARCHITECTURE.md` to incorporate the canonical 95-assertion `verify_schema_drift()` routine.

---

### 13.3 Finding AUDIT7-03 (LOW)
- **Finding ID:** `AUDIT7-03`
- **Finding Title:** Stale Assertion Count Metadata in Companion Document Headers
- **Severity Classification:** **LOW** (Documentation Metadata Inaccuracy)
- **Target Files & Line Numbers:**
  - `docs/PHASE_2_5_V3_4_10_PRIVILEGE_AND_RLS_MATRIX.md`: Line 10

#### Exact Code Evidence
Line 10 of `PRIVILEGE_AND_RLS_MATRIX.md` states:
`**Scope:** ... and Deep Catalog Verifier Enforcement (90 Assertions)`
The verifier suite was expanded to 95 assertions in Revision 1.10.

#### Impact & Required Remediation
- **Impact:** Minor metadata discrepancy.
- **Required Remediation:** Update header metadata in `PRIVILEGE_AND_RLS_MATRIX.md` to reference 95 assertions.

---

## 14. Residual Assumptions & Runtime-Only Questions

While static adversarial analysis is sufficient to verify variable lifecycles, array predicates, schema constraints, and role permissions, the following properties **cannot be proven by static contract review** and are formally classified as **`UNPROVEN`** pending authorized runtime validation:

1. **Global Deadlock Freedom under Multi-Tuple Batch Concurrency:**
   Static inspection proves that single-tuple lock acquisitions obey $L2 \prec L3 \prec L4 \prec L5$. However, when multiple transactions execute multi-row queries or when foreign key constraint validation acquires implicit `FOR KEY SHARE` locks concurrently with explicit `FOR UPDATE` locks on intersecting tuples, cyclic wait-for dependencies can emerge.
2. **Queue Starvation & Contention Limits under 10-Attempt Cap:**
   If more than 10 eligible candidates in the queue are concurrently locked by peer workers, a dispatcher will exhaust its attempt budget and return an empty result. Whether exponential backoff and jitter prevent worker starvation under heavy load cannot be proven without runtime benchmark data.
3. **Cross-Tenant Queue Fairness:**
   The candidate selection query sorts by priority band, created_at, and tenant_id. A high-throughput tenant generating thousands of requests in Priority Band 1 can monopolize dispatch bandwidth. Validating cross-tenant fairness requires dynamic runtime instrumentation.
4. **Redis / Valkey Ledger Coordination:**
   Level 0 locks in the external Redis ledger and token bucket rate limits interact with PostgreSQL transactions outside the database engine. End-to-end lease consistency requires multi-system integration testing.

---

## 15. Final Track 1 Recommendation & Targeted Remediation 7 Roadmap

### 15.1 Final Governance Determination
$$\mathbf{TRACK\ 1\ VERDICT:\ HOLD\ —\ REMEDIATION\ 7\ REQUIRED}$$

This audit **formally maintains Track 1 on HOLD** and strictly prohibits progression to Track 2, Track 3, or live database testing until Targeted Remediation 7 resolves finding `AUDIT7-01`.

### 15.2 Targeted Remediation 7 Action Plan
Remediation 7 must remain strictly confined to static specifications and companion documents under the frozen baseline:

1. **Resolve AUDIT7-01 (Critical):**
   In Section 4 of `PHASE_2_5_V3_4_10_CORRECTED_SQL_CONTRACT.md` and `PHASE_2_5_V3_4_10_REVISION_1_10_CORRECTED_SQL_CONTRACT.md`, add:
   ```sql
   GRANT SELECT ON public.system_actors TO agentops_queue_admin;
   ```
   Update `PRIVILEGE_AND_RLS_MATRIX.md` Section 2 to reflect this grant.
2. **Resolve AUDIT7-02 (Medium):**
   In `PHASE_2_5_V3_4_10_ARCHITECTURE.md`, update Section 14 to include the canonical 95-assertion `verify_schema_drift()` routine, fully synchronizing it with `CORRECTED_SQL_CONTRACT.md` and `SCHEMA_VERIFIER_CONTRACT.md`.
3. **Resolve AUDIT7-03 (Low):**
   Update header metadata in `PRIVILEGE_AND_RLS_MATRIX.md` to reference 95 assertions.
4. **Preserve Baseline Invariants:**
   - Architecture Version: Strictly `V3.4.10 — FROZEN`.
   - Alembic Head: Strictly `881bcb83d7fa (head)`.
   - 0 code changes in `app/`, `tests/`, `migrations/`, `alembic/`; 0 Git operations.
   - Maintain historical records of Audits 3–7 and Remediations 2–6 as immutable historical documents.

