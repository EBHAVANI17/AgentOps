p_path = r'c:\Users\Bhavani\Agent Op\agentops-platform\docs\PHASE_2_5_V3_4_10_PRIVILEGE_AND_RLS_MATRIX.md'

with open(p_path, 'r', encoding='utf-8') as f:
    text = f.read()

text = text.replace(
    "**Document Version:** 1.10 (Targeted Remediation 3 Candidate — Post-Independent Audit 3)",
    "**Document Version:** 1.10 (Targeted Remediation 4 Candidate — Post-Independent Audit 4)"
)

text = text.replace(
    "**Status:** REVISION 1.10 REMEDIATION CANDIDATE (`HOLD — AWAITING INDEPENDENT AUDIT`)",
    "**Status:** REVISION 1.10 REMEDIATION CANDIDATE (`HOLD — AWAITING INDEPENDENT AUDIT 5`)"
)

old_cat9 = """- **Category 9 (`RLS_POLICY_COUNT`, Assertions 45–52):** Verifies exact policy counts per table directly in `pg_policy`:
  - `approval_outbox`: Exactly 2 policies (`rls_approval_outbox_queue_read` and `rls_approval_outbox_tenant_isolation`).
  - Remaining 7 tables: Exactly 1 policy each.
  - Any extra or rogue policy immediately causes `drift_detected = TRUE`."""

new_cat9 = """- **Category 9 (`RLS_POLICY_COUNT`, Assertions 45–52, AUDIT4-06):** Verifies exact total policy counts per table directly in `pg_policy` without filtering on `polpermissive = true`. This eliminates the restrictive policy blind spot:
  - `approval_outbox`: Exactly 2 policies (`rls_approval_outbox_queue_read` and `rls_approval_outbox_tenant_isolation`).
  - Remaining 7 tables: Exactly 1 policy each.
  - Any extra, missing, or rogue policy (permissive or restrictive) immediately causes `drift_detected = TRUE`."""

if old_cat9 not in text:
    raise ValueError("old_cat9 not found in PRIVILEGE_AND_RLS_MATRIX.md")

text = text.replace(old_cat9, new_cat9, 1)

old_cat15 = "- Category 15: Verifies complete `PUBLIC` execution privilege revocation across all 6 routines."
new_cat15 = "- Category 15 (`ROUTINE_REVOKE_PUBLIC`, Assertions 79–84, AUDIT4-01): Verifies complete `PUBLIC` execution privilege revocation across all 6 routines using PostgreSQL kernel ACL analysis (`p.proacl IS NULL OR EXISTS (SELECT 1 FROM pg_catalog.aclexplode(p.proacl) WHERE grantee = 0 AND privilege_type = 'EXECUTE')`), eliminating runtime pseudo-role lookup errors and properly catching default function privileges."

if old_cat15 not in text:
    raise ValueError("old_cat15 not found in PRIVILEGE_AND_RLS_MATRIX.md")

text = text.replace(old_cat15, new_cat15, 1)

with open(p_path, 'w', encoding='utf-8') as f:
    f.write(text)

print("Updated PRIVILEGE_AND_RLS_MATRIX.md successfully.")
