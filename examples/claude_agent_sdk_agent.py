"""
A Claude Agent SDK agent whose every tool call is checked by AgentOps first.

    pip install claude-agent-sdk    # plus this package
    export AGENTOPS_URL=http://127.0.0.1:8010 AGENTOPS_API_KEY=aops_...
    python examples/claude_agent_sdk_agent.py
"""

import asyncio

from claude_agent_sdk import ClaudeAgentOptions, query

from agentops_client import Guard
from agentops_client.claude_hook import agent_sdk_hooks


async def main() -> None:
    guard = Guard.from_env(agent_id="release-bot")
    options = ClaudeAgentOptions(
        allowed_tools=["Bash", "Read"],
        # Denied calls are blocked and Claude is told why; git push waits for two reviewers.
        hooks=agent_sdk_hooks(guard, approve=["claude:bash:git:push"]),
    )
    async for message in query(prompt="Run the test suite and summarise failures.", options=options):
        print(message)


if __name__ == "__main__":
    asyncio.run(main())
