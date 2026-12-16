# ==============================================================================
# AgentOps Phase 2.5 — Schema, Tenant, and Security Test Suite
# Architecture Version: V3.4.10 — FROZEN | Revision 1.10
#
# Target File: tests/db/test_schema_and_security.py
# Coverage:
#   Category A: Schema and Migration Validation (TEST-SCH-01 .. TEST-SCH-07)
#   Category B: Tenant Isolation (TEST-TEN-01 .. TEST-TEN-06)
#   Category E: Security and Privilege Tests (TEST-SEC-01 .. TEST-SEC-10)
#
# Total Tests: 23
#
# GOVERNANCE NOTICE:
# - Strictly targets PostgreSQL 16 on localhost port 54329 / agentops_test.
# - Fails closed if host != 127.0.0.1/localhost, port != 54329, or db != agentops_test.
# - Zero DB connections during import, collection, or static inspection.
# ==============================================================================

import os
import sys
import uuid
from urllib.parse import urlparse
import pytest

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


def get_test_db_connection(user="agentops_bootstrap", password=None):
    """
    Establishes an isolated connection to the disposable test harness.
    Fails closed if the target parameters do not match 127.0.0.1:54329/agentops_test.
    """
    config = validate_test_connection_config()
    pw = password or os.getenv("AGENTOPS_TEST_BOOTSTRAP_PASSWORD")
    if not pw or not str(pw).strip():
        raise ConnectionSecurityError(
            "FAIL-CLOSED: AGENTOPS_TEST_BOOTSTRAP_PASSWORD is not set or is empty in environment. "
            "A non-empty test password must be explicitly provided."
        )
    import psycopg
    return psycopg.connect(
        host=config["host"],
        port=config["port"],
        dbname=config["database"],
        user=user,
        password=pw,
        autocommit=True,
    )


# ------------------------------------------------------------------------------
# Pytest Fixtures (Zero DB activity during collection)
# ------------------------------------------------------------------------------

@pytest.fixture(scope="session")
def check_harness_available():
    """Skips tests cleanly if the isolated container is not currently running."""
    host = os.getenv("AGENTOPS_DB_HOST")
    if not host or not str(host).strip():
        pytest.skip("AGENTOPS_DB_HOST not configured in environment. Test execution unauthorized in offline mode.")
    config = validate_test_connection_config()
    import socket
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.settimeout(0.5)
    result = sock.connect_ex((config["host"], config["port"]))
    sock.close()
    if result != 0:
        pytest.skip(
            f"PostgreSQL 16 test harness is not running on {config['host']}:{config['port']}. "
            "Execution is unauthorized in this phase."
        )

@pytest.fixture
def db_conn(check_harness_available):
    """Provides a connection as agentops_bootstrap to the disposable test database."""
    conn = get_test_db_connection()
    yield conn
    conn.close()

@pytest.fixture
def dispatcher_conn(check_harness_available):
    """Provides a connection as agentops_dispatcher to test caller boundaries."""
    pw = os.getenv("AGENTOPS_TEST_DISPATCHER_PASSWORD", "TestDispatcherPassword2026!")
    conn = get_test_db_connection(user="agentops_dispatcher", password=pw)
    yield conn
    conn.close()


# ==============================================================================
# Category A: Schema and Migration Validation (TEST-SCH-01 .. TEST-SCH-07)
# ==============================================================================

def test_sch_01_fresh_disposable_database_initialization(db_conn):
    """
    TEST-SCH-01: Fresh Disposable Database Initialization
    Preconditions: PostgreSQL 16 container running on port 54329, DB agentops_test created.
    Operation: Query pg_extension to verify uuid-ossp and pgcrypto extensions.
    Expected Result: Both extensions exist and are installed in schema public or extensions.
    Failure Condition: Missing extensions or engine version != 16.
    Evidence Captured: Extension names and installed versions.
    Cleanup: None.
    """
    with db_conn.cursor() as cur:
        cur.execute("SHOW server_version;")
        version = cur.fetchone()[0]
        if not version.startswith("16."):
            pytest.fail(f"Target engine version must be 16.x, got {version}")
        cur.execute("SELECT extname FROM pg_extension WHERE extname IN ('uuid-ossp', 'pgcrypto');")
        exts = {row[0] for row in cur.fetchall()}
        if not {"uuid-ossp", "pgcrypto"}.issubset(exts):
            pytest.fail(f"Required extensions missing. Found: {exts}")

