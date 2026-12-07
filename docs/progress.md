# Progress

Date: 2026-12-06 (Asia/Karachi). Scope: all backend work, no frontend.

## Inspection completed

- Read all 36 PDF pages, including Appendix A. Preserved extracted reference text.
- Confirmed no companion source archive/reference code directory was supplied.
- Found Data/raw/news/All_external.csv (5,731,397,037 bytes) and stock_prices/full_history.zip
  (589,525,596 bytes; 15,388 entries, including macOS metadata).
- Host initially had only Python 3.9; installed uv and isolated CPython 3.12.16.
- Docker command unavailable. No original dataset changed.
- Architecture and phased backend roadmap established; implementation and full profiling in progress.

Actual results and phase gates will be updated after execution. No model, provider or production claims yet.

## Phase 1 validated

- Full profiles: 29,677,722 price rows / 7,693 tickers, 1962-01-02–2023-12-28;
  1,093,854 invalid bars, zero duplicate ticker/session keys. News: 13,057,514 rows,
  75.088% missing ticker, 15,421 full-row hash duplicates; all four summaries empty.
- Full scan runtime 86.93 seconds; peak RSS 2,469,330,944 bytes; zero swaps reported by time.
- Derived price snapshot imported; original SHA256 manifests saved. Column order variation handled.
- Foundation, accounting and temporal tests: 38 passed in 1.76 seconds; Ruff and mypy passed.
- Disposable PostgreSQL 16.16 initialized on loopback port 55432; initial and append-only migrations applied.
- Phase 1 gate met for bounded historical research; current/live data and missing tickers remain unavailable.
- Proceeding to backend research/API/operations validation under expanded user scope; no frontend.

## Phase 2 market research implemented and historically evaluated

- Actual 21-session price panel: 45,773 rows, 13 equities + SPY, 2010 onward.
- Candidate 1535e9ca51904f03b58d40707c2a0c84: 28,327 train / 6,279 calibration / 9,490 holdout rows.
- Training: 2.67 seconds, peak RSS 338,821,120 bytes. Three expanding development folds recorded.
- Relative AUC 0.509775, Brier 0.252238 vs linear 0.249698; excess MAE 0.047305 vs zero 0.047054.
- Candidate not approved. Actual future inference from archived data refused as stale.
- Daily/cohort simulations, cash/equal-weight/momentum/SPY comparisons, cost sensitivity, calibration,
  residual interval coverage, date-block uncertainty and global permutation importance saved.
- Daily top-5 candidate underperformed equal-weight research universe. No tuning against observed holdout.

## Phase 3 fundamentals and macro components implemented

- SEC CIK/facts/submissions adapters, acceptance linkage and conservative date fallback; duration/unit
  filtering, revision retention, earliest-report selection, aligned ratios and release snapshots.
- FRED as-of/vintage normalization and conservative availability; strict temporal joins.
- Unit/contract checks include revisions, first tag availability, same-day exclusion and missing macro values.
- Live SEC not run: monitored contact User-Agent not supplied. Live FRED not run: API key not supplied.
  No real quarterly/macro prediction performance claimed.

## Phase 4 news/event components implemented

- Full raw audit and 19,912 selected, canonical URL deduplicated historical article associations.
- UTC timestamp correction applied after detecting DuckDB inherited the host timezone. Rebuilt news;
  exact UTC timestamp test added. No enhanced model had used the earlier intermediate snapshot.
- Explicit 24-hour publication proxy, separate observed_at, source URLs, candidate-only event rules,
  negation/rumor flags, revision-pinned CPU FinBERT cache and bounded streaming score job.
- Event-study beta is estimated strictly before the event gap. No unsupported handbook events used.
- FinBERT optional runtime installation and real cached-weight smoke validation in progress.

## Phase 5 enhanced and quarterly components implemented

- Strict financial/macro/news joins, matched-coverage ablation runner, first-reported contiguous-quarter
  targets, pooled regression, seasonal/last-quarter comparisons and residual intervals.
- Synthetic fiscal-calendar pipeline and future-availability contract tests pass.
- Empirical enhanced/quarterly acceptance blocked on real reconciled first releases and matched histories.
  Existing news cannot cover the market model's 2021–2023 holdout. No invented earnings or ablation metrics.

## Phase 6 decisions and monitoring implemented

