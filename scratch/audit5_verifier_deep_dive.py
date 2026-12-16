import re

sql_contract_path = r'c:\Users\Bhavani\Agent Op\agentops-platform\docs\PHASE_2_5_V3_4_10_CORRECTED_SQL_CONTRACT.md'
with open(sql_contract_path, 'r', encoding='utf-8') as f:
    text = f.read()

s14_start = text.find('CREATE OR REPLACE FUNCTION public.verify_schema_drift()')
s14_end = text.find('ALTER FUNCTION public.verify_schema_drift() OWNER TO agentops_db_owner;', s14_start)
func_body = text[s14_start:s14_end]

pattern = re.compile(r"SELECT\s+(\d+)\s+AS\s+aid,\s*'([^']*)'::TEXT\s+AS\s+atype,\s*'([^']*)'::TEXT\s+AS\s+aobj,([\s\S]*?)AS\s+adrift,\s*('[\s\S]*?')(?:(?:::TEXT)?\s+AS\s+arem)")
matches = pattern.findall(func_body)

print(f"Total assertions parsed: {len(matches)}")

for aid, atype, aobj, adrift, arem in matches:
    iaid = int(aid)
    adrift_clean = ' '.join(adrift.strip().split())
    # Identify key properties
    notes = []
    if atype == 'TABLE':
        if "table_type = 'BASE TABLE'" in adrift_clean:
            notes.append("Checks BASE TABLE identity")
    elif atype == 'COLUMN':
        if "is_nullable = 'NO'" in adrift_clean:
            notes.append("Checks NOT NULL")
        if "udt_name" in adrift_clean:
            notes.append("Checks data type")
    elif atype == 'CONSTRAINT_CHECK':
        if "convalidated = true" in adrift_clean:
            notes.append("Checks validation")
        if "~" in adrift_clean:
            notes.append("Regex match on constraintdef")
    elif atype == 'CONSTRAINT_FK':
        if "ON DELETE RESTRICT" in adrift_clean:
            notes.append("Asserts RESTRICT")
        if "convalidated = true" in adrift_clean:
            notes.append("Checks validation")
    elif atype == 'INDEX':
        if "indisvalid = true" in adrift_clean:
            notes.append("Checks indisvalid")
        if "indisready = true" in adrift_clean:
            notes.append("Checks indisready")
    elif atype == 'RLS_FORCE':
        if "relrowsecurity = true" in adrift_clean and "relforcerowsecurity = true" in adrift_clean:
            notes.append("Checks both enable and force RLS")
    elif atype == 'RLS_POLICY':
        if "polcmd" in adrift_clean:
            notes.append("Checks polcmd")
        if "polroles" in adrift_clean:
            notes.append("Checks polroles")
    elif atype == 'RLS_POLICY_COUNT':
        if "polpermissive" not in adrift_clean:
            notes.append("Counts all policies (no permissive blindspot)")
    elif atype == 'ROUTINE_REVOKE_PUBLIC':
        if "aclexplode" in adrift_clean and "proacl IS NULL" in adrift_clean:
            notes.append("Uses aclexplode & detects NULL proacl")
    
    if iaid in [1, 9, 14, 16, 17, 18, 22, 23, 26, 27, 28, 36, 40, 45, 46, 53, 54, 55, 61, 67, 73, 79, 84, 85, 90]:
        print(f"Aid {aid:2s} [{atype:24s}] {aobj:55s} | {', '.join(notes)}")
