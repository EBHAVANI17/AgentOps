# AgentOps Phase 2.5 — V3.4.10 Revision 1.10
# Independent Adversarial Audit 6 — Post-Remediation 5 Master Audit Report

**Audit ID:** `AGENTOPS-PHASE-2.5-TRACK-1-AUDIT-06`  
**Target:** V3.4.10 Revision 1.10 — Post-Targeted Remediation 5 Baseline  
**Audit Date:** 20 November 2026  
**Auditor Classification:** Independent, Adversarial, Static Specification and PostgreSQL Kernel Contract Audit  
**Required Deliverable:** `docs/PHASE_2_5_V3_4_10_REVISION_1_10_INDEPENDENT_AUDIT_6.md`  
**Current Governance Decision:** **`TRACK 1: HOLD — REMEDIATION 6 REQUIRED`**  

---

## 1. Executive Verdict & Core Determinations

### 1.1 Final Audit Determination
$$\mathbf{TRACK\ 1\ GATE:\ HOLD\ —\ REMEDIATION\ 6\ REQUIRED}$$

$$\mathbf{TRACK\ 2\ GATE:\ BLOCKED}$$

$$\mathbf{TRACK\ 3\ GATE:\ BLOCKED}$$

$$\mathbf{POSTGRESQL\ TEST\ HARNESS:\ NOT\ AUTHORIZED}$$

$$\mathbf{REDIS\ /\ VALKEY\ HARNESS:\ NOT\ AUTHORIZED}$$

$$\mathbf{ARCHITECTURE\ VERSION:\ V3.4.10\ —\ FROZEN}$$

$$\mathbf{FROZEN\ ALEMBIC\ BASELINE:\ 881bcb83d7fa\ (head)}$$

This independent adversarial examination **rejects Track 1 approval** for Revision 1.10 following Targeted Remediation 5.

While Targeted Remediation 5 successfully resolved the structural RLS row-locking failure identified in Audit 5 (where `SELECT ... FOR UPDATE` evaluated tenant-scoped `UPDATE` policies against an unpopulated tenant context) via a two-stage discovery mechanism, and correctly eliminated the dead partial index `idx_operator_reconciliation_unresolved` while documenting the permanent retention invariant, **adversarial forensic reconstruction reveals a critical runtime-breaking defect in the PL/pgSQL variable management of the revised claim function**, accompanied by a critical architectural misclassification of the tenant trust boundary:

1. **Critical Defect — PL/pgSQL Row Variable Overwrite & Exclusion Array Corruption (`AUDIT6-01`, Critical Severity):** In Section 13 `claim_approval_for_dispatch`, Step 3.1 discovers a candidate record into `v_outbox`. In Step 3.3b, the function executes a second query into the same variable: `SELECT * INTO v_outbox FROM public.approval_outbox o WHERE o.outbox_id = v_outbox.outbox_id AND o.tenant_id = v_tenant_id AND o.status = 'pending_claim' FOR UPDATE NOWAIT;`. Under official PostgreSQL specification (Documentation Section 43.5.3), when `SELECT INTO` returns zero rows (e.g. if another worker claimed the candidate or its status transitioned concurrently), PL/pgSQL assigns `NULL` to every attribute of target variable `v_outbox`. When line 1994 subsequently executes `v_excluded_outbox_ids := array_append(v_excluded_outbox_ids, v_outbox.outbox_id);`, it appends `NULL` to `v_excluded_outbox_ids`! In all subsequent loop iterations, Step 3.1 filters using `AND (v_excluded_outbox_ids = '{}' OR o.outbox_id != ALL(v_excluded_outbox_ids))`. Under SQL ternary boolean logic, `o.outbox_id != ALL(ARRAY[NULL::UUID])` evaluates to `NULL` (falsy) for every tuple in the relation! Consequently, candidate discovery returns 0 rows, and the function immediately exits at line 1919 (`IF NOT FOUND THEN RETURN;`). **A single candidate race or status modification completely aborts the 10-attempt retry loop and wedges the dispatcher.**
2. **High Severity — Tenant Trust Boundary & GUC Authorization Mismatch (`AUDIT6-02`, High Severity):** The documentation and source code describe `agentops.authenticated_tenant` as an "authenticated tenant context". This is an architectural misnomer. The tenant context is derived from an untrusted queue tuple discovered across tenants by `agentops_queue_admin` (`SECURITY DEFINER`), not authenticated from the caller's identity (which is `agentops_dispatcher`). The trust boundary relies entirely on the internal privilege perimeter: caller authentication (`SESSION_USER = 'agentops_dispatcher'`), non-login role isolation (`agentops_queue_admin`), zero direct table grants to application roles, transaction-local scoping, and exit restoration. It is a **service-selected tenant context**, authorized by the dispatcher daemon's trusted platform role boundary, not an authenticated tenant credential.
3. **Medium Severity — Asymmetric Locking and Concurrency Boundary (`AUDIT6-03`, Medium Severity):** While `claim_approval_for_dispatch` and `reconcile_expired_class_c_outbox` strictly respect the monotonic forward locking hierarchy (L2 $\prec$ L3 $\prec$ L4 $\prec$ L5 $\prec$ L6), `reconcile_expired_class_c_outbox` employs blocking `FOR UPDATE` at Level 4 (`approval_worker_assignments`), whereas `claim_approval_for_dispatch` uses `FOR UPDATE NOWAIT`. Additionally, foreign key constraints introduce implicit `FOR KEY SHARE` locks on parent tables. While static analysis confirms the absence of inverse pairwise lock acquisitions, global deadlock freedom under arbitrary concurrent interleavings remains an **UNPROVEN** runtime concurrency property.
4. **Medium Severity — Routine Overload Detection Limited to Public Schema (`AUDIT6-04`, Medium Severity):** In Section 14 `verify_schema_drift`, Category 12 singleton assertions (`Assertions 60–65`) query `pg_proc` strictly filtering by `n.nspname = 'public'`. An unexpected or malicious overload placed in schema `extensions` or an unmanaged tenant schema will not trigger drift detection. Defense-in-depth relies on the routines' fixed `search_path = pg_catalog, extensions, pg_temp` protecting internal calls, but caller-side routine invocation remains vulnerable to shadowing if caller search paths are unhardened.

### 1.2 Track Gate & Execution Boundaries
| Boundary / Gate | Authorized State | Audit Determination | Compliance Status |
| :--- | :--- | :--- | :--- |
| **Track 1 Approval Gate** | `HOLD` | **`HOLD — REMEDIATION 6 REQUIRED`** | **COMPLIANT (Zero self-approval)** |
| **Track 2 Implementation Gate** | `BLOCKED` | **`BLOCKED`** | **COMPLIANT (Strict block preserved)** |
| **Track 3 Production Gate** | `BLOCKED` | **`BLOCKED`** | **COMPLIANT (Strict block preserved)** |
| **PostgreSQL Test Harness** | `NOT AUTHORIZED` | `NOT AUTHORIZED` | **COMPLIANT (Zero live connections)** |
| **Redis / Valkey Test Harness** | `NOT AUTHORIZED` | `NOT AUTHORIZED` | **COMPLIANT (Zero live connections)** |
| **Alembic Baseline** | `881bcb83d7fa (head)` | `881bcb83d7fa (head)` | **COMPLIANT (Zero migration drift)** |
| **Architecture Version** | `V3.4.10 — FROZEN` | `V3.4.10 — FROZEN` | **COMPLIANT (Zero version bump)** |
| **Codebase Modifications** | None (`app/`, `tests/`) | 0 files modified | **COMPLIANT (Static contract review)** |
| **Git Operations** | None | 0 operations | **COMPLIANT (Working tree unchanged)** |

---

## 2. Governance & Baseline Verification

### 2.1 Workspace & Repository Baseline Verification
In strict accordance with the Master Audit Commission constraints:
- **Architecture Version:** Confirmed strictly at `V3.4.10 — FROZEN`. No version bump to V3.4.11 or higher has occurred or been proposed.
- **Alembic Migration Head:** Confirmed strictly at `881bcb83d7fa (head)`. No migration scripts have been added, modified, or staged in `alembic/` or `migrations/`.
- **Application Code Integrity:** Verified zero modifications across `app/`, `agentops/`, and `tests/`.
- **Git State:** Static inspection confirms zero commits, branches, stashes, or Git mutations were initiated.
- **Live Infrastructure Isolation:** PostgreSQL and Redis/Valkey harnesses remain completely unauthorized; zero live queries, DDL, DML, or container instances have been spawned.

### 2.2 Independent Audit Integrity
This examination was executed with strict adversarial independence:
- No claims made in `PHASE_2_5_V3_4_10_REVISION_1_10_TARGETED_REMEDIATION_5_REPORT.md` were accepted on authority.
- The two-stage query protocol, PL/pgSQL variable lifecycles, array expressions, and catalog assertions were reconstructed directly from the canonical SQL contract.
- All prior audit reports (Audits 3–5) and remediation reports (Remediations 2–5) have been preserved in their entirety as immutable historical audit evidence.

---

## 3. Authoritative Source Inventory & Document Parity

### 3.1 Primary Document Manifest
The 10 primary contract and analysis documents were independently located, inspected, and hashed:

| Canonical Corrected SQL Contract | `PHASE_2_5_V3_4_10_CORRECTED_SQL_CONTRACT.md` | 184,148 bytes | `d1c62c4f5c1ab9513a72f6ff04f7a3b32b820c3e155abe6304bdcf31b4e6e16c` |
| Revision 1.10 SQL Contract Mirror | `PHASE_2_5_V3_4_10_REVISION_1_10_CORRECTED_SQL_CONTRACT.md` | 184,148 bytes | `d1c62c4f5c1ab9513a72f6ff04f7a3b32b820c3e155abe6304bdcf31b4e6e16c` |
| Architecture Specification (V3.4.10) | `PHASE_2_5_V3_4_10_ARCHITECTURE.md` | 264,107 bytes | `c2b8116bdc1fcef5995f3613adb8f4a09f5413295827ad5fb7c5073f63ea0928` |
| Schema Verifier Contract (95 Assertions) | `PHASE_2_5_V3_4_10_REVISION_1_10_SCHEMA_VERIFIER_CONTRACT.md` | 96,015 bytes | `70f4872014bf74124f4693bb940dc01a2eba64b8e76685cca58079b13b49c09f` |
| Privilege and RLS Matrix | `PHASE_2_5_V3_4_10_PRIVILEGE_AND_RLS_MATRIX.md` | 11,709 bytes | `67a81b52e3fc3ddcc0369bc458d4ea493203cc91928657e120c29c274947874e` |
| Claim Function Corrected Specification | `PHASE_2_5_V3_4_10_REVISION_1_10_CLAIM_FUNCTION_CORRECTED_SPECIFICATION.md` | 39,020 bytes | `2c36bfd1571ff19e62aae9b8b51dbd1fa2a53ec6642afc63f04edbaeead65902` |
| Universal Lock Order & Transaction Matrix | `PHASE_2_5_V3_4_10_LOCK_ORDER_AND_TRANSACTION_MATRIX.md` | 15,276 bytes | `1d1c13e3db6076fdff66f80f89a050d95f5deb6597957903c2e9e3905c452feb` |
| Concurrency & Race Condition Analysis | `PHASE_2_5_V3_4_10_REVISION_1_10_CONCURRENCY_ANALYSIS.md` | 35,115 bytes | `294de95891c1453053560b945c17ee0b46de543e34531aaf91b4a1446fbe54f8` |
| Independent Adversarial Audit 5 Report | `PHASE_2_5_V3_4_10_REVISION_1_10_INDEPENDENT_AUDIT_5.md` | 41,428 bytes | `80077a60da192bd62875bdfa181ed435de9ee3439c85a09b77abdcb6c0c21d9f` |
| Targeted Remediation 5 Report | `PHASE_2_5_V3_4_10_REVISION_1_10_TARGETED_REMEDIATION_5_REPORT.md` | 33,081 bytes | `fb0ee62c216181a4c986bac0119f617679d209c547320df2675407a146ff2af2` |

### 3.2 Canonical Contract vs Mirror Parity Verification
An independent binary and cryptographic verification was performed between the authoritative source and its distribution mirror:
- **Source:** `docs/PHASE_2_5_V3_4_10_CORRECTED_SQL_CONTRACT.md`
- **Mirror:** `docs/PHASE_2_5_V3_4_10_REVISION_1_10_CORRECTED_SQL_CONTRACT.md`
- **Byte Count Parity:** 184,148 bytes $\equiv$ 184,148 bytes.
- **SHA-256 Checksum:** `d1c62c4f5c1ab9513a72f6ff04f7a3b32b820c3e155abe6304bdcf31b4e6e16c` $\equiv$ `d1c62c4f5c1ab9513a72f6ff04f7a3b32b820c3e155abe6304bdcf31b4e6e16c`.
- **Conclusion:** 100.0% byte-for-byte exact equality confirmed.

---

## 4. Remediation 5 Scorecard & Forensic Evaluation

An itemized adversarial scorecard was constructed to evaluate the specific claims asserted in the Targeted Remediation 5 Report:

| Remediation Item / Claim | Audit 5 Finding Reference | Remediation 5 Claimed Action | Audit 6 Independent Verification | Scorecard Result |
| :--- | :--- | :--- | :--- | :--- |
| **Two-Stage Queue Claim Protocol** | `AUDIT-REV110-02` / `REM5-CRIT` | Decoupled candidate discovery (plain `SELECT`) from tenant locking (`SELECT ... FOR UPDATE NOWAIT`) | Successfully avoids applying `UPDATE` RLS policies during candidate discovery. **HOWEVER**, reuse of `v_outbox` row variable corrupts the retry exclusion array upon race conditions (`AUDIT6-01`). | **PARTIAL / CRITICAL DEFECT** |
| **Removal of Dead Partial Index** | `AUDIT5-01` | Completely purged `idx_operator_reconciliation_unresolved` from Section 5.9 and removed former Assertion 27 | Verified completely removed from Section 5.9 DDL. Schema verifier re-indexed to 95 assertions. Verified that CHECK constraint `chk_resolution_decision` rendered former predicate impossible. | **VERIFIED & ACCEPTED** |
| **Permanent Retention Documentation** | `AUDIT5-02` | Documented permanent retention invariant and recorded unresolved lifecycle decisions as production dependencies | Verified formally recorded in Section 3.2 of `ARCHITECTURE.md`. Clarified that immutable append-only triggers and `RESTRICT` FKs create operational barriers requiring production policy. | **VERIFIED & ACCEPTED** |
| **Verifier Routine Singleton Checks** | `AUDIT5-03` | Added Category 12 (`ROUTINE_SINGLETON`, Assertions 60–65) with `COUNT(*) = 1` and `prokind = 'f'` | Verified present and syntactically coherent. Detects public overloads and non-function routines. **HOWEVER**, scope is strictly limited to schema `public` (`AUDIT6-04`). | **VERIFIED WITH LIMITATION** |
| **Starvation & Fairness Qualification** | `AUDIT5-04` | Retained starvation freedom, cross-tenant fairness, and bounded progress as explicitly `UNPROVEN` | Formally acknowledged in `CONCURRENCY_ANALYSIS.md` and `ARCHITECTURE.md`. No false production readiness guarantees asserted. | **VERIFIED & ACCEPTED** |


## 5. Full Two-Stage Queue-Claim Protocol Analysis

### 5.1 Canonical Routine Specification & Execution Context
In `PHASE_2_5_V3_4_10_CORRECTED_SQL_CONTRACT.md` Section 13, the dispatch routine is declared as:
```sql
CREATE OR REPLACE FUNCTION public.claim_approval_for_dispatch(
    p_dispatcher_instance_id TEXT,
    p_lease_duration_seconds INTEGER DEFAULT 60,
    p_worker_capability TEXT DEFAULT NULL
)
RETURNS TABLE (
    outbox_id UUID,
    tenant_id TEXT,
    approval_id UUID,
    execution_id UUID,
    assigned_worker_id UUID,
    assignment_generation INTEGER,
    dispatch_attempt INTEGER,
    payload_snapshot JSONB,
    status TEXT,
    failure_reason TEXT
)
LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, extensions, pg_temp AS $$
```
Forensic analysis of the routine declaration confirms:
- **Security Context:** `SECURITY DEFINER` executes with the authority of the owning role `agentops_queue_admin`.
- **Search Path:** Fixed strictly to `search_path = pg_catalog, extensions, pg_temp`. Schema `public` is deliberately excluded to prevent unqualified object resolution attacks.
- **Ownership:** Owned by `agentops_queue_admin` (`ALTER FUNCTION public.claim_approval_for_dispatch(...) OWNER TO agentops_queue_admin;`).
- **Privilege Grants:** Execution is revoked from `PUBLIC` (`REVOKE ALL ON FUNCTION ... FROM PUBLIC;`) and granted exclusively to `agentops_dispatcher` (`GRANT EXECUTE ON FUNCTION ... TO agentops_dispatcher;`).
- **Caller Guard:** Hardened session authorization check at lines 1856–1860:
  ```sql
  IF SESSION_USER IS DISTINCT FROM 'agentops_dispatcher' THEN
      RAISE EXCEPTION 'UNAUTHORIZED_CALLER: Session role % is not authorized to claim dispatches', SESSION_USER
          USING ERRCODE = '42501';
  END IF;
  ```

### 5.2 Step-by-Step Reconstructed Protocol Flow
The Remediation 5 candidate introduced a Two-Stage Claim Protocol to resolve the PostgreSQL row-locking RLS conflict. The reconstructed control flow proceeds through seven stages:

```
[ Step 1: Authorization & Input Validation ]
      │ (Verify SESSION_USER == 'agentops_dispatcher', validate lease duration & capability)
      ▼
[ Step 2: GUC Context Preservation ]
      │ (Capture v_prior_tenant := current_setting('agentops.authenticated_tenant', true))
      ▼
[ Step 3: Candidate Discovery Loop (Max 10 Attempts) ] ◄───────────────────────────────┐
      │                                                                               │
      ├─► Step 3.1: Plain SELECT Candidate Discovery (No Row Locks Held)              │
      │     - Filter: status = 'pending_claim', capability class, dispatch attempts    │
      │     - Candidate exclusion: outbox_id != ALL(v_excluded_outbox_ids)            │
      │     - Evaluates under rls_approval_outbox_queue_read (SELECT TO queue_admin)   │
      │     - IF NOT FOUND: Restore prior GUC and RETURN (Clean Exit)                 │
      │                                                                               │
      ├─► Step 3.1b: Service-Selected Tenant GUC Binding                              │
      │     - Extract v_tenant_id := v_outbox.tenant_id                              │
      │     - set_config('agentops.authenticated_tenant', v_tenant_id, true)           │
      │                                                                               │
      ├─► Step 3.2: Non-Blocking Parent Approval Lock (Level 2)                       │
      │     - SELECT * FROM public.approvals WHERE approval_id = ... FOR UPDATE NOWAIT │
      │     - IF NOT FOUND / NOT 'approved': Mark Outbox 'failed', restore GUC, RETURN│
      │                                                                               │
      ├─► Step 3.3b: Non-Blocking Outbox Row Lock & Re-verification (Level 3)        │
      │     - SELECT * INTO v_outbox FROM approval_outbox WHERE ... FOR UPDATE NOWAIT │
      │     - IF NOT FOUND: Append to v_excluded_outbox_ids, restore GUC, CONTINUE ───┘ (CRITICAL BUG HERE!)
      │                                                                               │
      ├─► Step 3.4: Non-Blocking Worker Assignment Lock (Level 4)                     │
      │     - SELECT * FROM approval_worker_assignments ... FOR UPDATE NOWAIT         │
      │     - IF NOT FOUND: Mark Outbox & Approval 'failed', restore GUC, RETURN      │
      │                                                                               │
      ├─► Step 3.5: Non-Blocking System Actor Verification (Level 5)                  │
      │     - SELECT * FROM system_actors WHERE actor_id = ... FOR SHARE NOWAIT        │
      │     - IF NOT FOUND / INACTIVE: Mark 'failed', restore GUC, RETURN             │
      │                                                                               │
      └─► Step 3.6: Successful Acquisition -> Break Loop                              │
                                                                                      │
[ Step 4: Cryptographic Binding & Mutations ] ◄───────────────────────────────────────┘
      │ (Verify HMAC/SHA256 digests, mutate Outbox to 'claimed', increment attempts)
      ▼
[ Step 5: Post-Mutation State Cleanup & Return Payload ]
      │ (Restore prior GUC context, RETURN QUERY candidate payload)
```