- Fail-closed Buy/Hold/Sell/Wait research policy, deterministic reasons, stale/missing/unapproved gates.
- Persistent owner risk thresholds, concentration and aligned historical-risk summaries, deduplicated
  in-app alerts, missing-mark uncertainty. No outside notification messages or broker calls.
- Current candidate outputs remain WAIT; thresholds have no empirical investment-policy approval.

## Phase 7 portfolio and API implemented and integration-tested

- Decimal average-cost ledger, dividends, fees, splits and cash flows; sequence ordering and full replay.
- PostgreSQL row locking, UUID idempotency/conflict, invalid/backdated rollback, owner filtering and
  append-only DB trigger. Concurrent overspend test permits exactly one of two competing purchases.
- Three Alembic migrations; downgrade/upgrade risk migration roundtrip in isolated disposable schema.
- Actual-data API smoke: company/news/models/backtest/portfolios 200; stale readiness/signals 503;
  cursor pages distinct; auth/malformed requests/body bounds tested.
- OpenAPI and frontend integration documentation provided. No frontend created.

## Phase 8 operations implemented; final verification underway

- Provider retry/quota contracts, capped delays, immutable raw caches, resource leases, durable job runs,
  failure history, single-host schedule and bounded news cadence. No automatic model training/promotion.
- Dockerfile/Compose, GitHub Actions, secret bootstrap, environment/logging/test tooling, backup/runbook.
- Raw SHA256 checks recomputed and match the initial originals. .env permissions 0600 and Git ignored.
- Latest broad run before optional runtimes: 66 passed, 2 optional boosting checks skipped; final run pending.
- Docker runtime/build, public deployment, external-provider credentials and backup restore exercise
  are not represented as executed. GitHub Actions configured but not run remotely.


## Final backend validation and delivery

- Full cached FinBERT inference completed: 19,912/19,912 selected articles, 187.24 seconds, peak RSS
  1,004,552,192 bytes. Zero missing IDs, invalid probability sums or out-of-range sentiment scores.
  Exact model vintage is unverified, so scores are descriptive and blocked from historical forecasting.
- Optional XGBoost 3.4.1 and LightGBM 4.7.0 smoke checks pass with documented Mac OpenMP setup.
- Live no-key Yahoo smoke passed, followed by successful 21-symbol EOD refresh through 2026-12-04.
  Current feature panel: 85,140 rows; 20 research outputs, all WAIT/approved=false.
- Actual-data API readiness and signals now return 200 against the disposable database; company data
  is fresh. Archived stale-data refusal checks remain recorded separately.
- Named snapshot resolution added so historical backtests use the original model's data provenance.
  Backtest after live refresh is identical to the recorded historical result.
- Fixed-protocol market predictions reproduced exactly: max difference 0.0 across 9,490 rows and nine
  prediction/bound columns. Reproduction artifact archives 47 source files and the dependency lock.
- Quarterly inference and event-study CLI/read APIs connected. Synthetic contracts verify availability,
  old financial release rejection, candidate-only outputs and idempotent event provenance.
- Final suite: 73 passed, zero skipped, one Starlette/httpx deprecation warning, 9.75 seconds; statement
  coverage 69%. Ruff lint/format, mypy (48 modules), compileall, OpenAPI and Compose structure pass.
- Configured-secret scan, .env mode 0600, Git exclusions, original checksum preservation and frontend
  exclusion verified. Anonymous provider cache is isolated under var/.
- Remaining acceptance work: SEC monitored contact and FRED/Finnhub credentials; reconciled real
  quarterly first releases, macro vintages, verified event/model vintages and historical membership;
  empirical enhanced-model validation; Docker build/runtime and remote CI; encrypted restore exercise;
  independent model/policy approval and any separate public/multi-user hardening.
- No frontend, broker, real-money trading or external notification integration created. No provider or
  model acceptance beyond the explicit executed evidence is claimed.

Final temporal review also checks calibration at the exact release timestamp and excludes old articles
from fresh windows when a new sentiment model becomes available. Live non-watchlist instruments fail
before network access until security/currency mapping is verified. Final static checks pass, and the
disposable PostgreSQL instance is stopped after the last test run.
# Independent backend completion audit — 2026-12-06

## Work package A: read-only trace and bounded research diagnostics

Read all 36 extracted handbook pages, README, architecture, inventory, inspection, validation,
frontend integration guidance and implementation/test modules. Existing claims were treated as
historical evidence, not current acceptance. No original raw inputs or accepted dataset/model pointers
were changed. `uv sync --locked` completed; optional groups were restored with the locked sync.

