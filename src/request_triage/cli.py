"""Command-line entry point."""

import argparse
import asyncio
import sys
from pathlib import Path

from request_triage.config import ConfigurationError, load_settings
from request_triage.input import InputValidationError, read_requests
from request_triage.llm import AsyncGeminiClassifier
from request_triage.models import SourceRequest
from request_triage.pipeline import process_requests_async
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
    parser.add_argument(
        "--concurrency",
        type=_bounded_concurrency,
        default=3,
        help="maximum concurrent Gemini requests, 1-10 (default: 3)",
    )
    parser.add_argument(
        "--requests-per-minute",
        type=_positive_integer,
        default=None,
        help="optional global API attempt rate cap",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    return asyncio.run(_run(args))


async def _run(args: argparse.Namespace) -> int:
    try:
        settings = load_settings()
        requests = read_requests(args.input)
    except (ConfigurationError, InputValidationError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2

    try:
        async with AsyncGeminiClassifier(settings.api_key, settings.model) as classifier:
            results = await process_requests_async(
                classifier,
                requests,
                concurrency=args.concurrency,
                requests_per_minute=args.requests_per_minute,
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


def _bounded_concurrency(value: str) -> int:
    try:
        concurrency = int(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError("concurrency must be an integer") from exc
    if concurrency < 1 or concurrency > 10:
        raise argparse.ArgumentTypeError("concurrency must be between 1 and 10")
    return concurrency


def _positive_integer(value: str) -> int:
    try:
        number = int(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError("value must be an integer") from exc
    if number < 1:
        raise argparse.ArgumentTypeError("value must be positive")
    return number
