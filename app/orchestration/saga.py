"""
AgentOps Platform — Distributed Saga Orchestration & Compensation Engine.
Architecture Version: V3.4.10 (FROZEN) | SQL Contract Revision 1.10 (FROZEN)
Master Specification: ADR-08 Distributed Saga Compensations & Reversals

Executes forward transaction steps and coordinates reverse-topological compensations
upon workflow failure or operator cancellation.
"""

from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any, Callable, Dict, List, Optional
import time


class SagaStatus(StrEnum):
    PENDING = "PENDING"
    RUNNING = "RUNNING"
    COMPLETED = "COMPLETED"
    COMPENSATING = "COMPENSATING"
    COMPENSATED = "COMPENSATED"
    FAILED_COMPENSATION = "FAILED_COMPENSATION"


@dataclass
class SagaStep:
    step_id: str
    action: Callable[[], Any]
    compensate: Callable[[], Any]
    executed: bool = False
    compensated: bool = False
    result: Optional[Any] = None
    error: Optional[str] = None


class SagaCoordinator:
    """
    Coordinates multi-step distributed operations with rollback compensations.
    """

    def __init__(self, saga_id: str) -> None:
        self.saga_id = saga_id
        self.steps: List[SagaStep] = []
        self.status = SagaStatus.PENDING

    def add_step(self, step: SagaStep) -> None:
        self.steps.append(step)

    def execute(self) -> bool:
        """
        Execute forward steps in order.
        If any step fails, triggers compensate() in reverse order.
        """
        self.status = SagaStatus.RUNNING
        for step in self.steps:
            try:
                step.result = step.action()
                step.executed = True
            except Exception as e:
                step.error = str(e)
                self.rollback()
                return False

        self.status = SagaStatus.COMPLETED
        return True

    def rollback(self) -> bool:
        """
        Execute compensations for all executed steps in reverse order.
        """
        self.status = SagaStatus.COMPENSATING
        all_compensated = True

        for step in reversed(self.steps):
            if step.executed and not step.compensated:
                try:
                    step.compensate()
                    step.compensated = True
                except Exception as comp_err:
                    step.error = f"Compensation error: {comp_err}"
                    all_compensated = False

        self.status = SagaStatus.COMPENSATED if all_compensated else SagaStatus.FAILED_COMPENSATION
        return all_compensated
