/**
 * AgentOps Guard for TypeScript and JavaScript: ask AgentOps before an agent acts.
 *
 *   import { Guard } from "agentops-client";
 *   const guard = Guard.fromEnv({ agentId: "ops-bot" });   // AGENTOPS_URL, AGENTOPS_API_KEY
 *
 *   const restart = guard.protect(restartService, { action: "k8s:restart", risk: "high" });
 *   await restart("payments-api");   // runs only if AgentOps allows it; "high" waits for 2 reviewers
 *
 * A blocked call throws ActionBlocked. If AgentOps cannot be reached the call is blocked
 * too (fail closed), unless the guard is created with failOpen: true.
 * Works in Node 18+, Bun, Deno and edge runtimes (it only needs fetch).
 */

export type Risk = "low" | "normal" | "high";

export const ALLOW = "allow";
export const DENY = "deny";
export const PENDING = "pending";
export const EXPIRED = "expired";
export const UNVERIFIED = "allow-unverified"; // failOpen and AgentOps unreachable

export const MAX_PAYLOAD = 2000;

export interface GuardDecision {
  decisionId: string | null;
  status: string;
  reason: string;
  action: string;
  approvalId: string | null;
  approvers: string[];
  traceId: string | null;
  raw: Record<string, unknown>;
}

export function isAllowed(d: GuardDecision): boolean {
  return d.status === ALLOW || d.status === UNVERIFIED;
}

export function decisionFromBody(body: Record<string, unknown>): GuardDecision {
  return {
    decisionId: (body.decision_id as string) ?? null,
    status: String(body.status ?? DENY),
    reason: String(body.reason ?? ""),
    action: String(body.action ?? ""),
    approvalId: (body.approval_id as string) ?? null,
    approvers: Array.isArray(body.approvers) ? body.approvers.map(String) : [],
    traceId: (body.trace_id as string) ?? null,
    raw: { ...body },
  };
}

export class GuardError extends Error {
  constructor(message: string) {
    super(message);
    this.name = new.target.name;
  }
}

/** AgentOps could not be reached or answered with an error. */
export class GuardUnavailable extends GuardError {
  constructor(message: string, readonly statusCode?: number, readonly body?: unknown) {
    super(message);
  }
}

/** AgentOps denied the action, a reviewer rejected it, or the approval expired. */
export class ActionBlocked extends GuardError {
  constructor(readonly decision: GuardDecision) {
    const label = decision.status === DENY ? "blocked" : decision.status === EXPIRED ? "not approved in time" : decision.status;
    super(`AgentOps ${label}: ${decision.action}${decision.reason ? ` - ${decision.reason}` : ""}`);
  }
}

/** Stopped waiting for reviewers. The request stays in the inbox until it expires. */
export class ApprovalTimeout extends ActionBlocked {}

export interface GuardOptions {
  apiKey: string;
  agentId: string;
  baseUrl?: string;
  source?: string;
  targetRegion?: string;
  /** How long authorize() waits for reviewers. Default 300 000 ms. */
  approvalTimeoutMs?: number;
  /** How often a pending decision is polled. Default 2000 ms. */
  pollIntervalMs?: number;
  /** Let calls through (status "allow-unverified") when AgentOps is unreachable. Default false. */
  failOpen?: boolean;
  /** Per-request timeout. Default 15 000 ms. */
  requestTimeoutMs?: number;
  /** Send the active OpenTelemetry trace (W3C traceparent) when @opentelemetry/api is installed. Default true. */
  propagateTrace?: boolean;
  /** Custom fetch (tests, proxies). Defaults to the global fetch. */
  fetch?: typeof fetch;
}

export interface CheckOptions {
  resource?: string;
  payload?: unknown;
  risk?: Risk;
  estimatedTokens?: number;
  targetRegion?: string;
  /** Records (customers, rows, files) the action reads, exports or sends; counts toward the daily data limit. */
  records?: number;
}

export interface AuthorizeOptions extends CheckOptions {
  approvalTimeoutMs?: number;
}