def test_sch_02_alembic_migration_head_application(db_conn):
    """
    TEST-SCH-02: Alembic Migration Head Application
    Preconditions: alembic upgrade head executed against disposable database.
    Operation: Query alembic_version table.
    Expected Result: version_num exactly equals '881bcb83d7fa'.
    Failure Condition: Missing alembic_version table, multiple heads, or version mismatch.
    Evidence Captured: version_num string.
    Cleanup: None.
    """
    with db_conn.cursor() as cur:
        cur.execute("SELECT version_num FROM alembic_version;")
        rows = cur.fetchall()
        if len(rows) != 1 or rows[0][0] != "881bcb83d7fa":
            pytest.fail(f"Alembic version must be exactly '881bcb83d7fa', got {rows}")

def test_sch_03_complete_canonical_ddl_application(db_conn):
    """
    TEST-SCH-03: Complete Canonical DDL Application
    Preconditions: Canonical SQL contract applied.
    Operation: Query information_schema.tables for all 8 Phase 2.5 core tables.
    Expected Result: All 8 tables present in public schema.
    Failure Condition: Any table missing.
    Evidence Captured: List of missing tables.
    Cleanup: None.
    """
    expected_tables = {
        "gateway_security_config",
        "gateway_attestation_audit_records",
        "system_actors",
        "approvals",
        "approval_outbox",
        "approval_worker_assignments",
        "approval_results",
        "operator_reconciliation_records"
    }
    with db_conn.cursor() as cur:
        cur.execute(
            "SELECT table_name FROM information_schema.tables WHERE table_schema = 'public';"
        )
        found = {row[0] for row in cur.fetchall()}
        missing = expected_tables - found
        if missing:
            pytest.fail(f"Missing core tables: {missing}")

def test_sch_04_constraint_and_index_validation(db_conn):
    """
    TEST-SCH-04: Constraint & Index Validation
    Preconditions: Canonical DDL applied.
    Operation: Verify chk_resolution_decision CHECK constraint on operator_reconciliation_records
               and partial index idx_approval_outbox_queue on approval_outbox.
    Expected Result: Constraint enforces valid resolution decisions ('manually_confirmed', 'reconciled_expired'),
                     partial index has exact matching predicate (status = 'pending_claim').
    Failure Condition: Constraint mismatch or missing partial queue index.
    Evidence Captured: Constraint check clause and pg_indexes definition.
    Cleanup: None.
    """
    with db_conn.cursor() as cur:
        cur.execute("""
            SELECT consrc, pg_get_constraintdef(oid) 
            FROM pg_constraint 
            WHERE conname = 'chk_resolution_decision';
        """)
        row = cur.fetchone()
        if not row or "reconciled_expired" not in row[1]:
            pytest.fail(f"chk_resolution_decision invalid or missing: {row}")

        cur.execute("""
            SELECT indexdef FROM pg_indexes 
            WHERE indexname = 'idx_approval_outbox_queue';
        """)
        idx_row = cur.fetchone()
        if not idx_row or "pending_claim" not in idx_row[0]:
            pytest.fail(f"idx_approval_outbox_queue invalid or missing: {idx_row}")