### 5.3 Forensic Resolution of the Audit 5 RLS UPDATE Conflict
Under PostgreSQL row-locking mechanics (documented in PostgreSQL Documentation Section 5.8 "Row Security Policies" and Section 41.5 "Row-Level Locks"):
- When a query executes `SELECT ... FOR UPDATE` against a table protected by RLS, the engine must verify both that the user is permitted to read the row (`SELECT` policy) **and** that the user is permitted to update the row (`UPDATE` policy), because `FOR UPDATE` modifies the table's locking state and tuple headers (`xmax`).
- In Audit 5, candidate discovery used `SELECT ... FROM approval_outbox ... FOR UPDATE NOWAIT` while `agentops.authenticated_tenant` was unpopulated. Because `rls_approval_outbox_tenant_isolation` governs `UPDATE` actions, and its predicate `tenant_id = NULLIF(current_setting('agentops.authenticated_tenant', true), '')::UUID` evaluated to `NULL = tenant_id` (FALSE), PostgreSQL blocked row locking across all tenants.
- **The Two-Stage Protocol correctly separates these concerns:**
  1. **Stage 1 (Step 3.1):** Executes a **plain `SELECT`**. Plain `SELECT` queries evaluate *only* `SELECT` policies. On `approval_outbox`, the permissive policy `rls_approval_outbox_queue_read` explicitly grants `SELECT` to `agentops_queue_admin` for rows with `status = 'pending_claim'`. Therefore, candidate discovery succeeds cleanly across tenants without evaluating any `UPDATE` policies.
  2. **Stage 2 (Step 3.3b):** Once the candidate is discovered, the routine extracts `v_outbox.tenant_id` and sets `agentops.authenticated_tenant` to that value. When the subsequent `SELECT ... FOR UPDATE NOWAIT` executes, the tenant context is active, and `rls_approval_outbox_tenant_isolation` evaluates to `v_tenant_id = v_tenant_id` (TRUE). Both the `SELECT` and `UPDATE` policy checks pass cleanly.

---

## 6. Tenant Trust-Boundary Determination (Service-Selected Context vs Authenticated Identity)

### 6.1 Formal Security Perimeter Analysis
A primary objective of Audit 6 is to evaluate whether the candidate-derived GUC assignment represents a valid trusted-service design or an architectural vulnerability. The audit conducted an exhaustive threat model evaluation against the eight commission criteria:

| Audit Criterion | Reconstructed Contract Evidence | Security & Boundary Determination |
| :--- | :--- | :--- |
| **1. Candidate Discovery Principal** | Lines 1833, 1895–1916: Routine is `SECURITY DEFINER` owned by `agentops_queue_admin`. Discovery executes under `agentops_queue_admin`. | **TRUSTED SERVICE PRINCIPAL:** Discovery is performed solely by the queue administrator role, not by arbitrary callers. |
| **2. SECURITY DEFINER Ownership** | Line 1833: Owned by `agentops_queue_admin`. Role is `NOLOGIN`, `NOSUPERUSER`, `NOBYPASSRLS`. | **SECURE ROLE ISOLATION:** The owner role cannot be directly logged into from outside PostgreSQL. |
| **3. Privilege Escalation via SET ROLE** | `agentops_queue_admin` is created `NOLOGIN` and no `GRANT agentops_queue_admin TO ...` is issued to application roles. | **IMPOSSIBLE:** Application roles (`agentops_runtime`, `agentops_worker`, `PUBLIC`) cannot execute `SET ROLE agentops_queue_admin`. |
| **4. Direct Tenant GUC Manipulation** | Untrusted roles can execute `SET agentops.authenticated_tenant = '...'`. | **HARMLESS / BOUNDED:** Untrusted roles hold **zero table privileges** (`REVOKE ALL` across all 8 tables). Altering the GUC gives an attacker zero read, write, or update access. |
| **5. Cross-Tenant Invocation Authorization** | Lines 1856–1860: `IF SESSION_USER IS DISTINCT FROM 'agentops_dispatcher' THEN RAISE EXCEPTION ...`. | **STRICT CALLER FENCING:** Only the internal dispatcher daemon role (`agentops_dispatcher`) can invoke the routine. Untrusted roles are rejected at line 1858. |
| **6. Direct Application Table Access** | Section 12 Grants: All tables have `REVOKE ALL ON TABLE ... FROM PUBLIC;`. | **STRICTLY FORBIDDEN:** All mutations are forced through `SECURITY DEFINER` database functions. No direct SQL DML is permitted. |
| **7. Candidate Mutation Scope** | Lines 1985–2045: Step 3.3b and mutations are strictly bounded by `WHERE outbox_id = v_outbox.outbox_id AND tenant_id = v_tenant_id`. | **STRICTLY SCOPED:** The routine cannot mutate any outbox tuple other than the discovered, validated candidate. |
| **8. Secondary GUC-Dependent Routines** | `reconcile_expired_class_c_outbox` is also owned by `agentops_queue_admin`, fences caller to `agentops_scheduler`, and sets GUC transaction-locally. | **SECURE PEER ROUTINE:** Both routines that set the GUC across tenants enforce strict caller identity guards and transaction-local scoping. |

### 6.2 Architectural Determination: Service-Selected Tenant Context
The audit formally rules that the claim sequence **is a valid and sound trusted-service architecture**, subject to one crucial nomenclature correction:
> **Core Finding (`AUDIT6-02`):** The value assigned to `agentops.authenticated_tenant` in `claim_approval_for_dispatch` and `reconcile_expired_class_c_outbox` is **not an "authenticated tenant identity"**. An authenticated identity is one cryptographically proven from caller credentials (e.g., a verified JWT claim or mTLS subject). In this queue architecture, the tenant context is a **service-selected tenant context**, authorized by the dispatcher daemon's trusted platform role boundary (`agentops_dispatcher`).
> 
> The platform authorizes `agentops_dispatcher` to claim work on behalf of *any* tenant, and the queue daemon selects a candidate tuple and temporarily adopts that tuple's tenant context for the duration of the state transition. This design is secure because the caller boundary is strictly authenticated and untrusted roles possess zero direct table privileges. The contract and architecture documentation must formally adopt this classification.

---

## 7. RLS Policy Composition Analysis Across All Eight Protected Tables

### 7.1 Reconstructed Policy Inventory & Semantic Evaluation
PostgreSQL evaluates Row-Level Security policies according to the following strict rules (PostgreSQL Documentation Section 5.8):
1. **Permissive Policies (`AS PERMISSIVE`):** Combined using boolean `OR`. If *any* applicable permissive policy allows access, the check passes.
2. **Restrictive Policies (`AS RESTRICTIVE`):** Combined using boolean `AND`. *Every* applicable restrictive policy must allow access.
3. **Command Scope (`FOR ALL`, `FOR SELECT`, `FOR UPDATE`, etc.):** `FOR ALL` applies to all commands. Specific command policies apply only to that command.
4. **Row Locking (`FOR UPDATE` / `FOR SHARE`):** Requires satisfying `SELECT` policies *and* the locking action's corresponding mutation policy (`UPDATE` policy for `FOR UPDATE`).

The audit reconstructed and verified all policies across all eight protected relations:

| Schema & Table | Policy Name | Command | Type | Target Roles | USING Predicate | WITH CHECK Predicate | Effective Policy Combination |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| `public.approval_requests` | `rls_approval_requests_tenant_isolation` | `ALL` | `PERMISSIVE` | `PUBLIC` | `tenant_id = NULLIF(current_setting('agentops.authenticated_tenant', true), '')::UUID` | `tenant_id = NULLIF(current_setting('agentops.authenticated_tenant', true), '')::UUID` | Strict tenant isolation across all DML. |
| `public.approvals` | `rls_approvals_tenant_isolation` | `ALL` | `PERMISSIVE` | `PUBLIC` | `tenant_id = NULLIF(current_setting('agentops.authenticated_tenant', true), '')::UUID` | `tenant_id = NULLIF(current_setting('agentops.authenticated_tenant', true), '')::UUID` | Strict tenant isolation across all DML. |
| `public.approval_history` | `rls_approval_history_tenant_isolation` | `ALL` | `PERMISSIVE` | `PUBLIC` | `tenant_id = NULLIF(current_setting('agentops.authenticated_tenant', true), '')::UUID` | `tenant_id = NULLIF(current_setting('agentops.authenticated_tenant', true), '')::UUID` | Strict tenant isolation across all DML. |
| `public.approval_events` | `rls_approval_events_tenant_isolation` | `ALL` | `PERMISSIVE` | `PUBLIC` | `tenant_id = NULLIF(current_setting('agentops.authenticated_tenant', true), '')::UUID` | `tenant_id = NULLIF(current_setting('agentops.authenticated_tenant', true), '')::UUID` | Strict tenant isolation across all DML. |
| `public.approval_outbox` | `rls_approval_outbox_queue_discovery` | `SELECT` | `PERMISSIVE` | `agentops_queue_admin` | `status = 'pending_claim'` | None | Allows cross-tenant candidate discovery for pending claims. |
| `public.approval_outbox` | `rls_approval_outbox_tenant_isolation` | `ALL` | `PERMISSIVE` | `PUBLIC` | `tenant_id = NULLIF(current_setting('agentops.authenticated_tenant', true), '')::UUID` | `tenant_id = NULLIF(current_setting('agentops.authenticated_tenant', true), '')::UUID` | Enforces tenant-bound read/write for all other roles and operations. |
| `public.approval_worker_assignments` | `rls_approval_worker_assignments_tenant_isolation` | `ALL` | `PERMISSIVE` | `PUBLIC` | `tenant_id = NULLIF(current_setting('agentops.authenticated_tenant', true), '')::UUID` | `tenant_id = NULLIF(current_setting('agentops.authenticated_tenant', true), '')::UUID` | Strict tenant isolation across all DML. |
| `public.operator_reconciliation_records` | `rls_operator_reconciliation_tenant_isolation` | `ALL` | `PERMISSIVE` | `PUBLIC` | `tenant_id = NULLIF(current_setting('agentops.authenticated_tenant', true), '')::UUID` | `tenant_id = NULLIF(current_setting('agentops.authenticated_tenant', true), '')::UUID` | Strict tenant isolation across all DML. |
| `public.reconciliation_audit_ledger` | `rls_reconciliation_ledger_tenant_isolation` | `ALL` | `PERMISSIVE` | `PUBLIC` | `tenant_id = NULLIF(current_setting('agentops.authenticated_tenant', true), '')::UUID` | `tenant_id = NULLIF(current_setting('agentops.authenticated_tenant', true), '')::UUID` | Strict tenant isolation across all DML. |

### 7.2 Operation-Specific Policy Evaluation Semantics
The audit rigorously traced how PostgreSQL evaluates each SQL command on `approval_outbox`:
1. **Plain `SELECT` by `agentops_queue_admin` (Step 3.1):**
   - Applicable policies: `rls_approval_outbox_queue_discovery` (`SELECT TO agentops_queue_admin`) and `rls_approval_outbox_tenant_isolation` (`ALL TO PUBLIC`).
   - Combination rule: `(status = 'pending_claim') OR (tenant_id = NULLIF(current_setting(...), '')::UUID)`.
   - Evaluation: Because `status = 'pending_claim'` evaluates to `TRUE`, the composite condition evaluates to `TRUE`. The candidate row is returned regardless of tenant GUC.
