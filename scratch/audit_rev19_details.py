import re

with open(r'c:\Users\Bhavani\Agent Op\agentops-platform\docs\PHASE_2_5_V3_4_10_REVISION_1_9_CORRECTED_SQL_CONTRACT.md', 'r', encoding='utf-8') as f:
    sql_text = f.read()

# 1. Inspect claim procedure
claim_start = sql_text.find("CREATE OR REPLACE FUNCTION public.claim_approval_for_dispatch(")
claim_end = sql_text.find("GRANT EXECUTE ON FUNCTION public.claim_approval_for_dispatch", claim_start)
claim_sql = sql_text[claim_start:claim_end]

# Extract ORDER BY in claim
order_by_match = re.search(r"ORDER BY\s+(.*?)\s+FOR UPDATE", claim_sql, re.DOTALL)
if order_by_match:
    print("Claim ORDER BY clause:")
    print(order_by_match.group(1))

# Extract FOR UPDATE clause
for_update_match = re.search(r"FOR UPDATE.*?;", claim_sql)
if for_update_match:
    print("\nClaim Lock Clause:")
    print(for_update_match.group(0))

# 2. Inspect FK assertions
print("\n--- Inspecting FK Assertions in Verifier ---")
fk_matches = re.findall(r"SELECT 'CONSTRAINT_FK'::TEXT,\s*'([^']+)'::TEXT,\s*(.*?),\s*'([^']+)'::TEXT", sql_text, re.DOTALL)
print(f"Total FK assertions found: {len(fk_matches)}")
for target, body, rem in fk_matches:
    print(f"\nFK Target: {target}")
    # Check if checking conkey, confkey, confdeltype, confupdtype, confmatchtype, condeferrable, condeferred, convalidated
    checks = {
        'conkey': 'conkey' in body,
        'confkey': 'confkey' in body,
        'confdeltype': 'confdeltype' in body,
        'confupdtype': 'confupdtype' in body,
        'confmatchtype': 'confmatchtype' in body,
        'condeferrable': 'condeferrable' in body,
        'condeferred': 'condeferred' in body,
        'convalidated': 'convalidated' in body,
        'schema_qualification': 'nspname' in body
    }
    for k, v in checks.items():
        print(f"  {k}: {v}")

# 3. Inspect Check Constraint Assertions
print("\n--- Inspecting Check Constraint Assertions in Verifier ---")
check_matches = re.findall(r"SELECT 'CONSTRAINT_CHECK'::TEXT,\s*'([^']+)'::TEXT,\s*(.*?),\s*'([^']+)'::TEXT", sql_text, re.DOTALL)
print(f"Total Check assertions found: {len(check_matches)}")
for target, body, rem in check_matches:
    print(f"\nCheck Target: {target}")
    # Check if using pg_get_constraintdef, regex, negative exclusion
    has_get_def = 'pg_get_constraintdef' in body
    has_conval = 'convalidated' in body
    print(f"  pg_get_constraintdef: {has_get_def}, convalidated: {has_conval}")
    print(f"  snippet: {body[:300]}...")
