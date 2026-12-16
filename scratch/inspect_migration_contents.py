# inspect_migration_contents.py
import os

migration_dir = "agentops-platform/migrations/versions"
for fname in sorted(os.listdir(migration_dir)):
    if fname.endswith(".py"):
        print("================================================================================")
        print("FILE: " + fname)
        print("================================================================================")
        with open(os.path.join(migration_dir, fname), "r", encoding="utf-8") as f:
            lines = f.readlines()
        for idx, line in enumerate(lines):
            if any(term in line for term in ["create_table", "execute", "FUNCTION", "TABLE"]):
                print(f"{idx+1:3d}: {line.strip()[:100]}")
