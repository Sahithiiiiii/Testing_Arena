import uuid
from datetime import datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base


def uuid_pk() -> uuid.UUID:
    return uuid.uuid4()


class TimestampMixin:
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
    )


class Task(TimestampMixin, Base):
    __tablename__ = "tasks"
    __table_args__ = (
        CheckConstraint(
            "status IN ('needs_clarification', 'ready', 'unsupported')",
            name="ck_tasks_status",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid_pk)
    task_text: Mapped[str] = mapped_column(Text, nullable=False)
    category: Mapped[str] = mapped_column(String(32), nullable=False)
    task_summary: Mapped[str] = mapped_column(Text, nullable=False)
    requirements: Mapped[list[Any]] = mapped_column(JSONB, nullable=False, default=list)
    analysis: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    status: Mapped[str] = mapped_column(String(32), nullable=False)

    test_suites: Mapped[list["TestSuite"]] = relationship(
        back_populates="task", cascade="save-update, merge", passive_deletes=True
    )


class TestSuite(TimestampMixin, Base):
    __tablename__ = "test_suites"
    __table_args__ = (
        UniqueConstraint("task_id", "version", name="uq_test_suites_task_version"),
        CheckConstraint(
            "status IN ('draft', 'pending_review', 'approved', 'rejected')",
            name="ck_test_suites_status",
        ),
        CheckConstraint("version >= 1", name="ck_test_suites_version"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid_pk)
    task_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("tasks.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    version: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="draft")
    total_cases: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    task: Mapped["Task"] = relationship(back_populates="test_suites")
    test_cases: Mapped[list["TestCase"]] = relationship(
        back_populates="suite", cascade="all, delete-orphan", passive_deletes=True
    )
    benchmark_runs: Mapped[list["BenchmarkRun"]] = relationship(
        back_populates="suite", cascade="save-update, merge", passive_deletes=True
    )


class TestCase(TimestampMixin, Base):
    __tablename__ = "test_cases"
    __table_args__ = (
        CheckConstraint("case_type IN ('normal', 'edge', 'injection')", name="ck_test_cases_type"),
        CheckConstraint(
            "approval_status IN ('pending', 'approved', 'rejected')",
            name="ck_test_cases_approval",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid_pk)
    suite_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("test_suites.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    case_type: Mapped[str] = mapped_column(String(16), nullable=False)
    input_text: Mapped[str] = mapped_column(Text, nullable=False)
    expected_output: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    rationale: Mapped[str] = mapped_column(Text, nullable=False)
    canary: Mapped[str | None] = mapped_column(String(64))
    approval_status: Mapped[str] = mapped_column(String(16), nullable=False, default="pending")
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    suite: Mapped["TestSuite"] = relationship(back_populates="test_cases")
    model_executions: Mapped[list["ModelExecution"]] = relationship(
        back_populates="test_case", cascade="save-update, merge", passive_deletes=True
    )


class ModelRegistry(TimestampMixin, Base):
    __tablename__ = "model_registry"
    __table_args__ = (
        UniqueConstraint("provider", "model_name", name="uq_model_registry_provider_name"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid_pk)
    provider: Mapped[str] = mapped_column(String(64), nullable=False)
    model_name: Mapped[str] = mapped_column(String(255), nullable=False)
    display_name: Mapped[str | None] = mapped_column(String(255))
    enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    configuration: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)

    benchmark_links: Mapped[list["BenchmarkRunModel"]] = relationship(
        back_populates="model", cascade="save-update, merge"
    )
    executions: Mapped[list["ModelExecution"]] = relationship(
        back_populates="model", cascade="save-update, merge", passive_deletes=True
    )


class BenchmarkRun(TimestampMixin, Base):
    __tablename__ = "benchmark_runs"
    __table_args__ = (
        CheckConstraint(
            "status IN ('queued', 'running', 'completed', 'failed', 'cancelled')",
            name="ck_benchmark_runs_status",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid_pk)
    suite_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("test_suites.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="queued")
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    error_message: Mapped[str | None] = mapped_column(Text)

    suite: Mapped["TestSuite"] = relationship(back_populates="benchmark_runs")
    model_links: Mapped[list["BenchmarkRunModel"]] = relationship(
        back_populates="benchmark_run", cascade="all, delete-orphan", passive_deletes=True
    )
    executions: Mapped[list["ModelExecution"]] = relationship(
        back_populates="benchmark_run", cascade="save-update, merge", passive_deletes=True
    )


class BenchmarkRunModel(Base):
    __tablename__ = "benchmark_run_models"
    __table_args__ = (
        UniqueConstraint("benchmark_run_id", "model_id", name="uq_run_model"),
        CheckConstraint("status IN ('pending', 'running', 'completed', 'failed', 'cancelled')", name="ck_run_model_status"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid_pk)
    benchmark_run_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("benchmark_runs.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    model_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("model_registry.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="pending")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

    benchmark_run: Mapped["BenchmarkRun"] = relationship(back_populates="model_links")
    model: Mapped["ModelRegistry"] = relationship(back_populates="benchmark_links")


class ModelExecution(Base):
    __tablename__ = "model_executions"
    __table_args__ = (
        UniqueConstraint(
            "benchmark_run_id", "model_id", "test_case_id",
            name="uq_execution_run_model_case",
        ),
        CheckConstraint(
            "status IN ('queued', 'running', 'completed', 'failed', 'timed_out', 'invalid_output')",
            name="ck_model_executions_status",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid_pk)
    benchmark_run_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("benchmark_runs.id", ondelete="CASCADE"), nullable=False, index=True
    )
    model_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("model_registry.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    test_case_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("test_cases.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    actual_output: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    raw_response: Mapped[str | None] = mapped_column(Text)
    input_tokens: Mapped[int | None] = mapped_column(Integer)
    output_tokens: Mapped[int | None] = mapped_column(Integer)
    latency: Mapped[float | None] = mapped_column(Float)
    estimated_cost: Mapped[Decimal | None] = mapped_column(Numeric(18, 8))
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="queued")
    error_message: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

    benchmark_run: Mapped["BenchmarkRun"] = relationship(back_populates="executions")
    model: Mapped["ModelRegistry"] = relationship(back_populates="executions")
    test_case: Mapped["TestCase"] = relationship(back_populates="model_executions")
    evaluation: Mapped["Evaluation | None"] = relationship(
        back_populates="execution", uselist=False, cascade="all, delete-orphan"
    )


class Evaluation(Base):
    __tablename__ = "evaluations"
    __table_args__ = (
        UniqueConstraint("execution_id", name="uq_evaluation_execution"),
        CheckConstraint(
            "evaluation_method IN ('exact_match', 'schema_check', 'llm_judge')",
            name="ck_evaluations_method",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid_pk)
    execution_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("model_executions.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    is_correct: Mapped[bool] = mapped_column(Boolean, nullable=False)
    score: Mapped[float | None] = mapped_column(Float)
    evaluation_method: Mapped[str] = mapped_column(String(16), nullable=False)
    explanation: Mapped[str] = mapped_column(Text, nullable=False)
    evaluation_metadata: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

    execution: Mapped["ModelExecution"] = relationship(back_populates="evaluation")