`scripts/audit_models.py` executed against the hash-verified historical candidate and immutable feature
snapshot. Recomputed 28,327 train / 6,279 calibration / 9,490 observed holdout rows; fixed logistic and
Ridge comparisons, train/test distributions, year/regime diagnostics, and four matched pre-2019
technical ablations completed. No tuning or promotion used the observed final holdout. Financial,
macro and news/combined ablations remain blocked; historical FinBERT vintage is unverified.

`scripts/audit_coverage.py` completed a full strict raw CSV scan with DuckDB 1 GB managed memory and
one thread. Reconciled 13,057,514 rows -> 19,947 eligible -> 35 canonical duplicates -> 19,912 accepted;
19,912 scored, zero missing scores. Saved company/year/publisher/URL-host/exclusion/duplicate rollups.
Early runs exposed an insufficient 768 MB budget and SQL syntax defects; those failed runs produced no
accepted snapshot or successful result claim. The completed raw hash matches the original report.
Process RSS was not measured for this audit; a managed-memory setting is not an OS RSS guarantee.

Bounded HTTP range probes read 4 MiB in total from the 23.23 GB third file and found AAPL associations
dated October 2023. This demonstrates potential incremental time coverage, not complete usable issuer
coverage or trustworthy historical discovery times. No full dataset download was requested/performed.

## Work package B: supported backend corrections and additions

Added explicit migration 0004, owned editable watchlists, immutable recorded NAV history and bounded
performance reads. Contributions remain separate from P&L; linked Modified Dietz is approximate,
exact TWR is unavailable with intervening flows, XIRR can abstain, and backdated changes invalidate
recorded history. No historical marks were invented. Added monetary response schemas, UTC ledger
normalization, transaction-read sequencing, error schemas and same-session signal lineage checks.
Fixed latest SEC revision selection, SEC snapshot retention, missing benchmark-session checks,
quarterly release ordering and configurable memory/thread bounds.

Initial test attempts exposed the macOS uv/OpenMP environment issue and the pre-existing public-schema
fallback in PostgreSQL fixtures. Isolated fixtures now use only their unique schema; validation moved
to a fresh loopback cluster on port 55433. Legacy disposable migration metadata was restored and its
server stopped. Final test/check results are recorded below after execution; these fixes are not claimed
verified until those checks complete. No frontend files were created.



## Work package C: final completion audit verification and handoff — 2026-12-06

Final locked Python 3.12 suite: **87 passed, 0 skipped, 1 Starlette/httpx deprecation warning,
14.26 seconds; 75% statement coverage**. Actual command used uv run pytest with optional locked
boosting/NLP groups, a thread/OpenMP-only uv environment input, and TEST_DATABASE_URL pointing to the
fresh disposable loopback PostgreSQL 16.16 cluster on port 55433. The test environment never targets
an application/user database. Head-to-base-to-head migrations, public-schema isolation, readiness
failure on an unmigrated reachable DB, concurrent overspend/cross-portfolio UUID collisions, owned
watchlists/history, Decimal contribution accounting and the synthetic ingestion->model->WAIT->risk->NAV
workflow passed. No external-feed or financial-accuracy claim follows from those synthetic tests.

Ruff lint and format (76 Python files), mypy (49 source modules), compileall, OpenAPI generation and
Compose structure passed. Actual outputs are in docs/reports/completion-checks.json. Configured-secret
scan found no matching nonignored file; .env is ignored and mode 0600. Price ZIP/news CSV checksums
match the original source receipts. This is a configured-secret check, not a general penetration or
unknown-secret audit. The final documents and their local links were checked.

Frozen raw classifier AUCs reveal train/later deterioration: relative 0.672512 training vs 0.490225
holdout; absolute 0.681660 vs 0.486108. Original relative/absolute calibrator slopes are negative,
-0.502079/-0.064669. These fits were inspected, not retuned. Four technical ablations used the matched
pre-2019 development protocol; paired 21-date block intervals include zero for all MAE increments.
Fundamental/news/combined performance, quarterly monetary outcomes and verified event impact remain
blocked. Candidate/policy approval remains false and current actions remain WAIT.

