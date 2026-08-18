"""Sequential processing with bounded validation and provider retries."""

import asyncio
import json
import time
from collections.abc import Awaitable, Callable, Iterable

from pydantic import ValidationError

from request_triage.llm import AsyncClassifier, Classifier, LLMServiceError
from request_triage.models import ProcessedRequest, SourceRequest, StructuredAnalysis


ProgressCallback = Callable[[SourceRequest], None]
SleepFunction = Callable[[float], None]
AsyncSleepFunction = Callable[[float], Awaitable[None]]


def process_request(
    classifier: Classifier,
    request: SourceRequest,
    *,
    max_attempts: int = 3,
    sleep: SleepFunction = time.sleep,
    backoff_seconds: float = 0.5,
) -> ProcessedRequest:
    if max_attempts < 1 or max_attempts > 3:
        raise ValueError("max_attempts must be between 1 and 3")

    validation_feedback: str | None = None
    last_error = "LLM processing failed"

    for attempt in range(1, max_attempts + 1):
        try:
            raw_response = classifier.classify(request, validation_feedback)
            analysis = StructuredAnalysis.model_validate_json(raw_response)
            return ProcessedRequest.success(request, analysis, attempt)
        except (ValidationError, json.JSONDecodeError) as exc:
            validation_feedback = _validation_feedback(exc)
            last_error = "LLM output did not match the required schema"
        except LLMServiceError as exc:
            last_error = str(exc)
            if not exc.retryable:
                return ProcessedRequest.failed(request, last_error, attempt)

        if attempt < max_attempts:
            sleep(backoff_seconds * (2 ** (attempt - 1)))

    return ProcessedRequest.failed(request, last_error, max_attempts)


def process_requests(
    classifier: Classifier,
    requests: Iterable[SourceRequest],
    *,
    max_attempts: int = 3,
    on_progress: ProgressCallback | None = None,
    sleep: SleepFunction = time.sleep,
) -> list[ProcessedRequest]:
    results: list[ProcessedRequest] = []
    for request in requests:
        if on_progress:
            on_progress(request)
        results.append(
            process_request(
                classifier,
                request,
                max_attempts=max_attempts,
                sleep=sleep,
            )
        )
    return results


async def process_request_async(
    classifier: AsyncClassifier,
    request: SourceRequest,
    *,
    max_attempts: int = 3,
    sleep: AsyncSleepFunction = asyncio.sleep,
    backoff_seconds: float = 0.5,
) -> ProcessedRequest:
    if max_attempts < 1 or max_attempts > 3:
        raise ValueError("max_attempts must be between 1 and 3")

    validation_feedback: str | None = None
    last_error = "LLM processing failed"

    for attempt in range(1, max_attempts + 1):
        try:
            raw_response = await classifier.classify(request, validation_feedback)
            analysis = StructuredAnalysis.model_validate_json(raw_response)
            return ProcessedRequest.success(request, analysis, attempt)
        except (ValidationError, json.JSONDecodeError) as exc:
            validation_feedback = _validation_feedback(exc)
            last_error = "LLM output did not match the required schema"
        except LLMServiceError as exc:
            last_error = str(exc)
            if not exc.retryable:
                return ProcessedRequest.failed(request, last_error, attempt)

        if attempt < max_attempts:
            await sleep(backoff_seconds * (2 ** (attempt - 1)))

    return ProcessedRequest.failed(request, last_error, max_attempts)


async def process_requests_async(
    classifier: AsyncClassifier,
    requests: Iterable[SourceRequest],
    *,
    concurrency: int = 3,
    max_attempts: int = 3,
    on_progress: ProgressCallback | None = None,
    sleep: AsyncSleepFunction = asyncio.sleep,
) -> list[ProcessedRequest]:
    if concurrency < 1 or concurrency > 10:
        raise ValueError("concurrency must be between 1 and 10")

    semaphore = asyncio.Semaphore(concurrency)

    async def process_bounded(request: SourceRequest) -> ProcessedRequest:
        async with semaphore:
            if on_progress:
                on_progress(request)
            return await process_request_async(
                classifier,
                request,
                max_attempts=max_attempts,
                sleep=sleep,
            )

    tasks = [process_bounded(request) for request in requests]
    return list(await asyncio.gather(*tasks))


def _validation_feedback(exc: ValidationError | json.JSONDecodeError) -> str:
    if isinstance(exc, ValidationError):
        messages = []
        for issue in exc.errors(include_url=False)[:4]:
            field = ".".join(str(part) for part in issue["loc"]) or "response"
            messages.append(f"{field}: {issue['msg']}")
        return "; ".join(messages)
    return f"response: invalid JSON near character {exc.pos}"
