import { test } from "node:test";
import assert from "node:assert/strict";
import { Guard, GuardError } from "../dist/index.js";

function fakeRuns() {
  const calls = [];
  let n = 0;
  const fetch = async (url, init) => {
    const path = new URL(url).pathname;
    const body = init.body ? JSON.parse(init.body) : undefined;
    calls.push({ path, method: init.method, body });
    let out = {};
    if (path === "/api/v1/guard/runs") out = { run_id: `run-${++n}`, parent_run_id: body.parent_run_id ?? null };
    else if (path === "/api/v1/guard/check") out = { decision_id: "d1", status: "allow", reason: "", action: body.action, run_id: body.run_id };
    else if (path.endsWith("/plan")) out = { plan_status: "pending" };
    else if (path.endsWith("/finish")) out = { status: body.status };
    else out = { run_id: path.split("/").pop(), steps: 1 };
    return new Response(JSON.stringify(out), { status: 200, headers: { "content-type": "application/json" } });
  };
  return { calls, fetch };
}

const make = (fake) => new Guard({ apiKey: "aops_test", agentId: "planner", fetch: fake.fetch, propagateTrace: false });

test("startRun binds checks to the run; delegate creates a child run for the sub-agent", async () => {
  const fake = fakeRuns();
  const base = make(fake);
  const run = await base.startRun({ goal: "Fix the outage", maxSteps: 20, allowedActions: ["k8s:*"], requirePlan: true });
  assert.equal(run.runId, "run-1");
  assert.equal(base.runId, null, "the original guard is unchanged");
  assert.deepEqual(fake.calls[0].body, {
    agent_id: "planner", goal: "Fix the outage",
    limits: { max_steps: 20, max_tokens: null, max_seconds: null, max_repeats: null },
    allowed_actions: ["k8s:*"], require_plan: true,
  });
  await run.check("k8s:restart");
  assert.equal(fake.calls[1].body.run_id, "run-1");

  const sub = await run.delegate("researcher", { allowedActions: ["k8s:logs"] });
  assert.equal(sub.agentId, "researcher");
  assert.equal(sub.runId, "run-2");
  assert.equal(fake.calls[2].body.parent_run_id, "run-1");

  await run.submitPlan([{ action: "k8s:restart", resource: "deploy://api" }]);
  assert.deepEqual(fake.calls[3].body.steps, [{ action: "k8s:restart", resource: "deploy://api", max_times: 1, note: "" }]);
  assert.equal((await run.finishRun("failed")).status, "failed");
});

test("run helpers need a run", async () => {
  const g = make(fakeRuns());
  await assert.rejects(g.delegate("x"), GuardError);
  await assert.rejects(g.submitPlan([{ action: "a:b" }]), GuardError);
});