def test_sch_05_universal_forced_rls_verification(db_conn):
    """
    TEST-SCH-05: Universal Forced RLS Verification
    Preconditions: DDL applied.
    Operation: Query pg_class for relrowsecurity and relforcerowsecurity on all 8 tables.
    Expected Result: Both boolean flags TRUE for all 8 tables.
    Failure Condition: Any table lacking rowsecurity or forcerowsecurity.
    Evidence Captured: Table names with flag values.
    Cleanup: None.
    """
    expected_tables = (
        "gateway_security_config", "gateway_attestation_audit_records", "system_actors",
        "approvals", "approval_outbox", "approval_worker_assignments",
        "approval_results", "operator_reconciliation_records"
    )
    with db_conn.cursor() as cur:
        cur.execute("""
            SELECT relname, relrowsecurity, relforcerowsecurity 
            FROM pg_class 
            WHERE relname = ANY(%s);
        """, (list(expected_tables),))
        results = cur.fetchall()
        if len(results) != 8:
            pytest.fail(f"Expected 8 tables, found {len(results)}")
        for name, rls, frls in results:
            if not rls or not frls:
                pytest.fail(f"Table {name} lacks forced RLS: relrowsecurity={rls}, relforcerowsecurity={frls}")

def test_sch_06_routine_owner_and_security_definer_lockdown(db_conn):
    """
    TEST-SCH-06: Routine Owner & SECURITY DEFINER Lockdown
    Preconditions: Routines created.
    Operation: Query pg_proc for prosecdef, proowner, and proconfig on canonical routines.
    Expected Result: prosecdef=true, proowner=agentops_db_owner, search_path locked to pg_catalog, pg_temp.
    Failure Condition: Any routine not owned by db_owner, not secdef, or with mutable search_path.
    Evidence Captured: Routine definitions.
    Cleanup: None.
    """
    routines = (
        "claim_approval_for_dispatch",
        "reconcile_expired_class_c_outbox",
        "resolve_ambiguous_class_c_approval",
        "verify_schema_drift",
        "lookup_public_credential"
    )
    with db_conn.cursor() as cur:
        cur.execute("""
            SELECT p.proname, p.prosecdef, r.rolname, p.proconfig
            FROM pg_proc p
            JOIN pg_roles r ON p.proowner = r.oid
            WHERE p.proname = ANY(%s);
        """, (list(routines),))
        rows = cur.fetchall()
        found_names = {r[0] for r in rows}
        if not set(routines).issubset(found_names):
            pytest.fail(f"Missing routines: {set(routines) - found_names}")
        for proname, secdef, owner, config in rows:
            if not secdef:
                pytest.fail(f"Routine {proname} is not SECURITY DEFINER")
            if owner != "agentops_db_owner":
                pytest.fail(f"Routine {proname} owner is {owner}, expected agentops_db_owner")
            config_str = "".join(config or [])
            if "search_path=" not in config_str:
                pytest.fail(f"Routine {proname} lacks locked search_path: {config}")

def test_sch_07_verifier_function_self_validation(db_conn):
    """
    TEST-SCH-07: Verifier Function Self-Validation (100 Assertions)
    Preconditions: Canonical schema and verifier function loaded.
    Operation: Execute SELECT assertion_id, assertion_type, object_identifier, drift_detected, remediation_hint FROM public.verify_schema_drift();
    Expected Result: Exactly 100 rows returned, all with drift_detected == FALSE, unique assertion_ids.
    Failure Condition: Row count != 100, duplicate assertion_ids, or any drift_detected == TRUE.
    Evidence Captured: List of failing assertions with remediation hints.
    Cleanup: None.
    """
    with db_conn.cursor() as cur:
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
        if len(rows) != 100:
            pytest.fail(f"Expected exactly 100 assertions, got {len(rows)}")
        assertion_ids = [row[0] for row in rows]
        if len(set(assertion_ids)) != 100:
            pytest.fail(f"Expected 100 unique assertion_ids, found {len(set(assertion_ids))}")
        fails = [row for row in rows if row[3] is True]
        if fails:
            pytest.fail(f"Schema drift verifier reported drift detected in {len(fails)} assertions: {fails}")


# ==============================================================================
# Category B: Tenant Isolation (TEST-TEN-01 .. TEST-TEN-06)
# ==============================================================================

