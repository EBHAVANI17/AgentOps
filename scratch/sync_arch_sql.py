import os

docs_dir = r"c:\Users\Bhavani\Agent Op\agentops-platform\docs"
arch_path = os.path.join(docs_dir, "PHASE_2_5_V3_4_10_ARCHITECTURE.md")
contract_path = os.path.join(docs_dir, "PHASE_2_5_V3_4_10_CORRECTED_SQL_CONTRACT.md")

with open(contract_path, "r", encoding="utf-8") as f:
    contract_text = f.read()

with open(arch_path, "r", encoding="utf-8") as f:
    arch_text = f.read()

# Update designations
arch_text = arch_text.replace("Revision 1.3 Candidate", "Revision 1.4 Candidate")
arch_text = arch_text.replace("Revision 1.3", "Revision 1.4")
arch_text = arch_text.replace("64 Enumerated Verification Requirements", "73 Enumerated Verification Requirements")
arch_text = arch_text.replace("64 unique tests", "73 unique tests")
arch_text = arch_text.replace("64 Total Test Cases", "73 Total Test Cases")

# Extract SQL from contract
c_start = contract_text.find("```sql")
c_end = contract_text.rfind("```")
contract_sql = contract_text[c_start:c_end+3]

# Locate SQL block in ARCHITECTURE.md
idx = arch_text.find("### 2.2 Complete Executable Database Privilege Bootstrap")
sql_start = arch_text.find("```sql", idx)
h3_idx = arch_text.find("## 3. Authoritative Worker Assignment", sql_start)
sql_end = arch_text.rfind("```", sql_start, h3_idx)

assert sql_start != -1 and sql_end != -1 and h3_idx != -1, "Boundaries not found in ARCHITECTURE.md"

arch_text = arch_text[:sql_start] + contract_sql + "\n\n" + arch_text[h3_idx:]

with open(arch_path, "w", encoding="utf-8") as f:
    f.write(arch_text)

print("ARCHITECTURE.md SQL block replaced and updated successfully.")
