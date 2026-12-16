
import json

from app.llm.client import client

MODEL = "deepseekv4.1-flash-1017"
MAX_ITERATIONS = 5

# Actual Python tools
def add_numbers(a: float, b: float) -> float:
    return a + b


def multiply_numbers(a: float, b: float) -> float:
    return a * b


# Application-controlled registry
TOOL_REGISTRY = {
    "add_numbers": add_numbers,
    "multiply_numbers": multiply_numbers,
}

# Tool definitions
TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "add_numbers",
            "description": "Add two numbers.",
            "parameters": {
                "type": "object",
                "properties": {
                    "a": {"type": "number"},
                    "b": {"type": "number"},
                },
                "required": ["a", "b"],
                "additionalProperties": False,
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "multiply_numbers",
            "description": "Multiply two numbers.",
            "parameters": {
                "type": "object",
                "properties": {
                    "a": {"type": "number"},
                    "b": {"type": "number"},
                },
                "required": ["a", "b"],
                "additionalProperties": False,
            },
        },
    },
]


def run_agent(user_task: str):

    messages = [
        {
            "role": "system",
            "content": (
                "You are a mathematical agent. "
                "Use the available tools for calculations. "
                "For multi-step tasks, use the result of one "
                "tool call as input to the next."
            ),
        },
        {
            "role": "user",
            "content": user_task,
        },
    ]

    for iteration in range(1, MAX_ITERATIONS + 1):

        print(f"\n--- Agent iteration {iteration} ---")

        response = client.chat.completions.create(
            model=MODEL,
            messages=messages,
            tools=TOOLS,
            tool_choice="auto",
            max_tokens=1000,
        )

        assistant_message = response.choices[0].message

        if not assistant_message.tool_calls:
            print("\nFINAL ANSWER:")
            print(assistant_message.content)
            return assistant_message.content

        # Preserve the assistant's tool request
        messages.append(
            assistant_message.model_dump(exclude_none=True)
        )

        for tool_call in assistant_message.tool_calls:

            name = tool_call.function.name

            if name not in TOOL_REGISTRY:
                raise ValueError(f"Unauthorized tool: {name}")

            arguments = json.loads(
                tool_call.function.arguments
            )

            # Validate arguments before execution
            if set(arguments) != {"a", "b"}:
                raise ValueError("Invalid tool arguments")

            if not all(
                isinstance(v, (int, float)) and not isinstance(v, bool)
                for v in arguments.values()
            ):
                raise ValueError("Tool arguments must be numbers")

            result = TOOL_REGISTRY[name](**arguments)

            print("Tool:", name)
            print("Arguments:", arguments)
            print("Result:", result)

            messages.append({
                "role": "tool",
                "tool_call_id": tool_call.id,
                "content": json.dumps({"result": result}),
            })

    raise RuntimeError(
        f"Agent exceeded {MAX_ITERATIONS} iterations"
    )


if __name__ == "__main__":
    run_agent(
        "Add 125 and 48, then multiply the result by 10. "
        "Use the tools and explain the final answer."
    )