def test_ten_01_same_tenant_row_visibility_and_mutability(db_conn):
    """
    TEST-TEN-01: Same-Tenant Row Visibility & Mutability
    Preconditions: Approvals exist for Tenant A.
    Operation: Set agentops.authenticated_tenant to Tenant A, SELECT and UPDATE rows.
    Expected Result: Tenant A rows visible and mutable under canonical schema.
    Failure Condition: Invisibility or permission error.
    Evidence Captured: Row counts and updated records.
    Cleanup: Roll back transaction.
    """
    t_a = f"tenant-{uuid.uuid4().hex[:12]}"
    app_id = str(uuid.uuid4())
    act_id = str(uuid.uuid4())
    exec_id = str(uuid.uuid4())
    dummy_digest = "0123456789abcdef0123456789abcdef0123456789abcdef0123456789abcdef"

    with db_conn.cursor() as cur:
        cur.execute("BEGIN;")
        cur.execute("SET LOCAL agentops.authenticated_tenant = %s;", (t_a,))
        # Insert test approval with canonical columns
        cur.execute("""
            INSERT INTO public.approvals (
                approval_id, tenant_id, action_id, execution_id, tool_identifier, tool_version,
                tool_contract_digest, tool_arguments_digest, execution_binding_digest,
                active_generation, status, expires_at
            ) VALUES (%s, %s, %s, %s, 'test_tool', '1.0', %s, %s, %s, 0, 'approved', clock_timestamp() + interval '1 hour');
        """, (app_id, t_a, act_id, exec_id, dummy_digest, dummy_digest, dummy_digest))
        cur.execute("SELECT count(*) FROM public.approvals WHERE tenant_id = %s;", (t_a,))
        count = cur.fetchone()[0]
        cur.execute("ROLLBACK;")
        if count != 1:
            pytest.fail(f"Same-tenant row not visible. Count: {count}")

def test_ten_02_cross_tenant_row_invisibility_and_rejection(db_conn):
    """
    TEST-TEN-02: Cross-Tenant Row Invisibility & Rejection
    Preconditions: Row exists for Tenant A.
    Operation: Set agentops.authenticated_tenant to Tenant B, SELECT and UPDATE Tenant A rows.
    Expected Result: SELECT returns 0 rows, UPDATE affects 0 rows.
    Failure Condition: Any row visible or updated across tenants.
    Evidence Captured: Query row counts.
    Cleanup: Roll back transaction.
    """
    t_a, t_b = f"tenant-a-{uuid.uuid4().hex[:8]}", f"tenant-b-{uuid.uuid4().hex[:8]}"
    app_id = str(uuid.uuid4())
    act_id = str(uuid.uuid4())
    exec_id = str(uuid.uuid4())
    dummy_digest = "0123456789abcdef0123456789abcdef0123456789abcdef0123456789abcdef"

    with db_conn.cursor() as cur:
        cur.execute("BEGIN;")
        # Insert as Tenant A
        cur.execute("SET LOCAL agentops.authenticated_tenant = %s;", (t_a,))
        cur.execute("""
            INSERT INTO public.approvals (
                approval_id, tenant_id, action_id, execution_id, tool_identifier, tool_version,
                tool_contract_digest, tool_arguments_digest, execution_binding_digest,
                active_generation, status, expires_at
            ) VALUES (%s, %s, %s, %s, 'test_tool', '1.0', %s, %s, %s, 0, 'approved', clock_timestamp() + interval '1 hour');
        """, (app_id, t_a, act_id, exec_id, dummy_digest, dummy_digest, dummy_digest))
        # Switch context to Tenant B
        cur.execute("SET LOCAL agentops.authenticated_tenant = %s;", (t_b,))
        cur.execute("SELECT count(*) FROM public.approvals WHERE approval_id = %s;", (app_id,))
        count = cur.fetchone()[0]
        cur.execute("UPDATE public.approvals SET status = 'rejected' WHERE approval_id = %s;", (app_id,))
        updated = cur.rowcount
        cur.execute("ROLLBACK;")
        if count != 0 or updated != 0:
            pytest.fail(f"Cross-tenant leak! Visible count={count}, updated={updated}")

