# Plan: a hosted version of AgentOps

Status: Steps 1–6 MVP code path + durable eval store (`e2e5016`) shipped
(`e2e5005`–`e2e5016`). Still open for launch: live Stripe keys, counsel-reviewed
legal/DPA text. Updated 2026-12-15.

## Goal

A company can find the product, sign up, connect an agent and see its first decision in under ten
minutes, without installing anything. Later, it pays by card.

## Where things stand

The product is designed for one company running its own copy. Six things block a shared, hosted
service:

| # | Today | Problem for a hosted service |
|---|---|---|
| 1 | Guard decisions, approvals, quotas, live run history, and eval store are durable (`e2e5005`–`e2e5007`, `e2e5010`, `e2e5016`, `AGENTOPS_GUARD_DURABLE`) | Some in-process caches remain; core console/guard/eval state survives restarts. |
| 2 | Console operators can live in Postgres (`tenants` / `console_users` / `tenant_memberships`, `e2e5008`) with tenant-scoped sessions; API keys and many installs still use env (`AGENTOPS_API_KEYS`, `AGENTOPS_DASHBOARD_USERS`) | Self-service sign-up, invites and key minting are still missing; env remains for local demos. |
| 3 | Guard policy comes from environment variables (`AGENTOPS_GUARD_DENY`...) | One policy for everyone. Each customer needs their own rules, edited in the console. |
| 4 | The console's activity and approval inbox show every tenant | One customer would see another's agents and approvals. This must be fixed before a second customer is on the service. |
| 5 | Daily decision meters + soft plan limits shipped (`usage_daily_counters`, `e2e5011`); billing/subscriptions still open | Cards and invoices need step 5. |
| 6 | Eval store write-through to Postgres (`e2e5016`, scope `__evals__`); JSON file remains fallback | Optional: per-tenant eval scopes later. |

Rows 1, 2, 3, 5 and 6 need new database tables. That is the schema work you have kept on hold.

## Two ways to start

### Option A: managed pilots first. No schema change.

Run a separate copy of today's Docker image, with its own Postgres, for each pilot customer. You
create their keys and console accounts and bill them by invoice.

- **Pros:** can start now. Each customer is fully isolated, which enterprise buyers like.
  No billing code is needed.
- **Cons:** decisions and pending approvals are still lost on restart (row 1), so it suits pilots,
  not production. Each customer is a deployment you run by hand. Doesn't scale past a handful.

### Option B: a real multi-tenant service. Needs the schema slice below.

One service with sign-up, teams, keys, per-customer policy, usage and billing.

### My recommendation

Do A for your first 3 to 5 design partners while B is built. Pilots give you feedback and
references, and B takes several build sessions.

Row 1 (durable decisions) also helps A and self-hosting customers. It's the first piece of B
worth approving even if you stay with A for a while.

## The schema slice B needs (for your approval)

This is not the whole frozen 24-table Phase 4 design. It's the smallest set needed for hosting.
It reuses the frozen design's tables where they fit, so it is a step towards Phase 4, not a
detour.

