import re

req_path = r'c:\Users\Bhavani\Agent Op\agentops-platform\docs\PHASE_2_5_V3_4_10_VERIFICATION_REQUIREMENTS.md'
with open(req_path, 'r', encoding='utf-8') as f:
    text = f.read()

# Update version header
text = text.replace('**Document Version:** 1.2 (Targeted Architectural Remediation — Post Re-Audit)', '**Document Version:** 1.3 (Remediation Candidate — Post Re-Audit)')
text = text.replace('**Date:** November 18, 2026', '**Date:** November 19, 2026')

# Fix Vector 2 preimage hex prefix typo in TC-CRYPTO-12
old_v2 = '4147454e544f50532d41535349474e2d574f524b45522d56313a0000000e74656e616e742d70726f642d3031'
new_v2 = '4147454e544f50532d494e474553542d524553554c542d56313a0000000e74656e616e742d70726f642d3031'
if old_v2 in text:
    text = text.replace(old_v2, new_v2, 1)

# Update TC-CONCURRENCY-05 to 64-bit advisory lock
old_c5 = 'pg_advisory_xact_lock(hashtext('
new_c5 = "pg_advisory_xact_lock(('x' || substr(md5('agentops:approval_creation:' || "
text = text.replace(old_c5, new_c5)

# Update TC-LIFECYCLE-12 to mention full immutable fields
text = text.replace(
    'asserts that conflicting tool arguments or action IDs raise',
    'asserts that conflicting tool arguments, contract digest, binding digest, tool version, capability class, or action IDs raise'
)

# Update TC-PRIV-03, 04, 05 to emphasize strict fail-closed without owner fallback
text = text.replace(
    'RLS policy enforces tenant match for all roles',
    'RLS policy enforces strict fail-closed tenant match for all roles without owner fallback'
)

with open(req_path, 'w', encoding='utf-8') as f:
    f.write(text)

print('Verification Requirements updated successfully.')
