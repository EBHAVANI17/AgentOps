import re

p = r"c:\Users\Bhavani\Agent Op\agentops-platform\docs\PHASE_2_5_V3_4_10_CORRECTED_SQL_CONTRACT.md"
with open(p, "r", encoding="utf-8") as f:
    text = f.read()

claim_m = re.search(r"CREATE OR REPLACE FUNCTION public\.claim_approval_for_dispatch\(.*?END;\s*\$\$;", text, re.DOTALL)
reconcile_m = re.search(r"CREATE OR REPLACE FUNCTION public\.reconcile_expired_class_c_outbox\(.*?END;\s*\$\$;", text, re.DOTALL)

if claim_m:
    print("\n--- claim_approval_for_dispatch lines 60-160 ---")
    lines = claim_m.group(0).splitlines()
    for i, line in enumerate(lines[60:160], start=61):
        print(f"{i:3d}: {line}")

if reconcile_m:
    print("\n--- reconcile_expired_class_c_outbox lines 60-140 ---")
    lines = reconcile_m.group(0).splitlines()
    for i, line in enumerate(lines[60:140], start=61):
        print(f"{i:3d}: {line}")
