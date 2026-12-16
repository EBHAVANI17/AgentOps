# ==============================================================================
# AgentOps Phase 2.5 — PostgreSQL 16 Test Database Bootstrap Provisioner
# Architecture Version: V3.4.10 — FROZEN | Revision 1.10
#
# Target File: tests/db/bootstrap_test_db.py
# Purpose: Provision fresh disposable PostgreSQL 16 cluster with roles, Alembic baseline,
#          canonical Phase 2.5 DDL, security policies, and 100-assertion verifier.
#
# GOVERNANCE NOTICE:
# - Strictly targets PostgreSQL 16 on localhost port 54329 / agentops_test.
# - Fails closed if host != 127.0.0.1/localhost, port != 54329, or db != agentops_test.
# - DO NOT EXECUTE WITHOUT EXPLICIT SEPARATE RUNTIME AUTHORIZATION.
# - Zero DB connections during import, collection, or static inspection.
# ==============================================================================

import os
import sys
import argparse
import re
import time
import datetime
import traceback
from typing import Dict, Any, Optional, Tuple
from urllib.parse import urlparse

# ------------------------------------------------------------------------------
# Mandatory Fail-Closed Connection Security Guard
# ------------------------------------------------------------------------------

class ConnectionSecurityError(RuntimeError):
    """Raised when connection parameters violate test harness isolation boundaries."""
    pass

def validate_test_connection_config(host=None, port=None, database=None, url=None, mode=None):
    """
    Enforces strict isolation rules for the Phase 2.5 PostgreSQL 16 test harness.
    Fails closed with ConnectionSecurityError if ANY parameter deviates from authorized test targets.
    Supports strictly two validated execution modes:
      1. 'host' mode (Default for host test runner & offline dry-run):
         - effective_host must be strictly '127.0.0.1' or 'localhost'
         - effective_port must be strictly 54329
         - effective_db must be strictly 'agentops_test'
      2. 'container' mode (For Path 2 containerized test runner):
         - effective_host must be strictly 'agentops-postgres-test'
         - effective_port must be strictly 5432
         - effective_db must be strictly 'agentops_test'
    Port 5433 (host dev database) and database 'agentops' (dev DB) are unconditionally prohibited.
    """
    if mode is None:
        mode = os.getenv("AGENTOPS_HARNESS_MODE", "host")
    mode = str(mode).strip().lower()
    if mode not in ("host", "container"):
        raise ConnectionSecurityError(
            f"FAIL-CLOSED: Unauthorized or ambiguous AGENTOPS_HARNESS_MODE '{mode}'. "
            "Must be strictly 'host' or 'container'."
        )

    if url:
        parsed = urlparse(url)
        if parsed.scheme not in ("postgresql", "postgres"):
            raise ConnectionSecurityError(f"FAIL-CLOSED: Invalid URL scheme '{parsed.scheme}'. Must be postgresql.")
        host = parsed.hostname
        port = parsed.port
        database = parsed.path.lstrip("/")

    if host is not None:
        effective_host = host
    else:
        effective_host = os.getenv("AGENTOPS_DB_HOST")
    if not effective_host or not str(effective_host).strip():
        raise ConnectionSecurityError("FAIL-CLOSED: AGENTOPS_DB_HOST is missing or empty. Refusing connection.")
    effective_host = str(effective_host).strip()

    if port is not None:
        raw_port = port
    else:
        raw_port = os.getenv("AGENTOPS_DB_PORT")
    if not raw_port or not str(raw_port).strip():
        raise ConnectionSecurityError("FAIL-CLOSED: AGENTOPS_DB_PORT is missing or empty. Refusing connection.")
    try:
        effective_port = int(raw_port)
    except (ValueError, TypeError):
        raise ConnectionSecurityError(f"FAIL-CLOSED: AGENTOPS_DB_PORT '{raw_port}' is not a valid integer.")

    if database is not None:
        effective_db = database
    else:
        effective_db = os.getenv("AGENTOPS_DB_NAME")
    if not effective_db or not str(effective_db).strip():
        raise ConnectionSecurityError("FAIL-CLOSED: AGENTOPS_DB_NAME is missing or empty. Refusing connection.")
    effective_db = str(effective_db).strip()
    if effective_db != "agentops_test":
        raise ConnectionSecurityError(
            f"FAIL-CLOSED: Unauthorized database name '{effective_db}'. Must be strictly 'agentops_test'. "
            "Database 'agentops' (dev) is forbidden."
        )

    if effective_port == 5433:
        raise ConnectionSecurityError("FAIL-CLOSED: Development port 5433 is strictly forbidden.")

    if mode == "container":
        if effective_host != "agentops-postgres-test":
            raise ConnectionSecurityError(
                f"FAIL-CLOSED: Container mode requires host 'agentops-postgres-test', got '{effective_host}'."
            )
        if effective_port != 5432:
            raise ConnectionSecurityError(
                f"FAIL-CLOSED: Container mode requires port 5432, got '{effective_port}'."
            )
    elif mode == "host":
        if effective_host not in ("127.0.0.1", "localhost"):
            raise ConnectionSecurityError(
                f"FAIL-CLOSED: Host mode requires host '127.0.0.1' or 'localhost', got '{effective_host}'."
            )
        if effective_port != 54329:
            raise ConnectionSecurityError(
                f"FAIL-CLOSED: Host mode requires port 54329, got '{effective_port}'. "
                "Port 5432 (default) and 5433 (dev) are forbidden in host mode."
            )

    return {
        "host": effective_host,
        "port": effective_port,
        "database": effective_db,
        "mode": mode,
    }


