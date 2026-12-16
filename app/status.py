"""Public status aggregate for launch hardening."""

from __future__ import annotations

import logging
from typing import Any

logger = logging.getLogger("agentops.status")


def collect_status() -> dict[str, Any]:
    version = "0.2.4"
    try:
        from app.main import app

        version = str(app.version)
    except Exception:  # noqa: BLE001
        pass

    detail: dict[str, Any] = {
        "service": "agentops-runtime",
        "version": version,
        "status": "ok",
        "checks": {
            "process": "ok",
            "database": "unknown",
            "event_relay": "unknown",
        },
    }
    try:
        from sqlalchemy import text

        from app.db.config import create_runtime_engine

        engine = create_runtime_engine()
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        detail["checks"]["database"] = "ok"
    except Exception:  # noqa: BLE001
        detail["checks"]["database"] = "error"
        detail["status"] = "degraded"

    try:
        from app.observability.event_relay import active_relay

        relay = active_relay()
        if relay is None:
            detail["checks"]["event_relay"] = "off"
        else:
            detail["checks"]["event_relay"] = (
                "connected" if relay.listening.is_set() else "connecting"
            )
    except Exception:  # noqa: BLE001
        detail["checks"]["event_relay"] = "error"

    if detail.get("status") != "ok":
        try:
            from app.notify.alerts import maybe_alert_status

            maybe_alert_status(detail)
        except Exception:  # noqa: BLE001
            logger.debug("status alert skipped", exc_info=True)

    return detail