export interface RunOptions extends AuthorizeOptions {
  /** Fetch an action grant for this service once allowed; the callback receives it. */
  grantAudience?: string;
  grantTtlSeconds?: number;
}

export interface RunContext {
  decision: GuardDecision;
  /** The action grant, when grantAudience was set. Send it to the service named there. */
  grant?: string;
}

/** LLM usage behind an action. Shows on the agent report card and in Langfuse / Phoenix traces. */
export interface LlmUsage {
  model?: string;
  inputTokens?: number;
  outputTokens?: number;
  costUsd?: number;
}

export interface GroundingOptions {
  reference?: string;
  threshold?: number;
  engine?: "lexical" | "llm";
}

export interface GroundingResult {
  verdict: "grounded" | "ungrounded";
  reason: string;
  engine: string;
  metrics: { faithfulness: number; answer_relevancy: number; context_precision: number | null; context_recall: number | null };
  claims: number;
  unsupported: { claim: string; why: string }[];
  threshold: number;
}

export interface ReportOptions {
  ok: boolean;
  output?: unknown;
  error?: unknown;
  durationMs?: number;
  usage?: LlmUsage;
}

export interface BlockOptions {
  resource?: string;
  payload?: unknown;
  reason: string;
  blockedBy: string;
  findings?: string[];
}

export interface ProtectOptions<A extends unknown[]> {
  /** Defaults to "tool:<function name>". */
  action?: string;
  /** A string, or a function of the call's arguments. */
  resource?: string | ((...args: A) => string);
  /** What to send instead of the arguments (e.g. leave out large blobs). */
  payload?: (...args: A) => unknown;
  risk?: Risk;
}

export const MAX_ARGS_JSON = 8000;

/**
 * A plain-object payload as JSON for the server's argument rules, or undefined.
 * Too large (or not JSON-able): undefined, and the server treats the fields as missing,
 * so rules with on_missing "match" still apply.
 */
export function structuredArgs(value: unknown): Record<string, unknown> | undefined {
  if (value === null || typeof value !== "object" || Array.isArray(value)) return undefined;
  let text: string | undefined;
  try {
    text = JSON.stringify(value, (_k, v) => (typeof v === "bigint" ? v.toString() : v));
  } catch {
    return undefined;
  }
  if (!text || text.length > MAX_ARGS_JSON) return undefined;
  const parsed: unknown = JSON.parse(text);
  return parsed && typeof parsed === "object" && !Array.isArray(parsed) ? (parsed as Record<string, unknown>) : undefined;
}

export function describe(value: unknown): string {
  if (typeof value === "string") return value.length <= MAX_PAYLOAD ? value : value.slice(0, MAX_PAYLOAD - 14) + "...[truncated]";
  let text: string;
  try {
    text = JSON.stringify(value, (_k, v) => (typeof v === "bigint" ? v.toString() : v)) ?? String(value);
  } catch {
    text = String(value);
  }
  return text.length <= MAX_PAYLOAD ? text : text.slice(0, MAX_PAYLOAD - 14) + "...[truncated]";
}

let otelApi: Promise<any> | null = null;

/** The active OpenTelemetry span as a W3C traceparent header; never baggage. */
async function traceHeaders(): Promise<Record<string, string>> {
  const name = "@opentelemetry/api"; // a variable, so bundlers and tsc don't require it
  otelApi ??= import(name).catch(() => null);
  const api = await otelApi;
  if (!api?.trace) return {};
  try {
    const sc = api.trace.getSpan(api.context.active())?.spanContext();
    if (!sc || !api.isSpanContextValid(sc)) return {};
    return { traceparent: `00-${sc.traceId}-${sc.spanId}-${(sc.traceFlags & 0xff).toString(16).padStart(2, "0")}` };
  } catch {
    return {};
  }
}

const sleep = (ms: number) => new Promise((resolve) => setTimeout(resolve, ms));