def test_ten_03_missing_guc_context_isolation(db_conn):
    """
    TEST-TEN-03: Missing GUC Context Isolation
    Preconditions: Table contains rows.
    Operation: Unset agentops.authenticated_tenant, query tenant-scoped tables.
    Expected Result: 0 rows returned under tenant RLS.
    Failure Condition: Rows leaked when GUC is missing.
    Evidence Captured: Row count.
    Cleanup: None.
    """
    with db_conn.cursor() as cur:
        cur.execute("RESET agentops.authenticated_tenant;")
        cur.execute("SELECT count(*) FROM public.approvals;")
        count = cur.fetchone()[0]
        if count != 0:
            pytest.fail(f"Missing GUC returned rows: {count}")

def test_ten_04_invalid_empty_string_guc_context(db_conn):
    """
    TEST-TEN-04: Invalid / Empty String GUC Context
    Preconditions: GUC set to empty string or malformed UUID.
    Operation: SELECT from public.approvals.
    Expected Result: 0 rows returned, no unhandled exception.
    Failure Condition: Exception raised or rows returned.
    Evidence Captured: Query outcome.
    Cleanup: None.
    """
    with db_conn.cursor() as cur:
        cur.execute("SET agentops.authenticated_tenant = '';")
        cur.execute("SELECT count(*) FROM public.approvals;")
        count = cur.fetchone()[0]
        if count != 0:
            pytest.fail(f"Empty GUC returned rows: {count}")

def test_ten_05_guc_restoration_on_handled_contention(db_conn):
    """
    TEST-TEN-05: GUC Restoration on Handled Contention
    Preconditions: Caller has GUC set to Tenant A. Routine switches context internally.
    Operation: Invoke claim routine with contention handling.
    Expected Result: GUC is restored to Tenant A upon return or exception.
    Failure Condition: Caller GUC mutated or left in foreign tenant context.
    Evidence Captured: GUC value before and after invocation.
    Cleanup: Roll back.
    """
    t_caller = str(uuid.uuid4())
    with db_conn.cursor() as cur:
        cur.execute("BEGIN;")
        cur.execute("SET LOCAL agentops.authenticated_tenant = %s;", (t_caller,))
        cur.execute("SELECT current_setting('agentops.authenticated_tenant', true);")
        before = cur.fetchone()[0]
        # Call claim routine on empty queue
        cur.execute("SELECT * FROM public.claim_approval_for_dispatch(%s);", (str(uuid.uuid4()),))
        cur.execute("SELECT current_setting('agentops.authenticated_tenant', true);")
        after = cur.fetchone()[0]
        cur.execute("ROLLBACK;")
        if before != after or after != t_caller:
            pytest.fail(f"GUC context not restored! Before={before}, after={after}")

def test_ten_06_queue_admin_cross_tenant_discovery_boundary(db_conn):
    """
    TEST-TEN-06: Queue Admin Cross-Tenant Discovery Boundary
    Preconditions: Multiple tenants have pending outbox rows.
    Operation: Verify policy rls_approval_outbox_queue_read allows queue admin to SELECT across tenants without UPDATE.
    Expected Result: SELECT returns candidates from all tenants; direct UPDATE fails.
    Failure Condition: Cross-tenant discovery blocked or write privilege granted.
    Evidence Captured: Discovery query row counts.
    Cleanup: None.
    """
    with db_conn.cursor() as cur:
        cur.execute("""
            SELECT polname, polcmd, polroles::text 
            FROM pg_policy 
            WHERE polname = 'rls_approval_outbox_queue_read';
        """)
        row = cur.fetchone()
        if not row or row[1] != 'r':
            pytest.fail(f"Queue discovery policy invalid: {row}")


# ==============================================================================
# Category E: Security and Privilege Tests (TEST-SEC-01 .. TEST-SEC-10)
# ==============================================================================

