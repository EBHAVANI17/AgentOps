# fix_script2.py
with open("agentops-platform/scratch/assemble_independent_verification_report.py", "r", encoding="utf-8") as f:
    text = f.read()

parts = text.split('report_md = """')
header = parts[0]
body_and_tail = parts[1]
tail_marker = '\n"""\n\nwith open(DOC_PATH'
body, tail = body_and_tail.split(tail_marker)

fixed_body = body.replace('"""', '\\"\\"\\"')
new_script = header + 'report_md = """' + fixed_body + tail_marker + tail

with open("agentops-platform/scratch/assemble_independent_verification_report.py", "w", encoding="utf-8") as f:
    f.write(new_script)

print("Fixed assemble_independent_verification_report.py!")
