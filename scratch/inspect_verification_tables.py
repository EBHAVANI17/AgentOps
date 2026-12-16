import os, re

req_path = r"c:\Users\Bhavani\Agent Op\agentops-platform\docs\PHASE_2_5_V3_4_10_VERIFICATION_REQUIREMENTS.md"
rep_path = r"c:\Users\Bhavani\Agent Op\agentops-platform\docs\PHASE_2_5_V3_4_10_VERIFICATION_REPORT.md"
crypto_path = r"c:\Users\Bhavani\Agent Op\agentops-platform\docs\PHASE_2_5_V3_4_10_CRYPTOGRAPHIC_BINDING_SPECIFICATION.md"

with open(req_path, "r", encoding="utf-8") as f:
    req_text = f.read()

with open(crypto_path, "r", encoding="utf-8") as f:
    crypto_text = f.read()

# Let's inspect the tables in VERIFICATION_REQUIREMENTS.md
tables = re.findall(r"\| (TC-[A-Z0-9\-]+) \| (.*?)\n", req_text)
print(f"Tests defined in table in VERIFICATION_REQUIREMENTS.md: {len(tables)}")
for t in tables[:10]:
    print(" ", t[0], "-->", t[1][:60])

crypto_tables = re.findall(r"\| (TC-CRYPTO-KEY-\d+) \| (.*?)\n", crypto_text)
print(f"\nTests defined in CRYPTOGRAPHIC_BINDING_SPECIFICATION.md: {len(crypto_tables)}")
for t in crypto_tables:
    print(" ", t[0], "-->", t[1][:60])
