# Fraud Decision Agents

Synthetic-data research/demo project for explainable fraud investigation. It is not
intended for real financial transactions.

## Backend quick start

Requirements: Python 3.12 or 3.13 and [uv](https://docs.astral.sh/uv/).

```bash
uv sync --all-groups
cp .env.example .env  # optional; defaults work without this file
uv run uvicorn app.main:app --reload
```

The API is available at `http://127.0.0.1:8000`. `/health` reports process
liveness; `/ready` reports application readiness. Readiness does not check database
connectivity yet. API documentation is at `/docs`.

Run quality checks:

```bash
uv run pytest
uv run ruff check .
uv run ruff format --check .
uv run mypy
```

## Configuration

Settings are read from environment variables, with optional `.env` loading. See
[.env.example](.env.example). Local SQLite is the default database URL; PostgreSQL
can be selected with `DATABASE_URL` when the database layer is added. Never commit
`.env` or real credentials.
