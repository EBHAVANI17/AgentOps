"""
AgentOps Platform — Disaster Recovery Sequence Rehydration Pipeline.
Architecture Version: V3.4.10 (FROZEN) | SQL Contract Revision 1.10 (FROZEN)
Master Specification: DAY5-CC-09 Contiguous S3 Sequence Rehydration & Gap Detection

Traverses all remote S3 object metadata, extracts [seq_start, seq_end] boundaries and SHA-256
checksums, and performs contiguous gap detection (seq_{i+1}.start == seq_i.end + 1).
Taking a naive maximum sequence number is strictly barred.
"""

from dataclasses import dataclass
from typing import List, Tuple

from app.audit.s3_anchor import S3MicroAnchorManifest


class SequenceGapDetectedError(Exception):
    """Raised when an unrecoverable sequence gap is detected in remote anchors."""
    pass


class SequenceOverlapDetectedError(Exception):
    """Raised when overlapping sequence ranges are detected in remote anchors."""
    pass


@dataclass
class RehydrationReport:
    total_anchors: int
    total_events: int
    min_sequence: int
    max_sequence: int
    contiguous: bool
    gaps: List[Tuple[int, int]]


class DisasterRecoveryRehydrationPipeline:
    """
    Validates complete, gapless continuity of archived WORM micro-anchors.
    """

    @classmethod
    def rehydrate_and_validate(
        cls, anchors: List[S3MicroAnchorManifest]
    ) -> RehydrationReport:
        """
        Validate contiguous boundary continuity across sorted anchors.
        Fails if any gap (seq_{i+1}.start != seq_i.end + 1) or overlap is discovered.
        """
        if not anchors:
            raise ValueError("No anchors provided for rehydration.")

        # Sort by seq_start ascending
        sorted_anchors = sorted(anchors, key=lambda a: a.seq_start)

        gaps: List[Tuple[int, int]] = []
        current_expected = sorted_anchors[0].seq_start
        total_events = 0

        for idx, anchor in enumerate(sorted_anchors):
            total_events += anchor.entry_count

            if anchor.seq_start > current_expected:
                gap = (current_expected, anchor.seq_start - 1)
                gaps.append(gap)
            elif anchor.seq_start < current_expected and idx > 0:
                raise SequenceOverlapDetectedError(
                    f"Sequence overlap detected: anchor '{anchor.anchor_id}' starts at {anchor.seq_start}, expected {current_expected}."
                )

            current_expected = anchor.seq_end + 1

        if gaps:
            raise SequenceGapDetectedError(
                f"DAY5-CC-09 Violation: Sequence gaps detected during S3 WORM rehydration: {gaps}. Naive max seq strictly barred."
            )

        return RehydrationReport(
            total_anchors=len(sorted_anchors),
            total_events=total_events,
            min_sequence=sorted_anchors[0].seq_start,
            max_sequence=sorted_anchors[-1].seq_end,
            contiguous=True,
            gaps=[],
        )
