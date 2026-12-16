import re

report_path = r'c:\Users\Bhavani\Agent Op\agentops-platform\docs\PHASE_2_5_V3_4_10_VERIFICATION_REPORT.md'
with open(report_path, 'r', encoding='utf-8') as f:
    text = f.read()

# 1. Update version header
text = text.replace('**Document Version:** 1.2 (Targeted Architectural Remediation — Post Re-Audit)', '**Document Version:** 1.3 (Remediation Candidate — Post Re-Audit)')
text = text.replace('**Date:** November 18, 2026', '**Date:** November 19, 2026')
text = text.replace('HOLD — SPECIFICATION DEFECTS REMAIN', 'HOLD — AWAITING INDEPENDENT RE-AUDIT')

# 2. Reconcile Section 1.1 Item 2 (Arithmetic)
old_sec1_1 = """2. **Reconciliation of Test Inventory (64 Enumerated Verification Requirements):**
   - **14 Statically Reviewed:**
     - 5 Cryptographic Preimage & Algorithm Recomputations verified in Python (`TC-CRYPTO-02`, `TC-CRYPTO-04`, `TC-CRYPTO-11`, `TC-CRYPTO-12`, `TC-CRYPTO-13`, `TC-CRYPTO-14`)
     - 4 Relational & Role Attribute Specifications statically reviewed (`TC-PRIV-01`, `TC-PRIV-07`, `TC-PRIV-09`, `TC-PRIV-10`)
     - 5 Governance, Schema & Baseline assertions verified (`TC-INFRA-04`, `TC-INFRA-05`, `TC-INFRA-06`, `TC-INFRA-07`, `TC-INFRA-08`)
   - **45 Blocked by PostgreSQL Harness:**
     - Requires disposable PostgreSQL 14+ test harness (`TC-CRYPTO-01`, `TC-CRYPTO-03`, `TC-CRYPTO-05`, `TC-CRYPTO-06`, `TC-CRYPTO-07`, `TC-LIFECYCLE-01`..`12`, `TC-CONCURRENCY-01`..`09`, `TC-STATE-01`..`08`, `TC-PRIV-02`..`06`, `TC-PRIV-08`, `TC-PRIV-11`, `TC-PRIV-12`, `TC-INFRA-01`)
   - **5 Blocked by Environment / Cluster Infrastructure:**
     - Requires live Kubernetes cluster, SPIRE/Envoy mTLS pod environment, and Redis/Valkey cluster (`TC-CRYPTO-08`, `TC-CRYPTO-09`, `TC-CRYPTO-10`, `TC-INFRA-02`, `TC-INFRA-03`, `TC-INFRA-09`)"""

new_sec1_1 = """2. **Authoritative Reconciliation of Test Inventory (64 Enumerated Verification Requirements):**
   - **15 Statically Reviewed (0 Live Infrastructure Required):**
     - 6 Cryptographic Preimage & Algorithm Recomputations verified in Python (`TC-CRYPTO-02`, `TC-CRYPTO-04`, `TC-CRYPTO-11`, `TC-CRYPTO-12`, `TC-CRYPTO-13`, `TC-CRYPTO-14`)
     - 4 Relational, Schema & Role Attribute Specifications statically reviewed (`TC-PRIV-01`, `TC-PRIV-07`, `TC-PRIV-09`, `TC-PRIV-10`)
     - 5 Governance, Baseline & Immutability assertions verified (`TC-INFRA-04`, `TC-INFRA-05`, `TC-INFRA-06`, `TC-INFRA-07`, `TC-INFRA-08`)
   - **46 Blocked by Test Harnesses (Not Authorized):**
     - **43 Blocked by Standalone Disposable PostgreSQL Harness:** (`TC-CRYPTO-01`, `TC-CRYPTO-03`, `TC-CRYPTO-05`, `TC-CRYPTO-06`, `TC-CRYPTO-07`, `TC-LIFECYCLE-01`..`12`, `TC-CONCURRENCY-01`..`09`, `TC-STATE-01`..`08`, `TC-PRIV-02`..`06`, `TC-PRIV-08`, `TC-PRIV-11`, `TC-PRIV-12`, `TC-INFRA-01`)
     - **2 Blocked by Standalone Redis/Valkey Replay Ledger Harness:** (`TC-CRYPTO-08`, `TC-CRYPTO-10`)
     - **1 Blocked by Combined Redis/Valkey + PostgreSQL Harness:** (`TC-CRYPTO-09`)
   - **3 Blocked by Live External Environment Infrastructure:**
     - Requires external Kubernetes cluster with DAC socket permissions (`TC-INFRA-02`)
     - Requires live SPIRE Agent / Envoy mTLS control plane (`TC-INFRA-03`)
     - Requires Redis/Valkey cluster TTL namespace monitoring (`TC-INFRA-09`)
   - **Total Enumerated Verification Cases:** Exactly **64** (15 Statically Reviewed + 43 PG Harness + 2 Redis Harness + 1 Combined Harness + 3 Live Environment)."""

assert old_sec1_1 in text, 'old_sec1_1 not found'
text = text.replace(old_sec1_1, new_sec1_1, 1)

# 3. Fix Vector 2 preimage hex prefix typo in TC-CRYPTO-12
old_v2 = '4147454e544f50532d41535349474e2d574f524b45522d56313a0000000e74656e616e742d70726f642d3031'
new_v2 = '4147454e544f50532d41535349474e2d574f524b45522d56313a0000000e74656e616e742d70726f642d3031'
# In TC-CRYPTO-12:
old_c12 = '`4147454e544f50532d41535349474e2d574f524b45522d56313a'
new_c12 = '`4147454e544f50532d494e474553542d524553554c542d56313a'
if old_c12 in text:
    text = text.replace(old_c12, new_c12)

# 4. Update TC-CONCURRENCY-05 to 64-bit advisory lock
old_c5 = 'pg_advisory_xact_lock(hashtext('
new_c5 = "pg_advisory_xact_lock(('x' || substr(md5('agentops:approval_creation:' || "
text = text.replace(old_c5, new_c5)

with open(report_path, 'w', encoding='utf-8') as f:
    f.write(text)

print('Verification Report updated successfully.')
