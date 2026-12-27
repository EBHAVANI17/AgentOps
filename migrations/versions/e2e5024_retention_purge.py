"""Data retention: fn_guard_retention_purge (additive)

ADDITIVE ONLY.
- fn_guard_retention_purge(days, dry_run): deletes guard decisions, action grants, finished
  agent runs and live run history older than `days` (30 to 3650), and reset tokens that
  expired more than a day ago. Waiting decisions and active runs are never removed. With
  dry_run it only counts.
- SECURITY DEFINER, owned by agentops_db_owner (whose policies see every tenant). Not granted
  to the runtime role: the runtime can't delete history. The app calls it through the migrator
  connection (app/retention.py), as scripts/retention_purge.py does.
- The tamper-evident audit chain (audit_chain) is not touched: its rows refuse DELETE by
  design, and its bodies hold already-scrubbed data.

Revision ID: e2e5024
Revises: e2e5023
Create Date: 2026-12-27

"""
from typing import Sequence, Union

from alembic import op


revision: str = "e2e5024"
down_revision: Union[str, Sequence[str], None] = "e2e5023"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_SIGNATURE = "fn_guard_retention_purge(integer, boolean)"


def upgrade() -> None:
    op.execute(
        """
        CREATE FUNCTION public.fn_guard_retention_purge(p_days integer, p_dry_run boolean)
        RETURNS TABLE (decisions bigint, grants bigint, runs bigint, run_history bigint, reset_tokens bigint)
        LANGUAGE plpgsql
        VOLATILE
        SECURITY DEFINER
        SET search_path = public, pg_temp
        AS $$
        DECLARE
            v_cut timestamptz;
            v_d bigint; v_g bigint; v_r bigint; v_h bigint; v_t bigint;
        BEGIN
            IF p_days IS NULL OR p_days < 30 OR p_days > 3650 THEN
                RAISE EXCEPTION 'retention must be between 30 and 3650 days';
            END IF;
            v_cut := now() - make_interval(days => p_days);
            IF p_dry_run THEN
                SELECT count(*) INTO v_d FROM public.guard_decisions
                    WHERE created_at < v_cut AND status <> 'pending';
                SELECT count(*) INTO v_g FROM public.guard_grants WHERE issued_at < v_cut;
                SELECT count(*) INTO v_r FROM public.agent_runs
                    WHERE updated_at < v_cut AND status <> 'active';
                SELECT count(*) INTO v_h FROM public.live_run_history WHERE created_at < v_cut;
                SELECT count(*) INTO v_t FROM public.password_reset_tokens
                    WHERE expires_at < now() - interval '1 day';
            ELSE
                DELETE FROM public.guard_grants WHERE issued_at < v_cut;
                GET DIAGNOSTICS v_g = ROW_COUNT;
                DELETE FROM public.guard_decisions WHERE created_at < v_cut AND status <> 'pending';
                GET DIAGNOSTICS v_d = ROW_COUNT;
                DELETE FROM public.agent_runs WHERE updated_at < v_cut AND status <> 'active';
                GET DIAGNOSTICS v_r = ROW_COUNT;
                DELETE FROM public.live_run_history WHERE created_at < v_cut;
                GET DIAGNOSTICS v_h = ROW_COUNT;
                DELETE FROM public.password_reset_tokens WHERE expires_at < now() - interval '1 day';
                GET DIAGNOSTICS v_t = ROW_COUNT;
            END IF;
            RETURN QUERY SELECT v_d, v_g, v_r, v_h, v_t;
        END;
        $$
        """
    )
    op.execute(f"ALTER FUNCTION public.{_SIGNATURE} OWNER TO agentops_db_owner")
    op.execute(f"REVOKE ALL ON FUNCTION public.{_SIGNATURE} FROM PUBLIC")


def downgrade() -> None:
    op.execute(f"DROP FUNCTION IF EXISTS public.{_SIGNATURE}")
