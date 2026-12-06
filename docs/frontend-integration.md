# Frontend integration readiness

No frontend files were created. The owner can integrate the typed OpenAPI contracts for accounts, companies/prices/technicals, statements/indicators/macro, descriptive news/events, research forecasts/signals/scanner, manual portfolios/performance/risk, watchlists and alerts. Accounts and portfolio calculations have disposable PostgreSQL integration evidence. Live source snapshots passed typed API smoke checks; return forecasts correctly returned unavailable.

Use account mode for shared identity; local token mode is for a trusted loopback owner. Bootstrap users through the operator CLI or deliberately enable registration. Expiring bearer tokens and refresh rotation require a secure frontend session design; replay revokes the session. Use `/auth/me` for identity and treat 401/403 separately. No arbitrary owner header is accepted. Administrator routes are role-gated.

Use the returned snapshot ID, cutoff and next offset together for new intelligence pages. Do not merge pages from different source versions. Respect fixed source-time ordering, nullable unknowns and 503 source-unavailable states. Existing news uses cursors; several legacy lists remain bounded/partly unpaginated. The API contract documents these limits rather than requiring clients to guess.

Display unapproved forecasts as research estimates with intervals, source age, metric units, model ID and limitations. A revenue estimate is not an investment return. Modern historical NLP is retrospective; SEC filing-item verification does not verify a CEO narrative, surprise or severity. A missing article is not neutral sentiment. Current industry labels are not historical sector membership.

All current signals are WAIT. Do not manufacture BUY/SELL/HOLD from candidate scores, colorful probabilities, article sentiment or an LLM. There are no approved profitability/stock-return recommendations to present. If required CPI/financial features are missing, show the backend unavailable reason.

Use server-calculated cash/cost basis/P&L/dividends/fees/NAV, TWR/MWR, risk and scenarios. Monetary fields are strings. Preserve transaction UUIDs for retry idempotency. Deposits/withdrawals are not profits. Scenario outputs are hypothetical shocks without probabilities. Render source text as text and validate external links; never execute article contents.

Frontend contract integration can proceed for the implemented modules. Public release and empirical recommendation acceptance remain blocked. Dedicated volatility forecasts, fully verified narrative/severity events, point-in-time sector benchmarks and certain valuation ratios remain unavailable. Full legacy pagination/dynamic sorting, load testing and deployment recovery operations remain acceptance gaps. See requirement classifications and final audit before launch.
