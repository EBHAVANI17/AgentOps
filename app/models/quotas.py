"""
AgentOps Platform — Token Rate Limiter & Tenant Quota Manager.
Architecture Version: V3.4.10 (FROZEN) | SQL Contract Revision 1.10 (FROZEN)

Manages sliding-window token buckets and tenant rate limits to prevent denial-of-service
and financial budget overrun across tenants.

When AGENTOPS_GUARD_DURABLE is on/auto, the shared manager also persists buckets in
public.tenant_quota_buckets so restarts and multiple API servers share remaining budget.
Isolated eval managers stay memory-only.
"""

from __future__ import annotations

import logging
import os
import threading
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Dict, Optional

logger = logging.getLogger("agentops.quotas")


class QuotaExceededError(Exception):
    """Raised when tenant exceeds token or request rate limits."""
    pass


@dataclass
class TokenBucket:
    capacity: int
    fill_rate_per_sec: float
    current_tokens: float
    last_update: float


def durable_mode() -> str:
    mode = os.getenv("AGENTOPS_GUARD_DURABLE", "auto").strip().lower()
    if mode in {"off", "false", "0", "no", "memory"}:
        return "off"
    if mode in {"on", "true", "1", "yes", "postgres"}:
        return "on"
    return "auto"


def _auto_enabled() -> bool:
    return bool(os.getenv("AGENTOPS_DB_RUNTIME_PASSWORD", "").strip())