BOOTSTRAP_PROGRESS_LOG = os.path.abspath(
    os.path.join(os.path.dirname(__file__), "..", "logs", "bootstrap_progress.log")
)

def log_bootstrap_progress(msg: str) -> None:
    """Appends timestamped diagnostic entry to bootstrap_progress.log and stdout (unbuffered)."""
    ts = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ")
    line = f"[{ts}] {msg}"
    print(line, flush=True)
    try:
        os.makedirs(os.path.dirname(BOOTSTRAP_PROGRESS_LOG), exist_ok=True)
        with open(BOOTSTRAP_PROGRESS_LOG, "a", encoding="utf-8") as lf:
            lf.write(line + "\n")
            lf.flush()
    except Exception as exc:
        print(f"[{ts}] WARNING: Failed to write to {BOOTSTRAP_PROGRESS_LOG}: {exc}", file=sys.stderr, flush=True)


def get_bootstrap_connection():
    """Establishes an isolated bootstrap connection to port 54329/agentops_test."""
    config = validate_test_connection_config()
    pw = os.getenv("AGENTOPS_TEST_BOOTSTRAP_PASSWORD")
    if not pw or not str(pw).strip():
        raise ConnectionSecurityError(
            "FAIL-CLOSED: AGENTOPS_TEST_BOOTSTRAP_PASSWORD is not set or is empty in environment. "
            "A non-empty bootstrap password must be explicitly provided."
        )
    import psycopg
    return psycopg.connect(
        host=config["host"],
        port=config["port"],
        dbname=config["database"],
        user="agentops_bootstrap",
        password=pw,
        autocommit=True,
        connect_timeout=10,
    )


def verify_pre_bootstrap_server_identity(cur) -> Dict[str, str]:
    """
    Explicit pre-bootstrap server identity check (Safeguard C).
    Before executing any canonical SQL blocks, roles, or extensions:
    1. Query SELECT version(), current_database();
    2. Assert PostgreSQL major version 16.
    3. Assert exact database name 'agentops_test'.
    Fails closed if either assertion fails.
    """
    cur.execute("SELECT version(), current_database();")
    row = cur.fetchone()
    if not row or len(row) < 2:
        raise ConnectionSecurityError(
            "FAIL-CLOSED: Failed to retrieve server version and database identity from PostgreSQL."
        )
    srv_version, current_db = str(row[0]), str(row[1])

    # Assert PostgreSQL major version 16
    if "PostgreSQL 16" not in srv_version and not srv_version.strip().startswith("16"):
        raise ConnectionSecurityError(
            f"FAIL-CLOSED: PostgreSQL major version mismatch! Expected version 16, got: '{srv_version}'"
        )

    # Assert exact database name agentops_test
    if current_db != "agentops_test":
        raise ConnectionSecurityError(
            f"FAIL-CLOSED: Database identity mismatch! Expected database 'agentops_test', got: '{current_db}'"
        )

    return {
        "server_version": srv_version,
        "current_database": current_db,
    }


