with open('agentops-platform/docs/AGENTOPS_VALIDATION_AND_EVIDENCE_REGISTER.md', 'r', encoding='utf-8') as f:
    lines = f.readlines()

for i, l in enumerate(lines[:35]):
    print(f"{i}: {repr(l)}")
