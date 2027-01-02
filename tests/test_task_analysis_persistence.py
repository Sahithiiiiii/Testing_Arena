from uuid import UUID, uuid4

import pytest
from fastapi import HTTPException
from sqlalchemy.exc import SQLAlchemyError

from app.api import task_routes
from app.models.models import Task
from app.schemas.task_analysis import TaskAnalysis


class InMemorySession:
    def __init__(self, fail_commit: bool = False):
        self.tasks: list[Task] = []
        self.fail_commit = fail_commit
        self.rollback_called = False

    def add(self, task: Task) -> None:
        task.id = uuid4()
        self.tasks.append(task)

    async def commit(self) -> None:
        if self.fail_commit:
            raise SQLAlchemyError("database connection details")

    async def refresh(self, task: Task) -> None:
        pass

    async def rollback(self) -> None:
        self.rollback_called = True


class StaticTaskAnalysisAgent:
    def __init__(self, result: TaskAnalysis):
        self.result = result
        self.received_task: str | None = None

    async def analyze(self, task: str) -> TaskAnalysis:
        self.received_task = task
        return self.result


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("analysis_data", "expected_status"),
    [
        (
            {
                "category": "extraction",
                "task_summary": "Extract email addresses",
                "requirements": ["Return each email address"],
                "criteria": [
                    {
                        "name": "Exact email list",
                        "description": "Return the email addresses found",
                        "method": "exact_match",
                    }
                ],
            },
            "ready",
        ),
        (
            {
                "category": "classification",
                "task_summary": "Classify support messages",
                "requirements": [],
                "clarifying_question": "What labels should be used?",
            },
            "needs_clarification",
        ),
        (
            {
                "category": "unsupported",
                "task_summary": "Generate a poem",
                "requirements": [],
                "criteria": [],
            },
            "unsupported",
        ),
    ],
)
async def test_analyze_task_persists_analysis_and_status(
    monkeypatch: pytest.MonkeyPatch,
    analysis_data: dict,
    expected_status: str,
) -> None:
    analysis = TaskAnalysis.model_validate(analysis_data)
    agent = StaticTaskAnalysisAgent(analysis)
    monkeypatch.setattr(task_routes, "TaskAnalysisAgent", lambda: agent)
    session = InMemorySession()
    task_text = "Please process this sample task."

    response = await task_routes.analyze_task(
        task_routes.TaskRequest(task=task_text),
        session,
    )

    assert agent.received_task == task_text
    assert len(session.tasks) == 1
    saved_task = session.tasks[0]
    assert isinstance(saved_task.id, UUID)
    assert saved_task.task_text == task_text
    assert saved_task.analysis == analysis.model_dump(mode="json")
    assert saved_task.status == expected_status
    assert response == {
        "task_id": str(saved_task.id),
        "status": expected_status,
        "analysis": analysis.model_dump(mode="json"),
    }


@pytest.mark.asyncio
async def test_analyze_task_sanitizes_database_failure(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    analysis = TaskAnalysis(
        category="unsupported",
        task_summary="Generate a poem",
    )
    monkeypatch.setattr(
        task_routes,
        "TaskAnalysisAgent",
        lambda: StaticTaskAnalysisAgent(analysis),
    )
    session = InMemorySession(fail_commit=True)

    with pytest.raises(HTTPException) as exception:
        await task_routes.analyze_task(
            task_routes.TaskRequest(task="Please generate a poem."),
            session,
        )

    assert exception.value.status_code == 500
    assert exception.value.detail == "Failed to save task analysis"
    assert "database connection details" not in exception.value.detail
    assert session.rollback_called
