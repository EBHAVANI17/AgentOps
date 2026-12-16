import os, hashlib, re

vr_path = r'c:/Users/Bhavani/Agent Op/agentops-platform/docs/PHASE_2_5_V3_4_10_VERIFICATION_REQUIREMENTS.md'
with open(vr_path, 'r', encoding='utf-8') as f:
    text = f.read()

print("Current length of VERIFICATION_REQUIREMENTS:", len(text))
print("Header preview:")
print(text[:400])
