import re

p = r"c:\Users\Bhavani\Agent Op\agentops-platform\docs\PHASE_2_5_V3_4_10_CORRECTED_SQL_CONTRACT.md"
with open(p, "r", encoding="utf-8") as f:
    text = f.read()

print("record_approval_attestation in contract:", "record_approval_attestation" in text)
m = re.findall(r"record_approval_attestation", text)
print(f"Occurrences of record_approval_attestation: {len(m)}")
for line in text.splitlines():
    if "record_approval_attestation" in line:
        print("  ", line[:100])
