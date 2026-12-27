"""
AgentOps Platform — Multi-Layer Sensitive Data Scrubber.
Architecture Version: V3.4.10 (FROZEN) | SQL Contract Revision 1.10 (FROZEN)
Master Specification: Section 5.11 Sensitive Data Redaction & Zero Secret Leakage

Scrubs bearer tokens, API keys (labelled, or by provider prefix: AWS, Stripe, GitHub, Slack,
OpenAI/Anthropic, Google), private keys, JWTs, passwords, connection strings, credit cards, and SSNs
from log payloads and audit events before emission.
"""

import re
from typing import Any, Dict, List, Union


# High-precision patterns for sensitive credentials & PII
SECRET_PATTERNS = [
    (re.compile(r"(?i)(bearer\s+)[a-zA-Z0-9_\-\.]{20,}"), r"\1[REDACTED_BEARER_TOKEN]"),
    (re.compile(r"(?i)(api[_-]?key\s*[:=]\s*['\"]?)[a-zA-Z0-9_\-]{16,}['\"]?"), r"\1[REDACTED_API_KEY]"),
    (re.compile(r"(?i)(password\s*[:=]\s*['\"]?)[^\s'\",]{6,}['\"]?"), r"\1[REDACTED_PASSWORD]"),
    (re.compile(r"(?i)(postgres(?:ql)?://[^:]+:)[^@]+(@)"), r"\1[REDACTED_CREDENTIALS]\2"),
    # Provider keys that appear without a "key=" label, by their well-known prefixes.
    (re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----[\s\S]*?-----END [A-Z ]*PRIVATE KEY-----"), "[REDACTED_PRIVATE_KEY]"),
    (re.compile(r"\b(?:AKIA|ASIA)[0-9A-Z]{16}\b"), "[REDACTED_AWS_KEY]"),
    (re.compile(r"\b(?:sk|rk|pk)_(?:live|test)_[A-Za-z0-9]{16,}\b"), "[REDACTED_STRIPE_KEY]"),
    (re.compile(r"\b(?:ghp|gho|ghu|ghs|ghr)_[A-Za-z0-9]{30,}\b|\bgithub_pat_[A-Za-z0-9_]{40,}\b"), "[REDACTED_GITHUB_TOKEN]"),
    (re.compile(r"\bxox[abprs]-[A-Za-z0-9-]{10,}\b"), "[REDACTED_SLACK_TOKEN]"),
    (re.compile(r"\bsk-(?:ant-|proj-)?[A-Za-z0-9_\-]{20,}"), "[REDACTED_AI_API_KEY]"),
    (re.compile(r"\bAIza[0-9A-Za-z_\-]{35}\b"), "[REDACTED_GOOGLE_KEY]"),
    (re.compile(r"\beyJ[A-Za-z0-9_\-]{10,}\.[A-Za-z0-9_\-]{10,}\.[A-Za-z0-9_\-]{10,}"), "[REDACTED_JWT]"),
    (re.compile(r"\b(?:\d{4}[ -]?){3}\d{4}\b"), "[REDACTED_CREDIT_CARD]"),
    (re.compile(r"\b\d{3}-\d{2}-\d{4}\b"), "[REDACTED_SSN]"),
]


class SensitiveDataScrubber:
    """
    Recursively redacts secrets and credentials from strings, dicts, and lists.
    """

    @classmethod
    def scrub_text(cls, text: str) -> str:
        scrubbed = text
        for pattern, replacement in SECRET_PATTERNS:
            scrubbed = pattern.sub(replacement, scrubbed)
        return scrubbed

    @classmethod
    def scrub_data(cls, data: Any) -> Any:
        if isinstance(data, str):
            return cls.scrub_text(data)
        if isinstance(data, dict):
            return {k: cls.scrub_data(v) for k, v in data.items()}
        if isinstance(data, list):
            return [cls.scrub_data(x) for x in data]
        if isinstance(data, tuple):
            return tuple(cls.scrub_data(x) for x in data)
        return data