All eight requested documents were created/updated; traceability covers 28 primary requirements and
accounting subcontracts. Final local integration is supported with explicit schema/data/unavailable
limitations. Full backend/product, frontend and production acceptance are withheld. Docker/Compose
runtime, remote CI, encrypted restore, public identity/tenant security, licenses and validated models
remain unmet. No frontend files, broker/execution code, fabricated historical values, external messages,
full third-file download, Git commit/push or public deployment were created.

The fresh audit PostgreSQL instance was stopped successfully after verification. No application/API
server or public deployment remains running from this phase. Docker, pg_dump and pg_restore were
confirmed unavailable on PATH. The final generated frontend artifact inventory is empty.


# Financial intelligence continuation — Phase A

Baseline commit e7f9495 had a clean working tree. Reused the reviewed handbook, source and audit
evidence, and inspected current settings/provider/worker/storage/migration/container/CI implementation.
Locked Python environment sync completed. Finnhub/FRED project keys are empty; the user was asked to
configure them locally, without disclosing secrets. SEC identification was configured only in ignored
mode-0600 .env. Actual official Apple Company Facts, submissions and ticker-map requests returned valid
JSON: Apple CIK 320193, 512 US-GAAP concepts, recent 10-K/10-Q/8-K metadata and one historical filings
index. Safe receipt: docs/reports/provider-activation.json; new raw response UUID files preserve inputs.
Docker Desktop 29.10.1 is reachable via its app-bundled CLI, running native Linux aarch64 with an 8 GB
VM budget. The existing GitHub HTTPS remote is configured; remote CI has not yet been executed.

Provider client now supports shared persistent response cache, endpoint failure cooldowns, safe
outcome counters and configurable timeout. SEC spacing is 0.4 seconds (2.5 requests/sec) across shared
state processes, with explicit gzip/deflate headers. Mocked header/cache/circuit/shared-budget/timeout
regressions were added; final checks for this phase follow below. No provider key, SEC contact or raw
credential-bearing URL was written into public documentation/log output.

Phase A activation completed after local key configuration: Finnhub profile/quote/news/earnings/metrics
responded, company-news returned 247 AAPL associations; candles returned HTTP 403 and were not treated
as available. FRED/ALFRED authentication, series, observations, vintage dates, historical as-of and
release metadata calls succeeded. Existing GitHub access works; baseline commit e7f9495 has an actual
successful remote backend-ci run (47650499204). New code has not yet run remotely.

## Phase B: financial source collection and reconciliation

Collected all 20 current CIK mappings with full Company Facts and financial/material filing metadata
from historical pages covering 2008 onward, preserving original/raw responses. First collection yielded
88,089 normalized source observations and 1,061 directly reported quarters. An incremental refresh
reused historical metadata rather than re-requesting all pages. Bank revenue selection explicitly uses
net revenue after interest; inappropriate industrial ratios are suppressed. Original values/units,
concepts, fiscal labels, acceptance/proxy availability and accession lineage are retained. Standalone
quarter labels require matching filing report dates; comparative FY labels are not silently reused.
Visa company-wide EPS is absent; XOM maps to a new holding-company CIK with short history. Neither gap
was filled using invented EPS or an unverified predecessor merge.

Source duration/revision/fiscal and ratio reconciliation checks: 24 selected tests passed; updated
macro/statement unit checks: 8 passed. Mypy passed 54 source modules at that point. Same-filing YTD
differencing excludes EPS and cross-vintage inputs. Actual ratio timeline/reconciliation outputs are
being produced before advancing to macro collection. Earlier pagination guard failures promoted no
accepted snapshot and are not represented as successful runs.

Phase B completed: the incremental collection made zero new historical-page requests, retained 88,242
source facts and 1,061 direct quarters, with 866 revenue/income/EPS-complete quarters. Reconciliation
produced 14 explicitly same-filing derived quarters, ratio timelines for 20 companies and zero release
order inversions. Detailed coverage is in financial-data-reconciliation.md and its JSON receipts.

## Phase C: macro integration

Authenticated FRED/ALFRED collection completed all 12 candidate series: 227,369 accepted real-time
observation rows. Daily-series 2,000-vintage response limits required bounded five-year windows and
pagination. Earlier failed attempts promoted no accepted snapshot; immutable source pages were reused.
Rows with observation dates after claimed vintage dates (VIXCLS) were quarantined, not silently assigned
fictional release times. VIX's affected history is excluded from PIT feature eligibility. Date-only
vintages use explicit next-day UTC availability proxies; clipped boundary as-of snapshots are flagged.
Revision counters distinguish changed values from duplicate window-boundary values. Synthetic macro
revision/missing/stale/future-date checks pass; full regression results follow after integration.
A new research protocol was locked before outcome comparisons: 2021-2023 is exposed development,
2025 onward is final evaluation only after freezing selection, and retrospective NLP is never promoted.

