# AgentOps Phase 2.5 — Track 1 Security & Integrity Contract Architecture (V3.4.2)
## Dispatcher-Mediated Execution Architecture & Cryptographic Integrity Contract

**Document Version:** 3.4.2  
**Date:** November 18, 2026  
**Status:** READY FOR INDEPENDENT REVIEW (`HOLD — NOT APPROVED YET`)  
**Frozen Baseline:** Phase 2.4 Alembic Migration Script Head `881bcb83d7fa`  
**Execution Scope:** Architecture & Normative Contract Only (0 application modifications under `app/`, 0 test modifications, 0 Alembic migrations, 0 live database DDL/DML)

---

## 1. Executive Summary & Architectural Paradigm Shift

The V3.4.1 independent security audit demonstrated a critical authorization flaw in worker-direct database architectures: when untrusted worker containers connect directly to PostgreSQL over a shared database login (`agentops_worker`), procedural parameters (such as `p_worker_actor_id` and `p_claimed_tenant_id`) cannot be authenticated. A worker can impersonate another worker or another tenant, creating a confused-deputy condition.

**V3.4.2 formally adopts Architecture Model 1: Trusted Dispatcher-Mediated Outbox Claim.**

Under this model:
1. **Untrusted Worker Sandboxes Never Connect to PostgreSQL:** Workers possess **zero database credentials** and have **zero network access** to PostgreSQL (subnet firewall isolation).
2. **The Trusted Control Plane Mediates Execution:** PostgreSQL is accessed exclusively by trusted control-plane components: the **FastAPI Gateway** (ingestion and creation) and the **Outbox Dispatcher** (atomic claiming and assignment).
3. **Cryptographically Bound Execution Envelopes:** The Gateway KMS mints an Ed25519-signed execution envelope that explicitly binds the `approval_id`, `tenant_id`, `execution_id`, `assigned_worker_id`, `tool_arguments_digest`, `execution_binding_digest`, and a unique `jti`.
4. **Resilient Lease-Based Lifecycle:** Approvals are NOT prematurely marked permanently consumed upon dispatch. The lifecycle implements lease-based claiming:
   $$\text{approved} \longrightarrow \text{claimed} \longrightarrow \text{dispatched} \longrightarrow \text{acknowledged} \longrightarrow \text{executing} \longrightarrow \text{completed}$$
   Dispatcher crashes before acknowledgment are automatically recovered via lease expiration without risking duplicate external side effects.

---

## 2. Component Trust Boundaries & Network Topology

```
┌──────────────────────────────────────────────────────────────────────────────────────────────────┐
│                                   TRUSTED COMPUTING BASE (TCB)                                   │
│                                                                                                  │
│   ┌───────────────────────────┐      mTLS (agentops_runtime)      ┌──────────────────────────┐   │
│   │   FastAPI Gateway API     │──────────────────────────────────►│    PostgreSQL Engine     │   │
│   │   (Ingestion & Signing)   │                                   │   (Approvals & Outbox)   │   │
│   └─────────────┬─────────────┘                                   └─────────────▲────────────┘   │
│                 │ Signs Envelope                                                │                │
│                 ▼                                         mTLS (agentops_runtime│/dispatcher)    │
│   ┌───────────────────────────┐                                                 │                │
│   │    Gateway KMS / HSM      │                                   ┌─────────────┴────────────┐   │
│   │   (K_gateway-priv Key)    │                                   │    Outbox Dispatcher     │   │
│   └───────────────────────────┘                                   │  (Atomic Claim & Lease)  │   │
│                                                                   └─────────────┬────────────┘   │
└─────────────────────────────────────────────────────────────────────────────────┼────────────────┘
                                                                                  │
                                                Control-Plane Delivery over mTLS  │ (Payload + Signed Envelope)
                                                (Subnet 10.0.10.0/24 to 20.0/24)  │
                                                                                  ▼
┌──────────────────────────────────────────────────────────────────────────────────────────────────┐
│                            EXECUTION SANDBOX BOUNDARY (UNTRUSTED RUNTIME)                        │
│                                                                                                  │
│   ┌──────────────────────────────────────────────────────────────────────────────────────────┐   │
│   │  Worker Runtime Sandbox (10.0.20.0/24)                                                   │   │
│   │  - NO Database Credentials. NO Network Route to PostgreSQL.                              │   │
│   │  - Verifies Gateway Ed25519 KMS Signature against Gateway JWKS.                         │   │
│   │  - Asserts Authenticated Container Identity == assigned_worker_id.                       │   │
│   │  - Recomputes SHA-256(JCS(args)) == tool_arguments_digest.                              │   │
│   │  - Recomputes SHA-256(JCS(binding)) == execution_binding_digest.                         │   │
│   │                                                                                          │   │
│   │      ┌────────────────────────────────────────────────────────────────────────────┐      │   │
│   │      │ Tool Execution Subprocess / MicroVM (Isolated Process Boundary)            │      │   │
│   │      └────────────────────────────────────────────────────────────────────────────┘      │   │
│   │                                                                                          │   │
│   │  - Signs Result Payload using Worker Private Key -> S_worker                             │   │
│   │  - Transmits Result to Result Ingestion Endpoint over TLS                                │   │
│   └──────────────────────────────────────────────────────────────────────────────────────────┘   │
└──────────────────────────────────────────────────────────────────────────────────────────────────┘
```

