# inspect_migration_chain.py
import os, glob, re

m_dir = os.path.abspath('agentops-platform/migrations/versions')
files = glob.glob(os.path.join(m_dir, '*.py'))

migrations = {}
for f in files:
    txt = open(f, encoding='utf-8').read()
    rev = re.search(r"^revision\s*=\s*['\"]([^'\"]+)['\"]", txt, re.MULTILINE)
    down = re.search(r"^down_revision\s*=\s*['\"]?([^'\"\s]+)?['\"]?", txt, re.MULTILINE)
    rev_id = rev.group(1) if rev else 'UNKNOWN'
    down_id = down.group(1) if down and down.group(1) != 'None' else None
    migrations[rev_id] = {'file': os.path.basename(f), 'down': down_id}

print('=== MIGRATION REVISION CHAIN ===')
for rev, data in sorted(migrations.items()):
    print(f"Revision: {rev} (down: {data['down']}) -> {data['file']}")

all_downs = {data['down'] for data in migrations.values() if data['down']}
heads = [r for r in migrations if r not in all_downs]
print(f"\nCurrent Head: {heads}")
