import re

req_path = r"c:\Users\Bhavani\Agent Op\agentops-platform\docs\PHASE_2_5_V3_4_10_VERIFICATION_REQUIREMENTS.md"
with open(req_path, "r", encoding="utf-8") as f:
    text = f.read()

sections = re.split(r"\n(?=#### TC-)", text)
print(f"Total test sections found: {len(sections)-1}")

env_counts = {}
for s in sections[1:]:
    lines = s.strip().splitlines()
    header = lines[0]
    tc_id = header.split(":")[0].replace("#### ", "").strip()
    
    # look for environment or harness
    env_line = [l for l in lines if "environment" in l.lower() or "harness" in l.lower() or "execution" in l.lower() or "preconditions" in l.lower() or "type" in l.lower()]
    first_few = lines[1:5]
    print(f"{tc_id}: {lines[0][:60]}")
    for el in lines[1:6]:
        if any(k in el.lower() for k in ["harness", "environment", "execution", "target", "method", "class"]):
            print(f"    {el}")
            break
