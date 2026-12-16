with open(r'c:\Users\Bhavani\Agent Op\agentops-platform\scratch\build_targeted_remediation_report.py', 'r', encoding='utf-8') as f:
    code = f.read()

code = code.replace(r'[\50\,\text{ms}, 7500\,\text{ms}]', r'[$50\\,\\text{ms}, 7500\\,\\text{ms}$]')
code = code.replace(r'[$50\,\text{ms}, 7500\,\text{ms}$]', r'[$50\\,\\text{ms}, 7500\\,\\text{ms}$]')
code = code.replace(r'50\,\text{ms}', r'50\\,\\text{ms}')
code = code.replace(r'7500\,\text{ms}', r'7500\\,\\text{ms}')

with open(r'c:\Users\Bhavani\Agent Op\agentops-platform\scratch\build_targeted_remediation_report.py', 'w', encoding='utf-8') as f:
    f.write(code)
print("Fixed thin space escapes")
