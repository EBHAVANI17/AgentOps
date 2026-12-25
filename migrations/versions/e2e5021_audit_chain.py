"""audit_chain: per-tenant hash-chained, append-only audit log (additive)

ADDITIVE ONLY. Every guard decision, status change, approval signature and
rejection is appended here as one entry whose hash covers the previous entry's
hash. Editing, deleting or reordering any past entry breaks every later hash, so
GET /api/v1/guard/audit/verify finds it. Deleting the newest entries is caught by
comparing with a signed checkpoint saved outside the database
(GET /api/v1/guard/audit/checkpoint).

The runtime role has no direct access to the table. It can only append through
fn_audit_append, which takes a per-tenant lock, picks the sequence number and the
previous hash itself and computes the new hash in the database, so the app cannot
choose them. Reads go through fn_audit_read / fn_audit_head. All three check that
the tenant argument matches the session's two tenant settings, as the RLS
policies on tenant tables do. Triggers refuse UPDATE, DELETE and TRUNCATE even for
the owner; only someone who disables the triggers can change rows, and then the
chain shows it.

Hash of entry n (hex SHA-256 of UTF-8 text, fields joined by a newline):
    "agentops-audit-v1", prev_hash, tenant_id, seq, event_type, subject,
    recorded_at, body
None of the fields can contain a newline (checked here), so the join is
unambiguous. app/audit/chain.py computes the same value to verify.

Revision ID: e2e5021
Revises: e2e5020
Create Date: 2026-12-21

"""
from typing import Sequence, Union

from alembic import op


revision: str = "e2e5021"
down_revision: Union[str, Sequence[str], None] = "e2e5020"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_TENANT_CHECK = """
            IF p_tenant IS NULL
               OR p_tenant IS DISTINCT FROM current_setting('app.tenant_id', true)
               OR p_tenant IS DISTINCT FROM current_setting('agentops.authenticated_tenant', true) THEN
                RAISE EXCEPTION 'audit chain: tenant does not match the session';
            END IF;
"""

