# Backend API contract

Contract audited 2026-12-06. The authoritative machine-readable document is
[contracts/openapi.json](../contracts/openapi.json), regenerated with `uv run equity export-openapi`.
Version is currently 0.1.0. New monetary schemas and transaction-read sequence are intentional contract
clarifications; existing clients that consumed JSON price numbers must adapt to strings.

All business routes require `Authorization: Bearer <server-side local token>`. The token maps to the
configured owner. `/health`, `/docs`, `/redoc` and `/openapi.json` are public metadata surfaces. No owner
header overrides ownership. This is a local service contract; it does not provide public user sessions.

## Endpoint and bounds inventory

| Route | Request/query contract | Response and unavailable behavior |
|---|---|---|
| GET `/health` | none | 200 liveness only; not a database/model approval check. |
| GET `/ready` | authenticated | 200/503 `ReadyOut`: database (expected migration revision), prices, signals, latest_price_session. Operational freshness, not investment approval. Its 503 body is the readiness object, not ErrorOut. |
| GET `/v1/companies` | authenticated | Supported cached symbols; not a verified all-market/security-master list. |
| GET `/v1/companies/{symbol}` | canonical ticker, start/end ISO dates, limit default 500, 1–2500; range ordered and at most 3660 days | CompanyOut with descending history, stale flag, latest session. No cursor; range/limit may truncate history. 404 unknown symbol; 503 missing dataset. |
| GET `/v1/companies/{symbol}/technicals` | canonical ticker | Latest nine indicators, feature snapshot, session/cutoff, stale flag. Historical values may be stale; superseded source pointers fail 503. |
| GET `/v1/companies/{symbol}/financials` | optional timezone-aware `as_of`; strict availability before cutoff | FinancialPage, at most 100 latest normalized known facts. 503 until financial snapshot exists; absence is not zero financial performance. |
| GET `/v1/companies/{symbol}/earnings-forecasts` | canonical ticker | EarningsPage with first release, forecast fiscal index, metric, monetary prediction/bounds, cutoff/model and approved=false/WAIT. 503 until current reconciled estimates exist. |
| GET `/v1/news` | symbol?, start/end inclusive dates, limit default 50, 1–200; opaque cursor max length 1000 | Page with next_cursor; publication/article_id/symbol keyset order descending; structured event candidates and optional sentiment enrichment. Feed absence is not no-news evidence. |
| GET `/v1/events/studies` | symbol?, limit default 50, 1–200 | Page of saved associations, source URL/snapshot, unverified-operator status, CARs. No cursor, event-type filter or general verified-event endpoint. 503 missing dataset. |
| GET `/v1/signals` | none | SignalsOut, latest completed XNYS session only; 503 stale/missing/superseded. generated_at, feature_snapshot, horizon_sessions, research_only, validation_status, policy_approved and typed rows. |
| GET `/v1/scanner` | limit default 20, 1–100; max_downside default 1, 0–1 | ScannerOut, current watchlist subset ranked by expected excess then symbol, with explicit limited coverage and same approval/freshness contract as signals. Empty filtered result is valid. |
| GET `/v1/models` | none | At most 100 local candidate manifests in directory order, including metrics/source/hashes. Opaque metric schemas; not a paginated SQL production registry. |
| GET `/v1/backtests/{model_id}` | exact 32 lowercase hex ID | Saved JSON summary or 404. Curves are local artifacts; no HTTP curve/download endpoint. |
| POST `/v1/portfolios` | PortfolioCreate `{name}`; nonblank, max 100; extra fields forbidden | 201 PortfolioOut; owner chosen by auth. |
| GET `/v1/portfolios` | none | At most 100 owned portfolios ordered by creation. No cursor. |
| POST `/v1/portfolios/{id}/transactions` | Transaction; client UUID recommended; UTC-aware nonfuture occurred_at; kind-specific shape; finite Decimal input precision 24, scale 8 | 201 receipt with id, sequence and duplicate. Same UUID/content retries are idempotent; conflict 409. Ledger invalidity/overspending 422, transaction rolled back. |
| GET `/v1/portfolios/{id}/transactions` | owned portfolio | Complete ordered transaction list including durable sequence; money/share strings. Unpaginated replay/read is a scaling limitation. |
| GET `/v1/portfolios/{id}` | owned portfolio | PortfolioValue, mark session, missing/stale symbols, holdings and Decimal accounting. Missing marks give null NAV/unrealized/P&L; cash-only works without quotes. |
| POST `/v1/portfolios/{id}/valuations` | owned portfolio, no body | 201 immutable recorded valuation, valued_at, mark_session, bars_snapshot, ledger hash and optional benchmark adjusted close. Complete current marks required for open holdings. Each call records a new observation; no historical timestamp/mark injection. |
| GET `/v1/portfolios/{id}/valuations` | limit default 500, 1–2500 | Latest bounded window, ascending valuation time, invalidated_snapshot_ids after backdated ledger changes. No historical reconstruction or cursor. |
| GET `/v1/portfolios/{id}/performance` | limit default 500, 2–2500 | PerformanceOut for that recorded window. Modified Dietz approximation, exact no-flow holding-period return, conservative XIRR, benchmark proxy. Incomplete/invalid history returns available=false with reason, not fabricated zero returns. |
| GET `/v1/portfolios/{id}/risk` | owned portfolio | Concentration and optional complete recent fixed-current-weight historical volatility/VaR/ES. Not a predictive guarantee; unavailable reason when NAV missing. |
| PUT `/v1/portfolios/{id}/risk-limits` | max_position_weight (0,1], max_annual_volatility (0,3], max_daily_var_95 (0,1]; defaults supplied, extra fields forbidden | Persisted owner thresholds; no automatic trade or external notification. |
| GET `/v1/watchlists` | limit default 100, 1–200 | Owned named lists; no cursor. |
| POST `/v1/watchlists` | nonblank name ≤100, symbols array ≤100 canonical tickers | 201 WatchlistOut; duplicates removed/sorted; empty symbols allowed. No implicit provider calls or security validation. |
| PUT `/v1/watchlists/{id}` | same complete replacement body | Owned replacement, 404 foreign/missing ID. |
| DELETE `/v1/watchlists/{id}` | owned list | 204 empty body; 404 foreign/missing ID. |
| GET `/v1/alerts` | limit default 50, 1–200 | Owned alerts ordered by creation; no cursor/filter UI contract. |
| POST `/v1/alerts/{id}/acknowledge` | owned alert | AlertOut; acknowledgment preserves first timestamp on retry. |

