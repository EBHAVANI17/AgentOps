# Phase 2.5 Architecture — Blocker Traceability Matrix (C1 to C25)

This document provides complete, exhaustive traceability for all twenty-five architecture review blockers identified across Versions 3.0 through 3.4, documenting the root cause, architectural resolution, exact document section reference, and adversarial test coverage for each in **Version 3.5**.

---

## 1. Traceability Summary Table

| Blocker ID | Originating Review | Severity | Summary Description | V3.5 Section | Adversarial Test |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **C1** | V3.3 | Critical Blocker | Contradictory `consumed` check constraint (`consumed_by_agent_id IS NULL`) | Section 5.1.3 | Test 11, Test 24 |
| **C2** | V3.3 | Critical Blocker | Execution-binding bypass using SQL `<>` with nullable columns | Section 6.1, 7.6 | Test 25, 26, 27 |
| **C3** | V3.3 | Critical Blocker | Unauthenticated idempotency lookup and concurrent race conditions | Section 7.2, 8.2 | Test 9, 28, 29 |
| **C4** | V3.3 | Critical Blocker | `SECURITY DEFINER` caller identity confusion via `current_user` | Section 4.2, 7.7 | Test 18, Test 30 |
| **C5** | V3.3 | Critical Blocker | Key retirement grace period not checked against deadline timestamp | Section 4.1, 7.1 | Test 31, Test 32 |
| **C6** | V3.3 | Security Blocker | Conflation of custom serialization with RFC 8785 (JCS) | Section 9.1, 9.2 | Test 22, Test 33 |
| **C7** | V3.3 | Correctness Blocker | Assertion string concatenation byte mismatch between Python & PostgreSQL | Section 3.1, 3.2 | Test 34 |
| **C8** | V3.3 | Security Claim | Unverifiable hardware constant-time claim in PL/pgSQL | Section 3.4 | Test 35 |
| **C9** | V3.3 | Correctness Blocker | Unhandled type cast exceptions on malformed assertion tokens | Section 7.1 | Test 36, Test 37 |
| **C10** | V3.3 | Lifecycle Blocker | `transition_revoke` allowed revoking expired approvals | Section 7.5 | Test 38 |
| **C11** | V3.3 | Security Blocker | Consumer agent permission verification omitted in database | Section 2.1, 7.6 | Test 39 |
| **C12** | V3.3 | Relational Blocker | `actor_assertions` lacked foreign key to `public.agents` | Section 5.1.2 | Test 40 |
| **C13** | V3.3 | Privilege Blocker | Undefined ownership and privilege model for definer roles | Section 4.1, 4.2 | Test 16, Test 17 |
| **C14** | V3.3 | Audit Blocker | Missing `BEFORE TRUNCATE` trigger on audit and approval tables | Section 4.2, 5.4 | Test 41 |
| **C15** | V3.4 | Critical Blocker | `actor_assertions` referenced nonexistent column `created_at` | Section 5.1.2 | Test 42 |
| **C16** | V3.4 | Critical Blocker | Non-login role `agentops_definer` lacked table and sequence grants | Section 4.2 | Test 43 |
| **C17** | V3.4 | Critical Security Blocker| Nullable JSONB permissions operator `?` bypassed via `IF NOT (NULL)` | Section 7.1–7.6 | Test 44, Test 45 |
| **C18** | V3.4 | Security Blocker | Colon delimiter concatenation in request hash computation | Section 7.2, 8.2 | Test 46 |
| **C19** | V3.4 | Operational Blocker | Sweeper used ambiguous role check and omitted RLS tenant context | Section 4.2, 7.7 | Test 47, Test 48 |
| **C20** | V3.4 | Lifecycle Blocker | Terminal states (`consumed`, `rejected`) overwritten by clock check | Section 5.2, 7.3–7.7 | Test 49, Test 50 |
| **C21** | V3.4 | Security Blocker | Self-rejection allowed; missing mutually exclusive metadata invariants | Section 5.1.3, 7.4 | Test 51, Test 52 |
| **C22** | V3.4 | Multi-Tenant Blocker | `assertion_keys` lacked tenant scoping; keys shared across tenants | Section 4.1, 7.1 | Test 53 |
| **C23** | V3.4 | Parsing Blocker | Dot delimiters in assertion tokens ambiguous when `key_id` contains dots| Section 3.3, 7.1 | Test 54 |
| **C24** | V3.4 | Cryptographic Blocker| JCS integer range unbounded; IEEE-754 overflow risk | Section 9.1–9.3 | Test 33 |
| **C25** | V3.4 | Transaction Blocker | Nonce consumed on transaction rollback or unhandled failure | Section 3.5, 7.1–7.7 | Test 55 |

