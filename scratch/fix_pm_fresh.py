with open(r'c:\Users\Bhavani\Agent Op\agentops-platform\scratch\generate_fresh_audit_report.py', 'r', encoding='utf-8') as f:
    c = f.read()

c = c.replace(r'($\pm 50\%$)', r'($\\pm 50\\%$)')

with open(r'c:\Users\Bhavani\Agent Op\agentops-platform\scratch\generate_fresh_audit_report.py', 'w', encoding='utf-8') as f:
    f.write(c)
print("Fixed pm escape in fresh audit script")