2. **`SELECT ... FOR UPDATE` by `agentops_queue_admin` (Step 3.3b):**
   - Applicable `SELECT` policies: `rls_approval_outbox_queue_discovery` $\lor$ `rls_approval_outbox_tenant_isolation`. Evaluates to `TRUE`.
   - Applicable `UPDATE` policies: `rls_approval_outbox_tenant_isolation` (governing `ALL` for `PUBLIC`).
   - Combination rule: `tenant_id = NULLIF(current_setting('agentops.authenticated_tenant', true), '')::UUID`.
   - Evaluation: Because Step 3.1b bound the GUC to `v_tenant_id`, the expression evaluates to `v_tenant_id = v_tenant_id` (TRUE). The row lock is successfully acquired.
3. **Direct `UPDATE` / `DELETE` / `INSERT` by Application Roles:**
   - Evaluated strictly against `rls_approval_outbox_tenant_isolation`.
   - Application roles cannot see or mutate any outbox tuple belonging to another tenant.


## 8. Candidate Race & PL/pgSQL Variable Correctness Analysis

### 8.1 Critical Defect Discovery: PL/pgSQL Row Variable Overwrite (`AUDIT6-01`)
The Master Audit Commission directed an adversarial inspection of candidate-to-lock races and PL/pgSQL variable lifecycles. This inspection uncovered a **fatal specification defect** that completely disables dispatcher retry recovery under concurrency.

#### A. The Canonical Code Pattern
In Section 13 lines 1895–2001 of `PHASE_2_5_V3_4_10_CORRECTED_SQL_CONTRACT.md`:
```sql
            -- Step 3.1: Candidate Discovery without Lock (Level 3 Outbox)
            SELECT * INTO v_outbox
            FROM public.approval_outbox o
            WHERE o.status = 'pending_claim'
              AND (p_worker_capability IS NULL OR o.provider_capability_class = p_worker_capability)
              ...
              AND (v_excluded_outbox_ids = '{}' OR o.outbox_id != ALL(v_excluded_outbox_ids))
            ORDER BY ... LIMIT 1;

            IF NOT FOUND THEN
                ...
                RETURN;
            END IF;

            v_tenant_id := v_outbox.tenant_id;
            PERFORM set_config('agentops.authenticated_tenant', v_tenant_id, true);

            -- Step 3.2: Parent Approval Lock
            SELECT * INTO v_approval FROM public.approvals ... FOR UPDATE NOWAIT;
            ...

            -- Step 3.3b: Non-Blocking Level 3 Outbox Row Lock & State Verification
            SELECT * INTO v_outbox
            FROM public.approval_outbox o
            WHERE o.outbox_id = v_outbox.outbox_id
              AND o.tenant_id = v_tenant_id
              AND o.status = 'pending_claim'
            FOR UPDATE NOWAIT;

            IF NOT FOUND THEN
                -- Candidate status changed or claimed concurrently; exclude candidate from loop
                v_excluded_outbox_ids := array_append(v_excluded_outbox_ids, v_outbox.outbox_id);
                -- Restore prior tenant context before next loop attempt
                ...
                CONTINUE;
            END IF;
```

#### B. The PostgreSQL PL/pgSQL Engine Semantics
Under official PostgreSQL documentation for PL/pgSQL (Section 43.5.3 "Executing a Query with a One-row Result"):
> *"If STRICT is not specified in the INTO clause, then target will be set to the first row returned by the query, or to nulls if the query returned no rows."*

When `SELECT * INTO v_outbox` is executed at Step 3.3b:
1. Suppose candidate `outbox_id = 'c0000001-0000-0000-0000-000000000001'` was discovered at Step 3.1.
2. Between Step 3.1 and Step 3.3b, another concurrent dispatcher claimed that candidate or transitioned its status to `'dispatched'` or `'failed'`.
3. The query at Step 3.3b finds 0 matching rows (`status = 'pending_claim'` is no longer true).
4. `NOT FOUND` evaluates to `TRUE`.
5. **Because the query returned 0 rows, PL/pgSQL sets `v_outbox` to NULLS across all attributes! Every field of `v_outbox`, including `v_outbox.outbox_id`, is now `NULL`!**
6. Line 1994 immediately executes:
   ```sql
   v_excluded_outbox_ids := array_append(v_excluded_outbox_ids, v_outbox.outbox_id);
   ```
   Because `v_outbox.outbox_id` is `NULL`, this appends `NULL` to the array:
   $$\mathbf{v\_excluded\_outbox\_ids} = \mathbf{ARRAY[NULL::UUID]}$$

#### C. Catastrophic Wedging of the Retry Loop
The routine then calls `CONTINUE` and enters Loop Attempt 2:
1. In Step 3.1, the discovery query executes with:
   ```sql
   AND (v_excluded_outbox_ids = '{}' OR o.outbox_id != ALL(v_excluded_outbox_ids))
   ```
2. In SQL ternary logic (PostgreSQL Documentation Section 9.24.4 "Row and Array Comparisons"):
   - For any non-null expression $x$, the predicate $x \neq \text{ALL}(A)$ evaluates to:
     $$\bigwedge_{a \in A} (x \neq a)$$
   - When array $A$ contains `NULL`, the term $(x \neq \text{NULL})$ evaluates to **`NULL` (UNKNOWN)**.
   - Since $\text{TRUE} \land \text{NULL} \equiv \text{NULL}$, the entire `!= ALL` expression evaluates to **`NULL`** for every single row in `approval_outbox`!
3. In a SQL `WHERE` clause, tuples are retained *only* if the condition evaluates to boolean `TRUE`. If it evaluates to `FALSE` or `NULL`, the tuple is rejected.
4. **Consequently, Step 3.1 evaluates to `WHERE ... AND NULL` $\equiv$ FALSE for EVERY TUPLE in the table!**
5. Step 3.1 returns **ZERO ROWS**, triggering `IF NOT FOUND THEN ... RETURN;` at line 1919!
6. **Result:** A single candidate race completely terminates the dispatcher execution on attempt 2, aborting all remaining retry attempts even if thousands of valid pending candidates exist in the queue.

#### D. Required Remediation 6 Correction
To resolve `AUDIT6-01`, candidate scalar identifiers must be captured into dedicated scalar variables immediately after Step 3.1:
```sql
DECLARE
    v_candidate_outbox_id UUID;
    v_candidate_approval_id UUID;
...
    -- Step 3.1 Discovery
    SELECT * INTO v_outbox FROM public.approval_outbox o WHERE ... LIMIT 1;
    IF NOT FOUND THEN ... RETURN; END IF;

    -- PRESERVE CANDIDATE IDENTIFIERS BEFORE ANY RE-USE (AUDIT6-01)
    v_candidate_outbox_id := v_outbox.outbox_id;
    v_candidate_approval_id := v_outbox.approval_id;
    v_tenant_id := v_outbox.tenant_id;
...
    -- Step 3.3b Re-verification
    SELECT * INTO v_outbox
    FROM public.approval_outbox o
    WHERE o.outbox_id = v_candidate_outbox_id
      AND o.tenant_id = v_tenant_id
      AND o.status = 'pending_claim'
    FOR UPDATE NOWAIT;

    IF NOT FOUND THEN
        -- Safely append the preserved non-null candidate identifier
        v_excluded_outbox_ids := array_append(v_excluded_outbox_ids, v_candidate_outbox_id);
        ...
        CONTINUE;
    END IF;
```

### 8.2 Comprehensive Race Condition Analysis
The audit analyzed the eight primary race conditions occurring between candidate discovery and lock acquisition:

| Race Condition Scenario | Concurrency Trigger | Reconstructed Behavior in Revision 1.10 | Audit Determination |
| :--- | :--- | :--- | :--- |
| **1. Candidate Status Modified** | Concurrent worker claims candidate between Step 3.1 and 3.3b | Step 3.3b returns 0 rows. Triggers `AUDIT6-01` (`v_outbox` becomes NULL, wedging retry loop). | **DEFECT (Catastrophic wedging via `AUDIT6-01`)** |
| **2. Parent Approval Cancelled / Rejected** | Operator cancels approval between Step 3.1 and 3.2 | Step 3.2 acquires parent approval lock; line 1961 detects status $\neq$ `'approved'`. Transitions outbox to `'failed'`, returns failure, restores GUC. | **SAFE (Deterministic state transition)** |
| **3. Parent Approval Concurrently Locked** | Another transaction holds lock on `approvals` | Step 3.2 raises `lock_not_available` (55P03). Caught at line 2073; subtransaction aborts, releases locks; appends candidate to `v_excluded_outbox_ids`; retries next candidate. | **SAFE (Non-blocking backoff)** |
| **4. Outbox Concurrently Locked** | Concurrent dispatcher attempting lock on outbox | Step 3.3b raises `lock_not_available` (55P03). Caught at line 2073; subtransaction aborts; candidate excluded; retries. | **SAFE (Non-blocking backoff)** |
| **5. Worker Assignment Inactive / Expired** | Worker revoked or deactivated between Step 3.1 and 3.4 | Step 3.4 detects no active assignment. Lines 2014–2020 transition outbox and approval to `'failed'`, restores GUC, returns failure. | **SAFE (Deterministic failure handling)** |
| **6. System Actor Deactivated** | Worker system actor suspended between Step 3.1 and 3.5 | Step 3.5 detects actor inactive. Lines 2050–2055 transition outbox and approval to `'failed'`, restores GUC, returns failure. | **SAFE (Deterministic failure handling)** |
| **7. Candidate Deleted via Admin** | Operator administrative purge during discovery | Step 3.3b returns 0 rows. Triggers `AUDIT6-01` (appends NULL to exclusion array). | **DEFECT (Catastrophic wedging via `AUDIT6-01`)** |
| **8. Multiple Dispatcher Invocations Exhaust Budget** | Persistent contention across leading 10 queue items | Exceeds `v_max_candidate_attempts` (10). Lines 1881–1888 restore GUC and return empty cleanly. | **SAFE (Bounded retry cap)** |

---

## 9. Global Lock-Order Matrix & Deadlock Boundary

### 9.1 Global Lock Acquisition Matrix Across All Routines
The Master Audit Commission mandated a rigorous global lock-order matrix comparing all database routines, triggers, and state transitions to evaluate whether circular lock dependencies can arise:

| Routine / Path | Level 2: Parent `approvals` | Level 3: Child `approval_outbox` | Level 4: Child `approval_worker_assignments` | Level 5: `system_actors` | Level 6: Append / Audit Ledger | Monotonic Ordering Compliance |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| `transition_approve` | `FOR UPDATE` (Row lock) | `INSERT` (New child row) | — | — | `INSERT` (History & Events) | **STRICT ASCENDING (L2 $\prec$ L3 $\prec$ L5)** |
| `transition_reject` | `FOR UPDATE` (Row lock) | `INSERT` (New child row) | — | — | `INSERT` (History & Events) | **STRICT ASCENDING (L2 $\prec$ L3 $\prec$ L5)** |
| `transition_cancel` | `FOR UPDATE` (Row lock) | `INSERT` (New child row) | — | — | `INSERT` (History & Events) | **STRICT ASCENDING (L2 $\prec$ L3 $\prec$ L5)** |
| `assign_worker_to_approval` | `FOR UPDATE` (Row lock) | `FOR UPDATE` (Row lock) | `UPDATE` (Fence older) | `FOR SHARE` (Auth actor) | `INSERT` (Audit records) | **STRICT ASCENDING (L2 $\prec$ L3 $\prec$ L4 $\prec$ L5 $\prec$ L6)** |
| `ingest_approval_result` | `FOR UPDATE` (Row lock) | `FOR UPDATE` (Row lock) | `FOR UPDATE` (Row lock) | `FOR SHARE` (Auth worker) | `INSERT` (Results & History) | **STRICT ASCENDING (L2 $\prec$ L3 $\prec$ L4 $\prec$ L5 $\prec$ L6)** |
| `resolve_ambiguous_class_c_approval`| `FOR UPDATE` (Row lock) | `FOR UPDATE` (Row lock) | `UPDATE` (Fence older) | `FOR SHARE` (Auth operator)| `INSERT` (Recon records) | **STRICT ASCENDING (L2 $\prec$ L3 $\prec$ L4 $\prec$ L5 $\prec$ L6)** |
| `claim_approval_for_dispatch` | `FOR UPDATE NOWAIT` (Step 3.2)| `FOR UPDATE NOWAIT` (Step 3.3b)| `FOR UPDATE NOWAIT` (Step 3.4)| `FOR SHARE NOWAIT` (Step 3.5)| `UPDATE` (Outbox status) | **STRICT ASCENDING (L2 $\prec$ L3 $\prec$ L4 $\prec$ L5 $\prec$ L6)** |
| `reconcile_expired_class_c_outbox` | `FOR UPDATE SKIP LOCKED` (Step 1)| `FOR UPDATE SKIP LOCKED` (Step 2)| `FOR UPDATE` (Step 3) | — | `INSERT` (Recon records) | **STRICT ASCENDING (L2 $\prec$ L3 $\prec$ L4 $\prec$ L6)** |
| `verify_schema_drift` | — | — | — | — | — | **READ-ONLY (Catalog AccessShareLock)** |

### 9.2 Analysis of Foreign Key Locks & Implicit Row Locks
Under PostgreSQL internals:
- Inserting into `approval_outbox` requires verifying `fk_outbox_approval` (`approval_id REFERENCES approvals(approval_id)`). In PostgreSQL, this foreign key check acquires an implicit `FOR KEY SHARE` lock on the referenced tuple in `approvals`.
- Because all state transition functions (`transition_approve`, `transition_reject`, `transition_cancel`) explicitly lock the parent tuple in `approvals` with `FOR UPDATE` *before* inserting into `approval_outbox`, the transaction already holds an exclusive row lock on the parent tuple. The implicit foreign key lock check does not invert the lock acquisition order.

### 9.3 Deadlock Freedom: Static Proof vs Runtime Concurrency Boundary (`AUDIT6-03`)
The Remediation 5 report claimed that the lock hierarchy guarantees "100% strict deadlock freedom". Adversarial analysis qualifies this claim:
1. **Static Invariant Demonstrated:** All seven state-changing database functions acquire explicit row locks in the strictly ascending canonical hierarchy:
   $$\mathbf{L2: approvals} \prec \mathbf{L3: approval\_outbox} \prec \mathbf{L4: approval\_worker\_assignments} \prec \mathbf{L5: system\_actors} \prec \mathbf{L6: append\_targets}$$
   Because no routine acquires an L3 lock before an L2 lock, pairwise inverse-order cyclic deadlocks between single tuples are mathematically impossible under static analysis.
2. **Empirical Concurrency Boundary (`AUDIT6-03`):** Global deadlock freedom across all transaction interleavings cannot be established purely from static analysis because:
   - In `reconcile_expired_class_c_outbox`, Level 4 (`approval_worker_assignments`) uses blocking `FOR UPDATE`, whereas all other locks in that routine use `SKIP LOCKED`.
   - In `claim_approval_for_dispatch`, `NOWAIT` prevents blocking at an individual acquisition, causing an immediate transaction abort (`lock_not_available`); this is a **deadlock-avoidance heuristic via failure backoff**, not a mathematical proof of deadlock-free completion.
   - Batch operations or multi-tuple locking within the same level (e.g. reconciler processing multiple outbox items) could theoretically deadlock on identical relations if tuples are ordered differently.
   - Therefore, global deadlock freedom under arbitrary concurrency remains an **UNPROVEN** property pending authorized runtime stress testing.

---

## 10. GUC Lifecycle & Exception Safety Analysis

### 10.1 Trace of Tenant GUC Transitions
The audit traced the lifecycle of `agentops.authenticated_tenant` across all paths in `claim_approval_for_dispatch`:

| Execution Milestone | GUC State | Mechanism | Security / Transaction Assessment |
| :--- | :--- | :--- | :--- |
| **Routine Entry** | Preserved from caller (`v_prior_tenant`) | `current_setting('agentops.authenticated_tenant', true)` | Captures initial state (can be unset, empty, or caller-supplied). |
| **Candidate Discovery (Step 3.1)** | Unaltered (`v_prior_tenant`) | No GUC modification | Evaluates under queue-admin discovery policy; candidate found cleanly. |
| **Tenant Binding (Step 3.1b)** | Bound to `v_tenant_id` | `set_config('agentops.authenticated_tenant', v_tenant_id, true)` | **Transaction-local (`is_local = true`)**. Scoped to candidate tenant. |
| **Lock Contention Exception (Line 2073)** | Automatically restored by subtransaction | Subtransaction rollback on `lock_not_available` (55P03) | **PostgreSQL Engine Guarantee:** PL/pgSQL subtransaction rollback automatically reverses transaction-local GUC changes. |
| **Parent Approval Rejection Exit (Line 1954)** | Explicitly restored to `v_prior_tenant` | `set_config('agentops.authenticated_tenant', v_prior_tenant, true)` | Restores prior GUC before early `RETURN`. |
| **Outbox Re-verification Failure (Line 1996)** | Explicitly restored to `v_prior_tenant` | `set_config('agentops.authenticated_tenant', v_prior_tenant, true)` | Restores prior GUC before `CONTINUE`. |
| **Worker / Actor Inactive Exit (Line 2020, 2059)** | Explicitly restored to `v_prior_tenant` | `set_config('agentops.authenticated_tenant', v_prior_tenant, true)` | Restores prior GUC before early `RETURN`. |
| **Normal Completion Exit (Line 2145)** | Explicitly restored to `v_prior_tenant` | `set_config('agentops.authenticated_tenant', v_prior_tenant, true)` | Restores prior GUC before `RETURN QUERY`. |
| **Unhandled Exception in Routine** | Automatically restored by outer transaction | PostgreSQL Outer Transaction Rollback | If an unhandled exception aborts the transaction, PostgreSQL rolls back all transaction-local GUC settings to the connection baseline. |

### 10.2 Architectural Clarification on Caller GUC Restoration
The audit confirms that restoring `v_prior_tenant` on exit is safe and appropriate:
- `v_prior_tenant` is caller-controlled and unauthenticated.
- Restoring `v_prior_tenant` does **not** authenticate that tenant; it merely leaves the connection session in the exact state it was in prior to function invocation, preventing connection pooling contamination.
- Because application roles have zero direct table privileges (`REVOKE ALL`), possessing a stale or modified GUC outside the routine confers zero unauthorized data access.


## 11. Verifier Correctness & Overload/ACL Analysis

### 11.1 Independent Verification of the 95-Assertion Suite
The audit performed an independent syntactic and semantic verification of all 95 assertions defined in Section 14 `verify_schema_drift`:
- Total assertions: **Exactly 95**.
- Numbering continuity: 1 to 95 strictly monotonic, zero duplicates, zero gaps.
- Category breakdown: Exactly 18 semantic categories (Table, Column, Constraints, Index, RLS Force, RLS Policy, Policy Count, Trigger, Trigger Function, Procedure Signature, Routine Singleton, Routine Security, Routine Owner, Routine Grant Execute, Routine Revoke Public, Routine Restrict Unauthorized).
- Syntactic coherence: 100% of assertion queries are syntactically valid PL/pgSQL CTE subqueries.

### 11.2 Evaluation of Category 12 Singleton Assertions (`AUDIT6-04`)
Remediation 5 introduced Category 12 (`ROUTINE_SINGLETON`, Assertions 60–65) to address overload vulnerabilities:
```sql
SELECT 60 AS aid, 'ROUTINE_SINGLETON'::TEXT AS atype, 'create_approval.singleton'::TEXT AS aobj,
       (
           (SELECT COUNT(*) FROM pg_catalog.pg_proc p
            JOIN pg_catalog.pg_namespace n ON n.oid = p.pronamespace
            WHERE n.nspname = 'public' AND p.proname = 'create_approval') != 1
           OR EXISTS (
               SELECT 1 FROM pg_catalog.pg_proc p
               JOIN pg_catalog.pg_namespace n ON n.oid = p.pronamespace
               WHERE n.nspname = 'public' AND p.proname = 'create_approval' AND p.prokind != 'f'
           )
       ) AS adrift,
       'Ensure exactly 1 function named public.create_approval exists with prokind = ''f''; drop any unexpected overloads or procedures.'::TEXT AS arem
```
Adversarial analysis evaluated what this query catches and what it misses:
1. **Capabilities Confirmed:**
   - Detects multiple function overloads created in schema `public` (triggers `COUNT(*) != 1`).
   - Detects stored procedures (`prokind = 'p'`), window functions (`prokind = 'w'`), or aggregate functions (`prokind = 'a'`) sharing the name in schema `public`.
   - Confirms that exactly one function entity exists in `public`.
