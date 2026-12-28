"""Per-tenant guard policy (deny / approval prefixes, regions, argument rules, PII, data-loss, prompt injection). Env is the global default."""

from __future__ import annotations

import logging
import os
from dataclasses import dataclass, replace
from typing import Any, Optional

from app.guard.arg_rules import ArgRule, ArgRuleError, env_rules, parse_rules
from app.guard import dlp, injection
from app.guard.pii import PiiPolicy, db_policy, env_policy, parse_policy

logger = logging.getLogger("agentops.guard.policy_store")


def _prefixes(name: str, default: str = "") -> list[str]:
    return [p.strip() for p in os.getenv(name, default).split(",") if p.strip()]


@dataclass(frozen=True)
class TenantGuardPolicy:
    tenant_id: str
    deny_prefixes: tuple[str, ...]
    approval_required_prefixes: tuple[str, ...]
    allowed_regions: tuple[str, ...]
    source: str = "env"  # env | db
    arg_rules: tuple[ArgRule, ...] = ()
    # Set when the rules could not be read; the guard then denies (fail closed).
    arg_rules_error: Optional[str] = None
    pii: PiiPolicy = PiiPolicy()
    # Set when the PII policy could not be read; actions carrying personal data are denied.
    pii_error: Optional[str] = None
    dlp: dlp.DlpPolicy = dlp.DlpPolicy()
    # Set when the data-loss policy could not be read; actions that send or move data are denied.
    dlp_error: Optional[str] = None
    injection: injection.InjectionPolicy = injection.InjectionPolicy()
    # Set when the prompt-injection setting could not be read; findings then need approval.
    injection_error: Optional[str] = None


def env_defaults() -> TenantGuardPolicy:
    rules, rules_error = env_rules()
    pii_policy, pii_error = env_policy()
    dlp_policy, dlp_error = dlp.env_policy()
    injection_policy, injection_error = injection.env_policy()
    return TenantGuardPolicy(
        tenant_id="*",
        deny_prefixes=tuple(_prefixes("AGENTOPS_GUARD_DENY")),
        approval_required_prefixes=tuple(
            _prefixes("AGENTOPS_GUARD_REQUIRE_APPROVAL", "critical:")
        ),
        allowed_regions=tuple(
            _prefixes("AGENTOPS_GUARD_ALLOWED_REGIONS", "us-east-1,eu-central-1")
        ),
        source="env",
        arg_rules=rules,
        arg_rules_error=rules_error,
        pii=pii_policy,
        pii_error=pii_error,
        dlp=dlp_policy,
        dlp_error=dlp_error,
        injection=injection_policy,
        injection_error=injection_error,
    )


def _db_arg_rules(raw: Any) -> tuple[tuple[ArgRule, ...], Optional[str]]:
    try:
        return parse_rules(raw if raw is not None else []), None
    except ArgRuleError as exc:
        logger.error("stored argument rules are invalid; matching actions are denied: %s", exc)
        return (), f"stored argument rules are invalid ({exc})"


def get_tenant_policy(tenant_id: str) -> TenantGuardPolicy:
    import sqlalchemy as sa

    from app.db.session import tenant_session

    defaults = env_defaults()
    from app.security import demo

    if demo.is_demo_tenant(tenant_id):
        defaults = demo.policy(defaults)
    try:
        with tenant_session(tenant_id) as session:
            row = session.execute(
                sa.text(
                    """
                    SELECT *
                    FROM public.tenant_guard_policies
                    WHERE tenant_id = :t
                    """
                ),
                {"t": tenant_id},
            ).mappings().one_or_none()
    except Exception:  # noqa: BLE001
        logger.debug("tenant policy lookup unavailable", exc_info=True)
        return replace(defaults, tenant_id=tenant_id)
    if row is None:
        return replace(defaults, tenant_id=tenant_id)
    # A tenant row owns its rules, even an empty list. Before migration e2e5017 the
    # column is absent; fall back to the env rules then.
    if "arg_rules" in row:
        rules, rules_error = _db_arg_rules(row["arg_rules"])
    else:
        rules, rules_error = defaults.arg_rules, defaults.arg_rules_error
    # NULL (or no column before migration e2e5018) means the env default applies.
    if row.get("pii_policy") is not None:
        pii_policy, pii_error = db_policy(row["pii_policy"])
    else:
        pii_policy, pii_error = defaults.pii, defaults.pii_error
    # NULL (or no column before migration e2e5023) means the env default applies.
    if row.get("dlp_policy") is not None:
        dlp_policy, dlp_error = dlp.db_policy(row["dlp_policy"])
    else:
        dlp_policy, dlp_error = defaults.dlp, defaults.dlp_error
    # NULL (or no column before migration e2e5025) means the env default applies.
    if row.get("injection_policy") is not None:
        injection_policy, injection_error = injection.db_policy(row["injection_policy"])
    else:
        injection_policy, injection_error = defaults.injection, defaults.injection_error
    return TenantGuardPolicy(
        tenant_id=str(row["tenant_id"]),
        deny_prefixes=tuple(row["deny_prefixes"] or ()),
        approval_required_prefixes=tuple(
            row["approval_required_prefixes"] or defaults.approval_required_prefixes
        ),
        allowed_regions=tuple(row["allowed_regions"] or defaults.allowed_regions),
        source="db",
        arg_rules=rules,
        arg_rules_error=rules_error,
        pii=pii_policy,
        pii_error=pii_error,
        dlp=dlp_policy,
        dlp_error=dlp_error,
        injection=injection_policy,
        injection_error=injection_error,
    )


