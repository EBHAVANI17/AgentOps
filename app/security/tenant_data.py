"""Tenant data export and soft-delete / wipe (launch hardening / data portability).

Uses the migrator engine + agentops_db_owner so RLS does not block admin teardown.
Destructive wipe requires confirm == tenant_id.
"""

from __future__ import annotations

import logging
from contextlib import contextmanager
from datetime import datetime, timezone
from typing import Any, Iterator

logger = logging.getLogger("agentops.security.tenant_data")

# Tenant-scoped tables wiped on hard delete.
_WIPE_TABLES = (
    "usage_daily_counters",
    "live_run_history",
    "tenant_quota_buckets",
    "pending_approvals",
    "guard_grants",
    "guard_decisions",
    "tenant_guard_policies",
    "agent_api_keys",
    "tenant_memberships",
)


@contextmanager
def _owner_tx() -> Iterator[Any]:
    import sqlalchemy as sa

    from app.db.config import create_migrator_engine

    engine = create_migrator_engine()
    from app.db.session import set_owner_role

    with engine.begin() as conn:
        set_owner_role(conn)
        yield conn


def _row(r: Any) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for k, v in dict(r).items():
        if hasattr(v, "isoformat"):
            out[k] = v.isoformat()
        elif isinstance(v, (list, dict, str, int, float, bool)) or v is None:
            out[k] = v
        else:
            out[k] = str(v)
    return out


def export_tenant(tenant_id: str, *, decision_limit: int = 500) -> dict[str, Any]:
    """Return a JSON-serializable export package for the tenant."""
    import sqlalchemy as sa

    from app.security.tenancy import _valid_tenant

    tid = _valid_tenant(tenant_id)
    capped = max(1, min(int(decision_limit), 2000))
    exported_at = datetime.now(timezone.utc).isoformat()

    with _owner_tx() as conn:
        tenant = conn.execute(
            sa.text(
                """
                SELECT tenant_id, name, status,
                       COALESCE(plan_code, 'developer') AS plan_code,
                       monthly_decision_limit, created_at
                FROM public.tenants WHERE tenant_id = :t
                """
            ),
            {"t": tid},
        ).mappings().one_or_none()
        if tenant is None:
            raise LookupError(f"Tenant '{tid}' not found.")

        memberships = conn.execute(
            sa.text(
                """
                SELECT m.membership_id, m.role, m.created_at, u.user_id, u.username
                FROM public.tenant_memberships m
                JOIN public.console_users u ON u.user_id = m.user_id
                WHERE m.tenant_id = :t
                """
            ),
            {"t": tid},
        ).mappings().all()

        keys = conn.execute(
            sa.text(
                """
                SELECT label, roles, created_at, revoked_at, created_by
                FROM public.agent_api_keys WHERE tenant_id = :t
                ORDER BY created_at DESC
                """
            ),
            {"t": tid},
        ).mappings().all()

        policy = conn.execute(
            sa.text(
                """
                SELECT deny_prefixes, approval_required_prefixes, allowed_regions,
                       updated_at, updated_by
                FROM public.tenant_guard_policies WHERE tenant_id = :t
                """
            ),
            {"t": tid},
        ).mappings().one_or_none()

        decisions = conn.execute(
            sa.text(
                """
                SELECT decision_id, agent_id, source, action, resource, status, reason,
                       created_at, decided_at, key_label
                FROM public.guard_decisions
                WHERE tenant_id = :t
                ORDER BY created_at DESC
                LIMIT :lim
                """
            ),
            {"t": tid, "lim": capped},
        ).mappings().all()

        usage = conn.execute(
            sa.text(
                """
                SELECT usage_day, decision_count, allow_count, deny_count, pending_count
                FROM public.usage_daily_counters
                WHERE tenant_id = :t
                ORDER BY usage_day DESC
                LIMIT 400
                """
            ),
            {"t": tid},
        ).mappings().all()

        runs = conn.execute(
            sa.text(
                """
                SELECT run_id, final_state, created_at, updated_at
                FROM public.live_run_history
                WHERE tenant_id = :t
                ORDER BY created_at DESC
                LIMIT 200
                """
            ),
            {"t": tid},
        ).mappings().all()

    return {
        "exported_at": exported_at,
        "tenant": _row(tenant),
        "memberships": [_row(m) for m in memberships],
        "api_keys": [_row(k) for k in keys],
        "policy": _row(policy) if policy else None,
        "decisions": [_row(d) for d in decisions],
        "usage_daily": [_row(u) for u in usage],
        "live_runs": [_row(r) for r in runs],
        "notes": {
            "decisions_capped_at": capped,
            "api_key_secrets": "never included (labels only)",
            "password_hashes": "never included",
        },
    }


def soft_delete_tenant(tenant_id: str) -> dict[str, Any]:
    """Mark tenant status=deleted and revoke all API keys. Data remains until wipe."""
    import sqlalchemy as sa

    from app.security.tenancy import _valid_tenant

    tid = _valid_tenant(tenant_id)
    with _owner_tx() as conn:
        row = conn.execute(
            sa.text(
                """
                UPDATE public.tenants
                SET status = 'deleted'
                WHERE tenant_id = :t
                RETURNING tenant_id, status
                """
            ),
            {"t": tid},
        ).mappings().one_or_none()
        if row is None:
            raise LookupError(f"Tenant '{tid}' not found.")
        revoked = conn.execute(
            sa.text(
                """
                UPDATE public.agent_api_keys
                SET revoked_at = COALESCE(revoked_at, now())
                WHERE tenant_id = :t AND revoked_at IS NULL
                """
            ),
            {"t": tid},
        ).rowcount
    return {"tenant_id": tid, "status": "deleted", "keys_revoked": int(revoked or 0)}


def wipe_tenant(tenant_id: str, *, confirm: str) -> dict[str, Any]:
    """Hard-delete tenant-scoped rows. confirm must equal tenant_id."""
    import sqlalchemy as sa

    from app.security.tenancy import _valid_tenant

    tid = _valid_tenant(tenant_id)
    if confirm.strip() != tid:
        raise ValueError("confirm must exactly match tenant_id")

    deleted: dict[str, int] = {}
    with _owner_tx() as conn:
        exists = conn.execute(
            sa.text("SELECT 1 FROM public.tenants WHERE tenant_id = :t"),
            {"t": tid},
        ).scalar()
        if not exists:
            raise LookupError(f"Tenant '{tid}' not found.")

        for table in _WIPE_TABLES:
            sp = conn.begin_nested()
            try:
                result = conn.execute(
                    sa.text(f"DELETE FROM public.{table} WHERE tenant_id = :t"),
                    {"t": tid},
                )
                deleted[table] = int(result.rowcount or 0)
                sp.commit()
            except Exception:  # noqa: BLE001
                sp.rollback()
                logger.debug("wipe skip %s", table, exc_info=True)
                deleted[table] = 0

        orphans = conn.execute(
            sa.text(
                """
                DELETE FROM public.console_users u
                WHERE NOT EXISTS (
                    SELECT 1 FROM public.tenant_memberships m WHERE m.user_id = u.user_id
                )
                RETURNING u.username
                """
            )
        ).fetchall()
        deleted["orphan_console_users"] = len(orphans)

        conn.execute(
            sa.text("UPDATE public.tenants SET status = 'deleted' WHERE tenant_id = :t"),
            {"t": tid},
        )

    return {
        "tenant_id": tid,
        "status": "wiped",
        "deleted_rows": deleted,
        "tenant_row_retained": True,
    }
