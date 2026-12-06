# Created files and derived outputs

All paths below were created during this implementation. The supplied handbook PDF and original
raw files were preserved. No existing implementation source was supplied to modify; reference listings
were extracted from the handbook. Git was initialized locally; no remote was configured or pushed.

Non-ignored created files: 119. Local runtime/model/data outputs are listed separately.

- `.dockerignore`
- `.env.example`
- `.github/workflows/ci.yml`
- `.gitignore`
- `.python-version`
- `AGENTS.md`
- `Dockerfile`
- `README.md`
- `alembic.ini`
- `compose.yaml`
- `contracts/openapi.json`
- `docs/adr/0001-local-modular-monolith.md`
- `docs/adr/0002-evidence-and-promotion.md`
- `docs/adr/0003-nlp-model-vintage.md`
- `docs/architecture.md`
- `docs/data-inspection.md`
- `docs/file-inventory.md`
- `docs/frontend-integration.md`
- `docs/implementation-plan.md`
- `docs/progress.md`
- `docs/reports/backend-smoke-current.json`
- `docs/reports/backend-smoke.json`
- `docs/reports/compose-structural-check.json`
- `docs/reports/container-image-references.json`
- `docs/reports/cross-dataset-coverage.json`
- `docs/reports/final-checks.json`
- `docs/reports/finbert-validation.json`
- `docs/reports/historical-backtest.json`
- `docs/reports/historical-evaluation.json`
- `docs/reports/historical-model.json`
- `docs/reports/live-price-smoke.json`
- `docs/reports/live-refresh.json`
- `docs/reports/news-profile.json`
- `docs/reports/price-quality-detail.json`
- `docs/reports/prices-profile.json`
- `docs/reports/raw-preservation-check.json`
- `docs/reports/reproducibility.json`
- `docs/reports/research-api-contracts.json`
- `docs/reports/security-and-preservation-check.json`
- `docs/research-validation.md`
- `docs/runbook.md`
- `docs/sources.md`
- `docs/validation.md`
- `migrations/env.py`
- `migrations/script.py.mako`
- `migrations/versions/0002_append_only.py`
- `migrations/versions/0003_risk_limits.py`
- `migrations/versions/2563a6ee25d9_initial.py`
- `pyproject.toml`
- `reference/README.md`
- `reference/handbook-extracted.txt`
- `scripts/bootstrap_env.py`
- `scripts/check_reproducibility.py`
- `scripts/dev-env.sh`
- `scripts/evaluate_historical.py`
- `scripts/inspect_data.py`
- `scripts/inspect_price_quality.py`
- `scripts/validate_compose.py`
- `src/equity/__init__.py`
- `src/equity/api/__init__.py`
- `src/equity/api/app.py`
- `src/equity/api/schemas.py`
- `src/equity/cli.py`
- `src/equity/core/__init__.py`
- `src/equity/core/clock.py`
- `src/equity/core/config.py`
- `src/equity/core/errors.py`
- `src/equity/core/logging.py`
- `src/equity/core/resources.py`
- `src/equity/core/universe.py`
- `src/equity/data/__init__.py`
- `src/equity/data/fundamentals.py`
- `src/equity/data/news.py`
- `src/equity/data/prices.py`
- `src/equity/data/storage.py`
- `src/equity/domain/__init__.py`
- `src/equity/domain/ledger.py`
- `src/equity/domain/performance.py`
- `src/equity/domain/policy.py`
- `src/equity/domain/risk.py`
- `src/equity/jobs/__init__.py`
- `src/equity/jobs/monitor.py`
- `src/equity/jobs/news_scoring.py`
- `src/equity/jobs/pipelines.py`
- `src/equity/jobs/research.py`
- `src/equity/jobs/runner.py`
- `src/equity/jobs/scheduler.py`
- `src/equity/ml/__init__.py`
- `src/equity/ml/backtest.py`
- `src/equity/ml/earnings.py`
- `src/equity/ml/evaluation.py`
- `src/equity/ml/events.py`
- `src/equity/ml/features.py`
- `src/equity/ml/multimodal.py`
- `src/equity/ml/news.py`
- `src/equity/ml/registry.py`
- `src/equity/ml/training.py`
- `src/equity/ml/validation.py`
- `src/equity/providers/__init__.py`
- `src/equity/providers/adapters.py`
- `src/equity/providers/http.py`
- `src/equity/services/__init__.py`
- `src/equity/services/alerts.py`
- `src/equity/services/db.py`
- `src/equity/services/portfolio.py`
- `src/equity/services/research.py`
- `tests/conftest.py`
- `tests/integration/test_finbert.py`
- `tests/integration/test_postgres.py`
- `tests/unit/test_advanced.py`
- `tests/unit/test_data.py`
- `tests/unit/test_ledger.py`
- `tests/unit/test_optional_models.py`
- `tests/unit/test_performance_risk.py`
- `tests/unit/test_pipelines.py`
- `tests/unit/test_providers.py`
- `tests/unit/test_research.py`
- `tests/unit/test_temporal.py`
- `uv.lock`

