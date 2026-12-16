-- Phase D memory schema (additive; requires pgvector `vector` extension image).
CREATE EXTENSION IF NOT EXISTS vector;

CREATE TABLE IF NOT EXISTS public.memory_records (
    id            uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id     varchar(128) NOT NULL,
    agent_id      varchar(128),
    memory_type   varchar(32) NOT NULL DEFAULT 'EPISODIC',  -- EPISODIC|SEMANTIC
    content       text NOT NULL,
    embedding     vector(256),
    metadata      jsonb NOT NULL DEFAULT '{}'::jsonb,
    created_at    timestamp with time zone NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS ix_memory_tenant ON public.memory_records (tenant_id);
CREATE INDEX IF NOT EXISTS ix_memory_agent ON public.memory_records (tenant_id, agent_id);
CREATE INDEX IF NOT EXISTS ix_memory_content_fts ON public.memory_records USING GIN (to_tsvector('english', content));
-- vector search uses exact sequential scan (correctness); add USING hnsw for scale.

ALTER TABLE public.memory_records ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.memory_records FORCE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS tenant_isolation ON public.memory_records;
CREATE POLICY tenant_isolation ON public.memory_records
USING (tenant_id = current_setting('app.tenant_id', true) AND tenant_id = current_setting('agentops.authenticated_tenant', true))
WITH CHECK (tenant_id = current_setting('app.tenant_id', true) AND tenant_id = current_setting('agentops.authenticated_tenant', true));
