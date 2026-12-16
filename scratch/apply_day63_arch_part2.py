import os

base_dir = "agentops-platform"
arch_path = os.path.join(base_dir, "docs", "AGENTOPS_AUTHORITATIVE_ENTERPRISE_MASTER_ARCHITECTURE.md")

with open(arch_path, "r", encoding="utf-8") as f:
    text = f.read()

# 1. Update administrative session termination under Table 15 / provider_deployments for DEF-07
old_vault = """    5. *Ephemeral Dynamic Credentials & Active Session Termination via HashiCorp Vault:*
       - `agentops_catalog_admin` does not use static passwords. SRE operators obtain dynamic credentials with a strict 1-hour Time-To-Live (TTL) via HashiCorp Vault.
       - *Active Session Termination:* Because PostgreSQL catalog credential expiration does not disconnect existing established TCP sessions, Vault lease expiration/revocation triggers an automated webhook executing `SELECT pg_terminate_backend(pid) FROM pg_stat_activity WHERE usename = 'agentops_catalog_admin';`. In addition, `pg_stat_activity` is monitored with `idle_session_timeout = '15min'` and `statement_timeout = '5min'`.
    6. *Independent Immutable Audit Logging (`pgaudit`):* Every connection and SQL statement executed by `agentops_catalog_admin` is captured by `pgaudit` and streamed out-of-band to an immutable WORM SIEM (AWS CloudWatch / S3 Object Lock) outside the PostgreSQL host's security domain."""

new_vault = """    5. *Ephemeral Dynamic Credentials, Active Session Termination & Trust Boundaries (DAY6-CC-04, DAY6.2-CC-04, DEF-07):*
       - `agentops_catalog_admin` does not use static passwords. SRE operators obtain dynamic credentials with a strict 1-hour Time-To-Live (TTL) via HashiCorp Vault.
       - *Privileged Termination Identity (`agentops_session_reaper`):* Terminating active database backends requires elevated privileges. The platform establishes a dedicated, restricted termination role: `agentops_session_reaper`. In PostgreSQL 14+, this role is granted the standard built-in role `pg_signal_backend`:
         ```sql
         GRANT pg_signal_backend TO agentops_session_reaper;
         ```
         `pg_signal_backend` grants explicit authority to signal and terminate (`pg_terminate_backend`) backends of non-superuser roles without requiring full superuser access.
       - *Protection of Termination Identity:* Credentials for `agentops_session_reaper` are held exclusively inside HashiCorp Vault's encrypted secret engine and are never exposed in application containers, configuration files, or environment variables.
       - *Revocation Webhook Authentication & Audit:* Vault lease expiration or revocation immediately triggers a webhook executing `SELECT pg_terminate_backend(pid) FROM pg_stat_activity WHERE usename = 'agentops_catalog_admin';` as `agentops_session_reaper`. The webhook requires mutual TLS (mTLS) authentication with SPIFFE identity `spiffe://agentops.internal/vault/lease-revoker` and verifies an HMAC-SHA256 signature on the payload. Every termination request, target PID, and outcome is logged via `pgaudit` to an external WORM SIEM.
       - *Emergency Manual Revocation Runbook:* If the automated webhook fails or experiences network partition, SRE on-call engineers execute manual session termination from the secure administrative bastion via a dedicated emergency runbook.
       - *Strict Architectural Distinction Between Session Controls (DEF-07):*
         1. *Credential Revocation (Vault / Catalog):* Invalidates or changes the catalog password; prevents *new* connections from authenticating, but leaves existing established TCP sockets open.
         2. *Active-Session Termination (`pg_terminate_backend`):* Forcefully severs existing established TCP socket connections in PostgreSQL.
         3. *Idle-Session Timeout (`idle_session_timeout = '15min'`):* Server-side setting that automatically closes connections that sit idle without issuing queries for 15 minutes. Does not replace emergency session termination.
         4. *Statement Timeout (`statement_timeout = '5min'`):* Server-side setting that aborts any individual query executing longer than 5 minutes within an active session. Does not disconnect the session itself.
    6. *Independent Immutable Audit Logging (`pgaudit`):* Every connection and SQL statement executed by `agentops_catalog_admin` or `agentops_session_reaper` is captured by `pgaudit` and streamed out-of-band to an immutable WORM SIEM (AWS CloudWatch / S3 Object Lock) outside the PostgreSQL host's security domain."""

assert old_vault in text, "Could not find old_vault in arch"
text = text.replace(old_vault, new_vault)

# 2. Update Table 24 in Section 6.3 for DEF-01 (Historical audit privileges & multi-role default privileges)
t24_old = """#### Table 24: `public.audit_events`
- **Domain:** Intelligence & Observability Plane
- **Ownership Classification:** `SYSTEM_OWNED_INFRASTRUCTURE`
- **Primary Key:** `(timestamp, tenant_id, id)` (Includes partition key `timestamp` complying with PostgreSQL 16 constraint rules - DAY5-CC-03)
- **Tenant Key:** `tenant_id UUID NOT NULL`
- **Foreign Keys:** `CONSTRAINT fk_audit_events_tenant FOREIGN KEY (tenant_id) REFERENCES public.tenants (id)`
- **Partition Unique Index:** `CREATE UNIQUE INDEX idx_audit_partition_sequence ON public.audit_events (timestamp, tenant_id, sequence_number);`
- **RLS Enforcement:** `ALTER TABLE public.audit_events FORCE ROW LEVEL SECURITY;`
- **Immutability Boundaries (DAY5-CC-05):** Application-level append-only enforced via `BEFORE UPDATE OR DELETE OR TRUNCATE` trigger (defense-in-depth against accidental application mutation). Absolute regulatory WORM immutability and non-repudiation are guaranteed strictly by external AWS S3 Object Lock (Compliance Mode) with 5-minute micro-anchors and RFC 3161 TSA signed tokens.
- **Partitioning Strategy & Lifecycle Safety (DAY5-CC-03):** Range partitioned by `timestamp` (monthly partitions). Leaf sink entity with zero inbound foreign keys from child tables. Partitions pre-created 7 days in advance with default catch-all partition (`audit_events_default`). No partition may be detached or dropped without verified 7-year WORM compliance attestation (`audit_partition_archival_attestations`). Detached partitions can be re-attached or reloaded from S3 Parquet archives for regulatory audits.
- **Retention & Lifecycle:** 7-year regulatory retention; anchored to external S3 Object Lock (Compliance Mode)
- **Authoritative Writer:** Out-of-Process Audit Collector Daemon"""

