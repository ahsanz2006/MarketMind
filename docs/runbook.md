# Local operations and frontend integration

Completion audit: apply migration `0004_watchlists_valuations` explicitly before using new watchlist,
NAV history or performance endpoints. Read api-contract.md for monetary string responses and durable
transaction sequences. `/ready` now requires the expected Alembic revision, not just a reachable DB.
No original raw file or existing ledger needs to be replaced.

Mac uv note: the audit observed that uv launches strip a shell DYLD_LIBRARY_PATH. For optional
boosting tests through uv, write the absolute project `.venv/lib/python3.12/site-packages/torch/lib`
path as `DYLD_LIBRARY_PATH=...` in ignored `var/ml-runtime.env`, then use
`uv run --extra boosting --extra nlp --env-file var/ml-runtime.env pytest` with a disposable
TEST_DATABASE_URL. Keep numerical thread limits at two. Direct `.venv/bin/pytest` can use the shell
environment from dev-env.sh. The final check receipt records the actual tested invocation.

Recorded NAV is explicit: POST `/v1/portfolios/{id}/valuations` captures complete current marks;
GET that route reads history, and GET `/performance` evaluates the latest bounded recorded period.
These calls do not backfill missing history or install a capture schedule. Backdated ledger additions
invalidate affected records; reconcile them before interpreting returns. Exact flow-time TWR and FX
remain unavailable; Modified Dietz is labeled approximate.

## Setup

Install uv and Docker Desktop (or compatible engine), then `uv python install 3.12` and
`uv sync --locked`. `python3 scripts/bootstrap_env.py` creates a mode-0600 .env with generated credentials,
without printing them. It refuses to overwrite an existing file. Set SEC User-Agent and optional
Finnhub/FRED keys locally. `uv sync --locked --extra boosting` adds XGBoost/LightGBM;
`uv sync --locked --extra nlp` adds CPU PyTorch/Transformers. On macOS boosting may need libomp.
The default container deliberately excludes large NLP libraries; use host CLI or a separately validated
worker image for NLP. Keep one heavy workload active at a time.

## Database and API

```
docker compose up -d db
docker compose run --rm migrate
docker compose up -d api
```

For host API, use `uv run alembic upgrade head`, then
`uv run uvicorn equity.api.app:app --host 127.0.0.1 --port 8000 --no-access-log`.
The local API token comes from .env; keep it server-side in your future Next.js backend-for-frontend.
Use `Authorization: Bearer <local secret>`. API docs: http://127.0.0.1:8000/docs.
`/health` is liveness only; authenticated `/ready` checks DB, current prices and current signals. Historical
archives are expected to fail live readiness. Do not disable stale checks to make readiness green.
Migrations are explicit and never run automatically on API startup.

## Historical pipeline with supplied data

```
uv run equity profile
uv run equity import-prices AAPL,MSFT,AMZN,GOOGL,JPM,V,WMT,JNJ,PG,KO,PEP,COST,HD,XOM,CVX,IBM,CSCO,SPY
uv run equity import-news AAPL,MSFT,NVDA,AMZN,GOOGL,META,JPM,V,WMT,JNJ,PG,KO,PEP,COST,HD,UNH,XOM,CVX,IBM,CSCO
uv run equity features AAPL,MSFT,AMZN,JPM,V,WMT,JNJ,KO,PEP,COST,XOM,CVX,IBM,SPY
uv run equity train --calibration-start 2019-01-01 --test-start 2021-01-01
uv run equity backtest <model_id>
```

These are current survivor-selected research symbols, not historical index constituents. Do not add
missing securities under old ticker aliases without a verified security master. Feature and label horizons
are sessions, not calendar days. Candidate training does not activate signals or approve an investment policy.
No live model output can be created from stale 2023 archives.

## News, fundamentals and enhanced models

```
uv run equity ingest-sec AAPL,MSFT
uv run equity ingest-macro CPIAUCSL,UNRATE,DGS10 --vintage 2020-06-01
uv run equity ingest-news AAPL,MSFT --start 2026-12-01 --end 2026-12-06
uv run equity score-news --allow-download --max-articles 100
uv run equity enhance-features --financials --macro --news
uv run equity ablation research-groups.json --calibration-start 2017-01-01 --test-start 2019-01-01
```

`score-news` defaults to cached-only weights; the explicit download flag permits fetching the pinned
model revision. Partial scoring is a smoke test, not a full sentiment dataset. Macro vintages are fetched
one as-of date at a time; repeat for predeclared vintage dates to construct history. Enhanced models
require adequate matched coverage and an untouched holdout within that coverage. The supplied news
ends in 2020, so the price-only 2021 holdout cannot test a news ablation. Never fill missing news with zero
sentiment or latest economic revisions. `train-earnings` accepts a reconciled Parquet table with symbol,
fiscal_index, first_release_at, metric_first_reported and explicit feature columns. Supplied raw datasets
have no financial statements; fiscal calendars and first-release outcomes must be acquired/reconciled first.

