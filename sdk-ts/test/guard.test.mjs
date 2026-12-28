import { test } from "node:test";
import assert from "node:assert/strict";
import { Guard, ActionBlocked, ApprovalTimeout, GuardUnavailable, actionName, describe, blockedMessage } from "../dist/index.js";
import { fakeAgentOps } from "./fake.mjs";

const make = (fake, extra = {}) => new Guard({ apiKey: "aops_test", agentId: "ops-bot", fetch: fake.fetch, pollIntervalMs: 5, propagateTrace: false, ...extra });

test("check sends the guard API body with the key in the header", async () => {
  const fake = fakeAgentOps();
  const d = await make(fake).check("k8s:restart", { resource: "svc://api", payload: { name: "api" }, risk: "normal" });
  assert.equal(d.status, "allow");
  const call = fake.calls[0];
  assert.equal(call.path, "/api/v1/guard/check");
  assert.equal(call.headers.Authorization, "Bearer aops_test");
  assert.deepEqual(call.body, { agent_id: "ops-bot", action: "k8s:restart", resource: "svc://api", payload: '{"name":"api"}', risk: "normal", estimated_tokens: 500, source: "sdk-ts", args: { name: "api" } });
});

test("object payloads are also sent as structured args for argument rules", async () => {
  const fake = fakeAgentOps();
  const g = make(fake);
  await g.check("payments:refund", { payload: { amount: 750, currency: "USD", big: 10n } });
  assert.deepEqual(fake.calls[0].body.args, { amount: 750, currency: "USD", big: "10" });
  await g.check("x:y", { payload: "plain text" });
  assert.equal("args" in fake.calls[1].body, false);
  await g.check("x:y", { payload: { blob: "x".repeat(9000) } });
  assert.equal("args" in fake.calls[2].body, false, "oversized args are left out, not sent");
});

test("authorize throws ActionBlocked on deny", async () => {
  const fake = fakeAgentOps();
  await assert.rejects(make(fake).authorize("deny:thing"), (err) => err instanceof ActionBlocked && err.decision.reason === "Policy says no.");
});

test("high risk waits for approval, then allows", async () => {
  const fake = fakeAgentOps({ approveAfterPolls: 2 });
  const d = await make(fake).authorize("payments:refund", { risk: "high" });
  assert.equal(d.status, "allow");
  assert.deepEqual(d.approvers, ["alice", "bob"]);
});

test("approval timeout", async () => {
  const fake = fakeAgentOps();
  await assert.rejects(make(fake).authorize("payments:refund", { risk: "high", approvalTimeoutMs: 30 }), ApprovalTimeout);
});

test("fails closed when AgentOps is down, unless failOpen", async () => {
  await assert.rejects(make(fakeAgentOps({ down: true })).authorize("x:y"), GuardUnavailable);
  const d = await make(fakeAgentOps({ down: true }), { failOpen: true }).authorize("x:y");
  assert.equal(d.status, "allow-unverified");
  // A bad key is never waved through, even with failOpen.
  await assert.rejects(make(fakeAgentOps({ status401: true }), { failOpen: true }).check("x:y"), (e) => e.statusCode === 401);
});

test("protect runs the function only when allowed and reports the outcome", async () => {
  const fake = fakeAgentOps();
  const g = make(fake);
  let ran = 0;
  async function restartService(name) { ran++; return `restarted ${name}`; }
  const restart = g.protect(restartService, { resource: (n) => `svc://${n}` });
  assert.equal(await restart("api"), "restarted api");
  assert.equal(fake.calls[0].body.action, "tool:restartservice");
  assert.equal(fake.calls[0].body.resource, "svc://api");
  await new Promise((r) => setTimeout(r, 10));
  const result = [...fake.decisions.values()][0].result;
  assert.equal(result.status, "succeeded");
  assert.equal(result.output, "restarted api");
  assert.ok(result.duration_ms >= 0);

  const del = g.protect(async function deleteAll() { ran++; }, {});
  await assert.rejects(del(), ActionBlocked);
  assert.equal(ran, 1);
});

test("errors are reported as failures and rethrown", async () => {
  const fake = fakeAgentOps();
  const boom = make(fake).protect(async function sync() { throw new Error("disk full"); });
  await assert.rejects(boom(), /disk full/);
  await new Promise((r) => setTimeout(r, 10));
  const result = [...fake.decisions.values()][0].result;
  assert.equal(result.status, "failed");
  assert.match(result.error, /disk full/);
});

test("withSource and withAgent do not change the original", async () => {
  const fake = fakeAgentOps();
  const g = make(fake);
  await g.withSource("vercel-ai").withAgent("alice").check("a:b");
  await g.check("a:b");
  assert.equal(fake.calls[0].body.source, "vercel-ai");
  assert.equal(fake.calls[0].body.agent_id, "alice");
  assert.equal(fake.calls[1].body.source, "sdk-ts");
  assert.equal(fake.calls[1].body.agent_id, "ops-bot");
});

test("recordBlock never throws", async () => {
  const ok = await make(fakeAgentOps()).recordBlock("mcp:x:y", { reason: "poisoned", blockedBy: "mcp-tool-poisoned" });
  assert.equal(ok.status, "deny");
  assert.equal(await make(fakeAgentOps({ down: true })).recordBlock("mcp:x:y", { reason: "r", blockedBy: "b" }), null);
});

test("fromEnv reads the environment", () => {
  process.env.AGENTOPS_URL = "http://agentops.internal:9000/";
  process.env.AGENTOPS_API_KEY = "aops_env";
  const g = Guard.fromEnv({ agentId: "env-bot" });
  assert.equal(g.baseUrl, "http://agentops.internal:9000");
  assert.equal(g.agentId, "env-bot");
  delete process.env.AGENTOPS_API_KEY;
  assert.throws(() => Guard.fromEnv(), /API key/);
});

test("helpers", () => {
  assert.equal(actionName("  Export report! "), "export_report");
  assert.equal(actionName("***"), "tool");
  assert.equal(describe("x".repeat(3000)).length, 2000);
  assert.equal(describe({ n: 10n }), '{"n":"10"}');
  const circular = {}; circular.self = circular;
  assert.equal(describe(circular), "[object Object]");
  assert.match(blockedMessage(new GuardUnavailable("down")), /unavailable/);
});

test("report sends LLM usage in the API's field names", async () => {
  const fake = fakeAgentOps();
  const g = make(fake);
  const d = await g.check("crm:lookup");
  await g.report(d, { ok: true, usage: { model: "claude-sonnet-5-6", inputTokens: 1200, outputTokens: 300, costUsd: 0.0081 } });
  const sent = fake.calls.find((c) => c.path.endsWith("/result")).body;
  assert.deepEqual(sent.usage, { model: "claude-sonnet-5-6", input_tokens: 1200, output_tokens: 300, cost_usd: 0.0081 });
});

test("checkGrounding posts question, answer and sources", async () => {
  const fake = fakeAgentOps();
  await make(fake).checkGrounding("Refund window?", "30 days.", ["Refunds within 30 days."], { threshold: 0.9 });
  const call = fake.calls.find((c) => c.path === "/api/v1/guard/grounding");
  assert.deepEqual(call.body, { question: "Refund window?", answer: "30 days.", contexts: ["Refunds within 30 days."], reference: "", threshold: 0.9, engine: "lexical" });
});
