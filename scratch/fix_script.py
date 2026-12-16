path = "agentops-platform/scratch/write_full_day53_report.py"
with open(path, "r", encoding="utf-8") as f:
    text = f.read()

# Replace content = f""" with content = """
text = text.replace('content = f"""', 'content = """')
text = text.replace('{baseline_rows_str}', '<<BASELINE_ROWS>>')
text = text.replace('{suite_rows_str}', '<<SUITE_ROWS>>')
text = text.replace('{reports_rows_str}', '<<REPORTS_ROWS>>')

old_write = """with open(report_path, "w", encoding="utf-8") as f:
    f.write(content)"""

new_write = """content = content.replace("<<BASELINE_ROWS>>", baseline_rows_str)
content = content.replace("<<SUITE_ROWS>>", suite_rows_str)
content = content.replace("<<REPORTS_ROWS>>", reports_rows_str)
with open(report_path, "w", encoding="utf-8") as f:
    f.write(content)"""

if old_write in text:
    text = text.replace(old_write, new_write)
    print("Replaced write block")
else:
    print("WARNING: old_write not found")

with open(path, "w", encoding="utf-8") as f:
    f.write(text)
print("Updated write_full_day53_report.py successfully")
