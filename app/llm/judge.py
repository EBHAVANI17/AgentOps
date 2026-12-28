"""Which LLM grades evals: the eval loop's rubric judge and the grounding "llm" engine.

    AGENTOPS_EVAL_LLM_JUDGE=true          turn the LLM judge on (off by default: evals stay free and deterministic)
    AGENTOPS_JUDGE_PROVIDER=sarvam        default: the OpenAI-compatible client in app/llm/client.py (SARVAM_API_KEY)
    AGENTOPS_JUDGE_PROVIDER=bedrock       Amazon Bedrock, Converse API
      AGENTOPS_JUDGE_MODEL                Bedrock model or inference-profile id, as the Bedrock console shows it (required)
      AGENTOPS_BEDROCK_REGION             default: AWS_REGION, then AWS_DEFAULT_REGION
      AWS_BEARER_TOKEN_BEDROCK            a Bedrock API key: sent as a bearer token over HTTPS, no AWS SDK needed
      (no API key)                        AWS credentials through boto3 (IAM role, env vars, profile) if boto3 is installed

The judge always runs at temperature 0. Its prompt never includes request payloads (the callers
build it from scrubbed traces, or from the answer and sources the caller sent for checking).
"""

from __future__ import annotations

import json
import os
import urllib.parse
from typing import Any, Optional

PROVIDERS = ("sarvam", "bedrock")
SYSTEM = "You are a strict evaluator. Reply with only the JSON object you are asked for."
TIMEOUT = 60.0


class JudgeError(RuntimeError):
    pass


def _flag() -> bool:
    return os.getenv("AGENTOPS_EVAL_LLM_JUDGE", "").strip().lower() in {"1", "true", "yes", "on"}


def provider() -> str:
    name = os.getenv("AGENTOPS_JUDGE_PROVIDER", "sarvam").strip().lower() or "sarvam"
    return name if name in PROVIDERS else "invalid"


def _region() -> str:
    for name in ("AGENTOPS_BEDROCK_REGION", "AWS_REGION", "AWS_DEFAULT_REGION"):
        value = os.getenv(name, "").strip()
        if value:
            return value
    return ""


def _model() -> str:
    return os.getenv("AGENTOPS_JUDGE_MODEL", "").strip()


def _boto3_available() -> bool:
    try:
        import boto3  # noqa: F401
    except ImportError:
        return False
    return True


def status() -> dict[str, Any]:
    """What is configured, for the console and setup checks. Names only, never key values."""
    name = provider()
    missing: list[str] = []
    if name == "invalid":
        missing.append(f"AGENTOPS_JUDGE_PROVIDER must be one of {', '.join(PROVIDERS)}")
    elif name == "sarvam":
        if not os.getenv("SARVAM_API_KEY", "").strip():
            missing.append("SARVAM_API_KEY")
    else:  # bedrock
        if not _model():
            missing.append("AGENTOPS_JUDGE_MODEL")
        if not _region():
            missing.append("AGENTOPS_BEDROCK_REGION (or AWS_REGION)")
        if not os.getenv("AWS_BEARER_TOKEN_BEDROCK", "").strip() and not _boto3_available():
            missing.append("AWS_BEARER_TOKEN_BEDROCK (or install boto3 to use AWS credentials)")
    return {
        "enabled": _flag() and not missing,
        "switched_on": _flag(),
        "provider": name,
        "model": _model() or None,
        "missing": missing,
    }


def enabled() -> bool:
    return status()["enabled"]


def _bedrock_body(prompt: str, max_tokens: int) -> dict[str, Any]:
    return {
        "system": [{"text": SYSTEM}],
        "messages": [{"role": "user", "content": [{"text": prompt}]}],
        "inferenceConfig": {"maxTokens": max_tokens, "temperature": 0},
    }


def _bedrock_parse(body: dict[str, Any], model: str) -> dict[str, Any]:
    try:
        parts = body["output"]["message"]["content"]
        text = "".join(p.get("text", "") for p in parts if isinstance(p, dict))
    except (KeyError, TypeError) as exc:
        raise JudgeError("Bedrock sent no message.") from exc
    usage = body.get("usage") or {}
    return {
        "answer": text,
        "model": model,
        "usage": {"input_tokens": usage.get("inputTokens"), "output_tokens": usage.get("outputTokens")},
        "stop_reason": body.get("stopReason"),
    }


def _bedrock(prompt: str, max_tokens: int) -> dict[str, Any]:
    model, region = _model(), _region()
    token = os.getenv("AWS_BEARER_TOKEN_BEDROCK", "").strip()
    if token:
        import httpx

        url = f"https://bedrock-runtime.{region}.amazonaws.com/model/{urllib.parse.quote(model, safe='')}/converse"
        try:
            r = httpx.post(
                url,
                json=_bedrock_body(prompt, max_tokens),
                headers={"Authorization": f"Bearer {token}", "Accept": "application/json"},
                timeout=TIMEOUT,
            )
        except httpx.HTTPError as exc:
            raise JudgeError(f"Bedrock could not be reached: {type(exc).__name__}") from exc
        if r.status_code != 200:
            # The error body names the problem (model access, region, throttling); the key is never in it.
            detail = ""
            try:
                detail = str(r.json().get("message", ""))[:200]
            except ValueError:
                pass
            raise JudgeError(f"Bedrock returned HTTP {r.status_code}{': ' + detail if detail else ''}")
        return _bedrock_parse(r.json(), model)

    try:
        import boto3
    except ImportError as exc:
        raise JudgeError("Set AWS_BEARER_TOKEN_BEDROCK, or install boto3 to use AWS credentials.") from exc
    body = _bedrock_body(prompt, max_tokens)
    try:
        out = boto3.client("bedrock-runtime", region_name=region).converse(modelId=model, **body)
    except Exception as exc:  # noqa: BLE001 - botocore raises many types
        raise JudgeError(f"Bedrock call failed: {type(exc).__name__}") from exc
    return _bedrock_parse(out, model)


def _sarvam(prompt: str, max_tokens: int) -> dict[str, Any]:
    from app.llm.client import generate_response  # lazy: the module needs an API key at import

    out = generate_response(prompt, max_tokens=max_tokens)
    return {"answer": out.get("answer") or "", "model": out.get("model"), "usage": out.get("usage"), "stop_reason": out.get("finish_reason")}


def complete(prompt: str, max_tokens: int = 400) -> dict[str, Any]:
    """Ask the configured judge. Raises JudgeError (or the provider's error) on failure."""
    name = provider()
    if name == "bedrock":
        return _bedrock(prompt, max_tokens)
    if name == "sarvam":
        return _sarvam(prompt, max_tokens)
    raise JudgeError(f"Unknown AGENTOPS_JUDGE_PROVIDER; use one of {', '.join(PROVIDERS)}.")


def parse_json(text: str) -> Optional[dict[str, Any]]:
    """The first {...} object in a reply, or None."""
    start, end = text.find("{"), text.rfind("}")
    if start < 0 or end <= start:
        return None
    try:
        value = json.loads(text[start : end + 1])
    except ValueError:
        return None
    return value if isinstance(value, dict) else None
