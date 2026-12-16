"""
RFC 8785 JSON Canonicalization Scheme (JCS) helpers.

The canonicalization implemented here intentionally mirrors the platform's
``app.agents.runtime.canonicalize_json`` byte-for-byte so that parameter
digests (``args_hash`` / ``sanitized_params_hash`` / ``tool_arguments_digest``)
computed by this client match digests recomputed by the runtime.

NOTE (honesty): this is the platform's canonicalization profile, which sorts
object keys by Unicode code point and emits no insignificant whitespace. It
does NOT implement every RFC 8785 corner case (e.g. UTF-16 key ordering,
shortest-round-trip float formatting). See app.agents.runtime for the
authoritative reference implementation used by the server.
"""

from __future__ import annotations

import hashlib
import json
from typing import Any

__all__ = [
    "canonicalize_json",
    "compute_params_hash",
    "sha256_hex",
    "canonicalize_json_rfc8785",
    "compute_params_hash_rfc8785",
]


def canonicalize_json(data: Any) -> bytes:
    """
    Serialize ``data`` to canonical JSON bytes.

    - Object keys sorted.
    - No insignificant whitespace.
    - UTF-8 output, non-ASCII preserved.
    Raises TypeError for non-JSON-serializable values.
    """
    if isinstance(data, (int, float, str, bool)) or data is None:
        return json.dumps(data, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    if isinstance(data, list):
        items = [canonicalize_json(x) for x in data]
        return b"[" + b",".join(items) + b"]"
    if isinstance(data, dict):
        sorted_keys = sorted(data.keys())
        pairs = [
            json.dumps(k, ensure_ascii=False).encode("utf-8") + b":" + canonicalize_json(data[k])
            for k in sorted_keys
        ]
        return b"{" + b",".join(pairs) + b"}"
    raise TypeError(f"Type {type(data)} is not JSON serializable under RFC 8785.")


# ---------------------------------------------------------------------------
# Strict RFC 8785 (Option B) — additive; does NOT change canonicalize_json.
# ---------------------------------------------------------------------------
def canonicalize_json_rfc8785(data: Any) -> bytes:
    """
    Strict RFC 8785 JSON Canonicalization Scheme.

    Differences vs ``canonicalize_json``:
    - Object keys sorted by UTF-16 code units (not Python code points).
    - JSON number output normalized: integers exact; floats shortest
      round-trip; -0 -> 0; rejects NaN/Infinity; exponent form normalized.
    - No insignificant whitespace; UTF-8 output; minimal string escaping.

    NOTE: produces output identical to ``canonicalize_json`` for the common
    cases used by approval digests; use it where strict RFC 8785 is required.
    """
    return _jcs(data).encode("utf-8")


def compute_params_hash_rfc8785(params: dict[str, Any]) -> str:
    """SHA-256 digest of strict-RFC-8785 canonical parameters."""
    return sha256_hex(canonicalize_json_rfc8785(params))


def _jcs(value: Any) -> str:
    if value is None:
        return "null"
    if value is True:
        return "true"
    if value is False:
        return "false"
    if isinstance(value, (int,)):
        return str(value)
    if isinstance(value, float):
        return _js_number(value)
    if isinstance(value, str):
        return _jcs_string(value)
    if isinstance(value, list):
        return "[" + ",".join(_jcs(x) for x in value) + "]"
    if isinstance(value, dict):
        keys = sorted(value.keys(), key=lambda k: k.encode("utf-16-be"))
        return "{" + ",".join(_jcs_string(k) + ":" + _jcs(value[k]) for k in keys) + "}"
    raise TypeError(f"Type {type(value)} is not JSON serializable under RFC 8785.")


def _jcs_string(s: str) -> str:
    # minimal JSON escaping; ensure_ascii=False then escape control + quote + backslash
    out = []
    for ch in s:
        o = ord(ch)
        if ch == '"':
            out.append('\\"')
        elif ch == "\\":
            out.append("\\\\")
        elif ch == "\b":
            out.append("\\b")
        elif ch == "\f":
            out.append("\\f")
        elif ch == "\n":
            out.append("\\n")
        elif ch == "\r":
            out.append("\\r")
        elif ch == "\t":
            out.append("\\t")
        elif o < 0x20:
            out.append("\\u%04x" % o)
        else:
            out.append(ch)
    return '"' + "".join(out) + '"'


def _js_number(x: float) -> str:
    import math

    if math.isnan(x) or math.isinf(x):
        raise ValueError("RFC 8785 forbids NaN/Infinity.")
    if x == 0:
        return "0"  # includes -0.0
    if x == int(x) and abs(x) < 1e21:
        return str(int(x))
    r = repr(x)  # shortest round-trip in CPython
    # normalize exponent style to JS-ish (no leading zeros, no '+' on exponent digits beyond sign)
    if "e" in r or "E" in r:
        mantissa, _, exp = r.replace("E", "e").partition("e")
        sign = ""
        if exp.startswith("+"):
            exp = exp[1:]
        elif exp.startswith("-"):
            sign = "-"
            exp = exp[1:]
        exp = exp.lstrip("0") or "0"
        r = f"{mantissa}e{sign}{exp}"
    return r


def sha256_hex(data: bytes) -> str:
    """SHA-256 hex digest of raw bytes."""
    return hashlib.sha256(data).hexdigest()


def compute_params_hash(params: dict[str, Any]) -> str:
    """SHA-256 digest of canonicalized parameters (matches app.agents.runtime.compute_params_hash)."""
    return sha256_hex(canonicalize_json(params))
