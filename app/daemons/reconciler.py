"""
AgentOps Platform — Background SideEffectReconciler Daemon.
Architecture Version: V3.4.10 (FROZEN) | SQL Contract Revision 1.10 (FROZEN)
Master Specification: Section 5.3.4 Idempotency & Automated Side-Effect Reconciliation

Resolves ambiguous side effects (side_effect_status = 'UNKNOWN') resulting from network
timeouts, socket disconnects, or crashed workers by probing downstream status APIs.
Transitions task to COMMITTED (if external action occurred) or REJECTED (if not),
allowing safe task resumption without duplicate mutations.
"""

from dataclasses import dataclass
from enum import StrEnum
from typing import Callable, Dict, List, Optional
from uuid import UUID


class ReconciledStatus(StrEnum):
    COMMITTED = "COMMITTED"
    REJECTED = "REJECTED"
    STILL_UNKNOWN = "STILL_UNKNOWN"


@dataclass
class UnresolvedSideEffect:
    record_id: UUID
    tenant_id: str
    client_operation_id: str
    external_transaction_id: Optional[str]
    current_status: str = "UNKNOWN"
    resolution: Optional[ReconciledStatus] = None


class SideEffectReconciler:
    """
    Background worker reconciling ambiguous external mutations.
    """

    def __init__(
        self,
        downstream_probe_fn: Optional[Callable[[str, str], Optional[bool]]] = None,
    ) -> None:
        """
        downstream_probe_fn(tenant_id, client_op_id) -> True (committed), False (not executed), None (unreachable)
        """
        self._probe_fn = downstream_probe_fn or (lambda t, op: True)
        self._unresolved: List[UnresolvedSideEffect] = []

    def register_unresolved(self, effect: UnresolvedSideEffect) -> None:
        self._unresolved.append(effect)

    def reconcile_batch(self) -> Dict[str, int]:
        """
        Probe external APIs for all registered UNKNOWN side effects.
        """
        stats = {"committed": 0, "rejected": 0, "still_unknown": 0}

        for effect in self._unresolved:
            if effect.resolution is not None:
                continue

            try:
                outcome = self._probe_fn(effect.tenant_id, effect.client_operation_id)
                if outcome is True:
                    effect.resolution = ReconciledStatus.COMMITTED
                    effect.current_status = "COMMITTED"
                    stats["committed"] += 1
                elif outcome is False:
                    effect.resolution = ReconciledStatus.REJECTED
                    effect.current_status = "REJECTED"
                    stats["rejected"] += 1
                else:
                    effect.resolution = ReconciledStatus.STILL_UNKNOWN
                    stats["still_unknown"] += 1
            except Exception:
                effect.resolution = ReconciledStatus.STILL_UNKNOWN
                stats["still_unknown"] += 1

        return stats
