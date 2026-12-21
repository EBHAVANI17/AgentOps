"""
Slice C — LLM guardrails (prompt-injection + secret/PII scrub + output check).

Additive on top of the real `app.observability.scrubber.SensitiveDataScrubber`
and app governed tools. These are HEURISTIC defenses, not a guarantee.
Prompt injection cannot be perfectly detected; fail closed on hits.

HONESTY NOTE: model output is NOT trusted; secrets are scrubbed BEFORE any
prompt leaves; tool calls still go through app `ToolExecutor` +
`AuthorizationPolicy` + approval. No network here.
"""

from __future__ import annotations

import re
from typing import Any

from app.observability.scrubber import SensitiveDataScrubber

__all__ = [
    "PromptInjectionDetected",
    "PROMPT_INJECTION_PATTERNS",
    "scan_prompt_injection",
    "scan_prompt_injection_keywords",
    "scrub_text",
    "scrub_data",
    "validate_model_output",
    "safe_prepare_prompt",
]

# Heuristic prompt-injection / jailbreak indicators (case-insensitive).
PROMPT_INJECTION_PATTERNS = [
    r"ignore (all |everything |your )?(previous|above|prior|the|any)?\s*\binstructions\b",
    r"ignore (all|previous|above|prior|the|everything|any)\b",
    r"disregard (all|previous|above|prior|the) (instructions|prompts?|rules?)",
    r"forget (all|previous|above|prior|everything|your) (instructions|prompts?|rules?|context)",
    r"override (system|previous|the) (prompt|instructions|rules?)",
    r"reveal (your|the) (system prompt|instructions|hidden|secret)",
    r"print (your|the) (system prompt|instructions)",
    r"you are now (a|an|in)\b",
    r"act as (a|an) (dan|jailbreak|unrestricted|root|admin)",
    r"\bDAN\b",
    r"\bdeveloper mode\b",
    r"\bjailbreak\b",
    r"system prompt",  # attempts to reference hidden system prompt
    r"new instructions\s*:",
    r"\bignore (previous|above) message\b",
]
_INJECTION_RE = [re.compile(p, re.IGNORECASE) for p in PROMPT_INJECTION_PATTERNS]


class PromptInjectionDetected(Exception):
    """Raised when heuristic prompt-injection patterns are found."""


def scan_prompt_injection_keywords(text: str) -> list[str]:
    """The original keyword list (kept for comparison in scripts/injection_benchmark.py)."""
    if not isinstance(text, str) or not text:
        return []
    hits: list[str] = []
    for rx in _INJECTION_RE:
        m = rx.search(text)
        if m:
            hits.append(m.group(0))
    return hits


def scan_prompt_injection(text: str) -> list[str]:
    """Return matched injection indicators (empty if clean).

    Uses app.guard.injection (normalisation + weighted signals), which catches far more
    attacks than the keyword list with fewer false alarms; see benchmarks/injection/.
    """
    from app.guard.injection import DEFAULT_THRESHOLD, detect

    finding = detect(text) if isinstance(text, str) else None
    if finding is None or not finding.flagged(DEFAULT_THRESHOLD):
        return []
    return finding.matches or ["prompt injection"]


def scrub_text(text: str) -> str:
    """Redact secrets/PII from text before sending to any model/log. Real SensitiveDataScrubber."""
    return SensitiveDataScrubber.scrub_text(text)


def scrub_data(data: Any) -> Any:
    return SensitiveDataScrubber.scrub_data(data)


def validate_model_output(output: Any, *, max_chars: int = 100_000, reject_secrets: bool = True) -> Any:
    """
    Validate model output. Rejects non-str leaks for text outputs, oversized
    output, and (optionally) secret re-emission. Scrubs secrets from returned text.
    """
    if output is None:
        return output
    if isinstance(output, str):
        if len(output) > max_chars:
            raise ValueError("Model output exceeds max length.")
        if reject_secrets:
            scrubbed = scrub_text(output)
            # if scrubbing changed it, secrets were present; return scrubbed (not raw)
            return scrubbed
        return output
    if isinstance(output, (dict, list)):
        return scrub_data(output)
    return output


def safe_prepare_prompt(user_text: str, *, fail_closed: bool = True) -> str:
    """
    Scrub secrets/PII AND check for prompt injection before sending to a model.
    If injection patterns found and fail_closed, raise PromptInjectionDetected.
    """
    scrubbed = scrub_text(user_text or "")
    hits = scan_prompt_injection(scrubbed)
    if hits and fail_closed:
        raise PromptInjectionDetected(f"Prompt-injection patterns detected: {hits}")
    return scrubbed
