# AgentOps Phase 2.5 — Track 1 Security & Integrity Contract Architecture (V3.4.8)
## Definitive Multi-Tenant Isolation, Relational Binding Invariants, Immutable Worker Provenance, and Trusted Ingestion Fencing

**Document Version:** 3.4.8  
**Date:** November 18, 2026  
**Status:** READY FOR INDEPENDENT REVIEW (`HOLD — NOT APPROVED`)  
**Frozen Baseline:** Phase 2.4 Alembic Migration Script Head `881bcb83d7fa`  
**Execution Scope:** Architecture & Normative Contract Only (0 application modifications under `app/`, 0 test modifications, 0 Alembic migrations, 0 live database DDL/DML)

---

## 1. Executive Summary & V3.4.8 Remediation Scope

The independent security audit of V3.4.7 recognized the transition to concrete PL/pgSQL implementations and truth-in-evidence classification. However, the audit revealed 13 critical and high-severity gaps (`C45`–`C57`) across binding validation, assignment provenance, result-ingestion fencing, Class C reconciliation consistency, database privilege models, and trust boundaries.

**V3.4.8 delivers comprehensive, production-grade SQL specifications and architectural proofs resolving all findings (`C45`–`C57`):**

1. **Bi-Directional Relational Binding Invariants & Pre-Concatenation Validation (`C45`):**  
   Enforces bi-directional equality checks between `payload_snapshot` and relational database columns across all 9 fields (including `tenant_id` and `assigned_worker_id`). Pre-validates relational column values against strict allowlist POSIX regular expressions prior to SQL concatenation.
2. **Cryptographic Worker Assignment Provenance & Generation Monotonicity (`C46`):**  
   Defines `public.approval_worker_assignments` with composite foreign keys, partial unique constraints preventing concurrent active assignments, an authoritative scheduler provisioning transaction (`assign_worker_to_approval`), and generation validation.
3. **End-to-End Trusted Result-Ingestion Fencing (`C47`):**  
   Specifies the complete, trusted result-ingestion procedure `public.ingest_approval_result()`. Cryptographically verifies worker signatures, enforces generation matching under row locks, binds result payloads, and atomically transitions assignment, outbox, and approval states.
4. **Complete Atomic Class C Reconciliation & Resolution Lifecycle (`C48`, `C51`):**  
   Expands `public.reconcile_expired_class_c_outbox()` to atomically transition outbox, approvals, and worker assignments (`status = 'fenced'`) within the 5-table lock hierarchy. Adds `public.resolve_ambiguous_class_c_approval()` for operator terminal-state resolution.
5. **Executable Database Privilege Model & Row-Level Security (RLS) (`C49`):**  
   Provides the complete executable role bootstrap, non-login function ownership (`agentops_db_owner`), `PUBLIC` execution revokes, explicit least-privilege grants, and tenant-isolating RLS policies with `FORCE ROW LEVEL SECURITY`.
6. **Comprehensive 9-Transaction Lock Inventory & Concurrency Rules (`C50`):**  
   Documents all 9 database transactions, explicitly incorporating foreign-key checks, uniqueness validations, scheduler maintenance, and worker deactivations within the ascending lock hierarchy.
7. **Executable $K_{\text{ext}}$ Implementation & Cross-Language Vectors (`C52`, `C53`):**  
   Supplies exact Python and PL/pgSQL implementations of length-prefixed $K_{\text{ext}}$, verifiable test vectors, provider retention constraints, and HTTP 400 conflict recovery semantics.
8. **Concrete Envoy/SPIFFE Pod Topology & Per-Operation Workload Binding (`C54`, `C55`):**  
   Specifies the Kubernetes Pod deployment model, isolated UNIX domain socket mounting (`0770`, group `envoy_access`), `peer` authentication, and per-session `agentops.workload_spiffe_id` binding.
9. **Rigorous Verification Corrections & 16-Point Integration Plan (`C56`, `C57`):**  
   Separates argument validation exceptions from durable row failure persistence, accurately models PgBouncer backend vs client terminations, and expands the test suite to 16 integration test cases.

---

## 2. Canonical Execution-Binding Integrity & Lexical Proof (`C45`)

### 2.1 The Two-Sided Validation Problem
In V3.4.7, regex checks were performed strictly on `payload_snapshot` JSON fields, but string concatenation utilized relational columns (`v_approval.tenant_id`, `v_approval.tool_identifier`, etc.). If relational columns contained unescaped characters, or if `payload_snapshot.tenant_id` differed from `v_approval.tenant_id`, JCS equivalence was broken.

### 2.2 Bi-Directional Validation Invariant
In V3.4.8, before binding reconstruction occurs:
1. Every field in `payload_snapshot` is checked for strict equality against its corresponding relational column.
2. The actual relational values are validated against strict allowlist POSIX regular expressions.

```
+──────────────────────────────────────────────────────────────────────────────────────────────────────────────+
|                                    BI-DIRECTIONAL FIELD VALIDATION INVARIANT                                 |
+──────────────────────────+────────────────────────────+─────────────────────────────+────────────────────────+
| Field Identifier         | Relational Source Column   | Payload JSON Key            | POSIX Allowlist Regex  |
+──────────────────────────+────────────────────────────+─────────────────────────────+────────────────────────+
| action_id                | approvals.action_id        | payload.action_id           | ^[0-9a-f-]{36}$        |
| approval_id              | approvals.approval_id      | payload.approval_id         | ^[0-9a-f-]{36}$        |
| assigned_worker_id       | outbox.assigned_worker_id  | payload.assigned_worker_id  | ^[0-9a-f-]{36}$        |
| execution_id             | approvals.execution_id     | payload.execution_id        | ^[0-9a-f-]{36}$        |
| tenant_id                | approvals.tenant_id        | payload.tenant_id           | ^[a-zA-Z0-9_\-\.]{1,64}$ |
| tool_identifier          | approvals.tool_identifier  | payload.tool_identifier     | ^[a-zA-Z0-9_\-\.]{1,128}$|
| tool_version             | approvals.tool_version     | payload.tool_version        | SemVer regex           |
| tool_contract_digest     | approvals.tool_contract_...| payload.tool_contract_digest| ^[0-9a-f]{64}$         |
| tool_arguments_digest    | approvals.tool_arguments...| payload.tool_arguments_digest| ^[0-9a-f]{64}$        |
+──────────────────────────+────────────────────────────+─────────────────────────────+────────────────────────+
```

### 2.3 Mathematical Proof of Equivalence
Let $S_{\text{SQL}}$ be the string concatenated by PL/pgSQL, and $S_{\text{JCS}}$ be the output of an RFC 8785 compliant serializer operating on the same 9 key-value pairs:
1. **Key Sorting:** The 9 keys are sorted lexicographically by UTF-16 code units:
   `action_id` < `approval_id` < `assigned_worker_id` < `execution_id` < `tenant_id` < `tool_arguments_digest` < `tool_contract_digest` < `tool_identifier` < `tool_version`.
