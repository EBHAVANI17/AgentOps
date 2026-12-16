import os

# Update Finding Register
reg_path = r"agentops-platform\docs\AGENTOPS_CONSOLIDATED_ADVERSARIAL_FINDING_REGISTER.md"
with open(reg_path, "r", encoding="utf-8") as f:
    text = f.read()

text = text.replace(
    "**Sprint Calendar:** Day 5.3 Residual Finding Closure & Freeze Readiness (24 November 2026)",
    "**Sprint Calendar:** Day 6 Formal Architecture Acceptance & Freeze Sign-Off (24 November 2026)"
)

old_gov = """================================================================================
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

new_gov = """================================================================================
CONSOLIDATED ADVERSARIAL FINDING REGISTER STATUS (DAY 6 FORMAL FREEZE):
================================================================================
TOTAL FINDINGS TRACKED: 33
CLOSED (SPECIFICATION & EVIDENCE DEMONSTRATED): 33 (100.0%)
CONDITIONALLY CLOSED (RUNTIME VALIDATION PENDING): 33 (100.0%)
OPEN FINDINGS: 0 (0.0%)
================================================================================
ALL 33 CUMULATIVE ADVERSARIAL FINDINGS RECONCILED IN AUTHORITATIVE SUITE
FORMALLY CLEARED FOR OPERATOR ARCHITECTURE ACCEPTANCE FREEZE SIGN-OFF
PHASE 4.2+ IMPLEMENTATION: STRICTLY NOT AUTHORIZED / GATED
STAGE 5 POSTGRESQL HARNESS: STANDING HOLD
================================================================================"""

if old_gov in text:
    text = text.replace(old_gov, new_gov)
    print("Finding Register: Updated governance closeout")

with open(reg_path, "w", encoding="utf-8") as f:
    f.write(text)

# Update Evidence Register
ev_path = r"agentops-platform\docs\AGENTOPS_VALIDATION_AND_EVIDENCE_REGISTER.md"
with open(ev_path, "r", encoding="utf-8") as f:
    ev_text = f.read()

ev_text = ev_text.replace(
    "## Comprehensive Truth Register & Evidence Traceability — Day 5.3 Residual Finding Closure & Freeze Readiness",
    "## Comprehensive Truth Register & Evidence Traceability — Day 6 Formal Architecture Acceptance & Freeze Sign-Off"
)
ev_text = ev_text.replace(
    "**Sprint Calendar:** Day 5.3 Residual Finding Closure & Freeze Readiness (24 November 2026)",
    "**Sprint Calendar:** Day 6 Formal Architecture Acceptance & Freeze Sign-Off (24 November 2026)"
)

old_ev_manifest = """4. FORMAL REVIEW & AUDIT DELIVERABLES (6 DELIVERABLES):
   docs/AGENTOPS_DAY_3_ARCHITECTURE_ACCEPTANCE_REPORT.md
   docs/AGENTOPS_DAY_4_IMPLEMENTATION_ROADMAP_FINALIZATION_REPORT.md
   docs/AGENTOPS_DAY_5_CROSS_DOCUMENT_CONSISTENCY_AUDIT_REPORT.md
   docs/AGENTOPS_DAY_5_1_TARGETED_REMEDIATION_AND_STATIC_VERIFICATION_REPORT.md
   docs/AGENTOPS_DAY_5_2_INDEPENDENT_REMEDIATION_VERIFICATION_REPORT.md
   docs/AGENTOPS_DAY_5_3_RESIDUAL_FINDING_CLOSURE_AND_FREEZE_READINESS_REPORT.md
================================================================================
TOTAL MANIFEST: 43 TRACKED FILES. ALL 31 HISTORICAL FILES MATCH BIT-FOR-BIT.
================================================================================"""

new_ev_manifest = """4. FORMAL REVIEW & AUDIT DELIVERABLES (7 DELIVERABLES):
   docs/AGENTOPS_DAY_3_ARCHITECTURE_ACCEPTANCE_REPORT.md
   docs/AGENTOPS_DAY_4_IMPLEMENTATION_ROADMAP_FINALIZATION_REPORT.md
   docs/AGENTOPS_DAY_5_CROSS_DOCUMENT_CONSISTENCY_AUDIT_REPORT.md
   docs/AGENTOPS_DAY_5_1_TARGETED_REMEDIATION_AND_STATIC_VERIFICATION_REPORT.md
   docs/AGENTOPS_DAY_5_2_INDEPENDENT_REMEDIATION_VERIFICATION_REPORT.md
   docs/AGENTOPS_DAY_5_3_RESIDUAL_FINDING_CLOSURE_AND_FREEZE_READINESS_REPORT.md
   docs/AGENTOPS_DAY_6_FORMAL_ARCHITECTURE_ACCEPTANCE_AND_FREEZE_REPORT.md
================================================================================
TOTAL MANIFEST: 44 TRACKED FILES. ALL 31 HISTORICAL FILES MATCH BIT-FOR-BIT.
================================================================================"""

if old_ev_manifest in ev_text:
    ev_text = ev_text.replace(old_ev_manifest, new_ev_manifest)
    print("Evidence Register: Updated manifest to 44 files")

with open(ev_path, "w", encoding="utf-8") as f:
    f.write(ev_text)

print("Finished updating Finding Register and Validation Register.")
