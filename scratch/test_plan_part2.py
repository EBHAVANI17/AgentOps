# test_plan_part2.py
# Categories D, E, F + Harness Architecture & Automation Orchestration Framework

def get_test_plan_part2():
    return r"""## 5. Test Category D: Concurrency and Deadlock Testing

| Test ID | Test Name | Execution Mode | Target Component |
|:---|:---|:---:|:---|
| `TEST-CON-01` | Multi-Dispatcher Concurrent Queue Drain | Orchestrated | Contention on Shared Queue |
| `TEST-CON-02` | Multi-Tenant Interleaved Dispatch | Orchestrated | Interleaved Cross-Tenant Contention |
| `TEST-CON-03` | Competing Approval Claims (Race Condition) | Orchestrated | Two Dispatchers on Single Row |
| `TEST-CON-04` | Outbox Row Contention & Skip Handling | Orchestrated | `approval_outbox` Lock Race |
| `TEST-CON-05` | Parent Approval Row Contention | Orchestrated | `approvals` Lock Race |
| `TEST-CON-06` | Foreign Key Lock Interactions | Orchestrated | Foreign-Key `FOR KEY SHARE` Interleaving |
| `TEST-CON-07` | Zero Deadlock Engine Verification | Orchestrated | Lock Order Monotonicity Validation |
| `TEST-CON-08` | High-Contention Jittered Retry Behavior | Orchestrated | Multi-Worker Jittered Contention |
| `TEST-CON-09` | Transaction Rollback & Partial Failure Cleanup | Automated | Failure Path Atomicity |
| `TEST-CON-10` | Queue Starvation Empirical Measurement | Orchestrated | Drain Rate under Sustained Load |
| `TEST-CON-11` | Cross-Tenant Queue Fairness Measurement | Orchestrated | Tenant Allocation Proportionality |

### TEST-CON-01: Multi-Dispatcher Concurrent Queue Drain
- **Objective:** Verify 10 concurrent dispatchers draining a 100-item queue without data corruption or lockouts.
- **Setup:** 10 worker threads (`dispatcher-1` to `dispatcher-10`), 100 pending outbox records across 5 tenants.
- **Execution Steps:**
  1. Synchronize all 10 threads using `threading.Barrier(10)`.
  2. Each thread executes a claim loop until the queue is exhausted.
  3. Record claimed outbox IDs per thread.
- **Expected Result:** Exactly 100 claims processed. Every outbox ID is claimed exactly once. Zero duplicate dispatches.
- **Failure Condition:** Duplicate claim on any outbox ID; deadlock detected (SQLSTATE `40P01`).
- **Evidence to Capture:** Dispatch log, unique claim set verification (`len(set(claimed)) == 100`).

### TEST-CON-02: Multi-Tenant Interleaved Dispatch
- **Objective:** Verify concurrent dispatchers processing candidates interleaved across different tenants.
- **Setup:** 20 outbox records alternating: Tenant A, Tenant B, Tenant A, Tenant B.
- **Execution Steps:**
  1. 4 concurrent dispatchers claim rows simultaneously.
- **Expected Result:** Claims complete across both tenants with zero GUC contamination between sessions.
- **Failure Condition:** Tenant A dispatcher sees Tenant B row; GUC leak.
- **Evidence to Capture:** Per-session audit log displaying tenant consistency.

### TEST-CON-03: Competing Approval Claims (Race Condition)
- **Objective:** Two dispatchers simultaneously attempt to claim the exact same single pending outbox candidate.
- **Setup:** Exactly 1 pending approval outbox candidate $O_1$.
- **Execution Steps:**
  1. Release two dispatcher threads at the exact same millisecond using hardware barrier.
- **Expected Result:** Exactly one thread claims $O_1$ successfully. The second thread catches `NOWAIT` contention or discovers 0 rows, and exits cleanly.
- **Failure Condition:** Both threads report success; unhandled crash.
- **Evidence to Capture:** Return status of both threads (1 claimed, 1 empty).

### TEST-CON-04: Outbox Row Contention & Skip Handling
- **Objective:** Test contention on the Level 3 outbox row lock when candidate discovery succeeds but outbox row is locked before Step 3.3b.
- **Setup:** Session 1 acquires lock on outbox row $O_1$ after candidate discovery.
- **Execution Steps:**
  1. Session 2 executes `claim_approval_for_dispatch`.
- **Expected Result:** Session 2 catches `lock_not_available` at Step 3.3b, appends $O_1$ to excluded array, and claims candidate $O_2$.
- **Failure Condition:** Session 2 blocks indefinitely; session 2 crashes.
- **Evidence to Capture:** Session 2 query plan and execution trace.

### TEST-CON-05: Parent Approval Row Contention
- **Objective:** Verify contention handling when Level 2 parent approval row is locked by an external reconciliation task.
- **Setup:** Session 1 holds `SELECT ... FOR UPDATE` on parent approval $A_1$.
- **Execution Steps:**
  1. Dispatcher session attempts to claim candidate for $A_1$.
- **Expected Result:** Dispatcher catches `55P03` on $A_1$, rolls back subtransaction, excludes candidate, and proceeds.
- **Failure Condition:** Dispatcher blocks on reconciliation task.
- **Evidence to Capture:** PostgreSQL server log showing non-blocking contention handling.

### TEST-CON-06: Foreign Key Lock Interactions
- **Objective:** Verify that concurrent foreign-key validation on `approval_worker_assignments` does not deadlock with `FOR SHARE` locks on `system_actors`.
- **Setup:** 5 threads inserting worker assignments while 5 threads execute `claim_approval_for_dispatch` locking `system_actors`.
- **Execution Steps:**
  1. Execute 500 concurrent operations for 30 seconds.
- **Expected Result:** Zero deadlocks (`SQLSTATE 40P01`). PostgreSQL foreign-key `FOR KEY SHARE` locks cooperate with `FOR SHARE` locks without cyclic dependency.
- **Failure Condition:** Any `40P01 deadlock detected` error.
- **Evidence to Capture:** Database deadlock log and error reports.

### TEST-CON-07: Zero Deadlock Engine Verification
- **Objective:** Empirically demonstrate zero deadlocks across all 4 internal lock order levels ($L2 \prec L3 \prec L4 \prec L5$).
- **Setup:** 20 client connections running high-frequency competing claims on 50 shared approvals.
- **Execution Steps:**
  1. Execute 2,000 claim attempts over 60 seconds with zero sleep.
- **Expected Result:** Zero deadlock exceptions. All contention is handled via non-blocking `55P03` exclusions.
- **Failure Condition:** Single occurrence of `40P01`.
- **Evidence to Capture:** `pg_stat_database` deadlock counter delta (`deadlocks == 0`).

### TEST-CON-08: High-Contention Jittered Retry Behavior
- **Objective:** Verify application-level jittered retry when dispatcher encounters queue contention.
- **Setup:** Simulate 5 dispatchers competing for a sparse queue of 3 items.
- **Execution Steps:**
  1. Run dispatchers with exponential backoff and randomized jitter (10ms–100ms).
- **Expected Result:** All 3 items claimed within 500ms; zero persistent lock-outs.
- **Failure Condition:** Livelock; threads spinning without progress.
- **Evidence to Capture:** Time-to-drain distribution curve.

### TEST-CON-09: Transaction Rollback & Partial Failure Cleanup
- **Objective:** Verify complete atomicity when an unhandled error occurs during claim.
- **Setup:** Inject a synthetic constraint failure or simulated node termination during claim.
- **Execution Steps:**
  1. Trigger abort during mutation.
  2. Inspect table state.
- **Expected Result:** Zero partial state updates. Outbox, approvals, and assignments remain in pre-claim state.
- **Failure Condition:** Orphaned updates; inconsistent table state.
- **Evidence to Capture:** Database consistency check post-rollback.

### TEST-CON-10: Queue Starvation Empirical Measurement
- **Objective:** Measure maximum latency and starvation risk under sustained high-volume load.
- **Setup:** Continuously insert 20 new candidates/second while 5 dispatchers drain the queue.
- **Execution Steps:**
  1. Run workload for 5 minutes.
  2. Measure time from outbox `created_at` to claim timestamp.
- **Expected Result:** Candidates older than 120 seconds receive age-promotion priority and are drained before newer candidates.
- **Failure Condition:** Candidate age exceeds 300 seconds without claim.
- **Evidence to Capture:** Latency histogram and maximum age at dispatch.

### TEST-CON-11: Cross-Tenant Queue Fairness Measurement
- **Objective:** Quantify candidate drain distribution across high-volume vs. low-volume tenants.
- **Setup:** Tenant Alpha submits 100 approvals; Tenant Beta submits 10 approvals.
- **Execution Steps:**
  1. 2 dispatchers process the queue.
  2. Track drain order of Tenant Beta approvals.
- **Expected Result:** Measure empirical fairness ratio. Formal confirmation that static specification does not guarantee round-robin fairness.
- **Failure Condition:** None (measurement and empirical characterization test).
- **Evidence to Capture:** Empirical drain sequence curve.

---

## 6. Test Category E: Security and Privilege Tests

| Test ID | Test Name | Execution Mode | Target Component |
|:---|:---|:---:|:---|
| `TEST-SEC-01` | Application-Role Direct Table Access Revocation | Automated | `REVOKE ALL ON ALL TABLES` |
| `TEST-SEC-02` | PUBLIC Execute Privilege Revocation | Automated | `REVOKE ALL ON FUNCTION ... FROM PUBLIC` |
| `TEST-SEC-03` | `agentops_queue_admin` Table Access Boundary | Automated | Least-Privilege Relation Verification |
| `TEST-SEC-04` | Sensitive Column UPDATE Privilege Prohibition | Automated | `system_actors` Sensitive Columns |
| `TEST-SEC-05` | `updated_at` Column-Level Privilege Boundary | Automated | `system_actors.updated_at` Permitted |
| `TEST-SEC-06` | Non-Login Role Enforcement | Automated | `NOLOGIN` on `agentops_queue_admin` |
| `TEST-SEC-07` | Unauthorized Caller Execution Denial | Automated | `claim_approval_for_dispatch` Caller Check |
| `TEST-SEC-08` | Direct Table Mutation Prevention | Automated | Application Role Mutation Block |
| `TEST-SEC-09` | RLS Policy Bypass Prevention (`NOBYPASSRLS`) | Automated | `NOBYPASSRLS` Catalog Enforcement |
| `TEST-SEC-10` | SQL Injection & Search Path Integrity | Automated | Hardened `search_path` |

### TEST-SEC-01: Application-Role Direct Table Access Revocation
- **Objective:** Verify that `agentops_runtime`, `agentops_dispatcher`, `agentops_scheduler`, and `agentops_worker` have zero direct access to any table.
- **Setup:** Connect as `agentops_dispatcher`.
- **Execution Steps:**
  1. Attempt `SELECT * FROM public.approval_outbox;`.
  2. Attempt `INSERT INTO public.approvals DEFAULT VALUES;`.
- **Expected Result:** Both statements fail immediately with `42501 permission denied for relation`.
- **Failure Condition:** Statement succeeds; any data returned or inserted.
- **Evidence to Capture:** SQLSTATE `42501` error messages for each application role.

### TEST-SEC-02: PUBLIC Execute Privilege Revocation
- **Objective:** Verify that `PUBLIC` cannot execute any AgentOps stored procedure.
- **Setup:** Connect as an unprivileged database user without role grants.
- **Execution Steps:**
  1. Attempt `SELECT * FROM public.claim_approval_for_dispatch('test', 60, NULL);`.
  2. Attempt `SELECT public.create_approval(...);`.
- **Expected Result:** Both calls fail with `42501 permission denied for function`.
- **Failure Condition:** Function executes.
- **Evidence to Capture:** Permission denied exception log.

### TEST-SEC-03: `agentops_queue_admin` Table Access Boundary
- **Objective:** Verify that `agentops_queue_admin` cannot access unrelated security tables.
- **Setup:** Evaluate permissions of `agentops_queue_admin` on `gateway_security_config`, `gateway_attestation_audit_records`, and `approval_results`.
- **Execution Steps:**
  1. Query `has_table_privilege('agentops_queue_admin', 'public.gateway_security_config', 'SELECT')`.
  2. Query `has_table_privilege('agentops_queue_admin', 'public.approval_results', 'SELECT')`.
- **Expected Result:** All return `FALSE`.
- **Failure Condition:** Any returns `TRUE`.
- **Evidence to Capture:** Privilege evaluation query output.

### TEST-SEC-04: Sensitive Column UPDATE Privilege Prohibition
- **Objective:** Verify that `agentops_queue_admin` has zero UPDATE privilege on sensitive actor columns.
- **Setup:** Query `has_column_privilege` for `agentops_queue_admin` on `public.system_actors`.
- **Execution Steps:**
  1. Test columns: `actor_id`, `tenant_id`, `actor_type`, `status`, `public_key_hex`, `assigned_tools`, `created_at`.
- **Expected Result:** Every call returns `FALSE`.
- **Failure Condition:** Any returns `TRUE`.
- **Evidence to Capture:** Column privilege verification table.

### TEST-SEC-05: `updated_at` Column-Level Privilege Boundary
- **Objective:** Verify that `agentops_queue_admin` holds UPDATE privilege strictly on `updated_at`.
- **Setup:** Query `has_column_privilege('agentops_queue_admin', 'public.system_actors', 'updated_at', 'UPDATE')`.
- **Execution Steps:**
  1. Execute query.
- **Expected Result:** Returns `TRUE`.
- **Failure Condition:** Returns `FALSE`.
- **Evidence to Capture:** Query output.

### TEST-SEC-06: Non-Login Role Enforcement
- **Objective:** Verify that no client can authenticate directly as `agentops_queue_admin`.
- **Setup:** Attempt client connection using user `agentops_queue_admin`.
- **Execution Steps:**
  1. Connect via `psql -U agentops_queue_admin`.
- **Expected Result:** Connection rejected: `FATAL: role "agentops_queue_admin" is not permitted to log in`.
- **Failure Condition:** Connection succeeds.
- **Evidence to Capture:** PostgreSQL connection failure log.

### TEST-SEC-07: Unauthorized Caller Execution Denial
- **Objective:** Verify Step 1 caller check in `claim_approval_for_dispatch`.
- **Setup:** Connect as `agentops_worker` or `agentops_scheduler`.
- **Execution Steps:**
  1. Call `public.claim_approval_for_dispatch('inst', 60, NULL);`.
- **Expected Result:** Fails with `UNAUTHORIZED_CALLER: Session role ... is not authorized to claim dispatches` (SQLSTATE `42501`).
- **Failure Condition:** Procedure proceeds past authorization check.
- **Evidence to Capture:** Exact exception message.

### TEST-SEC-08: Direct Table Mutation Prevention
- **Objective:** Verify append-only trigger on `operator_reconciliation_records`.
- **Setup:** Connect as `agentops_db_owner`.
- **Execution Steps:**
  1. Attempt `UPDATE public.operator_reconciliation_records SET notes = 'tampered';`.
  2. Attempt `DELETE FROM public.operator_reconciliation_records;`.
- **Expected Result:** Trigger `trg_reconciliation_append_only` raises `MUTATION_DISALLOWED` (SQLSTATE `42501`).
- **Failure Condition:** Row updated or deleted.
- **Evidence to Capture:** Trigger exception output.

### TEST-SEC-09: RLS Policy Bypass Prevention (`NOBYPASSRLS`)
- **Objective:** Verify that `agentops_queue_admin` and application roles have `NOBYPASSRLS` set.
- **Setup:** Query `pg_roles` for `rolbypassrls`.
- **Execution Steps:**
  1. Check all AgentOps service and application roles.
- **Expected Result:** All roles report `rolbypassrls = false`.
- **Failure Condition:** Any role has bypass privileges.
- **Evidence to Capture:** Catalog dump of `pg_roles`.

### TEST-SEC-10: SQL Injection & Search Path Integrity
- **Objective:** Verify routines operate safely against schema hijacking attempts.
- **Setup:** Create a rogue table or operator in a user-controlled schema.
- **Execution Steps:**
  1. Execute canonical procedures.
- **Expected Result:** Procedures resolve only within `pg_catalog, extensions, pg_temp`. External schemas ignored.
- **Failure Condition:** Hijacked operator or function executed.
- **Evidence to Capture:** Routine execution trace.

---

## 7. Test Category F: Reconciliation and Recovery

| Test ID | Test Name | Execution Mode | Target Component |
|:---|:---|:---:|:---|
| `TEST-REC-01` | Expired Class C Outbox Reconciliation | Automated | `reconcile_expired_class_c_outbox` |
| `TEST-REC-02` | Reconciliation Idempotency | Automated | Repeated Execution Stability |
| `TEST-REC-03` | Active Lease Skip Verification | Automated | Unexpired Lease Protection |
| `TEST-REC-04` | Multi-Batch Reconciliation Execution | Automated | Batch Limiting & Cursor Advance |
| `TEST-REC-05` | Append-Only Audit Ledger Verification | Automated | Reconciliation Audit Record Generation |
| `TEST-REC-06` | Foreign Key Referential Stability | Automated | `ON DELETE RESTRICT` Preservation |
| `TEST-REC-07` | Recovery Post Aborted Claim Transaction | Automated | Zero Poisoning of Next Transaction |
| `TEST-REC-08` | Operator Manual Resolution Boundary | Automated | `resolve_ambiguous_class_c_approval` |

### TEST-REC-01: Expired Class C Outbox Reconciliation
- **Objective:** Verify that expired Class C outbox records are detected and transitioned to `'reconciled'` or `'pending_operator_resolution'`.
- **Setup:** Create Class C outbox record with `claim_lease_expires_at` in the past.
- **Execution Steps:**
  1. Connect as `agentops_scheduler`.
  2. Call `SELECT * FROM public.reconcile_expired_class_c_outbox(50);`.
- **Expected Result:** Outbox record transitioned; reconciliation audit record inserted in `operator_reconciliation_records`.
- **Failure Condition:** Expired record remains unprocessed; audit record missing.
- **Evidence to Capture:** Reconciled outbox and reconciliation records.

### TEST-REC-02: Reconciliation Idempotency
- **Objective:** Verify calling reconciler repeatedly produces zero unintended mutations.
- **Setup:** Execute `TEST-REC-01`.
- **Execution Steps:**
  1. Immediately call `reconcile_expired_class_c_outbox(50)` again.
- **Expected Result:** Returns 0 processed records. Zero state changes.
- **Failure Condition:** Duplicate audit records inserted; re-processing of already reconciled records.
- **Evidence to Capture:** Zero-row result set and audit table count stability.

### TEST-REC-03: Active Lease Skip Verification
- **Objective:** Verify records with active (unexpired) claim leases are never reconciled.
- **Setup:** Insert outbox record with `claim_lease_expires_at = clock_timestamp() + interval '60 seconds'`.
- **Execution Steps:**
  1. Call reconciler.
- **Expected Result:** Record is ignored and retains active claim status.
- **Failure Condition:** Active lease terminated prematurely.
- **Evidence to Capture:** Record status remaining `'claimed'`.

### TEST-REC-04: Multi-Batch Reconciliation Execution
- **Objective:** Verify batch size limiting and multi-batch completion.
- **Setup:** Insert 150 expired outbox records.
- **Execution Steps:**
  1. Call reconciler with `p_batch_size = 50` three times.
- **Expected Result:** Exactly 50 records processed per call. All 150 reconciled after 3 calls.
- **Failure Condition:** Batch size exceeded; partial batch failure.
- **Evidence to Capture:** Per-call processed count.

### TEST-REC-05: Append-Only Audit Ledger Verification
- **Objective:** Verify reconciliation audit record content integrity.
- **Setup:** Successful execution of `reconcile_expired_class_c_outbox`.
- **Execution Steps:**
  1. Query `operator_reconciliation_records`.
- **Expected Result:** Record contains valid `tenant_id`, `outbox_id`, `approval_id`, and `reconciliation_decision`.
- **Failure Condition:** Incomplete audit trail.
- **Evidence to Capture:** Record projection.

### TEST-REC-06: Foreign Key Referential Stability
- **Objective:** Verify that `ON DELETE RESTRICT` prevents accidental deletion of parent records.
- **Setup:** Populated approval with child outbox and assignments.
- **Execution Steps:**
  1. Attempt `DELETE FROM public.approvals WHERE approval_id = ...`.
- **Expected Result:** Rejected with `23503 foreign_key_violation`.
- **Failure Condition:** Cascade delete occurs.
- **Evidence to Capture:** Foreign key violation error.

### TEST-REC-07: Recovery Post Aborted Claim Transaction
- **Objective:** Verify that if client connection dies mid-transaction, PostgreSQL rolls back all locks and next transaction operates normally.
- **Setup:** Client acquires locks in Step 3.2 and suddenly closes socket.
- **Execution Steps:**
  1. Next dispatcher attempts claim on same candidate.
- **Expected Result:** Candidate claimed successfully (locks released on connection drop). Zero dangling locks.
- **Failure Condition:** Candidate permanently locked.
- **Evidence to Capture:** Successful claim by subsequent transaction.

### TEST-REC-08: Operator Manual Resolution Boundary
- **Objective:** Verify `resolve_ambiguous_class_c_approval` can transition an ambiguous outbox record.
- **Setup:** Create outbox in `'pending_operator_resolution'`.
- **Execution Steps:**
  1. Connect as `agentops_db_owner`.
  2. Execute `resolve_ambiguous_class_c_approval` with valid operator evidence.
- **Expected Result:** Outbox marked `'resolved'`; audit justification recorded.
- **Failure Condition:** Resolution fails.
- **Evidence to Capture:** Updated outbox record.

---

## 8. Test Harness Architecture & Automation Orchestration Framework

### 8.1 Isolated Disposable Container Specification
The runtime test harness requires a dedicated, ephemeral container configured as follows:

```yaml
version: '3.8'
services:
  agentops-postgres-test:
    image: postgres:16-bookworm
    container_name: agentops_pg16_disposable_test
    environment:
      POSTGRES_DB: agentops_test
      POSTGRES_USER: agentops_bootstrap
      POSTGRES_PASSWORD: TestBootstrapPassword2026!
      POSTGRES_INITDB_ARGS: "--encoding=UTF8 --lc-collate=C --lc-ctype=C"
    command: >
      postgres
      -c shared_buffers=256MB
      -c max_connections=100
      -c log_lock_waits=on
      -c deadlock_timeout=100ms
      -c log_min_messages=warning
    tmpfs:
      - /var/lib/postgresql/data:rw,noexec,nosuid,size=1024m
    ports:
      - "127.0.0.1:54329:5432"
```

### 8.2 Multi-Connection Barrier Orchestration Pattern
To execute controlled concurrency tests (e.g., `TEST-CON-01`, `TEST-CON-03`, `TEST-CON-07`), the test framework uses Python's `threading.Barrier`:

```python
import threading
import psycopg

def worker_task(barrier, worker_id, results):
    # Establish dedicated database connection
    conn = psycopg.connect("postgresql://agentops_dispatcher:pass@127.0.0.1:54329/agentops_test")
    try:
        # Wait for all worker threads to reach readiness point
        barrier.wait()
        
        # Exact simultaneous execution
        with conn.cursor() as cur:
            cur.execute("SELECT * FROM public.claim_approval_for_dispatch(%s, 60, 'class_a');", (f"disp-{worker_id}",))
            results[worker_id] = cur.fetchall()
            conn.commit()
    finally:
        conn.close()

def run_concurrent_test(num_workers=10):
    barrier = threading.Barrier(num_workers)
    results = {}
    threads = []
    for i in range(num_workers):
        t = threading.Thread(target=worker_task, args=(barrier, i, results))
        threads.append(t)
        t.start()
    for t in threads:
        t.join()
    return results
```

### 8.3 Test Runner Command Matrix
When authorized by the governance authority, the test suite executes sequentially:

```bash
# 1. Boot ephemeral test container
docker compose -f tests/docker-compose.test.yml up -d

# 2. Wait for healthcheck readiness
docker compose -f tests/docker-compose.test.yml exec agentops-postgres-test pg_isready -U agentops_bootstrap

# 3. Execute Automated Schema & Security Suite (Categories A, B, E)
pytest tests/db/test_schema_and_security.py -v

# 4. Execute Functional Claim & Reconciliation Suite (Categories C, F)
pytest tests/db/test_claim_and_reconciliation.py -v

# 5. Execute Controlled Concurrency & Deadlock Stress Suite (Category D)
python tests/db/orchestrate_concurrency_stress.py --workers 10 --iterations 500

# 6. Teardown and delete disposable container
docker compose -f tests/docker-compose.test.yml down -v
```

---

## 9. Conclusion & Execution Prerequisite Gate

$$\mathbf{TEST\ SUITE\ STATUS:\ PREPARED\ —\ AWAITING\ GOVERNANCE\ COMMISSION}$$

This test plan defines the complete verification envelope for AgentOps Phase 2.5 Track 1. Execution of this suite remains strictly gated pending formal user authorization of the PostgreSQL 16 test harness.
"""

def main():
    print("test_plan_part2.py ready")

if __name__ == "__main__":
    main()
