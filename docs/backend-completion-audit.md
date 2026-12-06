# Backend completion audit — financial intelligence continuation

Assessment date: 2026-12-06. Backend only; no frontend or execution integration. Software verification and empirical investment-policy approval are separate. **Public production acceptance is withheld; all 20 policy signals remain WAIT.** This report records achieved work and remaining gaps rather than declaring every requested subfeature complete.

The requirement-by-requirement classifications and evidence are in [requirements-traceability.md](requirements-traceability.md). Implemented but unobserved schedules, incomplete subfeatures and external blockers are explicitly distinguished.

## 1. External providers

IMPLEMENTED AND VERIFIED. Live SEC, Finnhub, FRED and Yahoo checks succeeded with private local configuration. Finnhub profiles/quotes/news/earnings/metrics worked; historical candles returned HTTP 403 and remain BLOCKED by entitlement. No paid endpoint was assumed. Receipts: reports/provider-activation.json, live-provider-validation.json, price-provider-validation-v2.json.

## 2. SEC EDGAR

IMPLEMENTED AND VERIFIED. Current CIK mapping, Company Facts, recent and historical submissions, accession/acceptance, amendments and immutable API raw snapshots. Shared 0.4-second SEC pacing, quotas, retries/cache/cooldown and safe failure categories are tested. No private contact is committed.

## 3. Financial reconciliation

IMPLEMENTED AND VERIFIED for source-backed coverage: 88,242 original-value facts, 1,061 direct fiscal quarters, 866 complete revenue/net-income/EPS quarters, 14 explicit same-filing cumulative derivations, zero fiscal release-order inversions. EPS is never differenced. First available SEC filing is not independently verified earliest IR release. See financial-data-reconciliation.md and reports/financial-reconciliation.json.

## 4. Per-company financial coverage

Twenty current issuers are enumerated in financial-data-reconciliation.md and financial-coverage.json. Visa company-wide EPS is missing from Company Facts. XOM maps to the current holding-company CIK with short history; predecessor data is not silently merged. Bank ratios use appropriate net-interest revenue/suppression. Historical fiscal calendars and concept availability differ; missing ratios remain null.

## 5. Macroeconomic coverage

Twelve FRED/ALFRED series, 227,369 accepted vintage rows, metadata/release calendars and revision-preserving timelines. Thirty-three impossible VIX temporal rows quarantined and VIX excluded from historical features. Vintage dates plus a conservative lag are explicit availability proxies. CPI YoY is currently missing, so required complete stock feature sets abstain. See macro-data-validation.md.

## 6. Verified corporate events

Official SEC filing identity/item metadata is source verified; semantic CEO/news narratives, severity, earliest issuer IR times and price causality are not established. The development study included 993 non-overlapping earnings filing associations across 19 issuers from 1,454 candidates; 59 overlaps and 402 insufficient windows excluded. 1/3/5/10/30-session CAR, observed volume/volatility and issuer-cluster uncertainty are recorded. No severity/causal impact model is invented.

## 7. Historical news

Original 13,057,514-row CSV profiled with bounded scans. Original 19,912 selected associations preserved; 2,711 new current associations yield 22,623. There are 152 online lexical near duplicates, 2,011 candidate multi-company associations and 22,471 clusters. Modern FinBERT weights are pinned and checksum verified; their 2026 publication proxy cannot justify historically deploying them in 2015–2020. No third large archive was required.

## 8. Features

Versioned technical, financial, macro and descriptive news/event features retain source/availability lineage. The 7/30/90-session panels each have 85,140 input rows; complete-case coverage is substantially smaller. The retrospective news panel has 30,220 rows and matched ablations use 8,418 inputs. Trailing indicator/future invariance, fiscal-key lags, revision cutoffs, staleness and retrospective gates are tested. Unknown inputs are not fabricated.

## 9. Models evaluated

