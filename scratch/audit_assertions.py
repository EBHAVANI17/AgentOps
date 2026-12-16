import re

with open(r'c:/Users/Bhavani/Agent Op/agentops-platform/docs/PHASE_2_5_V3_4_10_CORRECTED_SQL_CONTRACT.md', 'r', encoding='utf-8') as f:
    text = f.read()

start = text.find('CREATE OR REPLACE FUNCTION public.verify_schema_drift()')
end = text.find('$$;', start) + 3
drift_body = text[start:end]

lines = drift_body.split('\n')
select_blocks = []
current_block = []

for line in lines:
    stripped = line.strip()
    if stripped.startswith('SELECT ') and ('::TEXT' in stripped):
        if current_block:
            select_blocks.append('\n'.join(current_block))
            current_block = []
        current_block.append(line)
    elif current_block:
        if stripped.startswith('UNION ALL') or stripped.startswith('RETURN;') or stripped.startswith('END;'):
            select_blocks.append('\n'.join(current_block))
            current_block = []
        else:
            current_block.append(line)

print(f'Total assertion branches: {len(select_blocks)}')

for i, b in enumerate(select_blocks, 1):
    m = re.search(r"SELECT\s+'([^']+)'::TEXT,\s+'([^']+)'::TEXT,\s*(.*?),\s*'([^']+)'::TEXT", b, re.DOTALL)
    if m:
        c_type, obj, cond, hint = m.group(1), m.group(2), m.group(3).strip(), m.group(4).strip()
        print(f'[{i:02d}] {c_type:22} | {obj:45} | Cond: {cond[:60]}...')
    else:
        print(f'[{i:02d}] UNABLE TO PARSE: {b[:80]}')
