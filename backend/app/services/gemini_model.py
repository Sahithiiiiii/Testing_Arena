
import os
import time
from pathlib import Path

from dotenv import load_dotenv
from google import genai

from app.services.base_model import BaseModelProvider, ModelResponse


PROJECT_ROOT = Path(__file__).resolve().parents[3]
load_dotenv(PROJECT_ROOT / ".env")


class GeminiModel(BaseModelProvider):

    def __init__(self, model_name: str | None = None):
        api_key = os.getenv("GEMINI_API_KEY")

        if not api_key:
            raise ValueError(
                "GEMINI_API_KEY is missing from environment variables"
            )

        self.model_name = model_name or os.getenv(
            "GEMINI_MODEL", "gemini-2.5-flash"
        )

        self.client = genai.Client(api_key=api_key)

    async def generate(self, prompt: str) -> ModelResponse:

        start_time = time.perf_counter()

        response = await self.client.aio.models.generate_content(
            model=self.model_name,
            contents=prompt
        )

        latency = time.perf_counter() - start_time

        usage = response.usage_metadata

        return ModelResponse(
            model_name=self.model_name,
            content=response.text or "",
            input_tokens=(
                usage.prompt_token_count if usage else None
            ),
            output_tokens=(
                usage.candidates_token_count if usage else None
            ),
            latency=round(latency, 4)
        )
