
import time

from app.llm.client import generate_response

MODELS = [
    "glm5.3-flash",
    "deepseekv4.1-flash-1017",
]

PROMPT = """
Explain how an AI agent uses function calling.

Include:
1. What function calling means
2. How the model requests a tool
3. How Python executes the tool
4. How the result returns to the model
5. One practical production example

Use a small Python example.
"""

for model in MODELS:
    print("\n" + "=" * 60)
    print(f"MODEL: {model}")
    print("=" * 60)

    start = time.perf_counter()

    try:
        result = generate_response(PROMPT, model)

        latency = time.perf_counter() - start

        print("\nANSWER:\n")
        print(result["answer"])

        print("\nMETRICS:")
        print("Model:", result["model"])
        print("Latency:", round(latency, 3), "seconds")
        print("Usage:", result["usage"])
        print("Finish reason:", result["finish_reason"])

    except Exception as error:
        print(f"Request failed: {type(error).__name__}: {error}")
