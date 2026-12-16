with open(r'c:\Users\Bhavani\Agent Op\agentops-platform\scratch\build_targeted_remediation_report.py', 'r', encoding='utf-8') as f:
    code = f.read()

code = code.replace(r'($\pm 50\%$)', r'($\\pm 50\\%$)')

with open(r'c:\Users\Bhavani\Agent Op\agentops-platform\scratch\build_targeted_remediation_report.py', 'w', encoding='utf-8') as f:
    f.write(code)
print("Fixed pm escape in build script")
