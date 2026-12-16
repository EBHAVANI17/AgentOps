# pyrefly: ignore-errors
# test_connection_guards_negative.py
# Adversarial negative verification of the Phase 2.5 PostgreSQL 16 Test Connection Guards.

import os
import sys

# Add tests/db to sys.path
sys.path.insert(0, os.path.abspath("agentops-platform/tests/db"))

from test_schema_and_security import validate_test_connection_config, ConnectionSecurityError

def run_negative_tests():
    print("================================================================================")
    print("AGENTOPS PHASE 2.5 — CONNECTION GUARD ADVERSARIAL NEGATIVE TEST SUITE")
    print("================================================================================")

    negative_test_cases = [
        # (Name, host, port, db, url, expected_error_substring)
        ("Reject Default Port 5432", "127.0.0.1", "5432", "agentops_test", None, "Must be strictly 54329"),
        ("Reject Dev Port 5433", "127.0.0.1", "5433", "agentops_test", None, "Must be strictly 54329"),
        ("Reject Random High Port 54330", "127.0.0.1", "54330", "agentops_test", None, "Must be strictly 54329"),
        ("Reject Dev Database 'agentops'", "127.0.0.1", "54329", "agentops", None, "Must be strictly 'agentops_test'"),
        ("Reject Postgres Default DB 'postgres'", "127.0.0.1", "54329", "postgres", None, "Must be strictly 'agentops_test'"),
        ("Reject Generic DB 'test'", "127.0.0.1", "54329", "test", None, "Must be strictly 'agentops_test'"),
        ("Reject Remote Host 192.168.1.100", "192.168.1.100", "54329", "agentops_test", None, "Must be strictly 127.0.0.1 or localhost"),
        ("Reject Broadcast Host 0.0.0.0", "0.0.0.0", "54329", "agentops_test", None, "Must be strictly 127.0.0.1 or localhost"),
        ("Reject Domain Name db.example.com", "db.example.com", "54329", "agentops_test", None, "Must be strictly 127.0.0.1 or localhost"),
        ("Reject Empty Host String", "", "54329", "agentops_test", None, "missing or empty"),
        ("Reject Empty Port String", "127.0.0.1", "", "agentops_test", None, "missing or empty"),
        ("Reject Non-Integer Port 'invalid'", "127.0.0.1", "invalid", "agentops_test", None, "not a valid integer"),
        ("Reject Empty Database String", "127.0.0.1", "54329", "", None, "missing or empty"),
        ("Reject URL with Dev Port 5433", None, None, None, "postgresql://user:pw@127.0.0.1:5433/agentops_test", "port '5433' must be 54329"),
        ("Reject URL with Default Port 5432", None, None, None, "postgresql://user:pw@127.0.0.1:5432/agentops_test", "port '5432' must be 54329"),
        ("Reject URL with Dev DB 'agentops'", None, None, None, "postgresql://user:pw@127.0.0.1:54329/agentops", "database 'agentops' must be 'agentops_test'"),
        ("Reject URL with Remote Host", None, None, None, "postgresql://user:pw@remote.host:54329/agentops_test", "must be 127.0.0.1 or localhost"),
        ("Reject URL with HTTP Scheme", None, None, None, "http://127.0.0.1:54329/agentops_test", "Invalid URL scheme 'http'"),
    ]

    passed_negatives = 0
    for name, host, port, db, url, expected_err in negative_test_cases:
        try:
            # Clear env vars that might interfere
            old_h = os.environ.pop("AGENTOPS_DB_HOST", None)
            old_p = os.environ.pop("AGENTOPS_DB_PORT", None)
            old_d = os.environ.pop("AGENTOPS_DB_NAME", None)
            
            validate_test_connection_config(host=host, port=port, database=db, url=url)
            print(f"FAIL [Negative Test Breached]: {name} did not raise ConnectionSecurityError!")
        except ConnectionSecurityError as e:
            if expected_err.lower() in str(e).lower():
                print(f"PASS [Blocked]: {name:38s} -> {str(e)[:55]}...")
                passed_negatives += 1
            else:
                print(f"FAIL [Wrong Error]: {name} -> Got: {e}, expected: {expected_err}")
        except Exception as e:
            print(f"FAIL [Unexpected Exception]: {name} -> {type(e).__name__}: {e}")
        finally:
            if old_h: os.environ["AGENTOPS_DB_HOST"] = old_h
            if old_p: os.environ["AGENTOPS_DB_PORT"] = old_p
            if old_d: os.environ["AGENTOPS_DB_NAME"] = old_d

    print(f"\nNegative Test Results: {passed_negatives}/{len(negative_test_cases)} attack vectors blocked.")
    assert passed_negatives == len(negative_test_cases), "Not all negative tests passed!"

    # Positive Test Case
    print("\n--- Positive Test Case Verification ---")
    valid_res = validate_test_connection_config(
        host="127.0.0.1", port="54329", database="agentops_test",
        url="postgresql://user:pw@127.0.0.1:54329/agentops_test"
    )
    print(f"PASS: Valid configuration accepted cleanly: {valid_res}")

    print("\n================================================================================")
    print("ALL CONNECTION GUARD NEGATIVE AND POSITIVE TESTS PASSED (FAIL-CLOSED VERIFIED)")
    print("================================================================================")

if __name__ == "__main__":
    run_negative_tests()
