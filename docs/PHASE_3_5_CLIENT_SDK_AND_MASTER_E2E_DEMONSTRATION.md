# AgentOps Phase 3.5 — Client SDK & Master E2E Demonstration

**Status:** Implemented (Tier-2 mock-based, offline)
**Baseline:** Architecture V3.4.10 FROZEN | SQL Contract Revision 1.10 FROZEN
**Scenario:** 23-Step Automated Incident Remediation & Deployment Rollback
(Phase 3.1 REV_1_2 §"23-step" + Phase 3.5 E2E specification)

---

## 1. What was built

### 1.1 `agentops-client` SDK — `agentops_client/`

Standalone client package (no imports from `app.*`; only `cryptography` + `PyJWT`):

| Module | Provides |
|---|---|
| `agentops_client.keys` | Ed25519 keypair generation; PEM (PKCS#8 / SPKI) load/dump; public-from-private |
| `agentops_client.token` | `issue_agent_jwt(...)` — **EdDSA/Ed25519 only**, required claims `iss/aud/sub/tenant_id/iat/nbf/exp/jti`, `kid` header; default `iss="agentops-client"`, `aud="agentops-runtime"`. Output verifies against the real server `app.security.jwt.JwtVerifier`. |
| `agentops_client.canonical` | RFC 8785 JCS `canonicalize_json` + `compute_params_hash` (SHA-256). Byte-compatible with `app.agents.runtime.canonicalize_json` / `compute_params_hash` (parity asserted in tests). |
| `agentops_client.approvals` | `CryptographicApprovalGrant` (Ed25519) — `sign_approval_grant` / `verify_approval_grant`; `schema_version="v1.2"`, `risk_tier`, `tool_arguments_digest`, single-use `nonce`, `approved_by`, expiry; field matching incl. tenant/execution/task/agent/tool/version + digest. |
| `agentops_client.client` | `AgentOpsClient` (fresh JWT per request; `health`, `whoami`, `dispatch_task`→202+task_id, `get_task`, `stream_events`, `approve`); `Transport` protocol; `InMemoryTransport` (Tier-2); `HttpxTransport` (real HTTP). |
| `agentops_client.exceptions` | `AgentOpsClientError`, `ApprovalGrantVerificationError`. |

### 1.2 23-step E2E harness — `tests/e2e/harness.py`

`E2EHarness` wires **real platform code** into a synthetic offline environment.

**REAL (not mocked):**
`KeyManager` + `PublicKeyEntry` (Ed25519 lifecycle); `JwtVerifier` (strict
alg=`EdDSA`/`ES256`, `kid`, ownership, claims, leeway; rejects `none`/`HS*`);
`AgentIdentity` with **authoritative server-side permissions**; `ToolContract`;
`ToolRegistry`; `ToolExecutor` (arg validation, `AuthorizationPolicy`, output
validation, audit emission); `AuthorizationPolicy` + `VerifiedApprovalGrant`
(single-use, expiry, field match); append-only `AuditEvent`;
`AuditWALBuffer` (HMAC-SHA256 chained WAL + tamper check);
`MultiModelRouter` (domestic sovereignty); `WorkloadTrustProfileManager`;
`OSContainmentSupervisor.validate_host_containment`; `canonicalize_json` /
`compute_params_hash`; `agentops_client` SDK.

**MOCKED (Tier-2, honest):** because Phase 3.2 defers durable persistence and
no PostgreSQL/Redis/Celery is running offline, and SQL Rev 1.10 is a frozen
contract **not applied** by `app/migrations`:
- `MockApprovalOutbox` — in-memory `public.approval_outbox` +
  `claim_approval_for_dispatch()`; atomic claim (lock + SKIP-LOCKED analog),
  lease expiry, monotonic `assignment_generation`, `pending_claim/claimed/
  dispatched_complete`, `execution_denied`, checkpointed `payload_snapshot`.
- `MockRedis` (`agent_dispatch`), `MockCelery`, `MockKubernetes`,
  `MockSubprocessSandbox`, in-memory SSE event log, in-memory agent registry
  mirroring `public.agents` + `public.agent_credentials`.
- Ed25519 approval grant is verified cryptographically **here**; app-side
  `VerifiedApprovalGrant` does not itself verify signatures (documented in code).
- Plain SemVer tool versions (`1.0.0`) are used; the frozen dual-digest
  `tool_version="<semver>@manifest:...+artifact:..."` binding is a
  specification-level requirement not enforced by app `ToolContract`.

### 1.3 Ordered 23-step suite — `tests/e2e/test_incident_remediation_e2e.py`

23 ordered tests `test_01_...` … `test_23_...`, shared state, asserting each
step, plus end-state checks (`dispatched_complete`, `execution_completed`,
HMAC WAL integrity, 23 recorded steps in order). Steps map 1:1 to the frozen
23-step workflow (token issuance → dispatch → gateway verify → outbox → Redis →
stream → atomic claim → claim granted → `worker_claimed` → planning → low-risk
diagnostic → diagnostic exec → `execution_succeeded` → `tool_completed` →
high-risk proposal → approval gate → suspension/checkpoint →
`approval_required` → operator Ed25519 signing → `/approve` → re-claim +
grant verify + post-approval invariance + nonce → sandboxed execution →
`dispatched_complete` + `execution_completed` + final audit).

### 1.4 Real-FastAPI E2E — `tests/e2e/test_e2e_gateway_http.py`

httpx `TestClient` against `app.main:app`; SDK-issued Ed25519 JWT → real
`JwtVerifier` + `/api/v1/auth/me`; RFC 7807 on 401; `WWW-Authenticate`;
rejects tampered token + forged `HS256`. Only persistent DB identity
resolution is shimmed (no database).

### 1.5 Offline demo — `scripts/run_e2e_demo.py`

`python scripts/run_e2e_demo.py` → runs the 23-step suite offline, writes
`e2e_report.xml` (JUnit). No network, no database.

---

## 2. Known limitations (honest)

- Tier-2 mock-based; not a live PostgreSQL + Redis + Celery + Kubernetes run.
- Production gateway routes `POST /api/v1/tasks/dispatch`, `GET /api/v1/tasks/{task_id}`,
  `GET .../stream` (SSE) and `POST .../approve` are now implemented as FastAPI
  routes in `app/router/tasks.py` (update 2026-12-09; this note originally said
  they were not yet implemented). The 23-step offline suite still exercises them
  via the in-memory mock gateway + SDK transport; the real routes are covered by
  the live tests in `tests/e2e/test_e2e_live_gateway.py` (requires PostgreSQL). Real persistent identity resolution
  (`PersistentKeyManager` + `IdentityResolver` over SQL RLS) requires a live DB.
- `app.security.authorization.VerifiedApprovalGrant` does not verify Ed25519
  signatures; grant verification is performed by `agentops_client` before
  constructing it.
- App `ToolContract` uses plain SemVer; frozen dual-digest tool binding and
  PostgreSQL Rev 1.10 procedures (`claim_approval_for_dispatch`, etc.) are not
  wired to a live DB; mocks reproduce semantics.
- `app.agents.runtime.canonicalize_json` is the platform canonicalization
  profile, not full RFC 8785 (e.g. UTF-16 key ordering, shortest-float
  formatting); SDK mirrors it for digest parity.
