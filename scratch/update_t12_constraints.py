import os

arch_path = "agentops-platform/docs/AGENTOPS_AUTHORITATIVE_ENTERPRISE_MASTER_ARCHITECTURE.md"
with open(arch_path, "r", encoding="utf-8") as f:
    text = f.read()

idx = text.find('#### Table 12: `public.side_effect_records`')
target = '- **Unique Constraints:** `CONSTRAINT uq_side_effects_invocation UNIQUE (tenant_id, tool_invocation_id)`'
replacement = '- **Unique Constraints:** `CONSTRAINT uq_side_effects_invocation UNIQUE (tenant_id, tool_invocation_id)`, `CONSTRAINT uq_side_effects_tenant_op UNIQUE (tenant_id, client_operation_id)`'

assert text.find(target, idx) != -1, "Target not found after Table 12"
pos = text.find(target, idx)
text = text[:pos] + replacement + text[pos + len(target):]

with open(arch_path, "w", encoding="utf-8") as f:
    f.write(text)

print("Updated Table 12 unique constraints!")
