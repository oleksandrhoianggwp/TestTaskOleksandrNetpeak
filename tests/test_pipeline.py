import json

from request_triage.llm import LLMServiceError
from request_triage.models import SourceRequest
from request_triage.pipeline import process_request


VALID_RESPONSE = {
    "category": "автоматизація",
    "target_department": None,
    "priority": "medium",
    "short_summary": "Автоматизувати внутрішній процес.",
    "requested_actions": ["Налаштувати автоматизацію"],
    "needs_clarification": False,
    "clarification_questions": [],
}


class FakeClassifier:
    def __init__(self, responses: list[str | Exception]) -> None:
        self.responses = responses
        self.feedback: list[str | None] = []

    def classify(
        self, request: SourceRequest, validation_feedback: str | None = None
    ) -> str:
        self.feedback.append(validation_feedback)
        response = self.responses.pop(0)
        if isinstance(response, Exception):
            raise response
        return response


def source_request() -> SourceRequest:
    return SourceRequest(
        id="REQ-001",
        channel="Slack",
        timestamp="2026-06-08 09:14",
        raw_text="Автоматизуйте звіт.",
    )


def test_invalid_result_retries_then_accepts_valid_result() -> None:
    classifier = FakeClassifier(["not json", json.dumps(VALID_RESPONSE)])

    result = process_request(classifier, source_request(), sleep=lambda _: None)

    assert result.status == "success"
    assert result.attempts == 2
    assert classifier.feedback[0] is None
    assert "Invalid JSON" in (classifier.feedback[1] or "")


def test_three_invalid_results_produce_failed_record() -> None:
    classifier = FakeClassifier(["{}", "{}", "{}"])

    result = process_request(classifier, source_request(), sleep=lambda _: None)

    assert result.status == "failed"
    assert result.attempts == 3
    assert result.analysis is None
    assert result.error == "LLM output did not match the required schema"


def test_non_retryable_provider_error_fails_immediately() -> None:
    classifier = FakeClassifier(
        [LLMServiceError("Gemini API error (HTTP 401): invalid key", retryable=False)]
    )

    result = process_request(classifier, source_request(), sleep=lambda _: None)

    assert result.status == "failed"
    assert result.attempts == 1


def test_transient_provider_error_is_retried() -> None:
    classifier = FakeClassifier(
        [
            LLMServiceError("Gemini API error (HTTP 429): rate limit", retryable=True),
            json.dumps(VALID_RESPONSE),
        ]
    )

    result = process_request(classifier, source_request(), sleep=lambda _: None)

    assert result.status == "success"
    assert result.attempts == 2
