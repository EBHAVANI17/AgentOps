"""
OpenAI Agents SDK agent whose tools go through AgentOps.  pip install openai-agents
"""

from agents import Agent, Runner, function_tool

from agentops_client import Guard
from agentops_client.integrations import guard_tools


@function_tool
def restart_service(name: str) -> str:
    """Restart a service in production."""
    return f"{name} restarted"


guard = Guard.from_env(agent_id="ops-agent")
agent = Agent(
    name="ops",
    instructions="You help the on-call engineer.",
    tools=guard_tools([restart_service], guard, risk="high"),
)

if __name__ == "__main__":
    print(Runner.run_sync(agent, "Restart payments-api").final_output)
