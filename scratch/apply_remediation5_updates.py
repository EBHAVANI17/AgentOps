import re
import os
import hashlib

contract_path = r"c:\Users\Bhavani\Agent Op\agentops-platform\docs\PHASE_2_5_V3_4_10_CORRECTED_SQL_CONTRACT.md"
with open(contract_path, "r", encoding="utf-8") as f:
    sql = f.read()

# 1. Update Section 5.9: Remove dead partial index
old_sec59 = """-- 5.9 Canonical Partial Indexes for Queue Operations & Reconciliation (AUDIT4-04)
CREATE INDEX IF NOT EXISTS idx_approval_outbox_queue
    ON public.approval_outbox (created_at, tenant_id, approval_id)
    WHERE status = 'pending_claim';

CREATE INDEX IF NOT EXISTS idx_operator_reconciliation_unresolved
    ON public.operator_reconciliation_records (tenant_id, created_at)
    WHERE resolution_decision = 'pending_manual_investigation';"""

new_sec59 = """-- 5.9 Canonical Partial Indexes for Queue Operations (AUDIT4-04, AUDIT5-01)
CREATE INDEX IF NOT EXISTS idx_approval_outbox_queue
    ON public.approval_outbox (created_at, tenant_id, approval_id)
    WHERE status = 'pending_claim';"""

assert old_sec59 in sql, "old_sec59 not found in SQL contract"
sql = sql.replace(old_sec59, new_sec59)
print("Section 5.9 updated.")

# 2. Update Section 13: Two-Stage Queue Claim Protocol in claim_approval_for_dispatch
old_claim_step3 = """            -- Step 3.1: Candidate Selection with SKIP LOCKED (Level 3 Outbox)
            -- Evaluates under rls_approval_outbox_queue_read (SELECT only, scoped to agentops_queue_admin)
            SELECT * INTO v_outbox
            FROM public.approval_outbox o
            WHERE o.status = 'pending_claim'
              AND (p_worker_capability IS NULL OR o.provider_capability_class = p_worker_capability)
              AND (
                  (o.provider_capability_class = 'class_c' AND o.dispatch_attempt = 0)
                  OR
                  (o.provider_capability_class IN ('class_a', 'class_b') AND o.dispatch_attempt < 3)
              )
              AND (v_excluded_outbox_ids = '{}' OR o.outbox_id != ALL(v_excluded_outbox_ids))
            ORDER BY
                CASE
                    WHEN o.provider_capability_class = 'class_c' AND o.created_at < (v_selection_time - INTERVAL '120 seconds') THEN 1
                    WHEN o.provider_capability_class = 'class_c' THEN 2
                    WHEN o.provider_capability_class IN ('class_a', 'class_b') AND o.created_at < (v_selection_time - INTERVAL '120 seconds') THEN 3
                    ELSE 4
                END ASC,
                COALESCE(o.claim_lease_expires_at, o.created_at) ASC,
                o.created_at ASC,
                o.tenant_id ASC,
                o.approval_id ASC
            LIMIT 1
            FOR UPDATE SKIP LOCKED;

            -- If no eligible candidate found, restore prior GUC and return empty cleanly (0 locks held)
            IF NOT FOUND THEN
                IF v_prior_tenant IS NULL OR v_prior_tenant = '' THEN
                    PERFORM set_config('agentops.authenticated_tenant', '', true);
                ELSE
                    PERFORM set_config('agentops.authenticated_tenant', v_prior_tenant, true);
                END IF;
                RETURN;
            END IF;

            v_tenant_id := v_outbox.tenant_id;
            -- Step 3.1b: Bind transaction-local tenant context for downstream queries (AUDIT-REV110-02)
            PERFORM set_config('agentops.authenticated_tenant', v_tenant_id, true);

            -- Step 3.2: Non-Blocking Parent Approval Lock (Level 2 with NOWAIT)
            SELECT * INTO v_approval
            FROM public.approvals
            WHERE approval_id = v_outbox.approval_id
              AND tenant_id = v_tenant_id
            FOR UPDATE NOWAIT;"""

