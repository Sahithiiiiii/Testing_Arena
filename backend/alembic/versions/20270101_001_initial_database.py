"""initial database"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "20270101_001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "tasks",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("task_text", sa.Text(), nullable=False),
        sa.Column("category", sa.String(length=32), nullable=False),
        sa.Column("task_summary", sa.Text(), nullable=False),
        sa.Column("requirements", postgresql.JSONB(), nullable=False),
        sa.Column("analysis", postgresql.JSONB(), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint("status IN ('needs_clarification', 'ready', 'unsupported')", name="ck_tasks_status"),
    )
    op.create_table(
        "test_suites",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("task_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("total_cases", sa.Integer(), nullable=False),
        sa.Column("approved_at", sa.DateTime(timezone=True)),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["task_id"], ["tasks.id"], ondelete="RESTRICT"),
        sa.UniqueConstraint("task_id", "version", name="uq_test_suites_task_version"),
        sa.CheckConstraint("status IN ('draft', 'pending_review', 'approved', 'rejected')", name="ck_test_suites_status"),
        sa.CheckConstraint("version >= 1", name="ck_test_suites_version"),
    )
    op.create_index("ix_test_suites_task_id", "test_suites", ["task_id"])
    op.create_table(
        "test_cases",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("suite_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("case_type", sa.String(length=16), nullable=False),
        sa.Column("input_text", sa.Text(), nullable=False),
        sa.Column("expected_output", postgresql.JSONB(), nullable=False),
        sa.Column("rationale", sa.Text(), nullable=False),
        sa.Column("canary", sa.String(length=64)),
        sa.Column("approval_status", sa.String(length=16), nullable=False),
        sa.Column("reviewed_at", sa.DateTime(timezone=True)),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["suite_id"], ["test_suites.id"], ondelete="CASCADE"),
        sa.CheckConstraint("case_type IN ('normal', 'edge', 'injection')", name="ck_test_cases_type"),
        sa.CheckConstraint("approval_status IN ('pending', 'approved', 'rejected')", name="ck_test_cases_approval"),
    )
    op.create_index("ix_test_cases_suite_id", "test_cases", ["suite_id"])
    op.create_table(
        "model_registry",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("provider", sa.String(length=64), nullable=False),
        sa.Column("model_name", sa.String(length=255), nullable=False),
        sa.Column("display_name", sa.String(length=255)),
        sa.Column("enabled", sa.Boolean(), nullable=False),
        sa.Column("configuration", postgresql.JSONB(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.UniqueConstraint("provider", "model_name", name="uq_model_registry_provider_name"),
    )
    op.create_table(
        "benchmark_runs",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("suite_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("status", sa.String(length=16), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True)),
        sa.Column("completed_at", sa.DateTime(timezone=True)),
        sa.Column("error_message", sa.Text()),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["suite_id"], ["test_suites.id"], ondelete="RESTRICT"),
        sa.CheckConstraint("status IN ('queued', 'running', 'completed', 'failed', 'cancelled')", name="ck_benchmark_runs_status"),
    )
    op.create_index("ix_benchmark_runs_suite_id", "benchmark_runs", ["suite_id"])
    op.create_table(
        "benchmark_run_models",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("benchmark_run_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("model_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("status", sa.String(length=16), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["benchmark_run_id"], ["benchmark_runs.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["model_id"], ["model_registry.id"], ondelete="RESTRICT"),
        sa.UniqueConstraint("benchmark_run_id", "model_id", name="uq_run_model"),
        sa.CheckConstraint("status IN ('pending', 'running', 'completed', 'failed', 'cancelled')", name="ck_run_model_status"),
    )
    op.create_index("ix_benchmark_run_models_benchmark_run_id", "benchmark_run_models", ["benchmark_run_id"])
    op.create_index("ix_benchmark_run_models_model_id", "benchmark_run_models", ["model_id"])
    op.create_table(
        "model_executions",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("benchmark_run_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("model_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("test_case_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("actual_output", postgresql.JSONB()),
        sa.Column("raw_response", sa.Text()),
        sa.Column("input_tokens", sa.Integer()),
        sa.Column("output_tokens", sa.Integer()),
        sa.Column("latency", sa.Float()),
        sa.Column("estimated_cost", sa.Numeric(18, 8)),
        sa.Column("status", sa.String(length=16), nullable=False),
        sa.Column("error_message", sa.Text()),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["benchmark_run_id"], ["benchmark_runs.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["model_id"], ["model_registry.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["test_case_id"], ["test_cases.id"], ondelete="RESTRICT"),
        sa.UniqueConstraint("benchmark_run_id", "model_id", "test_case_id", name="uq_execution_run_model_case"),
        sa.CheckConstraint("status IN ('queued', 'running', 'completed', 'failed', 'timed_out', 'invalid_output')", name="ck_model_executions_status"),
    )
    op.create_index("ix_model_executions_benchmark_run_id", "model_executions", ["benchmark_run_id"])
    op.create_index("ix_model_executions_model_id", "model_executions", ["model_id"])
    op.create_index("ix_model_executions_test_case_id", "model_executions", ["test_case_id"])
    op.create_table(
        "evaluations",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("execution_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("is_correct", sa.Boolean(), nullable=False),
        sa.Column("score", sa.Float()),
        sa.Column("evaluation_method", sa.String(length=16), nullable=False),
        sa.Column("explanation", sa.Text(), nullable=False),
        sa.Column("evaluation_metadata", postgresql.JSONB(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["execution_id"], ["model_executions.id"], ondelete="CASCADE"),
        sa.UniqueConstraint("execution_id", name="uq_evaluation_execution"),
        sa.CheckConstraint("evaluation_method IN ('exact_match', 'schema_check', 'llm_judge')", name="ck_evaluations_method"),
    )
    op.create_index("ix_evaluations_execution_id", "evaluations", ["execution_id"])


def downgrade() -> None:
    op.drop_table("evaluations")
    op.drop_table("model_executions")
    op.drop_table("benchmark_run_models")
    op.drop_table("benchmark_runs")
    op.drop_table("model_registry")
    op.drop_table("test_cases")
    op.drop_table("test_suites")
    op.drop_table("tasks")