Seven engines: linear/logistic, ridge, Elastic Net, random forest, histogram boosting, XGBoost, LightGBM. Twenty-one stock development fits, eight matched ablations, 21 absolute financial development fits, six frozen stock final fits and three financial final fits completed. Twenty-one additional revenue-growth/net-income-growth/margin-change fits use development only; their final evaluation is blocked until future outcomes. Dedicated expected-volatility/anomaly models and longer horizons remain unvalidated. See research-experiment-results.md.

## 10. Baselines

Historical mean/zero/prior, logistic, seasonal/last-quarter, equal-weight/momentum/cash comparisons are retained. Revenue final MAE/seasonal MAE is 0.5615; net income 1.0246; EPS 0.9533. A smaller error in one metric is not proof of deployable investment advantage. Full per-company errors and probability calibration are in the research JSON.

## 11. Feature ablations

All eight requested feature-group arms share exact matched development symbol/session inputs. Saved predictions support paired thirty-date-block uncertainty with 1,000 draws and seed 42 (reports/ablation-paired-v2.json). Modern historical NLP comparisons remain retrospective and cannot be promoted as historically deployable strategies.

## 12. Forecast uncertainty

Training/calibration/test are chronological with purged overlapping labels; boundary embargo and frozen choices protect final comparison. Residual/conformal intervals are calibrated outside training; final coverage varies and is not guaranteed under regime change. Stock metrics include date-block differences; financial differences use release-quarter clusters with few-cluster caveats. Fifty-two current financial estimates are explicitly unapproved. All 60 company/horizon stock requests abstained on missing complete inputs.

## 13. Backtesting

Daily marked adjusted-price simulations use 20bps turnover costs and 0/50bps sensitivity. Candidate/equal-weight/momentum total returns respectively: 7 sessions 1.50%/18.91%/25.44%; 30 sessions 26.10%/38.31%/80.76%; 90 sessions 46.04%/35.20%/31.98%. Comparisons are within each horizon/sample. Candidate maximum drawdowns: -19.24%, -24.81%, -18.35%. These are historical research simulations, never executed/live returns. Survivor selection, retrospective adjusted prices and limited regimes remain material.

## 14. Approval decisions

All candidates and policies remain unapproved. Independent policy/rights review, PIT universe/delisting/price vintages and complete valuation/event evidence are absent; some baseline comparisons are unfavorable. Frozen v2 choices preceded final outcomes. A pre-final serialization failure was recovered from existing development artifacts with a one-use resume claim; no final-based retuning occurred. New growth objectives do not reuse the exposed final period.

## 15. Current signal distribution

WAIT 20; BUY 0; HOLD 0; SELL 0. The deterministic gate abstains for stale, missing, unapproved or insufficiently validated inputs. No thresholds were weakened or LLM override added.

## 16. Portfolio intelligence

Existing Decimal accounting, fractional trades, cost basis, realized/unrealized P&L, dividends, fees, splits, cash flows, NAV, TWR/MWR, idempotency and concurrency checks remain. Added holding-specific source evidence, filing/deterioration/drawdown review rules, current Finnhub industry exposure and Decimal hypothetical shock scenarios. Cash is unchanged by equity shocks. Narrative materiality, historical GICS sectors and separate signal-transition alerts remain incomplete. USD only; no unsupported FX fabrication.

## 17. Authentication and authorization

IMPLEMENTED AND VERIFIED: explicit Alembic 0005, Argon2id, opaque hashed expiring access/refresh tokens, one-use rotation/concurrent replay family revocation, logout/all, disabled-by-default registration, owner isolation, roles, persistent limits, explicit CORS and safe errors. Account mode cannot use the local bearer fallback. Negative/cross-user/expiry/replay/rate/admin integration tests pass. Public TLS/proxy, recovery/MFA policy, penetration/load assessment and operational identity provisioning remain deployment blockers.

## 18. Docker execution

