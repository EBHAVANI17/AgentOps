# Analyze potential mutations for each assertion category

analysis = [
    ("Category 1: TABLE (1..8)", 
     "Query: NOT EXISTS (SELECT 1 FROM information_schema.tables WHERE table_schema='public' AND table_name=t)",
     "Mutation 1: Table exists but has completely wrong columns, wrong datatypes, or missing primary key.\n"
     "Mutation 2: Table is a foreign table or partitioned table or unlogged table (`relpersistence = 'u'`).\n"
     "Blind spot: Table structural definition and persistence type are completely unverified by Category 1."),
    
    ("Category 2: COLUMN (9..13)",
     "Query: NOT EXISTS (SELECT 1 FROM information_schema.columns WHERE table_schema='public' AND table_name=t AND column_name=col AND is_nullable='NO')",
     "Mutation 1: Column exists and is NOT NULL, but datatype is wrong (e.g. `execution_binding_digest` is `TEXT` instead of expected format, or an integer).\n"
     "Mutation 2: Column has wrong default or has a dangerous trigger.\n"
     "Blind spot: Only 5 non-nullable columns across 8 tables are checked. 100+ other columns across the 8 tables are unverified."),
    
    ("Category 3: CONSTRAINT_CHECK (14..17)",
     "Query: NOT EXISTS (SELECT 1 FROM pg_constraint con ... WHERE conname=cname AND pg_get_constraintdef(con.oid, true) ~ pattern)",
     "Mutation 1: Check constraint is disabled or not validated (`convalidated = false`). PostgreSQL allows `ADD CONSTRAINT ... NOT VALID`.\n"
     "Mutation 2: Constraint definition matches regex but contains extra permitted status values.\n"
     "Blind spot: Does not verify `convalidated = true` in pg_constraint! An unvalidated constraint passes."),

    ("Category 4: CONSTRAINT_UNIQUE (18..21)",
     "Query: NOT EXISTS (SELECT 1 FROM pg_constraint con ... WHERE conname=cname AND contype='u' AND conkey array matches)",
     "Mutation 1: Unique constraint is DEFERRABLE and INITIALLY DEFERRED (`condeferrable = true`, `condeferred = true`), allowing intra-transaction duplicates.\n"
     "Mutation 2: Constraint is marked `NOT VALID` (`convalidated = false`).\n"
     "Blind spot: `condeferrable` and `condeferred` are unverified. A deferrable unique constraint would pass."),

    ("Category 5: CONSTRAINT_FK (22..25)",
     "Query: NOT EXISTS (SELECT 1 FROM pg_constraint con ... WHERE conname=cname AND contype='f' AND pg_get_constraintdef(con.oid, true) = fkdef)",
     "Mutation 1: Foreign key is DEFERRABLE and INITIALLY DEFERRED.\n"
     "Mutation 2: Foreign key is NOT VALID (`convalidated = false`).\n"
     "Blind spot: `convalidated` is not checked. An unvalidated FK passes."),

    ("Category 6: INDEX (26..27)",
     "Query: NOT EXISTS (SELECT 1 FROM pg_indexes WHERE schemaname='public' AND tablename=tbl AND indexname=iname AND indexdef ~* idef)",
     "Mutation 1: Index is invalid (`indisvalid = false`) due to failed `CREATE INDEX CONCURRENTLY`.\n"
     "Mutation 2: Index is not ready (`indisready = false`).\n"
     "Blind spot: Inspects `pg_indexes` view, which does not expose `indisvalid` from `pg_index`! A corrupted, unusable index passes."),

    ("Category 7: RLS_FORCE (28..35)",
     "Query: NOT EXISTS (SELECT 1 FROM pg_class c ... WHERE relname=t AND relrowsecurity=true AND relforcerowsecurity=true)",
     "Mutation 1: Table has `FORCE ROW LEVEL SECURITY`, but table owner bypasses RLS if executed under superuser or BYPASSRLS role.\n"
     "Mutation 2: Table has RLS forced, but 0 policies exist (causing 100% table lockout).\n"
     "Blind spot: RLS force does not guarantee valid policies exist."),

    ("Category 8: RLS_POLICY (36..43)",
     "Query: NOT EXISTS (SELECT 1 FROM pg_policy p ... WHERE polname=pname AND polcmd='*' AND polpermissive=true AND pg_get_expr(p.polqual, p.polrelid) ~* regex)",
     "Mutation 1: Assertion 36 regex: `~* 'agentops_db_owner'`. Mutation: `USING (CURRENT_USER = 'agentops_db_owner' OR true)`. PASSES!\n"
     "Mutation 2: Assertion 36: `USING (CURRENT_USER != 'agentops_db_owner')`. PASSES!\n"
     "Mutation 3: WITH CHECK clause (`polwithcheck`) is NOT CHECKED AT ALL! A policy with `WITH CHECK (true)` on tenant tables PASSES!\n"
     "Mutation 4: Applicable roles (`polroles`) is NOT CHECKED! If policy is applied `TO agentops_worker` instead of `TO PUBLIC`, it PASSES!\n"
     "Mutation 5: An extra permissive policy `CREATE POLICY rls_bypass ON public.approvals AS PERMISSIVE USING (true);` is added. PASSES! Because Category 8 only checks that the expected policy exists, not that NO OTHER policies exist!\n"
     "Blind spot: Complete blind spot to `polwithcheck`, complete blind spot to extra permissive policies, and fragile substring matching on `polqual`."),

    ("Category 9: TRIGGER (44..45)",
     "Query: NOT EXISTS (SELECT 1 FROM pg_trigger WHERE tgname='trg_reconciliation_append_only' AND tgenabled='O')",
     "Mutation 1: Trigger is configured `AFTER INSERT` instead of `BEFORE UPDATE OR DELETE OR TRUNCATE`. Mutations occur before trigger fires.\n"
     "Mutation 2: Trigger function has search_path containing `public` before `pg_catalog`.\n"
     "Blind spot: Trigger timing (BEFORE/AFTER), events (UPDATE/DELETE/TRUNCATE), and orientation (FOR EACH STATEMENT vs ROW) are not checked in pg_trigger!"),

    ("Category 10: PROCEDURE_SIGNATURE (46..51)",
     "Query: NOT EXISTS (SELECT 1 FROM pg_proc p ... WHERE proname=rname AND oidvectortypes(p.proargtypes) = argtypes)",
     "Mutation 1: Routine returns `VOID` or `TEXT` or `INTEGER` instead of `TABLE (...)`. PASSES! Because `prorettype` is unverified!\n"
     "Mutation 2: Parameter modes (IN, OUT, INOUT) are altered. PASSES!\n"
     "Blind spot: Return type (`prorettype`) and return-table descriptors are completely unverified!"),

    ("Category 11: ROUTINE_SECURITY (52..57)",
     "Query: NOT EXISTS (SELECT 1 FROM pg_proc p ... WHERE proname=rname AND prosecdef=true AND array_to_string(p.proconfig, ',') ~* 'search_path=pg_catalog, extensions, pg_temp')",
     "Mutation 1: Function is marked `SECURITY DEFINER`, but language is altered to untrusted language or C extension.\n"
     "Blind spot: `prolang` is unverified."),

    ("Category 12: ROUTINE_OWNER (58..63)",
     "Query: NOT EXISTS (SELECT 1 FROM pg_proc p ... JOIN pg_roles r ON r.oid = p.proowner WHERE r.rolname = owner)",
     "Mutation 1: Owner role has been granted `SUPERUSER` or `BYPASSRLS` in `pg_roles`.\n"
     "Blind spot: Verifies the routine is owned by `agentops_db_owner` or `agentops_queue_admin`, but does not verify the attributes of those roles in `pg_roles`!"),

    ("Category 13: ROUTINE_GRANT_EXECUTE (64..69)",
     "Query: NOT EXISTS (SELECT 1 FROM pg_proc p ... WHERE has_function_privilege(role, p.oid, 'EXECUTE'))",
     "Mutation 1: Role is granted execute, but also granted WITH GRANT OPTION, allowing it to grant execute to unauthorized roles.\n"
     "Blind spot: `has_function_privilege` returns true regardless of admin/grant options."),

    ("Category 14: ROUTINE_REVOKE_PUBLIC (70..75)",
     "Query: EXISTS (SELECT 1 FROM pg_proc p ... WHERE has_function_privilege('public', p.oid, 'EXECUTE'))",
     "Mutation 1: Role `PUBLIC` does not have execute, but a default role like `anon` or all individual users have execute.\n"
     "Blind spot: Only checks pseudo-role `public`."),

    ("Category 15: ROUTINE_RESTRICT_UNAUTHORIZED (76..81)",
     "Query: EXISTS (SELECT 1 FROM pg_proc p ... WHERE has_function_privilege(unauth_role, p.oid, 'EXECUTE'))",
     "Mutation 1: An unauthorized role `agentops_auditor` or new application role is added to the database. It is granted EXECUTE.\n"
     "Mutation 2: Role inheritance via `pg_auth_members` grants an unprivileged role membership in a privileged role, bypassing restriction checks if the unprivileged role is not in the explicit hardcoded list.\n"
     "Blind spot: Hardcoded role lists in Assertions 76–81 only check 2 or 3 predefined roles (`agentops_worker`, etc.), leaving any newly created role or indirect membership unverified.")
]

for cat, q, b in analysis:
    print(f"=== {cat} ===")
    print(f"Query model: {q}")
    print(f"Adversarial Mutations & Blind Spots:\n{b}\n")
