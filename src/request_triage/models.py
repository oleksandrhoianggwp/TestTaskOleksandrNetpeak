"""Validated input, classification, and processing result models."""

from enum import Enum
from typing import Annotated, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, StrictBool, field_validator, model_validator


NonEmptyText = Annotated[str, Field(min_length=1)]


class Category(str, Enum):
    AUTOMATION = "автоматизація"
    INTEGRATION = "інтеграція"
    REPORT_ANALYTICS = "звіт/аналітика"
    BUG_SUPPORT = "баг/підтримка"
    QUESTION_CONSULTATION = "питання/консультація"
    OUT_OF_SCOPE = "поза скоупом"


class Priority(str, Enum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class SourceRequest(StrictModel):
    id: NonEmptyText
    channel: NonEmptyText
    timestamp: NonEmptyText
    raw_text: str


class StructuredAnalysis(StrictModel):
    category: Category
    target_department: str | None
    priority: Priority
    short_summary: NonEmptyText
    requested_actions: list[NonEmptyText]
    needs_clarification: StrictBool
    clarification_questions: list[NonEmptyText]

    @field_validator("target_department")
    @classmethod
    def reject_blank_department(cls, value: str | None) -> str | None:
        if value is not None and not value:
            raise ValueError("target_department must be null or a non-empty string")
        return value

    @model_validator(mode="after")
    def clarification_fields_are_consistent(self) -> Self:
        if self.needs_clarification and not self.clarification_questions:
            raise ValueError(
                "clarification_questions must contain at least one question "
                "when needs_clarification is true"
            )
        if not self.needs_clarification and self.clarification_questions:
            raise ValueError(
                "clarification_questions must be empty when needs_clarification is false"
            )
        return self


class ProcessedRequest(StrictModel):
    id: NonEmptyText
    channel: NonEmptyText
    timestamp: NonEmptyText
    raw_text: str
    status: Literal["success", "failed"]
    attempts: Annotated[int, Field(ge=1, le=3)]
    analysis: StructuredAnalysis | None
    error: str | None

    @model_validator(mode="after")
    def status_matches_payload(self) -> Self:
        if self.status == "success" and (self.analysis is None or self.error is not None):
            raise ValueError("successful results require analysis and no error")
        if self.status == "failed" and (self.analysis is not None or not self.error):
            raise ValueError("failed results require an error and no analysis")
        return self

    @classmethod
    def success(
        cls, source: SourceRequest, analysis: StructuredAnalysis, attempts: int
    ) -> "ProcessedRequest":
        return cls(
            **source.model_dump(),
            status="success",
            attempts=attempts,
            analysis=analysis,
            error=None,
        )

    @classmethod
    def failed(
        cls, source: SourceRequest, error: str, attempts: int
    ) -> "ProcessedRequest":
        return cls(
            **source.model_dump(),
            status="failed",
            attempts=attempts,
            analysis=None,
            error=error,
        )


class ProcessingRun(StrictModel):
    model: NonEmptyText
    results: list[ProcessedRequest]

