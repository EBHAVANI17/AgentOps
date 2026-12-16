with open('agentops-platform/docs/AGENTOPS_ARCHITECTURE_DECISION_REGISTER.md', 'r', encoding='utf-8') as f:
    text = f.read()

lines = text.splitlines()
print(f"Total lines: {len(lines)}")
for i, l in enumerate(lines):
    if l.startswith("### ADR-") or l.startswith("## ADR-"):
        print(f"Line {i}: {l}")
