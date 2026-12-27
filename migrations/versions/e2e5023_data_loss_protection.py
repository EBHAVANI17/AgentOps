"""Data-loss protection: tenant_guard_policies.dlp_policy + fn_shared_add (additive)

ADDITIVE ONLY.
- tenant_guard_policies.dlp_policy: nullable jsonb holding the tenant's data-loss policy
  (approved destinations, daily data limits; see app/guard/dlp.py). NULL means the env
  default (AGENTOPS_GUARD_DLP_*) applies. Existing RLS policies and grants cover it.
- fn_shared_add: like fn_shared_hit, but adds an amount (records, personal-data items) to
  a sliding-window counter in one statement, so daily data limits hold across servers.

Revision ID: e2e5023
Revises: e2e5022
Create Date: 2026-12-27

"""
from typing import Sequence, Union

from alembic import op


revision: str = "e2e5023"
down_revision: Union[str, Sequence[str], None] = "e2e5022"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_SIGNATURE = "fn_shared_add(text, integer, integer)"


def upgrade() -> None:
    op.execute("ALTER TABLE public.tenant_guard_policies ADD COLUMN dlp_policy jsonb")
    op.execute(
        """
        ALTER TABLE public.tenant_guard_policies
        ADD CONSTRAINT tenant_guard_policies_dlp_policy_is_object
        CHECK (dlp_policy IS NULL OR jsonb_typeof(dlp_policy) = 'object')
        """
    )
    op.execute(
        """
        CREATE FUNCTION public.fn_shared_add(p_key text, p_window integer, p_amount integer)
        RETURNS TABLE (current_hits integer, previous_hits integer, elapsed_seconds double precision)
        LANGUAGE plpgsql
        VOLATILE
        SECURITY DEFINER
        SET search_path = public, pg_temp
        AS $$
        DECLARE
            v_now timestamptz := clock_timestamp();
            v_start timestamptz;
            v_cur integer := 0;
            v_prev integer := 0;
        BEGIN
            IF p_key !~ '^[0-9a-f]{64}$' OR p_window < 1 OR p_window > 86400
               OR p_amount < 0 OR p_amount > 10000000 THEN
                RAISE EXCEPTION 'invalid shared counter key, window or amount';
            END IF;
            v_start := to_timestamp(floor(extract(epoch FROM v_now) / p_window) * p_window);
            IF p_amount > 0 THEN
                INSERT INTO public.shared_counters AS c (key_hash, window_seconds, window_start, hits, expires_at)
                VALUES (p_key, p_window, v_start, p_amount, v_start + make_interval(secs => 2 * p_window))
                ON CONFLICT (key_hash, window_seconds, window_start)
                -- Saturate instead of overflowing integer.
                DO UPDATE SET hits = LEAST(c.hits::bigint + p_amount, 2000000000)::integer
                RETURNING c.hits INTO v_cur;
            ELSE
                SELECT c.hits INTO v_cur FROM public.shared_counters c
                WHERE c.key_hash = p_key AND c.window_seconds = p_window AND c.window_start = v_start;
            END IF;
            SELECT c.hits INTO v_prev FROM public.shared_counters c
            WHERE c.key_hash = p_key AND c.window_seconds = p_window
              AND c.window_start = v_start - make_interval(secs => p_window);
            RETURN QUERY SELECT coalesce(v_cur, 0), coalesce(v_prev, 0),
                extract(epoch FROM v_now - v_start)::double precision;
        END;
        $$
        """
    )
    op.execute(f"ALTER FUNCTION public.{_SIGNATURE} OWNER TO agentops_db_owner")
    op.execute(f"REVOKE ALL ON FUNCTION public.{_SIGNATURE} FROM PUBLIC")
    op.execute(f"GRANT EXECUTE ON FUNCTION public.{_SIGNATURE} TO agentops_runtime")


def downgrade() -> None:
    op.execute(f"DROP FUNCTION IF EXISTS public.{_SIGNATURE}")
    op.execute("ALTER TABLE public.tenant_guard_policies DROP COLUMN IF EXISTS dlp_policy")
