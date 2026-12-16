# assemble_audit7_report.py
import sys, os, hashlib

sys.path.insert(0, os.path.abspath(os.path.dirname(__file__)))

from build_part1 import get_part1
from build_part2 import get_part2
from build_part3 import get_part3
from build_part4 import get_part4
from build_part5 import get_part5

def main():
    p1 = get_part1()
    p2 = get_part2()
    p3 = get_part3()
    p4 = get_part4()
    p5 = get_part5()

    full_report = "\n\n".join([p1, p2, p3, p4, p5]) + "\n"

    dest_docs = os.path.abspath("agentops-platform/docs/PHASE_2_5_V3_4_10_REVISION_1_10_INDEPENDENT_AUDIT_7.md")
    dest_brain = os.path.abspath("C:/Users/Bhavani/.gemini/antigravity/brain/a588a906-e458-44c9-b061-4b438a878e4e/PHASE_2_5_V3_4_10_REVISION_1_10_INDEPENDENT_AUDIT_7.md")

    # Write to docs
    with open(dest_docs, "w", encoding="utf-8") as f:
        f.write(full_report)

    # Write to brain
    with open(dest_brain, "w", encoding="utf-8") as f:
        f.write(full_report)

    # Verify
    content1 = open(dest_docs, "rb").read()
    content2 = open(dest_brain, "rb").read()

    sha1 = hashlib.sha256(content1).hexdigest()
    sha2 = hashlib.sha256(content2).hexdigest()

    print(f"Generated Audit 7 Report:")
    print(f"Docs path:  {dest_docs}")
    print(f"Brain path: {dest_brain}")
    print(f"Byte count: {len(content1)} bytes (Docs), {len(content2)} bytes (Brain)")
    print(f"SHA-256 (Docs):  {sha1}")
    print(f"SHA-256 (Brain): {sha2}")

    if content1 == content2:
        print("PARITY VERIFICATION: 100.0% EXACT BYTE-FOR-BYTE EQUALITY CONFIRMED!")
    else:
        print("PARITY VERIFICATION FAILED: Mismatch between docs and brain copies!")
        sys.exit(1)

if __name__ == "__main__":
    main()
