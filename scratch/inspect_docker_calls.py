from pathlib import Path
import re

p = Path(r"c:\Users\Bhavani\Agent Op\agentops-platform\tests\run_test_harness.py")
lines = p.read_text(encoding="utf-8").splitlines()

print(f"Total lines: {len(lines)}")
for idx, line in enumerate(lines, 1):
    if "run_bounded_process(" in line or '["docker"' in line or "['docker'" in line or 'runner_func(' in line:
        print(f"L{idx:4d}: {line.strip()}")
