import re

req_path = r"c:\Users\Bhavani\Agent Op\agentops-platform\docs\PHASE_2_5_V3_4_10_VERIFICATION_REQUIREMENTS.md"
rep_path = r"c:\Users\Bhavani\Agent Op\agentops-platform\docs\PHASE_2_5_V3_4_10_VERIFICATION_REPORT.md"

with open(req_path, "r", encoding="utf-8") as f:
    req_text = f.read()

with open(rep_path, "r", encoding="utf-8") as f:
    rep_text = f.read()

# Find all test IDs in req_text
req_ids = re.findall(r"TC-[A-Z0-9\-]+", req_text)
print(f"Total TC- references in VERIFICATION_REQUIREMENTS.md: {len(req_ids)}")
unique_req_ids = sorted(set(req_ids))
print(f"Unique TC- IDs in VERIFICATION_REQUIREMENTS.md: {len(unique_req_ids)}")

prefixes = set([x.split("-")[1] for x in unique_req_ids])
print("Prefixes found in VERIFICATION_REQUIREMENTS.md:", prefixes)
for p in sorted(prefixes):
    matching = [x for x in unique_req_ids if x.startswith(f"TC-{p}")]
    print(f"  TC-{p}: {len(matching)} IDs (e.g. {matching[0]} .. {matching[-1]})")

# Find all test IDs in rep_text
rep_ids = re.findall(r"TC-[A-Z0-9\-]+", rep_text)
unique_rep_ids = sorted(set(rep_ids))
print(f"\nUnique TC- IDs in VERIFICATION_REPORT.md: {len(unique_rep_ids)}")
rep_prefixes = set([x.split("-")[1] for x in unique_rep_ids])
print("Prefixes found in VERIFICATION_REPORT.md:", rep_prefixes)
for p in sorted(rep_prefixes):
    matching = [x for x in unique_rep_ids if x.startswith(f"TC-{p}")]
    print(f"  TC-{p}: {len(matching)} IDs (e.g. {matching[0]} .. {matching[-1]})")
