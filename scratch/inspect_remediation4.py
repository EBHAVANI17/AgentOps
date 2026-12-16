import re

sql_contract_path = r'c:\Users\Bhavani\Agent Op\agentops-platform\docs\PHASE_2_5_V3_4_10_CORRECTED_SQL_CONTRACT.md'
with open(sql_contract_path, 'r', encoding='utf-8') as f:
    text = f.read()

s14_start = text.find('CREATE OR REPLACE FUNCTION public.verify_schema_drift()')
s14_end = text.find('$$;', s14_start)
func_body = text[s14_start:s14_end+3]

print(f"Function body length: {len(func_body)}")

pattern = re.compile(r"SELECT\s+(\d+)\s+AS\s+aid,\s*'([^']*)'::TEXT\s+AS\s+atype,\s*'([^']*)'::TEXT\s+AS\s+aobj,([\s\S]*?)AS\s+adrift,\s*('[\s\S]*?')(?:(?:::TEXT)?\s+AS\s+arem)")

matches = pattern.findall(func_body)
print(f"Total assertions matched: {len(matches)}")

if len(matches) > 0:
    print(f"First assertion ID: {matches[0][0]}, Last assertion ID: {matches[-1][0]}")

target_aids = {1, 2, 7, 8, 16, 17, 22, 23, 26, 27, 45, 52, 79, 80, 81, 82, 83, 84}
for aid, atype, aobj, adrift, arem in matches:
    iaid = int(aid)
    if iaid in target_aids:
        print(f"=== Assertion {aid} [{atype}] ({aobj}) ===")
        print("  Condition:", adrift.strip().replace('\n', ' '))
