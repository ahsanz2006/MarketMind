# Validation and acceptance status

**Superseded current acceptance:** the independent completion phase reports 87 tests passed, zero
skips, one warning, 75% statement coverage, and the explicit remaining gaps in
[backend audit](backend-completion-audit.md), [production readiness](production-readiness.md) and
[final receipt](reports/completion-checks.json). The dated checks below are earlier-phase evidence,
not a claim that every handbook feature or production gate is complete.

Executed locally on 2026-12-06, MacBook Air M2/16 GB, isolated CPython 3.12.16. No frontend work.
This is a validated local research backend implementation, not a public production service or an
approved investment model. Functional tests do not prove financial prediction quality.

## Actual checks

| Check | Actual result |
|---|---|
| Entire handbook | All 36 pages and embedded reference listings read; extracted text preserved |
| Original datasets | Full scans; 29,677,722 bars / 13,057,514 news rows; source hashes rechecked unchanged |
| Resource limit | Full audit 86.93 s, peak RSS 2,469,330,944 bytes; zero swaps reported |
| Immutable ETL | 190,375 accepted selected bars, 4,959 quarantined selected bars; 19,912 selected article IDs; pointer-failure and checksum tests pass |
| Price quality | All archive members checked; missing fields, invalid OHLC/volume, duplicates, per-ticker dates and calendar gaps recorded |
| Static checks | Ruff lint and format checks pass; mypy passes 48 source modules; compileall succeeds |
| Full test suite | **73 passed, zero skipped, 1 dependency deprecation warning, 9.75 s** |
| Test statement coverage | 69% overall; ledger 98%, portfolio SQL service 100%, snapshot storage 93%; this is not full branch or production coverage |
| PostgreSQL | Standalone PostgreSQL 16.16 on disposable loopback instance; three Alembic migrations, owner filtering, idempotency, rollback, append-only guard, deterministic ordering and concurrent overspend verified |
| Migration roundtrip | 0003 -> 0002 -> 0003 succeeds inside an isolated test schema |
| Historical market research | Actual chronological train/calibration/holdout, development folds, calibration, uncertainty, importance and backtests; candidate remains unapproved |
| Reproducibility | Repeated fixed protocol; 9,490 heldout predictions in nine prediction/interval columns reproduced with maximum absolute difference **0.0**; source files and lock archived with reproduced model |
| FinBERT | Pinned safetensors revision; 100-article smoke 6.48 s / 972,816,384-byte peak RSS; full 19,912-article run 187.24 s / 1,004,552,192-byte peak RSS; complete score/ID/probability-range checks pass |
| NLP temporal guard | Unknown model weight/training vintage blocks historical forecasting features; descriptive scores remain available |
| Optional boosting | XGBoost 3.4.1 / LightGBM 4.7.0 numerical smoke tests pass using documented local Mac OpenMP path |
| API actual data smoke | Archived-data checks returned stale 503; after live refresh, current company/news/signals and readiness return 200 against the disposable DB; 20 WAIT outputs and explicit 21-session horizon |
| Live no-key prices | Yahoo check passed; all 20 watchlist equities + SPY refreshed through 2026-12-04; 85,140 current feature rows; original historical backtest unchanged after refresh |
| Quarterly/event interfaces | First-report quarterly inference, availability/staleness guards and idempotent provenance-linked event-study output tested with synthetic fixtures; real-data estimates not invented |
| API contract | OpenAPI generated with bearer scheme, Decimal ledger strings, input bounds and explicit unavailable states |
| Secrets | .env generated privately (0600), ignored; actual configured-secret scan of non-ignored repository files passes |
| Original preservation | Both raw source SHA256 values exactly match initial profiles |
| Compose | YAML parsed and structural assertions pass: loopback ports, required password and read-only API data mount |

The full test command was:

```
source scripts/dev-env.sh
TEST_DATABASE_URL=postgresql+psycopg://equity@127.0.0.1:55432/postgres \
  .venv/bin/pytest -q --cov=equity --cov-report=term-missing
```

Tests isolate a generated UUID schema and drop only that schema. Synthetic prices/text/fiscal outcomes
are labeled fixtures and never written into real financial datasets. The one warning is Starlette's
httpx TestClient deprecation; current tests pass. No warnings were suppressed to hide failures.
Execution logs remain under ignored var/logs; durable numerical receipts are in docs/reports.

## Financial model acceptance

The historical candidate's relative-return AUC is 0.509775; Brier 0.252238 is worse than the linear
baseline 0.249698. Excess-return MAE 0.047305 is worse than zero/train-mean baselines. Simulated
candidate total return underperforms the equal-weight research universe. No promotion occurred.
See research-validation.md for exact protocol/results and limitations. The observed holdout may not be
called untouched in future tuning. Inference from stale archives refuses to run; missing marks produce
unknown portfolio values, not invented quotes or zero-valued positions.

## Not executed or not established

- Docker image build, running Compose services and a remote GitHub Actions run: no Docker CLI/runtime
  or repository remote is installed/configured here. CI is configured to execute them elsewhere.
- Live SEC/FRED/Finnhub validation: required monitored SEC contact and/or provider keys were not supplied.
  Offline successful/invalid/auth/quota/retry contracts are tested. Live Yahoo checks and full watchlist refresh passed; it does not establish broad provider reliability.
- Real profitability/earnings, macro, event-impact or multimodal predictive performance: no reconciled
  fiscal first-release outcomes, verified event set, vintage-correct matched panel or labeled NLP truth
  corpus supplied. Model classes/pipelines are implemented and synthetic contract-tested; no scores invented.
- Historical NLP model availability: exact weight/training vintage provenance was not supplied. Current
  scores are descriptive; forecasting joins block unverified vintage and shift availability for later models.
- Survivorship-free evaluation: no historical universe membership, delisted returns or permanent
  security master supplied. A fixed selected universe is explicitly biased.
- Public/multi-user deployment, penetration/load testing, OIDC/tenant sessions, real data redistribution
  clearance, and an encrypted backup/restore exercise. Single-owner loopback boundary remains mandatory.
- A raw-price institutional execution simulator: backtests use adjusted-price research proxies, explicit
  illustrative costs and fractional units. Missing corporate actions/delistings are never fabricated.

## Requirements for further acceptance

Configure provider credentials in .env without sharing them in chat; use a monitored SEC User-Agent.
Acquire/reconcile issuer fiscal calendars, first-report outcomes, macro vintages, benchmark/delisting
coverage and independently verified event evidence. Verify NLP vintage before historical feature use.
Predeclare a new development/holdout protocol for enhanced research, since the initial holdout is now
observed. Evaluate baselines, ablations, calibration and stability before any independent policy approval.
Install a Docker runtime and execute the configured build/Compose/CI checks; exercise encrypted restore.
The owner's frontend can start against contracts/openapi.json and documented missing/stale states now.

The disposable PostgreSQL test instance was stopped after verification. No persistent API process or
public deployment was started. Start your configured PostgreSQL and run the README commands to serve
the backend; the frontend can consume the current cached data and explicit unapproved WAIT outputs.
