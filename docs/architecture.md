# Architecture

The independent completion audit in backend-completion-audit.md and requirements-traceability.md
qualifies the capability descriptions below. Helpers and synthetic tests do not establish full
handbook completion, real forecasting validation or production acceptance.

## Scope and trust

Local, single-owner research service and manual USD portfolio ledger. No frontend, broker, order routing,
leverage, shorts or tax calculation. Backend modules cover substantial handbook functionality, while empirical
validation and live entitlements remain explicit gates. A working model is not an approved investment
policy. Public multi-tenant deployment is outside this release; use a server-side frontend proxy and never
send the local bearer token to browser JavaScript.

## Components

`src/equity/core`: typed environment settings, structured redacted logging, exchange clock, errors.
`data`: read-only raw source profiling, validated immutable Parquet snapshots, manifests and quarantine.
`providers`: bounded HTTP retries and persistent call budgets; Yahoo EOD, SEC, Finnhub and FRED.
`ml`: benchmark-aligned features, strict point-in-time joins, return/downside/quarterly targets,
chronological purging, walk-forward evaluation, calibration, uncertainty, event studies and backtesting.
`domain`: Decimal average-cost ledger, risk summaries and deterministic abstaining research policy.
`services`: SQL transaction orchestration and analytical queries.
`jobs`: leased independent jobs and refresh orchestration; no training in an HTTP handler.
`api`: versioned FastAPI routes, bounded queries, authorization, typed schemas and machine-readable errors.

PostgreSQL owns the append-only portfolio ledger, alerts, durable job runs and identities. Alembic owns
schema evolution. Parquet owns bulk prices/news/features, model predictions and research runs. DuckDB
executes bounded analytical queries with spill-to-disk. Polars supplies lazy feature/ETL transformations.
Model artifacts and run manifests retain exact hashes, feature order, parameters, seed and split boundaries.

## Data flow and storage

Original Data/raw files -> full streaming profile + SHA256 -> validated snapshot + rejected-row evidence
-> immutable manifest -> atomic current pointer -> feature panel -> purged development/calibration/holdout
-> candidate registry -> dated research outputs -> API. Never replace original files. The actual folder
is `Data`, so configuration defaults to that spelling and avoids duplicate `data` folders on Linux.
New API responses are immutable raw snapshots; mutable cache/budget/lease state lives under var/.

Snapshots use UUID directories and full source checksums, row counts, timestamps, quality counts,
schema and transformation version. A writer lock protects promotion. Crash/validation failure leaves
the prior pointer intact. Files are written to staging, then renamed atomically on the same filesystem.
Exact duplicate keys are reported before deterministic reduction; conflicting prices are quarantined,
not averaged. Article identity includes ticker and normalized URL/title; syndicated repeats are separate
from exact row duplication. Unverified candidate event tags are never treated as confirmed facts.

## Temporal contract

Daily forecast cutoff is 30 minutes after XNYS session close, with DST, holidays and early closes from
exchange_calendars. Features include only that completed session and older observations. Future labels
enter at next session adjusted open and exit horizon sessions later; adjusted-open return is a research
proxy and cannot serve as an actual raw-price execution simulator. Missing sessions invalidate affected
windows; there is no price forward fill. All securities align to a common exchange/benchmark calendar.

SEC fact availability uses linked filing acceptance timestamps where supplied, otherwise the day after
filing at 00:00 America/New_York, conservatively excluding filing day. Facts retain accession, tag, unit,
period and revisions. Duration metrics accept standalone quarters, not YTD or annual values. No inferred
Q4 or summed EPS. Macro values use vintage availability, never period date, with a next-day conservative
lag when intraday release time is unavailable. Archival news availability is publication + a declared lag;
observed_at is today's ingestion time and is never passed off as historical discovery.

Training uses explicit feature allowlists. Train labels must end strictly before calibration; calibration
labels strictly before test. Walk-forward development folds precede the locked test. All same-date rows
share a split. Quarterly targets require contiguous periods and purge on next release. Future perturbation
and revision tests defend joins. No production promotion is inferred from a favorable holdout number.

## Accounting and security

Append-only immutable UUID transactions; replay ordering `(occurred_at, sequence)` with a unique sequence
per portfolio. The portfolio row is locked for validation+insert, preventing concurrent overspend.
Identical UUID retries are idempotent; conflicting retries return 409. Backdated additions replay the
entire ordered ledger before commit. Average cost includes buy fees; sale fees reduce proceeds; splits
change quantity but not basis. Deposits/withdrawals are contributions. Missing/stale marks leave NAV and
unrealized P&L unknown. Cash-only portfolios can be valued without a market snapshot.

Single local owner bearer auth fails closed for absent/short tokens. All portfolio routes scope by owner;
no arbitrary owner headers. Secrets use environment/SecretStr, HTTP errors suppress credential-bearing
URLs, and logs exclude payloads. Bind the API and DB to loopback. No arbitrary URL fetching. Artifact
paths are constrained; checksums are verified before trusted local joblib loading. API data mounts are
read-only. No automatic schema creation or inference on API startup.

## Resource budget and operations

2 DuckDB threads, 2 GB managed memory, disk spill with a finite cap, bounded per-ticker frames, explicit
training row limits, CPU FinBERT batches of 8, optional boosting/NLP dependency groups. Memory limits
are not an OS RSS guarantee. Serialize heavy ETL/training and avoid NLP plus ETL concurrently.
Local workers use filesystem locks and PostgreSQL job history; single worker only. Persistent provider
budgets are shared by processes on this host. Rate limits across multiple hosts require a central quota
service. Retries are capped, honor Retry-After, and fail permanently on authorization/schema errors.

## Known evidence gaps

No point-in-time universe, security master or delisting return dataset was supplied; survivorship bias
cannot be eliminated. Tickers are not permanent identities, and historical ETF/ADR coverage is unknown.
Current adjusted histories can contain retrospective revisions. Article content redistribution and model
weight licensing must be resolved before external display. The handbook's NVIDIA CEO example is an
unsupported narrative, excluded from fixtures, labels and event evidence. Free does not mean unrestricted.

See ADRs, implementation-plan.md, data-inspection.md, validation.md and progress.md for evidence.


Quarterly inference and event studies are explicit worker/CLI operations with read-only HTTP delivery.
The quarterly pipeline refuses unavailable calibration outcomes and stale first-release inputs. Event
studies store operator-supplied timeline provenance, never an independent confirmation or causal claim.
Historical backtests resolve their recorded feature/price snapshot IDs, independent of current pointers.
A successful current refresh does not revise previously reported experiments.

Live price ingestion is restricted to the declared established US/USD watchlist plus SPY. Expanding
live coverage requires verified security/currency mapping; an arbitrary foreign listing is never
silently valued as USD. Historical archive currency remains an explicit source-scope assumption.
