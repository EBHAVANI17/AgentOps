import os, hashlib

lock_path = r'c:/Users/Bhavani/Agent Op/agentops-platform/docs/PHASE_2_5_V3_4_10_LOCK_ORDER_AND_TRANSACTION_MATRIX.md'
with open(lock_path, 'r', encoding='utf-8') as f:
    text = f.read()

print("Current lock matrix length:", len(text))
# Check header
print(text[:400])
