with open('agentops-platform/docs/AGENTOPS_CONSOLIDATED_ADVERSARIAL_FINDING_REGISTER.md', 'r', encoding='utf-8') as f:
    lines = f.readlines()

for i, l in enumerate(lines[59:75], 60):
    print(f"{i}: {l}", end="")
