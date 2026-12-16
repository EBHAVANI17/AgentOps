# Phase 2.5 Architecture — Master Blocker Traceability Matrix (C1 to C86)

This document provides exhaustive, line-by-line traceability and empirical verification evidence for all eighty-six architecture review blockers identified across all review rounds (C1 through C86), with detailed focus on remediations for **C71 through C86** in **Version 3.11**.

---

## 1. Master Traceability Table (C1 – C86)

| Blocker | Round | Severity | Defect Summary | V3.11 Section | Database Object / Constraint | Verification Artifact |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **C1–C55** | V3.3–V3.8 | Varied | Foundational approval lifecycle, dual-event model, JCS canonicalization, fencing counters, and RLS baselines | Sections 1–10 | Full core schema & constraints | `scratch/test_v3_9_actor_integrity.py`, `scratch/test_v3_9_execution_binding.py` |
| **C56** | V3.9 | Critical | Operator identity is not authenticated | Section 3.1, 7.5 | Cryptographic `p_assertion_jwt` | `scratch/test_v3_11_adversarial.py` |
| **C57** | V3.9 | Critical | Execution binding does not prove exact approved operation | Section 6.1, 7.5 | Strict `ExecutionBindingV1` validation | `scratch/test_v3_11_adversarial.py` |
| **C58** | V3.9 | Critical | Registry validation does not verify the approved contract | Section 5.1.1, 7.5 | Contract & policy invariant checks | `scratch/test_v3_11_adversarial.py` |
| **C59** | V3.9 | Critical | Expired in-flight non-idempotent work can be reclaimed | Section 10.1, 10.3 | Non-idempotent -> `uncertain` | `scratch/test_v3_11_adversarial.py` |
| **C60** | V3.9 | Critical | Dispatch completion accepts expired leases | Section 10.5 | Enforce `lease_expires_at > now` | `scratch/test_v3_11_adversarial.py` |
| **C61** | V3.9 | High | Tenant-safe foreign keys are still missing | Section 5.1.2–5.1.6 | Composite tenant foreign keys | `docs/PHASE_2_5_V3_11_SQL_PRIVILEGE_AND_INTEGRITY_MATRIX.md` |
| **C62** | V3.9 | High | Dispatch state constraints are not exhaustive | Section 5.1.6 | Exhaustive 7-state check constraint | `scratch/test_v3_11_adversarial.py` |
| **C63** | V3.9 | High | Worker claim identity and lease parameters not validated | Section 10.2, 10.3 | `public.registered_workers` | `scratch/test_v3_11_adversarial.py` |
| **C64** | V3.9 | High | Lifecycle update predicates not tenant/state-bound | Section 7.2–7.6 | Compound predicates & `ROW_COUNT` | `docs/PHASE_2_5_APPROVAL_ARCHITECTURE_V3_11.md` |
| **C65** | V3.9 | High | `SECURITY DEFINER` hardening not demonstrated | Section 4.1–4.4 | Role isolation, search path, ACLs | `docs/PHASE_2_5_V3_11_SQL_PRIVILEGE_AND_INTEGRITY_MATRIX.md` |
| **C66** | V3.9 | High | Retry and failure lifecycle not fully defined | Section 10.5 | Complete `dispatch_fail_retryable` | `scratch/test_v3_11_adversarial.py` |
| **C67** | V3.9 | High | Outbox transition procedure suite partially supplied | Section 7, 10 | Unabridged SQL procedure suite | `docs/PHASE_2_5_APPROVAL_ARCHITECTURE_V3_11.md` |
| **C68** | V3.9 | High | Security-denial metadata lacks size limits and sanitization | Section 5.1.5, 7.1 | Allowlisted, capped metadata | `scratch/test_v3_11_adversarial.py` |
| **C69** | V3.9 | Medium | Idempotency token JCS tested for only one envelope | Section 8.3 | 6 cross-language test vectors | `scratch/test_v3_11_adversarial.py` |
| **C70** | V3.9 | Medium | PostgreSQL crypto & canonicalization dependencies not verified | Section 9.1–9.3 | `pgcrypto`, recursive `canonical_json`| `docs/PHASE_2_5_APPROVAL_ARCHITECTURE_V3_11.md` |
| **C71** | V3.10 | Critical | JWT claim validation has SQL NULL bypasses | Section 7.1 | Null-safe `IS DISTINCT FROM`, timing | `scratch/test_v3_11_adversarial.py` |
| **C72** | V3.10 | Critical | Retired assertion keys bypass grace deadline when deadline is NULL | Section 7.1 | Null-safe grace deadline validation | `scratch/test_v3_11_adversarial.py` |
| **C73** | V3.10 | Critical | Agent assertions not validated against agent registry & permissions | Section 7.5 | `public.agents` lookup, `FOR SHARE` | `scratch/test_v3_11_adversarial.py` |
| **C74** | V3.10 | Critical | Worker identity can be impersonated via function parameter | Section 10.3 | Mandatory worker assertion JWT | `scratch/test_v3_11_adversarial.py` |
| **C75** | V3.10 | High | Outbox retry policy not bound to approved operation | Section 5.1.4, 7.5 | Strict `v_tool.max_retries = v_rec.max_retries` | `scratch/test_v3_11_adversarial.py` |
| **C76** | V3.10 | High | Reclaiming idempotent dispatch erases execution history | Section 5.1.8, 10.4 | `tool_execution_dispatch_attempts` | `scratch/test_v3_11_adversarial.py` |
| **C77** | V3.10 | High | Worker authorization scope insufficiently demonstrated | Section 10.2 | Admin-only `global_pool`, audit log | `docs/PHASE_2_5_APPROVAL_ARCHITECTURE_V3_11.md` |
| **C78** | V3.10 | Medium | Base64url decoding does not handle padding & canonical encoding | Section 7.1 | Defensive padding normalization | `scratch/test_v3_11_adversarial.py` |
| **C79** | V3.10 | Medium | HMAC comparison uses standard equality instead of constant-time | Section 9.3 | `public.constant_time_bytes_equal` | `docs/PHASE_2_5_APPROVAL_ARCHITECTURE_V3_11.md` |
| **C80** | V3.10 | Medium | Search path hardening omits catalog pinning | Section 4.2 | `SET search_path = pg_catalog, public, pg_temp` | `docs/PHASE_2_5_V3_11_SQL_PRIVILEGE_AND_INTEGRITY_MATRIX.md` |
| **C81** | V3.10 | Medium | `p_execution_binding` not verified as JSON object type | Section 7.5 | `jsonb_typeof() IS DISTINCT FROM 'object'` | `scratch/test_v3_11_adversarial.py` |
| **C82** | V3.10 | Medium | Tool registry concurrency not resolved | Section 7.5 | `FOR SHARE` row lock on tool registry | `docs/PHASE_2_5_APPROVAL_ARCHITECTURE_V3_11.md` |
| **C83** | V3.10 | Medium | Dispatch retry accounting and dead-letter transitions incomplete | Section 10.5 | Atomic retry counting in failure proc | `scratch/test_v3_11_adversarial.py` |
| **C84** | V3.10 | Medium | Dispatch claim response omits `contract_digest` | Section 10.3 | Return `contract_digest` in claim proc | `docs/PHASE_2_5_APPROVAL_ARCHITECTURE_V3_11.md` |
| **C85** | V3.10 | Medium | Audit events lack explicit immutability triggers | Section 5.1.5, 5.1.6 | Append-only triggers on audit tables | `docs/PHASE_2_5_APPROVAL_ARCHITECTURE_V3_11.md` |
| **C86** | V3.10 | Medium | `consumed_by` does not distinguish actor type | Section 5.1.4, 7.5 | Polymorphic actor FKs on approval | `docs/PHASE_2_5_APPROVAL_ARCHITECTURE_V3_11.md` |
