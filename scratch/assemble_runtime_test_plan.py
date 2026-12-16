# assemble_runtime_test_plan.py
import sys, os, hashlib

sys.path.insert(0, os.path.abspath(os.path.dirname(__file__)))

from test_plan_part1 import get_test_plan_part1
from test_plan_part2 import get_test_plan_part2

def main():
    p1 = get_test_plan_part1()
    p2 = get_test_plan_part2()

    full_plan = p1 + "\n\n" + p2 + "\n"

    dest_docs = os.path.abspath("agentops-platform/docs/PHASE_2_5_V3_4_10_REVISION_1_10_POST_AUDIT_8_RUNTIME_TEST_PLAN.md")
    dest_brain = os.path.abspath("C:/Users/Bhavani/.gemini/antigravity/brain/a588a906-e458-44c9-b061-4b438a878e4e/PHASE_2_5_V3_4_10_REVISION_1_10_POST_AUDIT_8_RUNTIME_TEST_PLAN.md")

    # Write to docs
    with open(dest_docs, "w", encoding="utf-8") as f:
        f.write(full_plan)

    # Write to brain
    with open(dest_brain, "w", encoding="utf-8") as f:
        f.write(full_plan)

    # Verify
    content1 = open(dest_docs, "rb").read()
    content2 = open(dest_brain, "rb").read()

    sha1 = hashlib.sha256(content1).hexdigest()
    sha2 = hashlib.sha256(content2).hexdigest()

    print("Generated Post-Audit-8 Runtime Test Plan:")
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
