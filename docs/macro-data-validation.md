# Macroeconomic data validation

Phase C executed 2026-12-06 against authenticated official FRED/ALFRED endpoints. All 12 requested
series identifiers returned metadata/observations. The accepted snapshot contains 227,369 real-time
observation rows after temporal quarantine; original response pages remain immutable. Exact counts,
frequencies, units, release metadata, source timestamps and snapshot IDs are in reports/macro-coverage.json.

| Series | Frequency | Units | Accepted vintage rows | Periods | Periods with distinct revised values | Quarantined rows | Latest period |
|---|---|---|---:|---:|---:|---:|---|
| FEDFUNDS | Monthly | Percent | 2060 | 443 | 2 | 0 | 2026-11-01 |
| CPIAUCSL | Monthly | Index 1982-1984=100 | 3763 | 442 | 429 | 0 | 2026-10-01 |
| GDP | Quarterly | Billions of Dollars | 2129 | 147 | 147 | 0 | 2026-07-01 |
| GDPC1 | Quarterly | Billions of Chained 2017 Dollars | 2378 | 147 | 147 | 0 | 2026-07-01 |
| UNRATE | Monthly | Percent | 2542 | 443 | 273 | 0 | 2026-11-01 |
| DGS10 | Daily | Percent | 38335 | 9634 | 5 | 0 | 2026-12-03 |
| DGS2 | Daily | Percent | 38336 | 9634 | 6 | 0 | 2026-12-03 |
| T10Y2Y | Daily | Percent | 33120 | 9635 | 3 | 0 | 2026-12-04 |
| INDPRO | Monthly | Index 2017=100 | 11550 | 442 | 442 | 0 | 2026-10-01 |
| PCEPI | Monthly | Index 2017=100 | 6371 | 442 | 441 | 0 | 2026-10-01 |
| DFF | Daily, 7-Day | Percent | 53684 | 13486 | 19 | 0 | 2026-12-03 |
| VIXCLS | Daily, Close | Index | 33101 | 9620 | 14 | 33 | 2026-12-03 |

Real-time observation intervals preserve changes by vintage; contemporary revised GDP/CPI/unemployment
are not backfilled into earlier feature cutoffs. Availability uses vintage date + one UTC day as a
conservative declared proxy, not an invented intraday release/observation timestamp. Missing '.' stays
null and genuine zero stays zero. A source release calendar date does not prove first FRED ingestion.

Daily series exceeded FRED's 2,000-vintage JSON cap. The collector now requests bounded five-calendar-
year windows and paginates at 10,000 rows, with an explicit per-series row cap. As-of records clipped
to a window boundary are labeled boundary_snapshot; they are not claimed to be new releases. Actual
revision-period counts require distinct values, avoiding false revision counts from unchanged boundary
snapshots. Failed collection attempts promoted no accepted macro snapshot. Completed immutable raw
pages were reused on restart to avoid unnecessary provider calls.

VIXCLS returned rows whose observation date followed its claimed vintage date. Those records are
quarantined with source evidence, not assigned fabricated historical publication times. VIX is excluded
from historical point-in-time model features whenever this temporal ambiguity applies. Availability
screens are based on source integrity, before performance comparison. Other series retain their stated
vintage precision/proxy limits.

Feature joins carry only released values, strictly before a decision cutoff. Annual growth comparisons
use prior-year values known at the same vintage. Released monthly/quarterly levels carry forward only
within documented age limits (90/180 days); daily values expire after 10 days. This is frequency-aware
as-of alignment, not interpolation of unpublished values. No high-frequency economic information is
manufactured between releases. Data freshness and missingness are reported separately from model
approval.

Synthetic regression tests cover revision timing, exact-cutoff exclusion, legitimate zero/missing values,
future observation rejection and stale carry limits. Actual economic predictive value is tested in the
controlled research phase; collection success alone establishes no forecasting advantage. No purchased
feed or third large news dataset was needed.

Source semantics: [FRED observations](https://fred.stlouisfed.org/docs/api/fred/series_observations.html),
[vintage dates](https://fred.stlouisfed.org/docs/api/fred/series_vintagedates.html), and
[release dates](https://fred.stlouisfed.org/docs/api/fred/release_dates.html). Series-specific source rights,
especially CBOE, remain separate from API authentication and must be cleared before redistribution.
