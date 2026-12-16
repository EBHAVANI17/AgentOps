import glob, os, re

docs_dir = r"c:\Users\Bhavani\Agent Op\agentops-platform\docs"

for p in sorted(glob.glob(os.path.join(docs_dir, "*.md"))):
    with open(p, "r", encoding="utf-8") as f:
        text = f.read()
    if "54" in text and ("PostgreSQL" in text or "PG" in text):
        fname = os.path.basename(p)
        print(f"=== {fname} ===")
        for line in text.splitlines():
            if any(k in line for k in ["54", "Static", "Redis Harness", "Live Environment"]):
                if len(line.strip()) < 120:
                    print(" ", line.strip())