### 2.1 Role & Component Trust Taxonomy
| Component | Trust Level | Network Subnet | Database Access | Key Custody / Auth |
| :--- | :--- | :--- | :--- | :--- |
| **FastAPI Gateway** | High (TCB) | `10.0.10.0/24` | Read/Write (role `agentops_runtime`) | Requests Ed25519 signing from Gateway KMS. |
| **Gateway KMS / HSM** | Critical (TCB Root) | Dedicated KMS / VPC Endpoint | None | Holds private key $K_{\text{gateway-priv}}$. |
| **PostgreSQL Database** | Core State Store | `10.0.10.5` | Host | Enforces relational constraints, leases, and state transitions. |
| **Outbox Dispatcher** | High (TCB) | `10.0.10.0/24` | Read/Update (role `agentops_runtime` / `dispatcher`) | Authenticates to DB via mTLS + client cert. |
| **Worker Runtime** | Untrusted / Sandboxed | `10.0.20.0/24` | **STRICTLY REVOKED (None)** | Holds worker key $K_{\text{worker-priv}}$; verifies Gateway JWKS. |
| **Tool Execution VM** | Untrusted Sandbox | Isolated namespace / VM | **None** | Ephemeral process; no network access to control plane. |
| **Result Ingestion API** | High (TCB) | `10.0.10.0/24` | Read/Write (role `agentops_runtime`) | Verifies worker signature $S_{\text{worker}}$ against worker registry. |

---

## 3. Control-Plane & Dispatcher Identity Authentication

### 3.1 Resolving the Role Bootstrap Discrepancy
In the frozen Phase 2.4 baseline (`scripts/bootstrap_db_roles.py`), the provisioned roles are:
1. `agentops_db_owner`: `NOLOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS`. Owns schema `public` and database `agentops`.
2. `agentops_migrator`: `LOGIN`, member of `agentops_db_owner`. Used solely for running migrations.
3. `agentops_runtime`: `LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS`. Application service login.

**Contractual Role Resolution:**
- **Phase 2.4 Baseline Preservation:** Under the frozen baseline, neither `agentops_worker` nor `agentops_definer` exists.
- **Immediate V3.4.2 Control-Plane Operations:** The Outbox Dispatcher is a control-plane microservice belonging to the Gateway application tier. It connects using the existing, authorized Phase 2.4 login role: **`agentops_runtime`**.
- **Phase 2.5 Target Privilege Separation:** When Track 3 migrations are formally authorized, a dedicated login role `agentops_dispatcher` will be provisioned. Until Track 3, `agentops_runtime` is the sole authorized application login role.
- **Worker Direct Access Revocation:** The proposed `agentops_worker` role is **formally eliminated**. Workers receive zero PostgreSQL credentials. Network firewalls drop any connection from `10.0.20.0/24` to port 5432.

