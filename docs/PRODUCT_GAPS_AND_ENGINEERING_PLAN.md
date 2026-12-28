# AgentOps: gaps, plan, system design and engineering plan

Audit date: 2026-12-27. Scope: the public website (`/landing`, `/login`), the console, and
the backend as deployed on Render (free plan, Docker) with Neon Postgres.

Severity: **P0** = a security hole or a false claim, fix before showing the product to
anyone. **P1** = a buyer or reviewer will notice. **P2** = makes the product stand out.

---

## 1. Gap list

### A. Backend and security

| # | Gap | Sev | Evidence |
|---|-----|-----|----------|
| A1 | **Password reset returns the reset token in the API response by default.** Anyone who knows a database operator's username can reset their password and take over the account. | P0 | `AGENTOPS_PASSWORD_RESET_RETURN_TOKEN` defaults to `on` (`app/security/password_reset.py`). It is not set on Render. |
| A2 | **Rate limiter trusts the client-supplied `X-Forwarded-For`.** A client can send a new fake IP on every request and never be limited. | P0 | `app/security/rate_limit.py::_client_key` uses the left-most XFF value. |
| A3 | **Behind Render's proxy every visitor has the same IP.** Per-IP limits (demo sign-in, playground) treat all visitors as one. | P1 | Render logs show requests from `10.196.x.x`. Uvicorn's `--proxy-headers` only trusts 127.0.0.1. |
| A4 | **Billing upgrades for free when Stripe isn't set up.** Any tenant admin can switch to Pro or Enterprise in production with no payment. | P1 | `app/billing/service.py::start_checkout` "stub" path. |
| A5 | **No browser security headers** (frame, content-type sniffing, referrer, HSTS). Clickjacking is possible on the console. | P1 | No header middleware in `app/main.py`. |
| A6 | Password reset requests have no per-user throttle (only the global HTTP limit). | P1 | `request_reset` |
| A7 | No "Forgot password?" in the UI; the reset API is only usable by hand. | P2 | `login.html` |
| A8 | Decisions and audit entries are kept forever; there is no retention setting. The privacy page and DPA talk about retention. | P2 | No purge job. |
| A9 | Render has no health check path, so a hung server is not restarted. | P1 | `get_service`: `healthCheckPath` empty. A dashboard setting, not code. |
| A10 | Approval alerts only go to Slack: no email or generic webhook for a pending approval. | P2 | `app/integrations/slack.py` only. |

### B. Website (landing page)