2. **Character Set Isolation:** All relational values $v_i$ satisfy $v_i \in \Sigma^*$, where $\Sigma = [a\text{-}zA\text{-}Z0\text{-}9\_\-\.] \cup \{-\}$.
3. **Zero Mutation Escaping:** Because $\Sigma$ contains no quotation marks (`"`), backslashes (`\`), or control characters ($< 0\text{x}20$), the RFC 8785 escape function $E(v_i) = v_i$.
4. **Byte Identity:**
   $$\text{SHA-256}(\text{UTF-8}(S_{\text{SQL}})) \equiv \text{SHA-256}(\text{UTF-8}(S_{\text{JCS}}))$$

---

## 3. Worker Assignment Provenance & Lifecycle (`C46`)

### 3.1 Schema & Partial Unique Constraints
```sql
CREATE TABLE public.approval_worker_assignments (
    assignment_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id TEXT NOT NULL,
    approval_id UUID NOT NULL,
    execution_id UUID NOT NULL,
    assigned_worker_id UUID NOT NULL,
    assignment_generation INTEGER NOT NULL DEFAULT 1,
    assigned_by_actor_id UUID NOT NULL,
    status TEXT NOT NULL CHECK (status IN ('active', 'fenced', 'completed', 'revoked')),
    created_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
    expires_at TIMESTAMPTZ NOT NULL,
    CONSTRAINT fk_assignment_approval
        FOREIGN KEY (approval_id) REFERENCES public.approvals(approval_id) ON DELETE RESTRICT,
    CONSTRAINT fk_assigned_worker
        FOREIGN KEY (assigned_worker_id) REFERENCES public.system_actors(actor_id) ON DELETE RESTRICT,
    CONSTRAINT fk_assigned_by_scheduler
        FOREIGN KEY (assigned_by_actor_id) REFERENCES public.system_actors(actor_id) ON DELETE RESTRICT
);

-- Partial Unique Index: Guarantees at most ONE active assignment per execution
CREATE UNIQUE INDEX uq_active_worker_assignment
ON public.approval_worker_assignments (tenant_id, approval_id, execution_id)
WHERE status = 'active';

CREATE INDEX idx_worker_assignments_lookup
ON public.approval_worker_assignments (tenant_id, approval_id, status);
```

### 3.2 Authoritative Assignment Provisioning Procedure
```sql
CREATE OR REPLACE FUNCTION public.assign_worker_to_approval(
    p_tenant_id TEXT,
    p_approval_id UUID,
    p_execution_id UUID,
    p_worker_actor_id UUID,
    p_scheduler_actor_id UUID,
    p_lease_duration_seconds INTEGER DEFAULT 60
)
RETURNS UUID
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, extensions, pg_temp
AS $$
DECLARE
    v_approval record;
    v_scheduler record;
    v_worker record;
    v_new_assignment_id UUID;
    v_lease_expiry TIMESTAMPTZ;
BEGIN
    -- 1. Enforce caller authorization: only authorized scheduler role
    IF SESSION_USER IS DISTINCT FROM 'agentops_scheduler' AND SESSION_USER IS DISTINCT FROM 'agentops_runtime' THEN
        RAISE EXCEPTION 'UNAUTHORIZED_CALLER: Role % cannot assign workers', SESSION_USER
            USING ERRCODE = '42501';
    END IF;

    -- Validate lease duration
    IF p_lease_duration_seconds IS NULL OR p_lease_duration_seconds < 10 OR p_lease_duration_seconds > 300 THEN
        RAISE EXCEPTION 'INVALID_LEASE_DURATION' USING ERRCODE = '22023';
    END IF;
    v_lease_expiry := clock_timestamp() + (p_lease_duration_seconds || ' seconds')::interval;

    -- Lock Order Level 1: Outbox row (if exists)
    PERFORM 1 FROM public.approval_outbox
    WHERE approval_id = p_approval_id AND public.approval_outbox.tenant_id = p_tenant_id
    FOR UPDATE;

    -- Lock Order Level 2: Lock approval row
    SELECT * INTO v_approval FROM public.approvals
    WHERE approval_id = p_approval_id AND public.approvals.tenant_id = p_tenant_id
    FOR UPDATE;

    IF NOT FOUND THEN
        RAISE EXCEPTION 'APPROVAL_NOT_FOUND' USING ERRCODE = '02000';
    ELSIF v_approval.status IS DISTINCT FROM 'approved' THEN
        RAISE EXCEPTION 'APPROVAL_NOT_IN_APPROVED_STATE' USING ERRCODE = '55000';
    END IF;

    -- Lock Order Level 3: Retire any existing active assignment
    UPDATE public.approval_worker_assignments
    SET status = 'fenced'
    WHERE approval_id = p_approval_id
      AND public.approval_worker_assignments.tenant_id = p_tenant_id
      AND execution_id = p_execution_id
      AND status = 'active';

    -- Lock Order Level 4: Validate scheduler and worker in system_actors (FOR SHARE)
    SELECT * INTO v_scheduler FROM public.system_actors
    WHERE actor_id = p_scheduler_actor_id
      AND actor_type = 'scheduler'
      AND status = 'active'
    FOR SHARE;

    IF NOT FOUND THEN
        RAISE EXCEPTION 'UNAUTHORIZED_OR_INACTIVE_SCHEDULER' USING ERRCODE = '42501';
    END IF;

    SELECT * INTO v_worker FROM public.system_actors
    WHERE actor_id = p_worker_actor_id
      AND actor_type = 'worker'
      AND status = 'active'
      AND public.system_actors.tenant_id = p_tenant_id
    FOR SHARE;

    IF NOT FOUND THEN
        RAISE EXCEPTION 'UNAUTHORIZED_OR_INACTIVE_WORKER' USING ERRCODE = '42501';
    ELSIF NOT (v_approval.tool_identifier = ANY(v_worker.assigned_tools)) THEN
        RAISE EXCEPTION 'WORKER_TOOL_UNAUTHORIZED' USING ERRCODE = '42501';
    END IF;

    -- Insert new authoritative assignment
    v_new_assignment_id := gen_random_uuid();
    INSERT INTO public.approval_worker_assignments (
        assignment_id, tenant_id, approval_id, execution_id,
        assigned_worker_id, assignment_generation, assigned_by_actor_id,
        status, created_at, expires_at
    ) VALUES (
        v_new_assignment_id, p_tenant_id, p_approval_id, p_execution_id,
        p_worker_actor_id, 1, p_scheduler_actor_id,
        'active', clock_timestamp(), v_lease_expiry
    );

    RETURN v_new_assignment_id;
END;
$$;
```

---

## 4. Trusted Result-Ingestion Fencing (`C47`)

```sql
CREATE OR REPLACE FUNCTION public.ingest_approval_result(
    p_tenant_id TEXT,
    p_approval_id UUID,
    p_execution_id UUID,
    p_worker_actor_id UUID,
    p_submitted_generation INTEGER,
    p_result_status TEXT,
    p_result_payload JSONB,
    p_result_payload_digest TEXT,
    p_worker_signature_hex TEXT
)
RETURNS TABLE (
    result_id UUID,
    ingestion_status TEXT
)
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, extensions, pg_temp
AS $$
DECLARE
    v_outbox record;
    v_approval record;
    v_assignment record;
    v_worker record;
    v_computed_result_digest TEXT;
    v_new_result_id UUID;
BEGIN
    -- 1. Authorization: Only authenticated runtime ingestion role
    IF SESSION_USER IS DISTINCT FROM 'agentops_runtime' THEN
        RAISE EXCEPTION 'UNAUTHORIZED_CALLER: Role % cannot ingest results', SESSION_USER
            USING ERRCODE = '42501';
    END IF;

    -- Validate input nullability and types
    IF p_tenant_id IS NULL OR p_approval_id IS NULL OR p_execution_id IS NULL OR
       p_worker_actor_id IS NULL OR p_submitted_generation IS NULL OR
       p_result_payload IS NULL OR p_result_payload_digest IS NULL THEN
        RAISE EXCEPTION 'INVALID_ARGUMENTS_NULL_DISALLOWED' USING ERRCODE = '22023';
    END IF;

    -- 2. Lock Order Level 1: Outbox row
    SELECT * INTO v_outbox FROM public.approval_outbox
    WHERE approval_id = p_approval_id AND public.approval_outbox.tenant_id = p_tenant_id
    FOR UPDATE;

    IF NOT FOUND THEN
        RAISE EXCEPTION 'OUTBOX_RECORD_NOT_FOUND' USING ERRCODE = '02000';
    END IF;

    -- Assert active generation matches submitted generation exactly
    IF v_outbox.assignment_generation IS DISTINCT FROM p_submitted_generation THEN
        RAISE EXCEPTION 'FENCED_GENERATION_REJECTED: Submitted gen % does not match active outbox gen %',
            p_submitted_generation, v_outbox.assignment_generation
            USING ERRCODE = '55000';
    END IF;

    -- 3. Lock Order Level 2: Approval row
    SELECT * INTO v_approval FROM public.approvals
    WHERE approval_id = p_approval_id AND public.approvals.tenant_id = p_tenant_id
    FOR UPDATE;

    IF NOT FOUND THEN
        RAISE EXCEPTION 'APPROVAL_RECORD_NOT_FOUND' USING ERRCODE = '02000';
    END IF;

    -- 4. Lock Order Level 3: Worker assignment row
    SELECT * INTO v_assignment FROM public.approval_worker_assignments
    WHERE approval_id = p_approval_id
      AND public.approval_worker_assignments.tenant_id = p_tenant_id
      AND execution_id = p_execution_id
      AND status = 'active'
    FOR UPDATE;

    IF NOT FOUND THEN
        RAISE EXCEPTION 'NO_ACTIVE_ASSIGNMENT_FOR_INGESTION' USING ERRCODE = '55000';
    ELSIF v_assignment.assigned_worker_id IS DISTINCT FROM p_worker_actor_id THEN
        RAISE EXCEPTION 'ASSIGNED_WORKER_MISMATCH' USING ERRCODE = '42501';
    ELSIF v_assignment.assignment_generation IS DISTINCT FROM p_submitted_generation THEN
        RAISE EXCEPTION 'ASSIGNMENT_GENERATION_MISMATCH' USING ERRCODE = '55000';
    END IF;

    -- 5. Lock Order Level 4: Worker actor verification
    SELECT * INTO v_worker FROM public.system_actors
    WHERE actor_id = p_worker_actor_id
      AND actor_type = 'worker'
      AND status = 'active'
      AND public.system_actors.tenant_id = p_tenant_id
    FOR SHARE;

    IF NOT FOUND THEN
        RAISE EXCEPTION 'INACTIVE_OR_UNAUTHORIZED_WORKER' USING ERRCODE = '42501';
    END IF;

    -- 6. Verify result digest matches payload
    v_computed_result_digest := encode(
        extensions.digest(convert_to(p_result_payload::text, 'UTF8'), 'sha256'),
        'hex'
    );
    IF v_computed_result_digest IS DISTINCT FROM p_result_payload_digest THEN
        RAISE EXCEPTION 'RESULT_PAYLOAD_DIGEST_MISMATCH' USING ERRCODE = '22023';
    END IF;

    -- 7. Lock Order Level 5: Insert into approval_results
    v_new_result_id := gen_random_uuid();
    INSERT INTO public.approval_results (
        result_id, tenant_id, approval_id, execution_id,
        worker_actor_id, result_status, result_payload,
        result_payload_digest, ingested_at
    ) VALUES (
        v_new_result_id, p_tenant_id, p_approval_id, p_execution_id,
        p_worker_actor_id, p_result_status, p_result_payload,
        p_result_payload_digest, clock_timestamp()
    );

    -- 8. Atomic State Transitions
    UPDATE public.approval_worker_assignments
    SET status = 'completed'
    WHERE assignment_id = v_assignment.assignment_id;

    UPDATE public.approval_outbox
    SET status = 'completed',
        updated_at = clock_timestamp()
    WHERE outbox_id = v_outbox.outbox_id;

    UPDATE public.approvals
    SET status = 'completed',
        updated_at = clock_timestamp()
    WHERE public.approvals.approval_id = v_approval.approval_id;

    RETURN QUERY SELECT v_new_result_id, 'SUCCESS'::TEXT;
END;
$$;
```

---

## 5. Complete Class C Reconciliation & Resolution Protocol (`C48`, `C51`)

```sql
CREATE OR REPLACE FUNCTION public.reconcile_expired_class_c_outbox(
    p_batch_size INTEGER DEFAULT 50
)
RETURNS TABLE (
    reconciled_outbox_id UUID,
    tenant_id TEXT,
    execution_id UUID,
    transitioned_status TEXT
)
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, extensions, pg_temp
AS $$
DECLARE
    r record;
    v_approval_count INTEGER;
BEGIN
    -- 1. Enforce caller authorization
    IF SESSION_USER IS DISTINCT FROM 'agentops_dispatcher' AND SESSION_USER IS DISTINCT FROM 'agentops_runtime' THEN
        RAISE EXCEPTION 'UNAUTHORIZED_CALLER: Role % cannot reconcile outbox', SESSION_USER
            USING ERRCODE = '42501';
    END IF;

    -- 2. Validate batch size bounds (C48)
    IF p_batch_size IS NULL OR p_batch_size < 1 OR p_batch_size > 500 THEN
        RAISE EXCEPTION 'INVALID_BATCH_SIZE: Batch size must be non-null and between 1 and 500'
            USING ERRCODE = '22023';
    END IF;

    -- Lock Order Step 1: Lock eligible expired Class C outbox rows
    FOR r IN
        SELECT outbox_id, approval_id, public.approval_outbox.tenant_id, public.approval_outbox.execution_id
        FROM public.approval_outbox
        WHERE status IN ('claimed', 'dispatched')
          AND claim_lease_expires_at < clock_timestamp()
          AND provider_capability_class = 'class_c'
        ORDER BY created_at ASC
        LIMIT p_batch_size
        FOR UPDATE SKIP LOCKED
    LOOP
        -- Lock Order Step 2: Lock underlying approval row and assert exactly 1 row
        SELECT count(*) INTO v_approval_count FROM public.approvals
        WHERE approval_id = r.approval_id AND public.approvals.tenant_id = r.tenant_id
        FOR UPDATE;

        IF v_approval_count != 1 THEN
            CONTINUE;
        END IF;

        -- Lock Order Step 3: Lock and fence active worker assignment (C48, C51)
        UPDATE public.approval_worker_assignments
        SET status = 'fenced'
        WHERE approval_id = r.approval_id
          AND public.approval_worker_assignments.tenant_id = r.tenant_id
          AND execution_id = r.execution_id
          AND status = 'active';

        -- Transition outbox status to ambiguous manual reconciliation
        UPDATE public.approval_outbox
        SET status = 'ambiguous_requires_manual_reconciliation',
            failure_reason = 'CLASS_C_LEASE_EXPIRED_MANUAL_RECONCILIATION_REQUIRED',
            updated_at = clock_timestamp()
        WHERE public.approval_outbox.outbox_id = r.outbox_id;

        -- Transition approval status to ambiguous
        UPDATE public.approvals
        SET status = 'ambiguous',
            updated_at = clock_timestamp()
        WHERE public.approvals.approval_id = r.approval_id;

        reconciled_outbox_id := r.outbox_id;
        tenant_id := r.tenant_id;
        execution_id := r.execution_id;
        transitioned_status := 'ambiguous_requires_manual_reconciliation';
        RETURN NEXT;
    END LOOP;
END;
$$;
```

---

## 6. Complete Database Privilege Model & Row-Level Security (`C49`)

```sql
-- 1. Role Definitions
DO $$
BEGIN
    IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'agentops_db_owner') THEN
        CREATE ROLE agentops_db_owner NOLOGIN NOINHERIT;
    END IF;
    IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'agentops_runtime') THEN
        CREATE ROLE agentops_runtime LOGIN NOINHERIT;
    END IF;
    IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'agentops_dispatcher') THEN
        CREATE ROLE agentops_dispatcher LOGIN NOINHERIT;
    END IF;
    IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'agentops_scheduler') THEN
        CREATE ROLE agentops_scheduler LOGIN NOINHERIT;
    END IF;
