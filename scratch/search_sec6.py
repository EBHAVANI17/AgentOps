with open('agentops-platform/docs/AGENTOPS_AUTHORITATIVE_ENTERPRISE_MASTER_ARCHITECTURE.md', 'r', encoding='utf-8') as f:
    lines = f.readlines()

for i, l in enumerate(lines[450:835], 451):
    if "tasks" in l.lower() or "fencing" in l.lower():
        print(f"{i}: {l}", end="")
