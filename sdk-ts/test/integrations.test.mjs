import { test } from "node:test";
import assert from "node:assert/strict";
import { Guard, governTool, governTools, detectFramework, ActionBlocked } from "../dist/index.js";
import { fakeAgentOps } from "./fake.mjs";

const make = (fake) => new Guard({ apiKey: "aops_test", agentId: "bot", fetch: fake.fetch, pollIntervalMs: 5, propagateTrace: false });

// Stand-ins with the same shapes as the real libraries (checked against them separately).
const vercelTool = (execute) => ({ description: "d", inputSchema: {}, execute });
class StructuredTool { lc_namespace = ["langchain", "tools"]; constructor(name, fn) { this.name = name; this.fn = fn; }
  async invoke(input) { return this._call(input); } async _call(arg) { return this.fn(arg); } }
const openaiTool = (name, fn) => ({ type: "function", name, description: "", parameters: {}, strict: true,
  invoke: async (_ctx, input) => fn(JSON.parse(input)) });
class MastraTool { constructor(id, execute) { this.id = id; this.description = ""; this.execute = execute; } }

test("detects each framework by shape", () => {
  assert.equal(detectFramework(vercelTool(async () => 1)), "vercel-ai");
  assert.equal(detectFramework(new StructuredTool("x", () => 1)), "langchain");
  assert.equal(detectFramework(openaiTool("x", () => 1)), "openai-agents");
  assert.equal(detectFramework(new MastraTool("x", async () => 1)), "mastra");
  assert.equal(detectFramework(async () => 1), "function");
  assert.throws(() => detectFramework({}), TypeError);
});

test("Vercel AI SDK record: names come from the keys, blocked calls return a message", async () => {
  const fake = fakeAgentOps();
  let deleted = false;
  const tools = { lookupOrder: vercelTool(async ({ id }) => `order ${id}`), deleteRepo: vercelTool(async () => { deleted = true; }) };
  const governed = governTools(tools, make(fake));
  assert.equal(await governed.lookupOrder.execute({ id: 7 }, { toolCallId: "c1" }), "order 7");
  assert.match(await governed.deleteRepo.execute({}, {}), /^Blocked by AgentOps: Policy says no/);
  assert.equal(deleted, false);
  assert.deepEqual(fake.calls.filter((c) => c.path.endsWith("/check")).map((c) => [c.body.action, c.body.source]),
    [["tool:lookuporder", "vercel-ai"], ["tool:deleterepo", "vercel-ai"]]);
  assert.equal(tools.lookupOrder.execute.length, 1, "original untouched");
});

test("LangChain.js: governed copy keeps the class and calls through invoke", async () => {
  const fake = fakeAgentOps();
  const t = new StructuredTool("Delete Branch", async () => "gone");
  const g = governTool(t, make(fake));
  assert.ok(g instanceof StructuredTool);
  assert.match(await g.invoke({ branch: "main" }), /Blocked by AgentOps/);
  assert.equal(await t.invoke({}), "gone");
  assert.equal(fake.calls[0].body.action, "tool:delete_branch");
  assert.equal(fake.calls[0].body.source, "langchain");
});

test("OpenAI Agents SDK: input JSON is sent as the payload", async () => {
  const fake = fakeAgentOps();
  const g = governTool(openaiTool("refund", ({ amount }) => `refunded ${amount}`), make(fake), { risk: { refund: "low" } });
  assert.equal(await g.invoke({}, '{"amount":40}'), "refunded 40");
  assert.equal(fake.calls[0].body.payload, '{"amount":40}');
  assert.equal(fake.calls[0].body.risk, "low");
});

test("Mastra tool and plain functions; onBlock throw", async () => {
  const fake = fakeAgentOps({ approveAfterPolls: 1 });
  const m = governTool(new MastraTool("send-invoice", async (input) => `sent ${input.context.to}`), make(fake), { risk: "high" });
  assert.ok(m instanceof MastraTool);
  assert.equal(await m.execute({ context: { to: "acme" } }), "sent acme");
  const fn = governTool(async function deleteUser(id) { return id; }, make(fake), { onBlock: "throw" });
  await assert.rejects(fn(5), ActionBlocked);
  assert.equal(fn.name, "deleteUser");
});

test("tool errors propagate and are reported as failures", async () => {
  const fake = fakeAgentOps();
  const g = governTool(vercelTool(async () => { throw new Error("upstream 500"); }), make(fake), { name: "fetchPage" });
  await assert.rejects(g.execute({}), /upstream 500/);
  await new Promise((r) => setTimeout(r, 10));
  assert.equal([...fake.decisions.values()][0].result.status, "failed");
});