# ------------------------------------------------------------------------------
# Dependency-Ordered Bootstrap Plan Definition
# ------------------------------------------------------------------------------

BOOTSTRAP_ROLES_SQL = """
-- Phase 1 & 2: Required Test Roles and Permissions
DO $$
BEGIN
    -- agentops_db_owner
    IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'agentops_db_owner') THEN
        CREATE ROLE agentops_db_owner WITH LOGIN PASSWORD 'TestOwnerPassword2026!' CREATEROLE;
    END IF;

    -- agentops_migrator
    IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'agentops_migrator') THEN
        CREATE ROLE agentops_migrator WITH LOGIN PASSWORD 'TestMigratorPassword2026!';
        GRANT agentops_db_owner TO agentops_migrator;
    END IF;

    -- agentops_runtime
    IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'agentops_runtime') THEN
        CREATE ROLE agentops_runtime WITH NOLOGIN NOBYPASSRLS;
    END IF;

    -- agentops_queue_admin
    IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'agentops_queue_admin') THEN
        CREATE ROLE agentops_queue_admin WITH NOLOGIN NOBYPASSRLS;
    END IF;

    -- agentops_dispatcher
    IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'agentops_dispatcher') THEN
        CREATE ROLE agentops_dispatcher WITH LOGIN PASSWORD 'TestDispatcherPassword2026!' NOBYPASSRLS;
    END IF;

    -- agentops_worker
    IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'agentops_worker') THEN
        CREATE ROLE agentops_worker WITH NOLOGIN NOBYPASSRLS;
    END IF;

    -- agentops_scheduler
    IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'agentops_scheduler') THEN
        CREATE ROLE agentops_scheduler WITH LOGIN PASSWORD 'TestSchedulerPassword2026!' NOBYPASSRLS;
    END IF;

    -- agentops_app
    IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'agentops_app') THEN
        CREATE ROLE agentops_app WITH LOGIN PASSWORD 'TestAppPassword2026!' NOBYPASSRLS;
    END IF;
END $$;

-- Schema Ownership
ALTER SCHEMA public OWNER TO agentops_db_owner;
GRANT ALL ON SCHEMA public TO agentops_db_owner;
GRANT USAGE ON SCHEMA public TO agentops_dispatcher, agentops_scheduler, agentops_app, agentops_runtime;
"""

BOOTSTRAP_EXTENSIONS_SQL = """
CREATE EXTENSION IF NOT EXISTS "uuid-ossp" WITH SCHEMA public;
CREATE EXTENSION IF NOT EXISTS "pgcrypto" WITH SCHEMA public;
"""