## Serialization and temporal rules

Ledger quantities/prices/amounts/fees, valuations, historical price fields (including dividend/split),
financial fact values, quarterly prediction/bounds and recorded benchmark prices serialize as JSON
**strings**. Numerical research return ratios, probability scores, interval return bounds, feature
indicators, risk weights and performance rates are floats. Source financial ingestion currently uses
Float64 analytics internally; decimal-string output is not a claim that lost provider precision was
recovered. SQL/ledger accounting itself uses Decimal and Numeric, never floating-point ledger math.

Dates are ISO `YYYY-MM-DD`. Timestamps are timezone-aware ISO-8601 with UTC semantics; ledger inputs
normalize to UTC and outputs use `Z`/`+00:00`. XNYS session dates are separate from timestamps and the
user's local calendar. Archive `published_at + lag` is an availability proxy; observed_at records actual
modern ingestion. SEC available_at may be a conservative next-day proxy. Nulls mean unknown/unavailable,
not zero. Financial cutoff selection excludes records at the exact cutoff.

`SignalRow` separates positive-excess, positive-absolute and downside probabilities, absolute/excess
return estimates and interval bounds, model_id, session, cutoff_at, action, approved and reason.
Current pipelines always emit WAIT/approved=false. `policy_approved=false` and
`validation_status=unapproved_research` must remain visible. A fresh `/ready` response does not override
those fields or establish forecast suitability. Scalar model metrics are descriptive research evidence.

## Errors, pagination and remaining contract gaps

Domain/auth/SQL errors use `{"error":{"code":"…","message":"…"}}`. Request validation adds field
`location` and `type` entries without echoing private values. Shared OpenAPI ErrorOut responses cover
401, 404, 409, 413, 422 and 503; `/ready` explicitly has its distinct ReadyOut 503 body. Internal framework
500 errors are not a stable business contract and should be treated as unavailable by clients.

News pagination uses descending `(published_at, article_id, symbol)` and opaque base64 JSON cursors.
Keep filters unchanged between requests. The cursor does **not pin a snapshot**, so concurrent source
updates can affect a multipage read. It is not signed access authority; auth still applies. Other
bounded lists lack cursor pagination. Company history and news support date filtering, but news lacks
event-type/source filters, and generic Page.data dictionaries for news/events/models/backtests/risk
still leave some schemas implicit. Those are explicit frontend-completion gaps, not a universal stable
dashboard contract. No WebSocket, webhook, FX, public identity, verified-event or active-model API exists.

Contract tests compare new monetary schemas, error schemas, WAIT metadata, sequences and owned
watchlist/history behavior with actual responses. Full business acceptance still depends on data/model
and deployment gates in the audit.
