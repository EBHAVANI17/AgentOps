# build_part2.py
# Sections 5 - 7 of Audit 7 Report

def get_part2():
    return """## 5. Full Candidate Identity & Retry-Path Reconstruction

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
- `v_candidate_outbox_id` $\\rightarrow$ `UUID` (Exact match with `outbox_id UUID PRIMARY KEY`)
- `v_candidate_approval_id` $\\rightarrow$ `UUID` (Exact match with `approval_id UUID NOT NULL`)
- `v_candidate_tenant_id` $\\rightarrow$ `TEXT` (Exact match with `tenant_id TEXT NOT NULL`)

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

Let $\\mathcal{E} = \\text{v\\_excluded\\_outbox\\_ids}$ be the exclusion array of type `UUID[]`, and let $x = \\text{o.outbox_id}$ be the candidate identifier of type `UUID NOT NULL`.

Under standard ANSI SQL / PostgreSQL three-valued logic, expressions evaluate to $\\{\\text{TRUE}, \\text{FALSE}, \\text{UNKNOWN}\\}$. In a `WHERE` clause, only tuples evaluating strictly to $\\text{TRUE}$ are returned; tuples evaluating to $\\text{FALSE}$ or $\\text{UNKNOWN}$ are discarded.

### 6.2 Exhaustive Permutation Analysis

| Permutation | Array State $\\mathcal{E}$ | Candidate $x$ | Expression $\\mathcal{E} = \\{\\}$ | Membership $x = \\text{ANY}(\\mathcal{E})$ | Negation $\\text{NOT}(x = \\text{ANY}(\\mathcal{E}))$ | Overall Predicate $(\\mathcal{E} = \\{\\}) \\lor \\text{NOT}(\\dots)$ | Filter Result |
|:---:|:---|:---:|:---:|:---:|:---:|:---:|:---:|
| **Case 1** | Empty: `'{}'::UUID[]` | Valid UUID | **TRUE** | $\\text{FALSE}$ | $\\text{TRUE}$ | $\\mathbf{TRUE}$ (short-circuits) | **Included** |
| **Case 2a** | Non-empty: `ARRAY[u_1, u_2]` | $x \\in \\{u_1, u_2\\}$ | **FALSE** | **TRUE** | **FALSE** | $\\mathbf{FALSE}$ | **Excluded** |
| **Case 2b** | Non-empty: `ARRAY[u_1, u_2]` | $x \\notin \\{u_1, u_2\\}$ | **FALSE** | **FALSE** | **TRUE** | $\\mathbf{TRUE}$ | **Included** |
| **Case 3** | NULL Array: `NULL::UUID[]` | Valid UUID | $\\text{UNKNOWN}$ | $\\text{UNKNOWN}$ | $\\text{UNKNOWN}$ | $\\mathbf{UNKNOWN}$ | **Excluded (All rows wedged)** |
| **Case 4a** | Poisoned: `ARRAY[u_1, NULL]` | $x = u_1$ | **FALSE** | **TRUE** | **FALSE** | $\\mathbf{FALSE}$ | **Excluded** |
| **Case 4b** | Poisoned: `ARRAY[u_1, NULL]` | $x \\neq u_1$ | **FALSE** | $\\text{UNKNOWN}$ | $\\text{UNKNOWN}$ | $\\mathbf{UNKNOWN}$ | **Excluded (All rows wedged)** |
| **Case 5** | Any Array | $x \\text{ IS NULL}$ | N/A | N/A | N/A | N/A | **Impossible (Schema invariant)** |

### 6.3 Proof of Invariant Non-Poisoning
To prove that Case 3 and Case 4 can never occur in the execution of `claim_approval_for_dispatch`, we examine the inductive lifecycle of `v_excluded_outbox_ids`:

1. **Base Case (Initialization):**
   Line 1845 declares:
   `v_excluded_outbox_ids UUID[] := '{}';`
   At routine invocation, $\\mathcal{E}_0 = \\{\\}$. $\\mathcal{E}_0 \\neq \\text{NULL}$ and $\\text{card}(\\mathcal{E}_0) = 0$. Case 1 holds.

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
   - Under PostgreSQL specification (Section 9.19), `array_append(arr, elem)` where $\\text{arr}$ is a non-null 1-D array and $\\text{elem}$ is non-null produces a valid 1-D array containing $\\text{arr} \\cup \\{\\text{elem}\\}$, with zero null elements.
   - If $v_k \\neq \\text{NULL}$, then $\\mathcal{E}_{k} = \\text{array\\_append}(\\mathcal{E}_{k-1}, v_k)$ contains strictly non-null UUID elements.
   - No code path exists where `v_excluded_outbox_ids` is reassigned to `NULL` or where a `NULL` scalar can be appended.

3. **Storage Schema Guarantee (Case 5 Impossibility):**
   The column `public.approval_outbox.outbox_id` is defined as `UUID PRIMARY KEY`. By PostgreSQL definition, primary key columns are constrained with `NOT NULL` and enforced by an underlying unique index. Therefore, $o.\\text{outbox_id} \\neq \\text{NULL}$ for every tuple in the relation.

**Mathematical Conclusion:** The exclusion-array predicate strictly evaluates to $\\mathbf{TRUE}$ (for eligible candidates) or $\\mathbf{FALSE}$ (for previously contended candidates). The evaluation of $\\mathbf{UNKNOWN}$ is **provably impossible** across all iterations. `AUDIT6-01` is formally closed.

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
"""
