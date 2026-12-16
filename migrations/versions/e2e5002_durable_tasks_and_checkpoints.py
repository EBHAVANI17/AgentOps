"""durable public.tasks + task_checkpoints + task_fencing_tokens (additive; slice A)

ADDITIVE ONLY. Does NOT modify frozen V3.4.10 / SQL Rev 1.10. Provides durable
task state + multi-turn checkpoints + monotonic fencing leases (Phase 4
deferral honestly brought forward for the production worker slice). Tracked
separately from `public.approval_outbox`.

Revision ID: e2e5002
Revises: e2e5001
Create Date: 2026-11-30

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "e2e5002"
down_revision: Union[str, Sequence[str], None] = "e2e5001"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _rls(table: str) -> str:
    return f"""
        ALTER TABLE public.{table} ENABLE ROW LEVEL SECURITY;
        ALTER TABLE public.{table} FORCE ROW LEVEL SECURITY;
        CREATE POLICY tenant_isolation ON public.{table}
        USING (tenant_id = current_setting('app.tenant_id', true) AND tenant_id = current_setting('agentops.authenticated_tenant', true))
        WITH CHECK (tenant_id = current_setting('app.tenant_id', true) AND tenant_id = current_setting('agentops.authenticated_tenant', true));
    """


def upgrade() -> None:
    op.execute("""
        CREATE TABLE public.tasks (
            id                    uuid PRIMARY KEY DEFAULT gen_random_uuid(),
            tenant_id             varchar(128) NOT NULL,
            principal_id          uuid,
            agent_id              varchar(128) NOT NULL,
            task_execution_state  varchar(32) NOT NULL DEFAULT 'QUEUED',
            prompt_payload        jsonb NOT NULL DEFAULT '{}'::jsonb,
            result_payload        jsonb,
            created_at            timestamp with time zone NOT NULL DEFAULT now(),
            updated_at            timestamp with time zone NOT NULL DEFAULT now(),
            CONSTRAINT ck_tasks_state CHECK (task_execution_state IN ('QUEUED','RUNNING','AWAITING_APPROVAL','COMPLETED','FAILED','CANCELLED','AWAITING_RECONCILIATION'))
        )
    """)
    op.execute("CREATE INDEX ix_tasks_tenant_state ON public.tasks (tenant_id, task_execution_state)")

    op.execute("""
        CREATE TABLE public.task_checkpoints (
            id                    uuid PRIMARY KEY DEFAULT gen_random_uuid(),
            task_id               uuid NOT NULL REFERENCES public.tasks(id) ON DELETE CASCADE,
            tenant_id             varchar(128) NOT NULL,
            checkpoint_sequence   integer NOT NULL,
            snapshot_state        jsonb NOT NULL DEFAULT '{}'::jsonb,
            created_at            timestamp with time zone NOT NULL DEFAULT now(),
            CONSTRAINT uq_task_checkpoints_seq UNIQUE (task_id, checkpoint_sequence)
        )
    """)
    op.execute("CREATE INDEX ix_task_checkpoints_task ON public.task_checkpoints (task_id, checkpoint_sequence)")

    op.execute("""
        CREATE TABLE public.task_fencing_tokens (
            id                    uuid PRIMARY KEY DEFAULT gen_random_uuid(),
            task_id               uuid NOT NULL UNIQUE REFERENCES public.tasks(id) ON DELETE CASCADE,
            tenant_id             varchar(128) NOT NULL,
            current_token         bigint NOT NULL DEFAULT 1,
            leased_to_worker      varchar(128),
            lease_expires_at      timestamp with time zone NOT NULL,
            updated_at            timestamp with time zone NOT NULL DEFAULT now()
        )
    """)

    for t in ("tasks", "task_checkpoints", "task_fencing_tokens"):
        op.execute(f"ALTER TABLE public.{t} OWNER TO agentops_db_owner")
        op.execute(_rls(t))
        op.execute(f"GRANT SELECT, INSERT, UPDATE ON public.{t} TO agentops_runtime")
        op.execute(f"REVOKE DELETE ON public.{t} FROM agentops_runtime")


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS public.task_fencing_tokens")
    op.execute("DROP TABLE IF EXISTS public.task_checkpoints")
    op.execute("DROP TABLE IF EXISTS public.tasks")
