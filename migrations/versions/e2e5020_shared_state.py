"""shared_counters + shared_flags: state every API server must agree on (additive)

ADDITIVE ONLY. Lets more than one API server (or worker process) run against one
database without each keeping its own copy of:
- the HTTP rate limit and the console login lockout (sliding-window counters),
- the alert-webhook "already sent" marks and deny-burst counts,
- small values such as the Slack message an approval was posted as.

Keys are SHA-256 hashes made by the app (app/shared_state.py), so neither table
holds an IP address, API key or tenant id in readable form. Neither table has a
tenant column: like password_reset_tokens, the runtime role has no direct access
and reaches them only through the SECURITY DEFINER functions below.

Revision ID: e2e5020
Revises: e2e5019
Create Date: 2026-12-18

"""
from typing import Sequence, Union

from alembic import op


revision: str = "e2e5020"
down_revision: Union[str, Sequence[str], None] = "e2e5019"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_FUNCTIONS = {
    "fn_shared_hit(text, integer, boolean)": """
        CREATE FUNCTION public.fn_shared_hit(p_key text, p_window integer, p_record boolean)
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
            IF p_key !~ '^[0-9a-f]{64}$' OR p_window < 1 OR p_window > 86400 THEN
                RAISE EXCEPTION 'invalid shared counter key or window';
            END IF;
            v_start := to_timestamp(floor(extract(epoch FROM v_now) / p_window) * p_window);
            IF p_record THEN
                INSERT INTO public.shared_counters AS c (key_hash, window_seconds, window_start, hits, expires_at)
                VALUES (p_key, p_window, v_start, 1, v_start + make_interval(secs => 2 * p_window))
                ON CONFLICT (key_hash, window_seconds, window_start)
                DO UPDATE SET hits = c.hits + 1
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
    """,
    "fn_shared_clear(text)": """
        CREATE FUNCTION public.fn_shared_clear(p_key text)
        RETURNS void
        LANGUAGE sql
        VOLATILE
        SECURITY DEFINER
        SET search_path = public, pg_temp
        AS $$
            DELETE FROM public.shared_counters WHERE key_hash = p_key;
        $$
    """,
    "fn_shared_claim(text, integer)": """
        CREATE FUNCTION public.fn_shared_claim(p_key text, p_seconds integer)
        RETURNS boolean
        LANGUAGE plpgsql
        VOLATILE
        SECURITY DEFINER
        SET search_path = public, pg_temp
        AS $$
        DECLARE
            v_claimed boolean;
        BEGIN
            IF p_key !~ '^[0-9a-f]{64}$' OR p_seconds < 1 OR p_seconds > 2592000 THEN
                RAISE EXCEPTION 'invalid shared flag key or ttl';
            END IF;
            INSERT INTO public.shared_flags AS f (key_hash, value, expires_at)
            VALUES (p_key, '1', clock_timestamp() + make_interval(secs => p_seconds))
            ON CONFLICT (key_hash) DO UPDATE
                SET value = '1', expires_at = EXCLUDED.expires_at
                WHERE f.expires_at <= clock_timestamp()
            RETURNING true INTO v_claimed;
            RETURN coalesce(v_claimed, false);
        END;
        $$
    """,
    "fn_shared_swap(text, text, integer)": """
        CREATE FUNCTION public.fn_shared_swap(p_key text, p_value text, p_seconds integer)
        RETURNS text
        LANGUAGE plpgsql
        VOLATILE
        SECURITY DEFINER
        SET search_path = public, pg_temp
        AS $$
        DECLARE
            v_old text;
        BEGIN
            IF p_key !~ '^[0-9a-f]{64}$' OR p_seconds < 1 OR p_seconds > 2592000 THEN
                RAISE EXCEPTION 'invalid shared flag key or ttl';
            END IF;
            -- Serialise writers of one key so "previous value" is exact.
            PERFORM pg_advisory_xact_lock(hashtextextended(p_key, 0));
            SELECT f.value INTO v_old FROM public.shared_flags f
            WHERE f.key_hash = p_key AND f.expires_at > clock_timestamp();
            IF p_value IS NULL THEN
                DELETE FROM public.shared_flags WHERE key_hash = p_key;
            ELSE
                INSERT INTO public.shared_flags AS f (key_hash, value, expires_at)
                VALUES (p_key, p_value, clock_timestamp() + make_interval(secs => p_seconds))
                ON CONFLICT (key_hash) DO UPDATE
                    SET value = EXCLUDED.value, expires_at = EXCLUDED.expires_at;
            END IF;
            RETURN v_old;
        END;
        $$
    """,
    "fn_shared_purge()": """
        CREATE FUNCTION public.fn_shared_purge()
        RETURNS integer
        LANGUAGE plpgsql
        VOLATILE
        SECURITY DEFINER
        SET search_path = public, pg_temp
        AS $$
        DECLARE
            v_a integer;
            v_b integer;
        BEGIN
            DELETE FROM public.shared_counters WHERE expires_at <= clock_timestamp();
            GET DIAGNOSTICS v_a = ROW_COUNT;
            DELETE FROM public.shared_flags WHERE expires_at <= clock_timestamp();
            GET DIAGNOSTICS v_b = ROW_COUNT;
            RETURN v_a + v_b;
        END;
        $$
    """,
}


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE public.shared_counters (
            key_hash        char(64) NOT NULL,
            window_seconds  integer NOT NULL,
            window_start    timestamp with time zone NOT NULL,
            hits            integer NOT NULL DEFAULT 0,
            expires_at      timestamp with time zone NOT NULL,
            PRIMARY KEY (key_hash, window_seconds, window_start),
            CONSTRAINT ck_shared_counters_key CHECK (key_hash ~ '^[0-9a-f]{64}$'),
            CONSTRAINT ck_shared_counters_window CHECK (window_seconds BETWEEN 1 AND 86400)
        )
        """
    )
    op.execute("CREATE INDEX ix_shared_counters_expires ON public.shared_counters (expires_at)")
    op.execute(
        """
        CREATE TABLE public.shared_flags (
            key_hash    char(64) PRIMARY KEY,
            value       text NOT NULL,
            expires_at  timestamp with time zone NOT NULL,
            CONSTRAINT ck_shared_flags_key CHECK (key_hash ~ '^[0-9a-f]{64}$'),
            CONSTRAINT ck_shared_flags_value CHECK (length(value) <= 2048)
        )
        """
    )
    op.execute("CREATE INDEX ix_shared_flags_expires ON public.shared_flags (expires_at)")
    for table in ("shared_counters", "shared_flags"):
        op.execute(f"ALTER TABLE public.{table} OWNER TO agentops_db_owner")
        # No tenant column: no direct access for the runtime role, functions only.
        op.execute(f"REVOKE ALL ON public.{table} FROM PUBLIC, agentops_runtime")

    for signature, ddl in _FUNCTIONS.items():
        op.execute(ddl)
        op.execute(f"ALTER FUNCTION public.{signature} OWNER TO agentops_db_owner")
        op.execute(f"REVOKE ALL ON FUNCTION public.{signature} FROM PUBLIC")
        op.execute(f"GRANT EXECUTE ON FUNCTION public.{signature} TO agentops_runtime")


def downgrade() -> None:
    for signature in _FUNCTIONS:
        op.execute(f"DROP FUNCTION IF EXISTS public.{signature}")
    op.execute("DROP TABLE IF EXISTS public.shared_flags")
    op.execute("DROP TABLE IF EXISTS public.shared_counters")
