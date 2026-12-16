# Scratch test for V3.9 fencing counter and lease ownership

class DispatchWorkerSimulator:
    def __init__(self):
        self.dispatches = {} # dispatch_id -> record
        
    def create_dispatch(self, dispatch_id: str, tenant_id: str, payload: dict):
        self.dispatches[dispatch_id] = {
            "dispatch_id": dispatch_id,
            "tenant_id": tenant_id,
            "payload": payload,
            "dispatch_status": "ready",
            "fencing_counter": 1,
            "worker_id": None,
            "lease_token": None,
            "lease_expires_at": 0
        }
        
    def claim(self, dispatch_id: str, worker_id: str, now: int, lease_duration: int = 30):
        rec = self.dispatches[dispatch_id]
        if rec["dispatch_status"] not in ("ready", "failed_retryable"):
            # Check if lease expired
            if rec["lease_expires_at"] >= now:
                raise ValueError("Cannot claim: dispatch not ready or lease still active")
        
        # Advance fencing counter monotonically
        rec["fencing_counter"] += 1
        rec["dispatch_status"] = "claimed"
        rec["worker_id"] = worker_id
        import uuid
        rec["lease_token"] = str(uuid.uuid4())
        rec["lease_expires_at"] = now + lease_duration
        return rec["lease_token"], rec["fencing_counter"]
        
    def complete(self, dispatch_id: str, worker_id: str, lease_token: str, fencing_counter: int, result: dict, now: int):
        rec = self.dispatches[dispatch_id]
        if rec["dispatch_status"] != "in_flight":
            raise ValueError(f"Cannot complete: status is {rec['dispatch_status']}")
        if rec["lease_token"] != lease_token:
            raise ValueError("Stale lease token: another worker claimed the dispatch")
        if rec["fencing_counter"] != fencing_counter:
            raise ValueError("Stale fencing counter: request is fenced out")
        if rec["lease_expires_at"] < now:
            raise ValueError("Lease expired before completion commit")
            
        rec["dispatch_status"] = "completed"
        rec["lease_token"] = None
        rec["result"] = result
        return True

print("=== Running V3.9 Fencing & Lease Simulator ===")
sim = DispatchWorkerSimulator()
sim.create_dispatch("d-1", "tenant-alpha", {"tool": "backup"})

# Worker 1 claims at t=100
token_w1, fence_w1 = sim.claim("d-1", "worker-1", now=100)
assert fence_w1 == 2
sim.dispatches["d-1"]["dispatch_status"] = "in_flight"

# Worker 1 experiences network stall; lease expires at t=130
# Worker 2 reclaims at t=135
token_w2, fence_w2 = sim.claim("d-1", "worker-2", now=135)
assert fence_w2 == 3
sim.dispatches["d-1"]["dispatch_status"] = "in_flight"

# Worker 1 wakes up at t=140 and tries to complete
try:
    sim.complete("d-1", "worker-1", token_w1, fence_w1, {"status": "ok"}, now=140)
    assert False, "Worker 1 should have been fenced out!"
except ValueError as e:
    print("Worker 1 properly rejected by lease & fence:", e)

# Worker 2 completes at t=142
res = sim.complete("d-1", "worker-2", token_w2, fence_w2, {"status": "ok"}, now=142)
assert res is True
print("Worker 2 completed successfully. Fencing simulation verified.")