## Phase D: news and corporate event intelligence

All 20 company news feeds were synchronized. Current intelligence has 22,623 associations (2,711
new), 152 near-duplicate associations, 22,471 clusters and 2,011 candidate multi-company associations.
FinBERT scores retain artifact/tokenizer/inference/text/processing provenance and hash-before-load.
23 candidate event types and official 8-K filing-item evidence are separate from verified narratives.
The pinned HF revision's primary-source date is 2026-10-12; historical training cutoff is not established
and retrospective 2015-2020 NLP cannot pass approval. Extended event windows are 1/3/5/10/30 full
sessions; dates before a full post-disclosure session are not used as if the event preceded the open.
Selected news/event/feature tests passed (16-test and 22-test checks); no sentiment/event accuracy or
causal impact claim follows from those tests.

## Phase E: features and protocol

Created separate version-two panels for 7/30/90 sessions: 85,140 rows each. Retrospective news panel has
30,220 input rows; all eight feature-arm intersection has 8,418 rows. Technical RSI/MACD/Bollinger/ATR/
EMA/drawdown/gap features are trailing with missing-bar resets. Financial and macro joins enforce
strict availability and age limits; original features/model artifacts remain unchanged. The protocol
was locked before outcome comparisons; 2025+ is reserved until frozen selection. One Ridge development
smoke used 13,755/6,435/9,794 purged rows and remains unapproved. Full family/ablation/financial trials
are running serially under the heavy-job lease, with two numerical threads.

## Continuation Phase F/G/H work package — 2026-12-06

- Completed locked v2 development comparisons and untouched 2025+ final evaluation. Serialization failed before final fitting on undefined development Spearman correlation; preserved frozen choices and recovered existing artifacts using an explicit one-use resume claim. No final-based retuning. Full positive/negative results and uncertainty are in the new research reports. All candidates remain unapproved.
- Executed 993 non-overlapping development-only filing association studies across 19 issuers. Official filing metadata is distinguished from verified event narratives; no causal severity model.
- Wrote 52 current financial candidate forecasts; stock inference abstained on all 60 company/horizon combinations because required complete inputs were absent.
- Added holding evidence, deterministic deterioration/drawdown review alerts and Decimal hypothetical scenarios. Added paginated immutable-snapshot statement/indicator/macro/news/event/forecast contracts and operational status routes.
- Added explicit Alembic 0005 accounts, Argon2id password hashing, expiring opaque access tokens, rotating refresh credentials, replay family revocation, logout/all, disabled-by-default registration, role-gated admin reads, persistent limits and explicit CORS. Disposable native PostgreSQL account tests: 3 passed.
- Full preliminary suite: 103 passed, 2 optional boosting failures from the missing macOS OpenMP runtime environment. A corrected run with the documented runtime environment is in progress; failures are retained, not skipped.
- Upgraded filelock/Transformers after final training; original research locks remain archived. Installed-environment pip-audit found no known vulnerabilities. Pinned/hash-verified FinBERT loaded and scored a labeled synthetic compatibility fixture under the upgraded dependency set.
- Docker ARM PostgreSQL container actually started after image download; full image build, disposable Docker integration tests and encrypted restore exercise are in progress. No production acceptance claim.

## Continuation Phase I acceptance checks — 2026-12-06

- Native ARM PostgreSQL container started on an isolated loopback port. Full current suite against that disposable PostgreSQL: **112 passed, 0 skipped**, 69% overall coverage. This includes account isolation/revocation, database cross-worker lease, immediate abandoned-job recovery, three-attempt dead-letter handling, migration roundtrip, and actual backup restoration. No failing test was suppressed.
- Encrypted pg_dump custom archive used an exported repeatable-read snapshot. Fernet authentication, owner-only key/archive permissions, pg_restore into a fresh restore_* database, all row-count/schema/hash checks and Decimal ledger replay matched. Existing-target and authenticated-corruption rejection passed. Synthetic seven-transaction fixture only; original working database untouched. Receipt: reports/backup-restore-v2.json.
- Current profiles were collected for all 20 companies; labels are current Finnhub industries, not historical GICS sectors.
- Growth objectives completed 21 additional development-only fits. Final results were not reused; these new objectives require future holdout evidence.
- Extended worker schedules now cover statements/reconciliation, macro, profiles, financial feature generation, opt-in candidate inference, portfolio valuations and review alerts; optional NLP is explicitly reported unavailable if its runtime/revision is absent. Training is opt-in, development-only and cannot approve/activate a policy.
- ARM backend image build is executing with actual dependency downloads. Isolated Compose runtime/restart checks and remote CI remain pending until their observed receipts are recorded.

