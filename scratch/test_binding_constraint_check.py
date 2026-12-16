#!/usr/bin/env python3
"""
Test Suite for Corrected PostgreSQL Execution-Binding Check Constraint (T1-R13)
Author: AgentOps Security Engineering
Phase 2.5: Track 1 Compliance Suite (V3.1 Targeted SQL & Security Correction)

Evaluates the exact logic of the fail-closed constraint:
1. Valid 12-key envelope -> PASS
2. Missing key -> FAIL
3. Additional key -> FAIL
4. Non-object JSONB -> FAIL
5. Missing value (SQL NULL) -> FAIL
6. JSON null value -> FAIL
7. Numeric value instead of string -> FAIL
8. Boolean value instead of string -> FAIL
9. Incorrect tenant -> FAIL
10. Incorrect actor identity -> FAIL
11. Incorrect execution ID -> FAIL
12. Incorrect tool version -> FAIL
13. Malformed UUID in tenant_id -> FAIL
14. Malformed UUID in execution_id -> FAIL
15. Malformed UUID in action_id -> FAIL
"""

import json
import re
import sys

REQUIRED_KEYS = [
    'binding_version', 'tenant_id', 'action_id', 'execution_id',
    'requesting_actor_type', 'requesting_actor_id', 'tool_identifier',
    'tool_version', 'tool_contract_digest', 'tool_arguments_digest',
    'idempotency_token_digest', 'target_resource'
]

UUID_REGEX = re.compile(r'^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$', re.IGNORECASE)


def evaluate_pg_binding_constraint(
    execution_binding,
    tenant_id,
    action_id,
    execution_id,
    requesting_actor_type,
    requesting_agent_id,
    requesting_operator_id,
    tool_identifier,
    tool_version,
    tool_contract_digest,
    tool_arguments_digest,
    idempotency_token_digest,
    target_resource
):
    """
    Exact simulation of PostgreSQL 10+ CHECK constraint:
    CONSTRAINT ck_approvals_binding_consistency CHECK (
        (
            -- 1. Must be JSONB object
            jsonb_typeof(execution_binding) = 'object' AND

            -- 2. All 12 required keys present
            execution_binding ?& array[...] AND

            -- 3. No extra keys: (execution_binding - array[...]) = '{}'::jsonb (PostgreSQL 10+)

            -- 4. All 12 values have JSON type 'string'
            jsonb_typeof(execution_binding -> 'binding_version') = 'string' AND ...

            -- 5. Version '1'
            (execution_binding ->> 'binding_version') = '1' AND

            -- 6. Relational matches (comparing as text to avoid unhandled cast aborts)
            (execution_binding ->> 'tenant_id') = tenant_id::text AND
            (execution_binding ->> 'action_id') = action_id::text AND
            (execution_binding ->> 'execution_id') = execution_id::text AND
            ...

            -- 7. Actor mutual exclusivity & identity match
        ) IS TRUE
    )
    """
    # 0. Check for SQL NULL
    if execution_binding is None:
        return False
    
    # 1. jsonb_typeof(execution_binding) = 'object'
    if not isinstance(execution_binding, dict):
        return False

    # 2. All 12 required keys present (execution_binding ?& array[...])
    for k in REQUIRED_KEYS:
        if k not in execution_binding:
            return False

    # 3. No extra keys: execution_binding - array[...] = '{}' (PostgreSQL 10+)
    extra_keys = set(execution_binding.keys()) - set(REQUIRED_KEYS)
    if len(extra_keys) > 0:
        return False

    # 4. All 12 values must have JSON type 'string' (jsonb_typeof(v) = 'string')
    for k in REQUIRED_KEYS:
        v = execution_binding[k]
        # In JSONB, None translates to JSON null (typeof = 'null')
        # Numbers, booleans, dicts, lists are not string
        if not isinstance(v, str) or isinstance(v, bool):
            return False

    # 5. Version '1'
    if execution_binding.get('binding_version') != '1':
        return False

    # 6. Relational column matches & UUID validation
    # If the relational column is a UUID, comparing (binding ->> 'field') = col::text
    # ensures safe text comparison. If binding has a malformed UUID, it will not match col::text.
    binding_tenant = execution_binding.get('tenant_id')
    binding_action = execution_binding.get('action_id')
    binding_exec = execution_binding.get('execution_id')

    # UUID format checks (fail-closed if malformed)
    if not UUID_REGEX.match(binding_tenant) or not UUID_REGEX.match(tenant_id):
        return False
    if not UUID_REGEX.match(binding_action) or not UUID_REGEX.match(str(action_id)):
        return False
    if not UUID_REGEX.match(binding_exec) or not UUID_REGEX.match(str(execution_id)):
        return False

    if binding_tenant != tenant_id:
        return False
    if binding_action != str(action_id):
        return False
    if binding_exec != str(execution_id):
        return False
    if execution_binding.get('tool_identifier') != tool_identifier:
        return False
    if execution_binding.get('tool_version') != tool_version:
        return False
    if execution_binding.get('tool_contract_digest') != tool_contract_digest:
        return False
    if execution_binding.get('tool_arguments_digest') != tool_arguments_digest:
        return False
    if execution_binding.get('idempotency_token_digest') != idempotency_token_digest:
        return False
    if execution_binding.get('target_resource') != target_resource:
        return False

    # 7. Requesting actor mutual exclusivity and exact ID match
    binding_actor_type = execution_binding.get('requesting_actor_type')
    binding_actor_id = execution_binding.get('requesting_actor_id')

    if requesting_actor_type == 'agent':
        if not (requesting_agent_id is not None and requesting_operator_id is None):
            return False
        if binding_actor_type != 'agent' or binding_actor_id != requesting_agent_id:
            return False
    elif requesting_actor_type == 'operator':
        if not (requesting_operator_id is not None and requesting_agent_id is None):
            return False
        if binding_actor_type != 'operator' or binding_actor_id != requesting_operator_id:
            return False
    else:
        return False

    return True


