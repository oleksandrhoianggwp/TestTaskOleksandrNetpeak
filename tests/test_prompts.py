from request_triage.models import SourceRequest
from request_triage.prompts import build_request_prompt


def test_transport_channel_is_not_sent_as_a_solution_requirement() -> None:
    request = SourceRequest(
        id="REQ-001",
        channel="DO_NOT_INFER_THIS_PLATFORM",
        timestamp="2026-06-08 09:14",
        raw_text="Потрібен бот.",
    )

    prompt = build_request_prompt(request)

    assert "DO_NOT_INFER_THIS_PLATFORM" not in prompt
    assert "Потрібен бот." in prompt
    assert request.timestamp in prompt


def test_validation_feedback_is_included_on_retry() -> None:
    request = SourceRequest(
        id="REQ-001",
        channel="Slack",
        timestamp="2026-06-08 09:14",
        raw_text="Потрібен бот.",
    )

    prompt = build_request_prompt(request, "category: invalid value")

    assert "category: invalid value" in prompt
