"""
AgentOps Platform — Process Watchdog & Two-Phase Termination Supervisor.
Architecture Version: V3.4.10 (FROZEN) | SQL Contract Revision 1.10 (FROZEN)
Master Specification: ADR-03 / ADR-08 Execution Deadlines & Watchdog Containment

Enforces strict execution deadlines (default 30 seconds).
Implements cooperative two-phase termination:
1. Issue graceful termination (SIGTERM / cooperative cancel)
2. Wait grace period (default 5 seconds)
3. Escalate to uncooperative forced termination (SIGKILL / TerminateJobObject)
"""

import logging
import threading
import time
from dataclasses import dataclass
from typing import Callable, Optional

logger = logging.getLogger("agentops.watchdog")


@dataclass
class WatchdogResult:
    timed_out: bool
    escalated_to_kill: bool
    duration_seconds: float
    error_message: Optional[str] = None


class ProcessWatchdog:
    """
    Watches process or function execution, escalating to forced kill upon deadline expiration.
    """

    def __init__(
        self,
        deadline_seconds: float = 30.0,
        grace_period_seconds: float = 5.0,
        on_graceful_terminate: Optional[Callable[[], None]] = None,
        on_force_kill: Optional[Callable[[], None]] = None,
    ) -> None:
        self.deadline_seconds = deadline_seconds
        self.grace_period_seconds = grace_period_seconds
        self.on_graceful_terminate = on_graceful_terminate
        self.on_force_kill = on_force_kill
        self._timer: Optional[threading.Timer] = None
        self._kill_timer: Optional[threading.Timer] = None
        self._timed_out = False
        self._escalated = False
        self._lock = threading.Lock()

    def start(self) -> None:
        """Start the watchdog countdown."""
        with self._lock:
            self._timer = threading.Timer(self.deadline_seconds, self._handle_deadline_expired)
            self._timer.daemon = True
            self._timer.start()

    def cancel(self) -> None:
        """Cancel watchdog timers on normal completion."""
        with self._lock:
            if self._timer:
                self._timer.cancel()
            if self._kill_timer:
                self._kill_timer.cancel()

    def _handle_deadline_expired(self) -> None:
        with self._lock:
            self._timed_out = True
            if self.on_graceful_terminate:
                try:
                    self.on_graceful_terminate()
                except Exception:
                    logger.warning("Watchdog graceful-terminate callback failed.", exc_info=True)

            # Schedule escalated SIGKILL after grace period
            self._kill_timer = threading.Timer(self.grace_period_seconds, self._handle_grace_expired)
            self._kill_timer.daemon = True
            self._kill_timer.start()

    def _handle_grace_expired(self) -> None:
        with self._lock:
            self._escalated = True
            if self.on_force_kill:
                try:
                    self.on_force_kill()
                except Exception:
                    logger.error("Watchdog force-kill callback failed.", exc_info=True)

    @property
    def has_timed_out(self) -> bool:
        return self._timed_out

    @property
    def has_escalated_to_kill(self) -> bool:
        return self._escalated
