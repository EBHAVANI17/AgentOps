# inspect_all_migrations.py
import os, glob

m_dir = os.path.abspath('agentops-platform/migrations/versions')
for f in sorted(glob.glob(os.path.join(m_dir, '*.py'))):
    fname = os.path.basename(f)
    print(f"=== {fname} ===")
    lines = open(f, encoding='utf-8').readlines()
    for l in lines[:25]:
        if 'revision' in l.lower():
            print("  ", l.strip())