| Table | From the frozen design? | Holds |
|---|---|---|
| `tenants` | yes (#1) | One row per customer company: name, region, plan, status |
| `principals` | yes (#2) | People (console users) and agents, with roles, per tenant |
| `memberships` / invites | new | Who belongs to which tenant, invitations by email |
| `api_keys` | new | Agent keys: label, hash only, roles, created and revoked dates, last used |
| `policies`, `policy_versions` | yes (#17, #18) | Each tenant's deny and approval rules, with history |
| `guard_decisions` | new | Every decision and its reported result, replacing the in-memory store |
| `interactive_approvals`, `approval_signatures` | yes (#14, #15) | Pending approvals and who signed or rejected them, surviving restarts |
| `usage_counters` | new | Decisions per tenant per day, for plans and bills |
| `subscriptions` | new | Each tenant's plan and its billing provider's customer and subscription ids |

**Rules for all of these:**
- Every tenant table gets `FORCE ROW LEVEL SECURITY`, using the existing dual-GUC pattern in
  `app/db/rls.py`.
- Isolation tests prove that one tenant cannot read another's rows.
- Audit events keep their write-once (WORM) protection.

**Data kept:** decisions keep their action, resource and reason, plus a *scrubbed* payload capped
at 2,000 characters, as today. A retention setting per plan deletes old rows, for example after
30 or 365 days.

## What gets built, in order

| Step | What | Size | Needs schema? |
|---|---|---|---|
| 1 | Durable decisions and approvals: move the in-memory stores to Postgres, so several servers can run | Large | Yes: `guard_decisions`, approvals |
| 2 | Tenants, users and teams: **shipped MVP** — invites, password reset, public sign-up (`AGENTOPS_PUBLIC_SIGNUP`). Still open: email delivery | Large | Yes |
| 3 | Self-service keys and policy: **shipped MVP** — `agent_api_keys` + `tenant_guard_policies` (`e2e5009`), console create/revoke/policy APIs, `create_api_key.py --persist` | Medium | Yes |
| 4 | Usage and plans: **shipped MVP** — `usage_daily_counters` + `tenants.plan_code` / `monthly_decision_limit` (`e2e5011`), meter on guard `STORE.add`, soft warn/grace/over, `GET /api/v1/guard/console/usage` | Medium | Yes |
| 5 | Billing: **shipped MVP** — plan catalog, `tenant_subscriptions` (`e2e5015`), stub upgrade + Stripe checkout/webhook when keys set; console `/billing` + `/billing/checkout` | Medium | Yes |
| 6 | Launch hardening: **partial** — rate limits, health/status, export/wipe, SMTP, alert rules, `/terms`+`/privacy`+`/dpa`, backup drill, durable eval store (`e2e5016`). Still open: live Stripe keys, counsel-reviewed legal/DPA copy | Medium | no |
| Later | Company SSO (SAML) sign-in for enterprise plans, EU and India regions, SOC 2 | Large | small |

Each step ships with tests, as before. Steps 1 to 3 also make self-hosted installs better, so the
work isn't wasted if hosting waits.

## Running it

- **Servers:** the existing Docker image on a managed platform (Render, Fly.io, Railway, or
  AWS/GCP once you have revenue), with two or more instances behind HTTPS.
- **Database:** managed Postgres with row-level security, daily backups and point-in-time
  recovery (Neon, Supabase, Crunchy Bridge or Amazon RDS).
- **Email:** a transactional email service for verification, invites and approval
  notifications.
- **Monitoring:** the OpenTelemetry export you already have, pointed at Grafana Cloud or Honeycomb.
- **Cost:** at pilot scale, expect tens of US dollars a month for hosting. Check current prices
  when choosing; they change.

## Billing: a choice you need to make

| Provider | How it works | Good when |
|---|---|---|
| Stripe | You are the seller; Stripe processes payments. You handle sales tax, VAT and GST yourself (Stripe Tax helps). | You have a registered company in a country where Stripe fully supports your account type |
| Paddle or Lemon Squeezy | "Merchant of record": they sell on your behalf and handle global tax and invoices, for a higher fee | You're a solo founder selling worldwide and don't want to deal with tax in many countries |
| Razorpay | Strong for customers paying in India | Your first customers are in India |

Check availability and fees for your country and company type before choosing. The billing code
in step 5 is written against one provider, so decide before step 5.

## Pricing: decide the unit

The draft on the website has Developer (free), Pilot (free for 90 days) and Enterprise (custom).
A hosted service needs one unit to count. Options:

- **Per decision** (for example, a free allowance each month, then paid tiers). This is fair
  because cost follows use, and it's easy to meter. Customers may hesitate to govern everything
  if each check costs money.
- **Per agent (API key) per month.** Simple and predictable, but one key can hide many agents.
- **Per reviewer seat.** Familiar, but it charges for the people you want more of.

My suggestion: plans by number of agents, with a generous decision allowance and a soft limit.

**What happens at the limit matters for a security product.** Hard-blocking every agent the
moment a bill is overdue would break customers' production. Silently allowing everything would
remove the protection. A sensible middle:
- warn at 80% of the allowance;
- give a grace period past 100%;
- after that, keep enforcing *deny* rules, but stop recording new history until the customer
  upgrades.

This is your call.

## Self-host backup drill (step 6)

Until a managed provider owns PITR, treat Postgres as the source of truth:

```bash
python scripts/backup_drill.py                  # print the drill
python scripts/backup_drill.py --execute        # write backups/agentops-*.sql
```

Then restore into a scratch instance and run `alembic current` + `GET /health/ready`.
Keep at least one off-box copy; rotate weekly.

## Decisions I need from you

1. **Product name and domain.** "AgentOps" clashes with agentops.ai. This blocks launch, not
   building.
2. **Option A pilots first, then B (recommended), or straight to B?**
3. **Approve the schema slice above**, or tell me which tables to leave out. I won't write a
   migration until you say so.
4. **Billing provider:** Stripe, Paddle or Lemon Squeezy, or Razorpay. Needed before step 5.
5. **Pricing unit and what happens at the limit.** Needed before step 4.
6. **First region:** US, EU or India. It decides where the database lives.

Approving item 3 alone is enough for me to start step 1 (durable decisions). That step helps
every way you sell.