## Continuation Phase I/J final verification — 2026-12-06

- **113 passed, 0 skipped**, latest local full suite 15.75 seconds; prior full coverage run 69%. Ruff lint/format, mypy (67 source modules), compileall and current OpenAPI checks passed. Explicit uv sync --locked and optional boosting/NLP sync executed. No original successful tests removed.
- Strict installed-third-party collection exposed cryptography 47 advisories after backup encryption was added. Upgraded to 51.0.1; 118 installed third-party distributions now have zero known audit findings. Original audit JSON is preserved. Only the unpublished application is excluded from PyPI matching, with source checks retained; no CVE ignored. The collector emits hash-pinning advice, while exact versions remain in uv.lock.
- Actual ARM canonical image build passed. Updated builds used that trusted local image as builder input and synchronized the frozen lock. Empty read-only curated mounts initially crashed API initialization; directory creation was moved to writers and the regression test passed. Deployed API initially lacked logging configuration; lifespan initialization fixed it and actual structured request logs were verified. Worker now fails startup before migrations and writes a heartbeat.
- Isolated Compose migration 0005, account bootstrap/login/me, private-route rejection, missing-research readiness 503, worker monitor/valuation jobs and synthetic ledger checks passed. API/worker stop exit codes both 0; database restart retained access sessions and ledger rows; schedule state prevented duplicate jobs. Nonroot/read-only root/data and cryptography 51.0.1 were inspected. Original working database was not migrated or overwritten; deployment still requires explicit migrations.
- Actual GitHub Actions **47661197153**, code aa0eab1, succeeded including dependency sync, lint/format/types/compile, secret scan/audit, PostgreSQL/restore tests, migrations, OpenAPI and Docker build; optional boosting job succeeded. Prior workflow-context and unpublished-package collector failures were fixed, not hidden.
- Both original historical input SHA256 hashes match the recorded originals. No frontend, brokerage, real-money execution, original-data mutation, paid API or third large news dataset.
- All 20 policy signals remain WAIT. Public production and empirical financial-policy acceptance remain withheld; requirement classifications and the full 25-point completion report state the remaining gaps.

### Remote test scope clarification

The verified code run executed **112 passed, 1 skipped, 1 warning** in its core job; the optional boosting job passed two checks. The skipped check requires cached optional FinBERT weights/runtime, absent in GitHub and executed successfully locally. The warning is Starlette’s preference for httpx2 in TestClient. The encrypted restore test did execute remotely. Local full verification remained **113 passed, zero skipped**. No test was disabled to force these results.

## Focused research/data continuation — 2026-12-07

### Input and source package

- Traced all 60 strict v2 abstentions through source/vintage clocks, exact-year CPI transformation, point-in-time feature joins and eligibility. October 2025 CPI is genuinely missing following the BLS collection shutdown; October 2026 YoY therefore remains unavailable. No monthly fill/revision substitution. Added exact-calendar lag checks and repaired insurance-vs-bank revenue mapping in both normalizers and future collector merges.
- New cached-source v3 financial snapshots preserve restatements and original observations; source CIK/SIC lookup makes worker refresh independent of repository report files. Actual five-horizon refresh passed. Forward P/E and historical valuation percentiles remain explicitly unavailable. Current provider-reported PE/PS/PB cover 20, dividend yield 19, and industrial FCF/EV/EV-EBITDA/debt/liquidity measures 18 companies. Components are not independently reconciled; bank/insurer exclusions remain.
- Accepted five official narrative source documents, eight rule candidates; blocked unusable DOJ content. Exact raw bodies stay local, review packet has zero human labels and accuracy null. Filing metadata, source text and independently reviewed meaning remain distinct.

### Development research and prospective package

