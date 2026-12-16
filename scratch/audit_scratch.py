import os, re
from collections import Counter

contract_path = r"c:\Users\Bhavani\Agent Op\agentops-platform\docs\PHASE_2_5_V3_4_10_CORRECTED_SQL_CONTRACT.md"
with open(contract_path, "r", encoding="utf-8") as f:
    text = f.read()

idx = text.find("CREATE OR REPLACE FUNCTION public.verify_schema_drift()")
end_idx = text.find("$$;", idx)
fn_body = text[idx:end_idx]

result_branches = re.findall(r"SELECT\s+'([A-Z_]+)'::TEXT,\s*'([^']+)'::TEXT", fn_body)
print(f"Total result-generating SELECT branches in verify_schema_drift(): {len(result_branches)}")

categories = Counter([cat for cat, obj in result_branches])
print("\nBreakdown by object type:")
for cat, count in sorted(categories.items()):
    print(f"  {cat}: {count}")

print("\nAll individual checks:")
for i, (cat, obj) in enumerate(result_branches):
    print(f"{i+1:2d}. [{cat}] {obj}")
