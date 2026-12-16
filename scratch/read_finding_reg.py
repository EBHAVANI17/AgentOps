with open('agentops-platform/docs/AGENTOPS_CONSOLIDATED_ADVERSARIAL_FINDING_REGISTER.md', 'r', encoding='utf-8') as f:
    text = f.read()

lines = text.splitlines()
print(f"Total lines: {len(lines)}")
for i, l in enumerate(lines):
    if "AUDIT3-" in l or "Summary" in l:
        print(f"Line {i}: {l}")
