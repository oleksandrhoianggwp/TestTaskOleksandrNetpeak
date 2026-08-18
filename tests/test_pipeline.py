import asyncio
import json

from request_triage.llm import LLMServiceError
from request_triage.models import SourceRequest
from request_triage.pipeline import (
    AsyncRateLimiter,
    process_request,
    process_request_async,
    process_requests_async,
)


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


class AsyncFakeClassifier:
    def __init__(self, responses: list[str | Exception]) -> None:
        self.responses = responses
        self.feedback: list[str | None] = []

    async def classify(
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


def test_async_invalid_result_retries_then_accepts_valid_result() -> None:
    classifier = AsyncFakeClassifier(["not json", json.dumps(VALID_RESPONSE)])

    async def no_sleep(_: float) -> None:
        return None

    result = asyncio.run(
        process_request_async(classifier, source_request(), sleep=no_sleep)
    )

    assert result.status == "success"
    assert result.attempts == 2
    assert "Invalid JSON" in (classifier.feedback[1] or "")


def test_async_processing_is_bounded_and_preserves_input_order() -> None:
    class TrackingClassifier:
        def __init__(self) -> None:
            self.active = 0
            self.max_active = 0

        async def classify(
            self, request: SourceRequest, validation_feedback: str | None = None
        ) -> str:
            self.active += 1
            self.max_active = max(self.max_active, self.active)
            try:
                await asyncio.sleep(0.01)
                response = dict(VALID_RESPONSE)
                response["short_summary"] = request.id
                return json.dumps(response)
            finally:
                self.active -= 1

    classifier = TrackingClassifier()
    requests = [
        source_request().model_copy(update={"id": f"REQ-{index:03d}"})
        for index in range(1, 7)
    ]

    results = asyncio.run(
        process_requests_async(classifier, requests, concurrency=2)
    )

    assert classifier.max_active == 2
    assert [result.id for result in results] == [request.id for request in requests]
    assert [result.analysis.short_summary for result in results if result.analysis] == [
        request.id for request in requests
    ]


def test_async_rate_limiter_spaces_attempts_without_real_waiting() -> None:
    now = [100.0]
    delays: list[float] = []

    def clock() -> float:
        return now[0]

    async def fake_sleep(delay: float) -> None:
        delays.append(delay)
        now[0] += delay

    limiter = AsyncRateLimiter(30, clock=clock, sleep=fake_sleep)

    async def run() -> None:
        await limiter.wait()
        await limiter.wait()
        await limiter.wait()

    asyncio.run(run())

    assert delays == [2.0, 2.0]
