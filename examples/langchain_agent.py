"""
LangChain agent whose tools go through AgentOps.  pip install langchain-openai langgraph

Refunds need two approvals; lookups are checked against policy only.
"""

from langchain_core.tools import tool
from langchain_openai import ChatOpenAI
from langgraph.prebuilt import create_react_agent

from agentops_client import Guard
from agentops_client.integrations import guard_tools


@tool
def lookup_order(order_id: str) -> str:
    """Look up an order by id."""
    return f"Order {order_id}: 2 items, paid."


@tool
def refund_order(order_id: str, amount: float) -> str:
    """Refund part or all of an order."""
    return f"Refunded {amount} on {order_id}."


guard = Guard.from_env(agent_id="support-bot")
tools = guard_tools([lookup_order, refund_order], guard, risk={"refund_order": "high"})
agent = create_react_agent(ChatOpenAI(model="gpt-4o-mini"), tools)

if __name__ == "__main__":
    result = agent.invoke({"messages": [("user", "Refund 20 on order A-1001")]})
    print(result["messages"][-1].content)
