# Scratch test for V3.9 actor integrity and dual-event model

def simulate_event_logging(event_table: str, event_data: dict, agents_db: set, operators_db: set, approvals_db: set):
    """
    Simulates PostgreSQL constraint and foreign key validation for:
    - public.approval_events (Lifecycle)
    - public.security_denial_events (Security Denials)
    """
    tenant_id = event_data.get("tenant_id")
    
    if event_table == "approval_events":
        appr_id = event_data.get("approval_id")
        if (tenant_id, appr_id) not in approvals_db:
            raise ValueError(f"FK violation: approval ({tenant_id}, {appr_id}) not found")
        
        actor_type = event_data.get("actor_type")
        agent_id = event_data.get("agent_actor_id")
        operator_id = event_data.get("operator_actor_id")
        
        # Check constraint: ck_approval_events_actor
        if actor_type == "agent":
            if not agent_id or operator_id is not None:
                raise ValueError("Constraint violation: agent actor requires agent_actor_id and NULL operator_actor_id")
            if (tenant_id, agent_id) not in agents_db:
                raise ValueError(f"FK violation: agent ({tenant_id}, {agent_id}) not found")
        elif actor_type == "operator":
            if not operator_id or agent_id is not None:
                raise ValueError("Constraint violation: operator actor requires operator_actor_id and NULL agent_actor_id")
            if (tenant_id, operator_id) not in operators_db:
                raise ValueError(f"FK violation: operator ({tenant_id}, {operator_id}) not found")
        elif actor_type == "system":
            if agent_id is not None or operator_id is not None:
                raise ValueError("Constraint violation: system actor requires NULL agent and operator IDs")
        else:
            raise ValueError(f"Invalid actor_type: {actor_type}")
        return "approval_event_logged"
        
    elif event_table == "security_denial_events":
        # No foreign keys on approval_id or actor_id!
        # Requires tenant_id, denial_code, attempted_action, timestamp
        if not tenant_id or not event_data.get("denial_code") or not event_data.get("attempted_action"):
            raise ValueError("Constraint violation: missing required security denial fields")
        return "security_denial_logged"
    else:
        raise ValueError(f"Unknown table {event_table}")

print("=== Running V3.9 Actor Integrity & Dual Event Tests ===")
agents = {("tenant-alpha", "agent-01"), ("tenant-alpha", "agent-02")}
operators = {("tenant-alpha", "operator-alice")}
approvals = {("tenant-alpha", "appr-100")}

# 1. Valid Agent Approval Event
ev_agent = {
    "tenant_id": "tenant-alpha", "approval_id": "appr-100",
    "actor_type": "agent", "agent_actor_id": "agent-01", "operator_actor_id": None,
    "event_type": "approved"
}
assert simulate_event_logging("approval_events", ev_agent, agents, operators, approvals) == "approval_event_logged"

# 2. Valid Operator Reconciliation Event
ev_op = {
    "tenant_id": "tenant-alpha", "approval_id": "appr-100",
    "actor_type": "operator", "agent_actor_id": None, "operator_actor_id": "operator-alice",
    "event_type": "dispatch_reconciled"
}
assert simulate_event_logging("approval_events", ev_op, agents, operators, approvals) == "approval_event_logged"

# 3. Valid System Sweeper Event
ev_sys = {
    "tenant_id": "tenant-alpha", "approval_id": "appr-100",
    "actor_type": "system", "agent_actor_id": None, "operator_actor_id": None,
    "event_type": "expired"
}
assert simulate_event_logging("approval_events", ev_sys, agents, operators, approvals) == "approval_event_logged"

# 4. Unknown approval attempted -> Security Denial Event logged cleanly without FK error
denial_unknown_appr = {
    "tenant_id": "tenant-alpha", "attempted_approval_id": "non-existent-appr",
    "attempted_actor_id": "agent-01", "attempted_action": "approval:consume",
    "denial_code": "APPROVAL_NOT_FOUND"
}
assert simulate_event_logging("security_denial_events", denial_unknown_appr, agents, operators, approvals) == "security_denial_logged"

# 5. Unknown agent attempted -> Security Denial Event logged cleanly without FK error
denial_unknown_agent = {
    "tenant_id": "tenant-alpha", "attempted_approval_id": "appr-100",
    "attempted_actor_id": "phantom-agent", "attempted_action": "approval:consume",
    "denial_code": "AGENT_NOT_FOUND"
}
assert simulate_event_logging("security_denial_events", denial_unknown_agent, agents, operators, approvals) == "security_denial_logged"

print("Actor integrity & dual-event model tests passed successfully.")
