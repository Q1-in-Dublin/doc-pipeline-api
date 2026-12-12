# custody-report-service

A Python backend service that ingests custodian holdings reports, validates every row, stores them idempotently in PostgreSQL and serves them through a REST API. Bad rows are never silently dropped: each one is skipped with a line number and a reason.

> Status: **Module 3 of 6 in progress** — REST API (FastAPI, SQLAlchemy, Alembic) with CSV upload, pagination and a consistent error format. Async processing, LLM extraction and AWS deployment are next (see [Roadmap](#roadmap)).

## Why

Investment operations teams receive holdings reports from several custodians, each in its own layout and file type. Turning them into one consistent dataset is often manual, and a single malformed row (a missing price, a broken ISIN, a thousands separator) can either crash a script or silently corrupt a total.

This project generalises that problem: every row is validated, bad rows are skipped and logged with the reason, and every run can be checked against a known ground truth.

## What works now

- **Validation** — ISIN format and check digit (Luhn), ISO valuation dates, numeric fields, `nan`/`inf`, non-positive prices, missing columns and short CSV rows. Invalid rows raise a single error type and are skipped with a warning.
- **Exact money arithmetic** — quantities, prices and totals use `Decimal`, end to end from CSV to PostgreSQL `NUMERIC`.
- **Synthetic data generator** — deterministic (same seed → same files), with a configurable share of rows corrupted in five different ways.
- **Ground truth** — `truth.json` with per-custodian totals and the exact line numbers that must be skipped.
- **Report writers** — Excel (one sheet per custodian plus a summary) and PDF (one section per custodian with totals).
- **CLI** — `generate` and `report` commands.
- **PostgreSQL load** — holdings are upserted in one transaction on `(custodian_id, isin, valuation_date)`. Loading the same file again changes nothing; a corrected file for the same date replaces the old values.
- **Database rules** — NOT NULL, CHECK and foreign-key constraints mirror the Python validation, custodians are normalised into their own table, and every schema change is a separate migration file.

An end-to-end test generates a 100-row CSV with 20% corrupted rows, runs the pipeline on it, and checks that the totals and skipped lines match `truth.json` exactly.

## Quick start

Requires Python 3.12+, [uv](https://docs.astral.sh/uv/) and Docker (for the database).

```bash
git clone https://github.com/Q1-in-Dublin/custody-report-service.git
cd custody-report-service
uv sync
cp .env.example .env

# Generate a synthetic dataset: CSV with injected errors, ground truth, Excel and PDF
uv run custody-report generate --rows 50 --seed 42 --errors 0.1 --out-dir out

# Build a report from any holdings CSV
uv run custody-report report out/holdings.csv --format pdf --out out/from-csv.pdf
```

### Run the service with Docker Compose

PostgreSQL 17, MinIO and the API all run in Docker. Set `POSTGRES_PASSWORD`, `MINIO_ROOT_*` and `DOC_STORAGE_*` in `.env`, then:

```bash
docker compose up -d --build
curl http://127.0.0.1:8000/health    # {"status":"ok"}
```

Compose starts the services in order:

| Service   | Role                                                                                      |
| --------- | ----------------------------------------------------------------------------------------- |
| `db`      | PostgreSQL; a healthcheck (`pg_isready`) marks it ready                                   |
| `storage` | MinIO (S3-compatible object storage); console at http://127.0.0.1:9001                    |
| `migrate` | Runs `alembic upgrade head` once the database is healthy, then exits                      |
| `api`     | FastAPI on port 8000; starts only after `migrate` exits successfully. Docs at `/docs`     |

Inside the Compose network the API reaches the database at `db:5432` and MinIO at `storage:9000`; `compose.yaml` overrides `DOC_DATABASE_URL` and `DOC_STORAGE_ENDPOINT` for the containers, so `.env` keeps the `localhost` values used when running on the host.

The schema is built entirely by Alembic: the baseline migration creates `fx_rates`, `custodians` and `holdings` with their constraints and seed data, and later migrations add the `valuation_date` index and the `documents` table.

Load a seeded synthetic dataset (safe to run repeatedly):

```bash
uv run python -m custody_report_service.db
```

To start from scratch:

```bash
docker compose down -v   # deletes the database and object storage volumes
docker compose up -d --build
```

### Run the API on the host (development)

```bash
docker compose up -d db storage
uv run alembic upgrade head
uv run uvicorn custody_report_service.api:app --reload
```

## Development

```bash
uv run pytest          # 81 unit tests; 11 integration tests skipped without TEST_DATABASE_URL
uv run ruff check .
uv run ruff format --check .
```

### Integration tests

Integration tests run the full request path (router → service → repository → PostgreSQL) against a separate `docpipeline_test` database. Object storage is stubbed. They are skipped when `TEST_DATABASE_URL` is not set.

One-time setup:

```bash
docker compose exec db createdb -U postgres docpipeline_test
export TEST_DB_URL=$(grep '^DOC_DATABASE_URL=' .env | cut -d= -f2- | sed 's#/docpipeline$#/docpipeline_test#')
DOC_DATABASE_URL=$TEST_DB_URL uv run alembic upgrade head
```

Run:

```bash
TEST_DATABASE_URL=$TEST_DB_URL pytest tests/integration -v
```

## Roadmap

| Module | Adds                                                                                     |
| ------ | ---------------------------------------------------------------------------------------- |
| 1 ✅   | Synthetic report generator, validation, Excel/PDF writers, CLI                           |
| 2 ✅   | Load reports into PostgreSQL without duplicates                                          |
| 3      | FastAPI upload API, SQLAlchemy and Alembic migrations, object storage, CI                |
| 4      | Async processing, idempotency, webhooks, API keys, caching                               |
| 5      | LLM extraction from PDFs, validation rules, accuracy evaluation against the ground truth |
| 6      | AWS deployment with Terraform, logging and metrics                                       |
