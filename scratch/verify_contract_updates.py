with open(r'c:\Users\Bhavani\Agent Op\agentops-platform\docs\PHASE_2_5_V3_4_10_REVISION_1_7_CORRECTED_SQL_CONTRACT.md', 'r', encoding='utf-8') as f:
    text = f.read()

checks = [
    ("chk_approval_status in DDL", "CONSTRAINT chk_approval_status CHECK" in text),
    ("chk_outbox_status in DDL", "CONSTRAINT chk_outbox_status CHECK" in text),
    ("chk_reconciliation_event_type in DDL", "CONSTRAINT chk_reconciliation_event_type CHECK" in text),
    ("chk_resolution_decision in DDL", "CONSTRAINT chk_resolution_decision CHECK" in text),
    ("uq_outbox_approval in DDL", "CONSTRAINT uq_outbox_approval UNIQUE (tenant_id, approval_id)" in text),
    ("fk_outbox_composite in DDL", "CONSTRAINT fk_outbox_composite FOREIGN KEY (tenant_id, approval_id)" in text),
    ("uq_results_execution in DDL", "CONSTRAINT uq_results_execution UNIQUE (tenant_id, execution_id)" in text),
    ("reconcile L2 before L3", text.find("Lock Order Level 2: Acquire parent Approval row lock FIRST") < text.find("Lock Order Level 3: Acquire child Outbox row lock SECOND")),
    ("reconcile worker assignment status = 'active'", "WHERE approval_id = r.approval_id\n              AND tenant_id = r.tenant_id\n              AND status = 'active'" in text),
    ("reconcile grant to scheduler", "GRANT EXECUTE ON FUNCTION public.reconcile_expired_class_c_outbox(INTEGER) TO agentops_scheduler" in text),
    ("claim candidate discovery LIMIT 100", "LIMIT 100\n    LOOP" in text),
    ("claim missing assignment updates approvals to failed", "UPDATE public.approvals\n                SET status = 'failed',\n                    updated_at = clock_timestamp()\n                WHERE approval_id = v_outbox.approval_id" in text),
    ("is_active not in reconcile", "is_active" not in text)
]

all_passed = True
for name, passed in checks:
    status = "PASS" if passed else "FAIL"
    print(f"[{status}] {name}")
    if not passed:
        all_passed = False

if all_passed:
    print("\nALL REVISION 1.7 CONTRACT VALIDATION CHECKS PASSED!")
else:
    print("\nSOME CHECKS FAILED!")