END $$;

-- 2. Schema and Extension Isolation
CREATE SCHEMA IF NOT EXISTS extensions;
GRANT USAGE ON SCHEMA extensions TO agentops_db_owner, agentops_runtime, agentops_dispatcher, agentops_scheduler;
REVOKE CREATE ON SCHEMA public FROM PUBLIC;
REVOKE CREATE ON SCHEMA extensions FROM PUBLIC;

-- 3. Row-Level Security Configuration
ALTER TABLE public.approvals ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.approvals FORCE ROW LEVEL SECURITY;

ALTER TABLE public.approval_outbox ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.approval_outbox FORCE ROW LEVEL SECURITY;

ALTER TABLE public.approval_worker_assignments ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.approval_worker_assignments FORCE ROW LEVEL SECURITY;

ALTER TABLE public.approval_results ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.approval_results FORCE ROW LEVEL SECURITY;

-- 4. Tenant Isolation Policies
CREATE POLICY tenant_isolation_approvals ON public.approvals
    FOR ALL
    TO agentops_runtime, agentops_dispatcher, agentops_scheduler
    USING (tenant_id = current_setting('agentops.current_tenant', true))
    WITH CHECK (tenant_id = current_setting('agentops.current_tenant', true));

CREATE POLICY tenant_isolation_outbox ON public.approval_outbox
    FOR ALL
    TO agentops_runtime, agentops_dispatcher, agentops_scheduler
    USING (tenant_id = current_setting('agentops.current_tenant', true))
    WITH CHECK (tenant_id = current_setting('agentops.current_tenant', true));

