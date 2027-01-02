import sys
from pathlib import Path

from sqlalchemy import inspect

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from app.database.base import Base
from app.models.models import (
    BenchmarkRun,
    BenchmarkRunModel as RunModel,
    Evaluation as EvaluationModel,
    ModelExecution as Execution,
    ModelRegistry,
    Task,
    TestCase as Case,
    TestSuite as Suite,
)


def test_all_database_tables_are_registered():
    assert set(Base.metadata.tables) == {
        "tasks",
        "test_suites",
        "test_cases",
        "model_registry",
        "benchmark_runs",
        "benchmark_run_models",
        "model_executions",
        "evaluations",
    }


def test_core_model_instantiation():
    task = Task(
        task_text="Extract names",
        category="extraction",
        task_summary="Extract names",
        requirements=[],
        analysis={},
        status="ready",
    )
    suite = Suite(task=task, version=1, status="pending_review", total_cases=1)
    case = Case(
        suite=suite,
        case_type="normal",
        input_text="Ada Lovelace",
        expected_output={"name": "Ada Lovelace"},
        rationale="Direct extraction",
        approval_status="pending",
    )
    model = ModelRegistry(
        provider="openai",
        model_name="test-model",
        enabled=True,
        configuration={},
    )
    run = BenchmarkRun(suite=suite, status="queued")

    assert task.test_suites == [suite]
    assert suite.test_cases == [case]
    assert run.suite is suite
    assert model.provider == "openai"


def test_unique_and_foreign_key_constraints_exist():
    suite_constraints = inspect(Suite.__table__).constraints
    assert any(
        constraint.name == "uq_test_suites_task_version"
        for constraint in suite_constraints
    )

    execution_constraints = inspect(Execution.__table__).constraints
    assert any(
        constraint.name == "uq_execution_run_model_case"
        for constraint in execution_constraints
    )
    assert any(
        constraint.name == "uq_evaluation_execution"
        for constraint in inspect(EvaluationModel.__table__).constraints
    )


def test_benchmark_association_is_unique_per_run_and_model():
    assert any(
        constraint.name == "uq_run_model"
        for constraint in inspect(RunModel.__table__).constraints
    )
