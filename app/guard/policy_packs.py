"""Ready-made guard policies for regulated teams.

A pack is a starting point, written in the same shape as PUT /api/v1/guard/console/policy.
Choosing one in Settings fills the form; nothing changes until an admin saves it, so the
usual validation, audit entry and shadow mode all apply. Each pack lists the requirements it
helps with. That is not a certification: it shows which controls the policy puts in place.

Action names follow "area:verb" (db:drop_table, payments:refund). Adjust the prefixes to the
names your agents use.
"""

from __future__ import annotations

import copy
from typing import Any

PACKS: dict[str, dict[str, Any]] = {
    "banking": {
        "name": "Banking & payments",
        "summary": "Card data never leaves unmasked, money moves need two people, "
                   "and customer data goes only to approved places, in limited amounts.",
        "helps_with": ["PCI DSS 3.4 (render card numbers unreadable)", "PCI DSS 7 (need-to-know access)",
                       "PCI DSS 10 (audit trails)", "Segregation of duties for payments"],
        "policy": {
            "deny_prefixes": ["db:drop", "db:truncate", "shell:", "iam:delete"],
            "approval_required_prefixes": ["payments:", "transfer:", "iam:", "deploy:prod", "critical:"],
            "allowed_regions": ["us-east-1", "eu-central-1"],
            "arg_rules": [
                {"name": "refund-over-500", "action": "payments:refund", "field": "amount", "op": "gt",
                 "value": 500, "effect": "require_approval", "reason": "Refunds over 500 need two reviewers."},
                {"name": "transfer-over-10000-blocked", "action": "transfer:*", "field": "amount", "op": "gt",
                 "value": 10000, "effect": "deny", "reason": "Agents may not move more than 10,000 at once."},
            ],
            "pii": {"mode": "redact", "kinds": ["card", "iban", "email", "phone", "us_ssn", "uk_nino"], "allow_actions": []},
            "dlp": {"mode": "block", "allowed_domains": [], "allow_actions": [],
                    "max_records_per_day": 1000, "max_personal_data_per_day": 500, "shadow": True},
            "injection": {"mode": "approval", "threshold": 0.5, "allow_actions": [], "shadow": False},
        },
        "notes": "Add your own domains to the data-loss list before turning shadow mode off.",
    },
    "healthcare": {
        "name": "Healthcare",
        "summary": "Patient identifiers are masked, record exports are capped, "
                   "and changes to records or prescriptions need a second person.",
        "helps_with": ["HIPAA 164.312(b) (audit controls)", "HIPAA 164.502(b) (minimum necessary)",
                       "HIPAA 164.312(a) (access control)"],
        "policy": {
            "deny_prefixes": ["db:drop", "db:truncate", "shell:", "records:delete"],
            "approval_required_prefixes": ["records:update", "prescriptions:", "records:export", "critical:"],
            "allowed_regions": ["us-east-1"],
            "arg_rules": [
                {"name": "bulk-export-blocked", "action": "records:export", "field": "count", "op": "gt",
                 "value": 50, "effect": "deny", "reason": "Exports of more than 50 records are not allowed."},
            ],
            "pii": {"mode": "redact", "kinds": ["email", "phone", "us_ssn", "card"], "allow_actions": []},
            "dlp": {"mode": "block", "allowed_domains": [], "allow_actions": [],
                    "max_records_per_day": 200, "max_personal_data_per_day": 200, "shadow": True},
            "injection": {"mode": "approval", "threshold": 0.5, "allow_actions": [], "shadow": False},
        },
        "notes": "Add your EHR and messaging domains to the data-loss list before turning shadow mode off.",
    },
    "eu_ai_act": {
        "name": "EU AI Act: human oversight",
        "summary": "A person can see, stop and approve what high-risk agents do, and every "
                   "decision is recorded in a log that can't be quietly edited.",
        "helps_with": ["EU AI Act Art. 14 (human oversight)", "EU AI Act Art. 12 (record-keeping)",
                       "EU AI Act Art. 10 / GDPR (data governance)", "GDPR Art. 5(1)(c) (data minimisation)"],
        "policy": {
            "deny_prefixes": ["db:drop", "db:truncate", "shell:"],
            "approval_required_prefixes": ["decision:", "hr:", "credit:", "payments:", "deploy:prod", "critical:"],
            "allowed_regions": ["eu-central-1"],
            "arg_rules": [],
            "pii": {"mode": "redact", "kinds": ["email", "phone", "iban", "card", "uk_nino"], "allow_actions": []},
            "dlp": {"mode": "approval", "allowed_domains": [], "allow_actions": [],
                    "max_records_per_day": 5000, "max_personal_data_per_day": 1000, "shadow": False},
            "injection": {"mode": "approval", "threshold": 0.5, "allow_actions": [], "shadow": False},
        },
        "notes": "Use agent runs with require_plan for high-risk tasks, so a person approves the plan up front.",
    },
    "starter": {
        "name": "Safe defaults",
        "summary": "Blocks destructive commands, asks before anything marked critical, "
                   "and removes personal data from what's stored.",
        "helps_with": ["A sensible baseline for any team"],
        "policy": {
            "deny_prefixes": ["db:drop", "db:truncate", "shell:rm"],
            "approval_required_prefixes": ["critical:", "deploy:prod"],
            "allowed_regions": ["us-east-1", "eu-central-1"],
            "arg_rules": [],
            "pii": {"mode": "redact", "kinds": [], "allow_actions": []},
            "dlp": {"mode": "off", "allowed_domains": [], "allow_actions": [],
                    "max_records_per_day": None, "max_personal_data_per_day": None, "shadow": False},
            "injection": {"mode": "flag", "threshold": 0.5, "allow_actions": [], "shadow": False},
        },
        "notes": "",
    },
}


def list_packs() -> list[dict[str, Any]]:
    return [{"id": pid, **copy.deepcopy(p)} for pid, p in PACKS.items()]


def get_pack(pack_id: str) -> dict[str, Any]:
    if pack_id not in PACKS:
        raise KeyError(pack_id)
    return {"id": pack_id, **copy.deepcopy(PACKS[pack_id])}
