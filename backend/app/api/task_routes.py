
import logging
from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload
from datetime import datetime, timezone
from uuid import UUID

from app.agents.task_analysis_agent import TaskAnalysisAgent
from app.agents.test_generation_agent import TestGenerationAgent
from app.schemas.task_analysis import TaskAnalysis
from app.database.session import get_db
from app.models.models import Task, TestSuite, TestCase


router = APIRouter(
    prefix="/api/tasks",
    tags=["Task Analysis"]
)
logger = logging.getLogger(__name__)


# -----------------------------
# Request schemas
# -----------------------------

class TaskRequest(BaseModel):
    task: str = Field(min_length=1, max_length=12000)


class TestGenerationRequest(BaseModel):
    analysis: TaskAnalysis
    task_id: UUID | None = None
    task_text: str | None = Field(default=None, max_length=12000)
    labels: list[str] | None = None
    fields: list[str] | None = None
    count: int = Field(default=5, ge=3, le=20)


class ExpectedOutputEdit(BaseModel):
    expected_output: dict


class CaseApproval(BaseModel):
    approval_status: str = Field(pattern="^(approved|rejected)$")


# -----------------------------
# Task Analysis Endpoint
# -----------------------------

@router.post("/analyze")
async def analyze_task(request: TaskRequest, db: AsyncSession = Depends(get_db)):

    try:
        agent = TaskAnalysisAgent()

        result = await agent.analyze(request.task)

        persisted_status = (
            "ready" if result.is_ready
            else "unsupported" if result.category == "unsupported"
            else "needs_clarification"
        )
        analysis = result.model_dump(mode="json")
        task = Task(
            task_text=request.task,
            category=result.category,
            task_summary=result.task_summary,
            requirements=result.requirements,
            analysis=analysis,
            status=persisted_status,
        )
        db.add(task)
        try:
            await db.commit()
            await db.refresh(task)
        except SQLAlchemyError as error:
            logger.exception("Failed to persist task analysis")
            try:
                await db.rollback()
            except SQLAlchemyError:
                logger.exception("Failed to roll back task analysis transaction")
            raise HTTPException(
                status_code=500,
                detail="Failed to save task analysis",
            ) from error

        return {
            "task_id": str(task.id),
            "status": task.status,
            "analysis": analysis,
        }

    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error))

    except RuntimeError as error:
        raise HTTPException(status_code=502, detail=str(error))


@router.get("/suites/{suite_id}")
async def get_test_suite(
    suite_id: UUID,
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(
        select(TestSuite)
        .where(TestSuite.id == suite_id)
        .options(selectinload(TestSuite.test_cases))
    )
    suite = result.scalar_one_or_none()
    if suite is None:
        raise HTTPException(status_code=404, detail="Test suite not found")
    return {
        "id": str(suite.id),
        "task_id": str(suite.task_id),
        "version": suite.version,
        "status": suite.status,
        "total_cases": suite.total_cases,
        "approved_at": suite.approved_at,
        "cases": [
            {
                "id": str(case.id),
                "case_type": case.case_type,
                "input_text": case.input_text,
                "expected_output": case.expected_output,
                "rationale": case.rationale,
                "canary": case.canary,
                "approval_status": case.approval_status,
                "reviewed_at": case.reviewed_at,
            }
            for case in suite.test_cases
        ],
    }


@router.get("/cases")
async def get_test_cases(
    suite_id: UUID,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=50, ge=1, le=200),
    db: AsyncSession = Depends(get_db),
):
    offset = (page - 1) * page_size
    result = await db.execute(
        select(TestCase)
        .where(TestCase.suite_id == suite_id)
        .order_by(TestCase.created_at)
        .offset(offset)
        .limit(page_size)
    )
    cases = result.scalars().all()
    return [
        {
            "id": str(case.id),
            "suite_id": str(case.suite_id),
            "case_type": case.case_type,
            "input_text": case.input_text,
            "expected_output": case.expected_output,
            "rationale": case.rationale,
            "canary": case.canary,
            "approval_status": case.approval_status,
            "reviewed_at": case.reviewed_at,
        }
        for case in cases
    ]


@router.patch("/cases/{case_id}/expected-output")
async def edit_expected_output(
    case_id: UUID,
    payload: ExpectedOutputEdit,
    db: AsyncSession = Depends(get_db),
):
    case = await db.get(TestCase, case_id)
    if case is None:
        raise HTTPException(status_code=404, detail="Test case not found")
    if case.approval_status != "pending":
        raise HTTPException(status_code=409, detail="Reviewed test cases cannot be edited")
    case.expected_output = payload.expected_output
    await db.commit()
    await db.refresh(case)
    return {"id": str(case.id), "expected_output": case.expected_output}


