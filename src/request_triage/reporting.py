"""JSON artifact and human-readable Markdown report generation."""

import json
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

from request_triage.models import Category, Priority, ProcessedRequest, ProcessingRun


UNKNOWN_DEPARTMENT = "Unknown"


@dataclass(frozen=True)
class ReportData:
    total: int
    successful: int
    failed: int
    category_counts: dict[str, int]
    priority_counts: dict[str, int]
    department_counts: dict[str, int]
    clarification_results: list[ProcessedRequest]
    failed_results: list[ProcessedRequest]


def build_report_data(results: list[ProcessedRequest]) -> ReportData:
    successful_results = [result for result in results if result.status == "success"]
    failed_results = [result for result in results if result.status == "failed"]

    observed_categories = Counter(
        result.analysis.category.value
        for result in successful_results
        if result.analysis is not None
    )
    observed_priorities = Counter(
        result.analysis.priority.value
        for result in successful_results
        if result.analysis is not None
    )
    observed_departments = Counter(
        result.analysis.target_department or UNKNOWN_DEPARTMENT
        for result in successful_results
        if result.analysis is not None
    )

    return ReportData(
        total=len(results),
        successful=len(successful_results),
        failed=len(failed_results),
        category_counts={
            category.value: observed_categories[category.value] for category in Category
        },
        priority_counts={
            priority.value: observed_priorities[priority.value] for priority in Priority
        },
        department_counts=dict(
            sorted(observed_departments.items(), key=lambda item: (-item[1], item[0]))
        ),
        clarification_results=[
            result
            for result in successful_results
            if result.analysis is not None and result.analysis.needs_clarification
        ],
        failed_results=failed_results,
    )


def build_report(results: list[ProcessedRequest]) -> str:
    data = build_report_data(results)
    lines = [
        "# Request Triage Report",
        "",
        "## Summary",
        "",
        f"- Total requests: {data.total}",
        f"- Successful: {data.successful}",
        f"- Failed: {data.failed}",
        "",
        "Only successfully classified requests are included in category, priority, "
        "and department aggregates.",
        "",
        "## Requests by category",
        "",
        "| Category | Count |",
        "| --- | ---: |",
    ]
    lines.extend(
        f"| {_markdown_cell(category)} | {count} |"
        for category, count in data.category_counts.items()
    )

    lines.extend(
        [
            "",
            "## Requests by priority",
            "",
            "| Priority | Count |",
            "| --- | ---: |",
        ]
    )
    lines.extend(
        f"| {priority} | {count} |"
        for priority, count in data.priority_counts.items()
    )

    lines.extend(
        [
            "",
            "## Requests by department",
            "",
            "| Department | Count |",
            "| --- | ---: |",
        ]
    )
    if data.department_counts:
        lines.extend(
            f"| {_markdown_cell(department)} | {count} |"
            for department, count in data.department_counts.items()
        )
    else:
        lines.append("No successfully classified requests.")

    lines.extend(["", "## Requests requiring clarification", ""])
    if data.clarification_results:
        for result in data.clarification_results:
            analysis = result.analysis
            if analysis is None:
                continue
            lines.extend(
                [
                    f"### {_markdown_text(result.id)}",
                    "",
                    f"{_markdown_text(analysis.short_summary)}",
                    "",
                ]
            )
            lines.extend(
                f"- {_markdown_text(question)}"
                for question in analysis.clarification_questions
            )
            lines.append("")
    else:
        lines.extend(["None.", ""])

    lines.extend(["## Failed processing", ""])
    if data.failed_results:
        lines.extend(
            f"- **{_markdown_text(result.id)}**: {_markdown_text(result.error or 'Unknown error')}"
            for result in data.failed_results
        )
    else:
        lines.append("None.")

    return "\n".join(lines).rstrip() + "\n"


def write_outputs(
    output_dir: Path, model: str, results: list[ProcessedRequest]
) -> tuple[Path, Path]:
    output_dir.mkdir(parents=True, exist_ok=True)
    json_path = output_dir / "output.json"
    report_path = output_dir / "report.md"

    run = ProcessingRun(model=model, results=results)
    json_path.write_text(
        json.dumps(run.model_dump(mode="json"), ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    report_path.write_text(build_report(results), encoding="utf-8")
    return json_path, report_path


def _markdown_cell(value: str) -> str:
    return _markdown_text(value).replace("|", "\\|")


def _markdown_text(value: str) -> str:
    return " ".join(value.split())
