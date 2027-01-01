from abc import ABC, abstractmethod
from pydantic import BaseModel
from typing import Optional


class ModelResponse(BaseModel):
    model_name: str
    content: str
    input_tokens: Optional[int] = None
    output_tokens: Optional[int] = None
    latency: float


class BaseModelProvider(ABC):

    @abstractmethod
    async def generate(self, prompt: str) -> ModelResponse:
        pass