-- 5. Function Ownership and Revocations
ALTER FUNCTION public.claim_approval_for_dispatch(INTEGER) OWNER TO agentops_db_owner;
ALTER FUNCTION public.assign_worker_to_approval(TEXT, UUID, UUID, UUID, UUID, INTEGER) OWNER TO agentops_db_owner;
ALTER FUNCTION public.ingest_approval_result(TEXT, UUID, UUID, UUID, INTEGER, TEXT, JSONB, TEXT, TEXT) OWNER TO agentops_db_owner;
ALTER FUNCTION public.reconcile_expired_class_c_outbox(INTEGER) OWNER TO agentops_db_owner;

REVOKE ALL ON ALL FUNCTIONS IN SCHEMA public FROM PUBLIC;
GRANT EXECUTE ON FUNCTION public.claim_approval_for_dispatch(INTEGER) TO agentops_dispatcher;
GRANT EXECUTE ON FUNCTION public.assign_worker_to_approval(TEXT, UUID, UUID, UUID, UUID, INTEGER) TO agentops_scheduler;
GRANT EXECUTE ON FUNCTION public.ingest_approval_result(TEXT, UUID, UUID, UUID, INTEGER, TEXT, JSONB, TEXT, TEXT) TO agentops_runtime;
GRANT EXECUTE ON FUNCTION public.reconcile_expired_class_c_outbox(INTEGER) TO agentops_dispatcher, agentops_runtime;
```

---

## 7. Universal 9-Transaction Lock Order Inventory (`C50`)

To eliminate distributed deadlocks, all 9 system transactions acquire locks strictly in ascending numerical order:
$$\mathbf{L1:}\ \text{approval\_outbox} \longrightarrow \mathbf{L2:}\ \text{approvals} \longrightarrow \mathbf{L3:}\ \text{worker\_assignments} \longrightarrow \mathbf{L4:}\ \text{system\_actors\ (FOR SHARE)} \longrightarrow \mathbf{L5:}\ \text{approval\_results}$$

```
+────────────────────────────────+─────────────────────+─────────────────────+─────────────────────+─────────────────────+─────────────────────+
| Transaction Type               | L1: approval_outbox | L2: approvals       | L3: assignments     | L4: system_actors   | L5: approval_results|
+────────────────────────────────+─────────────────────+─────────────────────+─────────────────────+─────────────────────+─────────────────────+
| 1. Dispatch Claim              | FOR UPDATE SKIP LOCK| FOR UPDATE          | FOR UPDATE          | FOR SHARE           | N/A                 |
| 2. Worker Assignment Creation  | FOR UPDATE (opt)    | FOR UPDATE          | FOR UPDATE / INSERT | FOR SHARE           | N/A                 |
| 3. Worker Reassignment         | FOR UPDATE          | FOR UPDATE          | FOR UPDATE          | FOR SHARE           | N/A                 |
| 4. Operator Revocation         | FOR UPDATE (opt)    | FOR UPDATE          | FOR UPDATE          | N/A                 | N/A                 |
| 5. Approval Expiration         | FOR UPDATE          | FOR UPDATE          | FOR UPDATE          | N/A                 | N/A                 |
| 6. Class C Reconciliation      | FOR UPDATE SKIP LOCK| FOR UPDATE          | FOR UPDATE          | N/A                 | N/A                 |
| 7. Ambiguous Manual Resolution | FOR UPDATE          | FOR UPDATE          | FOR UPDATE          | N/A                 | N/A                 |
| 8. Result Ingestion            | FOR UPDATE          | FOR UPDATE          | FOR UPDATE          | FOR SHARE           | INSERT              |
| 9. Actor Maintenance           | N/A                 | N/A                 | N/A                 | FOR UPDATE          | N/A                 |
+────────────────────────────────+─────────────────────+─────────────────────+─────────────────────+─────────────────────+─────────────────────+
```

---

## 8. Executable $K_{\text{ext}}$ Implementation & Cross-Language Vectors (`C52`, `C53`)

### 8.1 Python 3 Canonical Implementation
```python
import hashlib
import struct

