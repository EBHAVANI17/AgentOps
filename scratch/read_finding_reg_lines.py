with open('agentops-platform/docs/AGENTOPS_CONSOLIDATED_ADVERSARIAL_FINDING_REGISTER.md', 'r', encoding='utf-8') as f:
    lines = f.readlines()

print("=== HEAD ===")
for i, l in enumerate(lines[:20]):
    print(f"{i}: {repr(l)}")

print("=== FINDINGS AUDIT3 ===")
for i, l in enumerate(lines[64:72], 65):
    print(f"{i}: {repr(l)}")
