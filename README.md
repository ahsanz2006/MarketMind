# Equity Intelligence

Completion audit (2026-12-06): [findings](docs/backend-completion-audit.md),
[requirements](docs/requirements-traceability.md), [models](docs/model-evaluation.md),
[coverage](docs/data-coverage.md), [API contract](docs/api-contract.md),
[production gates](docs/production-readiness.md), [security](docs/security.md).
Local integration is supported; full product/model/production acceptance remains withheld.

A Python 3.12 backend for auditable equity research, financial-news intelligence and a manually entered
USD investment portfolio. Includes bounded historical ETL, point-in-time feature contracts, return and
risk research, quarterly-model tooling, local sentiment inference, PostgreSQL accounting, FastAPI and
leased ingestion/monitoring workers. The frontend is intentionally left to the owner.

**Research software, not investment advice.** No broker integration, live orders, leverage or shorting.
Models are candidates and remain unapproved. Missing or stale evidence yields WAIT or unavailable
results. Read [validation](docs/validation.md) for actual checks and unfinished empirical/deployment gates.

## Start locally

On this machine uv is installed under `~/.local/bin`; if it is absent from your shell PATH,
run `source ~/.local/bin/env` first. Docker Desktop or another PostgreSQL runtime is a separate prerequisite.

```bash
uv python install 3.12
uv sync --locked
python3 scripts/bootstrap_env.py
docker compose up -d db
uv run alembic upgrade head
uv run uvicorn equity.api.app:app --host 127.0.0.1 --port 8000 --no-access-log
```

The bootstrap generates private local secrets without displaying them and refuses to overwrite an
existing .env. API docs: http://127.0.0.1:8000/docs. Authenticated routes require the server-side bearer
token in `EQUITY_API_TOKEN`. Keep this token out of your future frontend's browser bundle.
Docker is a separate prerequisite; a local PostgreSQL instance also works with `EQUITY_DATABASE_URL`.
See [runbook](docs/runbook.md) for container, provider, scheduling, migration and backup commands.

## Historical research

Original inputs remain under **Data/raw/**. On macOS the supplied directory is named Data; match this
case on Linux. No multi-gigabyte CSV is loaded into a DataFrame. DuckDB scans with a 2 GB managed
memory budget and disk spill; Polars transformations operate on bounded instrument/watchlist panels.

```bash
uv run equity profile
uv run equity import-prices AAPL,MSFT,AMZN,JPM,V,WMT,JNJ,KO,PEP,COST,XOM,CVX,IBM,SPY
uv run equity features AAPL,MSFT,AMZN,JPM,V,WMT,JNJ,KO,PEP,COST,XOM,CVX,IBM,SPY
uv run equity train --calibration-start 2019-01-01 --test-start 2021-01-01
uv run equity backtest <model_id>
```

These are a fixed survivor-selected sample, not historical index membership. The supplied price archive
ends in 2023 and news in 2020. NVDA/META/UNH price histories are absent; several other tickers truncate
in 2020. The complete [data audit](docs/data-inspection.md) records missingness, duplicates and coverage.
Live inference intentionally refuses these stale archives. A separate successful no-key Yahoo refresh
has now cached all 20 watchlist equities plus SPY through 2026-12-04 and produced 20 current WAIT outputs.
Historical experiments continue to use their original immutable snapshots. See docs/reports/live-refresh.json.

The recorded historical candidate did not demonstrate reliable relative-return forecasting: its return
MAE did not beat simple baselines and its Brier score was worse than a linear baseline. Backtest results
are historical adjusted-price research proxies, with explicit costs and limitations; they do not authorize
model promotion or reliable advice. Reports include purged chronological holdout metrics, walk-forward
folds, calibration, intervals, date-block diagnostics, global permutation importance, daily NAV simulations
and cost sensitivity. See [historical report](docs/reports/historical-model.json).

## Backend capabilities

- Immutable Parquet snapshots, atomic pointers, SHA256 manifests, quarantine and full raw-data profiles.
- XNYS session clock, no forward-filled missing prices, next-open labels, 21/63-session horizons.
- Scikit-learn models with optional XGBoost/LightGBM; excess/absolute return and downside targets.
- Strict release-time joins; SEC duration/unit/revision handling; ALFRED vintage availability.
- Pooled quarterly regression and residual intervals from reconciled first-reported fiscal data.
- Headline-only pinned local FinBERT, persistent score cache, bounded batches, candidate event rules and
  market-model event-study estimates. Candidate extraction does not confirm event/entity truth.
- Matched-coverage multimodal ablations, explicit coverage/missingness and conservative archival-news lag.
- Decimal average-cost ledger with deposits, withdrawals, buys, sells, dividends, fees and splits;
  exact reconciliation, deterministic same-timestamp ordering, idempotency and serialized validation.
- Owner-editable watchlists, dated technical/scanner APIs, immutable recorded NAV history and
  contribution-adjusted performance with explicit approximate/unavailable states.
- Personal risk thresholds, concentration/historical-risk monitoring and deduplicated in-app alerts.
- Versioned authenticated FastAPI endpoints, OpenAPI contract, explicit DB migrations, independent
  scheduled workers, provider budgets/retries, structured logs and CI.

Optional libraries: `uv sync --locked --extra boosting --extra nlp`. On this Mac, run
`source scripts/dev-env.sh` for the bundled OpenMP fallback, or install Homebrew libomp.
FinBERT requires the exact revision in .env and local weights; `equity score-news --allow-download`
permits a first download. Model weights and datasets have use/redistribution restrictions; see sources.md.
No external notification messages are sent. No historical corporate actions or delisting returns are
invented when they are absent from supplied data.

## Repository

```
src/equity/        api, core, data, domain, ml, providers, services, jobs
migrations/        Alembic schema and append-only protection
tests/             synthetic unit/contract fixtures and isolated PostgreSQL integration
contracts/         generated OpenAPI for frontend integration
scripts/           raw profiling, local secret bootstrap and historical diagnostics
docs/              architecture, ADRs, roadmap, audit, validation, runbook and progress
reference/         extracted handbook/reference listing provenance
Data/              ignored original data, curated snapshots and local model artifacts
var/               ignored budgets, caches, leases, disposable DB and execution logs
```

```bash
uv run ruff check src tests scripts migrations
uv run ruff format --check src tests scripts migrations
uv run mypy src/equity
TEST_DATABASE_URL=<disposable-postgresql-url> uv run pytest --cov=equity
uv run equity export-openapi
```

Database tests create and drop a unique schema; without TEST_DATABASE_URL they explicitly skip. Tests
never alter supplied datasets or fabricate real financial records. See [architecture](docs/architecture.md),
[implementation plan](docs/implementation-plan.md), [progress](docs/progress.md) and
[frontend integration](docs/frontend-integration.md).