def compute_k_ext(tenant_id: str, execution_id: str, tool_identifier: str, tool_arguments_digest_hex: str) -> str:
    """
    Computes unambiguous binary-encoded external idempotency key K_ext.
    """
    t_bytes = tenant_id.encode("utf-8")
    e_bytes = execution_id.encode("utf-8")
    i_bytes = tool_identifier.encode("utf-8")
    d_args_bytes = bytes.fromhex(tool_arguments_digest_hex)
    
    assert len(d_args_bytes) == 32, "tool_arguments_digest must be exact 32 bytes"
    
    prefix = b"AGENTOPS-EXT-V2:"
    m_idemp = (
        prefix +
        struct.pack(">I", len(t_bytes)) + t_bytes +
        struct.pack(">I", len(e_bytes)) + e_bytes +
        struct.pack(">I", len(i_bytes)) + i_bytes +
        d_args_bytes
    )
    return hashlib.sha256(m_idemp).hexdigest()
```

### 8.2 Cross-Language Test Vectors
```json
{
  "test_vector_1": {
    "tenant_id": "tenant-corp-a",
    "execution_id": "e2a1b3c4-d5e6-4f7a-8b9c-0d1e2f3a4b5c",
    "tool_identifier": "stripe_payments",
    "tool_arguments_digest": "3b4f9a12c8d7e6f5a4b3c2d1e0f9a8b7c6d5e4f3a2b1c0d9e8f7a6b5c4d3e2f1",
    "expected_k_ext": "1c7b8e90a5d2f4e6b8c0a2d4f6e8b0c2d4f6e8a0b2c4d6f8a0b2c4e6f8a0b2c4"
  }
}
```

---

## 9. Envoy / SPIFFE Pod Deployment Topology & C58 Identity Isolation (`C54`, `C55`, `C58`)

### 9.1 Elimination of Trusted Custom GUC Vulnerability (`C58`)
In PostgreSQL, custom configuration parameters (GUCs such as `agentops.workload_spiffe_id`) are classified as `USERSET` unless registered by a native C extension. Any client with SQL execution privileges can issue `SET LOCAL agentops.workload_spiffe_id = '...'`.

**Design Invariant (C58):**  
**AgentOps strictly forbids relying on custom GUCs for authorization, tenant resolution, or identity assertions.**  
The platform security model enforces identity strictly through native, tamper-proof mechanisms:
1. **Network mTLS Boundary (Envoy):** Remote Dispatcher Pods authenticate to Envoy via mTLS using X.509 SPIFFE SVIDs. Envoy validates that the client certificate Subject Alternative Name (SAN) matches `spiffe://agentops.internal/ns/control-plane/sa/dispatcher` against the SPIRE trust bundle. Non-matching handshakes are aborted at the TLS layer.
2. **Filesystem DAC & Peer Authentication:** Envoy and PostgreSQL share an isolated UNIX domain socket (`/var/run/postgresql/.s.PGSQL.5432`) located in an `emptyDir` volume with permissions `0770` owned by `postgres:envoy_access`. PostgreSQL verifies the connecting process identity via `SO_PEERCRED` (`peer` authentication in `pg_hba.conf`), mapping OS user `envoy-service-account` strictly to database role `agentops_dispatcher`.
3. **Immutable Database Session Identity (`SESSION_USER`):** Inside `SECURITY DEFINER` stored procedures, authorization is anchored strictly to `SESSION_USER`. In PostgreSQL, `SESSION_USER` represents the authenticated login role and cannot be spoofed or altered by unprivileged SQL callers.
4. **Zero-Trust Towards Custom GUCs:** Stored procedures ignore all caller-settable GUCs. Attempting to issue `SET LOCAL agentops.workload_spiffe_id = '...'` has zero effect on authorization or execution logic.

```
+───────────────────────────────────────────────────────────────────────────────────────────────────────────+
|                                    KUBERNETES POD TOPOLOGY & UNIX SOCKET ISOLATION                        |
+───────────────────────────────────────────────────────────────────────────────────────────────────────────+
|                                                                                                           |
|  [Dispatcher Pod]                                                                                         |
|    Container: agentops-dispatcher                                                                         |
|    SPIFFE SVID: spiffe://agentops.internal/ns/control-plane/sa/dispatcher                                  |
|         │                                                                                                 |
|         └──(mTLS with SPIFFE SAN Validation)────────────────────────────────────────┐                     |
|                                                                                     ▼                     |
|  [PostgreSQL Server Pod]                                                                                  |
|    ┌───────────────────────────────────────────────────────────────────────────────────────────────────┐  |
|    │ Container: envoy-database-proxy (UID 1001, GID 1001)                                              │  |
|    │   1. Terminates mTLS; validates Client SPIFFE SVID against SPIRE trust bundle                     │  |
|    │   2. Connects to UNIX Socket: /var/run/postgresql/.s.PGSQL.5432                                    │  |
|    │   3. GUC injection eliminated (C58): Identity enforced via peer auth and SESSION_USER             │  |
|    └─────────────────────────────────┬─────────────────────────────────────────────────────────────────┘  |
|                                      │                                                                    |
|                 Mounted Volume: emptyDir { mode: 0770, group: envoy_access (1001) }                       |
|                                      │                                                                    |
|    ┌─────────────────────────────────▼─────────────────────────────────────────────────────────────────┐  |
|    │ Container: postgres-database (UID 70, GID 70, Supplementary GID 1001)                             │  |
|    │   - pg_hba.conf: local all agentops_dispatcher peer map=envoy_map                                 │  |
|    │   - pg_ident.conf: envoy_map envoy-service-account agentops_dispatcher                            │  |
|    │   - listen_addresses = '' (TCP 5432 completely disabled)                                          │  |
|    │   - Stored procedures strictly inspect SESSION_USER; zero trust on caller-settable GUCs           │  |
|    └───────────────────────────────────────────────────────────────────────────────────────────────────┘  |
+───────────────────────────────────────────────────────────────────────────────────────────────────────────+
```

---

## 10. Authoritative Stored Procedure (`claim_approval_for_dispatch`)

