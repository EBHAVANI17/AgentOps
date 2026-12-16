"""
Smallest possible AgentOps integration. Run the server, create an API key, then:

    AGENTOPS_URL=http://127.0.0.1:8010 AGENTOPS_API_KEY=aops_... python examples/guard_quickstart.py

The first call is allowed. The second is blocked by policy (critical:* needs an admin
key). The third waits for two reviewers: open the dashboard and approve or reject it
in the "Approval inbox".
"""

from agentops_client import ActionBlocked, Guard

guard = Guard.from_env(agent_id="quickstart-bot", approval_timeout=120)


@guard.protect(action="report:summarize", resource="dataset://{name}")
def summarize(name: str) -> str:
    return f"Summary of {name}: revenue up 4%."


@guard.protect(action="critical:drop_table", resource="postgres://{table}")
def drop_table(table: str) -> None:
    print("this never prints")


@guard.protect(action="k8s:restart", resource="svc://{service}", risk="high")
def restart(service: str) -> str:
    return f"{service} restarted"


if __name__ == "__main__":
    print("1.", summarize("sales-q4"))
    for label, call in (("2.", lambda: drop_table("ledger")), ("3.", lambda: restart("payments-api"))):
        try:
            print(label, call())
        except ActionBlocked as e:
            print(label, "blocked:", e.decision.reason)
