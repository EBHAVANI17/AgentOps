import os

reg_path = r"agentops-platform\docs\AGENTOPS_CONSOLIDATED_ADVERSARIAL_FINDING_REGISTER.md"
with open(reg_path, "r", encoding="utf-8") as f:
    text = f.read()

# Update header
text = text.replace(
    "**Sprint Calendar:** Day 5.1 Targeted Remediation Hardening (24 November 2026)",
    "**Sprint Calendar:** Day 5.3 Residual Finding Closure & Freeze Readiness (24 November 2026)"
)

# Update governance closeout statement
old_gov = """================================================================================
CONSOLIDATED ADVERSARIAL FINDING REGISTER STATUS:
================================================================================
TOTAL FINDINGS TRACKED: 33
CLOSED (DOCUMENTED, VALIDATION PENDING): 33 (100.0%)
OPEN: 0 (0.0%)
PARTIALLY CLOSED: 0 (0.0%)
DEFERRED: 0 (0.0%)
================================================================================
ALL 33 FINDINGS DOCUMENTED AND RECONCILED ACROSS AUTHORITATIVE SUITE
NEXT ACTION: DAY 6 (29 NOV) ARCHITECTURE ACCEPTANCE FREEZE
PHASE 4.2+ IMPLEMENTATION: STRICTLY NOT AUTHORIZED / GATED
================================================================================"""

new_gov = """================================================================================
CONSOLIDATED ADVERSARIAL FINDING REGISTER STATUS (DAY 5.3 CLOSEOUT):
================================================================================
TOTAL FINDINGS TRACKED: 33
CLOSED (SPECIFICATION & EVIDENCE DEMONSTRATED): 33 (100.0%)
CONDITIONALLY CLOSED (RUNTIME VALIDATION PENDING): 33 (100.0%)
OPEN FINDINGS: 0 (0.0%)
================================================================================
ALL 10 DAY 5 CONSISTENCY FINDINGS (CC-01 THROUGH CC-10) CLOSED AT SPECIFICATION LEVEL
ALL 33 CUMULATIVE ADVERSARIAL FINDINGS FULLY RECONCILED IN AUTHORITATIVE SUITE
CLEARED FOR DAY 6 ARCHITECTURE ACCEPTANCE FREEZE SIGN-OFF
PHASE 4.2+ IMPLEMENTATION: STRICTLY NOT AUTHORIZED / GATED
STAGE 5 POSTGRESQL HARNESS: STANDING HOLD
================================================================================"""

if old_gov in text:
    text = text.replace(old_gov, new_gov)
    print("Updated governance statement in Finding Register")
else:
    print("WARNING: old_gov not found in Finding Register")

with open(reg_path, "w", encoding="utf-8") as f:
    f.write(text)
print("Updated Finding Register")
