import json
from pathlib import Path

from request_triage.models import ProcessedRequest, SourceRequest, StructuredAnalysis
from request_triage.reporting import build_report, build_report_data, write_outputs


def source(request_id: str) -> SourceRequest:
    return SourceRequest(
        id=request_id,
        channel="Slack",
        timestamp="2026-06-08 09:14",
        raw_text="Тестовий запит",
    )


def analysis(
    *,
    category: str = "автоматизація",
    priority: str = "medium",
    department: str | None = "Маркетинг",
    clarify: bool = False,
) -> StructuredAnalysis:
    return StructuredAnalysis.model_validate(
        {
            "category": category,
            "target_department": department,
            "priority": priority,
            "short_summary": "Короткий опис запиту.",
            "requested_actions": ["Виконати дію"],
            "needs_clarification": clarify,
            "clarification_questions": ["Який результат потрібен?"] if clarify else [],
        }
    )


def sample_results() -> list[ProcessedRequest]:
    return [
        ProcessedRequest.success(source("REQ-001"), analysis(), 1),
        ProcessedRequest.success(
            source("REQ-002"),
            analysis(
                category="питання/консультація",
                priority="low",
                department=None,
                clarify=True,
            ),
            2,
        ),
        ProcessedRequest.failed(source("REQ-003"), "Provider unavailable", 3),
    ]


def test_aggregates_exclude_failed_results() -> None:
    data = build_report_data(sample_results())

    assert data.total == 3
    assert data.successful == 2
    assert data.failed == 1
    assert data.category_counts["автоматизація"] == 1
    assert data.category_counts["питання/консультація"] == 1
    assert sum(data.category_counts.values()) == 2
    assert data.priority_counts == {"low": 1, "medium": 1, "high": 0}
    assert data.department_counts == {"Маркетинг": 1, "Unknown": 1}


def test_report_lists_clarifications_and_failures() -> None:
    report = build_report(sample_results())

    assert "## Requests requiring clarification" in report
    assert "### REQ-002" in report
    assert "Який результат потрібен?" in report
    assert "## Failed processing" in report
    assert "REQ-003" in report


def test_write_outputs_creates_readable_utf8_artifacts(tmp_path: Path) -> None:
    json_path, report_path = write_outputs(
        tmp_path, "gemini-test", sample_results()
    )

    payload = json.loads(json_path.read_text(encoding="utf-8"))
    assert payload["model"] == "gemini-test"
    assert [item["id"] for item in payload["results"]] == [
        "REQ-001",
        "REQ-002",
        "REQ-003",
    ]
    assert "Короткий опис запиту" in json_path.read_text(encoding="utf-8")
    assert report_path.read_text(encoding="utf-8").startswith(
        "# Request Triage Report"
    )