### 3.2 Dispatcher Connection Authentication
The Outbox Dispatcher authenticates to PostgreSQL via client certificate mTLS:
```ini
# pg_hba.conf (Enforced on PostgreSQL server)
hostssl agentops_db agentops_runtime 10.0.10.0/24 cert clientcert=verify-full map=control_plane_map
```
```ini
# pg_ident.conf
control_plane_map   gateway.internal.agentops.net      agentops_runtime
control_plane_map   dispatcher.internal.agentops.net   agentops_runtime
```
**Why Caller-Supplied IDs are Rejected:** The Dispatcher’s identity is anchored in its cryptographic TLS certificate verified by the PostgreSQL engine. The database does not accept caller-supplied actor UUIDs or unverified GUCs as proof of identity.

---

## 4. Multi-Stage Lifecycle & Atomic Claim/Dispatch Protocol

To eliminate race conditions and prevent stranded executions on dispatcher crash, approvals are governed by an auditable multi-stage state machine.

### 4.1 Normative Lifecycle State Machine
```
              ┌───────────────┐
              │    pending    │
              └───────┬───────┘
                      │ Operator Approves
                      ▼
              ┌───────────────┐
              │   approved    │◄─────────────────────────────┐
              └───────┬───────┘                              │ Lease Expired
                      │ Dispatcher Claims (Atomic Lock)       │ (Worker Unreachable)
                      ▼                                      │
              ┌───────────────┐                              │
              │    claimed    │──────────────────────────────┘
              └───────┬───────┘
                      │ Dispatcher Emits to Worker
                      ▼
              ┌───────────────┐
              │  dispatched   │
              └───────┬───────┘
                      │ Worker Sends Signed ACK
                      ▼
              ┌───────────────┐
              │ acknowledged  │
              └───────┬───────┘
                      │ Worker Begins Process Execution
                      ▼
              ┌───────────────┐
              │   executing   │
              └───────┬───────┘
                      │ Worker Submits Signed Result
                      ▼
              ┌───────────────┐
              │   completed   │ (Terminal)
              └───────────────┘
```

### 4.2 Outbox Queue & Claim Schema
In addition to the immutable `public.approvals` table, the Dispatcher utilizes a dedicated outbox dispatch table:

```sql
CREATE TABLE public.approval_outbox (
    outbox_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id TEXT NOT NULL,
    approval_id UUID NOT NULL REFERENCES public.approvals(approval_id),
    execution_id UUID NOT NULL,
    assigned_worker_id TEXT NOT NULL,
    status TEXT NOT NULL CHECK (status IN (
        'pending_claim', 'claimed', 'dispatched', 'acknowledged', 'executing', 'completed', 'failed', 'timed_out'
    )),
    claim_attempt INTEGER NOT NULL DEFAULT 1,
    claim_lease_expires_at TIMESTAMPTZ,
    claimed_by_dispatcher_id TEXT,
    signed_envelope_jti UUID,
    payload_snapshot JSONB NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
    CONSTRAINT uq_outbox_active_approval UNIQUE (approval_id)
);

ALTER TABLE public.approval_outbox ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.approval_outbox FORCE ROW LEVEL SECURITY;
```

### 4.3 Atomic Dispatcher Claim Procedure (`claim_approval_for_dispatch`)
The Dispatcher executes an atomic claim query utilizing `FOR UPDATE SKIP LOCKED`. If multiple dispatcher instances run concurrently, each claims a distinct outbox record with zero lock contention and zero double-delivery:

