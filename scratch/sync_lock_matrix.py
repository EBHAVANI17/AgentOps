lock_path = r'c:\Users\Bhavani\Agent Op\agentops-platform\docs\PHASE_2_5_V3_4_10_LOCK_ORDER_AND_TRANSACTION_MATRIX.md'

with open(lock_path, 'r', encoding='utf-8') as f:
    text = f.read()

text = text.replace(
    "**Document Version:** 1.10 (Targeted Remediation 3 Candidate — Post-Independent Audit 3)",
    "**Document Version:** 1.10 (Targeted Remediation 4 Candidate — Post-Independent Audit 4)"
)

text = text.replace(
    "**Status:** REVISION 1.10 REMEDIATION CANDIDATE (`HOLD — REMEDIATION REQUIRED`)",
    "**Status:** REVISION 1.10 REMEDIATION CANDIDATE (`HOLD — AWAITING INDEPENDENT AUDIT 5`)"
)

text = text.replace(
    "**Track 1 Gate:** Remains strictly at **`HOLD — REMEDIATION REQUIRED`**.",
    "**Track 1 Gate:** Remains strictly at **`HOLD — AWAITING INDEPENDENT AUDIT 5`**."
)

with open(lock_path, 'w', encoding='utf-8') as f:
    f.write(text)

print("Updated LOCK_ORDER_AND_TRANSACTION_MATRIX.md successfully.")