---

## 2. Detailed Root Cause Analysis & Architectural Remediation

### C1 through C14: V3.3 Resolutions

#### **C1: Contradictory `consumed` Check Constraint**
- **Root Cause:** In V3.3, `ck_approvals_consumed_invariants` erroneously specified `consumed_by_agent_id IS NULL`, directly contradicting `transition_consume` which updates `consumed_by_agent_id` to `p_consuming_agent_id`.
- **V3.5 Remediation:** Corrected the constraint in Section 5.1.3 to enforce `consumed_by_agent_id IS NOT NULL`, `consumed_at IS NOT NULL`, and `consumed_at >= reviewed_at`. Validated in Test 24.

#### **C2: NULL Execution-Binding Bypass**
- **Root Cause:** Standard SQL `<>` operators return `NULL` when compared against a `NULL` column, causing `IF OLD.col <> NEW.col` checks to evaluate as `FALSE` and skip enforcement.
- **V3.5 Remediation:** All column equality and execution-binding checks utilize `IS DISTINCT FROM` in triggers (Section 6.1) and stored procedures (Section 7.6). Mandatory entry validation rejects NULL arguments. Validated in Tests 25, 26, 27.

#### **C3: Unauthenticated Idempotency Lookup & Concurrency Race**
- **Root Cause:** V3.3 checked idempotency before verifying the actor assertion, allowing attackers to probe approval existence. Additionally, concurrent requests raced on unique indexes without retry handlers.
- **V3.5 Remediation:** Actor assertion verification executes strictly *before* idempotency lookup. Concurrent race conditions are caught via `EXCEPTION WHEN unique_violation` with safe retry (Section 7.2). Validated in Tests 9, 28, 29.

#### **C4: `SECURITY DEFINER` Caller Identity Confusion**
- **Root Cause:** Functions checked `current_user <> 'agentops_admin'`. Inside `SECURITY DEFINER`, `current_user` evaluates to the function definer rather than the invoking session user.
- **V3.5 Remediation:** Rely exclusively on `session_user` and `pg_has_role(session_user, ..., 'MEMBER')` (Section 4.2, 7.7). Validated in Test 30.

#### **C5: Key Retirement Grace Period Deadline**
- **Root Cause:** V3.3 accepted keys with `status = 'retired'` indefinitely without enforcing a time limit.
- **V3.5 Remediation:** Added `retired_at TIMESTAMPTZ` column. Verifier enforces `clock_timestamp() <= retired_at + INTERVAL '300 seconds'` (Section 7.1). Validated in Tests 31, 32.

#### **C6: Separation of Custom Serialization from RFC 8785**
- **Root Cause:** Custom typed serialization (decimals, datetimes) was conflated with standard RFC 8785 JSON Canonicalization.
- **V3.5 Remediation:** Formal two-phase architecture: Phase 1 AST Normalization transforms values into primitive JSON structures; Phase 2 applies pure RFC 8785 JCS (Section 9.1, 9.2). Validated in Tests 22, 33.

#### **C7: Python and PostgreSQL Byte Compatibility**
- **Root Cause:** Concatenating JSON strings manually in PL/pgSQL risked whitespace and escaping discrepancies against Python `json.dumps`.
- **V3.5 Remediation:** Standardized an ASCII-only Canonical JSON assertion envelope with sorted keys. Proved 100% byte-for-byte match with SHA-256 digest `5ad861f0...` (Section 3.1, 3.2). Validated in Test 34.