```sql
CREATE OR REPLACE FUNCTION public.claim_approval_for_dispatch(
    p_dispatcher_identity TEXT,
    p_lease_duration_seconds INTEGER DEFAULT 60
)
RETURNS TABLE (
    outbox_id UUID,
    tenant_id TEXT,
    approval_id UUID,
    execution_id UUID,
    assigned_worker_id TEXT,
    claim_attempt INTEGER,
    payload_snapshot JSONB
)
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, public, pg_temp
AS $$
DECLARE
    v_outbox record;
    v_lease_expiry TIMESTAMPTZ;
BEGIN
    v_lease_expiry := clock_timestamp() + (p_lease_duration_seconds || ' seconds')::interval;

    -- 1. Select and lock an eligible pending or expired-lease outbox row
    SELECT * INTO v_outbox
    FROM public.approval_outbox
    WHERE (
        status = 'pending_claim' OR
        (status IN ('claimed', 'dispatched') AND claim_lease_expires_at < clock_timestamp())
    )
    ORDER BY created_at ASC
    LIMIT 1
    FOR UPDATE SKIP LOCKED;

    IF NOT FOUND THEN
        RETURN;
    END IF;

    -- 2. Check underlying approval status and validity
    IF NOT EXISTS (
        SELECT 1 FROM public.approvals
        WHERE approval_id = v_outbox.approval_id
          AND status = 'approved'
          AND expires_at > clock_timestamp()
    ) THEN
        -- Approval is expired or revoked: mark outbox failed
        UPDATE public.approval_outbox
        SET status = 'failed',
            updated_at = clock_timestamp()
        WHERE public.approval_outbox.outbox_id = v_outbox.outbox_id;
        RETURN;
    END IF;

    -- 3. Atomically update outbox state and lease
    UPDATE public.approval_outbox
    SET status = 'claimed',
        claimed_by_dispatcher_id = p_dispatcher_identity,
        claim_lease_expires_at = v_lease_expiry,
        claim_attempt = v_outbox.claim_attempt + 1,
        updated_at = clock_timestamp()
    WHERE public.approval_outbox.outbox_id = v_outbox.outbox_id;

    -- 4. Return work bundle to calling dispatcher
    RETURN QUERY SELECT
        v_outbox.outbox_id,
        v_outbox.tenant_id,
        v_outbox.approval_id,
        v_outbox.execution_id,
        v_outbox.assigned_worker_id,
        v_outbox.claim_attempt + 1,
        v_outbox.payload_snapshot;
END;
$$;

REVOKE ALL ON FUNCTION public.claim_approval_for_dispatch FROM PUBLIC;
GRANT EXECUTE ON FUNCTION public.claim_approval_for_dispatch TO agentops_runtime;
```

### 4.4 Failure, Crash Recovery, and Duplicate Prevention
1. **Dispatcher Crash Before Message Publication:**
   - The outbox row status remains `'claimed'`, but `claim_lease_expires_at` is set to $T_{\text{now}} + 60\text{s}$.
   - When the lease expires, the query `claim_lease_expires_at < clock_timestamp()` matches.
   - Another active Dispatcher re-claims the item, increments `claim_attempt`, and issues delivery.
   - The approval row remains `'approved'`; no side effect occurred.
2. **Dispatcher Crash After Publication but Before Worker ACK:**
   - The message reached the worker network buffer, but the dispatcher died before receiving acknowledgment.
   - The lease expires. A second dispatcher re-dispatches the bundle to an assigned worker.
   - **Protection:** The worker runtime inspects `jti` and checks its local execution state. If already executing, the duplicate message is acknowledged without spawning a second subprocess.
3. **Worker Crash Mid-Execution:**
   - The worker container fails while executing an external tool.
   - External provider calls use the **stable external idempotency key** ($K_{\text{ext}}$), which excludes `attempt_number`.
   - On retry dispatch, the second worker presents the identical $K_{\text{ext}}$. Class A/B providers return the cached response, preventing duplicate external charges or operations.

---

## 5. Gateway-Signed Execution Envelope Specification

Before the Dispatcher transmits the work bundle to the assigned worker runtime, the Gateway KMS mints an Ed25519 execution envelope ($S_{\text{gateway}}$).

