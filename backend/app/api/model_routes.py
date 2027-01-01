
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

import asyncio
from app.services.model_manager import ModelManager
from app.services.openai_model import OpenAIModel
from app.services.gemini_model import GeminiModel


router = APIRouter(prefix="/api/models", tags=["Models"])


class CompareRequest(BaseModel):
    prompt: str


def get_model_manager():
    manager = ModelManager()

    manager.register_provider("openai", OpenAIModel())
    manager.register_provider("gemini", GeminiModel())

    return manager


@router.get("/")
def list_models():
    try:
        manager = get_model_manager()

        return {
            "available_models": manager.list_providers()
        }

    except ValueError as error:
        raise HTTPException(status_code=500, detail=str(error))




@router.post("/compare")
async def compare_models(request: CompareRequest):
    try:
        manager = get_model_manager()

        openai_task = manager.generate(
            "openai", request.prompt
        )

        gemini_task = manager.generate(
            "gemini", request.prompt
        )

        openai_result, gemini_result = await asyncio.gather(
            openai_task,
            gemini_task
        )

        return {
            "results": [
                openai_result.model_dump(),
                gemini_result.model_dump()
            ]
        }

    except Exception as error:
        raise HTTPException(status_code=500, detail=str(error))
