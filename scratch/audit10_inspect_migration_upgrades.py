# audit10_inspect_migration_upgrades.py
import os

workspace = os.path.abspath("agentops-platform")
migrations_dir = os.path.join(workspace, "migrations", "versions")

chain_files = [
    "6df26d689931_create_audit_events_table.py",
    "820852a2184e_secure_audit_events_with_rls_and_append_.py",
    "f8477d88a64a_create_agents_and_credentials_tables_.py",
    "881bcb83d7fa_add_preauth_credential_lookup_function.py"
]

for fname in chain_files:
    fpath = os.path.join(migrations_dir, fname)
    with open(fpath, "r", encoding="utf-8") as fp:
        c = fp.read()
    print("=" * 80)
    print(f"FILE: {fname}")
    print("=" * 80)
    # print upgrade() function
    idx_up = c.find("def upgrade")
    idx_down = c.find("def downgrade")
    if idx_up != -1 and idx_down != -1:
        print(c[idx_up:idx_down])
    elif idx_up != -1:
        print(c[idx_up:])
