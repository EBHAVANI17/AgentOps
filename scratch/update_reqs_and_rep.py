import os, re

docs_dir = r"c:\Users\Bhavani\Agent Op\agentops-platform\docs"

# 1. Update VERIFICATION_REQUIREMENTS.md
req_path = os.path.join(docs_dir, "PHASE_2_5_V3_4_10_VERIFICATION_REQUIREMENTS.md")
with open(req_path, "r", encoding="utf-8") as f:
    req_text = f.read()

req_text = req_text.replace("Revision 1.3 Candidate", "Revision 1.4 Candidate")
req_text = req_text.replace("Revision 1.3", "Revision 1.4")
req_text = req_text.replace("64 Enumerated Test Cases", "73 Enumerated Test Cases")
req_text = req_text.replace("64 Enumerated Verification Requirements", "73 Enumerated Verification Requirements")
req_text = req_text.replace("64 unique tests", "73 unique tests")
req_text = req_text.replace("64 Total Test Cases", "73 Total Test Cases")

# Update summary table in VERIFICATION_REQUIREMENTS.md
old_req_table = """| Domain / Category | Test Count | Test Identifiers | Verification Scope |
| :--- | :---: | :--- | :--- |
| **Domain A: Cryptographic Integrity** | 14 | TC-CRYPTO-01 to TC-CRYPTO-14 | 5 Statically Reviewed, 7 Blocked by Harness, 2 Blocked by Redis |
| **Domain B: Result Lifecycle** | 12 | TC-LIFECYCLE-01 to TC-LIFECYCLE-12 | 12 Blocked by Harness |
| **Domain C: Concurrency & Leases** | 9 | TC-CONCURRENCY-01 to TC-CONCURRENCY-09 | 9 Blocked by Harness |
| **Domain D: State & Reconciliation** | 8 | TC-STATE-01 to TC-STATE-08 | 8 Blocked by Harness |
| **Domain E: Privileges & RLS** | 12 | TC-PRIV-01 to TC-PRIV-12 | 4 Statically Reviewed, 8 Blocked by Harness |
| **Domain F: Infrastructure & Audit** | 9 | TC-INFRA-01 to TC-INFRA-09 | 5 Statically Reviewed, 1 Blocked by Harness, 3 Blocked by Environment |
| **Total Test Cases** | **64** | **Exhaustive Mapping (43 Findings + 14 Audit + 8 Re-Audit)** | **14 Statically Reviewed, 47 Blocked by Harness, 3 Blocked by Env** |"""

new_req_table = """| Domain / Category | Test Count | Test Identifiers | Primary Execution Classification |
| :--- | :---: | :--- | :--- |
| **Domain A: Cryptographic Integrity** | 14 | TC-CRYPTO-01 to TC-CRYPTO-14 | 5 Statically Reviewed, 7 PG Harness, 2 Redis Harness |
| **Cryptographic Key Handling** | 9 | TC-CRYPTO-KEY-01 to TC-CRYPTO-KEY-09 | 9 Blocked by Disposable PostgreSQL Harness |
| **Domain B: Result Lifecycle** | 12 | TC-LIFECYCLE-01 to TC-LIFECYCLE-12 | 12 Blocked by Disposable PostgreSQL Harness |
| **Domain C: Concurrency & Leases** | 9 | TC-CONCURRENCY-01 to TC-CONCURRENCY-09 | 9 Blocked by Disposable PostgreSQL Harness |
| **Domain D: State & Reconciliation** | 8 | TC-STATE-01 to TC-STATE-08 | 8 Blocked by Disposable PostgreSQL Harness |
| **Domain E: Privileges & RLS** | 12 | TC-PRIV-01 to TC-PRIV-12 | 4 Statically Reviewed, 8 PG Harness |
| **Domain F: Infrastructure & Audit** | 9 | TC-INFRA-01 to TC-INFRA-09 | 5 Statically Reviewed, 1 PG Harness, 3 Live Environment |
| **Total Test Cases** | **73** | **73 Unique Enumerated Test Cases** | **14 Statically Reviewed, 54 PG Harness, 2 Redis Harness, 3 Live Env** |"""

req_text = req_text.replace(old_req_table, new_req_table)

with open(req_path, "w", encoding="utf-8") as f:
    f.write(req_text)
print("VERIFICATION_REQUIREMENTS.md updated.")

