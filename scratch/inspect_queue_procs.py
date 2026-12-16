import re

p = r"c:\Users\Bhavani\Agent Op\agentops-platform\docs\PHASE_2_5_V3_4_10_CORRECTED_SQL_CONTRACT.md"
with open(p, "r", encoding="utf-8") as f:
    text = f.read()

claim_m = re.search(r"CREATE OR REPLACE FUNCTION public\.claim_approval_for_dispatch\(.*?END;\s*\$\$;", text, re.DOTALL)
reconcile_m = re.search(r"CREATE OR REPLACE FUNCTION public\.reconcile_expired_class_c_outbox\(.*?END;\s*\$\$;", text, re.DOTALL)

print(f"claim_approval_for_dispatch found: {bool(claim_m)}, len: {len(claim_m.group(0)) if claim_m else 0}")
print(f"reconcile_expired_class_c_outbox found: {bool(reconcile_m)}, len: {len(reconcile_m.group(0)) if reconcile_m else 0}")

if claim_m:
    print("\n--- claim_approval_for_dispatch lines ---")
    for i, line in enumerate(claim_m.group(0).splitlines()[:60]):
        print(f"{i+1:3d}: {line}")

if reconcile_m:
    print("\n--- reconcile_expired_class_c_outbox lines ---")
    for i, line in enumerate(reconcile_m.group(0).splitlines()[:60]):
        print(f"{i+1:3d}: {line}")