def run_all_tests():
    print("=" * 80)
    print("TESTING CORRECTED POSTGRESQL BINDING CHECK CONSTRAINT (T1-R13 / V3.1)")
    print("=" * 80)

    # Base valid inputs
    base_tenant = "11111111-1111-1111-1111-111111111111"
    base_action = "9b1deb4d-3b7d-4bad-9bdd-2b0d7b3dcb6d"
    base_exec = "3f8d3840-7e3e-4d43-9831-29471f54cf21"
    base_tool_id = "database_migration_tool"
    base_tool_ver = "1.2.0"
    base_tool_contract = "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
    base_tool_args = "c4c5881652e73a647da6e3b5beeb094b2937cf75a48d05bdc727797ee5ac8869"
    base_idem = "a591a6d40bf420404a011733cfb7b190d62c65bf0bcda32b57b277d9ad9f146e"
    base_target = "production_rds_cluster"

    valid_binding = {
        "binding_version": "1",
        "tenant_id": base_tenant,
        "action_id": base_action,
        "execution_id": base_exec,
        "requesting_actor_type": "agent",
        "requesting_actor_id": "agent-orchestrator-01",
        "tool_identifier": base_tool_id,
        "tool_version": base_tool_ver,
        "tool_contract_digest": base_tool_contract,
        "tool_arguments_digest": base_tool_args,
        "idempotency_token_digest": base_idem,
        "target_resource": base_target
    }

    tests = [
        ("1. Valid 12-key envelope", valid_binding, base_tenant, base_action, base_exec, "agent", "agent-orchestrator-01", None, base_tool_id, base_tool_ver, base_tool_contract, base_tool_args, base_idem, base_target, True),
        
        ("2. Missing key ('target_resource' omitted)", {k: v for k, v in valid_binding.items() if k != "target_resource"}, base_tenant, base_action, base_exec, "agent", "agent-orchestrator-01", None, base_tool_id, base_tool_ver, base_tool_contract, base_tool_args, base_idem, base_target, False),
        
        ("3. Additional key ('extra': 'exploit')", {**valid_binding, "extra": "exploit"}, base_tenant, base_action, base_exec, "agent", "agent-orchestrator-01", None, base_tool_id, base_tool_ver, base_tool_contract, base_tool_args, base_idem, base_target, False),
        
        ("4. Non-object JSONB (array)", ["binding_version", "1"], base_tenant, base_action, base_exec, "agent", "agent-orchestrator-01", None, base_tool_id, base_tool_ver, base_tool_contract, base_tool_args, base_idem, base_target, False),
        
        ("5. Missing value (SQL NULL binding)", None, base_tenant, base_action, base_exec, "agent", "agent-orchestrator-01", None, base_tool_id, base_tool_ver, base_tool_contract, base_tool_args, base_idem, base_target, False),
        
        ("6. JSON null ('tool_arguments_digest': null)", {**valid_binding, "tool_arguments_digest": None}, base_tenant, base_action, base_exec, "agent", "agent-orchestrator-01", None, base_tool_id, base_tool_ver, base_tool_contract, base_tool_args, base_idem, base_target, False),
        
        ("7. Numeric value instead of string ('binding_version': 1)", {**valid_binding, "binding_version": 1}, base_tenant, base_action, base_exec, "agent", "agent-orchestrator-01", None, base_tool_id, base_tool_ver, base_tool_contract, base_tool_args, base_idem, base_target, False),
        
        ("8. Boolean value instead of string ('binding_version': True)", {**valid_binding, "binding_version": True}, base_tenant, base_action, base_exec, "agent", "agent-orchestrator-01", None, base_tool_id, base_tool_ver, base_tool_contract, base_tool_args, base_idem, base_target, False),
        
        ("9. Incorrect tenant (binding tenant != relational tenant)", {**valid_binding, "tenant_id": "22222222-2222-2222-2222-222222222222"}, base_tenant, base_action, base_exec, "agent", "agent-orchestrator-01", None, base_tool_id, base_tool_ver, base_tool_contract, base_tool_args, base_idem, base_target, False),
        
        ("10. Incorrect actor identity (relational has agent-02, binding has agent-01)", valid_binding, base_tenant, base_action, base_exec, "agent", "agent-02", None, base_tool_id, base_tool_ver, base_tool_contract, base_tool_args, base_idem, base_target, False),
        
        ("11. Incorrect execution ID (binding != relational)", {**valid_binding, "execution_id": "00000000-0000-0000-0000-000000000000"}, base_tenant, base_action, base_exec, "agent", "agent-orchestrator-01", None, base_tool_id, base_tool_ver, base_tool_contract, base_tool_args, base_idem, base_target, False),
        
        ("12. Incorrect tool version (binding '2.0.0' != relational '1.2.0')", {**valid_binding, "tool_version": "2.0.0"}, base_tenant, base_action, base_exec, "agent", "agent-orchestrator-01", None, base_tool_id, base_tool_ver, base_tool_contract, base_tool_args, base_idem, base_target, False),

        ("13. Malformed UUID in tenant_id ('not-a-uuid')", {**valid_binding, "tenant_id": "not-a-uuid"}, base_tenant, base_action, base_exec, "agent", "agent-orchestrator-01", None, base_tool_id, base_tool_ver, base_tool_contract, base_tool_args, base_idem, base_target, False),

        ("14. Malformed UUID in execution_id ('invalid-exec-uuid')", {**valid_binding, "execution_id": "invalid-exec-uuid"}, base_tenant, base_action, base_exec, "agent", "agent-orchestrator-01", None, base_tool_id, base_tool_ver, base_tool_contract, base_tool_args, base_idem, base_target, False),

        ("15. Malformed UUID in action_id ('action-uuid-123')", {**valid_binding, "action_id": "action-uuid-123"}, base_tenant, base_action, base_exec, "agent", "agent-orchestrator-01", None, base_tool_id, base_tool_ver, base_tool_contract, base_tool_args, base_idem, base_target, False)
    ]

    all_passed = True
    for name, b, t_id, act_id, ex_id, a_type, ag_id, op_id, t_id_col, t_ver, t_cont, t_args, t_idem, t_res, expected in tests:
        res = evaluate_pg_binding_constraint(
            b, t_id, act_id, ex_id, a_type, ag_id, op_id,
            t_id_col, t_ver, t_cont, t_args, t_idem, t_res
        )
        passed = (res == expected)
        if not passed:
            all_passed = False
        status_str = "PASS" if passed else "FAIL"
        print(f"  {name:70} -> Result: {str(res):5} (Expected: {str(expected):5}) [{status_str}]")

    print("=" * 80)
    if all_passed:
        print("ALL 15 BINDING CONSTRAINT TEST CASES PASSED STRICTLY.")
    else:
        print("FAILURES DETECTED IN BINDING CONSTRAINT TEST SUITE.")
        sys.exit(1)
    print("=" * 80)


if __name__ == "__main__":
    run_all_tests()
