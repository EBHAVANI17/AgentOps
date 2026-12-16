import os, re

docs_dir = r'c:\Users\Bhavani\Agent Op\agentops-platform\docs'
contract_path = os.path.join(docs_dir, 'PHASE_2_5_V3_4_10_CORRECTED_SQL_CONTRACT.md')

with open(contract_path, 'r', encoding='utf-8') as f:
    sql_text = f.read()

# Audit A: Find all CREATE POLICY in the contract
policies = re.findall(r'CREATE POLICY\s+([^\s]+)\s+ON\s+([^\s]+)\s+([\s\S]*?);', sql_text)
print(f"Found {len(policies)} CREATE POLICY statements in contract:")
for name, tbl, body in policies:
    print(f"Table: {tbl}, Policy: {name}")
    print(f"  Body snippet: {repr(body[:120])}...")
    print("-" * 50)
