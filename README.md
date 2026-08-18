# Netpeak Request Triage

## Overview

Netpeak Request Triage is a small Python CLI that classifies free-form internal requests from Slack, Telegram, and email. It uses Google Gemini for semantic classification, validates every model response locally, and creates a complete JSON result plus an aggregate Markdown report.

## Architecture

```text
CSV input
  -> per-request Gemini call with JSON schema
  -> local Pydantic validation
  -> bounded retry/error handling
  -> output.json with success and failed envelopes
  -> report.md with successful-result aggregates
```

The LLM boundary is isolated from orchestration so unit tests use a fake classifier and never spend API quota. `clarification_questions` extends the required schema with practical questions an AI Solutions engineer can send back when a request is too vague to start.

Requests are processed asynchronously with a small bounded concurrency limit. The default is three in-flight request workflows, and output ordering still matches the CSV.

## Requirements

- Python 3.12
- A Gemini API key in `GEMINI_API_KEY`
- Docker 20.10+ only for the container workflow

The implementation uses Google's current `google-genai` SDK and defaults to the lightweight `gemini-3.1-flash-lite` model. Override the model without code changes through `GEMINI_MODEL`.

## Environment

Create a local environment file and fill in the key:

```bash
cp .env.example .env
```

PowerShell equivalent:

```powershell
Copy-Item .env.example .env
```

```dotenv
GEMINI_API_KEY=your_key_here
GEMINI_MODEL=gemini-3.1-flash-lite
```

`.env` is ignored by Git. Never commit or bake a real key into an image.

## Local installation

```bash
python -m venv .venv
```

Activate the environment on macOS/Linux:

```bash
source .venv/bin/activate
```

Or on PowerShell:

```powershell
.\.venv\Scripts\Activate.ps1
```

Install the application and test dependency:

```bash
python -m pip install -e ".[dev]"
```

## Running

Process the provided dataset with the default paths:

```bash
python -m request_triage
```

Use custom paths when needed:

```bash
python -m request_triage --input data/input_requests.csv --output-dir output
```

Control the number of concurrent Gemini requests when needed:

```bash
python -m request_triage --concurrency 3
```

The accepted range is `1` to `10`; use `1` for sequential processing when working with a restrictive quota.

If the Gemini project has a low requests-per-minute limit, pace all initial calls and retries globally while keeping async execution:

```bash
python -m request_triage --concurrency 3 --requests-per-minute 4
```

The CLI prints one short progress line per request and a final success/failure count. It exits with code `1` when one or more rows ultimately fail, while still writing every row to the artifacts. Configuration or input errors use exit code `2`.

## Docker

Build the image:

```bash
docker build -t netpeak-request-triage .
```

Run it on macOS/Linux with input mounted read-only and output persisted on the host:

```bash
docker run --rm --env-file .env \
  -v "$(pwd)/data:/app/data:ro" \
  -v "$(pwd)/output:/app/output" \
  netpeak-request-triage
```

PowerShell equivalent:

```powershell
docker run --rm --env-file .env `
  -v "${PWD}/data:/app/data:ro" `
  -v "${PWD}/output:/app/output" `
  netpeak-request-triage
```

Pass `GEMINI_API_KEY` only at runtime through `--env-file` or `-e`; it is never copied into the image.

## Tests

```bash
python -m pytest
```

Tests cover strict model constraints, nullable departments, CSV schema validation, invalid-response retries, terminal failure envelopes, aggregate statistics, clarification lists, and UTF-8 artifact generation. The Gemini boundary is faked in tests.

## Outputs

`output/output.json` contains the selected model and an ordered `results` list. Every result preserves `id`, `channel`, `timestamp`, and `raw_text`, then records:

- `status`: `success` or `failed`
- `attempts`: number of LLM attempts
- `analysis`: validated classification for successful rows, otherwise `null`
- `error`: sanitized failure message for failed rows, otherwise `null`

`output/report.md` contains total/success/failure counts, counts by category, priority, and department, clarification cases with questions, and a separate failed-processing section. Failed classifications stay in JSON and the failure section but are intentionally excluded from category, priority, and department aggregates because those values are unknown.

## Error handling

- The CSV header is checked before any API call; invalid rows and duplicate IDs fail with a concise message.
- Gemini is asked for native JSON-schema output, but Pydantic still validates the response locally and rejects extra or invalid fields.
- Invalid or malformed responses are retried with concise validation feedback, up to three total attempts.
- Rate limits, timeouts, and server/network failures use the same bounded retry policy with a small exponential delay.
- Non-retryable provider errors such as an invalid key fail the affected request immediately.
- A failed request is represented explicitly and does not discard previously processed requests.

## Limitations

### Invalid LLM output

Structured output reduces malformed responses but does not make the provider infallible. After three invalid attempts, the row is marked `failed`; the application does not invent a replacement classification.

### Large volumes

The current bounded async implementation is appropriate for the supplied 18-row dataset. At higher scale it would still need provider-aware adaptive rate limiting, durable checkpoints, and resumable processing. Gemini Batch API is a reasonable paid-tier option for large, non-urgent workloads, but it is not available on the free tier and targets completion within 24 hours.

### LLM nondeterminism

Repeated runs can differ slightly because classification is generative. A low temperature, explicit taxonomy, native JSON schema, and local validation reduce variation but cannot eliminate it.

### Token/API cost

Cost grows with request count and with the size of the prompt and source text. The classifier sends only one concise request at a time and caps output size; a larger deployment should measure token usage and enforce budgets. Exact provider pricing is intentionally not hardcoded because it changes over time.

## What I would do next

- Add adaptive rate-limit handling based on provider response headers.
- Persist checkpoints so interrupted runs can resume safely.
- Add metrics for latency, retries, failures, and token usage.
- Move taxonomy and department normalization into reviewed configuration.
- Add a human-review queue for ambiguous or high-impact requests.
- Integrate Google Sheets or Telegram only if those delivery channels become real requirements.

Async processing is implemented with bounded concurrency. Google Sheets, Telegram delivery, and provider batch jobs are intentionally not implemented; Gemini's async request API gives immediate per-row results and keeps retry handling straightforward for this dataset. Native Batch API would also require enabling paid billing, which is unnecessary for 18 rows.
