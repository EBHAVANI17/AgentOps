# agentops-client (TypeScript / JavaScript)

Put AgentOps in front of what your AI agents do. Before an agent takes an action, AgentOps checks it against your policy. It removes secrets from what it logs, asks two people to approve risky actions, and records the outcome in an audit trail.

This package works in Node 18+, Bun, Deno and edge runtimes. It has no runtime dependencies; it only needs `fetch`.

> The package name `agentops-client` is a placeholder. Rename it, with your npm scope, before you publish.

## Install

```bash
npm install agentops-client          # once published; until then: npm pack in sdk-ts/, then npm install ./agentops-client-0.1.0.tgz
export AGENTOPS_URL=http://127.0.0.1:8010
export AGENTOPS_API_KEY=aops_...     # from scripts/create_api_key.py on the server
```

## Plug-ins: govern a framework's tools in one line

```ts
import { Guard, governTools } from "agentops-client";
const guard = Guard.fromEnv({ agentId: "support-bot" });

// Vercel AI SDK: a record of tool({...})
const result = await generateText({ model, tools: governTools(tools, guard, { risk: { refund: "high" } }), prompt });

// LangChain.js: tool(...), DynamicStructuredTool or StructuredTool subclasses
const agent = createAgent({ model, tools: governTools([searchDocs, deleteBranch], guard) });

// OpenAI Agents SDK: tool({ name, parameters, execute })
const agent = new Agent({ name: "ops", tools: governTools([refund, deleteUser], guard) });

// Mastra: createTool({ id, execute })
const agent = new Agent({ name: "billing", model, tools: governTools({ sendInvoice }, guard) });
```

`governTools` takes a list or a record and gives back the same shape; the originals are left unchanged. Each tool call becomes the action `tool:<name>`, and the framework appears as the source in the dashboard. The framework is recognised from the tool's shape, so this package imports none of them.

When AgentOps blocks a call, the tool returns `Blocked by AgentOps: <reason>` to the model so it can explain or choose another path. Pass `{ onBlock: "throw" }` to throw `ActionBlocked` instead. `risk: "high"` (for all tools, or per name with `"*"` for the rest) makes the call wait for two reviewers.

Checked against ai 7.1, @langchain/core 1.5, @openai/agents 0.23 and @mastra/core 1.89.

## The SDK

```ts
import { Guard, ActionBlocked } from "agentops-client";

const guard = Guard.fromEnv({ agentId: "ops-bot" });

// Wrap a function: authorized before every call, outcome reported after.
const restart = guard.protect(restartService, { action: "k8s:restart", resource: (name) => `svc://${name}`, risk: "high" });
await restart("payments-api");

// Or wrap a block of code.
await guard.run("db:migrate", { resource: "postgres://ledger" }, () => migrate());

// Or ask yourself.
const decision = await guard.check("payments:refund", { payload: { amount: 240 }, risk: "high" });
// decision.status: "allow" | "deny" | "pending"
```

| Method | What it does |
|---|---|
| `check(action, opts)` | Ask once. Returns allow, deny or pending without waiting. |
| `authorize(action, opts)` | Check, wait for reviewers if needed, and throw `ActionBlocked` unless allowed. |
| `waitForApproval(decision)` | Poll a pending decision. Throws `ApprovalTimeout` after `approvalTimeoutMs` (default 5 minutes). |
| `report(decision, { ok, output, error, durationMs })` | Record what happened. Never throws. |
| `run(action, opts, fn)` / `protect(fn, opts)` | Authorize, run, report. |
| `recordBlock(action, { reason, blockedBy })` | Record something your code refused on its own. |
| `withSource(s)` / `withAgent(id)` | A copy with another dashboard label or agent identity. |
| `grant(decision, audience)` | A signed, single-use action grant for an allowed decision. Or `run(action, { grantAudience }, ({ grant }) => ...)`. |
| `new GrantVerifier({ baseUrl, audience }).verify(grant, { action, args })` | In the service that does the work: check and redeem a grant (Node 20+, Deno, Bun, browsers). `verifyGrant` checks offline with keys you pass. |

It fails closed: if AgentOps can't be reached, calls are blocked with `GuardUnavailable`. Pass `failOpen: true` to let them through, marked `allow-unverified`; a bad API key is never waved through.

If your agent uses OpenTelemetry (`@opentelemetry/api` installed and a span active), the current trace is sent along as a W3C `traceparent`, so the AgentOps check appears inside your agent's trace in Datadog, Grafana or Honeycomb. Turn this off with `propagateTrace: false`.

## Develop

```bash
npm install
npm test        # builds with tsc, then runs node:test
```
