"""Command-line entry point."""

import argparse
import sys
from pathlib import Path

from request_triage.config import ConfigurationError, load_settings
from request_triage.input import InputValidationError, read_requests
from request_triage.llm import GeminiClassifier
from request_triage.models import SourceRequest
from request_triage.pipeline import process_requests
from request_triage.reporting import write_outputs


DEFAULT_INPUT = Path("data/input_requests.csv")
DEFAULT_OUTPUT_DIR = Path("output")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Classify internal requests with Gemini and generate a report."
    )
    parser.add_argument(
        "--input",
        type=Path,
        default=DEFAULT_INPUT,
        help=f"input CSV path (default: {DEFAULT_INPUT})",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=DEFAULT_OUTPUT_DIR,
        help=f"output directory (default: {DEFAULT_OUTPUT_DIR})",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        settings = load_settings()
        requests = read_requests(args.input)
    except (ConfigurationError, InputValidationError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2

    try:
        with GeminiClassifier(settings.api_key, settings.model) as classifier:
            results = process_requests(
                classifier,
                requests,
                max_attempts=settings.max_attempts,
                on_progress=_show_progress,
            )
        json_path, report_path = write_outputs(args.output_dir, settings.model, results)
    except OSError as exc:
        print(f"Error: cannot write output files: {exc}", file=sys.stderr)
        return 2

    successful = sum(result.status == "success" for result in results)
    failed = len(results) - successful
    print(f"Completed: {successful} successful, {failed} failed")
    print(f"JSON: {json_path}")
    print(f"Report: {report_path}")
    return 1 if failed else 0


def _show_progress(request: SourceRequest) -> None:
    print(f"Processing {request.id}...")
