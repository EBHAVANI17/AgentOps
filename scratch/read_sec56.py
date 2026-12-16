with open('agentops-platform/docs/AGENTOPS_AUTHORITATIVE_ENTERPRISE_MASTER_ARCHITECTURE.md', 'r', encoding='utf-8') as f:
    lines = f.readlines()

for i, l in enumerate(lines[339:416], 340):
    print(f"{i}: {l}", end="")