t24_new = """#### Table 24: `public.audit_events`
- **Domain:** Intelligence & Observability Plane
- **Ownership Classification:** `SYSTEM_OWNED_INFRASTRUCTURE`
- **Primary Key:** `(timestamp, tenant_id, id)` (Includes partition key `timestamp` complying with PostgreSQL 16 constraint rules - DAY5-CC-03)
- **Tenant Key:** `tenant_id UUID NOT NULL`
- **Foreign Keys:** `CONSTRAINT fk_audit_events_tenant FOREIGN KEY (tenant_id) REFERENCES public.tenants (id)`
- **Partition Unique Index:** `CREATE UNIQUE INDEX idx_audit_partition_sequence ON public.audit_events (timestamp, tenant_id, sequence_number);`
- **RLS Enforcement:** `ALTER TABLE public.audit_events FORCE ROW LEVEL SECURITY;`
- **Immutability Boundaries (DAY5-CC-05):** Application-level append-only enforced via `BEFORE UPDATE OR DELETE OR TRUNCATE` trigger (defense-in-depth against accidental application mutation). Absolute regulatory WORM immutability and non-repudiation are guaranteed strictly by external AWS S3 Object Lock (Compliance Mode) with 5-minute micro-anchors and RFC 3161 TSA signed tokens.
- **Partitioning Strategy & Lifecycle Safety (DAY5-CC-03):** Range partitioned by `timestamp` (monthly partitions). Leaf sink entity with zero inbound foreign keys from child tables. Partitions pre-created 7 days in advance with default catch-all partition (`audit_events_default`). No partition may be detached or dropped without verified 7-year WORM compliance attestation (`audit_partition_archival_attestations`). Detached partitions can be re-attached or reloaded from S3 Parquet archives for regulatory audits.
- **Retention & Lifecycle:** 7-year regulatory retention; anchored to external S3 Object Lock (Compliance Mode)
- **Authoritative Writer:** Out-of-Process Audit Collector Daemon

**Historical Audit Table Lockdown & Complete Privilege Review (`public.audit_events_historical_v3`) (DAY6-CC-02, DAY6.2-CC-02, DEF-01):**
During Alembic migration Revision `e05`, the unpartitioned historical audit table from baseline V3.4.10 is renamed to `public.audit_events_historical_v3`. Because PostgreSQL privileges granted directly to roles are not revoked by revoking from `PUBLIC`, the platform enforces explicit, targeted revocations:
```sql
-- 1. Explicit targeted revocation from PUBLIC and application/runtime roles:
REVOKE ALL PRIVILEGES ON TABLE public.audit_events_historical_v3 
FROM PUBLIC, agentops_runtime, agentops_app_role;

-- 2. Preserve strictly approved historical read access:
GRANT SELECT ON TABLE public.audit_events_historical_v3 
TO agentops_auditor, agentops_runtime, agentops_app_role;

-- 3. Multi-Role Default Privileges (PostgreSQL default privileges are per-creator role):
ALTER DEFAULT PRIVILEGES FOR ROLE agentops_admin IN SCHEMA public 
REVOKE INSERT, UPDATE, DELETE, TRUNCATE ON TABLES FROM PUBLIC, agentops_runtime, agentops_app_role;

ALTER DEFAULT PRIVILEGES FOR ROLE postgres IN SCHEMA public 
REVOKE INSERT, UPDATE, DELETE, TRUNCATE ON TABLES FROM PUBLIC, agentops_runtime, agentops_app_role;

ALTER DEFAULT PRIVILEGES FOR ROLE agentops_catalog_admin IN SCHEMA public 
REVOKE INSERT, UPDATE, DELETE, TRUNCATE ON TABLES FROM PUBLIC, agentops_runtime, agentops_app_role;
```
- *Table Ownership & Role Membership:* `public.audit_events_historical_v3` is owned strictly by `agentops_admin`. `agentops_app_role` has `NOINHERIT` and is barred from membership in `agentops_admin`, `agentops_catalog_admin`, or `postgres`, preventing `SET ROLE`.
- *Sequences & Views:* Privileges on historical sequence `audit_events_id_seq` are revoked from runtime roles; canonical Table 24 uses its own sequence/UUIDs. No write-capable views exist over historical audit tables.
- *Security-Definer Routines:* All functions enforce `SET search_path = pg_catalog, public` and perform zero mutations on historical audit tables.
- *RLS Policy & Defense-in-Depth Trigger:* `FORCE ROW LEVEL SECURITY` is enabled with a tenant-scoped `SELECT` policy. Trigger `trg_audit_events_historical_no_insert` rejects any `INSERT` statements at the SQL execution level."""

assert t24_old in text, "Could not find t24_old in arch"
text = text.replace(t24_old, t24_new)

with open(arch_path, "w", encoding="utf-8") as f:
    f.write(text)

print("Saved updated Master Architecture (part 2)!")
