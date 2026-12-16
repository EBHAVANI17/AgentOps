import hashlib
import re

p1 = r'c:\Users\Bhavani\Agent Op\agentops-platform\docs\PHASE_2_5_V3_4_10_CORRECTED_SQL_CONTRACT.md'
p2 = r'c:\Users\Bhavani\Agent Op\agentops-platform\docs\PHASE_2_5_V3_4_10_REVISION_1_10_CORRECTED_SQL_CONTRACT.md'

with open(p1, 'rb') as f:
    b1 = f.read()
with open(p2, 'rb') as f:
    b2 = f.read()

h1 = hashlib.sha256(b1).hexdigest()
h2 = hashlib.sha256(b2).hexdigest()

print(f"File 1: size={len(b1)}, sha256={h1}")
print(f"File 2: size={len(b2)}, sha256={h2}")
print(f"Parity Match: {h1 == h2}")

text = b1.decode('utf-8')
s14_start = text.find('CREATE OR REPLACE FUNCTION public.verify_schema_drift()')
s14_end = text.find('ALTER FUNCTION public.verify_schema_drift() OWNER TO agentops_db_owner;', s14_start)
func_body = text[s14_start:s14_end]

pattern = re.compile(r"SELECT\s+(\d+)\s+AS\s+aid,\s*'([^']*)'::TEXT\s+AS\s+atype,\s*'([^']*)'::TEXT\s+AS\s+aobj")
matches = pattern.findall(func_body)
print(f"Parsed assertions in Section 14: {len(matches)}")

ids = [int(m[0]) for m in matches]
expected_ids = list(range(1, 91))
print(f"IDs match 1..90: {ids == expected_ids}")

union_count = func_body.count('UNION ALL')
print(f"UNION ALL count: {union_count} (expected 89)")

# Check specific remediated assertions:
print("\n--- Spot-Check Remediated Assertions ---")
for aid, atype, aobj in matches:
    iaid = int(aid)
    if iaid in [1, 8, 16, 17, 22, 23, 26, 27, 45, 52, 79, 84]:
        # find the slice for this aid
        start_str = f"SELECT {aid} AS aid"
        idx = func_body.find(start_str)
        next_idx = func_body.find(f"SELECT {iaid+1} AS aid", idx)
        if next_idx == -1:
            next_idx = func_body.find(") SELECT aid,", idx)
        block = func_body[idx:next_idx]
        print(f"Assertion {aid} [{atype}] ({aobj}):")
        for line in block.strip().splitlines()[:6]:
            print("  ", line)
        print()
