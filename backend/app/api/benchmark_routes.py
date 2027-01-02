from decimal import Decimal
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import Integer
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.database.session import get_db
from app.models.models import (
    BenchmarkRun,
    BenchmarkRunModel,
    Evaluation,
    ModelExecution,
    ModelRegistry,
    TestCase,
    TestSuite,
)


router = APIRouter(prefix="/api/benchmarks", tags=["Benchmarks"])


class ModelRegistration(BaseModel):
    provider: str = Field(min_length=1, max_length=64)
    model_name: str = Field(min_length=1, max_length=255)
    display_name: str | None = Field(default=None, max_length=255)
    enabled: bool = True
    configuration: dict = Field(default_factory=dict)


class BenchmarkCreate(BaseModel):
    suite_id: UUID
    model_ids: list[UUID] = Field(min_length=1)


class ExecutionCreate(BaseModel):
    benchmark_run_id: UUID
    model_id: UUID
    test_case_id: UUID


class ExecutionUpdate(BaseModel):
    status: Literal["queued", "running", "completed", "failed", "timed_out", "invalid_output"]
    actual_output: dict | None = None
    raw_response: str | None = None
    input_tokens: int | None = Field(default=None, ge=0)
    output_tokens: int | None = Field(default=None, ge=0)
    latency: float | None = Field(default=None, ge=0)
    estimated_cost: Decimal | None = Field(default=None, ge=0)
    error_message: str | None = None


class EvaluationCreate(BaseModel):
    execution_id: UUID
    is_correct: bool
    score: float | None = Field(default=None, ge=0, le=1)
    evaluation_method: Literal["exact_match", "schema_check", "llm_judge"]
    explanation: str = Field(min_length=1)
    evaluation_metadata: dict = Field(default_factory=dict)


@router.post("/models")
async def register_model(payload: ModelRegistration, db: AsyncSession = Depends(get_db)):
    existing = await db.scalar(
        select(ModelRegistry).where(
            ModelRegistry.provider == payload.provider,
            ModelRegistry.model_name == payload.model_name,
        )
    )
    if existing:
        raise HTTPException(status_code=409, detail="Model is already registered")
    model = ModelRegistry(**payload.model_dump())
    db.add(model)
    await db.commit()
    await db.refresh(model)
    return {"id": str(model.id), "provider": model.provider, "model_name": model.model_name, "enabled": model.enabled}


@router.get("/models")
async def list_enabled_models(db: AsyncSession = Depends(get_db)):
    models = (await db.execute(select(ModelRegistry).where(ModelRegistry.enabled.is_(True)).order_by(ModelRegistry.provider, ModelRegistry.model_name))).scalars().all()
    return [
        {"id": str(model.id), "provider": model.provider, "model_name": model.model_name, "display_name": model.display_name}
        for model in models
    ]


@router.post("/runs")
async def create_benchmark(payload: BenchmarkCreate, db: AsyncSession = Depends(get_db)):
    suite = await db.get(TestSuite, payload.suite_id)
    if suite is None:
        raise HTTPException(status_code=404, detail="Test suite not found")
    if suite.status != "approved":
        raise HTTPException(status_code=409, detail="Only approved suites can be benchmarked")

    unique_model_ids = list(dict.fromkeys(payload.model_ids))
    models = (await db.execute(select(ModelRegistry).where(ModelRegistry.id.in_(unique_model_ids), ModelRegistry.enabled.is_(True)))).scalars().all()
    if len(models) != len(unique_model_ids):
        raise HTTPException(status_code=400, detail="One or more models are missing or disabled")

    run = BenchmarkRun(suite_id=suite.id, status="queued")
    db.add(run)
    await db.flush()
    for model in models:
        db.add(BenchmarkRunModel(benchmark_run_id=run.id, model_id=model.id, status="pending"))
    await db.commit()
    await db.refresh(run)
    return {"id": str(run.id), "suite_id": str(run.suite_id), "status": run.status, "model_ids": [str(model.id) for model in models]}


@router.post("/executions")
async def create_execution(payload: ExecutionCreate, db: AsyncSession = Depends(get_db)):
    run = await db.get(BenchmarkRun, payload.benchmark_run_id)
    if run is None:
        raise HTTPException(status_code=404, detail="Benchmark run not found")
    suite = await db.get(TestSuite, run.suite_id)
    if suite is None or suite.status != "approved":
        raise HTTPException(status_code=409, detail="Benchmark suite is not approved")
    test_case = await db.get(TestCase, payload.test_case_id)
    if test_case is None or test_case.suite_id != run.suite_id:
        raise HTTPException(status_code=400, detail="Test case does not belong to this benchmark suite")
    if test_case.approval_status != "approved":
        raise HTTPException(status_code=409, detail="Only approved test cases can be executed")
    association = await db.scalar(
        select(BenchmarkRunModel).where(
            BenchmarkRunModel.benchmark_run_id == run.id,
            BenchmarkRunModel.model_id == payload.model_id,
        )
    )
    if association is None:
        raise HTTPException(status_code=400, detail="Model is not associated with this benchmark run")

    existing = await db.scalar(
        select(ModelExecution).where(
            ModelExecution.benchmark_run_id == run.id,
            ModelExecution.model_id == payload.model_id,
            ModelExecution.test_case_id == test_case.id,
        )
    )
    if existing:
        raise HTTPException(status_code=409, detail="Execution already exists")

    execution = ModelExecution(
        benchmark_run_id=run.id,
        model_id=payload.model_id,
        test_case_id=test_case.id,
        status="queued",
    )
    db.add(execution)
    await db.commit()
    await db.refresh(execution)
    return {"id": str(execution.id), "status": execution.status}


