import re

p = r"c:\Users\Bhavani\Agent Op\agentops-platform\docs\PHASE_2_5_V3_4_10_VERIFICATION_REQUIREMENTS.md"
with open(p, "r", encoding="utf-8") as f:
    text = f.read()

# Let's find all headers starting with ###
headers = [l.strip() for l in text.splitlines() if l.strip().startswith("### ")]
for h in headers:
    print(h)

# Let's search for summary tables at the end of VERIFICATION_REQUIREMENTS.md
tables = [l for l in text.splitlines() if "|" in l and ("Domain" in l or "Total" in l or "Static" in l or "Harness" in l)]
for l in tables:
    print(l)