## Derived local outputs (Git ignored)

- Data/curated/bars/: original selected historical snapshot and current 21-symbol provider snapshot,
  immutable manifests, source hashes, quarantine and active pointer.
- Data/curated/features/: original 45,773-row historical panel and current 85,140-row panel, with lineage.
- Data/curated/news/: 19,912 selected source associations, canonical URLs, explicit UTC availability.
- Data/curated/scored_news/: complete pinned 19,912-article sentiment/candidate-event annotation snapshot,
  with unverified historical model-vintage flag and score-cache replay evidence.
- Data/curated/signals/: 20 current dated 21-session WAIT outputs, all unapproved.
- Data/models/1535e9ca51904f03b58d40707c2a0c84/: original candidate, holdout predictions,
  cohort/daily curves, calibration/evaluation reports and cost-sensitivity output.
- Data/models/75cc68f10aa24e2aa0a06708e418226a/: fixed-protocol reproduction candidate,
  identical predictions, 47 archived source files and exact dependency lock.
- Data/raw/api/yahoo/: immutable new provider responses; original supplied CSV/ZIP unchanged.
- var/: logs, quota state, leases, DuckDB audit table/spill, anonymous provider cache,
  pinned FinBERT weights/score cache and disposable PostgreSQL binary/cluster.
- .env: generated private local configuration, mode 0600; never printed or committed.

No real quarterly forecasts or independently verified corporate-event studies were invented. Those
pipelines/read APIs are implemented and contract-tested with synthetic fixtures in isolated test paths;
real outputs require the evidence described in validation.md. No frontend directory was created.


## Independent completion-audit additions (2026-12-06)

The preceding 119-file count describes the earlier implementation package, not the final audit tree.
This phase adds the eight requested audit/security/contract/readiness documents, `services/history.py`,
Alembic `0004_watchlists_valuations.py`, `scripts/audit_models.py`, `scripts/audit_coverage.py`,
`tests/unit/test_completion.py` and `tests/integration/test_completion_api.py`. Existing API, schema,
ledger/portfolio, temporal/feature/SEC, settings/resource startup and test-isolation modules were updated.
README, architecture, runbook, frontend integration, progress and generated OpenAPI were updated.

New durable evidence: completion-model-diagnostics.json, completion-checks.json,
completion-security-preservation.json, third-dataset-probe.json and the complete aggregate Parquet/JSON
rollups under docs/reports/completion-coverage/. New unapproved technical-development artifacts live
under ignored Data/audit_models. Projection/spill/log state and the fresh disposable PostgreSQL cluster
live under ignored var/. No source data, original candidate model or accepted analytical pointer was
replaced. No frontend files were created; no Git commit/push or deployed service is claimed.
