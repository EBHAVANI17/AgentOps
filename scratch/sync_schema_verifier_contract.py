import re

sql_contract_path = r'c:\Users\Bhavani\Agent Op\agentops-platform\docs\PHASE_2_5_V3_4_10_CORRECTED_SQL_CONTRACT.md'
doc_path = r'c:\Users\Bhavani\Agent Op\agentops-platform\docs\PHASE_2_5_V3_4_10_REVISION_1_10_SCHEMA_VERIFIER_CONTRACT.md'

with open(sql_contract_path, 'r', encoding='utf-8') as f:
    sql_text = f.read()

with open(doc_path, 'r', encoding='utf-8') as f:
    doc_text = f.read()

# Extract verify_schema_drift from sql_text
s14_start = sql_text.find('CREATE OR REPLACE FUNCTION public.verify_schema_drift()')
s14_end = sql_text.find('ALTER FUNCTION public.verify_schema_drift() OWNER TO agentops_db_owner;', s14_start) + len('ALTER FUNCTION public.verify_schema_drift() OWNER TO agentops_db_owner;')
sql_func = sql_text[s14_start:s14_end].strip()

# Parse all 90 assertions from sql_func
pattern = re.compile(r"SELECT\s+(\d+)\s+AS\s+aid,\s*'([^']*)'::TEXT\s+AS\s+atype,\s*'([^']*)'::TEXT\s+AS\s+aobj,([\s\S]*?)AS\s+adrift,\s*('[\s\S]*?')(?:(?:::TEXT)?\s+AS\s+arem)")
matches = pattern.findall(sql_func)
print(f"Parsed {len(matches)} assertions from SQL")

def get_description(aid, atype, aobj, adrift, arem):
    iaid = int(aid)
    if atype == 'TABLE':
        return f"Verifies existence of base table `{aobj}` in `information_schema.tables` where `table_schema = 'public'` and `table_type = 'BASE TABLE'`."
    elif atype == 'COLUMN':
        tbl, col = aobj.split('.')
        return f"Verifies column `{col}` on `{tbl}` exists, is `NOT NULL`, and has expected data type."
    elif atype == 'CONSTRAINT_CHECK':
        tbl, con = aobj.split('.')
        return f"Verifies check constraint `{con}` on `{tbl}` is validated and enforces canonical enum domain."
    elif atype == 'CONSTRAINT_UNIQUE':
        tbl, con = aobj.split('.')
        return f"Verifies unique constraint `{con}` on `{tbl}` is present, validated, and non-deferrable."
    elif atype == 'CONSTRAINT_FK':
        tbl, con = aobj.split('.')
        return f"Verifies foreign key `{con}` on `{tbl}` enforces `ON DELETE RESTRICT` composite integrity."
    elif atype == 'INDEX':
        tbl, idx = aobj.split('.')
        return f"Verifies partial index `{idx}` on `{tbl}` is valid, ready, and matches canonical definition."
    elif atype == 'RLS_FORCE':
        return f"Verifies row-level security is enabled (`relrowsecurity = true`) and forced (`relforcerowsecurity = true`) on `{aobj}`."
    elif atype == 'RLS_POLICY':
        tbl, pol = aobj.split('.')
        return f"Verifies RLS policy `{pol}` on `{tbl}` exists with exact commands, roles, and expressions."
    elif atype == 'RLS_POLICY_COUNT':
        tbl = aobj.replace('.policy_count', '')
        return f"Verifies total policy count (permissive and restrictive) on `{tbl}` matches exact architectural specification."
    elif atype == 'TRIGGER':
        tbl, trg = aobj.split('.')
        return f"Verifies statement-level append-only enforcement trigger `{trg}` on `{tbl}` is active."
    elif atype == 'TRIGGER_FUNCTION':
        return f"Verifies append-only enforcement trigger function `{aobj}` exists in `pg_proc` and raises mutation disallowed exception."
    elif atype == 'PROCEDURE_SIGNATURE':
        return f"Verifies routine `{aobj}` exists in `pg_proc` with exact argument and return types."
    elif atype == 'ROUTINE_SECURITY':
        return f"Verifies routine `{aobj}` is configured as `SECURITY DEFINER` with fixed `search_path = pg_catalog, extensions, pg_temp`."
    elif atype == 'ROUTINE_OWNER':
        rtn = aobj.replace('.owner', '')
        return f"Verifies ownership of routine `{rtn}` is assigned to canonical administrative owner role."
    elif atype == 'ROUTINE_GRANT_EXECUTE':
        rtn = aobj.replace('.execute', '')
        return f"Verifies explicit `GRANT EXECUTE` on `{rtn}` to authorized role."
    elif atype == 'ROUTINE_REVOKE_PUBLIC':
        rtn = aobj.replace('.revoke_public', '')
        return f"Verifies `EXECUTE` on `{rtn}` is revoked from `PUBLIC` using `aclexplode(proacl)` and default privilege checking."
    elif atype == 'ROUTINE_RESTRICT_UNAUTHORIZED':
        rtn = aobj.replace('.restrict_unauth', '')
        return f"Verifies routine `{rtn}` cannot be executed by unauthorized roles."
    return f"Verifies {atype} for {aobj}."

table_rows = []
table_rows.append("| Assertion ID | Category | Object Identifier | Deep Catalog Validation Logic & Remediation |")
table_rows.append("|:---:|:---|:---|:---|")

for aid, atype, aobj, adrift, arem in matches:
    desc = get_description(aid, atype, aobj, adrift, arem)
    table_rows.append(f"| {aid} | `{atype}` | `{aobj}` | {desc} |")

table_text = "\n".join(table_rows)

sec3_header = "## 3. Detailed Specification of Assertions (1 Through 90)"
sec4_header = "## 4. Complete SQL Contract Implementation"
sec5_header = "## 5. Summary & Verification Boundary"

s3_idx = doc_text.find(sec3_header)
s4_idx = doc_text.find(sec4_header)
s5_idx = doc_text.find(sec5_header)

if s3_idx == -1 or s4_idx == -1 or s5_idx == -1:
    raise ValueError("Could not find section headers in doc_text")

new_doc_text = (
    doc_text[:s3_idx]
    + f"{sec3_header}\n\n{table_text}\n\n---\n\n"
    + f"{sec4_header}\n\n```sql\n{sql_func}\n```\n\n---\n\n"
    + doc_text[s5_idx:]
)

with open(doc_path, 'w', encoding='utf-8') as f:
    f.write(new_doc_text)

print("Updated SCHEMA_VERIFIER_CONTRACT.md successfully.")
