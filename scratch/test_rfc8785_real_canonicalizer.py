#!/usr/bin/env python3
"""
Real RFC 8785 (JSON Canonicalization Scheme / JCS) Canonicalizer Implementation
Author: AgentOps Security Engineering
Phase 2.5: Track 1 Compliance Suite (Resolving T1-R17)

This script implements an actual RFC 8785 serializer and verifies:
1. Recursive key sorting by UTF-16 code units (including non-BMP surrogate pairs).
2. Number formatting conforming to ECMAScript Number.prototype.toString().
3. Exact string escaping: standard two-character escapes, \\u00XX lowercase hex for control chars,
   prohibition of solidus escaping (/), unescaped UTF-8 output.
4. Duplicate key rejection in parser before canonicalization.
5. Rejection of non-finite numbers (NaN, Infinity).
6. Execution against raw inputs of Normative Vectors 1-5 and extensive edge cases.
"""

import hashlib
import json
import math
import sys
import unicodedata


def ecmascript_number_to_string(val):
    """
    Serializes a float/int conforming to ECMAScript Number.prototype.toString()
    as required by RFC 8785 §3.2.2.3.
    """
    if isinstance(val, bool):
        raise TypeError("Boolean passed to number serializer")
    if math.isnan(val) or math.isinf(val):
        raise ValueError(f"RFC 8785 prohibits non-finite numbers: {val}")
    
    # Negative zero handling: -0.0 -> 0
    if val == 0:
        return "0"
    
    if isinstance(val, int):
        return str(val)
    
    # Check if integer value in float
    if val.is_integer() and abs(val) < 1e21:
        return str(int(val))
    
    # For general IEEE 754 Binary64:
    # ECMAScript rules:
    # - If 1e-6 <= abs(val) < 1e21: standard decimal format
    # - If abs(val) < 1e-6 or abs(val) >= 1e21: exponential format (lowercase 'e', e+X for positive, e-X for negative)
    abs_v = abs(val)
    if 1e-6 <= abs_v < 1e21:
        # Standard decimal representation without unnecessary trailing zeros
        s = f"{val:.16g}"
        # If Python formatted with exponential notation within [1e-6, 1e21), reformat as decimal
        if 'e' in s or 'E' in s:
            s = f"{val:.20f}".rstrip('0').rstrip('.')
        return s
    else:
        # Exponential format: e.g. 1e-7, 1e+21
        s = f"{val:e}"
        # Python emits e.g. '1.000000e-07' or '1.000000e+21'
        mantissa, exp = s.split('e')
        # Format mantissa
        mantissa = float(mantissa)
        if mantissa.is_integer():
            m_str = str(int(mantissa))
        else:
            m_str = f"{mantissa:.16g}"
        exp_int = int(exp)
        if exp_int >= 0:
            exp_str = f"+{exp_int}"
        else:
            exp_str = f"{exp_int}"
        return f"{m_str}e{exp_str}"


def escape_string(s):
    """
    Escapes a string according to RFC 8785 §3.2.2.2:
    - Only quotation mark '"' and reverse solidus '\\' and control chars U+0000..U+001F are escaped.
    - Standard short escapes: \\b, \\f, \\n, \\r, \\t.
    - All other control chars formatted as \\u00XX in lowercase hex.
    - Solidus '/' MUST NOT be escaped.
    - All other characters emitted as raw UTF-8.
    """
    out = []
    for ch in s:
        cp = ord(ch)
        if ch == '"':
            out.append(r'\"')
        elif ch == '\\':
            out.append(r'\\')
        elif ch == '\b':
            out.append(r'\b')
        elif ch == '\f':
            out.append(r'\f')
        elif ch == '\n':
            out.append(r'\n')
        elif ch == '\r':
            out.append(r'\r')
        elif ch == '\t':
            out.append(r'\t')
        elif cp < 0x20:
            out.append(f"\\u{cp:04x}")
        else:
            out.append(ch)
    return '"' + ''.join(out) + '"'


def utf16_sort_key(s):
    """
    Sort key conforming to RFC 8785 §3.2.3:
    Keys sorted lexicographically by UTF-16 code units.
    """
    return s.encode('utf-16-be')


