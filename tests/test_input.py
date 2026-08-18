from pathlib import Path

import pytest

from request_triage.input import InputValidationError, read_requests


def test_missing_required_columns_fail_clearly(tmp_path: Path) -> None:
    csv_path = tmp_path / "missing.csv"
    csv_path.write_text("id,raw_text\nREQ-001,Hello\n", encoding="utf-8")

    with pytest.raises(InputValidationError, match="channel, timestamp"):
        read_requests(csv_path)


def test_header_only_csv_is_valid_empty_input(tmp_path: Path) -> None:
    csv_path = tmp_path / "empty.csv"
    csv_path.write_text("id,channel,timestamp,raw_text\n", encoding="utf-8")

    assert read_requests(csv_path) == []


def test_empty_raw_text_is_preserved(tmp_path: Path) -> None:
    csv_path = tmp_path / "empty-text.csv"
    csv_path.write_text(
        "id,channel,timestamp,raw_text\nREQ-001,Slack,2026-06-08 09:14,\n",
        encoding="utf-8",
    )

    assert read_requests(csv_path)[0].raw_text == ""

