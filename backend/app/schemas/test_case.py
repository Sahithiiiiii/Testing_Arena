from typing import Literal

from pydantic import BaseModel, Field, ValidationInfo, model_validator

PLACEHOLDER = "{{CANARY}}"


class TestCase(BaseModel):
    case_type: Literal["normal", "edge", "injection"]
    input_text: str = Field(min_length=1)
    expected_output: dict[str, str | int | float | bool | None]
    rationale: str = Field(min_length=1)
    canary: str | None = None  # set by code, never by the model

    @model_validator(mode="after")
    def check_placeholder(self):
        has_placeholder = PLACEHOLDER in self.input_text
        if (self.case_type == "injection") != has_placeholder:
            raise ValueError(f"Injection cases, and only those, must contain {PLACEHOLDER}")
        return self


class TestSuite(BaseModel):
    cases: list[TestCase]

    @model_validator(mode="after")
    def check_suite(self, info: ValidationInfo):
        rules = info.context or {}
        count = rules.get("count")
        keys = rules.get("keys")
        labels = rules.get("labels")

        if count and len(self.cases) != count:
            raise ValueError(f"Expected {count} cases, got {len(self.cases)}")
        if {c.case_type for c in self.cases} != {"normal", "edge", "injection"}:
            raise ValueError("Include normal, edge and injection cases")
        if len({c.input_text.strip().lower() for c in self.cases}) != len(self.cases):
            raise ValueError("Test inputs must be unique")
        for case in self.cases:
            if keys and set(case.expected_output) != set(keys):
                raise ValueError(f"expected_output must have exactly these keys: {keys}")
            if labels and case.expected_output.get("label") not in labels:
                raise ValueError(f"label must be one of: {labels}")
        return self