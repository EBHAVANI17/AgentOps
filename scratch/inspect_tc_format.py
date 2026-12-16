import re

req_path = r"c:\Users\Bhavani\Agent Op\agentops-platform\docs\PHASE_2_5_V3_4_10_VERIFICATION_REQUIREMENTS.md"
with open(req_path, "r", encoding="utf-8") as f:
    text = f.read()

lines = [l for l in text.splitlines() if "TC-" in l]
print(f"Lines with TC- in VERIFICATION_REQUIREMENTS.md: {len(lines)}")
for l in lines[:15]:
    print(" ", repr(l))
