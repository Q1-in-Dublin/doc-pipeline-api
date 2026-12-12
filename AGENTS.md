# AGENTS.md

Instructions for AI coding agents (Claude Code, Codex and others) working in this repository. Human-facing documentation is in `README.md`.

## Project

`custody-report-service` is a FastAPI service that ingests custodian holdings reports (CSV in several custodian-specific layouts), validates every row, loads them idempotently into PostgreSQL, stores the original file in S3-compatible object storage (MinIO), and serves holdings through a REST API.

Stack: Python 3.12, uv, FastAPI, Pydantic v2, SQLAlchemy 2 (`text()` queries, no ORM models), Alembic, PostgreSQL 17, MinIO via boto3, pandas (for normalization only), pytest, ruff.

## Commands

```bash
uv sync                                    # install dependencies
uv run ruff check .                        # lint (CI fails on any error)
uv run ruff format .                       # format (CI runs --check)
uv run pytest                              # unit tests; integration tests skip without TEST_DATABASE_URL
TEST_DATABASE_URL=... uv run pytest tests/integration -v
uv run alembic upgrade head                # build or update the schema
uv run alembic revision -m "..."           # new migration
docker compose up -d --build               # db, storage, migrate, api
```

Before finishing any change: `ruff check`, `ruff format`, and `pytest` must pass.

## Layout

```
src/custody_report_service/
  routers/        HTTP only
  services/       business rules, orchestration, transactions
  repositories/   SQL only
  api.py          app, lifespan, exception handlers
  errors.py       domain exceptions with a stable `code`
  schemas.py      Pydantic response models
  formats.py      custodian CSV layouts (CustodianFormat)
  normalize.py    custodian layout <-> canonical rows (pandas)
  models.py       Holding dataclass and row validation
  storage.py      object storage (boto3)
migrations/       Alembic; the baseline creates the full base schema
tests/            unit tests (no database)
tests/integration real PostgreSQL, transaction rollback per test
```

## Architecture rules

- **Routers** handle HTTP: parameters, status codes, reading the upload. No SQL, no business rules.
- **Services** decide: validation flow, deduplication, conflicts. Services raise domain exceptions from `errors.py`, never `HTTPException`. Services return facts (for example `created: bool`); routers map them to status codes.
- **Repositories** run SQL with `sqlalchemy.text()` and `:name` bind parameters. Repositories never call `commit()`; the service owns the transaction.
- One transaction per use case. If two writes must succeed together, call the non-committing helper (for example `_load_holdings`) and commit once.
- Settings come from environment variables via `get_settings()` (prefix `DOC_`). Required connection settings have no defaults: missing config must fail at startup.

## Data rules

- Money and quantities are `Decimal`, built from strings. Never `float`. In pandas, read every column with `dtype=str` and `keep_default_na=False`.
- Dates are ISO 8601 (`date.fromisoformat`). Custodian-specific date formats are converted in `normalize.py` only.
- Row validity is decided in one place: `Holding.from_row`. Normalizers reshape data; they do not validate.
- Uploads are deduplicated by the SHA-256 of the content, not the filename. Same content under a different custodian is a `409`.

## SQL and migrations

- Never build SQL with f-strings or string concatenation. Use bind parameters.
- Inside `text()`, use `CAST(x AS type)`, not `::type` (it clashes with `:name` parameters).
- Every schema change is a new Alembic revision. Never edit a migration that has been merged to `main`.
- `downgrade()` must undo exactly what `upgrade()` did (`add_column` <-> `drop_column`, never `drop_table`). Check with `downgrade -1` then `upgrade head`.
- Adding a column to a table with rows: add it nullable, backfill, then `SET NOT NULL` (expand, migrate, contract).
- Keep constraint names stable; migrations refer to them by name.

## Errors and API

- Error body: `{"error": {"code": "...", "message": "...", "details": [...]}}`.
- Status codes: `404` not found, `409` conflict, `415` unsupported file type, `422` invalid input (including malformed files), `500` only for server bugs.
- `500` responses never include exception text. Log with `logger.exception`.
- `code` values are a public contract. Do not rename them.
- Response models (`schemas.py`) define what leaves the API. Add new fields there; define each model once.

## Tests

- Unit tests (`tests/`) stub the service layer with `monkeypatch` and need no database.
- Integration tests (`tests/integration/`) use the `client` fixture: one connection per test, an outer transaction rolled back at the end, and `join_transaction_mode="create_savepoint"` so service commits stay inside it. Do not add `TRUNCATE` per test.
- Assert values, not representations: compare amounts as `Decimal`, not strings.
- Test the one thing under test and vary everything else (for example a different filename when testing content-based deduplication).
- Error responses are asserted by `error.code`, not by exception class name.

## Security

- Never commit `.env` or real credentials. `.env.example` holds placeholders only.
- CI credentials come from GitHub Actions secrets.
- Do not log or print secrets, connection URLs with passwords, or file contents.
- The Docker image must not contain `.env` (see `.dockerignore`) and runs as a non-root user.

## Git and pull requests

- Branch names: `feat/`, `fix/`, `refactor/`, `test/`, `docs/`, `ci/`.
- Commit and PR titles follow `type: summary` (Conventional Commits). PRs are squash-merged, so the PR title becomes the commit message on `main`.
- PR descriptions are in English with Summary, Changes, Design notes, Known limitations, How to test.
