/**
 * Govern the tools of a JavaScript/TypeScript agent framework with one call.
 *
 *   import { governTools } from "agentops-client";
 *
 *   // Vercel AI SDK: tools is a record of tool({ ... })
 *   const result = await generateText({ model, tools: governTools(tools, guard, { risk: { refund: "high" } }) });
 *   // Mastra: createTool({ id, execute })        -> governTools([tool], guard) or governTool(tool, guard)
 *   // LangChain.js: tool(fn, {...}) / DynamicStructuredTool / StructuredTool subclasses
 *   // OpenAI Agents SDK: tool({ name, parameters, execute })
 *   // A plain async function: governTool(fn, guard, { name: "refund" })
 *
 * The framework is recognised by the tool's shape; nothing is imported from it. Each tool
 * call becomes the action "tool:<name>". A blocked call returns "Blocked by AgentOps: ..."
 * to the model (onBlock: "message", the default) so it can explain or choose another path,
 * or throws ActionBlocked (onBlock: "throw"). The original tool is left unchanged.
 */

import { ActionBlocked, Guard, GuardUnavailable, Risk, actionName, blockedMessage } from "./guard.js";

export type RiskSpec = Risk | Record<string, Risk>;

export interface GovernOptions {
  /** One risk for every tool, or per tool name ("*" for the rest). */
  risk?: RiskSpec;
  /** Prefix for action names. Default "tool:". */
  actionPrefix?: string;
  onBlock?: "message" | "throw";
  /** Override the tool name (plain functions, or tools without a name). */
  name?: string;
}

export type Framework = "openai-agents" | "langchain" | "vercel-ai" | "mastra" | "function";

function riskFor(name: string, risk: RiskSpec | undefined): Risk {
  if (!risk) return "normal";
  if (typeof risk === "string") return risk;
  return risk[name] ?? risk["*"] ?? "normal";
}

/** Which framework a tool comes from, judged by its shape. */
export function detectFramework(tool: unknown): Framework {
  if (typeof tool === "function") return "function";
  const t = tool as Record<string, unknown>;
  if (t && t.type === "function" && typeof t.invoke === "function" && typeof t.name === "string") return "openai-agents";
  if (t && typeof t._call === "function" && ("lc_namespace" in t || "lc_serializable" in t || typeof t.invoke === "function")) return "langchain";
  if (t && typeof t.execute === "function") return typeof t.id === "string" ? "mastra" : "vercel-ai";
  throw new TypeError("governTool: not a recognised tool (expected execute, invoke, _call or a function).");
}

function cloneOf<T extends object>(tool: T): T {
  return Object.assign(Object.create(Object.getPrototypeOf(tool)), tool);
}

function parseInput(input: unknown): unknown {
  if (typeof input !== "string") return input;
  try {
    return JSON.parse(input);
  } catch {
    return input;
  }
}

/** Wrap one tool. `name` is needed for Vercel AI SDK tools (their name is the record key). */
export function governTool<T>(tool: T, guard: Guard, options: GovernOptions = {}): T {
  const framework = detectFramework(tool);
  const t = tool as any;
  const name: string = options.name ?? t.name ?? t.id ?? (framework === "function" ? (tool as any).name : undefined) ?? "tool";
  const g = guard.withSource(framework === "function" ? "sdk-ts" : framework);
  const action = `${options.actionPrefix ?? "tool:"}${actionName(name)}`;
  const resource = `tool://${actionName(name)}`;
  const risk = riskFor(name, options.risk);
  const onBlock = options.onBlock ?? "message";

  async function governed<R>(payload: unknown, run: () => R | Promise<R>): Promise<R | string> {
    try {
      return await g.run(action, { resource, payload, risk }, run);
    } catch (err) {
      if ((err instanceof ActionBlocked || err instanceof GuardUnavailable) && onBlock === "message") {
        return blockedMessage(err);
      }
      throw err;
    }
  }

  switch (framework) {
    case "function": {
      const fn = tool as unknown as (...args: unknown[]) => unknown;
      const wrapped = (...args: unknown[]) => governed(args.length === 1 ? args[0] : args, () => fn(...args));
      Object.defineProperty(wrapped, "name", { value: fn.name || name });
      return wrapped as unknown as T;
    }
    case "openai-agents": {
      // FunctionTool.invoke(runContext, input: JSON string, details?) -> output
      const original = t.invoke;
      const clone = cloneOf(t);
      clone.invoke = (runContext: unknown, input: unknown, ...rest: unknown[]) =>
        governed(parseInput(input), () => original.call(t, runContext, input, ...rest));
      return clone;
    }
    case "langchain": {
      // StructuredTool._call(arg, runManager, parentConfig) is what invoke() ends up running.
      const original = t._call;
      const clone = cloneOf(t);
      clone._call = function (this: unknown, arg: unknown, ...rest: unknown[]) {
        return governed(arg, () => original.call(this, arg, ...rest));
      };
      return clone;
    }
    default: {
      // Vercel AI SDK tool({ execute(args, options) }) and Mastra createTool({ execute(...) })
      const original = t.execute;
      const clone = cloneOf(t);
      clone.execute = function (this: unknown, input: unknown, ...rest: unknown[]) {
        return governed(input, () => original.call(this, input, ...rest));
      };
      return clone;
    }
  }
}

/**
 * Wrap a list of tools, or a record of tools keyed by name (Vercel AI SDK, Mastra agents).
 * Returns the same shape.
 */
export function governTools<T>(tools: T[], guard: Guard, options?: GovernOptions): T[];
export function governTools<T extends Record<string, unknown>>(tools: T, guard: Guard, options?: GovernOptions): T;
export function governTools(tools: unknown, guard: Guard, options: GovernOptions = {}): unknown {
  if (Array.isArray(tools)) return tools.map((tool) => governTool(tool, guard, options));
  const out: Record<string, unknown> = {};
  for (const [key, tool] of Object.entries(tools as Record<string, unknown>)) {
    const t = tool as any;
    out[key] = governTool(tool, guard, { ...options, name: options.name ?? t?.name ?? t?.id ?? key });
  }
  return out;
}
