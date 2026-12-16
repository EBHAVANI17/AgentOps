"""
CrewAI crew whose tools go through AgentOps.  pip install crewai
"""

from crewai import Agent, Crew, Task
from crewai.tools import tool

from agentops_client import Guard
from agentops_client.integrations import guard_tools


@tool("Export report")
def export_report(region: str) -> str:
    """Export the monthly compliance report for a region."""
    return f"Exported report for {region}."


guard = Guard.from_env(agent_id="compliance-crew")
analyst = Agent(
    role="Compliance analyst",
    goal="Prepare the monthly report",
    backstory="Careful with customer data.",
    tools=guard_tools([export_report], guard),
)

if __name__ == "__main__":
    task = Task(description="Export the EU report.", expected_output="A short confirmation.", agent=analyst)
    print(Crew(agents=[analyst], tasks=[task]).kickoff())