#### **C8: Microarchitectural Constant-Time Clarification**
- **Root Cause:** V3.3 claimed hardware constant-time execution over PL/pgSQL loops.
- **V3.5 Remediation:** Reframed as "timing-mitigated non-short-circuiting byte comparison" (`constant_time_bytea_eq`) and documented exact microarchitectural scope (Section 3.4). Validated in Test 35.

#### **C9: Unhandled Assertion Token Cast Exceptions**
- **Root Cause:** Casting `v_parts[3]::BIGINT` or decoding hex signatures directly threw unhandled PostgreSQL exceptions on malformed tokens.
- **V3.5 Remediation:** Added regex pre-validation (`^[0-9]{1,12}$`, `^[a-f0-9]{64}$`, `^[a-f0-9]{32}$`) returning clean error codes (Section 7.1). Validated in Tests 36, 37.

#### **C10: Revocation Missing Expiration Precedence**
- **Root Cause:** `transition_revoke` allowed revoking expired records or failed to transition them to `expired`.
- **V3.5 Remediation:** Expiration precedence checked first. Active expired records transition to `expired`; terminal records log denial (Section 7.5). Validated in Test 38.

#### **C11: Consumer Agent Permission Verification**
- **Root Cause:** `transition_consume` verified the requesting agent ID but omitted database-level permission checks.
- **V3.5 Remediation:** Added database check `COALESCE(v_consumer_perms ? 'tools:execute', FALSE) IS NOT TRUE` (Section 7.6). Validated in Test 39.

#### **C12: `actor_assertions` Referential Integrity**
- **Root Cause:** `actor_assertions` lacked a composite foreign key to `public.agents`.
- **V3.5 Remediation:** Added `CONSTRAINT fk_actor_assertions_agent FOREIGN KEY (tenant_id, actor_id) REFERENCES public.agents (tenant_id, agent_id) ON DELETE RESTRICT` (Section 5.1.2). Validated in Test 40.

#### **C13: Function Owner & Privilege Model**
- **Root Cause:** Missing explicit role hierarchy and ownership definitions for `SECURITY DEFINER` functions.
- **V3.5 Remediation:** Established dedicated non-login role `agentops_definer` owning all functions, with restricted execution grants (Section 4.1, 4.2). Validated in Tests 16, 17.

#### **C14: TRUNCATE Audit Trigger Protection**
- **Root Cause:** Immutability triggers guarded `UPDATE` and `DELETE` but allowed `TRUNCATE`.
- **V3.5 Remediation:** Added `BEFORE TRUNCATE` trigger raising exceptions on all audit and approval tables (Section 5.4). Validated in Test 41.

---

### C15 through C25: V3.4 Resolutions in V3.5

#### **C15: `actor_assertions` Missing Column**
- **Root Cause:** `public.actor_assertions` defined `CONSTRAINT ck_actor_assertions_expiry CHECK (expires_at > created_at)` but omitted the `created_at` column.
- **V3.5 Remediation:** Added `created_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp()` to `public.actor_assertions` (Section 5.1.2). Validated in Test 42.

#### **C16: `agentops_definer` Privilege Gaps**
- **Root Cause:** The `agentops_definer` role owned the functions but had not been granted DML privileges on tables or sequence usage.
- **V3.5 Remediation:** Explicitly granted `USAGE ON SCHEMA public, app_security`, `SELECT, INSERT, UPDATE ON TABLE public.approvals`, `SELECT, INSERT ON TABLE public.approval_events, public.actor_assertions`, `SELECT ON TABLE public.agents, app_security.assertion_keys`, and sequence usage (Section 4.2). Validated in Test 43.

#### **C17: Nullable JSONB Permissions Operator `?` Bypass**
- **Root Cause:** PL/pgSQL expression `v_perms ? 'perm'` evaluates to `NULL` if `v_perms` is null. The check `IF NOT (NULL)` evaluates to `NULL`, failing open and bypassing security!
- **V3.5 Remediation:** Refactored all permission checks across all functions to:
  `IF COALESCE(v_perms ? 'perm', FALSE) IS NOT TRUE THEN RETURN ...; END IF;` (Section 7.1–7.6). Validated in Tests 44, 45.

