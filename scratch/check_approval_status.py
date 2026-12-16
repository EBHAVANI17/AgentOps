import re

with open(r"c:\Users\Bhavani\Agent Op\agentops-platform\docs\PHASE_2_5_TRACK_1_SECURITY_AND_INTEGRITY_CONTRACT.md", "r", encoding="utf-8") as f:
    text = f.read()

matches = re.findall(r".{0,50}status\s*=\s*['\"]approved['\"].{0,50}", text, re.IGNORECASE)
for m in matches[:10]:
    print(m.strip())

with open(r"c:\Users\Bhavani\Agent Op\agentops-platform\docs\PHASE_2_5_V3_4_10_RESULT_LIFECYCLE_AND_IDEMPOTENCY.md", "r", encoding="utf-8") as f:
    text2 = f.read()

print("\n--- In RESULT_LIFECYCLE_AND_IDEMPOTENCY ---")
m2 = re.findall(r".{0,50}create_approval.{0,50}", text2, re.IGNORECASE)
for m in m2:
    print(m.strip())
