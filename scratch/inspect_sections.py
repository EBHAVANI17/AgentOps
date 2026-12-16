with open('agentops-platform/docs/AGENTOPS_AUTHORITATIVE_ENTERPRISE_MASTER_ARCHITECTURE.md', 'r', encoding='utf-8') as f:
    text = f.read()

lines = text.splitlines()
print(f"Total lines: {len(lines)}")
for i, l in enumerate(lines):
    if l.startswith("### 5.3") or l.startswith("### 5.6") or l.startswith("### 5.12") or l.startswith("## 6.") or l.startswith("## 9."):
        print(f"Line {i}: {l}")
