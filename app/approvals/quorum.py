"""
AgentOps Platform — Multi-Signature Approval Quorum Engine.
Architecture Version: V3.4.10 (FROZEN) | SQL Contract Revision 1.10 (FROZEN)
Master Specification: ADV-40-04 Multi-Party Approval Quorums & Atomic CAS Nonces

Enforces multi-approver quorum thresholds (M-of-N) and single-use atomic nonces.
"""

import threading
from dataclasses import dataclass, field
from enum import StrEnum
from typing import Dict, List, Optional, Set
from uuid import UUID


class ApprovalQuorumStatus(StrEnum):
    PENDING = "PENDING"
    APPROVED = "APPROVED"
    REJECTED = "REJECTED"
    EXPIRED = "EXPIRED"


@dataclass
class QuorumApprovalRequest:
    approval_id: UUID
    tenant_id: str
    tool_name: str
    tool_version: str
    risk_tier: str
    args_digest: str
    nonce: str
    required_quorum: int = 2
    signatures: Dict[str, str] = field(default_factory=dict)  # approver_id -> signature
    status: ApprovalQuorumStatus = ApprovalQuorumStatus.PENDING
    rejected_by: Optional[str] = None


class ApprovalQuorumService:
    """
    Manages multi-signature approvals with thread-safe atomic CAS nonce consumption.
    """

    def __init__(self) -> None:
        self._approvals: Dict[UUID, QuorumApprovalRequest] = {}
        self._consumed_nonces: Set[str] = set()
        self._lock = threading.Lock()

    def create_request(
        self,
        approval_id: UUID,
        tenant_id: str,
        tool_name: str,
        tool_version: str,
        risk_tier: str,
        args_digest: str,
        nonce: str,
        required_quorum: int = 2,
    ) -> QuorumApprovalRequest:
        with self._lock:
            if nonce in self._consumed_nonces:
                raise ValueError(f"Approval nonce '{nonce}' is already consumed.")

            req = QuorumApprovalRequest(
                approval_id=approval_id,
                tenant_id=tenant_id,
                tool_name=tool_name,
                tool_version=tool_version,
                risk_tier=risk_tier,
                args_digest=args_digest,
                nonce=nonce,
                required_quorum=required_quorum,
            )
            self._approvals[approval_id] = req
            return req

    def submit_signature(
        self,
        approval_id: UUID,
        approver_id: str,
        signature: str,
    ) -> QuorumApprovalRequest:
        """
        Record signature from an approver.
        Atomic CAS transitions to APPROVED once required quorum is achieved.
        """
        with self._lock:
            req = self._approvals.get(approval_id)
            if not req:
                raise KeyError(f"Approval request '{approval_id}' not found.")

            if req.status != ApprovalQuorumStatus.PENDING:
                raise ValueError(f"Approval is no longer pending; current status: {req.status}")

            if approver_id in req.signatures:
                raise ValueError(f"Approver '{approver_id}' has already submitted a signature for this request.")

            req.signatures[approver_id] = signature

            # Check if quorum threshold reached
            if len(req.signatures) >= req.required_quorum:
                # Atomic CAS consume nonce
                if req.nonce in self._consumed_nonces:
                    req.status = ApprovalQuorumStatus.REJECTED
                    raise ValueError(f"Approval nonce '{req.nonce}' was concurrently consumed.")

                self._consumed_nonces.add(req.nonce)
                req.status = ApprovalQuorumStatus.APPROVED

            return req

    def reject(self, approval_id: UUID, approver_id: str) -> QuorumApprovalRequest:
        """One reviewer saying no ends the request: a veto, not a vote."""
        with self._lock:
            req = self._approvals.get(approval_id)
            if not req:
                raise KeyError(f"Approval request '{approval_id}' not found.")
            if req.status != ApprovalQuorumStatus.PENDING:
                raise ValueError(f"Approval is no longer pending; current status: {req.status}")
            req.status = ApprovalQuorumStatus.REJECTED
            req.rejected_by = approver_id
            # Burn the nonce so the request can never be approved later.
            self._consumed_nonces.add(req.nonce)
            return req
