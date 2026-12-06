# Frontend handoff

No Next.js project or frontend files were created, per the owner's instruction. The backend's OpenAPI
schema is generated at contracts/openapi.json; regenerate via `uv run equity export-openapi`.

Audited 2026-12-06. **Ready for local integration with explicit unavailable/WAIT states; incomplete for every future dashboard screen, public users or frontend acceptance.** See api-contract.md for the complete endpoint inventory.

Use a Next.js server-side proxy or server actions. Store API URL/token in server-only environment values,
never NEXT_PUBLIC_ variables. The backend bearer token identifies one local owner. Public multi-user
access requires an identity/session and tenant architecture before deployment; a header with an arbitrary
owner ID is not supported. CORS is intentionally not opened to arbitrary browser origins.

| Flow | Endpoint | Contract |
|---|---|---|
| Liveness/readiness | GET /health, authenticated GET /ready | /ready returns 503 for stale/missing market or model data |
| Technical indicators | GET /v1/companies/{symbol}/technicals | Nine dated technical features, source snapshot and stale flag |
| Research scanner | GET /v1/scanner?limit=20&max_downside=1 | Current watchlist ranking only; explicit unapproved WAIT metadata |
| Company listing/history | GET /v1/companies, GET /v1/companies/{symbol} | Explicit dates, bounded limit, historical observations |
| Quarterly forecasts | GET /v1/companies/{symbol}/earnings-forecasts | Dated next-quarter candidate estimates; 503 until real reconciled financial inputs exist |
| Event studies | GET /v1/events/studies | Saved, provenance-linked abnormal-return associations; operator-supplied timelines, no causal claim |
| Financials | GET /v1/companies/{symbol}/financials | Point-in-time available normalized facts, source accession/tag/unit |
| News | GET /v1/news | symbol/start/end filters, opaque cursor, maximum 200 rows; absence != no events |
| Research outputs | GET /v1/signals, /v1/models, /v1/backtests/{model_id} | Dated, versioned, research-only; signals unavailable when stale |
| Portfolio creation/list | POST/GET /v1/portfolios | Owned portfolios; create body {name} |
| Transactions | POST/GET /v1/portfolios/{id}/transactions | Immutable client UUID; replay same payload on retry; 409 if UUID conflicts |
| Recorded NAV | POST/GET /v1/portfolios/{id}/valuations | Record current complete marks; bounded history and backdate invalidation, no invented historical marks |
| Recorded performance | GET /v1/portfolios/{id}/performance | Contribution-adjusted Modified Dietz approximation, conservative XIRR, no-flow exact holding return and SPY proxy |
| Watchlists | GET/POST /v1/watchlists; PUT/DELETE /v1/watchlists/{id} | Owner-scoped lists, at most 100 canonical symbols; does not expand collector universe |
| Portfolio valuation | GET /v1/portfolios/{id} | Cash, holdings, NAV, realized/unrealized P&L, missing marks |
| Risk | GET /v1/portfolios/{id}/risk; PUT /v1/portfolios/{id}/risk-limits | Owner alert thresholds; no automatic trades |
| Alerts | GET /v1/alerts; POST /v1/alerts/{id}/acknowledge | In-app only; owner-scoped and deduplicated |

All ledger monetary/share values, price fields, financial fact values, quarterly prediction/bounds and recorded benchmark prices serialize as decimal strings. Do not recompute accounting with
JavaScript floating point. Null NAV/unrealized P&L means unavailable, not zero. A cash-only portfolio
can be valued without quotes. Same-timestamp events are ordered by a returned durable sequence; preserve
it in transaction views. A backdated insert can fail because it would invalidate the chronological ledger.

Research return ratios, probabilities, interval return bounds, indicators, risk weights and performance rates are floats and always dated. Relative-outperformance probability is not
a probability of absolute profit. A sentiment score is neither of those probabilities. Event candidates
must visibly retain their unverified entity/evidence state. WAIT and unavailable states are expected
product behavior. Do not relabel research backtests as returns achieved by a real portfolio.

Error envelope: `{ "error": { "code": "...", "message": "..." } }`; validation adds field locations/types
without echoing private input. Handle 401 (auth), 404 (owned resource missing), 409 (idempotency conflict),
422 (invalid request/domain ledger), 413 (64 KiB body), and 503 (dependency/data unavailable).

No token is embedded in generated OpenAPI. The frontend should display explicit source timestamps,
coverage, horizon in sessions, missing data, research-only labels and uncertainty. No frontend acceptance
or browser testing has been performed because no UI is part of this delivery.

Market signal fields use explicit probability names, horizon_sessions, feature_snapshot, interval bounds
and reason. All current outputs are WAIT with approved=false. News event_candidates are structured JSON
arrays, and candidate/entity verification flags must remain visible.


## Updated screen-level readiness

Signals/scanner provide generated_at, policy_approved=false and
validation_status=unapproved_research. Operational `/ready` can return 200 for fresh WAIT outputs;
this is not financial model approval. `/ready` has a ReadyOut body at 200 and 503, separate from the
normal error envelope. Technical features can return historical data with stale=true; live signals
fail closed after same-session input supersession.

| Future screen | Integrable content | Missing or blocked content |
|---|---|---|
| Market/home | Freshness, watchlist predictions/scanner, in-app alerts | Broad historical membership, approved opportunities, validated macro summary |
| Company | Cached price strings, technicals, dated news/candidates | Real reconciled financials and quarterly models, validated valuation, instance explanations |
| Portfolio | Manual ledger, Decimal NAV, recorded history/performance, risk limits | Corporate-action reconciliation, corrections, FX, historical backfill, exact TWR with flows |
| News/events | Cursor-paginated associations, sources/times, nullable sentiment, candidate flags | Verified entities/events/severity, corroboration, event-type/source filters, material-event prediction triggers |
| Research | Candidate manifests/metrics and backtest summaries | HTTP equity curves, fully typed generic payloads, active model rollout/rollback, validated enhanced/earnings models |
| Settings | Editable watchlists and portfolio risk limits | Public identity/session/roles, FX display and notification channels |

For recorded performance, start_at/end_at bound the returned observation window. GET defaults to the
latest 500 snapshots, at most 2500. available=false and invalidated_snapshot_ids indicate history
invalidated by a backdated ledger addition. Modified Dietz is approximate; exact TWR is null with
external flows. XIRR can be null for same-day/ambiguous-root periods. Contributions are never gains.
The benchmark is a recorded SPY adjusted-close holding-period proxy without costs/FX or flow matching.
A new portfolio has no historical returns until observations exist.

Use UTC timestamps and XNYS session labels separately. Archive observed_at is modern ingestion time,
not historical discovery. Ticker/URL association does not prove issuer or primary-source verification.
Escape untrusted headlines/notes and validate outbound links.

News cursors do not pin an immutable snapshot: keep filters unchanged and allow for feed updates.
Other list APIs have documented bounds but incomplete cursor pagination; transaction reads replay the
whole ordered ledger. News/events/models/backtests/risk still contain generic dictionaries. Do not
infer unavailable data or a stable production contract from an endpoint alone. See
[api-contract.md](api-contract.md), [requirements](requirements-traceability.md) and
[production gates](production-readiness.md). No frontend/browser acceptance is claimed.