@router.post("/cases/{case_id}/approve")
async def approve_test_case(case_id: UUID, db: AsyncSession = Depends(get_db)):
    case = await db.get(TestCase, case_id)
    if case is None:
        raise HTTPException(status_code=404, detail="Test case not found")
    if case.approval_status == "approved":
        return {"id": str(case.id), "approval_status": "approved"}
    if case.approval_status == "rejected":
        raise HTTPException(status_code=409, detail="A rejected case cannot be approved")
    case.approval_status = "approved"
    case.reviewed_at = datetime.now(timezone.utc)
    await db.commit()
    return {"id": str(case.id), "approval_status": "approved"}


@router.post("/cases/{case_id}/reject")
async def reject_test_case(case_id: UUID, db: AsyncSession = Depends(get_db)):
    case = await db.get(TestCase, case_id)
    if case is None:
        raise HTTPException(status_code=404, detail="Test case not found")
    if case.approval_status == "approved":
        raise HTTPException(status_code=409, detail="An approved case cannot be rejected")
    case.approval_status = "rejected"
    case.reviewed_at = datetime.now(timezone.utc)
    await db.commit()
    return {"id": str(case.id), "approval_status": "rejected"}


@router.post("/suites/{suite_id}/approve")
async def approve_test_suite(suite_id: UUID, db: AsyncSession = Depends(get_db)):
    result = await db.execute(
        select(TestSuite)
        .where(TestSuite.id == suite_id)
        .options(selectinload(TestSuite.test_cases))
    )
    suite = result.scalar_one_or_none()
    if suite is None:
        raise HTTPException(status_code=404, detail="Test suite not found")
    if suite.status == "approved":
        return {"id": str(suite.id), "status": "approved"}
    if suite.status in ("rejected", "draft"):
        raise HTTPException(status_code=409, detail=f"Suite is {suite.status}")
    unresolved = [
        case for case in suite.test_cases
        if case.approval_status != "approved"
    ]
    if unresolved:
        raise HTTPException(
            status_code=409,
            detail=f"{len(unresolved)} test case(s) remain pending or rejected",
        )
    suite.status = "approved"
    suite.approved_at = datetime.now(timezone.utc)
    await db.commit()
    return {"id": str(suite.id), "status": "approved"}


# -----------------------------
# Test Generation Endpoint
# -----------------------------

@router.post("/generate-tests")
async def generate_tests(
    request: TestGenerationRequest,
    db: AsyncSession = Depends(get_db),
):

    try:
        agent = TestGenerationAgent()

        generated_suite = await agent.generate(
            analysis=request.analysis,
            labels=request.labels,
            fields=request.fields,
            count=request.count
        )

        if request.task_id:
            task = await db.get(Task, request.task_id)
            if task is None:
                raise HTTPException(status_code=404, detail="Task not found")
        else:
            task = Task(
                task_text=request.task_text or request.analysis.task_summary,
                category=request.analysis.category,
                task_summary=request.analysis.task_summary,
                requirements=request.analysis.requirements,
                analysis=request.analysis.model_dump(),
                status="ready" if request.analysis.is_ready else "needs_clarification",
            )
            db.add(task)
            await db.flush()

        result = await db.execute(
            select(TestSuite).where(TestSuite.task_id == task.id).order_by(TestSuite.version.desc()).limit(1)
        )
        previous = result.scalar_one_or_none()
        suite = TestSuite(
            task_id=task.id,
            version=(previous.version + 1) if previous else 1,
            status="pending_review",
            total_cases=len(generated_suite.cases),
        )
        db.add(suite)
        await db.flush()

        for case in generated_suite.cases:
            db.add(TestCase(
                suite_id=suite.id,
                case_type=case.case_type,
                input_text=case.input_text,
                expected_output=case.expected_output,
                rationale=case.rationale,
                canary=case.canary,
                approval_status="pending",
            ))
        await db.commit()
        await db.refresh(suite)

        return {
            "suite_id": str(suite.id),
            "status": "success",
            "total_cases": len(suite.cases),
            "test_suite": generated_suite.model_dump()
        }

    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error))

    except RuntimeError as error:
        raise HTTPException(status_code=502, detail=str(error))
