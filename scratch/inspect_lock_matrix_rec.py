p = 'c:/Users/Bhavani/Agent Op/agentops-platform/docs/PHASE_2_5_V3_4_10_LOCK_ORDER_AND_TRANSACTION_MATRIX.md'
with open(p, 'r', encoding='utf-8') as f:
    t = f.read()

for line in t.splitlines():
    if 'reconcile_expired_class_c_outbox' in line:
        print(line)
