# update_remediation_matrix.py
import os
import hashlib

workspace_dir = r"c:\Users\Bhavani\Agent Op\agentops-platform"
docs_dir = os.path.join(workspace_dir, "docs")
matrix_path = os.path.join(docs_dir, "PHASE_3_1_FINDING_REMEDIATION_MATRIX_REV_1_2.md")

with open(matrix_path, "r", encoding="utf-8") as f:
    c = f.read()

# Update REV11 rows to AUTHOR REMEDIATION DOCUMENTED (INDEPENDENT REVIEW NOT EVIDENCED)
c = c.replace(
    "| **REMEDIATED (ACCEPTED)** |",
    "| **AUTHOR REMEDIATION DOCUMENTED (INDEPENDENT REVIEW NOT EVIDENCED)** |"
)

# Update Property 3
old_p3 = "Mandates **RFC 8785 (JCS)** canonicalization bound to 8 coordinates with duplicate key rejection."
new_p3 = "Mandates **RFC 8785 (JCS)** canonicalization bound to the 13-field data contract with duplicate key rejection, JWS compact envelope, and pre-dispatch invariance assertion."
c = c.replace(old_p3, new_p3)

# Update Section 5 verdict
old_v = """================================================================================
FINAL VERDICT: ALL 14 FINDINGS FULLY REMEDIATED OR FORMALLY DEFERRED
================================================================================
PHASE 3.1 REVISION 1.2 DOCUMENTATION COMPLETE — PENDING INDEPENDENT ADVERSARIAL ACCEPTANCE REVIEW
PHASE 3.2 IMPLEMENTATION REMAINS STRICTLY UNAUTHORIZED / BLOCKED
================================================================================"""

new_v = """================================================================================
FINAL VERDICT: 12 CLOSED AT DOCUMENTATION / APPLICATION-SPECIFICATION LEVEL;
               2 DEFERRED TO PHASE 4; 0 RUNTIME VERIFIED.
================================================================================
GATE 1 (DOCUMENTATION): COMPLETED | GATE 2 (TECHNICAL REVIEW): COMPLETED
GATE 3 (INDEPENDENT REVIEW): NOT EVIDENCED | GATE 4 (OPERATOR SIGN-OFF): PENDING
PHASE 3.2 IMPLEMENTATION REMAINS STRICTLY UNAUTHORIZED / BLOCKED
================================================================================"""
c = c.replace(old_v, new_v)

with open(matrix_path, "w", encoding="utf-8") as f:
    f.write(c)

print("Updated Remediation Matrix successfully!")
h = hashlib.sha256(open(matrix_path, "rb").read()).hexdigest()
print(f"New Hash Remediation Matrix: {h}")
