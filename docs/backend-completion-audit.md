# Independent backend completion audit

Audited 2026-12-06. **Needs revision for full backend acceptance; usable within the verified local,
single-owner research scope. Production acceptance is not granted.** No frontend was created.
This audit supersedes earlier broad completion/readiness language in the README, inventory and
validation notes. Historical evidence remains labeled separately from checks rerun in this phase.

## Scope and evidence

Reviewed the 36-page handbook through its preserved extraction, README, architecture, inventory,
dataset inspection, research/validation reports, integration guide, all implementation modules,
migrations, deployment configuration and test modules. Requirements were traced to executable code,
HTTP routes, Parquet/model or SQL storage, and named tests in
[requirements-traceability.md](requirements-traceability.md). Documentation alone was not counted as
implementation. No original raw file, historical model artifact or active analytical snapshot pointer
was rewritten. New experimental models are isolated under ignored `Data/audit_models/`.

Current evidence includes [model diagnostics](reports/completion-model-diagnostics.json),
[coverage reconciliation](reports/completion-coverage/summary.json),
[third-file range probe](reports/third-dataset-probe.json), and the final check receipt described in
[production-readiness.md](production-readiness.md). The tests use explicitly synthetic financial data;
their success is a software contract result, not evidence of profitable forecasts.

## Previously missing or incomplete functionality

Editable owner watchlists, persisted portfolio NAV history, portfolio return APIs, company technical
indicator delivery, and a bounded research scanner were absent. Existing performance functions had no
stored-history/API integration. Transaction reads omitted the durable sequence promised by the guide.
Price, financial and quarterly monetary responses were opaque dictionaries with JSON numbers. OpenAPI
advertised the framework's default validation envelope despite a custom runtime error handler.

More consequential defects were demonstrated by source traces and regression tests: same-session price
refresh could leave superseded predictions readable; SEC tag preference could select an older value
over a newer available revision; partial SEC refreshes discarded other issuers from the current view;
benchmark features/labels could bridge missing benchmark sessions; and quarterly release chronology
was not validated. The PostgreSQL test search path could fall back to `public`, allowing a pre-existing
migration table to bypass clean schema creation. Settings permitted more than two analytics threads and
unbounded DuckDB memory configuration. Database readiness checked connectivity without schema
revision, and concurrent cross-portfolio UUID collisions could surface as a generic DB error.

The main empirical gaps were already present: no validated financial forecasts, no usable historical
fundamental/news/combined comparison, no verified event corpus or event severity model, and no approved
investment policy. An always-WAIT inference implementation was incorrectly easy to mistake for a
completed four-action decision workflow. A fixed watchlist was easy to mistake for a market-wide
scanner. No public identity system, actual container execution, or backup restore evidence existed.

## Implemented and checked in this phase

- Migration `0004_watchlists_valuations` adds owner watchlists and append-only valuation snapshots.
  CRUD operations enforce owner isolation. User lists do not silently expand the approved ingestion
  universe or establish historical membership.
- Recorded NAV APIs retain ledger fingerprints and price snapshot provenance. Cash-only records work
  without quotes; open positions require complete current marks. Performance excludes external capital,
  returns a labeled linked Modified Dietz approximation, handles unavailable XIRR, compares recorded
  SPY adjusted closes, and invalidates affected snapshots after backdated ledger additions. No historic
  NAV, FX rates, or exact cash-flow-time valuations were invented.
- Typed monetary response schemas serialize prices, facts and quarterly estimates as decimal strings.
  Ledger timestamps normalize to UTC; transaction reads include sequence. Custom error envelopes are
  documented. `/ready` separately documents its structured 503 readiness body.
- `/v1/companies/{symbol}/technicals` exposes the nine dated technical features. `/v1/scanner` ranks and
  filters current research-watchlist predictions with explicit unapproved/WAIT metadata. It is **not a
  market-wide scanner**.
- Fixed readiness schema validation, cross-portfolio UUID collisions, and the temporal, snapshot
  lineage, retention, resource configuration and PostgreSQL fixture
  isolation defects above. Direct SEC/macro/news CLI work now shares the heavy-job lease.
- Added complete source coverage/exclusion/duplicate rollups and frozen-model diagnostics, fixed
  baseline comparisons, four development-only technical ablations and paired date-block uncertainty.

## Empirical findings