| # | Gap | Sev | Notes |
|---|-----|-----|-------|
| B1 | ~~Invented testimonial, made-up numbers, "SOC 2", features that don't exist~~ | P0 | **Fixed in PR #7.** |
| B2 | **The "Simulate" bar is fake.** The fields do nothing; the button just opens the console. | P1 | Floating bar under the hero. |
| B3 | No footer links to Terms, Privacy, DPA, Status, GitHub, though those pages exist. | P1 | Buyers and their lawyers look for these. |
| B4 | No contact / "Book a demo". | P1 | **Built:** a "Talk to us" form that appears once the owner sets `AGENTOPS_CONTACT_EMAIL` or `AGENTOPS_CONTACT_WEBHOOK_URL`. |
| B5 | Nothing visitors can try without signing in. | P2 | The one-click demo (PR #7) covers the console; a no-sign-in "try it" box sells faster. |

### C. Product: what would make it unique

| # | Idea | Sev | Why it matters |
|---|------|-----|----------------|
| C1 | **Policy packs**: one click applies a ready policy for Banking (PCI DSS), Healthcare (HIPAA) or "EU AI Act: human oversight". | P2 | Buyers think in regulations, not regexes. |
| C2 | **Compliance evidence pack**: one export with decisions, approvals, blocked actions, policy in force and the signed audit checkpoint, as a printable report. | P2 | Auditors ask for exactly this. |
| C3 | **Public audit verifier**: check an exported audit log's hash chain and signature in the browser. | P2 | Proves the log is tamper-evident without trusting AgentOps. |
| C4 | **Agent report card**: per agent, how often it is blocked, what it tried, and the trend. | P2 | Managers understand it without reading logs. |
| C5 | **Shadow "what if" report**: "this rule would have blocked 14 actions last week". | P2 | Turns shadow mode into a sales tool. |

---

## 2. Plan (phases)

**Phase 1: Safe to show (done).** A1, A2, A3, A4, A5, A6 in the backend; B2 (a real "try it"
box) and B3 (footer links) on the website.

**Phase 2: Sell to regulated buyers (done).** C1 policy packs, then C2 evidence pack.

**Phase 3: Prove and retain (done).** C3 audit verifier, C4 report card, C5 what-if report, A7 forgot
password (with SMTP), A8 retention, A10 email/webhook alerts.

**Needs the owner, not code:** A9 (set Health Check Path `/health` in Render), B4 (set `AGENTOPS_CONTACT_EMAIL` or the contact
webhook), `AGENTOPS_GRANT_SIGNING_KEY` and `AGENTOPS_APPROVAL_SECRET` on Render, and
`AGENTOPS_DEMO_LOGIN=on` once PR #7 is merged.

---

## 3. System design (Phase 1 and 2)

```
 Browser ──► Render edge proxy ──► uvicorn ──► SecurityHeaders ─► RateLimit ─► FastAPI routes
                (adds its peer IP                │                    │
                 to X-Forwarded-For)             │             client_ip(request)
                                                 │                    │
                                        headers on every reply   app/security/client_ip.py
                                                                 (trusted hops from the right)
```

**Client IP (A2, A3).** One function, `app.security.client_ip.client_ip(request)`, used by
every per-IP limit (HTTP rate limit, login lockout, demo sign-in, playground, the public "try"
box). It reads `X-Forwarded-For` **from the right**, skipping `AGENTOPS_TRUSTED_PROXY_HOPS`
entries (default 0 = ignore the header and use the socket peer). On Render set it to 1: Render
appends the real client IP as the last entry, so a value the client forged sits further left and
is ignored.

**Security headers (A5).** A small middleware adds `X-Content-Type-Options: nosniff`,
`X-Frame-Options: DENY`, `Referrer-Policy: strict-origin-when-cross-origin`,
`Permissions-Policy` (camera, microphone and geolocation off) and, when the session cookie is
`Secure`, `Strict-Transport-Security`. No CSP yet: the pages use inline scripts, so a CSP needs
nonces and is its own change.

**Password reset (A1, A6).** Returning the token becomes opt-in
(`AGENTOPS_PASSWORD_RESET_RETURN_TOKEN=on` only for local development). Reset requests are
limited to 5 an hour per username and 20 an hour per IP, and the reply is the same generic text
either way, so it doesn't reveal which usernames exist.

**Billing (A4).** The free "stub" upgrade runs only with `AGENTOPS_BILLING_STUB=on`. Without it
and without Stripe, checkout answers 503 "Billing is not set up".

**Public "try it" box (B2).** `POST /api/v1/public/try` with `{action, destination, text}`:

* runs the real injection detector, PII scanner and data-loss destination check against a fixed
  sample policy (approved domains `yourbank.com` and `slack.com`, PII redaction on);
* stores nothing, needs no API key, caps the text at 2,000 characters, and allows 30 requests a
  minute per IP;
* returns `allow | redacted | blocked | approval` with the reasons and the redacted text.

The landing page's fake bar becomes a "Try to trick the agent" box with three presets
(prompt injection, card number to Slack, export to an unknown site) and free text.

**Policy packs (C1).** `app/guard/policy_packs.py` declares packs as data (deny prefixes,
approval prefixes, argument rules, PII mode, DLP settings). `GET /api/v1/guard/console/policy/packs`
lists them. Applying a pack fills the Settings form; the admin reviews it and saves through the
existing `PUT /policy` path, so validation, audit and shadow mode all still apply.

**Evidence pack (C2).** `GET /api/v1/guard/console/evidence?days=30` (admin only) returns, for the
signed-in tenant: the policy in force, decision counts by outcome, every blocked or approval
decision (scrubbed), who approved what, and the latest signed audit checkpoint with its public
key id. `/evidence` renders it as a printable page ("Save as PDF").

---

**Phase 3 design.**

* *Audit verifier (C3):* `GET /console/audit/export` returns the full chain and a signed
  checkpoint. `/verify` is a static page that recomputes every SHA-256 link with WebCrypto and
  checks the Ed25519 checkpoint signature against `/.well-known/jwks.json` or pasted keys.
  Nothing leaves the browser.
* *Report card (C4) and what-if (C5):* `app/guard/insights.py`, pure functions over at most the
  500 most recent decisions in the period (the response says when it was capped). What-if replays
  prefix rules only, because arguments are stored as a digest.
* *Approval alerts (A10):* `app/notify/approvals.py`, called next to the Slack notifier. Email per
  tenant, plus a webhook with an HMAC signature. Sent in a background thread, never with payloads,
  never for the demo tenant.
* *Retention (A8):* migration e2e5024 adds a SECURITY DEFINER purge owned by the database owner
  and not granted to the runtime role. The app calls it hourly through the migrator connection,
  under a shared claim so one server does the work. The audit chain is append-only and is kept.
* *Forgot password (A7):* the sign-in page asks for a link; the email carries
  `/login?reset=<token>`; the page drops the token from the address bar before anything else
  loads, then sets the new password.

---

**Phase 4: Activation (done).** A setup checklist on the Overview (tenant steps, plus missing
server settings for admins), a weekly digest email built from the report card, and the contact
form (B4), off until the owner says where messages go.

**Phase 5: LLM evaluation and observability (done).** Answer grounding (`POST /guard/grounding`):
faithfulness, answer relevancy, context precision and recall, as Ragas and DeepEval define them,
with a free lexical engine that refuses invented figures and an optional LLM engine; golden sets
scored in the console and exported for Ragas, DeepEval and Promptfoo. Traces tagged for Langfuse
and Arize Phoenix (OpenInference span kinds, session ids, input/output summaries, never payloads),
and LLM token usage and cost reported with results, shown per agent on the report card and digest.
An optional Amazon Bedrock judge (off by default). A red-team test in Settings: 27 attacks through
the tenant's own rules, with no side effects, one-click fixes and a re-test of the unsaved form.
Prompt-injection handling is a per-tenant setting (migration e2e5025).

---

## 4. Engineering plan

| Step | Change | Files | Tests |
|------|--------|-------|-------|
| 1 | `client_ip()` + `AGENTOPS_TRUSTED_PROXY_HOPS`; use it everywhere | `app/security/client_ip.py`, `rate_limit.py`, `main.py`, `live_ops.py` | forged XFF ignored; hops=1 takes the right-most |
| 2 | Security headers middleware | `app/security/headers.py`, `main.py` | headers on HTML and API replies; HSTS only when secure |
| 3 | Reset token opt-in + reset throttles | `password_reset.py`, `main.py`, `.env.example` | no token by default; 6th request in an hour gets the generic reply without a new token |
| 4 | Billing stub opt-in | `billing/service.py`, `.env.example` | 503 without Stripe or the stub flag |
| 5 | Public "try" endpoint + landing box + footer | `app/guard/public_try.py`, `main.py`, `landing.html` | each preset gives the expected verdict; nothing stored; limit enforced |
| 6 | Policy packs | `app/guard/policy_packs.py`, `router.py`, `index.html` | every pack parses and saves through `PUT /policy` |
| 7 | Evidence pack | `router.py`, `app/static/evidence.html` | admin only; tenant-scoped; no raw secrets |

**Rollout.** All Phase 1 defaults are safe. On Render the owner sets
`AGENTOPS_TRUSTED_PROXY_HOPS=1`. Nothing else needs a setting; the billing stub turning off is
intended (Stripe isn't connected).

**Checks before merge.** Full unit suite, security + e2e suite against Postgres,
`scripts/run_e2e_demo.py`, the TypeScript SDK tests, and a headless-browser check of the
landing page, login page and console with no page errors.
