# debug_check5.py
import re

text = open("agentops-platform/docs/PHASE_2_5_V3_4_10_REVISION_1_10_SCHEMA_VERIFIER_CONTRACT.md", "r", encoding="utf-8").read()

# Let's inspect Section 2 vs Section 3
lines = text.splitlines()
sec2_lines = []
sec3_lines = []
mode = 0
for line in lines:
    if "## 2." in line:
        mode = 2
    elif "## 3." in line:
        mode = 3
    elif "## 4." in line:
        mode = 4
    if mode == 2:
        sec2_lines.append(line)
    elif mode == 3:
        sec3_lines.append(line)

sec2_text = "\n".join(sec2_lines)
sec3_text = "\n".join(sec3_lines)

m_sec2 = re.findall(r"\|\s*(\d+)\s*\|\s*`([A-Z_]+)`", sec2_text)
m_sec3 = re.findall(r"\|\s*(\d+)\s*\|\s*`([A-Z_]+)`", sec3_text)

print(f"Sec 2 matches: {len(m_sec2)}")
print(f"Sec 3 matches: {len(m_sec3)}")

for idx, (num, cat) in enumerate(m_sec3):
    if idx < 5 or idx > 94:
        print(f"Sec3 [{idx+1}]: {num} -> {cat}")
