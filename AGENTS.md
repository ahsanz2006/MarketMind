# Engineering rules

- Python 3.12; run `uv sync --locked` and `uv run pytest`.
- Backend only. The owner implements the frontend. Keep OpenAPI contracts current.
- Never alter original files under Data/raw (case-insensitive macOS also resolves data/raw).
- Never collect a multi-gigabyte CSV. Polars lazy scans, DuckDB spilling, or bounded chunks only.
- Cap analytics at 2 GB, 2 threads; one heavy job at a time on the 16 GB M2.
- UTC timestamps, XNYS sessions, Decimal ledger arithmetic. Monetary API fields are strings.
- Fit transforms on training only. Purge labels across time boundaries; lock final holdout.
- Fixed watchlists are survivor-selected. Never claim survivorship bias is eliminated without membership/delisting data.
- Archive timestamps are publication proxies, never historical observed_at. Preserve restatements/vintages.
- Signals abstain when stale, missing, unapproved or insufficiently validated; no brokerage/execution code.
- Model files are trusted local artifacts only. Verify hashes before deserialization.
- No secrets in logs, fixtures, docs or Git. Do not log provider URLs with query credentials.
- Schema changes require explicit Alembic migrations; no application-startup create_all.
- Record actual checks and limitations in docs/progress.md after each work package.
- No fabricated prices, earnings, performance or test results. Synthetic fixtures must be labeled.
- Use `ruff check`, `ruff format --check`, `mypy`, unit/contract tests and disposable PostgreSQL integration tests for relevant changes.

## Continuation safeguards

- Alembic head is `0005_accounts`; account mode never falls back to the local owner token. Preserve owner isolation and refresh replay revocation in future changes.
- `research-v2-frozen-selection.json` and final holdout claim files record an already evaluated final period. Never rerun final selection/tune against it; new objectives require future holdout evidence.
- New snapshot API pages must keep source version, cutoff and pagination consistent. Unknown values remain null/unavailable.
- Actual backup integration requires TEST_BACKUP_CONTAINER and a disposable TEST_DATABASE_URL. Never restore over an existing working database; preserve the 128 MiB bounded encryption guard.
- On this M2, optional boosting checks require the ignored var/ml-runtime.env OpenMP configuration. Record failures and corrected reruns accurately.
