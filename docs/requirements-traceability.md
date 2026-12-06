# Requirements traceability and acceptance

Status as of 2026-12-06. Evidence is actual code, tests and source receipts. Runtime/remote statuses are updated only after observed checks. A blocked empirical model is not an engineering test failure.

| Requirement | Classification | Implementation and evidence / limitation |
|---|---|---|
| Provider activation and sanitized failures | IMPLEMENTED AND VERIFIED | providers/http.py, adapters.py; live-provider-validation.json; reliability unit tests |
| Finnhub company profiles/quotes/news/earnings/metrics | IMPLEMENTED AND VERIFIED | Actual endpoint receipt; 20 profiles in company-profiles-v2.json |
| Finnhub historical candles | BLOCKED | Actual HTTP 403 entitlement response; Yahoo used without assuming premium access |
| Yahoo completed-session price/calendar/actions checks | IMPLEMENTED AND VERIFIED | price-provider-validation-v2.json, price/clock tests |
| SEC CIK/submissions/history/facts and fair-access pacing | IMPLEMENTED AND VERIFIED | jobs/intelligence.py; 20 company coverage; 0.4-second shared slots |
| Income/balance/cash-flow original facts and revisions | IMPLEMENTED AND VERIFIED | data/statements.py; 88,242 facts; statement/temporal tests |
| Independent first issuer IR releases and predecessor mapping | BLOCKED | SEC-first basis disclosed; earlier IR proof and XOM predecessor reconciliation absent |
| Fiscal-quarter normalization and safe cumulative derivations | IMPLEMENTED AND VERIFIED | 1,061 direct quarters; 14 same-filing derivations; EPS never differenced; tests |
| Visa company-wide EPS; XOM long successor history | BLOCKED | Official source lacks required coverage; no fabricated substitutions |
| Profitability/growth/liquidity/debt/cash-flow ratios | PARTIALLY IMPLEMENTED | Available SEC-derived timelines; bank suppression tested; reliable EBITDA/valuation inputs missing |
| ALFRED/FRED vintages, revisions, release calendars | IMPLEMENTED AND VERIFIED | 227,369 accepted rows, 12 series; macro-coverage.json and temporal tests |
| VIX historical feature eligibility | BLOCKED | 33 impossible temporal rows quarantined; entire series excluded from historical features |
| Inflation/interest/growth/employment/yield features | IMPLEMENTED AND VERIFIED | Versioned macro features, strict as-of joins/staleness; no revised backfill |
| Historical news coverage and modern sentiment provenance | IMPLEMENTED AND VERIFIED | 19,912 original associations + 2,711 current; trusted pinned hash and actual CPU inference |
| Historically deployable modern NLP performance | BLOCKED | Exact weights publication proxy is 2026; 2015–2020 experiments retrospective only |
| Multi-company associations/online duplicates/event taxonomy | IMPLEMENTED AND VERIFIED | ml/intelligence.py; 152 near duplicates; entity/negation/future-cluster guards |
| Verified SEC filing-item events | IMPLEMENTED AND VERIFIED | jobs/news_intelligence.py; CIK/accession/acceptance/item source evidence |
| Verified event narratives, severity and source accuracy corpus | BLOCKED | No independent semantic truth/severity corpus; lexical candidates remain unverified |
| 1/3/5/10/30-session event associations and uncertainty | IMPLEMENTED AND VERIFIED | 993 nonoverlapping pre-2024 events/19 issuers; event-corpus-evaluation.json |
| Sector-relative event effects and causal prediction | BLOCKED | No point-in-time sector benchmarks or adequate verified causal design |
| Versioned technical/fundamental/macro/news features | IMPLEMENTED AND VERIFIED | Three 85,140-row panels plus retrospective panel; feature manifests and invariance tests |
| Financial absolute revenue/net-income/EPS objectives | IMPLEMENTED AND VERIFIED | Seven engines per objective; frozen final evaluation, seasonal/last-quarter comparisons |
| Quarterly growth and margin-change objectives | PARTIALLY IMPLEMENTED | 21 development-only fits; new final evaluation blocked until future outcomes |
| 7/30/90-session absolute/excess/positive/outperform/downside targets | IMPLEMENTED AND VERIFIED | 21 development and six final fits; probability calibration, return intervals, frozen choices |
| Expected volatility/anomaly models and longer horizons | PARTIALLY IMPLEMENTED | Historical volatility/downside studied; separate forecast/anomaly objectives not validated; longer horizons not justified for current independent sample |
| Training-only transforms, purging, embargo, final lock | IMPLEMENTED AND VERIFIED | Archived protocol, source/lock/artifact hashes; temporal regression tests; one-use final resume |
| Eight matched feature ablations and paired uncertainty | IMPLEMENTED AND VERIFIED | 8,418 matched inputs; ablation-paired-v2.json; no final-based tuning |
| Survivorship elimination and historical adjusted-price vintages | BLOCKED | Current fixed watchlist; membership/delisting and observed historical vendor vintages absent |
| Regression/classification/calibration and uncertainty metrics | IMPLEMENTED AND VERIFIED | Research JSON includes MAE/RMSE/bias/coverage and classification/calibration; exploratory clustered intervals |
| Daily backtests, cost sensitivity and baseline allocations | IMPLEMENTED AND VERIFIED | 7/30/90-session saved daily NAV; model/equal-weight/momentum/cash; 0/20/50bps evidence |
| Empirical investment-policy approval and actionable signals | BLOCKED | Mixed/failed baselines plus rights/PIT/independent review gaps; WAIT preserved for all 20 |
| Current candidate forecasts and missing-input abstention | IMPLEMENTED AND VERIFIED | 52 financial estimates; 60 stock/horizon combinations unavailable, no imputation fabrication |
| Manual Decimal accounting, flows, splits, fees and P&L | IMPLEMENTED AND VERIFIED | Existing ledger/regression/concurrency tests retained; actual restore replay matched |
| Recorded valuations, TWR/MWR and benchmark performance | IMPLEMENTED AND VERIFIED | Existing portfolio history tests retained; stale/backdated ledger invalidation |
| Concentration, holding news/filing/deterioration/drawdown reviews | PARTIALLY IMPLEMENTED | Evidence service and worker integration; primary narrative materiality not verified; signal-transition alerts not separately implemented |
| Portfolio industries and hypothetical scenarios | IMPLEMENTED AND VERIFIED | 20 current Finnhub industry profiles; Decimal scenario/cash test; no historical GICS claim |
| Currency conversion beyond USD | NOT APPLICABLE | Current ledger deliberately USD-only; unsupported currencies rejected |
| Accounts, password hashing, expiry, rotation, revocation | IMPLEMENTED AND VERIFIED | Argon2id, opaque hashed credentials, Alembic 0005; negative/concurrent integration tests |
| Portfolio/watchlist/alert ownership and admin roles | IMPLEMENTED AND VERIFIED | Account-mode cross-user reads/writes return 404; role gates tested |
| Input limits, rate limits, CORS and safe errors/logging | IMPLEMENTED AND VERIFIED | Persistent PostgreSQL buckets; explicit origins; safe validation/SQL errors; static operational logs |
| Production TLS/proxy/MFA/recovery/security/load assessment | BLOCKED | Requires real deployment/identity operations and representative security tests |
| Dependency auditing and secret exclusions | IMPLEMENTED AND VERIFIED | 118 installed third-party distributions, no known vulnerabilities after upgrades; original findings retained; configured-secret/contact exclusions passed |
| Provider/worker/API observability and lineage | PARTIALLY IMPLEMENTED | Correlation/route/status/latency logs, provider counters, job durations and snapshot/model IDs; no centralized inference latency/SLO platform |
| Worker execution/retry/idempotency/leases/shutdown/recovery | IMPLEMENTED AND VERIFIED | Persistent records, filesystem+PostgreSQL lease, three-attempt dead letters, tests and runtime receipt |
| Scheduled ingestion/reconciliation/features/valuation/alerts | PARTIALLY IMPLEMENTED | Schedules implemented; actual source jobs executed individually; long-running end-to-end cadence not yet observed |
| Opt-in candidate inference/development retraining | IMPLEMENTED BUT UNVERIFIED | Explicit artifact config/flag; development-only monthly task; no scheduled live activation |
| Model shadow promotion/rollback and audit history | IMPLEMENTED AND VERIFIED | Actual local candidate transition/rollback receipt; hash checks and regression test |
| Live model/policy promotion | BLOCKED | Independent policy/rights/PIT gates unresolved; shadow is never investment approval |
| Docker ARM build/Compose/migration/API/worker/restart | IMPLEMENTED AND VERIFIED | docker-runtime-v2.json: ARM build, explicit migrations, account/API/worker, restart/persistence, exit 0 and logs |
| Encrypted backup, isolated restoration and ledger reconciliation | IMPLEMENTED AND VERIFIED | backup-restore-v2.json; seven synthetic transactions; no overwrite; corruption rejected |
| Offsite retention, large archives and production RPO/RTO | BLOCKED | Helper capped at 128MiB; offsite/key-loss/representative disaster drills absent |
| GitHub workflows and actual remote execution | IMPLEMENTED AND VERIFIED | Run 47661197153 success on aa0eab1; full steps/earlier failures in github-actions-v2.json |
| Typed contracts, precision, unavailable states and pagination | PARTIALLY IMPLEMENTED | OpenAPI/current snapshot pages verified; some legacy lists and dynamic sort/filter options incomplete |
| Frontend implementation | NOT APPLICABLE | Owner implements frontend; no frontend files created |
| Brokerage, real-money or automated execution | NOT APPLICABLE | Explicitly prohibited; no implementation |
| Third large historical news archive | NOT APPLICABLE | Existing coverage did not establish a clear need; no request/download |

`IMPLEMENTED BUT UNVERIFIED` does not mean production approved. No MISSING item is silently classified as complete: unimplemented subfeatures are explicitly named in PARTIALLY IMPLEMENTED rows; external evidence/deployment prerequisites are BLOCKED. Full quantitative output and the 25-point completion report are in backend-completion-audit.md.
