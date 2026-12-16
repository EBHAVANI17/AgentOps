with open('agentops-platform/docs/AGENTOPS_ENTERPRISE_IMPLEMENTATION_ROADMAP.md', 'r', encoding='utf-8') as f:
    lines = f.readlines()

for i, l in enumerate(lines[40:110], 41):
    print(f"{i}: {l}", end="")