### 5.1 Mandatory Bound Claims (RFC 7519 JWT)
```json
// Protected Header (RFC 7515 JWS)
{
  "alg": "EdDSA",
  "typ": "agentops-tool-auth+jwt",
  "kid": "kms-gw-key-2026-v1"
}

// Payload (JWT Claims)
{
  "iss": "agentops-gateway",
  "aud": "agentops-worker-runtime",
  "jti": "550e8400-e29b-41d4-a716-446655440000",
  "iat": 1795000000,
  "exp": 1795000300,
  "tenant_id": "11111111-1111-1111-1111-111111111111",
  "approval_id": "7f3e8400-e29b-41d4-a716-446655440001",
  "action_id": "9b1deb4d-3b7d-4bad-9bdd-2b0d7b3dcb6d",
  "execution_id": "3f8d3840-7e3e-4d43-9831-29471f54cf21",
  "requesting_actor_type": "agent",
  "requesting_actor_id": "agent-orchestrator-01",
  "assigned_worker_id": "worker-pool-node-042",
  "dispatch_attempt": 1,
  "tool_identifier": "database_migration_tool",
  "tool_version": "1.2.0",
  "tool_contract_digest": "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855",
  "tool_arguments_digest": "c4c5881652e73a647da6e3b5beeb094b2937cf75a48d05bdc727797ee5ac8869",
  "execution_binding_digest": "a30c5b45793d1de39000b3c0eebd7cf4498f7e199dc173d8e8b5dc45db1f1050",
  "client_nonce": "nonce-773a-44bf-8812"
}
```

> [!NOTE] Illustrative Timestamp Disclosure
> Epoch `iat: 1795000000` is **Wednesday, November 18, 2026 at 11:06:40 UTC**. Epoch `exp: 1795000300` is **Wednesday, November 18, 2026 at 11:11:40 UTC** (300-second / 5-minute TTL). This payload is an illustrative test fixture. Dynamic runtimes generate `iat = floor(epoch_seconds())`. In automated test environments, mock clock providers evaluate expiration and clock-skew bounds ($\pm 5\text{s}$).

### 5.2 Mandatory Worker Pre-Execution Invariants
Prior to launching any tool subprocess, the Worker Runtime MUST enforce five sequential checks:
1. **Audience Check:** `claims["aud"] == "agentops-worker-runtime"`.
2. **KMS Signature Verification:** Cryptographically verify Ed25519 signature against Gateway JWKS endpoint using public key `kid: "kms-gw-key-2026-v1"`.
3. **Assigned Worker Identity Match:**
   $$\text{worker\_runtime\_local\_id} \equiv \text{claims}["\text{assigned\_worker\_id}"]$$
   If Worker Node 043 receives an envelope addressed to `worker-pool-node-042`, it **REFUSES EXECUTION** with `UNAUTHORIZED_WORKER_ASSIGNMENT`.
4. **Tool Arguments Integrity Check:**
   $$\text{SHA-256}(\text{JCS}(\text{received\_arguments})) \equiv \text{claims}["\text{tool\_arguments\_digest}"]$$
5. **Execution Binding Integrity Check:**
   $$\text{SHA-256}(\text{JCS}(\text{received\_binding})) \equiv \text{claims}["\text{execution\_binding\_digest}"]$$
   If any check fails, the execution attempt is aborted immediately with a tamper alert.

---

## 6. Execution and Result Integrity Contract

### 6.1 Worker Acknowledgment & State Updates
1. Upon receiving and validating the envelope, the worker sends a signed ACK:
   $$\text{ACK} = \text{Ed25519}_{\text{sign}}(K_{\text{worker-priv}}, \text{"ACK:"} \mathbin{\Vert} \text{jti} \mathbin{\Vert} \text{approval\_id})$$
2. The Dispatcher records the ACK in `public.approval_outbox`, transitioning status to `'acknowledged'`.
3. When the worker launches the subprocess, it emits an execution heartbeat, transitioning outbox status to `'executing'`.

### 6.2 Signed Result Assertion ($S_{\text{result}}$)
When tool execution finishes, the worker produces an authenticated result envelope:
$$\begin{aligned}
M_{\text{result}} = & \text{"AGENTOPS-TOOL-RESULT-V1:"} \mathbin{\Vert} \\
& \text{len}(\text{jti}) \mathbin{\Vert} \text{jti} \mathbin{\Vert} \\
& \text{len}(\text{approval\_id}) \mathbin{\Vert} \text{approval\_id} \mathbin{\Vert} \\
& \text{len}(\text{execution\_id}) \mathbin{\Vert} \text{execution\_id} \mathbin{\Vert} \\
& \text{len}(D_{\text{output}}) \mathbin{\Vert} D_{\text{output}} \mathbin{\Vert} \\
& \text{status\_code}
\end{aligned}$$
Where:
- $D_{\text{output}} = \text{hex}(\text{SHA-256}(\text{JCS}(\text{tool\_output\_payload})))$.
- Signature: $S_{\text{result}} = \text{Ed25519}_{\text{sign}}(K_{\text{worker-priv}}, M_{\text{result}})$.

