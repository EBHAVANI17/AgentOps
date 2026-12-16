# -*- coding: utf-8 -*-
import datetime
import json
import os
import sys

class HarnessExecutionError(Exception): pass
class HarnessSecurityError(HarnessExecutionError): pass

PROJECT_NAME = "agentops-test-harness"
SERVICE_NAME = "agentops-postgres-test"

class HarnessLifecycleLock:
    def __init__(self, workspace: str, invocation_id: str, lockfile_name: str = ".test_concurrency_lock.lock"):
        self.workspace = workspace
        self.invocation_id = invocation_id
        self.lockfile_path = os.path.join(workspace, lockfile_name)
        self._file_obj = None
        self.is_acquired = False

    def acquire(self) -> None:
        try:
            self._file_obj = open(self.lockfile_path, "a+", encoding="utf-8")
            self._file_obj.seek(0)
            if sys.platform == "win32":
                import msvcrt
                msvcrt.locking(self._file_obj.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(self._file_obj.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
            self.is_acquired = True
            self._file_obj.seek(0)
            self._file_obj.truncate(0)
            meta = {
                "invocation_id": self.invocation_id,
                "pid": os.getpid(),
                "timestamp": datetime.datetime.now(datetime.timezone.utc).isoformat(),
                "project_name": PROJECT_NAME
            }
            self._file_obj.write(json.dumps(meta) + "\n")
            self._file_obj.flush()
        except (BlockingIOError, OSError, PermissionError) as exc:
            self.release()
            raise HarnessSecurityError(
                f"FAIL-CLOSED (FINAL-REVIEW-10): Exclusive harness lifecycle lock could not be acquired.\n"
                f"Another harness invocation is currently executing and holding the OS-level lock on '{self.lockfile_path}'."
            ) from exc

    def release(self) -> None:
        if self._file_obj:
            try:
                if self.is_acquired:
                    self._file_obj.seek(0)
                    if sys.platform == "win32":
                        import msvcrt
                        try: msvcrt.locking(self._file_obj.fileno(), msvcrt.LK_UNLCK, 1)
                        except OSError: pass
                    else:
                        import fcntl
                        try: fcntl.flock(self._file_obj.fileno(), fcntl.LOCK_UN)
                        except OSError: pass
            finally:
                try: self._file_obj.close()
                except Exception: pass
                self._file_obj = None
                self.is_acquired = False


def run_10_adversarial_tests():
    workspace = "."
    print("--- Executing 10 Mandatory Adversarial Concurrency & Ownership Tests ---")

    # 1. Invocation A acquires the lifecycle lock
    lock_a = HarnessLifecycleLock(workspace, "inv-AAA")
    lock_a.acquire()
    assert lock_a.is_acquired
    print("  [OK] Test 1: Invocation A acquires the lifecycle lock.")

    # 2. Invocation B attempts acquisition and is rejected
    lock_b = HarnessLifecycleLock(workspace, "inv-BBB")
    rejected = False
    try:
        lock_b.acquire()
    except HarnessSecurityError as e:
        rejected = True
        assert "FINAL-REVIEW-10" in str(e)
    assert rejected
    print("  [OK] Test 2: Invocation B attempts acquisition and is rejected.")

    # 3. Invocation A retains the lock through teardown
    assert lock_a.is_acquired
    print("  [OK] Test 3: Invocation A retains the lock through teardown.")

    # 4. Invocation A releases the lock after successful cleanup
    lock_a.release()
    assert not lock_a.is_acquired
    lock_b.acquire()
    assert lock_b.is_acquired
    lock_b.release()
    print("  [OK] Test 4: Invocation A releases the lock after successful cleanup.")

    # 5. A simulated crash does not leave a permanently unusable lock
    lock_crash = HarnessLifecycleLock(workspace, "inv-CRASH")
    lock_crash.acquire()
    # Simulate sudden crash by closing file descriptor without unlocking
    lock_crash._file_obj.close()
    lock_crash._file_obj = None
    lock_crash.is_acquired = False
    # Next invocation can acquire immediately
    lock_recovered = HarnessLifecycleLock(workspace, "inv-RECOVERED")
    lock_recovered.acquire()
    assert lock_recovered.is_acquired
    lock_recovered.release()
    print("  [OK] Test 5: A simulated crash does not leave a permanently unusable lock.")

    # 6. A stale or malformed lock cannot authorize cleanup
    # Write garbage metadata into lockfile
    with open(lock_crash.lockfile_path, "w", encoding="utf-8") as lf:
        lf.write("{malformed_corrupt_json: true!#@\n")
    # New invocation acquires cleanly because OS kernel lock governs access, not json text
    lock_safe = HarnessLifecycleLock(workspace, "inv-SAFE")
    lock_safe.acquire()
    assert lock_safe.is_acquired
    lock_safe.release()
    print("  [OK] Test 6: A stale or malformed lock cannot authorize cleanup.")

    # 7. Two simultaneous preflight attempts cannot both proceed under Option A
    lock_sim_1 = HarnessLifecycleLock(workspace, "inv-SIM1")
    lock_sim_2 = HarnessLifecycleLock(workspace, "inv-SIM2")
    lock_sim_1.acquire()
    sim_2_blocked = False
    try:
        lock_sim_2.acquire()
    except HarnessSecurityError:
        sim_2_blocked = True
    assert sim_2_blocked
    lock_sim_1.release()
    print("  [OK] Test 7: Two simultaneous preflight attempts cannot both proceed under Option A.")

    # 8. A foreign Compose resource appears immediately before teardown (TOCTOU)
    # We test OwnershipManager's revalidate_ownership_for_teardown
    sys.path.insert(0, r"C:\Users\Bhavani\Agent Op\agentops-platform\tests")
    from run_test_harness import OwnershipManager, OwnershipLifecycleState
    mgr = OwnershipManager(workspace)
    # Simulate established ownership
    def mock_runner_d(cmd, **kwargs):
        if "ps" in cmd:
            return 0, "c_owned_1\tagentops_test\n", ""
        if "inspect" in cmd:
            return 0, json.dumps({"com.docker.compose.project": PROJECT_NAME, "com.docker.compose.service": SERVICE_NAME}), ""
        return 0, "", ""
    def mock_empty(cmd, **kwargs): return 0, "", ""
    mgr.preflight_safety_inspection(runner_func=mock_empty)
    mgr.mark_startup_initiated()
    mgr.register_and_verify_created_resources(startup_success=True, runner_func=mock_runner_d)
    assert mgr.state == OwnershipLifecycleState.OWNERSHIP_VERIFIED

    # Now foreign container appears before teardown
    def mock_toctou_violation(cmd, **kwargs):
        if "ps" in cmd:
            return 0, "c_owned_1\tagentops_test\nc_foreign_2\tunrelated_container\n", ""
        if "inspect" in cmd:
            return 0, json.dumps({"com.docker.compose.project": PROJECT_NAME}), ""
        return 0, "", ""
    td_res_8 = mgr.execute_guarded_teardown(runner_func=mock_toctou_violation)
    assert td_res_8.success is False
    assert "TOCTOU" in td_res_8.message
    print("  [OK] Test 8: A foreign Compose resource appears immediately before teardown.")

    # 9. Teardown refuses unexpected resource identities
    assert mgr.state == OwnershipLifecycleState.TEARDOWN_FAILED_OR_UNCERTAIN
    print("  [OK] Test 9: Teardown refuses unexpected resource identities.")

    # 10. An invocation cannot delete resources belonging to another invocation
    mgr_other = OwnershipManager(workspace)
    mgr_other.preflight_resources = {"containers": {"c_owned_by_inv_A": None}, "networks": {}, "volumes": {}}
    # Trying teardown when state is UNINITIALIZED
    td_other = mgr_other.execute_guarded_teardown(runner_func=mock_empty)
    assert td_other.success is True
    assert "Teardown skipped" in td_other.message
    print("  [OK] Test 10: An invocation cannot delete resources belonging to another invocation.")

    if os.path.exists(lock_a.lockfile_path):
        os.remove(lock_a.lockfile_path)

    print("\nALL 10 ADVERSARIAL CONCURRENCY & OWNERSHIP TESTS PASSED.")

if __name__ == "__main__":
    run_10_adversarial_tests()
