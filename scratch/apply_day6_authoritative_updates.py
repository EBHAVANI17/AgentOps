import os

roadmap_path = r"agentops-platform\docs\AGENTOPS_ENTERPRISE_IMPLEMENTATION_ROADMAP.md"
with open(roadmap_path, "r", encoding="utf-8") as f:
    r_text = f.read()

# 1. Update Table 22 mermaid diagram in roadmap
old_mermaid_outbox = """        VARCHAR claimed_by
        TIMESTAMPTZ lease_expires_at
        TIMESTAMPTZ next_attempt_at"""

new_mermaid_outbox = """        VARCHAR claimed_by
        UUID lease_generation
        TIMESTAMPTZ lease_expires_at
        TIMESTAMPTZ next_attempt_at"""

if old_mermaid_outbox in r_text:
    r_text = r_text.replace(old_mermaid_outbox, new_mermaid_outbox)
    print("Roadmap: Updated mermaid outbox class")

# 2. Update Table 22 DDL in roadmap Revision 5
old_outbox_ddl = """         claimed_by VARCHAR(128),
         lease_expires_at TIMESTAMPTZ,
         next_attempt_at TIMESTAMPTZ,"""

new_outbox_ddl = """         claimed_by VARCHAR(128),
         lease_generation UUID NOT NULL DEFAULT '00000000-0000-0000-0000-000000000000'::UUID,
         lease_expires_at TIMESTAMPTZ,
         next_attempt_at TIMESTAMPTZ,"""

if old_outbox_ddl in r_text:
    r_text = r_text.replace(old_outbox_ddl, new_outbox_ddl)
    print("Roadmap: Updated Table 22 DDL")

# 3. Update outbox claim query in Section 2.2.6
old_claim_q = """     UPDATE public.transactional_outbox o
     SET claimed_by = :publisher_id,
         lease_expires_at = CLOCK_TIMESTAMP() + INTERVAL '30 seconds',
         publish_attempts = o.publish_attempts + 1
     FROM claimable c
     WHERE o.created_at = c.created_at AND o.tenant_id = c.tenant_id AND o.id = c.id
     RETURNING o.created_at, o.tenant_id, o.id, o.aggregate_type, o.aggregate_id, o.event_type, o.payload, o.publish_attempts;"""

new_claim_q = """     UPDATE public.transactional_outbox o
     SET claimed_by = :publisher_id,
         lease_generation = gen_random_uuid(),
         lease_expires_at = CLOCK_TIMESTAMP() + INTERVAL '30 seconds',
         publish_attempts = o.publish_attempts + 1
     FROM claimable c
     WHERE o.created_at = c.created_at AND o.tenant_id = c.tenant_id AND o.id = c.id
     RETURNING o.created_at, o.tenant_id, o.id, o.aggregate_type, o.aggregate_id, o.event_type, o.payload, o.claimed_by, o.lease_generation, o.publish_attempts;"""

if old_claim_q in r_text:
    r_text = r_text.replace(old_claim_q, new_claim_q)
    print("Roadmap: Updated outbox claim query with lease_generation")

# 4. Update outbox completion query in Section 2.2.6
old_comp_q = """     UPDATE public.transactional_outbox
     SET published = TRUE,
         published_at = CLOCK_TIMESTAMP()
     WHERE created_at = :created_at
       AND tenant_id = :tenant_id
       AND id = :id
       AND claimed_by = :publisher_id
       AND lease_expires_at >= CLOCK_TIMESTAMP();"""

new_comp_q = """     UPDATE public.transactional_outbox
     SET published = TRUE,
         published_at = CLOCK_TIMESTAMP()
     WHERE created_at = :created_at
       AND tenant_id = :tenant_id
       AND id = :id
       AND claimed_by = :publisher_id
       AND lease_generation = :lease_generation
       AND lease_expires_at >= CLOCK_TIMESTAMP();"""

if old_comp_q in r_text:
    r_text = r_text.replace(old_comp_q, new_comp_q)
    print("Roadmap: Updated outbox completion CAS query with lease_generation")

with open(roadmap_path, "w", encoding="utf-8") as f:
    f.write(r_text)
print("Finished updating roadmap.")