2. **Defect / Blind Spot Discovered (`AUDIT6-04`):**
   - The query filters explicitly by `WHERE n.nspname = 'public'`.
   - If an unmanaged migration or attacker creates a function with the identical name in another schema (e.g., `extensions.create_approval` or `cron.create_approval`), Category 12 will evaluate `COUNT(*) = 1` in `public` and report `adrift = FALSE`!
   - **Defense-in-Depth Analysis:** Within canonical routines, internal function calls are schema-qualified (`public.approvals`, etc.), and `search_path` is hardcoded to `pg_catalog, extensions, pg_temp`. However, if an external application caller executes `SELECT create_approval(...)` without schema qualification, and the caller's session has `search_path = extensions, public`, PostgreSQL will resolve the `extensions` overload!
   - **Remediation Recommendation:** Document this schema boundary explicitly. Schema verifier checks are inherently schema-scoped. Application code calling database functions must always use fully-qualified routine names (`public.claim_approval_for_dispatch`).

### 11.3 Routine ACL and Privilege Verification (Categories 16 & 17)
The audit inspected Assertions 84–95:
- **Category 16 (`ROUTINE_REVOKE_PUBLIC`, Assertions 84–89):**
  Uses the robust expression:
  ```sql
  p.proacl IS NULL OR EXISTS (
      SELECT 1 FROM pg_catalog.aclexplode(p.proacl)
      WHERE grantee = 0 AND privilege_type = 'EXECUTE'
  )
  ```
  This correctly flags default privileges (where `proacl IS NULL` implies public execute under PostgreSQL defaults) as well as explicit grants to `PUBLIC` (`grantee = 0`).
- **Category 17 (`ROUTINE_RESTRICT_UNAUTHORIZED`, Assertions 90–95):**
  Uses `has_function_privilege(role, p.oid, 'EXECUTE')` to verify that unauthorized roles (`agentops_worker`, `agentops_dispatcher`, `agentops_runtime`, `agentops_scheduler`) do not possess execute rights.
  - For `claim_approval_for_dispatch` (Assertion 95), unauthorized roles are `agentops_worker`, `agentops_runtime`, and `agentops_scheduler`. Only `agentops_dispatcher` has execute.
  - This guarantees that untrusted application roles cannot invoke the privileged queue routines.

---

## 12. Index, Retention, & Data Lifecycle Analysis

### 12.1 Removal of Dead Partial Index (`AUDIT5-01`)
The audit verified the complete elimination of `idx_operator_reconciliation_unresolved`:
- **DDL Inspection:** Section 5.9 DDL contains no reference to `idx_operator_reconciliation_unresolved`.
- **Constraint Verification:** In Section 5.9, `operator_reconciliation_records` enforces:
  ```sql
  CONSTRAINT chk_resolution_decision CHECK (
      resolution_decision IN ('approved', 'rejected', 'escalated', 'dismissed', 'auto_resolved_stale')
  )
  ```
- **Semantic Impossibility:** Because `'pending_manual_investigation'` is not in the allowed CHECK constraint set, and `trg_reconciliation_append_only` forbids updates, no row with `resolution_decision = 'pending_manual_investigation'` could ever be inserted. Removing the index eliminated a dead specification artifact with zero loss of query efficiency.
- **Query Path Verification:** Exhaustive search across all six database functions and application queries confirmed that no operational query filters on `resolution_decision = 'pending_manual_investigation'`.

### 12.2 Permanent Retention Invariant & Lifecycle Boundary (`AUDIT5-02`)
The audit verified the documentation of data retention and lifecycle constraints in Section 3.2 of `ARCHITECTURE.md`:
- **Application-Level Invariant:** Standard application roles cannot delete records from `operator_reconciliation_records` due to the append-only trigger `trg_reconciliation_append_only`. Furthermore, `fk_reconciliation_composite` enforces `ON DELETE RESTRICT` on `approvals`, preventing parent approvals from being deleted while reconciliation records exist.
- **Administrative Boundary:** Privileged database superusers or owners can disable triggers or alter foreign key constraints during maintenance.
- **Production-Readiness Dependencies:**
  - Data retention duration (e.g. 7-year audit retention).
  - Cold-storage archival pipelines.
  - GDPR / CCPA right-to-be-forgotten cryptographic erasure mechanisms.
  - Tenant offboarding purge scripts.
  These decisions are formally recorded as **unresolved production-readiness dependencies**, not completed runtime features.

---

## 13. Liveness, Fairness, & Queue Performance Limitations

### 13.1 Queue Candidate Ordering & Index Support
In `claim_approval_for_dispatch`, candidate discovery executes:
```sql
ORDER BY
    CASE
        WHEN o.provider_capability_class = 'class_c' AND o.created_at < (v_selection_time - INTERVAL '120 seconds') THEN 1
        WHEN o.provider_capability_class = 'class_c' THEN 2
        WHEN o.provider_capability_class IN ('class_a', 'class_b') AND o.created_at < (v_selection_time - INTERVAL '120 seconds') THEN 3
        ELSE 4
    END ASC,
    COALESCE(o.claim_lease_expires_at, o.created_at) ASC,
    o.created_at ASC,
    o.tenant_id ASC,
    o.approval_id ASC
LIMIT 1;
```
- **Partial Index:** Section 5.5 creates `idx_approval_outbox_pending_dispatch ON public.approval_outbox (provider_capability_class, created_at) WHERE status = 'pending_claim'`.
- **Query Plan Boundary:** Because runtime database harnesses are unauthorized, no `EXPLAIN ANALYZE` query execution plans can be generated. Statically, the partial index filters the active working set (`WHERE status = 'pending_claim'`). The complex multi-tier `ORDER BY` expression requires an in-memory or on-disk Top-N heapsort over the pending rows.

### 13.2 Liveness & Fairness Classification
The audit formally classifies queue liveness properties:
1. **Starvation Freedom:** **`UNPROVEN`**. Under heavy traffic, low-timestamp Class C items continuously preempt Class A and B items. Furthermore, if a single tenant generates massive volumes of high-priority pending items, other tenants may experience prolonged dispatch starvation.
2. **Cross-Tenant Fairness:** **`UNPROVEN`**. The ordering includes `tenant_id ASC` solely as a tie-breaker, not as a round-robin or fair-share scheduling mechanism. Tenants whose UUIDs sort lexicographically earlier have an inherent tie-breaking advantage.
3. **Contention Retry Budget:** **`KNOWN OPERATIONAL LIMITATION`**. The 10-attempt retry budget (`v_max_candidate_attempts = 10`) combined with the invocation-local exclusion array `v_excluded_outbox_ids` ensures that a single dispatcher invocation will not spin indefinitely under heavy lock contention. However, once the function exits, `v_excluded_outbox_ids` is discarded; subsequent invocations will re-evaluate the same leading tuples unless their locks have been released.


## 14. Comprehensive 30-Case Adversarial Attack Matrix

In accordance with Section 13 of the Master Audit Commission, an exhaustive 30-case adversarial attack matrix was evaluated against the post-Remediation 5 candidate:

