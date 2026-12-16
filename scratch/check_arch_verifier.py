arch_path = r'c:\Users\Bhavani\Agent Op\agentops-platform\docs\PHASE_2_5_V3_4_10_ARCHITECTURE.md'
with open(arch_path, 'r', encoding='utf-8') as f:
    arch_text = f.read()

print("verify_schema_drift in arch:", 'verify_schema_drift' in arch_text)