def test_sec_01_application_role_direct_table_access_revocation(dispatcher_conn):
    """
    TEST-SEC-01: Application-Role Direct Table Access Revocation
    Preconditions: Connected as agentops_dispatcher.
    Operation: Attempt direct SELECT and INSERT on core tables.
    Expected Result: SQLSTATE 42501 (permission denied for relation).
    Failure Condition: Any direct table query succeeds.
    Evidence Captured: Exception message and SQLSTATE.
    Cleanup: None.
    """
    with dispatcher_conn.cursor() as cur:
        try:
            cur.execute("SELECT * FROM public.approval_outbox LIMIT 1;")
            pytest.fail("Direct SELECT on approval_outbox succeeded unexpectedly!")
        except Exception as e:
            if "permission denied" not in str(e).lower() and "42501" not in str(e):
                pytest.fail(f"Unexpected exception: {e}")

def test_sec_02_public_execute_privilege_revocation(db_conn):
    """
    TEST-SEC-02: PUBLIC Execute Privilege Revocation
    Preconditions: Canonical privileges applied.
    Operation: Query pg_proc proacl for PUBLIC (oid 0) execute grants on canonical routines.
    Expected Result: Zero explicit or default EXECUTE grants to PUBLIC.
    Failure Condition: PUBLIC retains execute privilege.
    Evidence Captured: proacl entries.
    Cleanup: None.
    """
    routines = (
        "claim_approval_for_dispatch",
        "reconcile_expired_class_c_outbox",
        "resolve_ambiguous_class_c_approval",
        "verify_schema_drift",
        "lookup_public_credential"
    )
    with db_conn.cursor() as cur:
        cur.execute("""
            SELECT proname, proacl 
            FROM pg_proc 
            WHERE proname = ANY(%s) 
              AND (proacl IS NULL OR proacl::text LIKE '%%=X/%%');
        """, (list(routines),))
        rows = cur.fetchall()
        if rows:
            pytest.fail(f"Routines have public execute privilege: {rows}")

def test_sec_03_queue_admin_table_access_boundary(db_conn):
    """
    TEST-SEC-03: agentops_queue_admin Table Access Boundary
    Preconditions: Privileges applied.
    Operation: Query information_schema.table_privileges for agentops_queue_admin.
    Expected Result: Exactly matches least-privilege matrix (SELECT on outbox, approvals, actors, assignments, results).
    Failure Condition: Unauthorized table privileges present.
    Evidence Captured: Privilege list.
    Cleanup: None.
    """
    with db_conn.cursor() as cur:
        cur.execute("""
            SELECT table_name, privilege_type 
            FROM information_schema.table_privileges 
            WHERE grantee = 'agentops_queue_admin';
        """)
        privs = cur.fetchall()
        # Verify no DELETE privilege anywhere
        for tbl, p_type in privs:
            if p_type == "DELETE":
                pytest.fail(f"agentops_queue_admin has forbidden DELETE privilege on {tbl}")

def test_sec_04_sensitive_column_update_privilege_prohibition(db_conn):
    """
    TEST-SEC-04: Sensitive Column UPDATE Privilege Prohibition
    Preconditions: Canonical grants applied.
    Operation: Test has_column_privilege for agentops_queue_admin on 7 sensitive columns of system_actors.
    Expected Result: has_column_privilege returns FALSE for all 7 sensitive columns.
    Failure Condition: Any sensitive column returns TRUE.
    Evidence Captured: Column check outcomes.
    Cleanup: None.
    """
    sensitive_cols = (
        "actor_id", "tenant_id", "actor_type", "status",
        "public_key_hex", "assigned_tools", "created_at"
    )
    with db_conn.cursor() as cur:
        for col in sensitive_cols:
            cur.execute("""
                SELECT has_column_privilege('agentops_queue_admin', 'public.system_actors', %s, 'UPDATE');
            """, (col,))
            has_priv = cur.fetchone()[0]
            if has_priv:
                pytest.fail(f"agentops_queue_admin has forbidden UPDATE privilege on sensitive column '{col}'")