Native ARM canonical image build actually executed, then updated frozen-lock builds reused the trusted local image as a builder seed. Isolated Compose validates configuration, migrations, nonroot/read-only API, account bootstrap/login, missing-data 503, worker networking/jobs and synthetic ledger persistence. Actual restart/logging acceptance passed in reports/docker-runtime-v2.json: API/worker exit 0, database restart, persisted access session and ledger, unchanged scheduled-job count, worker heartbeat and structured request correlation. Original working database volumes were untouched.

## 19. Backup and restoration

IMPLEMENTED AND VERIFIED on a new disposable database: exported repeatable-read pg_dump custom archive, format validation, established Fernet authentication, owner-only key/archive, fresh restore_* target, schema/count/hash equality and exact seven-transaction synthetic Decimal replay. Existing-target and corruption rejection pass. Cryptography was upgraded to 51.0.1 after advisories were found. Archive plaintext is bounded to 128MiB; offsite retention/key-loss and representative production DR remain blocked.

## 20. Actual GitHub Actions

Changes are on codex/backend-intelligence-v2; main was not overwritten and no force push was used. Actual run 47661197153 on code aa0eab1 passed dependency sync, lint/format, mypy, compilation, secret exclusions, strict third-party audit, tests with disposable PostgreSQL/restoration, migration/OpenAPI checks, Docker build and optional boosting. Earlier invalid-context/unpublished-package audit failures were retained and fixed. The passing code includes the deployed API logging correction; reports/github-actions-v2.json preserves all steps. Documentation-only commits may have additional runs.

## 21. Automated verification

Latest full local PostgreSQL suite: 113 passed, zero skipped; 69% coverage in the preceding coverage run. Ruff lint/format, mypy (67 source files), compilation and OpenAPI export passed. Strict installed third-party audit: 118 packages, zero known vulnerabilities; this excludes only the unpublished application from PyPI matching, with source checks retained. Dependency collector emitted hash-pinning advice; installed versions are locked by uv.lock. FinBERT checksum/load/inference succeeded on a labeled synthetic compatibility fixture after its upgrade. Both raw original SHA256 hashes match. Corrected OpenMP-environment reruns and the pre-final serialization failure are documented, not hidden.

## 22. Created and modified files

Implementation spans providers, immutable data normalizers, financial/macro/news/features/research, account/migration/security, worker/monitoring, backup/restore, typed API contracts, tests and the requested documentation. A change inventory is recorded separately. Raw/curated datasets, binary models, local environments/keys, backups and state remain excluded from Git. No frontend files were added.

## 23. Remaining blockers and incomplete scope

Financial: missing first-IR/narrative severity/PIT universe/delisting/price-vintage/rights evidence; Visa EPS/XOM history; incomplete valuation inputs/current macro fields; new growth holdout and volatility/anomaly objectives. Engineering: long-running optional ML schedule evidence, full legacy pagination/filter/sort, dedicated inference latency/SLO platform, signal-transition alerts, public TLS/identity recovery/security/load review and offsite/large backup operations. These are explicitly classified; this report does not call every subfeature complete.

## 24. Backend production acceptance

WITHHELD. Core local account/portfolio software and bounded research infrastructure have substantial executed evidence; public deployment and approved investment decisions do not. A passing CI or favorable single backtest cannot remove data rights, empirical policy or operational deployment blockers.

## 25. Frontend readiness

Backend contract integration can proceed for implemented account, research, manual portfolio, watchlist and alert modules. Use OpenAPI and frontend-integration.md, preserve monetary strings, source versions, unavailable states and approval/interval metadata. The frontend must not fabricate missing financial information or reimplement critical portfolio calculations. Public launch/recommendation acceptance remains blocked. No frontend was created.

### Remote test scope clarification

The verified code run executed **112 passed, 1 skipped, 1 warning** in its core job; the optional boosting job passed two checks. The skipped check requires cached optional FinBERT weights/runtime, absent in GitHub and executed successfully locally. The warning is Starlette’s preference for httpx2 in TestClient. The encrypted restore test did execute remotely. Local full verification remained **113 passed, zero skipped**. No test was disabled to force these results.
