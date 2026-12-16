import re

with open(r'c:\Users\Bhavani\Agent Op\agentops-platform\docs\PHASE_2_5_V3_4_10_REVISION_1_8_CORRECTED_SQL_CONTRACT.md', 'r', encoding='utf-8') as f:
    text = f.read()

start_drift = text.find('CREATE OR REPLACE FUNCTION public.verify_schema_drift()')
end_drift = text.find('ALTER FUNCTION public.verify_schema_drift() OWNER TO agentops_db_owner;', start_drift)
drift_chunk = text[start_drift:end_drift]

pattern = re.compile(r"SELECT\s+'([^']+)'::TEXT,\s*'([^']+)'::TEXT,\s*(.*?),\s*'([^']+)'::TEXT", re.DOTALL)
matches = pattern.findall(drift_chunk)
print(f"Total assertions parsed from rev18 sql contract: {len(matches)}")

categories = {}
for i, m in enumerate(matches):
    cat, target, expr, hint = m
    categories[cat] = categories.get(cat, 0) + 1
    expr_clean = " ".join(expr.split())
    # print sample
    if i < 15 or i > 50:
        print(f"{i+1:02d}: [{cat}] {target}")

print("\nSummary by Category:")
for k, v in sorted(categories.items()):
    print(f"  {k}: {v}")
