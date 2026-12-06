# Backend implementation roadmap

The user's final instruction expands this delivery to the entire backend in one work session; frontend
work is excluded. Dependencies and validation gates still apply, and blocked empirical or deployment
claims must remain blocked. Each phase has independently runnable components and acceptance checks.

| Phase | Deliverables | Validation gate |
|---|---|---|
| 1 Foundation/data | Python 3.12 lockfile; modular package; settings/logs; immutable Parquet ETL; full bounded raw profiling; quarantine/manifests; Docker/CI/Alembic | Raw files preserved; deterministic fixture ETL; actual full-data profile; schema/quality tests |
| 2 Market research | Price/technical features; 21/63-session labels; absolute/excess/downside models; linear/naive comparisons; walk-forward, calibration, conformal intervals; trusted registry; backtest | Future invariance; purged boundaries; actual chronological run if data supports benchmark; no automatic promotion |
| 3 Fundamentals/macro | SEC acceptance/revision-aware facts; ALFRED vintages; conservative availability; point-in-time ratios and temporal joins | Revision, same-day, duration, unit and availability fixtures; live sources separately verified |
| 4 News/events | Bounded historical import; dedupe/URL identity; pinned local FinBERT and cache; candidate rules; evidence; event study | Full file profile; ticker/URL duplicate checks; negation/rumor fixtures; sentiment scores distinguished from return probabilities |
| 5 Enhanced/earnings | Generic feature allowlists and multimodal as-of panel; pooled quarterly forecasts; matched-coverage ablations; residual intervals; event abnormal returns | First reported, contiguous-quarter labels; purged release boundaries; matched holdout; insufficient data explicitly blocks empirical claims |
| 6 Decision/risk | Buy/Hold/Sell/Wait research policy, fail-closed gates, evidence explanations, concentration/drawdown/volatility alerts | Unapproved/stale/missing inputs always Wait; alert idempotency; no advice or execution |
| 7 Portfolio/API | Decimal ledger, deterministic sequencing, idempotency/concurrency, deposits/withdrawals/dividends/fees/splits; owned portfolio endpoints; research/news/alerts APIs; OpenAPI export | Accounting identity tests; disposable PostgreSQL migrations, rollback and concurrent writes; auth/query contracts |
| 8 Operations | Provider budgets/retries; independent leased jobs; Compose; CI; runbook/backup/restore instructions; frontend integration contract | Failed-run and lock recovery; container build/DB where runtime available; no secrets; actual checks reported |

## Work sequence

1. Read all handbook pages and embedded reference, inventory actual resources, install isolated tooling.
2. Implement safe profiling and run complete streaming inspections before selecting modeling scope.
3. Build normalized datasets and explicit analytical contracts; preserve originals and quarantine defects.
4. Implement/review domain and persistence services, migration and HTTP contracts.
5. Implement market/quarterly/NLP/event research with synthetic contract tests and actual market runs
   where supplied data permits. Never fabricate missing benchmark or quarterly observations.
6. Implement ingestion and job orchestration; validate offline contracts before network-enabled runs.
7. Run lint, types, unit/integration tests, profile reconciliation, bounded end-to-end runs, migrations and
   OpenAPI export. Record measured outcomes and unavailable checks.
8. Hand off backend commands and contract. Frontend, live credentials, empirical approval and any
   public deployment are separate acceptance tasks, never silently labeled complete.

## Readiness for follow-on work

Phase 2 code can be validated after Phase 1 data gates. Live research needs a licensed benchmark history
and completed sessions; enhanced models need point-in-time financials, macro vintages and scored news.
FinBERT requires a pinned revision and downloaded weights. Public use needs identity/OIDC, tenant
controls, TLS, central quotas, backup restore evidence, load testing and data/model licensing clearance.
