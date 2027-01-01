
from typing import Literal

from pydantic import BaseModel, Field, model_validator


class Criterion(BaseModel):
    name: str = Field(min_length=1)
    description: str = Field(min_length=1)
    method: Literal["exact_match", "schema_check", "llm_judge"]


class TaskAnalysis(BaseModel):
    category: Literal["extraction", "classification", "unsupported"]
    task_summary: str = Field(min_length=1)
    requirements: list[str] = Field(default_factory=list)
    criteria: list[Criterion] = Field(default_factory=list)
    clarifying_question: str | None = None

    @model_validator(mode="after")
    def check_consistency(self):
        if self.category == "unsupported":
            if self.criteria:
                raise ValueError("Unsupported tasks must have no criteria")

        elif not (self.criteria or self.clarifying_question):
            raise ValueError(
                "Give criteria or ask a clarifying question"
            )

        return self

    @property
    def is_ready(self) -> bool:
        """True only when test generation can start."""
        return (
            self.category != "unsupported"
            and not self.clarifying_question
            and bool(self.criteria)
        )