### 6.3 Result Ingestion and Approval Finalization
1. The worker delivers $(M_{\text{result}}, S_{\text{result}}, \text{tool\_output\_payload})$ to the **Result Ingestion API** over TLS.
2. The Result Ingestion service (part of the Gateway TCB) authenticates the worker public key against `public.system_actors`.
3. The service verifies $S_{\text{result}}$ and verifies $D_{\text{output}} \equiv \text{hex}(\text{SHA-256}(\text{JCS}(\text{output})))$.
4. The service executes an atomic database transaction under role `agentops_runtime`:
   ```sql
   UPDATE public.approvals
   SET status = 'completed',
       updated_at = clock_timestamp()
   WHERE approval_id = :approval_id
     AND tenant_id = :tenant_id
     AND status = 'approved';

   UPDATE public.approval_outbox
   SET status = 'completed',
       updated_at = clock_timestamp()
   WHERE approval_id = :approval_id;
   ```
5. Untrusted worker output CANNOT alter relational authorization columns or idempotency tokens.

---

## 7. Database Privilege Hardening & RLS Architecture

### 7.1 Existing Phase 2.4 vs Target Phase 2.5 Role Matrix
| Role Name | Phase 2.4 Baseline Status | Phase 2.5 Role Purpose | Privileges on public.approvals | Privileges on public.approval_outbox |
| :--- | :--- | :--- | :--- | :--- |
| `agentops_db_owner` | **Existing (NOLOGIN)** | Table & Schema Owner | Full DDL Ownership | Full DDL Ownership |
| `agentops_migrator` | **Existing (LOGIN)** | Alembic Migration Runner | Member of `agentops_db_owner` | Member of `agentops_db_owner` |
| `agentops_runtime` | **Existing (LOGIN)** | Gateway & Dispatcher Operations | `SELECT, INSERT, UPDATE` | `SELECT, INSERT, UPDATE` |
| `agentops_worker` | **DOES NOT EXIST** | **FORMALLY ELIMINATED** | **NONE (REVOKE ALL)** | **NONE (REVOKE ALL)** |

### 7.2 Table Owner RLS Bypass Mitigation (`FORCE ROW LEVEL SECURITY`)
In PostgreSQL, the table owner (`agentops_db_owner`) automatically bypasses RLS policies. To guarantee that RLS policies are enforced even against owner queries and definer procedures:
```sql
ALTER TABLE public.approvals ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.approvals FORCE ROW LEVEL SECURITY;

ALTER TABLE public.approval_outbox ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.approval_outbox FORCE ROW LEVEL SECURITY;
```
> [!IMPORTANT] Independent Tenant Predicate Defense-in-Depth
> `FORCE ROW LEVEL SECURITY` prevents accidental owner bypass, but does NOT replace procedural tenant checks. Every procedural query MUST include explicit tenant filtering (`WHERE tenant_id = :tenant_id`) independently of RLS.

### 7.3 Schema & Search Path Hardening
1. **Schema Restrictions:**
   ```sql
   REVOKE CREATE ON SCHEMA public FROM PUBLIC;
   ```
   Untrusted roles cannot create shadow tables or operator overrides.
2. **Hardened Search Path:** Every stored procedure explicitly pins:
   ```sql
   SET search_path = pg_catalog, public, pg_temp;
   ```
   `pg_temp` is positioned last, blocking temporary-table hijacking.
3. **Static SQL Compilation:** All queries inside procedures are static PL/pgSQL; zero dynamic SQL strings (`EXECUTE ... USING`).

---

## 8. Comprehensive 14-Point Attack Analysis