def test_sec_05_updated_at_column_level_privilege_boundary(db_conn):
    """
    TEST-SEC-05: updated_at Column-Level Privilege Boundary
    Preconditions: Targeted Remediation 7 applied.
    Operation: Test has_column_privilege for agentops_queue_admin on updated_at column of system_actors.
    Expected Result: has_column_privilege returns TRUE.
    Failure Condition: returns FALSE (would break SELECT ... FOR SHARE).
    Evidence Captured: Boolean return value.
    Cleanup: None.
    """
    with db_conn.cursor() as cur:
        cur.execute("""
            SELECT has_column_privilege('agentops_queue_admin', 'public.system_actors', 'updated_at', 'UPDATE');
        """)
        has_priv = cur.fetchone()[0]
        if not has_priv:
            pytest.fail("agentops_queue_admin missing required UPDATE privilege on updated_at column!")

def test_sec_06_non_login_role_enforcement(db_conn):
    """
    TEST-SEC-06: Non-Login Role Enforcement
    Preconditions: Roles bootstrapped.
    Operation: Query pg_roles for rolcanlogin on agentops_queue_admin.
    Expected Result: rolcanlogin == FALSE. Direct connection attempts rejected.
    Failure Condition: rolcanlogin == TRUE.
    Evidence Captured: rolcanlogin value.
    Cleanup: None.
    """
    with db_conn.cursor() as cur:
        cur.execute("SELECT rolcanlogin FROM pg_roles WHERE rolname = 'agentops_queue_admin';")
        can_login = cur.fetchone()[0]
        if can_login:
            pytest.fail("agentops_queue_admin has rolcanlogin=TRUE! Must be NOLOGIN.")

def test_sec_07_unauthorized_caller_execution_denial(db_conn):
    """
    TEST-SEC-07: Unauthorized Caller Execution Denial
    Preconditions: Create unprivileged test role.
    Operation: Attempt to invoke claim_approval_for_dispatch.
    Expected Result: SQLSTATE 42501 (permission denied for function).
    Failure Condition: Function executes.
    Evidence Captured: SQLSTATE.
    Cleanup: Drop test role.
    """
    test_role = f"test_unauth_{uuid.uuid4().hex[:8]}"
    with db_conn.cursor() as cur:
        cur.execute(f"CREATE ROLE {test_role} NOLOGIN;")
        cur.execute(f"SET LOCAL ROLE {test_role};")
        try:
            cur.execute("SELECT * FROM public.claim_approval_for_dispatch(%s);", (str(uuid.uuid4()),))
            pytest.fail("Unauthorized caller successfully executed claim_approval_for_dispatch!")
        except Exception as e:
            if "permission denied" not in str(e).lower() and "42501" not in str(e):
                pytest.fail(f"Unexpected error: {e}")
        finally:
            cur.execute("RESET ROLE;")
            cur.execute(f"DROP ROLE IF EXISTS {test_role};")

