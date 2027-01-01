
import os
import time

from dotenv import load_dotenv
from openai import AsyncOpenAI

from app.services.base_model import BaseModelProvider, ModelResponse


load_dotenv()


class OpenAIModel(BaseModelProvider):

    def __init__(self, model_name: str | None = None):
        api_key = os.getenv("OPENAI_API_KEY")

        if not api_key:
            raise ValueError("OPENAI_API_KEY is missing from environment variables")

        self.model_name = model_name or os.getenv(
            "OPENAI_MODEL", "gpt-5.5"
        )

        self.client = AsyncOpenAI(api_key=api_key)

    async def generate(self, prompt: str) -> ModelResponse:

        start_time = time.perf_counter()

        response = await self.client.responses.create(
            model=self.model_name,
            input=prompt
        )

        end_time = time.perf_counter()

        usage = response.usage

        return ModelResponse(
            model_name=self.model_name,
            content=response.output_text,
            input_tokens=usage.input_tokens if usage else None,
            output_tokens=usage.output_tokens if usage else None,
            latency=round(end_time - start_time, 4)
        )
