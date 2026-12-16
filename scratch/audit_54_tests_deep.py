# audit_54_tests_deep.py
import ast
import os
import sys

WORKSPACE_DIR = os.path.abspath("agentops-platform")
test_files = [
    ("tests/db/test_schema_and_security.py", ["SCH", "TEN", "SEC"]),
    ("tests/db/test_claim_and_reconciliation.py", ["CLM", "REC"]),
    ("tests/db/orchestrate_concurrency_stress.py", ["CON"])
]

records = []
for rel_path, prefixes in test_files:
    full_path = os.path.join(WORKSPACE_DIR, rel_path.replace("/", os.sep))
    with open(full_path, "r", encoding="utf-8") as fp:
        source_lines = fp.readlines()
        tree = ast.parse("".join(source_lines))

    for node in tree.body:
        if isinstance(node, ast.FunctionDef) and node.name.startswith("test_"):
            # determine canonical ID from docstring or name
            doc = ast.get_docstring(node) or ""
            # find test ID
            test_id = "UNKNOWN"
            for p in prefixes:
                import re
                m = re.search(rf'TEST-({p}-\d+)', doc, re.I) or re.search(rf'({p}[-_]\d+)', node.name, re.I)
                if m:
                    test_id = f"TEST-{p}-{m.group(1).split('-')[-1].split('_')[-1].upper()}"
                    break
            
            start_line = node.lineno
            end_line = node.end_lineno
            
            # Analyze statements inside
            asserts = [n for n in ast.walk(node) if isinstance(n, ast.Assert)]
            fail_calls = [n for n in ast.walk(node) if isinstance(n, ast.Call) and getattr(n.func, 'attr', '') == 'fail']
            has_finally = any(isinstance(n, ast.Try) and len(n.finalbody) > 0 for n in ast.walk(node))
            
            # Extract SQL queries executed
            sql_queries = []
            for n in ast.walk(node):
                if isinstance(n, ast.Call) and getattr(n.func, 'attr', '') == 'execute':
                    if n.args and isinstance(n.args[0], ast.Constant) and isinstance(n.args[0].value, str):
                        sql_queries.append(n.args[0].value.strip()[:60])
            
            records.append({
                "test_id": test_id,
                "func_name": node.name,
                "file": rel_path,
                "lines": f"L{start_line}-L{end_line}",
                "doc": doc.splitlines()[0] if doc else "",
                "assert_count": len(asserts) + len(fail_calls),
                "has_finally": has_finally,
                "sql_sample": sql_queries[:3]
            })

print(f"Total test functions parsed: {len(records)}")
for r in records:
    print(f"{r['test_id']:15s} | {r['func_name']:55s} | {r['file']:35s} | {r['lines']:12s} | asserts: {r['assert_count']} | finally: {r['has_finally']}")
