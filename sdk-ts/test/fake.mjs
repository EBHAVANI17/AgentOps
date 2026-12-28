// A stand-in AgentOps server reached through a fetch function, mirroring the real guard API.
export function fakeAgentOps({ approveAfterPolls = Infinity, down = false, status401 = false } = {}) {
  const calls = [];
  const decisions = new Map();
  let n = 0;
  async function fetch(url, init = {}) {
    const path = new URL(url).pathname;
    const body = init.body ? JSON.parse(init.body) : undefined;
    calls.push({ method: init.method, path, body, headers: init.headers });
    if (down) throw new TypeError("fetch failed");
    if (status401) return new Response(JSON.stringify({ detail: "Invalid API key." }), { status: 401 });
    const json = (obj, status = 200) => new Response(JSON.stringify(obj), { status, headers: { "content-type": "application/json" } });
    if (path === "/api/v1/guard/check") {
      const id = `run-${++n}`;
      let status = "allow", reason = "Allowed by policy.";
      if (body.action.startsWith("deny:") || body.action.includes("delete")) { status = "deny"; reason = "Policy says no."; }
      else if (body.risk === "high") { status = "pending"; reason = "Waiting for 2 reviewers."; }
      const d = { decision_id: id, status, reason, action: body.action, approval_id: status === "pending" ? `appr-${n}` : null, approvers: [], trace_id: "t", polls: 0 };
      decisions.set(id, d);
      return json(d);
    }
    const m = path.match(/^\/api\/v1\/guard\/decisions\/([^/]+)(\/result)?$/);
    if (m && init.method === "GET") {
      const d = decisions.get(m[1]);
      if (!d) return json({ detail: "Decision not found." }, 404);
      d.polls++;
      if (d.status === "pending" && d.polls >= approveAfterPolls) { d.status = "allow"; d.approvers = ["alice", "bob"]; d.reason = "Approved by alice, bob."; }
      return json(d);
    }
    if (m && m[2]) {
      const d = decisions.get(m[1]);
      if (d.status !== "allow") return json({ detail: "Only allowed actions can report a result." }, 409);
      d.result = body;
      return json(d);
    }
    if (path === "/api/v1/guard/grounding") return json({ verdict: "grounded", reason: "ok", engine: "lexical", metrics: {}, claims: 1, unsupported: [], threshold: body.threshold });
    if (path === "/api/v1/guard/blocked") return json({ decision_id: "blk-1", status: "deny", reason: body.reason, action: body.action });
    return json({ detail: "Not found" }, 404);
  }
  return { fetch, calls, decisions };
}