def rfc8785_canonicalize(data):
    """
    Recursively canonicalizes arbitrary data structure conforming to RFC 8785 (JCS).
    Returns canonical UTF-8 bytes.
    """
    def _serialize(obj):
        if obj is None:
            return "null"
        elif isinstance(obj, bool):
            return "true" if obj else "false"
        elif isinstance(obj, (int, float)):
            return ecmascript_number_to_string(obj)
        elif isinstance(obj, str):
            return escape_string(obj)
        elif isinstance(obj, list):
            items = [_serialize(item) for item in obj]
            return "[" + ",".join(items) + "]"
        elif isinstance(obj, dict):
            # Sort keys by UTF-16 code unit values
            sorted_keys = sorted(obj.keys(), key=utf16_sort_key)
            pairs = []
            for k in sorted_keys:
                k_escaped = escape_string(k)
                v_serialized = _serialize(obj[k])
                pairs.append(f"{k_escaped}:{v_serialized}")
            return "{" + ",".join(pairs) + "}"
        else:
            raise TypeError(f"RFC 8785 unsupported type: {type(obj)}")

    canon_str = _serialize(data)
    return canon_str.encode('utf-8')


def parse_and_canonicalize_json(raw_json_str):
    """
    Parses raw JSON string with strict duplicate key rejection,
    then canonicalizes via rfc8785_canonicalize.
    """
    def _reject_duplicate_keys(pairs):
        keys = set()
        for k, v in pairs:
            if k in keys:
                raise ValueError(f"DUPLICATE_JSON_KEY: Duplicate member '{k}' found in JSON object")
            keys.add(k)
        return dict(pairs)

    parsed = json.loads(raw_json_str, object_pairs_hook=_reject_duplicate_keys)
    return rfc8785_canonicalize(parsed)


# ==============================================================================
# VERIFICATION SUITE
# ==============================================================================

