# API contract

Canonical schema: `contracts/openapi.json`, generated with `uv run equity export-openapi`. All private `/v1` routes require HTTP Bearer authentication; `/health` is public liveness. `/ready` also checks migrated schema, price and signal availability and may correctly return 503. Typed error responses use `error.code` and `error.message`; validation adds safe field locations/types. 401 denotes absent/expired credentials, 403 role/registration denial, 404 foreign/missing private resources, 409 conflicts, 413 body limit, 422 validation, 429 persistent request limits and 503 unavailable inputs/services.

Account contracts: POST `/v1/auth/register`, `/login`, `/refresh`, `/logout`, `/logout-all`; GET `/v1/auth/me`. Login/refresh return expiring opaque credentials and absolute session expiry; never persist these in logs. Public registration defaults disabled. Administrators can read `/v1/admin/jobs` and `/v1/admin/provider-status`.

New typed snapshot pages: `/v1/statements`, `/v1/financial-indicators`, `/v1/macro`, `/v1/news/intelligence`, `/v1/events`, `/v1/forecasts/financial`, `/v1/forecasts/returns`, `/v1/profiles`. Queries support company where applicable, timezone-aware nonfuture `as_of`, limit 1–200, bounded offset, and an immutable `snapshot_id`. Follow `next_offset` with the returned snapshot ID and the same filters/cutoff so promotion cannot change pages. Ordering defaults to descending documented identity/source fields; additive allowlisted sort and direction parameters are described below. Statements retain all vintages known by cutoff; callers must not assume the first row is a restatement-free historical quarter. Macro includes a series identifier; company filtering is rejected for it.

Snapshot pages contain `data`, `snapshot_id`, `as_of`, `next_offset`, `coverage`. Null is unknown/unavailable, never zero or neutral. Missing datasets return 503 rather than fictional empty coverage. Current return forecasts are unavailable because required complete inputs were absent; all policy actions remain WAIT. Financial predictions and bounds are decimal strings; ratios/probabilities/returns are dimensionless numbers. Statement `original_value` preserves the reported decimal string and unit; derived analytical floats are excluded from the statement output contract. Forecast interval assumptions and unapproved status must be visible to clients.

Legacy company/price/financial/technical/news/signal/scanner/model/backtest endpoints remain compatible. `/v1/research/experiments` publishes the static unapproved research report. Existing news uses its stable cursor protocol. Some legacy ledger/model/backtest list responses are not fully paginated; explicit portfolio history/technical/price limits remain. Do not claim unrestricted public-scale pagination or dynamic sorting across every legacy endpoint.

Portfolios support manual idempotent transactions, Decimal replay, current valuation, recorded valuation history, performance, risk/limits, intelligence review evidence, current industry exposure and hypothetical shock scenarios. POST `/v1/portfolios/{id}/scenarios` accepts bounded Decimal shocks; cash is unchanged and no forecast probability is assigned. Foreign resources return 404. Current complete marks are required for valuation-dependent outputs. Watchlists and alert acknowledgements use the authenticated owner.

UTC-aware times are ISO 8601; market dates are XNYS sessions. Money, prices and quantities use strings. Deposits/withdrawals are external flows, not investment profits. No route places orders. Loading is a client state; unavailable/stale/research-only states are explicit backend data, not fabricated frontend values.


## Research/data continuation contracts (2026-12-07)

| Route | Contract |
|---|---|
| GET `/v1/statements/reconciled` | StatementOut v3 source vintages; original `/v1/statements` remains compatible |
| GET `/v1/valuations` | ValuationMetricOut: decimal string or null, unit, status/reason, source/field/hash, clocks, financial-institution policy |
| GET `/v1/forecasts/research` | ForecastAvailabilityOut: available/unavailable/failed, nullable estimates/intervals, entry/exit sessions, coverage/missing inputs, model/hash/snapshot, drift flags, approval=false/action=WAIT |
| GET `/v1/events/narratives` | NarrativeEventOut: source/offset/excerpt, stage/uncertainty, candidate verification and human-review status; no fabricated severity |
| GET `/v1/research/shadow/predictions` | Typed database page, cutoff plus optional symbol/horizon/status; exact immutable issuance record |
| GET `/v1/research/shadow/metrics` | Bounded matured-cohort metrics, baseline comparisons, calibration/interval coverage, drift/status counts; explicit no-outcomes reason |
| GET `/v1/research/models/performance` | Typed bounded manifest metadata, family v3/legacy/v2_final, optional horizon/cutoff; no artifact deserialization |
| GET `/v1/data/freshness` | Fixed dataset inventory with snapshot creation clocks and unavailable reasons; not a universal domain expiry guarantee |
| GET `/v1/portfolios/page`, `/v1/watchlists/page` | Private bounded pages, cutoff, escaped name substring, direction |
| GET `/v1/portfolios/{id}/transactions/page` | Owner-isolated ledger page, date range/direction, sequence watermark for stable continuation |
| GET `/v1/portfolios/{id}/valuations/page` | Owner-isolated recorded valuation page with cutoff/date bounds |
| GET `/v1/alerts/page` | Private bounded alert page, cutoff/symbol/severity |
| POST `/v1/admin/research/shadow/record` | Administrator only, valid batch UUID; fixed trusted local selection; database writes only, worker/CLI replication required |
| POST `/v1/admin/research/shadow/settle` | Administrator only, append actual complete outcome vintages; never policy approval |

SnapshotQuery adds optional `metric`, `series`, `event_type`, `status`, `start`, `end`, `sort_by` and `direction=asc|desc`; `horizon_sessions` is bounded 1–252. Filters require an actual supported dataset field. Sort allowlist is symbol/metric/series/period_end/period/horizon_sessions or the dataset's availability clock. Invalid ranges, future cutoffs and unsupported filters/sorts return 422. Dates filter the UTC availability clock, not the fiscal-period value. Responses additionally expose freshness and availability; an existing snapshot with no matching rows is unavailable, while a missing dataset returns 503. Defaults retain the existing dataset identity ordering, which is not a promise of globally chronological order. Bounded pages do not provide arbitrary full-table exports.

DatabasePage includes `data`, `as_of`, `next_offset`, optional `sequence_watermark`. For ledger pages, `as_of` is a response clock, not a historical filter; the sequence watermark freezes insert membership. Non-ledger database pages bound creation/evaluation times but do not freeze later edits to names or acknowledgements. Existing aggregate portfolio performance stays a server-computed result; recorded valuation history can be paged without changing Decimal replay. Existing news retains cursor pagination. Numeric research returns/probabilities/ratios are dimensionless except explicit provider units; money/enterprise values remain strings. See [the focused research report](research-v3-completion.md).
