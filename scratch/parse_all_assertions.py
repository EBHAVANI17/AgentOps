import re

with open(r'c:\Users\Bhavani\Agent Op\agentops-platform\docs\PHASE_2_5_V3_4_10_CORRECTED_SQL_CONTRACT.md', 'r', encoding='utf-8') as f:
    text = f.read()

start = text.find('CREATE OR REPLACE FUNCTION public.verify_schema_drift()')
end = text.find('$$;', start)
func_body = text[start:end]

pattern = re.compile(r"SELECT\s+'([^']+)'::TEXT,\s*'([^']+)'::TEXT,\s*(NOT\s+EXISTS\s*\(.*?\))(?:::BOOLEAN)?,\s*'([^']+)'::TEXT", re.DOTALL)
assertions = pattern.findall(func_body)

print(f"Total assertions in verify_schema_drift: {len(assertions)}")
by_cat = {}
for i, a in enumerate(assertions):
    cat, target, not_exists_clause, hint = a
    by_cat[cat] = by_cat.get(cat, 0) + 1
    print(f"{i+1:02d}: [{cat}] {target} -> Hint: {hint}")

print("\nCounts by category:")
for cat, cnt in by_cat.items():
    print(f"  {cat}: {cnt}")