@router.patch("/executions/{execution_id}")
async def update_execution(
    execution_id: UUID,
    payload: ExecutionUpdate,
    db: AsyncSession = Depends(get_db),
):
    execution = await db.get(ModelExecution, execution_id)
    if execution is None:
        raise HTTPException(status_code=404, detail="Execution not found")
    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(execution, field, value)
    await db.commit()
    await db.refresh(execution)
    return {"id": str(execution.id), "status": execution.status}


@router.post("/evaluations")
async def create_evaluation(payload: EvaluationCreate, db: AsyncSession = Depends(get_db)):
    execution = await db.get(ModelExecution, payload.execution_id)
    if execution is None:
        raise HTTPException(status_code=404, detail="Execution not found")
    existing = await db.scalar(select(Evaluation).where(Evaluation.execution_id == execution.id))
    if existing:
        raise HTTPException(status_code=409, detail="Execution already has an evaluation")
    evaluation = Evaluation(**payload.model_dump())
    db.add(evaluation)
    await db.commit()
    await db.refresh(evaluation)
    return {"id": str(evaluation.id), "execution_id": str(evaluation.execution_id)}


@router.get("/runs/{run_id}")
async def get_benchmark_history(run_id: UUID, db: AsyncSession = Depends(get_db)):
    run = await db.scalar(
        select(BenchmarkRun)
        .where(BenchmarkRun.id == run_id)
        .options(selectinload(BenchmarkRun.executions).selectinload(ModelExecution.evaluation))
    )
    if run is None:
        raise HTTPException(status_code=404, detail="Benchmark run not found")
    executions = []
    for execution in run.executions:
        executions.append({
            "id": str(execution.id),
            "model_id": str(execution.model_id),
            "test_case_id": str(execution.test_case_id),
            "status": execution.status,
            "latency": execution.latency,
            "input_tokens": execution.input_tokens,
            "output_tokens": execution.output_tokens,
            "estimated_cost": str(execution.estimated_cost) if execution.estimated_cost is not None else None,
            "evaluation": (
                {"is_correct": execution.evaluation.is_correct, "score": execution.evaluation.score}
                if execution.evaluation else None
            ),
        })
    return {"id": str(run.id), "suite_id": str(run.suite_id), "status": run.status, "executions": executions}


@router.get("/runs")
async def list_benchmark_runs(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(
        select(BenchmarkRun)
        .order_by(BenchmarkRun.created_at.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    )
    runs = result.scalars().all()
    return [{"id": str(run.id), "suite_id": str(run.suite_id), "status": run.status, "created_at": run.created_at} for run in runs]


@router.get("/runs/{run_id}/analytics")
async def benchmark_analytics(run_id: UUID, db: AsyncSession = Depends(get_db)):
    run = await db.get(BenchmarkRun, run_id)
    if run is None:
        raise HTTPException(status_code=404, detail="Benchmark run not found")
    if run.status != "completed":
        raise HTTPException(status_code=409, detail="Analytics are available only for completed benchmark runs")

    execution_count = await db.scalar(select(func.count()).select_from(ModelExecution).where(ModelExecution.benchmark_run_id == run_id))
    failed_count = await db.scalar(select(func.count()).select_from(ModelExecution).where(ModelExecution.benchmark_run_id == run_id, ModelExecution.status.in_(["failed", "timed_out", "invalid_output"])))
    aggregates = (await db.execute(
        select(
            func.count(Evaluation.id),
            func.coalesce(func.sum(func.cast(Evaluation.is_correct, Integer)), 0),
            func.avg(ModelExecution.latency),
            func.coalesce(func.sum(ModelExecution.input_tokens), 0),
            func.coalesce(func.sum(ModelExecution.output_tokens), 0),
            func.coalesce(func.sum(ModelExecution.estimated_cost), 0),
        )
        .join(ModelExecution, ModelExecution.id == Evaluation.execution_id)
        .where(ModelExecution.benchmark_run_id == run_id)
    )).one()

    total_evaluations, correct, avg_latency, input_tokens, output_tokens, estimated_cost = aggregates
    incorrect = total_evaluations - correct
    return {
        "total_executions": execution_count,
        "total_evaluations": total_evaluations,
        "correct_predictions": correct,
        "incorrect_predictions": incorrect,
        "accuracy_percentage": round((correct / total_evaluations * 100) if total_evaluations else 0.0, 2),
        "average_latency": avg_latency,
        "total_input_tokens": input_tokens,
        "total_output_tokens": output_tokens,
        "estimated_cost": str(estimated_cost),
        "execution_failure_rate": round((failed_count / execution_count * 100) if execution_count else 0.0, 2),
    }
