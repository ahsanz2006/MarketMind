# Provider activation and validation

Continuation phase A, 2026-12-06. Baseline commit e7f9495 was clean. Exact source-backed receipts are
`reports/provider-activation.json` and `reports/live-provider-validation.json`. Credentials and SEC
contact are private `.env` values using the existing `EQUITY_` convention; examples contain no contact
or key. No premium entitlement is inferred from a working free endpoint.

| Provider / endpoint | Actual result | Scope and limits |
|---|---|---|
| SEC Apple Company Facts | Valid JSON, Apple CIK 320193, 512 US-GAAP concepts | Actual official data.sec.gov response; no key. |
| SEC submissions | Valid company identity and 10-K/10-Q/8-K metadata, historical file links | Recent and historical metadata are separate; first available filing is not necessarily issuer IR first release. |
| SEC ticker mapping | 10,341 rows, AAPL maps to 320193 | Current mapping does not establish historical index membership or ticker identity history. |
| Finnhub company profile | Success, Apple ticker/name/industry schema validated | Current profile, not historical sector/valuation truth. |
| Finnhub quote | Success, nonzero price and provider timestamp | Exact timestamp retained in receipt; not a real-time exchange entitlement. |
| Finnhub company news | Success, 247 AAPL associations in requested week | Article count is not verified corporate-event count; empty feeds remain uncertain. |
| Finnhub earnings calendar/history | Both endpoints responded; history returned 4 records | Free response history is limited; not a replacement for first-report SEC reconciliation. |
| Finnhub financial metrics | Success, metric and series objects | Current/revised metrics cannot enter historical features as if available earlier. |
| Finnhub candles | Rejected | Unavailable with supplied entitlement; existing Yahoo historical provider remains in use. |
| FRED series/observations | Authentication succeeded; CPI metadata and 82 requested observations | Requested scope starts in 2020; this is not total historical coverage. |
| ALFRED vintage dates / historical vintage | 671 vintage dates; 2020-06-01 as-of query returned 4 requested observations | Vintages retained; period dates are not release dates. |
| FRED release metadata/dates | Success, CPI release date query reported 951 entries | Release dates need not equal FRED ingestion time and lack precise intraday availability. |

The shared SQLite request budget reserves SEC slots at 0.4 seconds (2.5 requests/second). All SEC
requests carry a real private User-Agent and `Accept-Encoding: gzip, deflate`; request headers/timeouts
are checked by synthetic transport tests. This is below the SEC's aggregate ceiling, which applies
across machines ([SEC fair access](https://www.sec.gov/about/developer-resources)). Shared state covers
workers on this host/shared filesystem; multiple independent hosts need an external common limiter.

The client adds persistent short-lived response caching, configurable bounded timeouts, exponential
backoff/jitter, Retry-After handling, permanent-rejection cooldown and safe outcome counters. Cache keys
are digests, not credential-bearing URLs. Licensed response bodies remain ignored local data. Tests
cover cache reuse between clients, headers/timeout, shared slots, rejection cooldown and sanitized
network failures. Phase-A checks: 12 provider/pipeline tests passed; Ruff and mypy passed.

Finnhub's configured budget is 200 calls/day at 1.1-second spacing. FRED is capped locally at 500/day
and 0.6-second spacing. These conservative local budgets are not claims about a purchased plan or an
API service-level guarantee. Yahoo is unofficial, cached separately and bounded by its existing budget;
historical/action validation will be reported separately after execution. No source or weight
redistribution/commercial-display clearance follows from successful API authentication.

[SEC API documentation](https://www.sec.gov/search-filings/edgar-application-programming-interfaces)
describes Company Facts and additional historical submissions files. [FRED observations](https://fred.stlouisfed.org/docs/api/fred/series_observations.html)
and [vintage dates](https://fred.stlouisfed.org/docs/api/fred/series_vintagedates.html) define the temporal
queries. All real provider responses are distinct from synthetic contract fixtures.