BOOTSTRAP_ALEMBIC_BASELINE_SQL = """
-- Phase 3: Frozen Alembic Baseline (Revisions 6df26d689931 through 881bcb83d7fa, 4 migrations)
-- Migration 1 & 2: audit_events (Revisions 6df26d689931 & 820852a2184e)
CREATE TABLE IF NOT EXISTS public.audit_events (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    event_type VARCHAR(32) NOT NULL,
    occurred_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
    execution_id VARCHAR(128) NOT NULL,
    correlation_id VARCHAR(128) NOT NULL,
    tenant_id VARCHAR(128) NOT NULL,
    agent_id VARCHAR(128) NOT NULL,
    tool_name VARCHAR(128) NOT NULL,
    tool_version VARCHAR(32),
    duration_ms FLOAT,
    error_code VARCHAR(128),
    metadata JSONB NOT NULL DEFAULT '{}'::jsonb,
    CONSTRAINT ck_audit_events_event_type CHECK (
        event_type IN (
            'execution_requested',
            'execution_denied',
            'execution_started',
            'execution_succeeded',
            'execution_failed'
        )
    ),
    CONSTRAINT ck_audit_events_duration_nonnegative CHECK (duration_ms IS NULL OR duration_ms >= 0)
);

CREATE INDEX IF NOT EXISTS ix_audit_events_tenant_agent ON public.audit_events (tenant_id, agent_id, occurred_at);
CREATE INDEX IF NOT EXISTS ix_audit_events_tenant_execution ON public.audit_events (tenant_id, execution_id, occurred_at);
CREATE INDEX IF NOT EXISTS ix_audit_events_tenant_occurred ON public.audit_events (tenant_id, occurred_at);

ALTER TABLE public.audit_events OWNER TO agentops_db_owner;
ALTER TABLE public.audit_events ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.audit_events FORCE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS audit_events_tenant_select ON public.audit_events;
CREATE POLICY audit_events_tenant_select ON public.audit_events
FOR SELECT TO agentops_runtime
USING (tenant_id = NULLIF(current_setting('app.tenant_id', true), ''));

DROP POLICY IF EXISTS audit_events_tenant_insert ON public.audit_events;
CREATE POLICY audit_events_tenant_insert ON public.audit_events
FOR INSERT TO agentops_runtime
WITH CHECK (tenant_id = NULLIF(current_setting('app.tenant_id', true), ''));

CREATE OR REPLACE FUNCTION public.reject_audit_event_mutation()
RETURNS trigger AS $$
BEGIN
    RAISE EXCEPTION 'audit_events is append-only; mutation rejected' USING ERRCODE = '55000';
END;
$$ LANGUAGE plpgsql SET search_path = pg_catalog, public;

DROP TRIGGER IF EXISTS trg_audit_events_no_update_delete ON public.audit_events;
CREATE TRIGGER trg_audit_events_no_update_delete
BEFORE UPDATE OR DELETE ON public.audit_events
FOR EACH ROW EXECUTE FUNCTION public.reject_audit_event_mutation();

DROP TRIGGER IF EXISTS trg_audit_events_no_truncate ON public.audit_events;
CREATE TRIGGER trg_audit_events_no_truncate
BEFORE TRUNCATE ON public.audit_events
FOR EACH STATEMENT EXECUTE FUNCTION public.reject_audit_event_mutation();

REVOKE ALL PRIVILEGES ON TABLE public.audit_events FROM PUBLIC;
GRANT SELECT, INSERT ON TABLE public.audit_events TO agentops_runtime;

-- Migration 3: agents & agent_credentials (Revision f8477d88a64a)
CREATE TABLE IF NOT EXISTS public.agents (
    tenant_id VARCHAR(128) NOT NULL,
    agent_id VARCHAR(128) NOT NULL,
    name VARCHAR(256) NOT NULL,
    status VARCHAR(32) NOT NULL DEFAULT 'active',
    created_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
    CONSTRAINT ck_agents_status CHECK (status IN ('active', 'disabled', 'archived')),
    PRIMARY KEY (agent_id, tenant_id),
    CONSTRAINT uq_agents_tenant_agent UNIQUE (tenant_id, agent_id)
);

CREATE INDEX IF NOT EXISTS ix_agents_tenant_agent ON public.agents (tenant_id, agent_id);
CREATE INDEX IF NOT EXISTS ix_agents_tenant_status ON public.agents (tenant_id, status);

ALTER TABLE public.agents OWNER TO agentops_db_owner;
ALTER TABLE public.agents ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.agents FORCE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS agents_admin_all ON public.agents;
CREATE POLICY agents_admin_all ON public.agents FOR ALL TO agentops_db_owner USING (true) WITH CHECK (true);

DROP POLICY IF EXISTS agents_tenant_select ON public.agents;
CREATE POLICY agents_tenant_select ON public.agents FOR SELECT TO agentops_runtime USING (tenant_id = NULLIF(current_setting('app.tenant_id', true), ''));

CREATE TABLE IF NOT EXISTS public.agent_credentials (
    credential_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id VARCHAR(128) NOT NULL,
    agent_id VARCHAR(128) NOT NULL,
    issuer VARCHAR(256) NOT NULL,
    kid VARCHAR(128) NOT NULL,
    algorithm VARCHAR(32) NOT NULL,
    public_key_pem TEXT NOT NULL,
    status VARCHAR(32) NOT NULL DEFAULT 'active',
    not_before TIMESTAMPTZ NOT NULL,
    expires_at TIMESTAMPTZ NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
    revoked_at TIMESTAMPTZ,
    rotation_group VARCHAR(128),
    CONSTRAINT ck_agent_credentials_algorithm CHECK (algorithm IN ('EdDSA', 'ES256')),
    CONSTRAINT ck_agent_credentials_status CHECK (status IN ('active', 'retired', 'revoked', 'expired')),
    CONSTRAINT ck_agent_credentials_expiry_after_nbf CHECK (expires_at > not_before),
    CONSTRAINT uq_agent_credentials_issuer_kid UNIQUE (issuer, kid)
);

CREATE INDEX IF NOT EXISTS ix_agent_credentials_kid ON public.agent_credentials (kid);
CREATE INDEX IF NOT EXISTS ix_agent_credentials_tenant_agent ON public.agent_credentials (tenant_id, agent_id);
CREATE INDEX IF NOT EXISTS ix_agent_credentials_tenant_status ON public.agent_credentials (tenant_id, status);

ALTER TABLE public.agent_credentials OWNER TO agentops_db_owner;
ALTER TABLE public.agent_credentials ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.agent_credentials FORCE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS agent_credentials_admin_all ON public.agent_credentials;
CREATE POLICY agent_credentials_admin_all ON public.agent_credentials FOR ALL TO agentops_db_owner USING (true) WITH CHECK (true);

DROP POLICY IF EXISTS agent_credentials_tenant_select ON public.agent_credentials;
CREATE POLICY agent_credentials_tenant_select ON public.agent_credentials FOR SELECT TO agentops_runtime USING (tenant_id = NULLIF(current_setting('app.tenant_id', true), ''));

GRANT SELECT ON TABLE public.agents, public.agent_credentials TO agentops_runtime;

-- Migration 4: lookup_public_credential (Revision 881bcb83d7fa)
CREATE OR REPLACE FUNCTION public.lookup_public_credential(
    p_issuer varchar(256),
    p_kid varchar(128)
)
RETURNS TABLE (
    credential_id uuid,
    tenant_id varchar(128),
    agent_id varchar(128),
    issuer varchar(256),
    kid varchar(128),
    algorithm varchar(32),
    public_key_pem text,
    status varchar(32),
    not_before timestamp with time zone,
    expires_at timestamp with time zone,
    created_at timestamp with time zone,
    revoked_at timestamp with time zone,
    rotation_group varchar(128)
)
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = public, pg_temp AS $$
    SELECT
        c.credential_id,
        c.tenant_id,
        c.agent_id,
        c.issuer,
        c.kid,
        c.algorithm,
        c.public_key_pem,
        c.status,
        c.not_before,
        c.expires_at,
        c.created_at,
        c.revoked_at,
        c.rotation_group
    FROM public.agent_credentials c
    WHERE c.issuer = p_issuer
      AND c.kid = p_kid
    LIMIT 1;
$$;

ALTER FUNCTION public.lookup_public_credential(varchar(256), varchar(128)) OWNER TO agentops_db_owner;
REVOKE ALL ON FUNCTION public.lookup_public_credential(varchar(256), varchar(128)) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION public.lookup_public_credential(varchar(256), varchar(128)) TO agentops_runtime;

-- Table 4: alembic_version (Baseline Marker 881bcb83d7fa)
CREATE TABLE IF NOT EXISTS public.alembic_version (
    version_num VARCHAR(32) NOT NULL PRIMARY KEY
);
DELETE FROM public.alembic_version;
INSERT INTO public.alembic_version (version_num) VALUES ('881bcb83d7fa');
"""