## Scheduling and monitoring

Use cron/launchd or an external scheduler to call the explicit CLI; do not start a scheduler in each API
worker. `equity refresh --start 2010-01-01 --symbols AAPL,MSFT,SPY` records a durable run and acquires a
single-host heavy-work lease, fetches immutable raw histories, validates completed sessions and rebuilds
features. Run `equity predict <model_id>` after a current feature build; outputs remain WAIT until external
policy approval exists. Run `equity monitor` after marks or ledger changes; stale data and concentration
alerts use portfolio/date/code dedupe keys. No messages are sent outside this database.

News/FRED/SEC commands can be invoked independently. Respect free entitlements before choosing polling
cadence; a conservative persistent local budget is enforced. SEC uses 0.3 second spacing, below its
published aggregate ceiling. Multi-host collectors need central quotas. Network/auth/schema failures leave
prior accepted snapshots intact. Empty feeds retain uncertainty. A crash releases filesystem locks;
subsequent leased jobs mark old running records abandoned after two hours. Job error history records
error categories without payloads/credential-bearing exception strings.

## Backups and recovery

Back up PostgreSQL with `pg_dump --format=custom` using a protected PGPASSFILE, and encrypt output.
Record the Alembic revision, snapshot pointers/manifests, dependency lock and model hashes with backups.
Test restore into a fresh disposable DB with `pg_restore --exit-on-error`, then compare ledger counts,
per-portfolio reconciliations and ownership. Do not reset volumes to apply migrations.
Rollback a dataset by atomically replacing its current.json with a previously verified snapshot ID while
workers are stopped. Never modify accepted snapshot files. Model candidates are immutable; no active
investment-policy pointer is shipped. Preserve source files and quarantine reports for investigations.
Host-generated Data/var mount permissions must permit container UID 10001 writes for worker runs;
review ownership for your Docker engine rather than making private ledgers world-readable.

## Verification

```
uv run ruff check src tests scripts migrations
uv run ruff format --check src tests scripts migrations
uv run mypy src/equity
TEST_DATABASE_URL=<disposable-postgresql-url> uv run pytest --cov=equity
uv run equity export-openapi
```

Tests isolate a unique PostgreSQL schema and drop only that schema. Without TEST_DATABASE_URL,
PostgreSQL tests explicitly skip and do not count as database validation. CI supplies a service. Current
host validation evidence is in docs/validation.md. No frontend files or generated application are included.

`equity worker` runs the single-host schedule loop; `equity worker --once` runs one tick. It never trains
or promotes models. News defaults to three-hour polls for the small watchlist to stay within the configured
200-call/day budget; SEC/macro are enabled only when their required settings exist. Direct heavy CLI
commands share the worker's filesystem resource lease.

DuckDB may download its signed ICU extension on first UTC/timezone use. For an offline ingestion host,
prepare it while online with `uv run python -c "import duckdb; duckdb.connect().execute('INSTALL icu')"`.
Keep this extension cache available to the worker account; this is an open-source runtime dependency,
not a financial feed. Exact UTC timestamp tests are mandatory regardless of host timezone.

On this Mac, XGBoost and LightGBM require an OpenMP loader path because Homebrew libomp is absent.
After installing both optional groups, run `source scripts/dev-env.sh` in the repository root. It uses
the OpenMP library already bundled by the locked PyTorch package, changes only that shell environment,
and does not patch libraries or global system paths. `brew install libomp` is the alternative for a
boosting-only installation. Linux CI uses its native OpenMP runtime and does not source this helper.

Before historical news-feature experiments, independently establish the exact NLP weight/training vintage.
Set `EQUITY_FINBERT_AVAILABLE_AT` (UTC ISO timestamp) and `EQUITY_FINBERT_VINTAGE_EVIDENCE` only with
verified provenance, then score again. Descriptive article scores do not prove historical model
availability. Unknown vintages cause enhanced news features to fail closed; later model availability
shifts effective availability forward. See ADR 0003. No vintage proof is fabricated by this repository.


Quarterly inference: `equity forecast-earnings <quarterly_model_id> <reconciled_quarters.parquet>`.
Inputs must have previously released first-report facts and explicit issuer fiscal indices. The job rejects
cutoffs before calibration outcome availability and old/incomplete release inputs. It writes an immutable
unapproved earnings_forecasts snapshot; no real earnings estimates were invented during this build.

Event study: `equity event-study <symbol> --event-at <UTC-ISO-timestamp> --source-url <evidence-URL>`.
The event timeline is operator-supplied and not independently verified by the command. It uses only
observed pre/post price windows, records the immutable price snapshot, deduplicates identical studies,
and saves daily abnormal-return associations. Missing observed windows fail; future returns are never
fabricated. Verify issuer, timing and primary evidence separately before interpreting any association.

The secret bootstrap records host worker UID/GID for writable bind mounts. The API stays a non-root
read-only data consumer. Anonymous Yahoo cache state lives under the ignored project state directory.