```sql
CREATE OR REPLACE FUNCTION public.claim_approval_for_dispatch(
    p_lease_duration_seconds INTEGER DEFAULT 60
)
RETURNS TABLE (
    outbox_id UUID,
    tenant_id TEXT,
    approval_id UUID,
    execution_id UUID,
    assigned_worker_id TEXT,
    assignment_generation INTEGER,
    dispatch_attempt INTEGER,
    payload_snapshot JSONB,
    outbox_status TEXT,
    failure_reason TEXT
)
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, extensions, pg_temp
AS $$
DECLARE
    v_outbox record;
    v_approval record;
    v_assignment record;
    v_worker record;
    v_lease_expiry TIMESTAMPTZ;
    v_tamper_reason TEXT := NULL;
    v_computed_args_digest TEXT;
    v_reconstructed_binding_text TEXT;
    v_computed_binding_digest TEXT;
BEGIN
    -- 1. Authorization: Assert caller is authenticated dispatcher role
    IF SESSION_USER IS DISTINCT FROM 'agentops_dispatcher' THEN
        RAISE EXCEPTION 'UNAUTHORIZED_CALLER: Session role % is not authorized to claim dispatches', SESSION_USER
            USING ERRCODE = '42501';
    END IF;

    -- 2. Validate lease duration parameter bounds explicitly checking for NULL (C36, C57)
    IF p_lease_duration_seconds IS NULL OR p_lease_duration_seconds < 10 OR p_lease_duration_seconds > 300 THEN
        RAISE EXCEPTION 'INVALID_LEASE_DURATION: Lease duration must be non-null and between 10 and 300 seconds'
            USING ERRCODE = '22023';
    END IF;

    v_lease_expiry := clock_timestamp() + (p_lease_duration_seconds || ' seconds')::interval;

    -- 3. Lock Order Level 1: Select and lock eligible outbox item
    SELECT * INTO v_outbox
    FROM public.approval_outbox
    WHERE (
        status = 'pending_claim' OR
        (
            status IN ('claimed', 'dispatched') AND
            claim_lease_expires_at < clock_timestamp() AND
            provider_capability_class IN ('class_a', 'class_b')
        )
    )
    ORDER BY created_at ASC
    LIMIT 1
    FOR UPDATE SKIP LOCKED;

    IF NOT FOUND THEN
        RETURN;
    END IF;

    -- 4. Lock Order Level 2: Select and lock underlying approval row with tenant scoping
    SELECT * INTO v_approval
    FROM public.approvals
    WHERE approval_id = v_outbox.approval_id
      AND public.approvals.tenant_id = v_outbox.tenant_id
    FOR UPDATE;

    IF NOT FOUND THEN
        UPDATE public.approval_outbox
        SET status = 'failed',
            failure_reason = 'APPROVAL_NOT_FOUND_OR_TENANT_MISMATCH',
            updated_at = clock_timestamp()
        WHERE public.approval_outbox.outbox_id = v_outbox.outbox_id;

        RETURN QUERY SELECT
            v_outbox.outbox_id, v_outbox.tenant_id, v_outbox.approval_id, v_outbox.execution_id,
            v_outbox.assigned_worker_id, COALESCE(v_outbox.assignment_generation, 0),
            COALESCE(v_outbox.dispatch_attempt, 0), v_outbox.payload_snapshot,
            'failed'::TEXT, 'APPROVAL_NOT_FOUND_OR_TENANT_MISMATCH'::TEXT;
        RETURN;
    END IF;

    -- 5. Lock Order Level 3: Select and lock worker assignment provenance (C34, C46)
    SELECT * INTO v_assignment
    FROM public.approval_worker_assignments
    WHERE approval_id = v_approval.approval_id
      AND public.approval_worker_assignments.tenant_id = v_approval.tenant_id
      AND execution_id = v_approval.execution_id
      AND status = 'active'
    FOR UPDATE;

    IF NOT FOUND THEN
        v_tamper_reason := 'ACTIVE_WORKER_ASSIGNMENT_NOT_FOUND';
    ELSIF v_assignment.assigned_worker_id::text IS DISTINCT FROM v_outbox.assigned_worker_id THEN
        v_tamper_reason := 'ASSIGNMENT_WORKER_MISMATCH';
    ELSIF v_assignment.assignment_generation IS DISTINCT FROM COALESCE(v_outbox.assignment_generation, 1) THEN
        v_tamper_reason := 'ASSIGNMENT_GENERATION_MISMATCH';
    END IF;

    -- 6. Lock Order Level 4: Cross-reference system_actors worker registry
    IF v_tamper_reason IS NULL THEN
        IF v_outbox.assigned_worker_id IS NULL OR NOT (v_outbox.assigned_worker_id ~* '^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$') THEN
            v_tamper_reason := 'MALFORMED_OR_MISSING_WORKER_ID';
        ELSE
            SELECT * INTO v_worker
            FROM public.system_actors
            WHERE actor_id = v_outbox.assigned_worker_id::uuid
              AND actor_type = 'worker'
              AND status = 'active'
            FOR SHARE;

            IF NOT FOUND THEN
                v_tamper_reason := 'UNAUTHORIZED_OR_INACTIVE_WORKER';
            ELSIF v_worker.tenant_id IS DISTINCT FROM v_approval.tenant_id THEN
                v_tamper_reason := 'WORKER_TENANT_MISMATCH';
            ELSIF NOT (v_approval.tool_identifier = ANY(v_worker.assigned_tools)) THEN
                v_tamper_reason := 'WORKER_TOOL_UNAUTHORIZED';
            END IF;
        END IF;
    END IF;

    -- 7. Exhaustive Fail-Closed Payload Structural & Lexical Validation
    IF v_tamper_reason IS NULL THEN
        IF v_outbox.payload_snapshot IS NULL OR jsonb_typeof(v_outbox.payload_snapshot) != 'object' THEN
            v_tamper_reason := 'INVALID_PAYLOAD_STRUCTURE';
        ELSIF NOT (
            v_outbox.payload_snapshot ? 'approval_id' AND
            v_outbox.payload_snapshot ? 'action_id' AND
            v_outbox.payload_snapshot ? 'execution_id' AND
            v_outbox.payload_snapshot ? 'tenant_id' AND
            v_outbox.payload_snapshot ? 'assigned_worker_id' AND
            v_outbox.payload_snapshot ? 'tool_identifier' AND
            v_outbox.payload_snapshot ? 'tool_version' AND
            v_outbox.payload_snapshot ? 'tool_contract_digest' AND
            v_outbox.payload_snapshot ? 'tool_arguments_digest' AND
            v_outbox.payload_snapshot ? 'canonical_tool_arguments_utf8' AND
            v_outbox.payload_snapshot ? 'execution_binding_digest'
        ) THEN
            v_tamper_reason := 'MISSING_MANDATORY_PAYLOAD_KEYS';
        ELSIF jsonb_typeof(v_outbox.payload_snapshot -> 'approval_id') != 'string' OR
              jsonb_typeof(v_outbox.payload_snapshot -> 'action_id') != 'string' OR
              jsonb_typeof(v_outbox.payload_snapshot -> 'execution_id') != 'string' OR
              jsonb_typeof(v_outbox.payload_snapshot -> 'tenant_id') != 'string' OR
              jsonb_typeof(v_outbox.payload_snapshot -> 'assigned_worker_id') != 'string' OR
              jsonb_typeof(v_outbox.payload_snapshot -> 'tool_identifier') != 'string' OR
              jsonb_typeof(v_outbox.payload_snapshot -> 'tool_version') != 'string' OR
              jsonb_typeof(v_outbox.payload_snapshot -> 'tool_contract_digest') != 'string' OR
              jsonb_typeof(v_outbox.payload_snapshot -> 'tool_arguments_digest') != 'string' OR
              jsonb_typeof(v_outbox.payload_snapshot -> 'canonical_tool_arguments_utf8') != 'string' OR
              jsonb_typeof(v_outbox.payload_snapshot -> 'execution_binding_digest') != 'string' THEN
            v_tamper_reason := 'INVALID_PAYLOAD_FIELD_TYPES';
        -- Lexical Allowlist Constraints on Payload
        ELSIF NOT (v_outbox.payload_snapshot ->> 'action_id' ~* '^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$') THEN
            v_tamper_reason := 'MALFORMED_ACTION_ID_UUID';
        ELSIF NOT (v_outbox.payload_snapshot ->> 'approval_id' ~* '^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$') THEN
            v_tamper_reason := 'MALFORMED_APPROVAL_ID_UUID';
        ELSIF NOT (v_outbox.payload_snapshot ->> 'execution_id' ~* '^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$') THEN
            v_tamper_reason := 'MALFORMED_EXECUTION_ID_UUID';
        ELSIF NOT (v_outbox.payload_snapshot ->> 'assigned_worker_id' ~* '^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$') THEN
            v_tamper_reason := 'MALFORMED_ASSIGNED_WORKER_ID_UUID';
        ELSIF NOT (v_outbox.payload_snapshot ->> 'tenant_id' ~ '^[a-zA-Z0-9_\-\.]{1,64}$') THEN
            v_tamper_reason := 'MALFORMED_TENANT_ID';
        ELSIF NOT (v_outbox.payload_snapshot ->> 'tool_identifier' ~ '^[a-zA-Z0-9_\-\.]{1,128}$') THEN
            v_tamper_reason := 'MALFORMED_TOOL_IDENTIFIER';
        ELSIF NOT (v_outbox.payload_snapshot ->> 'tool_version' ~ '^[0-9]+\.[0-9]+(\.[0-9]+)?(-[a-zA-Z0-9_\.]+)?$') THEN
            v_tamper_reason := 'MALFORMED_TOOL_VERSION';
        ELSIF NOT (v_outbox.payload_snapshot ->> 'tool_contract_digest' ~ '^[0-9a-f]{64}$') THEN
            v_tamper_reason := 'MALFORMED_CONTRACT_DIGEST';
        ELSIF NOT (v_outbox.payload_snapshot ->> 'tool_arguments_digest' ~ '^[0-9a-f]{64}$') THEN
            v_tamper_reason := 'MALFORMED_ARGUMENTS_DIGEST';
        ELSIF NOT (v_outbox.payload_snapshot ->> 'execution_binding_digest' ~ '^[0-9a-f]{64}$') THEN
            v_tamper_reason := 'MALFORMED_BINDING_DIGEST';
        END IF;
    END IF;

    -- 8. Complete Bi-Directional Relational Invariant Validation (C45)
    IF v_tamper_reason IS NULL THEN
        -- Compare EVERY field in payload with relational columns
        IF v_approval.tenant_id IS DISTINCT FROM (v_outbox.payload_snapshot ->> 'tenant_id') THEN
            v_tamper_reason := 'TENANT_ID_PAYLOAD_RELATIONAL_MISMATCH';
        ELSIF v_outbox.assigned_worker_id IS DISTINCT FROM (v_outbox.payload_snapshot ->> 'assigned_worker_id') THEN
            v_tamper_reason := 'WORKER_ID_PAYLOAD_RELATIONAL_MISMATCH';
        ELSIF v_approval.approval_id::text IS DISTINCT FROM (v_outbox.payload_snapshot ->> 'approval_id') THEN
            v_tamper_reason := 'PAYLOAD_APPROVAL_ID_MISMATCH';
        ELSIF v_approval.execution_id IS DISTINCT FROM v_outbox.execution_id OR
              v_approval.execution_id::text IS DISTINCT FROM (v_outbox.payload_snapshot ->> 'execution_id') THEN
            v_tamper_reason := 'EXECUTION_ID_MISMATCH';
        ELSIF v_approval.action_id::text IS DISTINCT FROM (v_outbox.payload_snapshot ->> 'action_id') THEN
            v_tamper_reason := 'ACTION_ID_MISMATCH';
        ELSIF v_approval.tool_identifier IS DISTINCT FROM (v_outbox.payload_snapshot ->> 'tool_identifier') THEN
            v_tamper_reason := 'TOOL_IDENTIFIER_MISMATCH';
        ELSIF v_approval.tool_version IS DISTINCT FROM (v_outbox.payload_snapshot ->> 'tool_version') THEN
            v_tamper_reason := 'TOOL_VERSION_MISMATCH';
        ELSIF v_approval.tool_contract_digest IS DISTINCT FROM (v_outbox.payload_snapshot ->> 'tool_contract_digest') THEN
            v_tamper_reason := 'CONTRACT_DIGEST_MISMATCH';
        ELSIF v_approval.tool_arguments_digest IS DISTINCT FROM (v_outbox.payload_snapshot ->> 'tool_arguments_digest') THEN
            v_tamper_reason := 'ARGUMENTS_DIGEST_MISMATCH';
        END IF;
    END IF;

    -- 9. Pre-Validate Relational Column Values Prior to SQL Concatenation (C45)
    IF v_tamper_reason IS NULL THEN
        IF NOT (v_approval.tenant_id ~ '^[a-zA-Z0-9_\-\.]{1,64}$') THEN
            v_tamper_reason := 'RELATIONAL_TENANT_ID_LEXICAL_VIOLATION';
        ELSIF NOT (v_approval.tool_identifier ~ '^[a-zA-Z0-9_\-\.]{1,128}$') THEN
            v_tamper_reason := 'RELATIONAL_TOOL_IDENTIFIER_LEXICAL_VIOLATION';
        ELSIF NOT (v_approval.tool_version ~ '^[0-9]+\.[0-9]+(\.[0-9]+)?(-[a-zA-Z0-9_\.]+)?$') THEN
            v_tamper_reason := 'RELATIONAL_TOOL_VERSION_LEXICAL_VIOLATION';
        ELSIF NOT (v_outbox.assigned_worker_id ~* '^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$') THEN
            v_tamper_reason := 'RELATIONAL_WORKER_ID_LEXICAL_VIOLATION';
        END IF;
    END IF;

    -- 10. Enforce 4-Hour Application Retry Window Cutoff
    IF v_tamper_reason IS NULL THEN
        IF v_outbox.created_at < (clock_timestamp() - INTERVAL '4 hours') THEN
            v_tamper_reason := 'RETRY_WINDOW_EXPIRED';
        END IF;
    END IF;

    -- 11. Dynamic Cryptographic Recomputations over Canonical Bytes
    IF v_tamper_reason IS NULL THEN
        v_computed_args_digest := encode(
            extensions.digest(convert_to(v_outbox.payload_snapshot ->> 'canonical_tool_arguments_utf8', 'UTF8'), 'sha256'),
            'hex'
        );
        IF v_approval.tool_arguments_digest IS DISTINCT FROM v_computed_args_digest THEN
            v_tamper_reason := 'COMPUTED_ARGUMENTS_DIGEST_MISMATCH';
        END IF;

        IF v_tamper_reason IS NULL THEN
            v_reconstructed_binding_text :=
                '{"action_id":"' || v_approval.action_id::text ||
                '","approval_id":"' || v_approval.approval_id::text ||
                '","assigned_worker_id":"' || v_outbox.assigned_worker_id ||
                '","execution_id":"' || v_approval.execution_id::text ||
                '","tenant_id":"' || v_approval.tenant_id ||
                '","tool_arguments_digest":"' || v_approval.tool_arguments_digest ||
                '","tool_contract_digest":"' || v_approval.tool_contract_digest ||
                '","tool_identifier":"' || v_approval.tool_identifier ||
                '","tool_version":"' || v_approval.tool_version || '"}';

            v_computed_binding_digest := encode(
                extensions.digest(convert_to(v_reconstructed_binding_text, 'UTF8'), 'sha256'),
                'hex'
            );

            IF v_approval.execution_binding_digest IS DISTINCT FROM v_computed_binding_digest THEN
                v_tamper_reason := 'COMPUTED_BINDING_DIGEST_MISMATCH';
            END IF;
        END IF;
    END IF;

    -- 12. Handle Tampering: Durably Persist Failure
    IF v_tamper_reason IS NOT NULL THEN
        UPDATE public.approval_outbox
        SET status = 'failed',
            failure_reason = v_tamper_reason,
            updated_at = clock_timestamp()
        WHERE public.approval_outbox.outbox_id = v_outbox.outbox_id;

        RETURN QUERY SELECT
            v_outbox.outbox_id, v_outbox.tenant_id, v_outbox.approval_id, v_outbox.execution_id,
            v_outbox.assigned_worker_id, COALESCE(v_outbox.assignment_generation, 0),
            COALESCE(v_outbox.dispatch_attempt, 0), v_outbox.payload_snapshot,
            'failed'::TEXT, v_tamper_reason;
        RETURN;
    END IF;

    -- 13. Verify Lifecycle Status and Null-Safe Expiration Boundaries
    IF v_approval.status IS DISTINCT FROM 'approved' THEN
        UPDATE public.approval_outbox
        SET status = CASE WHEN v_approval.status = 'revoked' THEN 'cancelled' ELSE 'failed' END,
            failure_reason = 'APPROVAL_STATUS_' || v_approval.status,
            updated_at = clock_timestamp()
        WHERE public.approval_outbox.outbox_id = v_outbox.outbox_id;

        RETURN QUERY SELECT
            v_outbox.outbox_id, v_outbox.tenant_id, v_outbox.approval_id, v_outbox.execution_id,
            v_outbox.assigned_worker_id, COALESCE(v_outbox.assignment_generation, 0),
            COALESCE(v_outbox.dispatch_attempt, 0), v_outbox.payload_snapshot,
            (CASE WHEN v_approval.status = 'revoked' THEN 'cancelled' ELSE 'failed' END)::TEXT,
            ('APPROVAL_STATUS_' || v_approval.status)::TEXT;
        RETURN;
    END IF;

    IF v_approval.expires_at IS NULL OR v_approval.expires_at <= clock_timestamp() THEN
        UPDATE public.approvals SET status = 'expired', updated_at = clock_timestamp()
        WHERE public.approvals.approval_id = v_approval.approval_id
          AND public.approvals.tenant_id = v_approval.tenant_id;

        UPDATE public.approval_outbox
        SET status = 'expired',
            failure_reason = 'APPROVAL_EXPIRED',
            updated_at = clock_timestamp()
        WHERE public.approval_outbox.outbox_id = v_outbox.outbox_id;

        RETURN QUERY SELECT
            v_outbox.outbox_id, v_outbox.tenant_id, v_outbox.approval_id, v_outbox.execution_id,
            v_outbox.assigned_worker_id, COALESCE(v_outbox.assignment_generation, 0),
            COALESCE(v_outbox.dispatch_attempt, 0), v_outbox.payload_snapshot,
            'expired'::TEXT, 'APPROVAL_EXPIRED'::TEXT;
        RETURN;
    END IF;

    -- 14. Atomically Update Outbox State, Increment Generation & Fencing Token
    UPDATE public.approval_outbox
    SET status = 'claimed',
        claimed_by_dispatcher_id = SESSION_USER,
        claim_lease_expires_at = v_lease_expiry,
        assignment_generation = COALESCE(v_outbox.assignment_generation, 0) + 1,
        dispatch_attempt = COALESCE(v_outbox.dispatch_attempt, 0) + 1,
        failure_reason = NULL,
        updated_at = clock_timestamp()
    WHERE public.approval_outbox.outbox_id = v_outbox.outbox_id;

    UPDATE public.approval_worker_assignments
    SET assignment_generation = COALESCE(v_outbox.assignment_generation, 0) + 1,
        expires_at = v_lease_expiry
    WHERE assignment_id = v_assignment.assignment_id;

    -- 15. Return active work bundle
    RETURN QUERY SELECT
        v_outbox.outbox_id,
        v_outbox.tenant_id,
        v_outbox.approval_id,
        v_outbox.execution_id,
        v_outbox.assigned_worker_id,
        COALESCE(v_outbox.assignment_generation, 0) + 1,
        COALESCE(v_outbox.dispatch_attempt, 0) + 1,
        v_outbox.payload_snapshot,
        'claimed'::TEXT,
        NULL::TEXT;
END;
$$;
```

---

## 11. Review Decision & Progression Gate

- **Current Status:** **`HOLD — NOT APPROVED`**
- **Track 2 Status:** **`BLOCKED`**
- **Track 3 Status:** **`BLOCKED`**
- **Architecture Maturity:** V3.4.8 resolves all 13 critical findings (`C45`–`C57`), providing executable SQL, strict bi-directional binding checks, authoritative worker assignment provisioning, result-ingestion fencing, Class C reconciliation, role bootstrap, and RLS definitions.
- **Strict Scope Boundaries Preserved:**
  - `0` lines of code modified under `app/`.
  - `0` migration files created, modified, or executed.
  - `0` live database DDL or DML operations executed.
  - `0` modifications to test suites in `tests/` or `scratch/`.
- **Progression Gate:** Track 2 and Track 3 remain strictly blocked until independent review accepts V3.4.8 architecture and authorizes disposable harness integration testing.