- Ran 17 fixed-parameter development-only fits using pre-2018 training, 2018–2019 calibration and 2020–2023 development, purged labels and five-session boundary embargoes. Added 180/252-session objectives. Current historical valuation arm remains blocked by unverified comparable vintages. Every frozen v2 report is byte-identical to 8aad0cf; exposed final outcomes were not retuned/re-run.
- Combined return MAE underperformed fixed training means at 90/180/252. Volatility MAE improved on trailing volatility; drawdown uncertainty intervals include zero and volatility intervals under-cover nominal 90%. Downside Brier beats the prior only at 252. No predictive approval follows. Reports include paired date-block uncertainty and all arm metrics.
- Reproduced every saved combined development prediction exactly after immutable feature-file/model hash checks. Legacy in-memory IPC digests differ after Parquet roundtrip; this noncanonical fingerprint limitation is disclosed and original manifests retained.
- Explicit Alembic 0006 adds append-only predictions/outcome vintages and private notification state. Actual batch has 100 available estimates (60 at old horizons plus 40 long), zero failed/unavailable, all unapproved WAIT, zero matured outcomes. The strict v2 models still abstain 0/60. Native optional missingness is a separate candidate, not repaired CPI. Recorded 100 novel-CPI-missing flags and 155 five-SD input flags.
- Worker refresh, deterministic daily batches, failed/unavailable attempt retention, post-commit immutable replication, complete-session settlements, frozen baselines, calibration/interval coverage and drift monitoring are implemented. Synthetic matured-vintage and worker failure tests pass; months of unattended real settlement are not established. Actual prospective DB and replicas are retained separately from the owner's working database.

### Contract and verification package

- Added typed valuation/reconciled-statement/narrative/research-availability/shadow/model contracts; bounded source filtering, sort allowlists, UTC clocks and source-age interpretation; private pages and ledger sequence watermarks; private approved-state transition notifications clearly labeled rule-based. No frontend files or real BUY/SELL.
- Actual read-only API smoke: 11 new routes returned 200 against source-backed local snapshots and the prospective DB. A real Polars source-timezone mismatch was fixed and regression-tested. Actual five-horizon serving refresh exposed absent legacy bank-policy manifest metadata; fallback now uses cached official SEC SIC, with a targeted restatement-preservation test.
- `uv sync --locked` ran successfully at start. Ruff lint/format (130 files), mypy (78 modules), compileall and OpenAPI export passed. Final complete native-PostgreSQL suite: **126 passed, 1 skipped, 19.25 s, 66% statement coverage**. The local skip is the Docker-dependent backup exercise because the daemon is unavailable. Optional boosting and cached NLP checks ran locally. After the last vintage-union adjustment, targeted source tests passed **8/8**. No existing regression test was removed.
- Secret/contact scan passed; ignored raw/model/state/env files are excluded. The dependency lock is unchanged. Remote CI for this continuation will be recorded after the code commit; prior CI and ARM deployment evidence are not reused as proof of these changes.
- Focused eleven-part result and limitations: [research-v3-completion.md](research-v3-completion.md); machine-readable local evidence: [validation-v3.json](reports/validation-v3.json). Frontend contract integration can proceed; approved financial recommendations and public production acceptance remain withheld.

### Final focused CI receipt — 2026-12-07

- Executable code commit `66e877f` passed [GitHub Actions 47759809095](https://github.com/ahsanz2006/MarketMind/actions/runs/47759809095): dependency sync, lint, format, mypy, compilation, secret/dependency scans, PostgreSQL regressions/migration roundtrip, OpenAPI consistency and runtime image build all succeeded. Core **126 passed, 1 skipped, 1 warning, 22.88 s, 67% coverage**; optional boosting **2 passed**. The remote skip is cached optional FinBERT (ran locally); the warning is Starlette's TestClient httpx deprecation. No failing check was bypassed.
- The existing encrypted-restore fixture now includes nonempty synthetic prediction, settlement and composite-key notification-state rows; full fingerprint/Decimal replay matched after actual restore. This is targeted new-schema validation, not a repeat of the prior broad infrastructure audit.
- Final candidate semantic check explicitly distinguishes completed acquisitions from proposed agreements. Source rules remain unreviewed candidates, not verified narrative truth. Eight targeted source/semantic tests passed locally after this assertion; the full final code also passed remotely.
- Added CI receipt and replaced pending CI status in local validation evidence. The final documentation commit records the verified executable-code commit without claiming its own self-referential CI receipt. No executable changes follow `66e877f`; all policy actions remain WAIT and real prospective outcomes remain unmatured.
