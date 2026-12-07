# MarketMind research and data completion — 2026-12-07

This continuation covers research, source data and additive backend contracts on `codex/backend-intelligence-v2`. The prior infrastructure acceptance is not repeated. Software availability, numerical research estimates and approved investment policies are separate states. Every current research estimate remains **unapproved / WAIT**. No frontend, orders, paid subscriptions or original raw-file edits were introduced.

## 1. Missing inputs: cause and resolution

The cached CPI annual denominator for October 2025 is null; October 2026 CPIAUCSL is 337.476 (November 10 vintage, conservatively available November 11). The October 2025 missing row carries a December 18 vintage, conservatively available December 19. These are source vintage/publication clocks, not historical observations by this system. Missingness survives ingestion, exact-year transformation, strict availability joins and inference; division by a missing annual denominator must stay unavailable. BLS explains the [October 2025 shutdown collection gap](https://www.bls.gov/cpi/additional-resources/2025-federal-government-shutdown-impact-cpi-faq.htm) and the corresponding unavailable 12-month comparison in its [CPI release](https://www.bls.gov/news.release/cpi.htm).

The transformation now requires the same calendar date in the prior year, with February 29 mapped to February 28. The old 350–380 day search could select a neighboring daily observation. It never fixes the absent CPI month. No neighboring-month fill, invented CPI, future revision or replacement with latest revised history was used. Tests include a later revision that becomes usable only after its own availability time.

A real company mapping defect was repaired: the SIC financial-institution policy included insurers but forced bank net-interest revenue even when that concept did not exist. Both statement and legacy normalization now prefer net-interest revenue only when the source has that concept; UnitedHealth revenue is retained. Cached source repair writes separate v3 snapshots, keeps original observation times and restatement records, and leaves frozen v2 inputs intact. Recurring refresh obtains CIK/SIC from source records, without requiring repository report files.

Remaining strict-input gaps include direct liabilities coverage for AMZN/KO/WMT, standalone-quarter freshness for COST, and diluted EPS coverage for Visa. Annual statements are not silently substituted into quarterly features. See [per-symbol diagnosis](reports/prediction-input-diagnosis-v3.json) and [source repair](reports/financial-input-repair-v3.json).

## 2. Forecast availability before and after

| Scope | Before | After this work | Approval |
|---|---:|---:|---|
| Frozen strict v2, 20 companies × 7/30/90 sessions | 0/60 | 0/60 | None; WAIT |
| Separate v3 research candidates, same 60 combinations | Not issued | 60/60 available | None; WAIT |
| New 180/252-session research combinations | Not issued | 40/40 available | None; WAIT |

The v3 candidates explicitly train native HistGradientBoosting missing-value routing for optional macro/financial features. Required technical inputs remain mandatory; no absent economic observation is fabricated. This is a new candidate definition and an investigation of missingness robustness, **not a repair or approval of the strict v2 models**. Current CPI missingness is novel relative to training and is prominently flagged. The first real prospective batch contains 100 available, zero unavailable and zero failed records. Failure/unavailability paths are separately tested with synthetic inputs. No future outcomes have matured.

## 3. Valuation coverage

Current provider observations are decimal strings with source fields, body hashes, observed/available times and explicit status/reason. Finnhub ratios are provider-reported and **not independently reconciled** from price, diluted share basis, trailing periods and debt/cash components. FCF yield is the inverse of reported price/FCF, in fractional units; dividend yield retains provider percent units. Enterprise value uses Yahoo's explicit USD field with matching quote and financial currencies; unspecified Finnhub EV scaling was not guessed.

| Metric | Available / 20 | Treatment |
|---|---:|---|
| Trailing P/E, price/sales, price/book | 20 each | Provider-reported |
| Dividend yield | 19 | One source null remains unavailable |
| FCF yield | 18 | Derived from provider price/FCF |
| Enterprise value, EV/EBITDA, debt/equity, current ratio | 18 each | Industrial definitions suppressed for JPM and UNH |
| Forward P/E | 0 | Comparable forward EPS horizon, consensus vintage and components unverified |
| Historical valuation percentile | 0 | Comparable monthly point-in-time price/share/earnings basis unverified |

The percentile function requires at least 24 verified comparable monthly observations known by cutoff. Current ratios are never backfilled into past research. A next-quarter earnings estimate is not multiplied by four to invent annual forward earnings. Financial-institution suppression is conservative; banking/insurance capital and regulatory solvency ratios need separate source definitions. [Coverage and hashes](reports/valuation-coverage-v3.json).

## 4. Corporate event intelligence

Added official-text candidate rules for executive departure/appointment, earnings surprises, guidance up/down/withdrawal, investigations, lawsuits, acquisition stages, products and financial deterioration. A proposed agreement is distinct from a completed acquisition; an earnings release alone is not a surprise. Evidence records include document hashes, bounded text offsets/excerpts, uncertainty and source clocks. Acquisition/leadership filing metadata is still distinct from independently verified narrative meaning.

Actual collection accepted five Apple, Nvidia, UnitedHealth and SEC documents and produced eight candidates. The DOJ article returned unusable content to the backend and is explicitly blocked, despite its public landing page being discoverable. Content is size/rate bounded, official hosts and redirects are allowlisted, and raw response bytes are retained locally. Publication years do not backdate the system's observed_at or research availability.

A small free-source review packet exists in [the event report](reports/narrative-events-v3.json), but **zero documents have independent human labels**. Accuracy is null. The evaluation function requires at least 30 independent reviewed documents; that minimum alone would not establish coverage across all categories. This convenience sample has category imbalance and visible candidate errors (for example, a product mention on a CFO page). No severity, causal return effect or distress accuracy is claimed.

## 5. Long-term research

The [fixed v3 protocol](reports/research-protocol-v3.json) precedes the runs: training before 2018, calibration in 2018–2019, development in 2020–2023; all labels end before 2024, with purging and a five-session embargo at boundaries. Parameters were fixed; there was no search or final-based model selection. Seventeen candidate fits compare technical/momentum, fundamental growth/margins/leverage, macro and filing-count arms at 90/180/252 sessions; 7/30 sessions use combined candidates only. Historical valuation comparison is explicitly blocked by missing comparable vintages. Narrative event candidates are not falsely treated as historical verified event features.

The previously exposed 2025+ v2 final results, including the 46.04% simulation, remain frozen. They are not new evidence or a reason to deploy. Combined candidates were fixed for prospective recording regardless of development scores. All comparisons below are **development-only**, on the same required-technical eligible populations. MAE is in return fractions; lower is better.

| Horizon | Eligible rows | Technical | Fundamentals | Macro | Filing events | Combined | Training mean |
|---|---:|---:|---:|---:|---:|---:|---:|
| 90 | 18300 | 0.13277 | 0.14176 | 0.13416 | 0.12914 | 0.14290 | 0.12827 |
| 180 | 16500 | 0.21151 | 0.22650 | 0.18967 | 0.20468 | 0.22065 | 0.20152 |
| 252 | 15060 | 0.27045 | 0.27886 | 0.23025 | 0.25167 | 0.26159 | 0.24902 |

Combined return MAE is worse than the fixed training mean at all three horizons. Macro-only results improve on that baseline at 180/252 sessions, but these exposed development comparisons do not select or approve a winner. Overlapping labels, one survivor-selected watchlist, retrospective adjusted prices and limited regimes constrain inference. All saved combined development predictions were reproduced exactly from hash-verified immutable feature files and trusted local model artifacts. The legacy in-memory IPC digest is not canonical after Parquet roundtrip; its mismatch is disclosed, and original manifests were not rewritten to hide it. [Full metrics](reports/development-research-v3.json), [numerical verification](reports/model-input-verification-v3.json).

## 6. Risk model results

Dedicated regressors predict annualized open-to-open realized volatility and maximum forward open-path drawdown; downside classifiers predict a minimum adjusted-low return below −8% during the held interval. These are market-risk objectives, not bankruptcy/insolvency models. Financial-distress failure labels and event-severity ground truth are absent. Existing concentration, deterioration, drawdown and event-review alerts remain descriptive rules.

| Horizon | Volatility MAE | Trailing 21-session baseline | Drawdown MAE | Training-mean drawdown | Downside Brier | Prior Brier |
|---|---:|---:|---:|---:|---:|---:|
| 90 | 0.07218 | 0.09853 | 0.06185 | 0.06380 | 0.27826 | 0.27006 |
| 180 | 0.07013 | 0.10242 | 0.07504 | 0.07853 | 0.27006 | 0.26972 |
| 252 | 0.07117 | 0.11057 | 0.08526 | 0.08963 | 0.25797 | 0.26671 |

Date-block bootstrap paired MAE deltas favor volatility over trailing volatility at all three horizons; the drawdown intervals include zero. Nominal 90% volatility interval coverage is only 84.88%, 81.95%, 83.80%; drawdown coverage is 87.84%, 87.65%, 92.52%. Downside Brier is worse than the training prior at 90/180 sessions and better at 252, with material calibration gaps. None is a validated investment policy. [Uncertainty evidence](reports/risk-uncertainty-v3.json).

A prior v2 prose description called downside an end-horizon loss. The preserved code actually used the intrahorizon minimum adjusted low. This is a documentation erratum; frozen v2 code/results were not changed. Open-path drawdown also does not measure every intraday peak-to-trough move.

Private signal-transition notifications now compare approved policy states, suppress first-sighting alerts, deduplicate changes and enforce portfolio ownership. Unapproved actions resolve to WAIT. Their `notification_class=rule_based_state_change` distinguishes notifications from predictive estimates. No live BUY/SELL was created.

## 7. Prospective shadow evaluation

Alembic `0006_shadow_research` adds append-only prediction and settlement tables plus private current notification state. Database triggers reject prediction/outcome edits and deletions. Batch IDs provide idempotency and reject conflicting selections. Records preserve actual UTC issuance, feature cutoff, model/artifact/baseline hashes, exact serving feature snapshot, source versions, feature vector/hash, frozen baselines, optional missingness, failures and descriptive drift flags. Trusted model hashes are checked before deserialization. Entry must be the next XNYS open strictly after actual issuance; missed entries are unavailable, never backdated.

The real batch `cde7b360-9bbb-4031-99be-ae59bd73d793` contains 100 records for 20 companies × five horizons, entering December 7, 2026. It has 100 novel-missing-input flags (CPI) and 155 outside-training-five-standard-deviation flags. Counts are flags, not independent significance tests. It has **zero matured outcomes**, so rolling evaluation is explicitly unavailable rather than zero accuracy/performance. [Issuance receipt](reports/prospective-shadow-v3.json).

Settlements require complete company/SPY XNYS price grids and append separate bars-snapshot vintages. Rolling metrics select latest outcome vintages, avoid duplicate model/symbol/horizon/entry cohorts and compare MAE, Brier, reliability bins and interval coverage against baselines frozen at issuance. Volatility uses the issuance-time trailing-21 baseline; other regression/prior baselines come from training. Overlapping cohorts remain dependent. Bounded limits are exposed; no statistical guarantee or automatic policy approval is produced.

The CLI/worker commits database rows before Parquet replication and forecast publication. API writes only the database because API data mounts are read-only. A failed feature refresh records failed predictions; it cannot fall back to stale features. Same-session deterministic worker batches do not continually retry failed forecasts. A fresh session or explicitly separate operator-reviewed batch is needed. Five serving horizons were actually refreshed without retraining; frozen selections still refer to their original training snapshots. [Refresh receipt](reports/shadow-refresh-v3.json).

The local research cluster is retained at `var/postgres/research-v3-cluster` on loopback port 55436, with the immutable replica under ignored `Data/curated/shadow_predictions`. It is separate from the owner's working database. Future ongoing evaluation requires the operator to run the migrated worker against the retained database and writable worker data/state volumes, with `var/candidate-selection-v3.json` and trusted local artifact directories installed. The API/CLI never accepts an arbitrary model path. The scheduler opts in when that fixed selection file exists; it refreshes source features and settles matured cohorts hourly under the existing single-job leases. Source collection and long-lived worker operation still need continued operator uptime; this session does not prove months of unattended collection.

## 8. API contracts

OpenAPI adds typed reconciled statements, valuation metrics, narrative candidates, available/unavailable/failed research forecasts, shadow records and model performance. Research forecasts have nullable estimates, missing-input reasons, uncertainty intervals, schedule dates, lineage, approval and WAIT fields. No available forecast implies an approved signal.

Snapshot queries support bounded paging, immutable snapshot IDs, nonfuture cutoffs, applicable symbol/horizon/metric/series/event-type/status filters, date ranges and allowlisted sorting/direction. Unsupported filters/sorts are rejected. Additive private pages cover portfolios, watchlists, recorded valuations, ledger transactions and alerts; transaction sequence watermarks exclude later backdated inserts across pages. Legacy compatible endpoints remain, with their documented bounds. Existing news cursors and portfolio performance calculations remain intact. API freshness reports snapshot age separately from economic-period freshness. See [API contract](api-contract.md) and [frontend guide](frontend-integration.md).

## 9. Actual checks and CI

Local checks and remote receipts are recorded in [validation evidence](reports/validation-v3.json) and [progress](progress.md). The final executable code at `66e877f` passed [GitHub Actions 47759809095](https://github.com/ahsanz2006/MarketMind/actions/runs/47759809095): 126 passed, one optional cached-NLP skip, one Starlette deprecation warning, 22.88 seconds, 67% statement coverage; the separate boosting job passed two checks. Encrypted restore preserved nonempty new shadow tables, and the runtime image build passed. [Machine-readable CI receipt](reports/github-actions-v3.json). Local final suite: 126 passed, one Docker-dependent backup skip, 19.25 seconds, 66% coverage. The initial complete suite after the first changes passed 124 tests with one backup-test skip because the local Docker daemon was unavailable. Subsequent targeted coverage includes timezone-safe snapshot reads, insurance revenue, exact-year CPI, historical percentile prerequisites, narrative hard negatives, immutable outcome vintages, ownership, ledger watermarks, cached SEC source/restatement preservation and worker refresh failures. Disposable PostgreSQL schemas are migrated explicitly; actual prospective records remain outside those schemas.

Eleven authenticated read-only API routes passed against real local source snapshots and the retained research database. Five combined model development predictions reproduce with maximum absolute difference zero at every saved row. No test, price, metric or accuracy result is fabricated. The unchanged dependency lock is retained; the prior ARM deployment audit is not repeated.

## 10. Remaining limitations

Strict v2 forecast inputs remain incomplete. V3 optional missingness is novel in current CPI and carries drift flags. All estimates lack independent prospective empirical approval. Forward valuation, historical valuation percentiles, source-reconciled ratio components, regulatory capital/solvency metrics and independently reviewed narrative/severity labels remain unavailable. No historical constituent/delisting dataset exists, so survivorship bias is not eliminated. Adjusted price history is retrospective; source publication proxies do not establish historical observed_at. Sample dependence, multiple development comparisons, calibration undercoverage and limited regimes constrain the research results. A one-session real shadow record plus synthetic matured settlements cannot establish real future predictive performance.

## 11. Frontend readiness

The owner can implement research/data, manual portfolio, alerts and account flows using the supported typed contracts. Display availability, missingness, source age, uncertainty and approval separately; use returned snapshot/cutoff/watermark values for paging. Distinguish official-source candidates and filing metadata from verified narrative meaning, and rule-based alerts from predictive models. No frontend files were created. A frontend can expose the implemented research safely; the product is **not ready to present approved investment recommendations**, automatically infer actions or claim predictive profitability. Legacy endpoints and operational limits still apply; use the additive pages where supported.
