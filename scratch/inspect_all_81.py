import sys
sys.path.append(r'c:\Users\Bhavani\Agent Op\agentops-platform\scratch')
from generate_81_assertions_v2 import generate_assertions_sql_v2

sql = generate_assertions_sql_v2()

# Split the assertions
assertions_block = sql[sql.find('WITH assertions_suite AS ('):sql.find('    SELECT aid, atype, aobj, adrift, arem')]
parts = [p.strip() for p in assertions_block.split('UNION ALL')]
print(f"Total parsed assertions: {len(parts)}")

for i, p in enumerate(parts, 1):
    # Extract aid, atype, aobj
    first_line = p.splitlines()[0].strip()
    print(f"Assertion {i}: {first_line}")
