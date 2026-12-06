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


## Financial intelligence continuation plan (2026-12-06)

Preserve baseline commit e7f9495 and original raw/model artifacts. No frontend or broker code.
A: Activate actual SEC/Finnhub/FRED/Docker/GitHub access; safe provider caches/limits/cooldowns.
B: Collect 20 CIK mappings, full statement/fiscal/acceptance lineage, ratio timelines and conservative
same-filing derivations. Do not invent Visa EPS or merge XOM predecessor identity without proof.
C: Bounded paginated ALFRED vintages and metadata. Quarantine impossible temporal records; VIX history
with integrity problems is excluded from PIT feature sets. Keep next-day availability proxies explicit.
D: Live watchlist news, pinned/hash-checked FinBERT provenance, online near-duplicate clusters, entity
candidates and 23 event classes. Official 8-K filing-item records verify filing metadata, not full event
narrative/severity or earliest IR release. Extend event studies to 1/3/5/10/30-session associations with
uncertainty, overlap handling and no causal claim.
E: Version-two trailing technicals, financial as-of ratios, macro as-of features and separately labeled
retrospective NLP. Hold 2025+ outcomes out of all selection. Protocol is locked in reports/research-protocol-v2.json.
F: Financial revenue/net-income/EPS models vs seasonal/last-quarter baselines and fixed linear/Ridge/
ElasticNet/RF/hist/XGB/LGB families. Price horizons 7/30/90 with purging + 5-session embargo, matched
8-arm ablations where coverage supports them, calibrated probabilities/intervals/date-block uncertainty.
Use exposed 2021-2023 as development and evaluate any frozen final candidate only once on 2025+.
Keep independent policy/provenance gates and all WAIT outputs unless actual approval is justified.
G: Portfolio/holding news and official-filing review alerts, sector exposure with current-profile caveat,
recorded drawdown/scenarios and unchanged Decimal accounting.
H: Add Argon2id accounts, expiring opaque access tokens, rotating/revocable refresh sessions, logout,
owner binding, admin roles, safe rate limits/CORS and negative cross-user tests. Local bearer mode is
explicitly separate and disabled as fallback in account mode. All schema changes use new Alembic migrations.
I: Actual isolated ARM64 Docker build/Compose/worker/migration/health/network/restart/persistence tests;
pg_dump/restore in disposable containers with ledger reconciliation and encryption; dependency audit;
new branch CI push/run only after local checks, without force-push or changing unrelated branches.
J: Typed/paginated frontend-facing backend contracts, provider/research/model lifecycle/observability
surfaces, all requested documentation and honest engineering versus empirical acceptance.

No API keys/contact go into docs/logs/Git. All heavy analytics/NLP/research run sequentially under the
host lease with at most 2 library threads and 2 GB managed analytics budget. Record each phase's actual
checks in progress.md; do not infer successful deployment from YAML or successful models from tests.

## Final continuation acceptance

A–C source activation/financial/macro software executed; remaining IR/PIT/source gaps blocked and documented. D news/filing metadata and corpus association evaluation executed; narrative truth/severity and causal/sector evidence remain blocked. E–F feature/research comparisons and frozen final evaluation executed; all investment policies unapproved. G portfolio evidence/scenarios implemented, with signal-transition/sector-history limitations explicit. H account software/security tests verified; public deployment controls remain external acceptance work. I native ARM Docker/Compose, encrypted isolated restoration and actual remote CI passed. J required documentation, classifications and frontend contracts delivered; public/empirical acceptance withheld.
