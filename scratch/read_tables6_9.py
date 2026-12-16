with open('agentops-platform/docs/AGENTOPS_AUTHORITATIVE_ENTERPRISE_MASTER_ARCHITECTURE.md', 'r', encoding='utf-8') as f:
    lines = f.readlines()

for i, l in enumerate(lines[557:615], 558):
    print(f"{i}: {l}", end="")
