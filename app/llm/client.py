
import os

from dotenv import load_dotenv
from openai import OpenAI

# Load environment variables
load_dotenv()

API_KEY = os.getenv("SARVAM_API_KEY")

BASE_URL = os.getenv(
    "SARVAM_BASE_URL",
    "https://api.sarvam.ai/v2"
)

# Validate configuration
if not API_KEY:
    raise RuntimeError(
        "SARVAM_API_KEY is missing. Check your .env file."
    )

# Initialize API client
client = OpenAI(
    api_key=API_KEY,
    base_url=BASE_URL,
    timeout=120.0,
    max_retries=3,
)


def generate_response(
    prompt: str,
    model: str = "glm5.3-flash",
    max_tokens: int = 2500,
) -> dict:

    response = client.chat.completions.create(
        model=model,
        messages=[
            {
                "role": "system",
                "content": (
                    "You are a precise AI engineering assistant. "
                    "Give technically accurate and structured answers."
                ),
            },
            {
                "role": "user",
                "content": prompt,
            },
        ],
        max_tokens=max_tokens,
    )

    choice = response.choices[0]

    return {
        "model": response.model,
        "answer": choice.message.content,
        "finish_reason": choice.finish_reason,
        "usage": (
            response.usage.model_dump()
            if response.usage else None
        ),
    }
