# Scratch test for V3.9 outbox state invariants and fencing transitions

VALID_STATES = {"ready", "claimed", "in_flight", "completed", "failed_retryable", "dead_letter", "uncertain"}

LEGAL_TRANSITIONS = {
    "ready": {"claimed"},
    "claimed": {"in_flight", "ready"},
    "in_flight": {"completed", "failed_retryable", "dead_letter", "uncertain"},
    "failed_retryable": {"ready"},
    "uncertain": {"completed", "dead_letter"},
    "completed": set(),
    "dead_letter": set()
}

def validate_state_invariants(record: dict) -> bool:
    st = record.get("dispatch_status")
    if st not in VALID_STATES:
        return False
    
    # Check retry bounds
    retry_count = record.get("retry_count", 0)
    max_retries = record.get("max_retries", 3)
    if not (0 <= retry_count and 1 <= max_retries <= 10):
        return False
    
    # State-specific checks
    if st == "ready":
        return (
            record.get("worker_id") is None and
            record.get("lease_token") is None and
            record.get("claimed_at") is None and
            record.get("lease_expires_at") is None and
            record.get("dispatched_at") is None and
            record.get("completed_at") is None and
            record.get("uncertain_at") is None and
            record.get("result") is None and
            record.get("error_message") is None
        )
    elif st == "claimed":
        return (
            record.get("worker_id") is not None and
            record.get("lease_token") is not None and
            record.get("claimed_at") is not None and
            record.get("lease_expires_at") is not None and
            record.get("dispatched_at") is None and
            record.get("completed_at") is None and
            record.get("uncertain_at") is None and
            record.get("result") is None and
            record.get("error_message") is None
        )
    elif st == "in_flight":
        return (
            record.get("worker_id") is not None and
            record.get("lease_token") is not None and
            record.get("claimed_at") is not None and
            record.get("lease_expires_at") is not None and
            record.get("dispatched_at") is not None and
            record.get("completed_at") is None and
            record.get("uncertain_at") is None and
            record.get("result") is None and
            record.get("error_message") is None
        )
    elif st == "completed":
        return (
            record.get("worker_id") is not None and
            record.get("lease_token") is None and
            record.get("lease_expires_at") is None and
            record.get("dispatched_at") is not None and
            record.get("completed_at") is not None and
            record.get("completed_at") >= record.get("dispatched_at") and
            record.get("result") is not None and
            record.get("error_message") is None and
            record.get("uncertain_at") is None
        )
    elif st == "failed_retryable":
        return (
            record.get("lease_token") is None and
            record.get("lease_expires_at") is None and
            record.get("dispatched_at") is not None and
            record.get("error_message") is not None and
            record.get("completed_at") is None and
            record.get("uncertain_at") is None and
            retry_count < max_retries
        )
    elif st == "dead_letter":
        return (
            record.get("lease_token") is None and
            record.get("lease_expires_at") is None and
            record.get("dispatched_at") is not None and
            record.get("error_message") is not None and
            record.get("completed_at") is None and
            record.get("uncertain_at") is None and
            retry_count >= max_retries
        )
    elif st == "uncertain":
        return (
            record.get("is_idempotent") is False and
            record.get("lease_token") is None and
            record.get("lease_expires_at") is None and
            record.get("dispatched_at") is not None and
            record.get("uncertain_at") is not None and
            record.get("completed_at") is None
        )
    return False

def validate_transition(old_status: str, new_status: str) -> bool:
    if old_status in ("completed", "dead_letter"):
        return False # terminal immutable
    return new_status in LEGAL_TRANSITIONS.get(old_status, set())

print("=== Running Outbox Invariant and Transition DAG Tests ===")
# Test 1: ready record
r_ready = {
    "dispatch_status": "ready",
    "worker_id": None, "lease_token": None, "claimed_at": None, "lease_expires_at": None,
    "dispatched_at": None, "completed_at": None, "uncertain_at": None, "result": None, "error_message": None,
    "retry_count": 0, "max_retries": 3, "is_idempotent": False
}
assert validate_state_invariants(r_ready) is True

# Test 2: invalid ready record with worker_id
r_bad_ready = r_ready.copy()
r_bad_ready["worker_id"] = "worker-01"
assert validate_state_invariants(r_bad_ready) is False

# Test 3: transition DAG validation
assert validate_transition("ready", "claimed") is True
assert validate_transition("ready", "completed") is False
assert validate_transition("claimed", "in_flight") is True
assert validate_transition("in_flight", "completed") is True
assert validate_transition("in_flight", "uncertain") is True
assert validate_transition("uncertain", "completed") is True
assert validate_transition("completed", "ready") is False
assert validate_transition("completed", "claimed") is False

print("Outbox invariant tests passed successfully.")
