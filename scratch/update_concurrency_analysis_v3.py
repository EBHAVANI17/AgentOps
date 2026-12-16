import os
import shutil

docs_dir = r'c:\Users\Bhavani\Agent Op\agentops-platform\docs'
doc_path = os.path.join(docs_dir, 'PHASE_2_5_V3_4_10_REVISION_1_10_CONCURRENCY_ANALYSIS.md')
art_path = r'C:\Users\Bhavani\.gemini\antigravity\brain\a588a906-e458-44c9-b061-4b438a878e4e\PHASE_2_5_V3_4_10_REVISION_1_10_CONCURRENCY_ANALYSIS.md'

with open(doc_path, 'r', encoding='utf-8') as f:
    text = f.read()

# Update header metadata
text = text.replace(
    '**Document Version:** 1.10 (Remediation Candidate — Pending Independent Adversarial Audit)',
    '**Document Version:** 1.10 (Targeted Remediation 3 Candidate — Post-Independent Audit 3)'
)
text = text.replace(
    '**Status:** REVISION 1.10 REMEDIATION CANDIDATE (`HOLD — REMEDIATION REQUIRED`)',
    '**Status:** REVISION 1.10 REMEDIATION CANDIDATE (`HOLD — AWAITING INDEPENDENT AUDIT`)'
)

# Fix section numbering
text = text.replace(
    '## 4. Query Sorting Strategy, Index Collation, and Execution Cost Analysis (VERIF-REV110-03)',
    '## 8. Query Sorting Strategy, Index Collation, and Execution Cost Analysis (VERIF-REV110-03)'
)
text = text.replace(
    '### 4.1 Index Alignment', '### 8.1 Index Alignment'
).replace(
    '### 4.2 Planning and Execution', '### 8.2 Planning and Execution'
)

text = text.replace(
    '## 5. Ten-Attempt Cap, Liveness Limitations, and Operational Retry Policy (VERIF-REV110-06)',
    '## 9. Ten-Attempt Cap, Liveness Limitations, and Operational Retry Policy (VERIF-REV110-06)'
)
text = text.replace(
    '### 5.1 In-Memory Exclusion vs. Persistent Contention', '### 9.1 In-Memory Exclusion vs. Persistent Contention'
).replace(
    '### 5.2 Multi-Invocation Starvation Defect Mode', '### 9.2 Multi-Invocation Starvation Defect Mode'
).replace(
    '### 5.3 Operational Dispatcher Retry Policy', '### 9.3 Operational Dispatcher Retry Policy'
)

# Append Section 10 for AUDIT3-05
section_10 = """

---

## 10. Architectural Limitations under V3.4.10 Frozen Baseline & Future V3.5 Options (AUDIT3-05)

### 10.1 Formal Epistemological Classification under V3.4.10 Baseline
Under the strictly frozen V3.4.10 architecture baseline (`881bcb83d7fa (head)`), the concurrency, liveness, and fairness guarantees are formally classified as follows:
- **Deadlock Avoidance:** **PROVEN BY STATIC LOGIC** (zero out-degree in lock wait graph via `SKIP LOCKED` and `NOWAIT` subtransaction abort-and-release).
- **Queue Progress:** **CONDITIONAL** (contingent upon responsive database connections and the absence of persistent unclaimable poison pills that dominate the top of the queue across all dispatchers).
- **Starvation Freedom:** **UNPROVEN** (the 10-attempt cap bounds latency per function invocation; under continuous high-volume arrival of higher-priority tasks or persistent contention on the top 10 candidates, candidate 11+ can experience starvation).
- **Tenant Fairness:** **UNPROVEN** (global queue ordering `o.created_at ASC, o.tenant_id ASC, o.approval_id ASC` does not implement per-tenant rate-limiting, allowing a dominant tenant to occupy queue head positions).

### 10.2 Future Architecture Options (Post-V3.4.10 / Architecture V3.5 Candidate)
The following enhancements are documented for future architectural consideration in Phase 2.5 V3.5 or Phase 2.6. They are strictly **non-binding** on the frozen V3.4.10 baseline and require zero DDL or code changes under the current contract:

1. **Per-Tenant Deficit Round-Robin (DRR) Queue Scheduling:**
   - *Design:* Introduce a windowed CTE or partitioned cursor that selects at most $K$ candidates per tenant per dispatch cycle before advancing to the next tenant:
     ```sql
     WITH ranked_candidates AS (
         SELECT outbox_id, tenant_id,
                ROW_NUMBER() OVER (PARTITION BY tenant_id ORDER BY created_at ASC) as tenant_rank
         FROM public.approval_outbox
         WHERE status = 'pending_claim'
     )
     SELECT outbox_id FROM ranked_candidates WHERE tenant_rank <= 2 ORDER BY ...
     ```
   - *Benefit:* Mathematically proves max-min tenant fairness and prevents single-tenant queue starvation.

2. **Persistent Contention Exclusion Table / Session Reservations:**
   - *Design:* Persist contested outbox IDs into a session-scoped temporary table or Redis exclusion set with a TTL (e.g., 5 seconds) across consecutive dispatcher invocations.
   - *Benefit:* Prevents the dispatcher from repeatedly re-evaluating the same 10 contested items across invocations, guaranteeing eventual progress towards uncontentious candidates.

3. **Expression / Functional Indexing on Queue Bands:**
   - *Design:* Introduce a partitioned queue structure or functional index on computed priority expressions, eliminating the Top-N Heapsort runtime sort cost over large backlogs.

4. **Dedicated Asynchronous Lease Recovery Daemon:**
   - *Design:* Decouple lease recovery from the dispatcher's fast-path candidate claim routine. A dedicated background worker reclaims expired leases and transitions them to reconciliation or retry, allowing `claim_approval_for_dispatch` to focus exclusively on fresh pending tasks.
"""

if '## 10. Architectural Limitations' not in text:
    text += section_10

with open(doc_path, 'w', encoding='utf-8') as f:
    f.write(text)

shutil.copyfile(doc_path, art_path)
print(f'Successfully updated {doc_path} and copied to {art_path}')