| # | Attack Scenario | Preconditions | Reconstructed SQL / Document Evidence | Expected PostgreSQL Engine Behavior | Result | Severity | Static Sufficiency |
| :-: | :--- | :--- | :--- | :--- | :-: | :-: | :-: |
| **1** | **Unset Tenant GUC During Discovery** | `agentops.authenticated_tenant` is NULL / empty | Section 13 lines 1895–1916; Section 8 `rls_approval_outbox_queue_read` | Plain `SELECT` evaluates queue discovery policy; returns pending candidate across tenants. | **PASS** | LOW | SUFFICIENT |
| **2** | **Stale Tenant GUC at Function Entry** | Session GUC set to another tenant from pooled connection | Section 13 line 1841: `v_prior_tenant := current_setting(...)`; Step 3.1 plain SELECT | Discovery ignores GUC; Step 3.1b overwrites with candidate tenant; exit restores prior GUC. | **PASS** | LOW | SUFFICIENT |
| **3** | **Caller-Supplied GUC Manipulation** | Untrusted role sets `agentops.authenticated_tenant` | Section 12 Grants: `REVOKE ALL ON TABLE ... FROM PUBLIC` | Role has zero table grants; setting GUC gives zero read/write access. | **PASS** | LOW | SUFFICIENT |
| **4** | **Unauthorized `SET ROLE agentops_queue_admin`** | Application role attempts to assume queue admin | Section 11 DDL: `CREATE ROLE agentops_queue_admin NOLOGIN`; no grant | PostgreSQL raises `42501 permission denied to set role`. | **PASS** | LOW | SUFFICIENT |
| **5** | **Unauthorized Direct UPDATE with Chosen GUC** | Untrusted role attempts direct SQL `UPDATE` on outbox | Section 12 Grants: `REVOKE ALL ON TABLE approval_outbox FROM PUBLIC` | PostgreSQL raises `42501 permission denied for table approval_outbox`. | **PASS** | LOW | SUFFICIENT |
| **6** | **Unauthorized Direct DELETE or INSERT** | Untrusted role attempts direct DML on protected tables | Section 12 Grants: `REVOKE ALL ON TABLE ... FROM PUBLIC` | PostgreSQL blocks with `42501 permission denied`. | **PASS** | LOW | SUFFICIENT |
| **7** | **Untrusted Invocation of Claim Routine** | `agentops_worker` attempts `SELECT * FROM claim_approval_for_dispatch()` | Section 13 line 1857: `IF SESSION_USER IS DISTINCT FROM 'agentops_dispatcher'` | Function raises exception `42501 UNAUTHORIZED_CALLER`. | **PASS** | LOW | SUFFICIENT |
| **8** | **Candidate Changes Between Discovery & Parent Lock** | Parent approval cancelled while dispatcher discovers candidate | Section 13 lines 1934–1961: locks `approvals`, verifies status = `'approved'` | Parent status detected as `'cancelled'`; outbox marked `'failed'`, transaction cleanly exits. | **PASS** | LOW | SUFFICIENT |
| **9** | **Candidate Changes Between Parent Lock & Outbox Lock** | Concurrent dispatcher claims outbox tuple | Section 13 lines 1985–1994: `SELECT * INTO v_outbox ... WHERE status = 'pending_claim'` | Step 3.3b returns 0 rows; PL/pgSQL sets `v_outbox` to NULL; line 1994 appends NULL to array, wedging retry loop (`AUDIT6-01`). | **FAIL** | **CRITICAL** | SUFFICIENT |
| **10** | **Repeated Contention on First Candidate** | 5 dispatchers attempt lock on identical outbox row | Section 13 lines 1985–2073: `FOR UPDATE NOWAIT` | 1 dispatcher succeeds; 4 get `55P03`; subtransaction aborts, candidate excluded, retry continues. | **PASS** | MEDIUM | SUFFICIENT |
| **11** | **NULL Candidate ID Appended to Exclusion Array** | Step 3.3b returns 0 rows | Section 13 line 1994: `array_append(v_excluded_outbox_ids, v_outbox.outbox_id)` | `v_outbox.outbox_id` is NULL; appends NULL; on next loop `!= ALL(ARRAY[NULL])` evaluates to NULL, wedging discovery (`AUDIT6-01`). | **FAIL** | **CRITICAL** | SUFFICIENT |
| **12** | **Approval Lock Contention** | Tx1 holds lock on `approvals`; Dispatcher executes Step 3.2 | Section 13 line 1938: `SELECT * INTO v_approval ... FOR UPDATE NOWAIT` | Step 3.2 raises `55P03 lock_not_available`; caught at line 2073; subtransaction aborts; candidate excluded; retries. | **PASS** | MEDIUM | SUFFICIENT |
| **13** | **Outbox Lock Contention** | Tx1 holds lock on `approval_outbox`; Dispatcher executes Step 3.3b | Section 13 line 1990: `SELECT * INTO v_outbox ... FOR UPDATE NOWAIT` | Step 3.3b raises `55P03`; caught at line 2073; subtx aborts; candidate excluded; retries. | **PASS** | MEDIUM | SUFFICIENT |
| **14** | **Assignment Lock Contention** | Scheduler updating assignment; Dispatcher executes Step 3.4 | Section 13 line 2011: `SELECT * INTO v_assignment ... FOR UPDATE NOWAIT` | Step 3.4 raises `55P03`; caught at line 2073; subtx aborts; candidate excluded; retries. | **PASS** | MEDIUM | SUFFICIENT |
| **15** | **Exception After Tenant GUC Assignment** | Division by zero or unexpected error after line 1930 | PostgreSQL Engine Transaction Mechanics; line 1833 `SECURITY DEFINER` | Unhandled exception aborts transaction; PostgreSQL automatically rolls back local GUC. | **PASS** | LOW | SUFFICIENT |
| **16** | **Early RETURN After Tenant GUC Assignment** | Parent approval not approved; line 1954 executed | Section 13 lines 1954–1959: explicit `set_config('agentops.authenticated_tenant', v_prior_tenant, true)` | Prior GUC successfully restored prior to function exit. | **PASS** | LOW | SUFFICIENT |
| **17** | **CONTINUE After Tenant GUC Assignment** | Candidate re-verification fails at Step 3.3b | Section 13 lines 1996–2000: explicit `set_config('agentops.authenticated_tenant', v_prior_tenant, true)` | Prior GUC restored before entering loop iteration 2. | **PASS** | LOW | SUFFICIENT |
| **18** | **Nested Exception / Subtransaction Rollback** | `lock_not_available` caught inside inner `BEGIN...EXCEPTION` block | Section 13 line 2073; PostgreSQL PL/pgSQL savepoints | Inner savepoint rolled back; acquired locks released; GUC restored to start of subtransaction. | **PASS** | LOW | SUFFICIENT |
| **19** | **Prior Caller GUC Restoration** | Caller possessed tenant `tenant-AAA`; routine processes `tenant-BBB` | Section 13 line 2145: restores `v_prior_tenant` on normal return | Prior GUC `'tenant-AAA'` cleanly restored; connection returned to pool in pristine state. | **PASS** | LOW | SUFFICIENT |
| **20** | **Cross-Routine Lock-Order Inversion** | Dispatcher and Reconciler operating on same approval and outbox | Section 13: Both acquire L2 (`approvals`) then L3 (`approval_outbox`) | Strict ascending lock order followed by both routines; single-tuple inverse cycles prevented (`AUDIT6-03`). | **CONDITIONAL** | MEDIUM | STATIC LIMITED |
| **21** | **Trigger / FK Induced Lock Interaction** | Insert into `approval_outbox` triggers implicit FK check on `approvals` | PostgreSQL FK Implementation: implicit `FOR KEY SHARE` on `approvals` | Parent approval already locked `FOR UPDATE` prior to insert; no lock order inversion. | **CONDITIONAL** | MEDIUM | STATIC LIMITED |
| **22** | **Rogue Permissive RLS Policy** | Rogue migration adds `CREATE POLICY rogue ON approval_outbox AS PERMISSIVE ...` | Section 14 Assertion 48: `(SELECT COUNT(*) FROM pg_policies WHERE tablename = 'approval_outbox') != 2` | Schema verifier detects unexpected policy count; flags drift immediately. | **PASS** | LOW | SUFFICIENT |
| **23** | **Rogue Restrictive RLS Policy** | Rogue migration adds `CREATE POLICY rogue ON approval_outbox AS RESTRICTIVE ...` | Section 14 Assertion 48: counts ALL policies in `pg_policies` regardless of permissive/restrictive | Total policy count exceeds 2; schema verifier flags drift immediately. | **PASS** | LOW | SUFFICIENT |
| **24** | **Rogue Routine Overload** | Attacker creates `public.claim_approval_for_dispatch(TEXT)` with different args | Section 14 Assertion 65: Category 12 singleton asserts `COUNT(*) = 1` in `public` | Overload count equals 2; schema verifier flags drift immediately (`AUDIT6-04` notes schema limit). | **CONDITIONAL** | MEDIUM | SUFFICIENT |
| **25** | **PUBLIC EXECUTE on Routine Overload** | Function created with default PUBLIC execute rights | Section 14 Assertion 89: Category 16 verifies `proacl IS NULL OR aclexplode grantee = 0` | Verifier detects default or explicit PUBLIC execute grant; flags drift. | **PASS** | LOW | SUFFICIENT |
| **26** | **EXECUTE Granted Through Role Membership** | Role `agentops_worker` granted membership in `agentops_dispatcher` | Section 14 Assertion 95: Category 17 uses `has_function_privilege('agentops_worker', ...)` | `has_function_privilege` evaluates transitive role grants; flags drift immediately. | **PASS** | LOW | SUFFICIENT |
| **27** | **Search-Path Routine Shadowing** | Unqualified routine call shadowed by malicious function in user schema | Section 13 line 1833: `SET search_path = pg_catalog, extensions, pg_temp` | Function search path hardcoded to safe system schemas; immune to external shadowing. | **CONDITIONAL** | LOW | SUFFICIENT |
| **28** | **Verifier Passes Despite Catalog Mutation** | Table, constraint, or policy deleted from database | Section 14 Assertions 1–95: 95 independent catalog integrity checks | Exactly matching assertions flag drift; verifier returns non-zero drift count. | **PASS** | LOW | SUFFICIENT |
| **29** | **Retention / Purge Under Application Roles** | Application role executes `DELETE FROM operator_reconciliation_records` | Section 10 DDL: `trg_reconciliation_append_only` forbids DELETE and UPDATE | Trigger raises `RECONCILIATION_AUDIT_LOG_IMMUTABLE`; row cannot be deleted. | **PASS** | LOW | SUFFICIENT |
| **30** | **Queue Starvation & Cross-Tenant Fairness** | High-volume tenant floods queue with Class C requests | Section 13 lines 1895–1916: ordering by priority class, created_at, tenant_id | Low-priority items and non-favored tenants starved indefinitely under heavy load. | **UNPROVEN** | LOW | RUNTIME REQUIRED |


## 15. Forensic Findings with Exact Evidence

### 15.1 Finding AUDIT6-01 (CRITICAL)
- **Finding ID:** `AUDIT6-01`
- **Severity:** **`CRITICAL`**
- **Classification:** Core Dispatch Failure / PL/pgSQL Variable Overwrite & Exclusion Array Corruption
- **Target Specification:** `docs/PHASE_2_5_V3_4_10_CORRECTED_SQL_CONTRACT.md`, Section 13 lines 1895–2001; and companion specification `PHASE_2_5_V3_4_10_REVISION_1_10_CLAIM_FUNCTION_CORRECTED_SPECIFICATION.md`.
- **Exact Contract Evidence:**
  Lines 1985–2001 in Section 13:
  ```sql
  SELECT * INTO v_outbox
  FROM public.approval_outbox o
  WHERE o.outbox_id = v_outbox.outbox_id
    AND o.tenant_id = v_tenant_id
    AND o.status = 'pending_claim'
  FOR UPDATE NOWAIT;

  IF NOT FOUND THEN
      -- Candidate status changed or claimed concurrently; exclude candidate from loop
      v_excluded_outbox_ids := array_append(v_excluded_outbox_ids, v_outbox.outbox_id);
      ...
      CONTINUE;
  END IF;
  ```
- **Reproducible Technical Reasoning:**
  1. Under PostgreSQL PL/pgSQL documentation (Section 43.5.3), when `SELECT INTO` is executed without `STRICT` and returns zero rows, the target record variable (`v_outbox`) has every field set to `NULL`.
  2. If candidate status changes concurrently (claimed by another dispatcher), Step 3.3b returns 0 rows. `v_outbox` becomes completely `NULL`.
  3. Line 1994 appends `v_outbox.outbox_id` (`NULL`) to `v_excluded_outbox_ids`.
  4. On the subsequent loop iteration, Step 3.1 filters: `AND (v_excluded_outbox_ids = '{}' OR o.outbox_id != ALL(v_excluded_outbox_ids))`.
  5. In SQL ternary logic, `o.outbox_id != ALL(ARRAY[NULL::UUID])` evaluates to `NULL` (UNKNOWN/falsy) for every tuple.
  6. The `WHERE` clause evaluates to `FALSE` for all rows in the table. Step 3.1 returns 0 rows, triggering `IF NOT FOUND THEN RETURN;`.
  7. **Impact:** The 10-attempt retry loop is completely destroyed after a single race, causing the dispatcher to abort immediately.
- **Lineage:** Newly introduced in Targeted Remediation 5 (during the implementation of the Two-Stage Claim Protocol).
- **Required Remediation:** Declare `v_candidate_outbox_id UUID;` and preserve `v_candidate_outbox_id := v_outbox.outbox_id;` immediately after Step 3.1. In Step 3.3b, filter by `o.outbox_id = v_candidate_outbox_id`, and in line 1994 append `v_candidate_outbox_id`.

---

