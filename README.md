# Equity Intelligence backend

Source-backed equity research and a manual USD portfolio ledger for a fixed, survivor-selected 20-company watchlist. **All current policy signals are WAIT. No model or investment policy is approved.** No brokerage, automated execution or frontend is included.

The continuation collected 88,242 SEC statement facts, 1,061 directly reconciled fiscal quarters, 227,369 accepted macro vintage rows and 22,623 news/company associations. Verified SEC filing metadata is distinguished from unverified event narratives. Research compares seven engines, eight matched feature arms and 7/30/90-session horizons. Read [enhanced model evaluation](docs/enhanced-model-evaluation.md), [research results](docs/research-experiment-results.md) and [requirement status](docs/requirements-traceability.md).

Python 3.12, PostgreSQL 16, Polars/Parquet, bounded DuckDB and FastAPI. Analytics use at most two configured threads and 2 GB managed memory, with a single heavy-job lease. Original historical data is immutable and excluded from Git. Model pickle artifacts are trusted local files only, hash-verified before loading.

## Local operation

```sh
uv sync --locked
uv run python scripts/bootstrap_env.py
# Configure provider keys/contact privately in the ignored .env.
uv run alembic upgrade head
uv run uvicorn equity.api.app:app --host 127.0.0.1 --port 8000 --no-access-log
uv run equity worker
```

Local mode uses one owner token. Shared deployments must use `EQUITY_AUTH_MODE=accounts`, explicit CORS origins and HTTPS termination. Bootstrap an operator with `uv run equity create-user operator --admin`; the password is prompted privately. Registration defaults off. Account mode never accepts the legacy local bearer token. See [security](docs/security.md) and [deployment](docs/deployment.md).

## Verification

```sh
uv run ruff check src tests scripts migrations
uv run ruff format --check src tests scripts migrations
uv run mypy src/equity
uv run python -m compileall -q src tests scripts migrations
uv run pytest
uv run equity export-openapi
uv run python scripts/audit_dependencies.py
uv run python scripts/security_check.py
```

Set `TEST_DATABASE_URL` to a **disposable** PostgreSQL database. The fixture creates its own schema and verifies explicit Alembic migrations. Set `TEST_BACKUP_CONTAINER` to its Docker container for the actual encrypted restore test. Optional boosting smoke tests require `uv sync --locked --extra boosting`; on this M2 the documented OpenMP runtime environment must be supplied (`uv run --env-file var/ml-runtime.env pytest`). NLP is optional, pinned and hash-verified; it is excluded from the default API image.

Latest local executed suite: **113 passed, zero skipped**, including actual encrypted restore and account isolation; 69% overall coverage. Live provider and API receipts are under `docs/reports`. Docker/CI receipts are reported separately; do not infer runtime acceptance from a YAML parse. The final acceptance document distinguishes implemented software from unapproved empirical models.

[Frontend contracts](docs/frontend-integration.md) · [OpenAPI](contracts/openapi.json) · [Architecture](docs/architecture.md) · [Progress and actual checks](docs/progress.md) · [Backup/recovery](docs/backup-and-recovery.md)
