import re

with open(r'c:/Users/Bhavani/Agent Op/agentops-platform/docs/PHASE_2_5_V3_4_10_VERIFICATION_REQUIREMENTS.md', 'r', encoding='utf-8') as f:
    text_vr = f.read()

with open(r'c:/Users/Bhavani/Agent Op/agentops-platform/docs/PHASE_2_5_V3_4_10_CRYPTOGRAPHIC_BINDING_SPECIFICATION.md', 'r', encoding='utf-8') as f:
    text_crypto = f.read()

tc_vr = re.findall(r'### (TC-[A-Z]+-\d+):?\s*(.*?)\n', text_vr)
print(f'Test cases in VERIFICATION_REQUIREMENTS.md: {len(tc_vr)}')
domains = {}
for tc_id, title in tc_vr:
    prefix = tc_id.split('-')[1]
    domains.setdefault(prefix, []).append((tc_id, title))

for d, tests in domains.items():
    print(f'  Domain {d}: {len(tests)} tests ({tests[0][0]} .. {tests[-1][0]})')

tc_crypto = re.findall(r'### (TC-[A-Z-]+-\d+):?\s*(.*?)\n', text_crypto)
print(f'\nTest cases in CRYPTOGRAPHIC_BINDING_SPECIFICATION.md: {len(tc_crypto)}')
for tc_id, title in tc_crypto:
    print(f'  {tc_id}: {title}')