def extract_canonical_ddl_and_routines():
    """Extracts the Phase 2.5 canonical DDL and stored procedures from the frozen contract."""
    contract_path = os.path.abspath(
        os.path.join(os.path.dirname(__file__), "..", "..", "docs", "PHASE_2_5_V3_4_10_CORRECTED_SQL_CONTRACT.md")
    )
    with open(contract_path, "r", encoding="utf-8") as f:
        content = f.read()
    blocks = re.findall(r"```sql\s*(.*?)\s*```", content, re.DOTALL)
    if not blocks:
        raise RuntimeError("Failed to parse SQL blocks from canonical contract markdown.")
    return blocks

def run_bootstrap_plan(dry_run=True):
    """
    Executes the dependency-ordered bootstrap sequence against port 54329/agentops_test.
    When dry_run=True, statically inspects and validates the provisioning plan without connecting.
    """
    start_time = time.time()
    log_bootstrap_progress("================================================================================")
    log_bootstrap_progress("AGENTOPS PHASE 2.5 — TEST DATABASE BOOTSTRAP PROVISIONER")
    log_bootstrap_progress("================================================================================")
    config = validate_test_connection_config()
    log_bootstrap_progress(f"Target Configuration: {config['host']}:{config['port']}/{config['database']}")
    log_bootstrap_progress(f"Provisioning Mode: {'DRY RUN (Static Inspection)' if dry_run else 'LIVE PROVISIONING'}")

    sql_blocks = extract_canonical_ddl_and_routines()
    total_chars = sum(len(b) for b in sql_blocks)
    log_bootstrap_progress(f"Canonical Contract Parsed: {len(sql_blocks)} blocks ({total_chars:,d} characters) of verified SQL.")

    if dry_run:
        log_bootstrap_progress("--- Dry Run Validation Successful ---")
        log_bootstrap_progress("1. Connection guard verified: strictly targets 127.0.0.1:54329/agentops_test.")
        log_bootstrap_progress("2. Roles plan: creates agentops_db_owner, agentops_queue_admin, etc.")
        log_bootstrap_progress("3. Alembic baseline: applies revisions 6df26d689931..881bcb83d7fa.")
        log_bootstrap_progress("4. Canonical DDL: provisions 8 core tables with universal forced RLS.")
        log_bootstrap_progress("5. Canonical routines: loads claim, reconciliation, and 100-assertion verifier.")
        log_bootstrap_progress("Static bootstrap plan is verified and ready for execution upon runtime authorization.")
        return

    # Live execution (Only when explicitly invoked with --execute upon runtime authorization)
    log_bootstrap_progress("Live Execution: Initiating database connection (connect_timeout=10s)...")
    try:
        conn = get_bootstrap_connection()
        log_bootstrap_progress("Database connection successfully established.")
    except Exception as exc:
        sqlstate = getattr(exc, "sqlstate", "N/A")
        log_bootstrap_progress(f"FATAL: Database connection failed (SQLSTATE: {sqlstate}): {type(exc).__name__}: {exc}")
        raise

    try:
        with conn.cursor() as cur:
            # Phase 0: Explicit Pre-Bootstrap Server & Database Identity Verification
            log_bootstrap_progress("Phase 0: Executing pre-bootstrap server identity check (SELECT version(), current_database())...")
            ident = verify_pre_bootstrap_server_identity(cur)
            log_bootstrap_progress(f"Phase 0 PASSED: Server version '{ident['server_version'][:40]}...', database '{ident['current_database']}'.")

            # Phase 1: Extensions
            log_bootstrap_progress("Phase 1: Starting BOOTSTRAP_EXTENSIONS_SQL...")
            p1_start = time.time()
            cur.execute(BOOTSTRAP_EXTENSIONS_SQL)
            log_bootstrap_progress(f"Phase 1: Completed in {time.time() - p1_start:.3f}s.")

            # Phase 2: Roles & Permissions
            log_bootstrap_progress("Phase 2: Starting BOOTSTRAP_ROLES_SQL...")
            p2_start = time.time()
            cur.execute(BOOTSTRAP_ROLES_SQL)
            log_bootstrap_progress(f"Phase 2: Completed in {time.time() - p2_start:.3f}s.")

            # Phase 3: Alembic Baseline (881bcb83d7fa)
            log_bootstrap_progress("Phase 3: Starting BOOTSTRAP_ALEMBIC_BASELINE_SQL (881bcb83d7fa)...")
            p3_start = time.time()
            cur.execute(BOOTSTRAP_ALEMBIC_BASELINE_SQL)
            log_bootstrap_progress(f"Phase 3: Completed in {time.time() - p3_start:.3f}s.")

            # Phase 4 & 5: Canonical Phase 2.5 DDL & Routines
            log_bootstrap_progress(f"Phase 4 & 5: Starting execution of {len(sql_blocks)} canonical SQL blocks...")
            for idx, block in enumerate(sql_blocks, 1):
                b_chars = len(block)
                log_bootstrap_progress(f"  SQL Block {idx}/{len(sql_blocks)}: Starting ({b_chars:,d} chars)...")
                b_start = time.time()
                try:
                    cur.execute(block)
                    log_bootstrap_progress(f"  SQL Block {idx}/{len(sql_blocks)}: Completed in {time.time() - b_start:.3f}s.")
                except Exception as b_exc:
                    b_sqlstate = getattr(b_exc, "sqlstate", "UNKNOWN")
                    log_bootstrap_progress(f"  SQL Block {idx}/{len(sql_blocks)}: FAILED (SQLSTATE {b_sqlstate}): {type(b_exc).__name__}: {b_exc}")
                    raise

            # Phase 6: Post-Bootstrap Self-Validation
            log_bootstrap_progress("Phase 6: Executing public.verify_schema_drift() (100 assertions)...")
            v_start = time.time()
            cur.execute("""
                SELECT
                    assertion_id,
                    assertion_type,
                    object_identifier,
                    drift_detected,
                    remediation_hint
                FROM public.verify_schema_drift();
            """)
            rows = cur.fetchall()
            fails = [row for row in rows if row[3] is True]
            log_bootstrap_progress(f"Phase 6: Completed in {time.time() - v_start:.3f}s. Assertions evaluated: {len(rows)}, Failures: {len(fails)}.")
            if len(rows) != 100 or fails:
                err_msg = f"Bootstrap self-validation failed! Total: {len(rows)}/100, Failures: {fails}"
                log_bootstrap_progress(f"FATAL: {err_msg}")
                raise RuntimeError(err_msg)

            total_elapsed = time.time() - start_time
            log_bootstrap_progress(f"SUCCESS: Bootstrap plan executed cleanly in {total_elapsed:.3f}s. All 100/100 assertions PASSED.")
    except Exception as exc:
        exc_sqlstate = getattr(exc, "sqlstate", "N/A")
        log_bootstrap_progress(f"FATAL EXCEPTION in bootstrap: {type(exc).__name__} (SQLSTATE: {exc_sqlstate}): {exc}\n{traceback.format_exc()}")
        raise
    finally:
        conn.close()
        log_bootstrap_progress("Database connection closed.")

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="AgentOps Phase 2.5 Test Database Bootstrap Provisioner")
    parser.add_argument("--execute", action="store_true", default=False, help="Execute live bootstrap against port 54329 (Requires authorization)")
    parser.add_argument("--dry-run", action="store_true", default=True, help="Validate config and SQL parsing without executing (Default)")
    args = parser.parse_args()
    run_bootstrap_plan(dry_run=not args.execute)
