import os, hashlib

path = r'c:/Users/Bhavani/Agent Op/agentops-platform/docs/PHASE_2_5_V3_4_10_RESULT_LIFECYCLE_AND_IDEMPOTENCY.md'
with open(path, 'r', encoding='utf-8') as f:
    text = f.read()

# Update header
text = text.replace(
    "**Document Version:** 1.5 (Remediation Candidate — Pending Independent Re-Audit)",
    "**Document Version:** 1.6 (Remediation Candidate — Pending Independent Static Re-Audit)"
)
text = text.replace(
    "**Status:** READY FOR INDEPENDENT RE-AUDIT (`HOLD — AWAITING INDEPENDENT RE-AUDIT`)",
    "**Status:** REVISION 1.6 REMEDIATION CANDIDATE (`HOLD — PENDING INDEPENDENT RE-AUDIT`)"
)

# Update exception classification section
old_err_sec = """   If any field differs: raises `23505 CONFLICTING_APPROVAL_REQUEST`.
   If all fields match: returns `(approval_id, outbox_id, tenant_id, 'DUPLICATE_APPROVAL_IGNORED')` without modifying state."""

new_err_sec = """   If all fields match: returns `(approval_id, outbox_id, tenant_id, 'DUPLICATE_APPROVAL_IGNORED')` without modifying state.
   If any immutable field differs: raises `23505 CONFLICTING_APPROVAL_REQUEST`.
   If approval exists but outbox record is missing (`outbox_id IS NULL` via `LEFT JOIN`): raises `55000 APPROVAL_RELATION_CORRUPTED`.
   If `NOT FOUND` after collision (concurrent transaction rolled back): raises `40001 CONCURRENT_EXECUTION_CONFLICT`."""

text = text.replace(old_err_sec, new_err_sec)

# Save to docs and artifacts
with open(path, 'w', encoding='utf-8') as f:
    f.write(text)

art_path = r'C:/Users/Bhavani/.gemini/antigravity/brain/a588a906-e458-44c9-b061-4b438a878e4e/PHASE_2_5_V3_4_10_RESULT_LIFECYCLE_AND_IDEMPOTENCY.md'
with open(art_path, 'w', encoding='utf-8') as f:
    f.write(text)

h = hashlib.sha256(text.encode('utf-8')).hexdigest()
print("Updated Result Lifecycle SHA-256:", h)
