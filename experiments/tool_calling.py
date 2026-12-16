
import json
import math

from app.llm.client import client

MODEL = "deepseekv4.1-flash-1017"

# Actual Python function
def multiply_numbers(a: float, b: float) -> float:
    if not math.isfinite(a) or not math.isfinite(b):
        raise ValueError("Inputs must be finite numbers")

    return a * b


# Allowlisted tools
TOOL_REGISTRY = {
    "multiply_numbers": multiply_numbers,
}


# Tool schema sent to the model
TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "multiply_numbers",
            "description": "Multiply two numbers and return the result.",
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
    }
]


messages = [
    {
        "role": "system",
        "content": (
            "You are a helpful assistant. "
            "Use the calculator tool for multiplication. "
            "Do not calculate the result yourself."
        ),
    },
    {
        "role": "user",
        "content": "Calculate 125 multiplied by 48.",
    },
]


# First model call
response = client.chat.completions.create(
    model=MODEL,
    messages=messages,
    tools=TOOLS,
    tool_choice="auto",
    max_tokens=1000,
)

assistant_message = response.choices[0].message

print("FIRST MODEL RESPONSE")
print("Content:", assistant_message.content)
print("Tool calls:", assistant_message.tool_calls)


if not assistant_message.tool_calls:
    raise RuntimeError("Model did not request a tool call")


# Preserve the assistant tool-call message
messages.append(
    assistant_message.model_dump(exclude_none=True)
)


# Execute each requested tool
for tool_call in assistant_message.tool_calls:

    tool_name = tool_call.function.name

    if tool_name not in TOOL_REGISTRY:
        raise ValueError(f"Tool not allowed: {tool_name}")

    arguments = json.loads(tool_call.function.arguments)

    result = TOOL_REGISTRY[tool_name](**arguments)

    print("\nTOOL EXECUTION")
    print("Function:", tool_name)
    print("Arguments:", arguments)
    print("Result:", result)

    messages.append({
        "role": "tool",
        "tool_call_id": tool_call.id,
        "content": json.dumps({"result": result}),
    })


# Second model call
final_response = client.chat.completions.create(
    model=MODEL,
    messages=messages,
    max_tokens=500,
)

print("\nFINAL MODEL RESPONSE")
print(final_response.choices[0].message.content)
