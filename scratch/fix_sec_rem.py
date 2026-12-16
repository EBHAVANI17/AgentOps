path = r'c:\Users\Bhavani\Agent Op\agentops-platform\docs\PHASE_2_5_V3_4_10_SECURITY_REMEDIATION.md'
with open(path, 'r', encoding='utf-8') as f:
    text = f.read()

old_s = "pg_advisory_xact_lock(hashtext(tenant_id || ':' || execution_id))"
new_s = "pg_advisory_xact_lock(('x' || substr(md5('agentops:approval_creation:' || tenant_id || ':' || execution_id), 1, 16))::bit(64)::bigint)"
text = text.replace(old_s, new_s)

with open(path, 'w', encoding='utf-8') as f:
    f.write(text)
print('Updated Section 3.4 in Security Remediation doc.')
