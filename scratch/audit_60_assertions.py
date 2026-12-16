import re

def audit_assertions():
    with open(r'c:\Users\Bhavani\Agent Op\agentops-platform\docs\PHASE_2_5_V3_4_10_CORRECTED_SQL_CONTRACT.md', 'r', encoding='utf-8') as f:
        text = f.read()

    m = re.search(r'CREATE OR REPLACE FUNCTION public\.verify_schema_drift\(\).*?\$\$;', text, re.DOTALL)
    func = m.group(0)

    # Split by UNION ALL or SELECT <aid> AS aid
    blocks = re.split(r'UNION ALL\s+SELECT\s+', func)
    print(f'Total blocks split: {len(blocks)}')
    
    # First block has header + first SELECT 1 AS aid
    first_block = blocks[0]
    first_aid_match = re.search(r'SELECT\s+(\d+)\s+AS\s+aid(.*)', first_block, re.DOTALL)
    all_blocks = [first_aid_match.group(2)] + blocks[1:]
    
    print(f'Total assertion blocks: {len(all_blocks)}')
    
    parsed = []
    for idx, b in enumerate(all_blocks, start=1):
        # b starts with 'AS aid...' or ', 'TYPE'::TEXT AS atype, 'OBJ'::TEXT AS aobj...'
        m_head = re.search(r'\'([^\']+)\'::TEXT\s+AS\s+atype,\s*\'([^\']+)\'::TEXT\s+AS\s+aobj', b)
        if m_head:
            atype = m_head.group(1)
            aobj = m_head.group(2)
        else:
            atype = 'UNKNOWN'
            aobj = 'UNKNOWN'
        
        # Check catalog source
        catalogs = []
        for cat in ['information_schema.tables', 'information_schema.columns', 'information_schema.triggers',
                    'information_schema.routines', 'pg_catalog.pg_constraint', 'pg_catalog.pg_class',
                    'pg_catalog.pg_index', 'pg_catalog.pg_policy', 'pg_catalog.pg_trigger',
                    'pg_catalog.pg_proc', 'pg_catalog.pg_roles', 'pg_catalog.pg_namespace']:
            if cat in b:
                catalogs.append(cat)
        
        parsed.append({
            'aid': idx,
            'atype': atype,
            'aobj': aobj,
            'catalogs': catalogs,
            'raw': b[:300].strip()
        })
    
    return parsed

if __name__ == '__main__':
    res = audit_assertions()
    for r in res:
        print(f"[{r['aid']:02d}] {r['atype']:<22} | {r['aobj']:<45} | Catalogs: {', '.join(r['catalogs'])}")
