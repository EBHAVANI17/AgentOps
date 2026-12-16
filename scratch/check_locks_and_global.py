for fn in ['PHASE_2_5_V3_4_10_LOCK_ORDER_AND_TRANSACTION_MATRIX.md', 'PHASE_2_5_V3_4_10_REVISION_1_10_GLOBAL_LOCK_INTERACTION_ANALYSIS.md']:
    p = f'c:/Users/Bhavani/Agent Op/agentops-platform/docs/{fn}'
    with open(p, 'r', encoding='utf-8') as f:
        t = f.read()
    print(fn, "length:", len(t))
    if 'agentops_dispatcher' in t and 'reconcile_expired_class_c_outbox' in t:
        print("  reconcile grant with dispatcher found in:", fn)
