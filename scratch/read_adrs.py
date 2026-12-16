with open('agentops-platform/docs/AGENTOPS_AUTHORITATIVE_ENTERPRISE_MASTER_ARCHITECTURE.md', 'r', encoding='utf-8') as f:
    lines = f.readlines()

for i, l in enumerate(lines[834:978], 835):
    if l.startswith("### ADR-") or l.startswith("#### Status") or l.startswith("#### Decision"):
        print(f"{i}: {l}", end="")
