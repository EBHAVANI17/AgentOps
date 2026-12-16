with open('agentops-platform/docs/AGENTOPS_ENTERPRISE_IMPLEMENTATION_ROADMAP.md', 'r', encoding='utf-8') as f:
    text = f.read()

lines = text.splitlines()
print(f"Total lines: {len(lines)}")
for i, l in enumerate(lines[:50]):
    print(f"Line {i}: {l}")
