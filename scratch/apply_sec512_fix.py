import os

arch_path = r"agentops-platform\docs\AGENTOPS_AUTHORITATIVE_ENTERPRISE_MASTER_ARCHITECTURE.md"
with open(arch_path, "r", encoding="utf-8") as f:
    text = f.read()

pos_start = text.find("  3. *Post-Disaster Daemon Recovery (DAY5-CC-09):*")
pos_end = text.find("  4. *AnchorReceipt Persistence & Location:*")

if pos_start != -1 and pos_end != -1:
    old_block = text[pos_start:pos_end]
    new_block = """  3. *Post-Disaster Daemon Recovery & Explicit Loss Boundary (DAY5-CC-09):* When a replacement host is provisioned, the audit collector daemon executes full sequence rehydration from remote S3 Object Lock metadata:
     - It invokes `ListObjectsV2` across the S3 bucket and extracts the `[seq_start, seq_end]` sequence boundaries and `x-amz-checksum-sha256` from each object's user metadata.
     - It executes sequence-gap detection ($seq_{i+1}.\\text{start} == seq_i.\\text{end} + 1$) and duplicate-object detection across the entire historical range.
     - *Explicit Audit Loss Boundary Declaration:* If the highest finalized remote S3 segment ends at sequence $N$, and the local host NVMe volume was destroyed, $N$ is established as the highest recoverable anchored sequence. The system **CANNOT** prove no events were generated after $N$ prior to host crash. Therefore, the daemon:
       a) Emits an immutable tombstone record `AUDIT_UNRECOVERABLE_INTERVAL_DECLARED(loss_window_start_seq=N+1, declared_at=CLOCK_TIMESTAMP())` anchored to S3.
       b) Never silently reuses sequence numbers; new sequences resume strictly at $N+1$ (or after the recorded loss window).
       c) Requires an explicit, cryptographically signed recovery decision by the platform security officer before resuming normal audit generation.
       d) Distinguishes verified historical continuity from an acknowledged, auditable gap in all verification reports.
     - *Cryptographic Chain Authenticity Binding:* Remote S3 metadata alone does not constitute proof of authenticity. True regulatory non-repudiation ties together:
       1. AWS S3 Object Lock (Compliance Mode) preserving raw segment files.
       2. Exact SHA-256 payload checksum in S3 metadata (`x-amz-checksum-sha256`).
       3. Internal event Merkle tree root $R_{batch}$ recalculating from all events in the segment.
       4. Sequential hash link binding `prev_batch_hash` to the preceding batch.
       5. External RFC 3161 Timestamp Authority (TSA) signed token bundle verifiable against trusted public roots.
     - Only after contiguous sequence verification and loss-boundary logging are completed does the daemon initialize the sequence counter at verified $N+1$.\n"""
    text = text[:pos_start] + new_block + text[pos_end:]
    with open(arch_path, "w", encoding="utf-8") as f:
        f.write(text)
    print("SUCCESS: Updated Section 5.12.2 Disaster Recovery & Audit Loss Boundary")
else:
    print(f"FAILED: pos_start={pos_start}, pos_end={pos_end}")
