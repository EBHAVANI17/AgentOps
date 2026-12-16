/**
 * A Vercel AI SDK agent whose tools are checked by AgentOps first.
 *
 *   npm install ai @ai-sdk/anthropic zod agentops-client
 *   AGENTOPS_URL=http://127.0.0.1:8010 AGENTOPS_API_KEY=aops_... npx tsx examples/ts/vercel_ai_agent.ts
 */
import { generateText, stepCountIs, tool } from "ai";
import { anthropic } from "@ai-sdk/anthropic";
import { z } from "zod";
import { Guard, governTools } from "agentops-client";

const guard = Guard.fromEnv({ agentId: "support-bot" });

const tools = governTools(
  {
    lookupOrder: tool({
      description: "Look up an order by id",
      inputSchema: z.object({ id: z.number() }),
      execute: async ({ id }) => ({ id, status: "shipped" }),
    }),
    refund: tool({
      description: "Refund an order",
      inputSchema: z.object({ id: z.number(), amount: z.number() }),
      execute: async ({ id, amount }) => `refunded ${amount} on order ${id}`,
    }),
  },
  guard,
  { risk: { refund: "high" } }, // refunds wait for two reviewers in the AgentOps inbox
);

const { text } = await generateText({
  model: anthropic("claude-sonnet-5-5"),
  tools,
  stopWhen: stepCountIs(5),
  prompt: "Order 1001 arrived broken. Check it and refund 40.",
});
console.log(text);
