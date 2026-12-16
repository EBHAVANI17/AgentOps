with open(r'c:/Users/Bhavani/Agent Op/agentops-platform/docs/PHASE_2_5_V3_4_10_VERIFICATION_REQUIREMENTS.md', 'r', encoding='utf-8') as f:
    text = f.read()

start = text.find('## 4. Two-Way Traceability Cross-Walk Matrix')
lines = [l for l in text[start:].split('\n') if l.strip().startswith('|') and 'TC-' in l and not 'Canonical' in l]

total_canon = 0
total_alias = 0

all_canon_ids = set()
all_alias_ids = set()

for line in lines:
    parts = [p.strip().replace('`', '') for p in line.split('|')[1:-1]]
    canon_expr, alias_expr = parts[0], parts[1]
    
    # expand canonical
    canon_list = []
    if '..' in canon_expr:
        s, e = canon_expr.split('..')
        pfx = s[:s.rfind('-')+1]
        s_num = int(s[s.rfind('-')+1:])
        e_num = int(e)
        for n in range(s_num, e_num + 1):
            canon_list.append(f'{pfx}{n:02d}')
    else:
        canon_list.append(canon_expr)
        
    # expand aliases
    alias_list = []
    for a in alias_expr.split(','):
        a = a.strip()
        if '..' in a:
            s, e = a.split('..')
            pfx = s[:s.rfind('-')+1]
            s_num = int(s[s.rfind('-')+1:])
            e_num = int(e)
            for n in range(s_num, e_num + 1):
                alias_list.append(f'{pfx}{n:02d}')
        else:
            alias_list.append(a)
            
    print(f'{canon_expr:25} ({len(canon_list):2d}) -> {alias_expr:25} ({len(alias_list):2d}) [Match: {len(canon_list) == len(alias_list)}]')
    total_canon += len(canon_list)
    total_alias += len(alias_list)
    for c in canon_list:
        all_canon_ids.add(c)
    for a in alias_list:
        all_alias_ids.add(a)

print(f'\nTotal canonical test IDs in cross-walk: {total_canon} (Unique: {len(all_canon_ids)})')
print(f'Total execution alias IDs in cross-walk: {total_alias} (Unique: {len(all_alias_ids)})')

# Break down aliases by prefix
alias_by_pfx = {}
for a in all_alias_ids:
    pfx = a[:a.rfind('-')]
    alias_by_pfx.setdefault(pfx, []).append(a)

print('\nExecution Aliases by Prefix:')
for pfx, lst in sorted(alias_by_pfx.items()):
    print(f'  {pfx}: {len(lst)} tests ({sorted(lst)[0]} .. {sorted(lst)[-1]})')