#### **C18: Colon Delimiter Concatenation in Request Hash**
- **Root Cause:** Concatenating fields with colons (`a || ':' || b`) created delimiter collision vulnerabilities.
- **V3.5 Remediation:** Standardized on structured Canonical JSON `jsonb_build_object` binding all 10 creation parameters deterministically (Section 7.2, 8.2). Validated in Test 46.

#### **C19: Sweeper Role Check & Missing RLS Context**
- **Root Cause:** Sweeper used ambiguous caller checks and failed to establish `app.tenant_id`, causing PostgreSQL RLS policies to evaluate to empty sets.
- **V3.5 Remediation:** Checked membership via `pg_has_role(session_user, 'agentops_sweeper_worker', 'MEMBER')` and set transaction-local tenant context via `PERFORM set_config('app.tenant_id', p_tenant_id, true)` (Section 4.2, 7.7). Validated in Tests 47, 48.

#### **C20: Lifecycle State Machine Inconsistency**
- **Root Cause:** Calling operations on terminal records (`consumed`, `rejected`) updated their status to `expired` if current time exceeded `expires_at`.
- **V3.5 Remediation:** Formally derived the 6x5 state transition matrix. Expiration precedence applies only to active states (`pending`, `approved`). Terminal states are immutable and record denial events (Section 5.2, 7.3–7.7). Validated in Tests 49, 50.

#### **C21: Self-Rejection & Metadata Invariants**
- **Root Cause:** Requesters could reject their own requests (confusing audit trail), and metadata fields lacked mutually exclusive check constraints across statuses.
- **V3.5 Remediation:** Enforced strict prohibition on self-rejection (`SELF_REJECTION_FORBIDDEN`; agents must use `transition_revoke`). Defined comprehensive mutually exclusive column check constraints for all 9 metadata fields across all 6 statuses (Section 5.1.3, 7.4). Validated in Tests 51, 52.

#### **C22: Tenant-Scoped Assertion Keys**
- **Root Cause:** `app_security.assertion_keys` stored keys globally by `key_id`, risking cross-tenant key reuse.
- **V3.5 Remediation:** Added `tenant_id VARCHAR(128) NOT NULL` to `assertion_keys` with composite uniqueness on `(tenant_id, key_id)`. Verifier queries strictly with `WHERE key_id = v_key_id AND tenant_id = p_tenant_id` (Section 4.1, 7.1). Validated in Test 53.

#### **C23: Token Encoding Separator Ambiguity**
- **Root Cause:** If `key_id` contained periods, splitting on `.` resulted in $> 4$ components or ambiguous indexing.
- **V3.5 Remediation:** Restricted `key_id` regex to `^[a-zA-Z0-9_\-]{1,64}$` (strictly prohibiting periods). Guaranteed exactly 4 dot-separated parts (Section 3.3, 7.1). Validated in Test 54.

#### **C24: JCS Numeric Model and Ordering**
- **Root Cause:** Standard JSON allows arbitrary-precision numbers, but JCS requires IEEE-754 compatibility; integers $> 2^{53}-1$ lose precision in JavaScript runtimes.
- **V3.5 Remediation:** Restricted integers to $[-2^{53}+1, 2^{53}-1]$, rejected non-finite floats, normalized `-0.0` to `0.0`, and enforced UTF-16 code unit ordering (Section 9.1–9.3). Validated in Test 33.

#### **C25: Nonce Consumption & Transaction Semantics**
- **Root Cause:** Ambiguity regarding whether nonces should be consumed upon business denials or database errors.
- **V3.5 Remediation:** Formally classified outcomes: Protocol failures do not consume nonces; business denials consume nonces and commit audit events; database crashes roll back atomically (Section 3.5, 7.1–7.7). Validated in Test 55.
