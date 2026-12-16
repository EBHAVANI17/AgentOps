with open('agentops-platform/docs/AGENTOPS_ARCHITECTURE_DECISION_REGISTER.md', 'r', encoding='utf-8') as f:
    lines = f.readlines()

for i, l in enumerate(lines[:25]):
    print(f"{i}: {repr(l)}")
