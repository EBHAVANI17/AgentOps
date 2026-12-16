import glob, os

docs_dir = r"c:\Users\Bhavani\Agent Op\agentops-platform\docs"

for p in sorted(glob.glob(os.path.join(docs_dir, "*.md"))):
    with open(p, "r", encoding="utf-8") as f:
        content = f.read()
    if "CREATE OR REPLACE FUNCTION public.record_approval_attestation" in content or "CREATE FUNCTION public.record_approval_attestation" in content:
        print(f"Found definition in: {os.path.basename(p)}")
    elif "record_approval_attestation" in content:
        count = content.count("record_approval_attestation")
        print(f"Mentioned {count} times in: {os.path.basename(p)}")