export interface RunStartOptions {
  goal?: string;
  runId?: string;
  maxSteps?: number;
  maxTokens?: number;
  maxSeconds?: number;
  maxRepeats?: number;
  /** Action patterns: "crm:lookup", "crm:" or "crm:*", "*". A sub-agent may only narrow these. */
  allowedActions?: string[];
  requirePlan?: boolean;
}

export interface PlanStep {
  action: string;
  resource?: string;
  maxTimes?: number;
  note?: string;
}

function runBody(o: RunStartOptions): Record<string, unknown> {
  const body: Record<string, unknown> = {
    goal: (o.goal ?? "").slice(0, 500),
    limits: { max_steps: o.maxSteps ?? null, max_tokens: o.maxTokens ?? null, max_seconds: o.maxSeconds ?? null, max_repeats: o.maxRepeats ?? null },
    allowed_actions: o.allowedActions ?? [],
    require_plan: o.requirePlan ?? false,
  };
  if (o.runId) body.run_id = o.runId;
  return body;
}

export class Guard {
  readonly baseUrl: string;
  agentId: string;
  source: string;
  targetRegion?: string;
  approvalTimeoutMs: number;
  pollIntervalMs: number;
  failOpen: boolean;
  requestTimeoutMs: number;
  propagateTrace: boolean;
  /** Set by startRun()/delegate(): every check then counts against that agent run. */
  runId: string | null = null;
  readonly #apiKey: string;
  readonly #fetch: typeof fetch;

  constructor(options: GuardOptions) {
    if (!options.apiKey) throw new Error("An AgentOps API key is required (create one with scripts/create_api_key.py).");
    if (!options.agentId) throw new Error("agentId is required.");
    this.baseUrl = (options.baseUrl ?? "http://127.0.0.1:8010").replace(/\/+$/, "");
    this.#apiKey = options.apiKey;
    this.agentId = options.agentId;
    this.source = options.source ?? "sdk-ts";
    this.targetRegion = options.targetRegion;
    this.approvalTimeoutMs = options.approvalTimeoutMs ?? 300_000;
    this.pollIntervalMs = options.pollIntervalMs ?? 2_000;
    this.failOpen = options.failOpen ?? false;
    this.requestTimeoutMs = options.requestTimeoutMs ?? 15_000;
    this.propagateTrace = options.propagateTrace ?? true;
    const f = options.fetch ?? globalThis.fetch;
    if (typeof f !== "function") throw new Error("No fetch available: pass options.fetch.");
    this.#fetch = f;
  }

  /** From AGENTOPS_URL, AGENTOPS_API_KEY and AGENTOPS_AGENT_ID (process.env). */
  static fromEnv(overrides: Partial<GuardOptions> = {}): Guard {
    const env: Record<string, string | undefined> = (globalThis as any).process?.env ?? {};
    return new Guard({
      baseUrl: env.AGENTOPS_URL,
      apiKey: env.AGENTOPS_API_KEY ?? "",
      agentId: env.AGENTOPS_AGENT_ID ?? "agent",
      ...overrides,
    } as GuardOptions);
  }

