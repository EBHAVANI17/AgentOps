with open(r'c:\Users\Bhavani\Agent Op\agentops-platform\scratch\generate_fresh_audit_report.py', 'r', encoding='utf-8') as f:
    c = f.read()

c = c.replace(r'$50\,\text{ms}$', r'$50\\,\\text{ms}$')
c = c.replace(r'$7500\,\text{ms}$', r'$7500\\,\\text{ms}$')

with open(r'c:\Users\Bhavani\Agent Op\agentops-platform\scratch\generate_fresh_audit_report.py', 'w', encoding='utf-8') as f:
    f.write(c)
print("Fixed thin spaces")