### 15.2 Finding AUDIT6-02 (HIGH)
- **Finding ID:** `AUDIT6-02`
- **Severity:** **`HIGH`**
- **Classification:** Security Architecture / Tenant Trust Boundary Misclassification
- **Target Specification:** `docs/PHASE_2_5_V3_4_10_CORRECTED_SQL_CONTRACT.md`, Section 13 comments; `docs/PHASE_2_5_V3_4_10_ARCHITECTURE.md`, Section 3.1; `docs/PHASE_2_5_V3_4_10_REVISION_1_10_CLAIM_FUNCTION_CORRECTED_SPECIFICATION.md`.
- **Exact Contract Evidence:**
  Section 13 line 1929:
  ```sql
  -- Step 3.1b: Bind transaction-local tenant context for candidate row locking and state transitions (AUDIT-REV110-02, REM5-CRIT)
  PERFORM set_config('agentops.authenticated_tenant', v_tenant_id, true);
  ```
  Accompanied by assertions in `TARGETED_REMEDIATION_5_REPORT.md` that the two-stage protocol operates under "authenticated tenant identity".
- **Reproducible Technical Reasoning:**
  1. The caller is `agentops_dispatcher` (a centralized platform daemon).
  2. The tenant ID is extracted from an untrusted queue row discovered by `agentops_queue_admin` (`SECURITY DEFINER`).
  3. The tenant GUC is therefore not "authenticated" from the caller's credentials; it is a **service-selected tenant context**.
  4. The security of this mechanism rests on internal platform boundaries: caller authentication (`SESSION_USER = 'agentops_dispatcher'`), non-login queue admin isolation, transaction-local scoping, and revocation of direct table privileges from application roles.
  5. Describing this context as an "authenticated tenant credential" misleads auditors and developers regarding the actual cryptographic and identity guarantees provided by the runtime.
- **Lineage:** Newly introduced / clarified during Remediation 5.
- **Required Remediation:** Formally revise architectural and contract documentation to designate the mechanism as a **Service-Selected Tenant Context**, explicitly enumerating the role perimeter and privilege boundaries that authorize it.

---

### 15.3 Finding AUDIT6-03 (MEDIUM)
- **Finding ID:** `AUDIT6-03`
- **Severity:** **`MEDIUM`**
- **Classification:** Concurrency Specification / Overstatement of Static Deadlock Freedom
- **Target Specification:** `docs/PHASE_2_5_V3_4_10_LOCK_ORDER_AND_TRANSACTION_MATRIX.md` and `docs/PHASE_2_5_V3_4_10_REVISION_1_10_CONCURRENCY_ANALYSIS.md`.
- **Exact Contract Evidence:**
  `LOCK_ORDER_AND_TRANSACTION_MATRIX.md` claims:
  > *"Formal Strict Ascending Row-Lock Hierarchy ... and Static Deadlock-Freedom Architecture ... Guaranteed 100% deadlock-free."*
- **Reproducible Technical Reasoning:**
  1. Static inspection confirms monotonic lock ordering across relations ($L2 \prec L3 \prec L4 \prec L5 \prec L6$), eliminating pairwise inverse-order cyclic waits on single tuples.
  2. However, `reconcile_expired_class_c_outbox` uses blocking `FOR UPDATE` at Level 4 (`approval_worker_assignments`), while `claim_approval_for_dispatch` uses `FOR UPDATE NOWAIT`.
  3. `NOWAIT` causes immediate transaction abort upon lock contention, which is a contention-backoff strategy, not a mathematical guarantee of progress or deadlock-free completion.
  4. Implicit `FOR KEY SHARE` locks introduced by foreign key checks during concurrent child inserts/updates can create complex lock-wait graphs.
  5. Therefore, global deadlock freedom under arbitrary concurrency cannot be proven statically.
- **Lineage:** Inherited and sustained from Remediation 4 and Remediation 5.
- **Required Remediation:** Formally qualify all concurrency documentation: retain single-tuple hierarchical monotonicity as statically verified, but classify global deadlock freedom and progress under arbitrary concurrency as **`UNPROVEN`** pending runtime stress validation.

---

### 15.4 Finding AUDIT6-04 (MEDIUM)
- **Finding ID:** `AUDIT6-04`
- **Severity:** **`MEDIUM`**
- **Classification:** Verification Coverage / Schema Verifier Routine Overload Scope
- **Target Specification:** `docs/PHASE_2_5_V3_4_10_CORRECTED_SQL_CONTRACT.md`, Section 14 Assertions 60–65; and `docs/PHASE_2_5_V3_4_10_REVISION_1_10_SCHEMA_VERIFIER_CONTRACT.md`.
- **Exact Contract Evidence:**
  Section 14 Assertions 60–65 query:
  ```sql
  (SELECT COUNT(*) FROM pg_catalog.pg_proc p
   JOIN pg_catalog.pg_namespace n ON n.oid = p.pronamespace
   WHERE n.nspname = 'public' AND p.proname = '...') != 1
  ```
- **Reproducible Technical Reasoning:**
  1. Category 12 singleton assertions verify that exactly one function with `prokind = 'f'` exists in schema `public`.
  2. If an overload or conflicting routine is created in another schema (e.g. `extensions` or an unmanaged schema), Category 12 does not detect it.
  3. While canonical routines enforce `search_path = pg_catalog, extensions, pg_temp`, external callers invoking routines without explicit schema qualification could be vulnerable to resolution hijacking if the caller session's `search_path` includes the rogue schema before `public`.
- **Lineage:** Newly introduced in Remediation 5 (during the creation of Category 12).
- **Required Remediation:** Document that Category 12 is explicitly schema-scoped to `public`. Enforce an architectural rule requiring all application and test code to invoke database functions using fully-qualified identifiers (`public.create_approval`, etc.).

---

## 16. Static-Proof Versus Runtime-Proof Boundary

The Master Audit Commission explicitly required establishing a rigorous boundary between properties that can be proven via static analysis and properties that require authorized runtime testing:

```
+──────────────────────────────────────────────────+──────────────────────────────────────────────────+
| Statically Proven Properties (Track 1 Scope)     | Runtime-Dependent Properties (Track 2 / Tests)   |
+──────────────────────────────────────────────────+──────────────────────────────────────────────────+
| 1. Syntactic DDL & PL/pgSQL contract validity    | 1. Query execution plans & index utilization     |
| 2. PostgreSQL role privilege boundaries          | 2. Actual throughput and Top-N sort latency      |
| 3. RLS policy combination boolean logic          | 3. Lock contention distributions under load      |
| 4. Single-tuple monotonic lock hierarchy         | 4. Deadlock freedom under arbitrary concurrency  |
| 5. Transaction-local GUC assignment & rollback   | 5. Multi-dispatcher starvation freedom           |
| 6. PL/pgSQL variable assignment failure modes    | 6. Cross-tenant queue scheduling fairness        |
| 7. Catalog assertion predicate correctness       | 7. Redis/Valkey atomic SETNX lease coordination  |
| 8. Append-only trigger DML immutability          | 8. End-to-end crash-recovery state consistency   |
+──────────────────────────────────────────────────+──────────────────────────────────────────────────+
```

Static analysis is fully capable of identifying structural bugs (such as `AUDIT6-01` variable nullification), privilege escalation paths, and catalog assertion logic errors. However, claim throughput, query plan index scans, and starvation freedom **must never be certified without authorized runtime benchmarking on live PostgreSQL and Redis engines**.

---

## 17. Final Track 1 Recommendation & Targeted Remediation 6 Roadmap

### 17.1 Governance Gate Recommendation
$$\mathbf{TRACK\ 1\ STATUS:\ HOLD\ —\ REMEDIATION\ 6\ REQUIRED}$$

$$\mathbf{TRACK\ 2\ STATUS:\ BLOCKED}$$

$$\mathbf{TRACK\ 3\ STATUS:\ BLOCKED}$$

Track 1 **cannot be approved** in its current state due to the presence of Critical finding `AUDIT6-01` (which renders the dispatcher retry loop completely non-functional under candidate contention). Approval remains on `HOLD` pending Targeted Remediation 6.

### 17.2 Targeted Remediation 6 Roadmap
To achieve approval for progression to an authorized runtime testing review, the platform team must execute a surgical, targeted Remediation 6:

1. **Resolve `AUDIT6-01` in Section 13 `claim_approval_for_dispatch`:**
   - In `DECLARE`, declare `v_candidate_outbox_id UUID;` and `v_candidate_approval_id UUID;`.
   - Immediately following Step 3.1 candidate discovery, preserve `v_candidate_outbox_id := v_outbox.outbox_id;` and `v_candidate_approval_id := v_outbox.approval_id;`.
   - In Step 3.2, use `v_candidate_approval_id`.
   - In Step 3.3b, use `v_candidate_outbox_id` in the `WHERE` clause: `WHERE o.outbox_id = v_candidate_outbox_id AND o.tenant_id = v_tenant_id AND o.status = 'pending_claim' FOR UPDATE NOWAIT;`.
   - In Step 3.3b failure branch (line 1994), append `v_candidate_outbox_id` to `v_excluded_outbox_ids` (guaranteeing that a non-null UUID is appended).
   - In Step 3.3b failure branch, also append to `v_excluded_outbox_ids` in the `lock_not_available` exception handler.
2. **Resolve `AUDIT6-02` in Contract & Architecture Documentation:**
   - Update `PHASE_2_5_V3_4_10_ARCHITECTURE.md`, `PHASE_2_5_V3_4_10_CORRECTED_SQL_CONTRACT.md`, and `PHASE_2_5_V3_4_10_REVISION_1_10_CLAIM_FUNCTION_CORRECTED_SPECIFICATION.md` to classify the tenant GUC context as a **Service-Selected Tenant Context**, documenting the dispatcher daemon role boundary and internal security perimeter.
3. **Resolve `AUDIT6-03` in Concurrency Documentation:**
   - Update `LOCK_ORDER_AND_TRANSACTION_MATRIX.md` and `CONCURRENCY_ANALYSIS.md` to explicitly classify global deadlock freedom and progress under arbitrary concurrent interleavings as `UNPROVEN` pending runtime testing.
4. **Resolve `AUDIT6-04` in Verification Documentation:**
   - Document Category 12 singleton assertions as schema-scoped to `public`, and enforce mandatory schema qualification for routine calls.
5. **Synchronize All Companion Documents & Maintain 100% Mirror Parity:**
   - Synchronize all 8 companion documents and verify exact byte and hash parity between `PHASE_2_5_V3_4_10_CORRECTED_SQL_CONTRACT.md` and `PHASE_2_5_V3_4_10_REVISION_1_10_CORRECTED_SQL_CONTRACT.md`.
6. **Submit for Independent Adversarial Audit 7:**
   - Commission Independent Audit 7 to verify the targeted corrections prior to considering any request to authorize the Track 1 runtime validation gate.

---
**END OF INDEPENDENT AUDIT REPORT (AGENTOPS-PHASE-2.5-TRACK-1-AUDIT-06)**