def upsert_tenant_policy(
    tenant_id: str,
    *,
    deny_prefixes: list[str],
    approval_required_prefixes: list[str],
    allowed_regions: list[str],
    updated_by: Optional[str] = None,
    arg_rules: Optional[list[dict[str, Any]]] = None,
    pii: Optional[dict[str, Any]] = None,
    dlp_policy: Optional[dict[str, Any]] = None,
    injection_policy: Optional[dict[str, Any]] = None,
) -> TenantGuardPolicy:
    """Save the tenant's policy. A None `arg_rules`, `pii`, `dlp_policy` or `injection_policy` leaves the stored value unchanged.

    Raises ArgRuleError, PiiPolicyError, DlpPolicyError or InjectionPolicyError (before writing anything) when one is invalid.
    """
    import json

    import sqlalchemy as sa

    from app.db.session import tenant_session

    deny = [p.strip() for p in deny_prefixes if p and p.strip()]
    approval = [p.strip() for p in approval_required_prefixes if p and p.strip()] or ["critical:"]
    regions = [p.strip() for p in allowed_regions if p and p.strip()] or [
        "us-east-1",
        "eu-central-1",
    ]
    new_rules = parse_rules(arg_rules) if arg_rules is not None else None
    new_pii = parse_policy(pii) if pii is not None else None
    new_dlp = dlp.parse_policy(dlp_policy) if dlp_policy is not None else None
    new_injection = injection.parse_policy(injection_policy) if injection_policy is not None else None
    with tenant_session(tenant_id) as session:
        session.execute(
            sa.text(
                """
                INSERT INTO public.tenant_guard_policies (
                    tenant_id, deny_prefixes, approval_required_prefixes, allowed_regions, updated_by, updated_at
                ) VALUES (:t, :deny, :approval, :regions, :by, now())
                ON CONFLICT (tenant_id) DO UPDATE SET
                    deny_prefixes = EXCLUDED.deny_prefixes,
                    approval_required_prefixes = EXCLUDED.approval_required_prefixes,
                    allowed_regions = EXCLUDED.allowed_regions,
                    updated_by = EXCLUDED.updated_by,
                    updated_at = now()
                """
            ),
            {
                "t": tenant_id,
                "deny": deny,
                "approval": approval,
                "regions": regions,
                "by": updated_by,
            },
        )
        if new_rules is not None:
            session.execute(
                sa.text(
                    """
                    UPDATE public.tenant_guard_policies
                    SET arg_rules = CAST(:rules AS jsonb)
                    WHERE tenant_id = :t
                    """
                ),
                {"t": tenant_id, "rules": json.dumps([r.to_dict() for r in new_rules])},
            )
        if new_pii is not None:
            session.execute(
                sa.text(
                    """
                    UPDATE public.tenant_guard_policies
                    SET pii_policy = CAST(:pii AS jsonb)
                    WHERE tenant_id = :t
                    """
                ),
                {"t": tenant_id, "pii": json.dumps(new_pii.to_dict())},
            )
        if new_dlp is not None:
            session.execute(
                sa.text(
                    """
                    UPDATE public.tenant_guard_policies
                    SET dlp_policy = CAST(:dlp AS jsonb)
                    WHERE tenant_id = :t
                    """
                ),
                {"t": tenant_id, "dlp": json.dumps(new_dlp.to_dict())},
            )
        if new_injection is not None:
            session.execute(
                sa.text(
                    """
                    UPDATE public.tenant_guard_policies
                    SET injection_policy = CAST(:inj AS jsonb)
                    WHERE tenant_id = :t
                    """
                ),
                {"t": tenant_id, "inj": json.dumps(new_injection.to_dict())},
            )
    return get_tenant_policy(tenant_id)
