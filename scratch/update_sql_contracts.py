import re

def update_sql_contract(filepath, generated_sql_path):
    with open(filepath, 'r', encoding='utf-8') as f:
        content = f.read()

    # 1. Add agentops_queue_admin creation in DO block if missing
    role_pattern = r"(IF NOT EXISTS \(SELECT 1 FROM pg_roles WHERE rolname = 'agentops_worker'\) THEN.*?END IF;\n)"
    queue_admin_role_sql = """    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'agentops_queue_admin') THEN
        CREATE ROLE agentops_queue_admin WITH NOLOGIN NOINHERIT NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS;
    ELSE
        ALTER ROLE agentops_queue_admin WITH NOLOGIN NOINHERIT NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS;
    END IF;\n"""
    
    if "rolname = 'agentops_queue_admin'" not in content:
        content = re.sub(role_pattern, r"\1" + queue_admin_role_sql, content, flags=re.DOTALL)
        print(f"[{filepath}] Added agentops_queue_admin role creation")
    else:
        print(f"[{filepath}] agentops_queue_admin role already present")

    # 2. Fix ALTER FUNCTION public.claim_approval_for_dispatch signature
    old_alter = "ALTER FUNCTION public.claim_approval_for_dispatch(TEXT, INTEGER) OWNER TO agentops_queue_admin;"
    new_alter = "ALTER FUNCTION public.claim_approval_for_dispatch(TEXT, INTEGER, TEXT) OWNER TO agentops_queue_admin;"
    if old_alter in content:
        content = content.replace(old_alter, new_alter)
        print(f"[{filepath}] Fixed ALTER FUNCTION signature to (TEXT, INTEGER, TEXT)")
    elif new_alter in content:
        print(f"[{filepath}] ALTER FUNCTION already has (TEXT, INTEGER, TEXT)")
    else:
        print(f"[{filepath}] WARNING: old_alter string not found!")

    # 3. Replace verify_schema_drift() body with 60 assertions
    with open(generated_sql_path, 'r', encoding='utf-8') as f:
        new_verify_func = f.read().strip()

    verify_func_pattern = r"CREATE OR REPLACE FUNCTION public\.verify_schema_drift\(\).*?\$\$;"
    m = re.search(verify_func_pattern, content, flags=re.DOTALL)
    if m:
        content = content[:m.start()] + new_verify_func + content[m.end():]
        print(f"[{filepath}] Successfully replaced verify_schema_drift() with 60 assertions")
    else:
        print(f"[{filepath}] ERROR: verify_schema_drift() pattern not found!")

    # 4. Remove any trg_enforce_approval_results_immutability if present
    if "trg_enforce_approval_results_immutability" in content:
        content = content.replace("trg_enforce_approval_results_immutability", "trg_reconciliation_append_only")
        print(f"[{filepath}] Replaced trg_enforce_approval_results_immutability")

    with open(filepath, 'w', encoding='utf-8') as f:
        f.write(content)
    print(f"[{filepath}] Saved successfully.")

if __name__ == '__main__':
    gen_sql = r'c:\Users\Bhavani\Agent Op\agentops-platform\scratch\generated_verify_schema_drift.sql'
    contracts = [
        r'c:\Users\Bhavani\Agent Op\agentops-platform\docs\PHASE_2_5_V3_4_10_CORRECTED_SQL_CONTRACT.md',
        r'c:\Users\Bhavani\Agent Op\agentops-platform\docs\PHASE_2_5_V3_4_10_REVISION_1_10_CORRECTED_SQL_CONTRACT.md'
    ]
    for c in contracts:
        update_sql_contract(c, gen_sql)
