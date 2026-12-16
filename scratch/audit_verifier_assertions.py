with open(r'c:\Users\Bhavani\Agent Op\agentops-platform\docs\PHASE_2_5_V3_4_10_REVISION_1_7_SCHEMA_VERIFIER_CONTRACT.md', 'r', encoding='utf-8') as f:
    text = f.read()

import re

# Parse all assertions
pattern = re.compile(r"SELECT\s+'([^']+)'::TEXT,\s*'([^']+)'::TEXT,\s*(.*?),\s*'([^']+)'::TEXT", re.DOTALL)
matches = pattern.findall(text)
print(f"Total assertions parsed from verifier contract: {len(matches)}")

for i, m in enumerate(matches):
    cat, target, expr, hint = m
    # Clean up expr
    expr_clean = " ".join(expr.split())
    # Check if checking definition vs name
    checks_definition = any(k in expr_clean for k in ['column_name', 'is_nullable', 'qual', 'prosecdef', 'proowner', 'proconfig', 'rolbypassrls', 'privilege_type', 'c.relrowsecurity'])
    print(f"{i+1:02d}: [{cat}] {target} -> Checks Def: {checks_definition}")
