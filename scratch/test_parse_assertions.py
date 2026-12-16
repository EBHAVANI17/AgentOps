import re

contract_path = r"c:\Users\Bhavani\Agent Op\agentops-platform\docs\PHASE_2_5_V3_4_10_CORRECTED_SQL_CONTRACT.md"
with open(contract_path, "r", encoding="utf-8") as f:
    sql = f.read()

# Let's extract the individual assertions from Section 14
p_start = sql.find("WITH assertions_suite AS (")
assert p_start != -1
marker = ")\n    SELECT aid, atype, aobj, adrift, arem"
p_suite_end = sql.find(marker, p_start)
if p_suite_end == -1:
    marker = ")\r\n    SELECT aid, atype, aobj, adrift, arem"
    p_suite_end = sql.find(marker, p_start)

assert p_suite_end != -1

suite_body = sql[p_start + len("WITH assertions_suite AS ("):p_suite_end].strip()

# Split by UNION ALL
parts = re.split(r'\s+UNION\s+ALL\s+', suite_body)
print(f"Total parts found: {len(parts)}")

# Parse each part
parsed_assertions = []
for p in parts:
    m = re.search(r'SELECT\s+(\d+)\s+AS\s+aid,\s+\'([^\']+)\'::TEXT\s+AS\s+atype,\s+\'([^\']+)\'::TEXT\s+AS\s+aobj,', p)
    if m:
        aid = int(m.group(1))
        atype = m.group(2)
        aobj = m.group(3)
        parsed_assertions.append((aid, atype, aobj, p))
    else:
        print("Failed to parse part:", p[:100])

print(f"Successfully parsed {len(parsed_assertions)} assertions.")