class TenantQuotaManager:
    """
    Token bucket rate limiter for tenants.

    Memory is always used for the hot path. When durable=True and Postgres is
    available, consume_tokens also atomically updates public.tenant_quota_buckets.
    """

    def __init__(
        self,
        default_capacity: int = 100_000,
        default_fill_rate: float = 1_000.0,
        *,
        durable: bool = False,
    ) -> None:
        self.default_capacity = default_capacity
        self.default_fill_rate = default_fill_rate
        self.durable = durable
        self._buckets: Dict[str, TokenBucket] = {}
        self._lock = threading.Lock()
        self._persistent_ready: Optional[bool] = None
        self._persistent_lock = threading.Lock()

    def _ensure_persistent(self) -> bool:
        if not self.durable:
            return False
        mode = durable_mode()
        if mode == "off":
            return False
        if mode == "auto" and not _auto_enabled():
            return False
        with self._persistent_lock:
            if self._persistent_ready is not None:
                return self._persistent_ready
            try:
                from app.db.session import get_default_session_factory
                import sqlalchemy as sa

                session = get_default_session_factory()()
                try:
                    with session.begin():
                        session.execute(sa.text("SELECT 1 FROM public.tenant_quota_buckets WHERE false"))
                finally:
                    session.close()
                self._persistent_ready = True
                logger.info("tenant quota durability enabled (postgres)")
            except Exception as exc:  # noqa: BLE001
                if mode == "on":
                    logger.exception("AGENTOPS_GUARD_DURABLE=on but quota store failed to init")
                    raise
                logger.warning("quota durable store unavailable; memory only: %s", exc)
                self._persistent_ready = False
            return bool(self._persistent_ready)

    def _consume_memory(self, tenant_id: str, tokens: int) -> bool:
        now = time.time()
        if tenant_id not in self._buckets:
            self._buckets[tenant_id] = TokenBucket(
                capacity=self.default_capacity,
                fill_rate_per_sec=self.default_fill_rate,
                current_tokens=float(self.default_capacity),
                last_update=now,
            )

        bucket = self._buckets[tenant_id]
        elapsed = now - bucket.last_update
        bucket.current_tokens = min(
            bucket.capacity, bucket.current_tokens + elapsed * bucket.fill_rate_per_sec
        )
        bucket.last_update = now

        if bucket.current_tokens < tokens:
            raise QuotaExceededError(
                f"Tenant '{tenant_id}' quota exceeded: requested {tokens} tokens, "
                f"available {int(bucket.current_tokens)}"
            )

        bucket.current_tokens -= tokens
        return True

    def _consume_persistent(self, tenant_id: str, tokens: int) -> bool:
        import sqlalchemy as sa

        from app.db.session import tenant_session
        from app.db.session import get_default_session_factory

        now = datetime.now(timezone.utc)
        with tenant_session(tenant_id, session_factory=get_default_session_factory()) as session:
            row = session.execute(
                sa.text(
                    """
                    SELECT capacity, fill_rate_per_sec, current_tokens, last_update
                    FROM public.tenant_quota_buckets
                    WHERE tenant_id = :t
                    FOR UPDATE
                    """
                ),
                {"t": tenant_id},
            ).mappings().one_or_none()

            if row is None:
                capacity = self.default_capacity
                fill_rate = self.default_fill_rate
                current = float(self.default_capacity)
                last_update = now
                session.execute(
                    sa.text(
                        """
                        INSERT INTO public.tenant_quota_buckets (
                            tenant_id, capacity, fill_rate_per_sec, current_tokens, last_update, updated_at
                        ) VALUES (:t, :cap, :fill, :cur, :lu, :now)
                        ON CONFLICT (tenant_id) DO NOTHING
                        """
                    ),
                    {
                        "t": tenant_id,
                        "cap": capacity,
                        "fill": fill_rate,
                        "cur": current,
                        "lu": last_update,
                        "now": now,
                    },
                )
                row = session.execute(
                    sa.text(
                        """
                        SELECT capacity, fill_rate_per_sec, current_tokens, last_update
                        FROM public.tenant_quota_buckets
                        WHERE tenant_id = :t
                        FOR UPDATE
                        """
                    ),
                    {"t": tenant_id},
                ).mappings().one()

            capacity = int(row["capacity"])
            fill_rate = float(row["fill_rate_per_sec"])
            current = float(row["current_tokens"])
            last_update = row["last_update"]
            if isinstance(last_update, datetime):
                last_ts = last_update.timestamp() if last_update.tzinfo else last_update.replace(tzinfo=timezone.utc).timestamp()
            else:
                last_ts = now.timestamp()

            elapsed = max(0.0, now.timestamp() - last_ts)
            current = min(capacity, current + elapsed * fill_rate)
            if current < tokens:
                # Persist replenished balance even on deny so clocks stay honest.
                session.execute(
                    sa.text(
                        """
                        UPDATE public.tenant_quota_buckets
                        SET current_tokens = :cur, last_update = :lu, updated_at = :now
                        WHERE tenant_id = :t
                        """
                    ),
                    {"t": tenant_id, "cur": current, "lu": now, "now": now},
                )
                raise QuotaExceededError(
                    f"Tenant '{tenant_id}' quota exceeded: requested {tokens} tokens, "
                    f"available {int(current)}"
                )

            current -= tokens
            session.execute(
                sa.text(
                    """
                    UPDATE public.tenant_quota_buckets
                    SET current_tokens = :cur, last_update = :lu, updated_at = :now
                    WHERE tenant_id = :t
                    """
                ),
                {"t": tenant_id, "cur": current, "lu": now, "now": now},
            )

            # Keep memory cache aligned for same-process reads.
            self._buckets[tenant_id] = TokenBucket(
                capacity=capacity,
                fill_rate_per_sec=fill_rate,
                current_tokens=current,
                last_update=now.timestamp(),
            )
            return True

    def consume_tokens(self, tenant_id: str, tokens: int) -> bool:
        """
        Attempt to consume tokens for a tenant request.
        Raises QuotaExceededError if insufficient tokens available.
        """
        if tokens < 0:
            raise ValueError("tokens must be non-negative")
        if tokens == 0:
            return True

        if self._ensure_persistent():
            with self._lock:
                return self._consume_persistent(tenant_id, tokens)

        with self._lock:
            return self._consume_memory(tenant_id, tokens)

    def available_tokens(self, tenant_id: str) -> float:
        """Best-effort remaining tokens (memory view; replenished to now)."""
        with self._lock:
            now = time.time()
            if tenant_id not in self._buckets:
                return float(self.default_capacity)
            bucket = self._buckets[tenant_id]
            elapsed = now - bucket.last_update
            return min(bucket.capacity, bucket.current_tokens + elapsed * bucket.fill_rate_per_sec)
