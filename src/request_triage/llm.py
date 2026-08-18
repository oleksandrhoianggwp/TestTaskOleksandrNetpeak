"""Gemini boundary for structured request classification."""

from typing import Protocol

import httpx
from google import genai
from google.genai import errors, types

from request_triage.models import SourceRequest, StructuredAnalysis
from request_triage.prompts import CLASSIFIER_INSTRUCTION, build_request_prompt


TRANSIENT_STATUS_CODES = {408, 429, 500, 502, 503, 504}


class LLMServiceError(RuntimeError):
    def __init__(self, message: str, *, retryable: bool) -> None:
        super().__init__(message)
        self.retryable = retryable


class Classifier(Protocol):
    def classify(
        self, request: SourceRequest, validation_feedback: str | None = None
    ) -> str: ...


class AsyncClassifier(Protocol):
    async def classify(
        self, request: SourceRequest, validation_feedback: str | None = None
    ) -> str: ...


class GeminiClassifier:
    """Small synchronous Gemini adapter; orchestration stays provider-independent."""

    def __init__(self, api_key: str, model: str) -> None:
        self.model = model
        self._client = genai.Client(api_key=api_key)

    def classify(
        self, request: SourceRequest, validation_feedback: str | None = None
    ) -> str:
        try:
            response = self._client.models.generate_content(
                model=self.model,
                contents=build_request_prompt(request, validation_feedback),
                config=types.GenerateContentConfig(
                    system_instruction=CLASSIFIER_INSTRUCTION,
                    temperature=0.1,
                    automatic_function_calling=types.AutomaticFunctionCallingConfig(
                        disable=True
                    ),
                    max_output_tokens=1024,
                    response_mime_type="application/json",
                    response_json_schema=StructuredAnalysis.model_json_schema(),
                ),
            )
        except errors.APIError as exc:
            status_code = exc.code or 0
            message = _compact_error(exc.message or "unknown provider error")
            raise LLMServiceError(
                f"Gemini API error (HTTP {status_code}): {message}",
                retryable=status_code in TRANSIENT_STATUS_CODES,
            ) from exc
        except (httpx.TimeoutException, httpx.NetworkError) as exc:
            raise LLMServiceError(
                "Gemini network request failed or timed out", retryable=True
            ) from exc

        if not response.text or not response.text.strip():
            raise LLMServiceError("Gemini returned an empty response", retryable=True)
        return response.text

    def close(self) -> None:
        self._client.close()

    def __enter__(self) -> "GeminiClassifier":
        return self

    def __exit__(self, *args: object) -> None:
        self.close()


class AsyncGeminiClassifier:
    """Asynchronous Gemini adapter used by the bounded-concurrency CLI."""

    def __init__(self, api_key: str, model: str) -> None:
        self.model = model
        self._client = genai.Client(api_key=api_key)
        self._async_client = self._client.aio

    async def classify(
        self, request: SourceRequest, validation_feedback: str | None = None
    ) -> str:
        try:
            response = await self._async_client.models.generate_content(
                model=self.model,
                contents=build_request_prompt(request, validation_feedback),
                config=types.GenerateContentConfig(
                    system_instruction=CLASSIFIER_INSTRUCTION,
                    temperature=0.1,
                    automatic_function_calling=types.AutomaticFunctionCallingConfig(
                        disable=True
                    ),
                    max_output_tokens=1024,
                    response_mime_type="application/json",
                    response_json_schema=StructuredAnalysis.model_json_schema(),
                ),
            )
        except errors.APIError as exc:
            status_code = exc.code or 0
            message = _compact_error(exc.message or "unknown provider error")
            raise LLMServiceError(
                f"Gemini API error (HTTP {status_code}): {message}",
                retryable=status_code in TRANSIENT_STATUS_CODES,
            ) from exc
        except (httpx.TimeoutException, httpx.NetworkError) as exc:
            raise LLMServiceError(
                "Gemini network request failed or timed out", retryable=True
            ) from exc

        if not response.text or not response.text.strip():
            raise LLMServiceError("Gemini returned an empty response", retryable=True)
        return response.text

    async def close(self) -> None:
        await self._async_client.aclose()
        self._client.close()

    async def __aenter__(self) -> "AsyncGeminiClassifier":
        return self

    async def __aexit__(self, *args: object) -> None:
        await self.close()


def _compact_error(message: str, limit: int = 240) -> str:
    compact = " ".join(message.split())
    return compact if len(compact) <= limit else f"{compact[: limit - 3]}..."
