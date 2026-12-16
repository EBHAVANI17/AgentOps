"""Neon cloud primitives integration (Postgres, Auth, AI Gateway, Functions, Realtime)."""

from __future__ import annotations

import hashlib
import hmac
import json
import os
import time
import urllib.error
import urllib.request
from typing import Any, Dict, Optional

from sqlalchemy import text

from app.db.config import create_database_engine


def _http_json(
    url: str,
    *,
    method: str = "GET",
    headers: Optional[Dict[str, str]] = None,
    body: Optional[Dict[str, Any]] = None,
    timeout: float = 10.0,
) -> tuple[int, Any]:
    data = json.dumps(body).encode("utf-8") if body is not None else None
    req_headers = {"Accept": "application/json", "User-Agent": "AgentOps-Neon/1.0"}
    if body is not None:
        req_headers["Content-Type"] = "application/json"
    if headers:
        req_headers.update(headers)
    req = urllib.request.Request(url, data=data, headers=req_headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read().decode("utf-8", errors="replace")
            try:
                return resp.status, json.loads(raw)
            except json.JSONDecodeError:
                return resp.status, raw
    except urllib.error.HTTPError as exc:
        raw = exc.read().decode("utf-8", errors="replace")
        try:
            return exc.code, json.loads(raw)
        except json.JSONDecodeError:
            return exc.code, raw


def check_postgres() -> Dict[str, Any]:
    """Verify pooled Lakebase Postgres connectivity via SQLAlchemy + psycopg."""
    db_url = os.getenv("DATABASE_URL", "").strip()
    if not db_url:
        return {"ok": False, "error": "DATABASE_URL not set"}
    engine = create_database_engine()
    try:
        with engine.connect() as conn:
            row = conn.execute(text("SELECT current_database(), current_user")).fetchone()
        return {
            "ok": True,
            "database": row[0] if row else None,
            "user": row[1] if row else None,
            "unpooled_configured": bool(os.getenv("DATABASE_URL_UNPOOLED", "").strip()),
        }
    finally:
        engine.dispose()


def check_neon_auth() -> Dict[str, Any]:
    """Verify Neon Auth (Managed Better Auth) JWKS endpoint."""
    base_url = os.getenv("NEON_AUTH_BASE_URL", "").strip().rstrip("/")
    jwks_url = os.getenv("NEON_AUTH_JWKS_URL", "").strip()
    if not base_url or not jwks_url:
        return {"ok": False, "error": "NEON_AUTH_BASE_URL or NEON_AUTH_JWKS_URL not set"}
    code, payload = _http_json(jwks_url)
    keys = payload.get("keys", []) if isinstance(payload, dict) else []
    return {
        "ok": code == 200 and len(keys) > 0,
        "status_code": code,
        "base_url": base_url,
        "jwks_keys": len(keys),
    }


def check_ai_gateway() -> Dict[str, Any]:
    """Verify Neon AI Gateway catalog and credentials."""
    base_url = os.getenv("NEON_AI_GATEWAY_BASE_URL", "").strip().rstrip("/")
    token = os.getenv("NEON_AI_GATEWAY_TOKEN", "").strip()
    if not base_url or not token:
        return {"ok": False, "error": "NEON_AI_GATEWAY_BASE_URL or NEON_AI_GATEWAY_TOKEN not set"}
    code, payload = _http_json(
        f"{base_url}/v1/models",
        headers={"Authorization": f"Bearer {token}"},
    )
    models = payload.get("data", []) if isinstance(payload, dict) else []
    enabled = [m.get("id") for m in models if isinstance(m, dict) and m.get("enabled")]
    return {
        "ok": code == 200,
        "status_code": code,
        "base_url": base_url,
        "total_models": len(models),
        "enabled_models": len(enabled),
        "note": None if enabled else "Catalog reachable; add AI Gateway credits in Neon Billing to enable inference.",
    }


def invoke_neon_function(name: str = "hello") -> Dict[str, Any]:
    """Invoke a deployed Neon Function on the active branch."""
    branch_id = os.getenv("NEON_BRANCH_ID", "").strip()
    suffix = os.getenv("NEON_FUNCTION_HOST_SUFFIX", "").strip().lstrip(".")
    if not branch_id or not suffix:
        return {"ok": False, "error": "NEON_BRANCH_ID or NEON_FUNCTION_HOST_SUFFIX not set"}
    url = f"https://{branch_id}-{name}.{suffix}/"
    code, payload = _http_json(url)
    return {
        "ok": code == 200,
        "status_code": code,
        "url": url,
        "response": payload,
    }


def seal_realtime_query(sql: str, *, db: str = "neondb") -> Dict[str, Any]:
    """Sign a read-only SQL query for Neon Realtime using NEON_REALTIME_SECRET."""
    rt_url = os.getenv("NEON_REALTIME_URL", "").strip()
    secret = os.getenv("NEON_REALTIME_SECRET", "").strip()
    if not rt_url or not secret:
        return {"ok": False, "error": "NEON_REALTIME_URL or NEON_REALTIME_SECRET not set"}
    payload = json.dumps({"db": db, "sql": sql, "iat": int(time.time())}, separators=(",", ":"))
    sig = hmac.new(secret.encode("utf-8"), payload.encode("utf-8"), hashlib.sha256).hexdigest()
    return {
        "ok": True,
        "realtime_url": rt_url,
        "sealed_token": f"{sig[:24]}...",
        "sql": sql,
    }


def neon_services_status() -> Dict[str, Any]:
    """Run live checks across all 5 Neon services."""
    return {
        "branch": os.getenv("NEON_BRANCH"),
        "branch_id": os.getenv("NEON_BRANCH_ID"),
        "postgres": check_postgres(),
        "auth": check_neon_auth(),
        "ai_gateway": check_ai_gateway(),
        "functions": invoke_neon_function("hello"),
        "realtime": seal_realtime_query("SELECT count(*) FROM public.audit_events"),
    }