new_claim_step3 = """            -- Step 3.1: Candidate Discovery without Lock (Level 3 Outbox) (REM5-CRIT)
            -- Evaluates under rls_approval_outbox_queue_read (SELECT only, scoped to agentops_queue_admin)
            -- Discovers top eligible candidate across tenants without triggering UPDATE RLS policies
            SELECT * INTO v_outbox
            FROM public.approval_outbox o
            WHERE o.status = 'pending_claim'
              AND (p_worker_capability IS NULL OR o.provider_capability_class = p_worker_capability)
              AND (
                  (o.provider_capability_class = 'class_c' AND o.dispatch_attempt = 0)
                  OR
                  (o.provider_capability_class IN ('class_a', 'class_b') AND o.dispatch_attempt < 3)
              )
              AND (v_excluded_outbox_ids = '{}' OR o.outbox_id != ALL(v_excluded_outbox_ids))
            ORDER BY
                CASE
                    WHEN o.provider_capability_class = 'class_c' AND o.created_at < (v_selection_time - INTERVAL '120 seconds') THEN 1
                    WHEN o.provider_capability_class = 'class_c' THEN 2
                    WHEN o.provider_capability_class IN ('class_a', 'class_b') AND o.created_at < (v_selection_time - INTERVAL '120 seconds') THEN 3
                    ELSE 4
                END ASC,
                COALESCE(o.claim_lease_expires_at, o.created_at) ASC,
                o.created_at ASC,
                o.tenant_id ASC,
                o.approval_id ASC
            LIMIT 1;

            -- If no eligible candidate found, restore prior GUC and return empty cleanly (0 locks held)
            IF NOT FOUND THEN
                IF v_prior_tenant IS NULL OR v_prior_tenant = '' THEN
                    PERFORM set_config('agentops.authenticated_tenant', '', true);
                ELSE
                    PERFORM set_config('agentops.authenticated_tenant', v_prior_tenant, true);
                END IF;
                RETURN;
            END IF;

            v_tenant_id := v_outbox.tenant_id;
            -- Step 3.1b: Bind transaction-local tenant context for candidate row locking and state transitions (AUDIT-REV110-02, REM5-CRIT)
            PERFORM set_config('agentops.authenticated_tenant', v_tenant_id, true);

            -- Step 3.2: Non-Blocking Parent Approval Lock (Level 2 with NOWAIT)
            -- Strictly adheres to canonical monotonic lock order (L2 Approvals before L3 Outbox) under authenticated tenant
            SELECT * INTO v_approval
            FROM public.approvals
            WHERE approval_id = v_outbox.approval_id
              AND tenant_id = v_tenant_id
            FOR UPDATE NOWAIT;"""

assert old_claim_step3 in sql, "old_claim_step3 not found in SQL contract"
sql = sql.replace(old_claim_step3, new_claim_step3)
print("Section 13 claim Step 3 updated.")

# Also add Step 3.3b: Non-Blocking Outbox Row Lock (Level 3 with NOWAIT)
old_claim_step3_tail = """                -- Restore prior GUC before exit (AUDIT3-02)
                IF v_prior_tenant IS NULL OR v_prior_tenant = '' THEN
                    PERFORM set_config('agentops.authenticated_tenant', '', true);
                ELSE
                    PERFORM set_config('agentops.authenticated_tenant', v_prior_tenant, true);
                END IF;
                RETURN;
            END IF;

            -- Step 3.4: Non-Blocking Worker Assignment"""

new_claim_step3_tail = """                -- Restore prior GUC before exit (AUDIT3-02)
                IF v_prior_tenant IS NULL OR v_prior_tenant = '' THEN
                    PERFORM set_config('agentops.authenticated_tenant', '', true);
                ELSE
                    PERFORM set_config('agentops.authenticated_tenant', v_prior_tenant, true);
                END IF;
                RETURN;
            END IF;

            -- Step 3.3b: Non-Blocking Level 3 Outbox Row Lock & State Verification (FOR UPDATE NOWAIT) (REM5-CRIT)
            -- Locks candidate outbox row under authenticated tenant context (RLS tenant isolation evaluates TRUE)
            SELECT * INTO v_outbox
            FROM public.approval_outbox o
            WHERE o.outbox_id = v_outbox.outbox_id
              AND o.tenant_id = v_tenant_id
              AND o.status = 'pending_claim'
            FOR UPDATE NOWAIT;

            IF NOT FOUND THEN
                -- Candidate status changed or claimed concurrently; exclude candidate from loop
                v_excluded_outbox_ids := array_append(v_excluded_outbox_ids, v_outbox.outbox_id);
                -- Restore prior tenant context before next loop attempt
                IF v_prior_tenant IS NULL OR v_prior_tenant = '' THEN
                    PERFORM set_config('agentops.authenticated_tenant', '', true);
                ELSE
                    PERFORM set_config('agentops.authenticated_tenant', v_prior_tenant, true);
                END IF;
                CONTINUE;
            END IF;

            -- Step 3.4: Non-Blocking Worker Assignment"""

assert old_claim_step3_tail in sql, "old_claim_step3_tail not found in SQL contract"
sql = sql.replace(old_claim_step3_tail, new_claim_step3_tail)
print("Section 13 claim Step 3.3b added.")

with open(contract_path, "w", encoding="utf-8") as f:
    f.write(sql)

print("Contract updated on disk.")
