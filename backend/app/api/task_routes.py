
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from app.agents.task_analysis_agent import TaskAnalysisAgent


router = APIRouter(
    prefix="/api/tasks",
    tags=["Task Analysis"]
)


class TaskRequest(BaseModel):
    task: str = Field(min_length=1, max_length=12000)


@router.post("/analyze")
async def analyze_task(request: TaskRequest):

    try:
        agent = TaskAnalysisAgent()

        result = await agent.analyze(request.task)

        return {
            "status": (
                "ready" if result.is_ready
                else "unsupported" if result.category == "unsupported"
                else "needs_clarification"
            ),
            "analysis": result.model_dump()
        }

    except ValueError as error:
        raise HTTPException(
            status_code=400,
            detail=str(error)
        )

    except RuntimeError as error:
        raise HTTPException(
            status_code=502,
            detail=str(error)
        )
