import os, re

contract_path = r'c:\Users\Bhavani\Agent Op\agentops-platform\docs\PHASE_2_5_V3_4_10_CORRECTED_SQL_CONTRACT.md'
with open(contract_path, 'r', encoding='utf-8') as f:
    text = f.read()

# Extract verify_schema_drift function body
m = re.search(r'CREATE OR REPLACE FUNCTION public\.verify_schema_drift\(\)[\s\S]*?LANGUAGE plpgsql[\s\S]*?AS \$\$([\s\S]*?)\$\$;', text)
if not m:
    print("verify_schema_drift not found!")
    exit(1)

body = m.group(1)
print(f"Extracted verify_schema_drift body ({len(body)} chars)")

# Find assertions_suite CTE
cte_m = re.search(r'WITH assertions_suite AS \(([\s\S]*?)\)\s*SELECT aid, atype, aobj, adrift, arem', body)
if not cte_m:
    print("assertions_suite CTE not found!")
    exit(1)

cte_body = cte_m.group(1)

# Split by UNION ALL
branches = re.split(r'\bUNION\s+ALL\b', cte_body, flags=re.IGNORECASE)
print(f"Total UNION ALL branches: {len(branches)}")

branch_details = []
for idx, b in enumerate(branches, 1):
    b_strip = b.strip()
    aid_m = re.search(r'SELECT\s+(\d+)\s+AS aid', b_strip, re.IGNORECASE)
    atype_m = re.search(r'AS aid,\s*(\'[^\']+\'::TEXT|\'[^\']+\')\s+AS atype', b_strip, re.IGNORECASE)
    aobj_m = re.search(r'AS atype,\s*(\'[^\']+\'::TEXT|\'[^\']+\')\s+AS aobj', b_strip, re.IGNORECASE)
    adrift_m = re.search(r'AS adrift', b_strip, re.IGNORECASE)
    arem_m = re.search(r'AS arem', b_strip, re.IGNORECASE)

    aid = int(aid_m.group(1)) if aid_m else None
    atype = atype_m.group(1) if atype_m else None
    aobj = aobj_m.group(1) if aobj_m else None
    has_adrift = bool(adrift_m)
    has_arem = bool(arem_m)

    branch_details.append((idx, aid, atype, aobj, has_adrift, has_arem))

# Check contiguous IDs
aids = [b[1] for b in branch_details]
print(f"Found {len(aids)} assertion IDs. Contiguous 1..81? {aids == list(range(1, 82))}")

# Check that every branch has all 5 required columns
missing_cols = [b for b in branch_details if not (b[1] and b[2] and b[3] and b[4] and b[5])]
if missing_cols:
    print(f"ERROR: Branches with missing columns: {missing_cols}")
else:
    print("All 81 branches have all 5 columns: aid, atype, aobj, adrift, arem!")