The existing 21-session candidate remains unapproved. Relative Brier **0.252238** loses to logistic
**0.249698** and the training-prior **0.249529**. Excess-return MAE **0.047305** loses to the training
mean **0.046974**. Absolute-return Brier **0.246649** loses to logistic **0.243231**; downside Brier
**0.150430** loses to logistic **0.147994**. Downside discrimination is measurable, but it does not
establish calibration, decision utility or independent approval. Regression train/holdout gaps and
2022 deterioration support instability/overfitting concerns; they do not identify a unique causal
explanation. See [model-evaluation.md](model-evaluation.md) for targets, baselines, intervals, costs,
features, regime results and limitations.

Only **0.1525%** of raw news associations were selected, principally because **9,804,627** rows have no
company association and **3,226,987** belong outside the fixed watchlist. Another **5,953** associated
watchlist rows fall outside 2015–2020. There are **19,947** eligible rows and **35** duplicate canonical
associations, giving **19,912** accepted articles. All **19,912** were scored; **zero** are missing
scores. None has verified historical sentiment-model availability. Selected news covers 16 of the 20
watchlist symbols, very unevenly. See [data-coverage.md](data-coverage.md).

## Remaining blockers and acceptance

Full acceptance requires reconciled issuer fiscal calendars/first releases, macro vintages, verified
historical NLP availability and event truth, matched multimodal evaluation under a newly reserved
protocol, and independent policy approval. The existing 2021–2023 final holdout is already observed
and cannot be recycled as untouched evidence. Historical membership/delistings and price/action
vintages remain absent; survivorship bias remains.

SEC needs a monitored contact User-Agent; the implemented Finnhub and FRED adapters need their free
keys. These were absent from local settings. The third FNSPID file demonstrably contains newer AAPL
associations, but its complete usable coverage and overlap are unverified. Obtain a targeted,
schema-mapped subset and audit incremental coverage before requesting a full 23.23 GB download.
This does not solve fiscal outcomes, event truth, discovery timestamps or model vintage.

Docker/Compose execution, remote CI, encrypted restore, load/security testing, public identity/tenant
controls and data redistribution clearance are unverified or incomplete. The base image is pinned,
but the uv build-stage image and CI actions still use version tags. There is no approved active model
or operational model rollback pointer. Exact TWR with flows, historical FX, ledger correction events,
automatic corporate-action reconciliation, and a raw-price/delisting execution simulator remain absent.

Frontend work may consume the local APIs and their unavailable/WAIT states. It cannot assume every
future screen has validated data or a fully specified production contract. See the updated
[frontend integration guide](frontend-integration.md). **Local integration is supported; complete
product, model, frontend and production acceptance remain withheld.**

## Review coverage record

The scoped inventory is the 28 requested primary requirements, their accounting/forecast subcontracts,
three saved model/evaluation reports, and the raw-to-selected news reconciliation. All primary source
modules were read; automated execution is not complete branch coverage. No dashboard rendering applies.
The following records remaining demonstrated gaps, rather than an overall accuracy percentage.

| Category | Observed defects | Assessment |
|---|---|---|
| Usefulness and completeness | See requirement statuses / 28 | Matrix distinguishes functional verification from empirical acceptance; blocked modalities remain explicit. |
| Analytical clarity | 0 / 3 evaluation reports | Targets, monetary units, observed holdout and research-proxy limitations identified; no profitable-signal claim. |
| Visual/interaction consistency | N/A | Backend-only request; no UI created or tested. |
| Source authority | Unknown / full external truth corpus | Source hashes and provenance checked; event truth, permanent issuer identity and vintage authority remain unverified. |
| Value accuracy | 0 / 2 central recomputations | Frozen-model metrics and raw-to-scored counts independently recomputed; this does not certify every historical report field. |
| Within-chart agreement | N/A | No charts in scope. |
| Complete source details | 0 / 2 central recomputations | Reproducible scripts and machine-readable receipts retained; missing external evidence explicitly recorded. |
| Cross-artifact consistency | 0 / 2 central comparisons | Coverage totals reconcile; recomputed candidate metrics agree with original saved values. |
| Data-quality controls | See requirement statuses / 28 | Regression tests added; point-in-time membership, truth and vintages still absent. |
| Conclusion support | 0 / 2 principal findings | WAIT/unapproved and the selection explanation follow the inspected evidence; no unsupported causal claim. |

Counts are scoped checks, not complete verification. The engineering implementation is broader than
these two central analytical recomputations; its actual tests and remaining infrastructure checks are
listed separately in production-readiness.md.
