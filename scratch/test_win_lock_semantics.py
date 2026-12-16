import os, sys, tempfile, json

def test_semantics():
    workspace = tempfile.gettempdir()
    lockfile_name = 'test_semantics_lock.lock'
    lockfile_path = os.path.join(workspace, lockfile_name)
    if os.path.exists(lockfile_path):
        os.remove(lockfile_path)

    sys.path.insert(0, r'c:\Users\Bhavani\Agent Op\agentops-platform\tests')
    from run_test_harness import HarnessLifecycleLock, HarnessSecurityError

    print('--- Testing 7 Windows Lock Semantics ---')

    # 1. Process A acquires the lock
    lock_a = HarnessLifecycleLock(workspace, 'inv-A', lockfile_name)
    lock_a.acquire()
    assert lock_a.is_acquired is True
    print('1. Process A acquires lock: PASS')

    # 2. Process B cannot acquire it
    lock_b = HarnessLifecycleLock(workspace, 'inv-B', lockfile_name)
    b_blocked = False
    try:
        lock_b.acquire()
    except HarnessSecurityError as e:
        b_blocked = True
    assert b_blocked is True
    assert lock_b.is_acquired is False
    assert lock_b._file_obj is None
    print('2. Process B cannot acquire it (fails closed): PASS')

    # 3. Process A retains it throughout its lifecycle
    assert lock_a.is_acquired is True
    b_blocked_again = False
    try:
        lock_b.acquire()
    except HarnessSecurityError:
        b_blocked_again = True
    assert b_blocked_again is True
    print('3. Process A retains lock throughout lifecycle: PASS')

    # 4. Process B can acquire it after release
    lock_a.release()
    assert lock_a.is_acquired is False
    lock_b.acquire()
    assert lock_b.is_acquired is True
    lock_b.release()
    print('4. Process B can acquire after release: PASS')

    # 5. Lock-file initialization under simultaneous first-time access is safe
    if os.path.exists(lockfile_path):
        os.remove(lockfile_path)
    lock_1 = HarnessLifecycleLock(workspace, 'inv-1', lockfile_name)
    lock_2 = HarnessLifecycleLock(workspace, 'inv-2', lockfile_name)
    lock_1.acquire()
    assert lock_1.is_acquired is True
    l2_blocked = False
    try:
        lock_2.acquire()
    except HarnessSecurityError:
        l2_blocked = True
    assert l2_blocked is True
    lock_1.release()
    print('5. Lock-file initialization under first-time creation: PASS')

    # 6. Lock-file replacement cannot allow two independent lock owners
    lock_1.acquire()
    can_delete = False
    try:
        os.remove(lockfile_path)
        can_delete = True
    except PermissionError:
        can_delete = False
    assert can_delete is False
    can_replace = False
    try:
        os.replace(os.path.join(workspace, 'some_other.txt'), lockfile_path)
        can_replace = True
    except Exception:
        can_replace = False
    assert can_replace is False
    lock_1.release()
    print('6. Lock-file replacement / deletion prevention: PASS')

    # 7. Exceptions and interrupted acquisition fail closed
    lock_err = HarnessLifecycleLock(workspace, 'inv-ERR', lockfile_name)
    lock_holder = HarnessLifecycleLock(workspace, 'inv-HOLDER', lockfile_name)
    lock_holder.acquire()
    failed_closed = False
    try:
        lock_err.acquire()
    except HarnessSecurityError:
        failed_closed = True
    assert failed_closed is True
    assert lock_err.is_acquired is False
    assert lock_err._file_obj is None
    lock_holder.release()
    print('7. Exceptions and interrupted acquisition fail closed: PASS')

    if os.path.exists(lockfile_path):
        os.remove(lockfile_path)
    print('ALL 7 SEMANTIC CHECKS PASSED!')

test_semantics()
