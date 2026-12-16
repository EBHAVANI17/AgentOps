with open(r'c:\Users\Bhavani\Agent Op\agentops-platform\docs\PHASE_2_5_V3_4_10_REVISION_1_9_CORRECTED_SQL_CONTRACT.md', 'r', encoding='utf-8') as f:
    text = f.read()

s5_start = text.find('## 5. Complete Authoritative 8-Table Schema Inventory')
s6_start = text.find('## 6.', s5_start)
ddl_chunk = text[s5_start:s6_start]

import re
table_blocks = re.findall(r'CREATE TABLE IF NOT EXISTS public\.(\w+)\s*\((.*?)\);', ddl_chunk, re.DOTALL)

for tbl, body in table_blocks:
    print(f"\n==================== TABLE: public.{tbl} ====================")
    lines = [l.strip() for l in body.splitlines() if l.strip()]
    for l in lines:
        if l.startswith('CONSTRAINT'):
            print(f"  {l}")
        elif 'PRIMARY KEY' in l:
            print(f"  [PK] {l}")
        elif 'FOREIGN KEY' in l or 'REFERENCES' in l:
            print(f"  [FK] {l}")
        elif 'CHECK' in l:
            print(f"  [CHECK] {l}")
        elif 'UNIQUE' in l:
            print(f"  [UNIQUE] {l}")
