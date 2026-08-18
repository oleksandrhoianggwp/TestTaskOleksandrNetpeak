import pytest
from pydantic import ValidationError

from request_triage.models import StructuredAnalysis


def valid_analysis(**overrides: object) -> dict[str, object]:
    data: dict[str, object] = {
        "category": "автоматизація",
        "target_department": "Маркетинг",
        "priority": "medium",
        "short_summary": "Автоматизувати щотижневий рекламний звіт.",
        "requested_actions": ["Налаштувати формування звіту"],
        "needs_clarification": False,
        "clarification_questions": [],
    }
    data.update(overrides)
    return data


def test_valid_structured_analysis() -> None:
    analysis = StructuredAnalysis.model_validate(valid_analysis())

    assert analysis.category.value == "автоматизація"
    assert analysis.priority.value == "medium"


@pytest.mark.parametrize(
    ("field", "invalid_value"),
    [("category", "інше"), ("priority", "urgent")],
)
def test_rejects_unknown_enums(field: str, invalid_value: str) -> None:
    with pytest.raises(ValidationError):
        StructuredAnalysis.model_validate(valid_analysis(**{field: invalid_value}))


def test_allows_nullable_department() -> None:
    analysis = StructuredAnalysis.model_validate(valid_analysis(target_department=None))

    assert analysis.target_department is None


def test_requested_actions_must_be_a_list() -> None:
    with pytest.raises(ValidationError):
        StructuredAnalysis.model_validate(
            valid_analysis(requested_actions="Налаштувати звіт")
        )


def test_clarification_requires_questions() -> None:
    with pytest.raises(ValidationError):
        StructuredAnalysis.model_validate(
            valid_analysis(needs_clarification=True, clarification_questions=[])
        )


def test_questions_must_be_empty_without_clarification() -> None:
    with pytest.raises(ValidationError):
        StructuredAnalysis.model_validate(
            valid_analysis(
                needs_clarification=False,
                clarification_questions=["Який формат потрібен?"],
            )
        )
