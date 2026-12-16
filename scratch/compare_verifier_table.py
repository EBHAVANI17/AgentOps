import re

sql_path = r'c:\Users\Bhavani\Agent Op\agentops-platform\docs\PHASE_2_5_V3_4_10_CORRECTED_SQL_CONTRACT.md'
doc_path = r'c:\Users\Bhavani\Agent Op\agentops-platform\docs\PHASE_2_5_V3_4_10_REVISION_1_10_SCHEMA_VERIFIER_CONTRACT.md'

with open(sql_path, 'r', encoding='utf-8') as f:
    sql_text = f.read()

with open(doc_path, 'r', encoding='utf-8') as f:
    doc_text = f.read()

s14_start = sql_text.find('CREATE OR REPLACE FUNCTION public.verify_schema_drift()')
s14_end = sql_text.find('$$;', s14_start)
func_body = sql_text[s14_start:s14_end+3]

sql_pattern = re.compile(r"SELECT\s+(\d+)\s+AS\s+aid,\s*'([^']*)'::TEXT\s+AS\s+atype,\s*'([^']*)'::TEXT\s+AS\s+aobj")
sql_assertions = sql_pattern.findall(func_body)

print(f"SQL assertions found: {len(sql_assertions)}")

# Now find rows in doc_text table: | <id> | `<cat>` | `<obj>` | <desc> |
doc_table_start = doc_text.find('## 3. Detailed Specification of Assertions (1 Through 90)')
doc_table_end = doc_text.find('## 4.', doc_table_start)
doc_section = doc_text[doc_table_start:doc_table_end]

doc_rows = re.findall(r"^\|\s*(\d+)\s*\|\s*`([^`]+)`\s*\|\s*`([^`]+)`\s*\|\s*([^|]+)\|", doc_section, re.MULTILINE)
print(f"Doc table rows found: {len(doc_rows)}")

mismatches = []
for (sql_id, sql_type, sql_obj), (doc_id, doc_type, doc_obj, doc_desc) in zip(sql_assertions, doc_rows):
    if sql_id != doc_id or sql_type != doc_type or sql_obj != doc_obj:
        mismatches.append((sql_id, sql_type, sql_obj, doc_id, doc_type, doc_obj))

print(f"Total mismatches: {len(mismatches)}")
for m in mismatches:
    print(f"ID {m[0]}: SQL=({m[1]}, {m[2]}) vs DOC=({m[4]}, {m[5]})")
