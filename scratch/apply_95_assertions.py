import re

contract_path = r"c:\Users\Bhavani\Agent Op\agentops-platform\docs\PHASE_2_5_V3_4_10_CORRECTED_SQL_CONTRACT.md"
with open(contract_path, "r", encoding="utf-8") as f:
    sql = f.read()

p_start = sql.find("WITH assertions_suite AS (")
marker = ")\n    SELECT aid, atype, aobj, adrift, arem"
p_suite_end = sql.find(marker, p_start)
if p_suite_end == -1:
    marker = ")\r\n    SELECT aid, atype, aobj, adrift, arem"
    p_suite_end = sql.find(marker, p_start)

suite_body = sql[p_start + len("WITH assertions_suite AS ("):p_suite_end].strip()
parts = re.split(r'\s+UNION\s+ALL\s+', suite_body)

routines = [
    'create_approval',
    'assign_worker_to_approval',
    'ingest_approval_result',
    'resolve_ambiguous_class_c_approval',
    'reconcile_expired_class_c_outbox',
    'claim_approval_for_dispatch'
]

new_assertions = []

def update_aid(part_sql, old_id, new_id):
    # Replace SELECT <old_id> AS aid with SELECT <new_id> AS aid
    return re.sub(rf'SELECT\s+{old_id}\s+AS\s+aid', f'SELECT {new_id} AS aid', part_sql, count=1)

# 1-25: keep as is
for i in range(1, 26):
    new_assertions.append(parts[i-1])

# 26: keep as is (index for outbox)
new_assertions.append(parts[25])

# Part 27 was dead index on operator_reconciliation_records -> OMITTED!

# Former 28-35 (RLS_FORCE) -> become 27-34
for i in range(28, 36):
    new_assertions.append(update_aid(parts[i-1], i, i-1))

# Former 36-44 (RLS_POLICY) -> become 35-43
for i in range(36, 45):
    new_assertions.append(update_aid(parts[i-1], i, i-1))

# Former 45-52 (RLS_POLICY_COUNT) -> become 44-51
for i in range(45, 53):
    new_assertions.append(update_aid(parts[i-1], i, i-1))

# Former 53-54 (TRIGGER) -> become 52-53
for i in range(53, 55):
    new_assertions.append(update_aid(parts[i-1], i, i-1))

# Former 55-60 (PROCEDURE_SIGNATURE) -> become 54-59, add prokind = 'f'
for i in range(55, 61):
    part = update_aid(parts[i-1], i, i-1)
    # Add AND p.prokind = 'f' if not present
    if "p.prokind = 'f'" not in part:
        part = part.replace("AND p.proretset = true", "AND p.proretset = true\n                     AND p.prokind = 'f'")
    new_assertions.append(part)

# NEW 60-65: ROUTINE_SINGLETON
for idx, rname in enumerate(routines):
    aid = 60 + idx
    singleton_sql = f"""        SELECT {aid} AS aid, 'ROUTINE_SINGLETON'::TEXT AS atype, '{rname}.singleton'::TEXT AS aobj,
               (
                   (SELECT COUNT(*) FROM pg_catalog.pg_proc p
                    JOIN pg_catalog.pg_namespace n ON n.oid = p.pronamespace
                    WHERE n.nspname = 'public' AND p.proname = '{rname}') != 1
                   OR EXISTS (
                       SELECT 1 FROM pg_catalog.pg_proc p
                       JOIN pg_catalog.pg_namespace n ON n.oid = p.pronamespace
                       WHERE n.nspname = 'public' AND p.proname = '{rname}' AND p.prokind != 'f'
                   )
               ) AS adrift,
               'Ensure exactly 1 function named public.{rname} exists with prokind = ''f''; drop any unexpected overloads or procedures.'::TEXT AS arem"""
    new_assertions.append(singleton_sql.strip())

# Former 61-66 (ROUTINE_SECURITY) -> become 66-71 (+5 offset)
for i in range(61, 67):
    new_assertions.append(update_aid(parts[i-1], i, i+5))

# Former 67-72 (ROUTINE_OWNER) -> become 72-77 (+5 offset)
for i in range(67, 73):
    new_assertions.append(update_aid(parts[i-1], i, i+5))

# Former 73-78 (ROUTINE_GRANT_EXECUTE) -> become 78-83 (+5 offset)
for i in range(73, 79):
    new_assertions.append(update_aid(parts[i-1], i, i+5))

# Former 79-84 (ROUTINE_REVOKE_PUBLIC) -> become 84-89 (+5 offset)
for i in range(79, 85):
    new_assertions.append(update_aid(parts[i-1], i, i+5))

# Former 85-90 (ROUTINE_RESTRICT_UNAUTHORIZED) -> become 90-95 (+5 offset)
for i in range(85, 91):
    new_assertions.append(update_aid(parts[i-1], i, i+5))

print(f"Total new assertions: {len(new_assertions)}")
assert len(new_assertions) == 95, f"Expected 95, got {len(new_assertions)}"

# Verify all aids from 1 to 95 are present in order
for expected_aid in range(1, 96):
    pattern = rf'SELECT\s+{expected_aid}\s+AS\s+aid'
    assert re.search(pattern, new_assertions[expected_aid-1]), f"Missing aid {expected_aid}"

print("All 95 assertions verified in strict sequential order!")

# Reconstruct suite body
new_suite_body = "\n        UNION ALL\n".join(new_assertions)

new_sql = sql[:p_start + len("WITH assertions_suite AS (\n")] + "        " + new_suite_body + "\n    " + sql[p_suite_end:]

with open(contract_path, "w", encoding="utf-8") as f:
    f.write(new_sql)

print("Successfully written 95 assertions to CORRECTED_SQL_CONTRACT.md!")