def run_tests():
    print("=" * 80)
    print("RUNNING REAL RFC 8785 (JCS) CANONICALIZER VERIFICATION (T1-R17)")
    print("=" * 80)

    # 1. Normative Vectors 1 - 5 Raw Inputs
    v1_raw = '{"zebra": 1, "alpha": 2, "beta": {"delta": true, "gamma": null}}'
    v1_exp = '{"alpha":2,"beta":{"delta":true,"gamma":null},"zebra":1}'
    v1_res = parse_and_canonicalize_json(v1_raw).decode('utf-8')
    assert v1_res == v1_exp, f"V1 mismatch:\nGot:  {v1_res}\nExp:  {v1_exp}"
    v1_sha = hashlib.sha256(v1_res.encode('utf-8')).hexdigest()
    assert v1_sha == "50239f3be8c6bcc513887cfd9a233df2ec3ce21d39a6dae06f6e39befca4c428"
    print("  Vector 1 (Key sorting, whitespace): PASS")

    v2_raw = '{"frac": 3.14159, "int_val": 42, "neg_int": -100, "zero": -0.0}'
    v2_exp = '{"frac":3.14159,"int_val":42,"neg_int":-100,"zero":0}'
    v2_res = parse_and_canonicalize_json(v2_raw).decode('utf-8')
    assert v2_res == v2_exp, f"V2 mismatch: {v2_res}"
    v2_sha = hashlib.sha256(v2_res.encode('utf-8')).hexdigest()
    assert v2_sha == "6d1f971c31313f0914682de9ea28277f8628a44ffa7633f59f717f4d387e4465"
    print("  Vector 2 (Number serialization, negative zero): PASS")

    v3_raw = '{"escapes": "Line 1\\nLine 2\\tTabbed", "path": "/var/log/app.log", "text": "Café 🚀"}'
    v3_exp = '{"escapes":"Line 1\\nLine 2\\tTabbed","path":"/var/log/app.log","text":"Café 🚀"}'
    v3_res = parse_and_canonicalize_json(v3_raw).decode('utf-8')
    assert v3_res == v3_exp, f"V3 mismatch: {v3_res}"
    v3_sha = hashlib.sha256(v3_res.encode('utf-8')).hexdigest()
    assert v3_sha == "e1e9673f8551f7b34a00ccdf8e835b823ec9867dc1efddf25a1bbc0fef33c446"
    print("  Vector 3 (Unicode, slashes unescaped, escapes): PASS")

    v4_raw = '''{
        "database": "production_users",
        "dry_run": false,
        "parameters": {
            "cluster_id": "us-east-prod-1",
            "notify_emails": ["ops@example.com", "security@example.com"],
            "retention_policy": "7d"
        },
        "timeout_ms": 5000
    }'''
    v4_exp = '{"database":"production_users","dry_run":false,"parameters":{"cluster_id":"us-east-prod-1","notify_emails":["ops@example.com","security@example.com"],"retention_policy":"7d"},"timeout_ms":5000}'
    v4_res = parse_and_canonicalize_json(v4_raw).decode('utf-8')
    assert v4_res == v4_exp, f"V4 mismatch: {v4_res}"
    v4_sha = hashlib.sha256(v4_res.encode('utf-8')).hexdigest()
    assert v4_sha == "c4c5881652e73a647da6e3b5beeb094b2937cf75a48d05bdc727797ee5ac8869"
    print("  Vector 4 (Real-world tool args): PASS")

    v5_raw = '{"exp_high": 1e21, "exp_low": 1e-7, "frac_boundary": 0.000001, "int_boundary": 100000000000000000000, "zero": -0.0}'
    v5_exp = '{"exp_high":1e+21,"exp_low":1e-7,"frac_boundary":0.000001,"int_boundary":100000000000000000000,"zero":0}'
    v5_res = parse_and_canonicalize_json(v5_raw).decode('utf-8')
    assert v5_res == v5_exp, f"V5 mismatch: {v5_res}"
    v5_sha = hashlib.sha256(v5_res.encode('utf-8')).hexdigest()
    assert v5_sha == "1efd2daaa17f4ebd214abb9067b7a79fc453bc0a8d05d778eab1828b645a07c2"
    print("  Vector 5 (IEEE 754 boundaries 1e-7, 1e-6, 1e20, 1e21): PASS")

    # 2. Non-BMP UTF-16 sorting test (🚀 U+1F680 vs  U+FFFD)
    non_bmp_raw = '{"\ufffd": "bmp", "\U0001f680": "non_bmp"}'
    non_bmp_exp = '{"\U0001f680":"non_bmp","\ufffd":"bmp"}'
    non_bmp_res = parse_and_canonicalize_json(non_bmp_raw).decode('utf-8')
    assert non_bmp_res == non_bmp_exp, f"Non-BMP key order mismatch: {non_bmp_res}"
    print("  Non-BMP UTF-16 Code-Unit Key Sorting: PASS")

    # 3. Duplicate Key Rejection Negative Test
    dup_raw = '{"tool": "migrate", "tool": "drop_tables"}'
    try:
        parse_and_canonicalize_json(dup_raw)
        print("  Duplicate Key Rejection: FAIL (Did not reject)")
        sys.exit(1)
    except ValueError as e:
        assert "DUPLICATE_JSON_KEY" in str(e)
        print("  Duplicate Key Rejection: PASS (Rejected before canonicalization)")

    # 4. Control Character Hex Escapes (\u0000 to \u001f)
    ctrl_data = {"ctrl": "\x01\x02\x1f\t\n"}
    ctrl_res = rfc8785_canonicalize(ctrl_data).decode('utf-8')
    assert ctrl_res == '{"ctrl":"\\u0001\\u0002\\u001f\\t\\n"}'
    print("  Control Character Escapes (\\u0001, \\u0002, \\u001f, \\t, \\n): PASS")

    # 5. Non-Finite Number Rejection
    for bad in [float('nan'), float('inf'), float('-inf')]:
        try:
            rfc8785_canonicalize({"bad": bad})
            print(f"  Non-Finite Number Rejection ({bad}): FAIL")
            sys.exit(1)
        except ValueError:
            pass
    print("  Non-Finite Number Rejection (NaN, +Inf, -Inf): PASS")

    print("\n" + "=" * 80)
    print("ALL REAL RFC 8785 CANONICALIZATION TESTS SUCCEEDED.")
    print("=" * 80)


if __name__ == "__main__":
    run_tests()