  #clone(changes: Partial<Pick<Guard, "source" | "agentId" | "runId">>): Guard {
    const g = new Guard({
      baseUrl: this.baseUrl,
      apiKey: this.#apiKey,
      agentId: this.agentId,
      source: this.source,
      targetRegion: this.targetRegion,
      approvalTimeoutMs: this.approvalTimeoutMs,
      pollIntervalMs: this.pollIntervalMs,
      failOpen: this.failOpen,
      requestTimeoutMs: this.requestTimeoutMs,
      propagateTrace: this.propagateTrace,
      fetch: this.#fetch,
    });
    g.runId = this.runId;
    Object.assign(g, changes);
    return g;
  }

  /** Same guard, labelled with another source (e.g. "vercel-ai") in the dashboard. */
  withSource(source: string): Guard {
    return this.#clone({ source });
  }

  /** Same guard, acting for another agent or signed-in user. */
  withAgent(agentId: string): Guard {
    return this.#clone({ agentId });
  }

  // ------------------------------------------------------------------ HTTP
  async #call(method: string, path: string, body?: unknown): Promise<Record<string, unknown>> {
    const headers: Record<string, string> = {
      Authorization: `Bearer ${this.#apiKey}`,
      "Content-Type": "application/json",
      ...(this.propagateTrace ? await traceHeaders() : {}),
    };
    let resp: Response;
    try {
      resp = await this.#fetch(this.baseUrl + path, {
        method,
        headers,
        body: body === undefined ? undefined : JSON.stringify(body),
        signal: AbortSignal.timeout(this.requestTimeoutMs),
      });
    } catch (err) {
      throw new GuardUnavailable(`AgentOps is unreachable: ${(err as Error)?.message ?? err}`);
    }
    let parsed: unknown = null;
    try {
      parsed = await resp.json();
    } catch {
      parsed = null;
    }
    if (!resp.ok) {
      const detail = parsed && typeof parsed === "object" ? (parsed as any).detail : parsed;
      throw new GuardUnavailable(`AgentOps answered HTTP ${resp.status}: ${typeof detail === "string" ? detail : JSON.stringify(detail)}`, resp.status, parsed);
    }
    if (!parsed || typeof parsed !== "object" || Array.isArray(parsed)) {
      throw new GuardUnavailable("AgentOps sent an unexpected response.", resp.status, parsed);
    }
    return parsed as Record<string, unknown>;
  }

  // ------------------------------------------------------------------ core API
  /** Ask once. Returns allow, deny or pending; does not wait. */
  async check(action: string, options: CheckOptions = {}): Promise<GuardDecision> {
    const body: Record<string, unknown> = {
      agent_id: this.agentId,
      action,
      resource: (options.resource ?? "").slice(0, 200),
      payload: describe(options.payload ?? ""),
      risk: options.risk ?? "normal",
      estimated_tokens: options.estimatedTokens ?? 500,
      source: this.source,
    };
    if (this.runId) body.run_id = this.runId;
    if (options.records !== undefined) body.records = options.records;
    const args = structuredArgs(options.payload);
    if (args) body.args = args;
    const region = options.targetRegion ?? this.targetRegion;
    if (region) body.target_region = region;
    try {
      return decisionFromBody(await this.#call("POST", "/api/v1/guard/check", body));
    } catch (err) {
      if (err instanceof GuardUnavailable && this.failOpen && ![400, 401, 403, 404, 422].includes(err.statusCode ?? 0)) {
        return { decisionId: null, status: UNVERIFIED, reason: err.message, action, approvalId: null, approvers: [], traceId: null, raw: {} };
      }
      throw err;
    }
  }

  // ------------------------------------------------------------------ agent runs
  /** Start an agent run; the returned guard's checks count against its limits, scope and plan. */
  async startRun(options: RunStartOptions = {}): Promise<Guard> {
    const created = await this.#call("POST", "/api/v1/guard/runs", { agent_id: this.agentId, ...runBody(options) });
    return this.#clone({ runId: String(created.run_id) });
  }

  /** Hand a task to a sub-agent: a child run that can only narrow this run's scope and budget. */
  async delegate(agentId: string, options: RunStartOptions = {}): Promise<Guard> {
    if (!this.runId) throw new GuardError("delegate() needs a guard from startRun().");
    const created = await this.#call("POST", "/api/v1/guard/runs", {
      agent_id: agentId,
      parent_run_id: this.runId,
      ...runBody(options),
    });
    return this.#clone({ agentId, runId: String(created.run_id) });
  }

  /** Reviewers approve the plan once; steps inside it skip per-action approval. */
  async submitPlan(steps: PlanStep[]): Promise<Record<string, unknown>> {
    if (!this.runId) throw new GuardError("submitPlan() needs a guard from startRun().");
    return this.#call("POST", `/api/v1/guard/runs/${encodeURIComponent(this.runId)}/plan`, {
      agent_id: this.agentId,
      steps: steps.map((s) => ({ action: s.action, resource: s.resource ?? "*", max_times: s.maxTimes ?? 1, note: s.note ?? "" })),
    });
  }

  async runState(): Promise<Record<string, unknown>> {
    if (!this.runId) throw new GuardError("runState() needs a guard from startRun().");
    return this.#call("GET", `/api/v1/guard/runs/${encodeURIComponent(this.runId)}`);
  }

  async finishRun(status: "completed" | "failed" = "completed"): Promise<Record<string, unknown>> {
    if (!this.runId) throw new GuardError("finishRun() needs a guard from startRun().");
    return this.#call("POST", `/api/v1/guard/runs/${encodeURIComponent(this.runId)}/finish`, { agent_id: this.agentId, status });
  }

  async get(decisionId: string): Promise<GuardDecision> {
    return decisionFromBody(await this.#call("GET", `/api/v1/guard/decisions/${encodeURIComponent(decisionId)}`));
  }

  /** Poll a pending decision until reviewers decide or the timeout passes. */
  async waitForApproval(decision: GuardDecision, timeoutMs?: number): Promise<GuardDecision> {
    const limit = timeoutMs ?? this.approvalTimeoutMs;
    const deadline = Date.now() + limit;
    while (decision.status === PENDING && decision.decisionId) {
      const remaining = deadline - Date.now();
      if (remaining <= 0) {
        throw new ApprovalTimeout({
          ...decision,
          reason: `Still waiting for approval ${decision.approvalId} after ${Math.round(limit / 1000)}s.`,
        });
      }
      await sleep(Math.min(this.pollIntervalMs, Math.max(remaining, 10)));
      decision = await this.get(decision.decisionId);
    }
    return decision;
  }

  /** Check, wait for approval if needed, and throw ActionBlocked unless allowed. */
  async authorize(action: string, options: AuthorizeOptions = {}): Promise<GuardDecision> {
    let decision = await this.check(action, options);
    if (decision.status === PENDING) decision = await this.waitForApproval(decision, options.approvalTimeoutMs);
    if (!isAllowed(decision)) throw new ActionBlocked(decision);
    return decision;
  }

  /** Tell AgentOps how an allowed action went. Never throws: the action already ran. */
  async report(decision: GuardDecision, options: ReportOptions): Promise<void> {
    if (!decision.decisionId || decision.status !== ALLOW) return;
    const text = (v: unknown) => (v === undefined ? "" : typeof v === "string" ? v : describe(v)).slice(0, 20_000);
    const body: Record<string, unknown> = {
      status: options.ok ? "succeeded" : "failed",
      output: text(options.output),
      error: text(options.error),
    };
    if (options.durationMs !== undefined) body.duration_ms = Math.max(0, Math.round(options.durationMs * 1000) / 1000);
    if (options.usage) {
      const u = options.usage;
      const usage: Record<string, unknown> = {};
      if (u.model) usage.model = u.model;
      if (u.inputTokens !== undefined) usage.input_tokens = u.inputTokens;
      if (u.outputTokens !== undefined) usage.output_tokens = u.outputTokens;
      if (u.costUsd !== undefined) usage.cost_usd = u.costUsd;
      body.usage = usage;
    }
    try {
      await this.#call("POST", `/api/v1/guard/decisions/${encodeURIComponent(decision.decisionId)}/result`, body);
    } catch {
      /* reporting is best effort */
    }
  }

  /**
   * Is `answer` backed by `contexts`? Resolves to verdict ("grounded" | "ungrounded"), reason,
   * metrics (faithfulness, answer_relevancy, context_precision, context_recall) and unsupported claims.
   */
  async checkGrounding(question: string, answer: string, contexts: string[], options: GroundingOptions = {}): Promise<GroundingResult> {
    return (await this.#call("POST", "/api/v1/guard/grounding", {
      question,
      answer,
      contexts,
      reference: options.reference ?? "",
      threshold: options.threshold ?? 0.8,
      engine: options.engine ?? "lexical",
    })) as unknown as GroundingResult;
  }

  /** Put something this client refused on its own into the audit trail. Never throws. */
  async recordBlock(action: string, options: BlockOptions): Promise<GuardDecision | null> {
    try {
      return decisionFromBody(
        await this.#call("POST", "/api/v1/guard/blocked", {
          agent_id: this.agentId,
          action,
          resource: (options.resource ?? "").slice(0, 200),
          payload: describe(options.payload ?? ""),
          reason: options.reason.slice(0, 500),
          blocked_by: options.blockedBy,
          findings: (options.findings ?? []).slice(0, 20).map((f) => String(f).slice(0, 80)),
          source: this.source,
        }),
      );
    } catch {
      return null;
    }
  }

  /**
   * A short-lived signed grant for an allowed decision, for the service named `audience`.
   * That service verifies and redeems it (GrantVerifier), so it works once.
   * Throws GuardUnavailable if AgentOps refuses or cannot be reached.
   */
  async grant(decision: GuardDecision | string, audience: string, options: { ttlSeconds?: number } = {}): Promise<string> {
    const id = typeof decision === "string" ? decision : decision.decisionId;
    if (!id) throw new GuardUnavailable("This decision has no id (AgentOps was unreachable), so it has no grant.");
    const body = await this.#call("POST", `/api/v1/guard/decisions/${encodeURIComponent(id)}/grant`, {
      audience,
      ttl_seconds: options.ttlSeconds ?? 60,
    });
    if (typeof body.grant !== "string" || !body.grant) throw new GuardUnavailable("AgentOps sent no grant.");
    return body.grant;
  }

  // ------------------------------------------------------------------ ways to wrap code
  /** Authorize, run fn, report the outcome. Throws ActionBlocked when not allowed. */
  async run<T>(action: string, options: RunOptions, fn: (ctx: RunContext) => T | Promise<T>): Promise<T> {
    const decision = await this.authorize(action, options);
    const grant = options.grantAudience
      ? await this.grant(decision, options.grantAudience, { ttlSeconds: options.grantTtlSeconds })
      : undefined;
    const started = performance.now();
    try {
      const result = await fn({ decision, grant });
      void this.report(decision, { ok: true, output: result, durationMs: performance.now() - started });
      return result;
    } catch (err) {
      void this.report(decision, { ok: false, error: `${(err as Error)?.name ?? "Error"}: ${(err as Error)?.message ?? err}`, durationMs: performance.now() - started });
      throw err;
    }
  }

  /** Wrap a function so every call is authorized first and reported after. */
  protect<A extends unknown[], R>(fn: (...args: A) => R | Promise<R>, options: ProtectOptions<A> = {}): (...args: A) => Promise<Awaited<R>> {
    const name = fn.name || "anonymous";
    const action = options.action ?? `tool:${actionName(name)}`;
    return async (...args: A): Promise<Awaited<R>> => {
      const resource =
        typeof options.resource === "function" ? options.resource(...args) : options.resource ?? `fn://${name}`;
      const payload = options.payload ? options.payload(...args) : args.length === 1 ? args[0] : args;
      return this.run<Awaited<R>>(action, { resource, payload, risk: options.risk }, () => fn(...args) as unknown as Promise<Awaited<R>>);
    };
  }
}

/** A tool name as a valid AgentOps action segment ("Export report" -> "export_report"). */
export function actionName(name: string): string {
  const slug = name.trim().replace(/[^A-Za-z0-9_.\-]+/g, "_").replace(/^_+|_+$/g, "").toLowerCase();
  return slug.slice(0, 100) || "tool";
}

/** The text a governed tool returns to the model when AgentOps blocks it. */
export function blockedMessage(err: unknown): string {
  if (err instanceof ActionBlocked) {
    const d = err.decision;
    const extra = d.approvalId && d.status !== DENY ? ` (approval ${d.approvalId})` : "";
    return `Blocked by AgentOps: ${d.reason || d.status}${extra}. Do not retry this action unchanged.`;
  }
  return `Blocked by AgentOps: governance service unavailable (${(err as Error)?.message ?? err}). The action was not run.`;
}