# 2. Update VERIFICATION_REPORT.md
rep_path = os.path.join(docs_dir, "PHASE_2_5_V3_4_10_VERIFICATION_REPORT.md")
with open(rep_path, "r", encoding="utf-8") as f:
    rep_text = f.read()

rep_text = rep_text.replace("Revision 1.3 Candidate", "Revision 1.4 Candidate")
rep_text = rep_text.replace("Revision 1.3", "Revision 1.4")
rep_text = rep_text.replace("64 Enumerated Verification Requirements", "73 Enumerated Verification Requirements")
rep_text = rep_text.replace("64 Enumerated Test Cases", "73 Enumerated Test Cases")
rep_text = rep_text.replace("64 unique tests", "73 unique tests")
rep_text = rep_text.replace("64 Total Test Cases", "73 Total Test Cases")

old_rep_table = """| Domain                                                      | Count | Verification Focus           | Test Status                                                                 |
| :---------------------------------------------------------- | :---: | :--------------------------- | :-------------------------------------------------------------------------- |
| **Domain A: Cryptographic Integrity**                       |  14   | Attestation HMAC, Nonces     | 5 REVIEWED, 7 HARNESS_BLOCKED, 2 REDIS_BLOCKED                               |
| **Domain B: Result Ingestion & Lifecycle**                  |  12   | Duplicate ingestion, states  | 12 HARNESS_BLOCKED                                                          |
| **Domain C: Fencing, Leases & Concurrency**                 |   9   | Concurrency, worker fences   | 9 HARNESS_BLOCKED                                                           |
| **Domain D: State Transitions & Reconciliation**            |   8   | Class C, outbox reconciliation | 8 HARNESS_BLOCKED                                                           |
| **Domain E: Privilege Revocation & Tenant RLS Enforcement** |  12   | Fail-closed RLS, no owner fallback | 4 REVIEWED, 8 HARNESS_BLOCKED                                               |
| **Domain F: Infrastructure, Audit Ledger & Schema Drift**   |   9   | Audit ledger, drift detection | 5 REVIEWED, 1 HARNESS_BLOCKED, 3 ENV_BLOCKED                                |
| **TOTAL**                                                   | **64** | **Exhaustive Test Suite**    | **14 REVIEWED, 47 HARNESS_BLOCKED, 3 ENV_BLOCKED**                          |"""

new_rep_table = """| Domain                                                      | Count | Verification Focus           | Primary Test Status                                                         |
| :---------------------------------------------------------- | :---: | :--------------------------- | :-------------------------------------------------------------------------- |
| **Domain A: Cryptographic Integrity**                       |  14   | Attestation HMAC, Nonces     | 5 STATICALLY REVIEWED, 7 PG HARNESS BLOCKED, 2 REDIS BLOCKED                |
| **Cryptographic Key Handling**                             |   9   | 64-hex format, 32-byte decode | 9 PG HARNESS BLOCKED                                                        |
| **Domain B: Result Ingestion & Lifecycle**                  |  12   | Duplicate ingestion, states  | 12 PG HARNESS BLOCKED                                                       |
| **Domain C: Fencing, Leases & Concurrency**                 |   9   | Concurrency, worker fences   | 9 PG HARNESS BLOCKED                                                        |
| **Domain D: State Transitions & Reconciliation**            |   8   | Class C, outbox reconciliation | 8 PG HARNESS BLOCKED                                                        |
| **Domain E: Privilege Revocation & Tenant RLS Enforcement** |  12   | Fail-closed RLS, no owner fallback | 4 STATICALLY REVIEWED, 8 PG HARNESS BLOCKED                                 |
| **Domain F: Infrastructure, Audit Ledger & Schema Drift**   |   9   | Audit ledger, drift detection | 5 STATICALLY REVIEWED, 1 PG HARNESS BLOCKED, 3 LIVE ENV BLOCKED             |
| **TOTAL**                                                   | **73** | **73 Unique Enumerated Tests** | **14 STATICALLY REVIEWED, 54 PG HARNESS BLOCKED, 2 REDIS BLOCKED, 3 LIVE ENV BLOCKED** |"""

rep_text = rep_text.replace(old_rep_table, new_rep_table)

with open(rep_path, "w", encoding="utf-8") as f:
    f.write(rep_text)
print("VERIFICATION_REPORT.md updated.")
