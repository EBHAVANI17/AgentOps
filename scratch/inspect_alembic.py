import os

mig_dir = r"c:\Users\Bhavani\Agent Op\agentops-platform\migrations\versions"
files = sorted([f for f in os.listdir(mig_dir) if f.endswith(".py")])
print(f"Total migration .py files: {len(files)}")
for f in files:
    p = os.path.join(mig_dir, f)
    with open(p, "r", encoding="utf-8") as mf:
        content = mf.read()
    rev = [l.strip() for l in content.splitlines() if "revision" in l and ("=" in l or ":" in l)]
    print(f"File: {f}")
    for r in rev[:5]:
        print(f"  {r}")
