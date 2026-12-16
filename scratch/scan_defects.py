import glob, os, re

docs_dir = r'c:\Users\Bhavani\Agent Op\agentops-platform\docs'
files = glob.glob(os.path.join(docs_dir, 'PHASE_2_5_V3_4_10_*.md'))

for fpath in files:
    fname = os.path.basename(fpath)
    with open(fpath, 'r', encoding='utf-8') as f:
        content = f.read()

    # Search in CREATE POLICY definitions specifically
    policies = re.findall(r'CREATE POLICY[^\;]+;', content, re.DOTALL)
    for p in policies:
        if 'agentops_db_owner' in p and 'gateway_security_config' not in p:
            print(f'ERROR: Found owner fallback in policy in {fname}:\n{p}\n')

    # Search for convert_to(v_gateway_secret
    if 'convert_to(v_gateway_secret' in content:
        print(f'ERROR: Found convert_to(v_gateway_secret in {fname}')

    # Search for hashtext in advisory lock
    if 'pg_advisory_xact_lock(hashtext' in content:
        print(f'ERROR: Found pg_advisory_xact_lock(hashtext in {fname}')

print('Defect scan completed cleanly.')
