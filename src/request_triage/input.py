"""CSV loading and source validation."""

import csv
from pathlib import Path

from pydantic import ValidationError

from request_triage.models import SourceRequest


REQUIRED_COLUMNS = {"id", "channel", "timestamp", "raw_text"}


class InputValidationError(ValueError):
    """Raised for predictable CSV shape or row errors."""


def read_requests(path: Path) -> list[SourceRequest]:
    try:
        stream = path.open("r", encoding="utf-8-sig", newline="")
    except OSError as exc:
        raise InputValidationError(f"Cannot open input CSV: {path}") from exc

    with stream:
        reader = csv.DictReader(stream)
        fieldnames = set(reader.fieldnames or [])
        missing = sorted(REQUIRED_COLUMNS - fieldnames)
        if missing:
            raise InputValidationError(
                f"Input CSV is missing required columns: {', '.join(missing)}"
            )

        requests: list[SourceRequest] = []
        seen_ids: set[str] = set()
        for row_number, row in enumerate(reader, start=2):
            payload = {column: row.get(column) for column in REQUIRED_COLUMNS}
            if payload["raw_text"] is None:
                payload["raw_text"] = ""
            try:
                request = SourceRequest.model_validate(payload)
            except ValidationError as exc:
                issue = exc.errors(include_url=False)[0]
                field = ".".join(str(part) for part in issue["loc"])
                raise InputValidationError(
                    f"Invalid input at row {row_number}, field {field}: {issue['msg']}"
                ) from exc
            if request.id in seen_ids:
                raise InputValidationError(
                    f"Invalid input at row {row_number}: duplicate id {request.id}"
                )
            seen_ids.add(request.id)
            requests.append(request)
    return requests

