# check_verifier_branches.py
import re

with open("agentops-platform/docs/PHASE_2_5_V3_4_10_CORRECTED_SQL_CONTRACT.md", "r", encoding="utf-8") as f:
    c = f.read()

start = c.find("CREATE OR REPLACE FUNCTION public.verify_schema_drift()")
end = c.find("$$ LANGUAGE plpgsql", start)
fn_body = c[start:end]

# Find all SELECT branches
branches = re.findall(r"SELECT\s+(\d+)\s+AS\s+aid,\s*('[\w]+'::TEXT)\s+AS\s+atype,\s*('[\w\.\(\)]+'::TEXT)\s+AS\s+aobj,(.*?)\s+AS\s+adrift,\s*(.*?)::TEXT\s+AS\s+arem", fn_body, re.DOTALL)

print(f"Total parsed branches: {len(branches)}")

null_drifts = []
boolean_expressions = []
for aid, atype, aobj, adrift, arem in branches:
    expr = adrift.strip()
    if "null" in expr.lower() and "not null" not in expr.lower() and "is null" not in expr.lower():
        null_drifts.append((aid, aobj, expr))
    boolean_expressions.append((aid, expr))

print(f"Branches with potential NULL in adrift: {len(null_drifts)}")
if null_drifts:
    for nd in null_drifts:
        print("  ", nd)

# Check aid continuity and uniqueness
aids = [int(b[0]) for b in branches]
print(f"Min aid: {min(aids)}, Max aid: {max(aids)}, Unique aids: {len(set(aids))}")
missing_aids = set(range(1, 101)) - set(aids)
print(f"Missing aids (1..100): {missing_aids}")
