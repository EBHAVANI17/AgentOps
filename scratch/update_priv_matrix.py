import os, hashlib

priv_path = r'c:/Users/Bhavani/Agent Op/agentops-platform/docs/PHASE_2_5_V3_4_10_PRIVILEGE_AND_RLS_MATRIX.md'
with open(priv_path, 'r', encoding='utf-8') as f:
    text = f.read()

# Update document header
text = text.replace(
    "**Document Version:** 1.5 (Remediation Candidate — Pending Independent Re-Audit)",
    "**Document Version:** 1.6 (Remediation Candidate — Pending Independent Static Re-Audit)"
)
text = text.replace(
    "**Status:** READY FOR INDEPENDENT RE-AUDIT (`HOLD — AWAITING INDEPENDENT RE-AUDIT`)",
    "**Status:** REVISION 1.6 REMEDIATION CANDIDATE (`HOLD — PENDING INDEPENDENT RE-AUDIT`)"
)

# Add explicit section on system_actors access model
actors_sec = """### 4.3 `system_actors` Tenant Isolation & Access Model (AUDIT-REV15-03)

`system_actors` is an authoritative, tenant-scoped registry of authorized agents, human reviewers, schedulers, and workers. It contains:
- `actor_id UUID PRIMARY KEY`: Unique actor identifier.
- `tenant_id TEXT NOT NULL`: Strict tenant isolation discriminator.
- `actor_type TEXT NOT NULL`: Discriminator in `('scheduler', 'worker', 'operator')`.
- `status TEXT NOT NULL`: Lifecycle state in `('active', 'suspended', 'revoked')`.
- `public_key_hex TEXT`: Ed25519/ECDSA public key for worker payload verification.
- `assigned_tools TEXT[]`: Whitelist of authorized tool capabilities.

#### Security & Access Boundaries:
1. **Tenant-Scoped Privacy:** Actor registrations, keys, and tool capabilities are confidential to each tenant. A global read policy (`USING (true)`) would expose all worker IDs, public keys, and operator assignments across tenant boundaries, violating multi-tenant isolation.
2. **Fail-Closed RLS Policy:**
   ```sql
   CREATE POLICY rls_actors_tenant_isolation ON public.system_actors
   AS RESTRICTIVE FOR ALL TO PUBLIC
   USING (
       tenant_id = nullif(current_setting('agentops.authenticated_tenant', true), '')
   )
   WITH CHECK (
       tenant_id = nullif(current_setting('agentops.authenticated_tenant', true), '')
   );
   ```
3. **Engine-Level Enforcement:**
   - When `agentops.authenticated_tenant` is unset or empty, `system_actors` returns 0 visible rows.
   - When a stored procedure authenticates a scheduler, worker, or operator, it executes under the established tenant GUC, locking the actor row `FOR SHARE` strictly within `WHERE tenant_id = p_caller_tenant_id`.
   - `verify_schema_drift()` contains Assertion #42 verifying that `rls_actors_tenant_isolation` exists, enforces fail-closed GUC binding, and contains 0 `CURRENT_USER` fallbacks.
"""

if "### 4.3 `system_actors`" not in text:
    target_pos = text.find("### 4.2 Comprehensive Threat Model")
    text = text[:target_pos] + actors_sec + "\n" + text[target_pos:]

# Save to docs and artifacts
with open(priv_path, 'w', encoding='utf-8') as f:
    f.write(text)

art_priv_path = r'C:/Users/Bhavani/.gemini/antigravity/brain/a588a906-e458-44c9-b061-4b438a878e4e/PHASE_2_5_V3_4_10_PRIVILEGE_AND_RLS_MATRIX.md'
with open(art_priv_path, 'w', encoding='utf-8') as f:
    f.write(text)

h = hashlib.sha256(text.encode('utf-8')).hexdigest()
print("Updated Privilege Matrix SHA-256:", h)