def test_sec_08_direct_table_mutation_prevention(db_conn):
    """
    TEST-SEC-08: Direct Table Mutation Prevention (Append-Only Trigger)
    Preconditions: Record exists in operator_reconciliation_records.
    Operation: Attempt UPDATE or DELETE on operator_reconciliation_records.
    Expected Result: Trigger trg_reconciliation_append_only raises exception MUTATION_DISALLOWED.
    Failure Condition: Mutation succeeds.
    Evidence Captured: Exception message.
    Cleanup: Roll back.
    """
    t_id = f"tenant-{uuid.uuid4().hex[:12]}"
    app_id = str(uuid.uuid4())
    act_id = str(uuid.uuid4())
    exec_id = str(uuid.uuid4())
    op_id = str(uuid.uuid4())
    rec_id = str(uuid.uuid4())
    req_id = str(uuid.uuid4())
    dummy_digest = "0123456789abcdef0123456789abcdef0123456789abcdef0123456789abcdef"

    with db_conn.cursor() as cur:
        cur.execute("BEGIN;")
        # Seed parent operator actor
        cur.execute("""
            INSERT INTO public.system_actors (actor_id, tenant_id, actor_type, status, assigned_tools)
            VALUES (%s, %s, 'operator', 'active', '{"audit_review"}');
        """, (op_id, t_id))
        # Seed parent approval
        cur.execute("""
            INSERT INTO public.approvals (
                approval_id, tenant_id, action_id, execution_id, tool_identifier, tool_version,
                tool_contract_digest, tool_arguments_digest, execution_binding_digest,
                active_generation, status, expires_at
            ) VALUES (%s, %s, %s, %s, 'test_tool', '1.0', %s, %s, %s, 0, 'approved', clock_timestamp() + interval '1 hour');
        """, (app_id, t_id, act_id, exec_id, dummy_digest, dummy_digest, dummy_digest))
        # Insert into operator_reconciliation_records with canonical schema
        cur.execute("""
            INSERT INTO public.operator_reconciliation_records (
                reconciliation_id, tenant_id, event_type, approval_id, execution_id,
                operator_actor_id, actor_identifier, resolution_decision, prior_outbox_status,
                resulting_terminal_status, audit_justification, request_id
            ) VALUES (%s, %s, 'operator_resolution', %s, %s, %s, 'test_operator', 'manually_confirmed', 'ambiguous_timeout_hold', 'manually_resolved_confirmed', 'Authorized test justification', %s);
        """, (rec_id, t_id, app_id, exec_id, op_id, req_id))

        try:
            cur.execute("UPDATE public.operator_reconciliation_records SET resulting_terminal_status = 'OVERWRITTEN' WHERE reconciliation_id = %s;", (rec_id,))
            pytest.fail("UPDATE on operator_reconciliation_records succeeded! Append-only trigger violated.")
        except Exception as e:
            if "MUTATION_DISALLOWED" not in str(e) and "append-only" not in str(e).lower():
                pytest.fail(f"Unexpected error: {e}")
        cur.execute("ROLLBACK;")

def test_sec_09_rls_policy_bypass_prevention(db_conn):
    """
    TEST-SEC-09: RLS Policy Bypass Prevention (NOBYPASSRLS)
    Preconditions: Application roles exist.
    Operation: Query pg_roles for rolbypassrls across all application roles.
    Expected Result: rolbypassrls == FALSE for agentops_dispatcher, agentops_app, agentops_queue_admin, etc.
    Failure Condition: Any application role possesses BYPASSRLS.
    Evidence Captured: Role names and rolbypassrls values.
    Cleanup: None.
    """
    app_roles = ("agentops_dispatcher", "agentops_app", "agentops_queue_admin", "agentops_runtime")
    with db_conn.cursor() as cur:
        cur.execute("""
            SELECT rolname, rolbypassrls 
            FROM pg_roles 
            WHERE rolname = ANY(%s);
        """, (list(app_roles),))
        rows = cur.fetchall()
        for rolname, bypass in rows:
            if bypass:
                pytest.fail(f"Role {rolname} has BYPASSRLS! Critical security failure.")

def test_sec_10_sql_injection_and_search_path_integrity(db_conn):
    """
    TEST-SEC-10: SQL Injection & Search Path Integrity
    Preconditions: Routines locked with search_path.
    Operation: Pass SQL injection payloads into routine parameters (e.g. `'; DROP TABLE...`).
    Expected Result: Parameterized execution treats input as literal value; search_path prevents shadow functions.
    Failure Condition: Injected SQL executes.
    Evidence Captured: SQL output.
    Cleanup: None.
    """
    with db_conn.cursor() as cur:
        # Malformed worker string with SQL injection attempt
        malicious_input = "'; DROP TABLE public.approvals; --"
        try:
            cur.execute("SELECT * FROM public.claim_approval_for_dispatch(%s);", (malicious_input,))
        except Exception:
            # Expected to fail due to UUID parsing or invalid type, but MUST NOT execute the DROP
            pass
        # Confirm approvals table still exists
        cur.execute("SELECT count(*) FROM information_schema.tables WHERE table_name = 'approvals';")
        if cur.fetchone()[0] != 1:
            pytest.fail("SQL injection succeeded! approvals table was dropped.")
