with open('agentops-platform/docs/AGENTOPS_AUTHORITATIVE_ENTERPRISE_MASTER_ARCHITECTURE.md', 'r', encoding='utf-8') as f:
    text = f.read()

# Let's check dates in the document
lines = text.splitlines()
for i, l in enumerate(lines[:30]):
    if "date" in l.lower() or "sprint" in l.lower() or "calendar" in l.lower() or "november" in l.lower():
        print(f"Line {i}: {l}")