_FUNCTIONS = {
    "fn_audit_append(text, text, text, text, text)": f"""
        CREATE FUNCTION public.fn_audit_append(
            p_tenant text, p_event text, p_subject text, p_at text, p_body text
        )
        RETURNS TABLE (seq bigint, prev_hash text, entry_hash text)
        LANGUAGE plpgsql
        VOLATILE
        SECURITY DEFINER
        SET search_path = public, pg_temp
        AS $$
        DECLARE
            v_seq bigint;
            v_prev text;
            v_hash text;
        BEGIN
{_TENANT_CHECK}
            IF p_event !~ '^[a-z][a-z0-9_.]{{0,63}}$' THEN
                RAISE EXCEPTION 'audit chain: invalid event type';
            END IF;
            IF p_subject IS NULL OR length(p_subject) > 200 OR position(E'\\n' IN p_subject) > 0
               OR p_at IS NULL OR length(p_at) > 64 OR position(E'\\n' IN p_at) > 0
               OR p_body IS NULL OR length(p_body) > 65536 OR position(E'\\n' IN p_body) > 0
               OR position(E'\\n' IN p_tenant) > 0 THEN
                RAISE EXCEPTION 'audit chain: invalid entry field';
            END IF;
            -- One writer per tenant at a time, so seq and prev_hash are exact.
            PERFORM pg_advisory_xact_lock(hashtextextended('agentops-audit:' || p_tenant, 0));
            SELECT c.seq, c.entry_hash INTO v_seq, v_prev
            FROM public.audit_chain c
            WHERE c.tenant_id = p_tenant
            ORDER BY c.seq DESC
            LIMIT 1;
            v_seq := coalesce(v_seq, 0) + 1;
            v_prev := coalesce(v_prev, repeat('0', 64));
            v_hash := encode(sha256(convert_to(concat_ws(E'\\n',
                'agentops-audit-v1', v_prev, p_tenant, v_seq::text, p_event, p_subject, p_at, p_body
            ), 'UTF8')), 'hex');
            INSERT INTO public.audit_chain
                (tenant_id, seq, event_type, subject, recorded_at, body, prev_hash, entry_hash)
            VALUES (p_tenant, v_seq, p_event, p_subject, p_at, p_body, v_prev, v_hash);
            RETURN QUERY SELECT v_seq, v_prev, v_hash;
        END;
        $$
    """,
    "fn_audit_read(text, bigint, integer)": f"""
        CREATE FUNCTION public.fn_audit_read(p_tenant text, p_after bigint, p_limit integer)
        RETURNS TABLE (
            seq bigint, event_type text, subject text, recorded_at text, body text,
            prev_hash text, entry_hash text, inserted_at timestamp with time zone
        )
        LANGUAGE plpgsql
        STABLE
        SECURITY DEFINER
        SET search_path = public, pg_temp
        AS $$
        BEGIN
{_TENANT_CHECK}
            RETURN QUERY
            SELECT c.seq, c.event_type, c.subject, c.recorded_at, c.body,
                   c.prev_hash::text, c.entry_hash::text, c.inserted_at
            FROM public.audit_chain c
            WHERE c.tenant_id = p_tenant AND c.seq > coalesce(p_after, 0)
            ORDER BY c.seq
            LIMIT least(greatest(coalesce(p_limit, 1000), 1), 5000);
        END;
        $$
    """,
    "fn_audit_head(text)": f"""
        CREATE FUNCTION public.fn_audit_head(p_tenant text)
        RETURNS TABLE (seq bigint, entry_hash text, entries bigint)
        LANGUAGE plpgsql
        STABLE
        SECURITY DEFINER
        SET search_path = public, pg_temp
        AS $$
        BEGIN
{_TENANT_CHECK}
            RETURN QUERY
            SELECT coalesce(max(c.seq), 0)::bigint,
                   coalesce((SELECT h.entry_hash::text FROM public.audit_chain h
                             WHERE h.tenant_id = p_tenant ORDER BY h.seq DESC LIMIT 1),
                            repeat('0', 64)),
                   count(*)::bigint
            FROM public.audit_chain c
            WHERE c.tenant_id = p_tenant;
        END;
        $$
    """,
}


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE public.audit_chain (
            tenant_id    text NOT NULL,
            seq          bigint NOT NULL,
            event_type   text NOT NULL,
            subject      text NOT NULL,
            recorded_at  text NOT NULL,
            body         text NOT NULL,
            prev_hash    char(64) NOT NULL,
            entry_hash   char(64) NOT NULL,
            inserted_at  timestamp with time zone NOT NULL DEFAULT clock_timestamp(),
            PRIMARY KEY (tenant_id, seq),
            CONSTRAINT ck_audit_chain_seq CHECK (seq >= 1),
            CONSTRAINT ck_audit_chain_prev CHECK (prev_hash ~ '^[0-9a-f]{64}$'),
            CONSTRAINT ck_audit_chain_hash CHECK (entry_hash ~ '^[0-9a-f]{64}$')
        )
        """
    )
    op.execute(
        """
        CREATE FUNCTION public.fn_audit_chain_immutable()
        RETURNS trigger
        LANGUAGE plpgsql
        AS $$
        BEGIN
            RAISE EXCEPTION 'audit_chain is append-only (% refused)', TG_OP;
        END;
        $$
        """
    )
    op.execute(
        """
        CREATE TRIGGER trg_audit_chain_no_update
        BEFORE UPDATE OR DELETE ON public.audit_chain
        FOR EACH ROW EXECUTE FUNCTION public.fn_audit_chain_immutable()
        """
    )
    op.execute(
        """
        CREATE TRIGGER trg_audit_chain_no_truncate
        BEFORE TRUNCATE ON public.audit_chain
        FOR EACH STATEMENT EXECUTE FUNCTION public.fn_audit_chain_immutable()
        """
    )
    op.execute("ALTER TABLE public.audit_chain OWNER TO agentops_db_owner")
    op.execute("ALTER FUNCTION public.fn_audit_chain_immutable() OWNER TO agentops_db_owner")
    # Functions only: the runtime role must not pick seq or prev_hash itself.
    op.execute("REVOKE ALL ON public.audit_chain FROM PUBLIC, agentops_runtime")

    for signature, ddl in _FUNCTIONS.items():
        op.execute(ddl)
        op.execute(f"ALTER FUNCTION public.{signature} OWNER TO agentops_db_owner")
        op.execute(f"REVOKE ALL ON FUNCTION public.{signature} FROM PUBLIC")
        op.execute(f"GRANT EXECUTE ON FUNCTION public.{signature} TO agentops_runtime")


def downgrade() -> None:
    for signature in _FUNCTIONS:
        op.execute(f"DROP FUNCTION IF EXISTS public.{signature}")
    op.execute("DROP TABLE IF EXISTS public.audit_chain")
    op.execute("DROP FUNCTION IF EXISTS public.fn_audit_chain_immutable()")