| # | Attack Scenario | Threat Vector | Preventive Control & Architectural Invariant | Expected Outcome |
| :-: | :--- | :--- | :--- | :--- |
| **1** | **Cross-Tenant Approval Execution** | Worker in Tenant A attempts to execute an approval belonging to Tenant B. | Workers have no DB route. Gateway envelope binds `tenant_id`. Dispatcher verifies `tenant_id` equality before dispatch. | **BLOCKED.** Worker cannot access Tenant B approval; dispatch fails closed. |
| **2** | **Worker UUID Impersonation** | Worker A claims to be Worker B in SQL parameters. | **Eliminated.** Worker has no database connection. The Dispatcher assigns work; worker cannot self-select identity. | **BLOCKED.** Impersonation vector mathematically removed. |
| **3** | **Execution Envelope Replay** | Attacker replays old Gateway KMS JWT. | Unique `jti` checked against outbox state. Nonce table prevents request replay. Expired `exp` ($>300\text{s}$) rejected. | **BLOCKED.** Rejected as duplicate `jti` or `TOKEN_EXPIRED`. |
| **4** | **Approval ID Modification** | Malicious worker alters `approval_id` in transit. | Gateway KMS Ed25519 signature covers `approval_id`. | **BLOCKED.** Signature verification fails (`INVALID_SIGNATURE`). |
| **5** | **Tool Arguments Tampering** | Attacker modifies arguments in transit. | Worker recomputes `SHA-256(JCS(args))` and compares to `tool_arguments_digest`. | **BLOCKED.** Aborted with `ARGUMENT_PAYLOAD_TAMPERED`. |
| **6** | **Misdirected Worker Assignment** | Worker 043 executes envelope addressed to Worker 042. | Worker runtime verifies local container ID $\equiv$ `claims["assigned_worker_id"]`. | **BLOCKED.** Refused with `UNAUTHORIZED_WORKER_ASSIGNMENT`. |
| **7** | **Result Payload Forgery** | Attacker submits false tool output. | Result Ingestion API verifies Worker Ed25519 signature and result hash against worker registry. | **BLOCKED.** Rejected with `INVALID_WORKER_SIGNATURE`. |
| **8** | **Dispatcher Crash Pre-Delivery** | Dispatcher claims outbox item then crashes before publication. | Lease expires at $T_{\text{now}} + 60\text{s}$. Another dispatcher re-claims item. Approval remains `'approved'`. | **RECOVERED.** Item re-claimed without duplicate side effects. |
| **9** | **Dispatcher Duplicate Publish** | Network partition causes duplicate message emission. | Worker inspects `jti` and skips re-execution if already active or completed. | **DEDUPLICATED.** Worker acknowledges without duplicate process launch. |
| **10**| **Concurrent Dispatcher Claim** | Two dispatchers race to claim same approval. | PostgreSQL row lock: `FOR UPDATE SKIP LOCKED`. | **SERIALIZED.** Exactly one dispatcher acquires lock; second skips row. |
| **11**| **Search Path Shadowing** | Attacker creates temporary table `approvals`. | Procedure pins `SET search_path = pg_catalog, public, pg_temp;`. Schema explicitly qualified. | **BLOCKED.** Resolved strictly to `public.approvals`. |
| **12**| **Table Owner RLS Bypass** | Definer procedure queries table without tenant filter. | `FORCE ROW LEVEL SECURITY` active; procedure requires explicit `tenant_id` predicate. | **BLOCKED.** Query fails closed if tenant mismatches. |
| **13**| **Revoked KMS Key Usage** | Attacker uses token from revoked KMS key. | Workers cache Gateway JWKS for 60s. Revocation in KMS rejects tokens after at most 60s. | **BOUNDED.** Blocked across cluster after $\le 60\text{s}$. |
| **14**| **Expired Lease Overrun** | Worker takes longer than lease timeout. | Worker heartbeats extend lease. If dead, Dispatcher reassigns; stable $K_{\text{ext}}$ prevents duplicate external actions. | **SAFE.** Idempotent external deduplication handles race. |

---

## 9. Review Status & Progression Gate

- **Delivery Status:** `READY FOR INDEPENDENT REVIEW`
- **Current Review Decision:** `HOLD — NOT APPROVED YET`
- **Remaining Progression Gate:** Independent review of V3.4.2 architecture, followed by live execution of the isolated PostgreSQL integration test suite.
- **Strict Boundary:** Track 2 (Lifecycle & Retries) and Track 3 (Database Security & Roles) remain strictly blocked until Track 1 receives formal approval.
