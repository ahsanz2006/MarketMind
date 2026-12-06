# Financial statement reconciliation

Phase B executed 2026-12-06. Official SEC Company Facts and recent/historical submissions were
collected for all 20 current research-company mappings. Raw UUID responses and prior accepted
snapshots are immutable. See reports/financial-coverage.json and reports/financial-reconciliation.json
for exact source versions, metric/duration counts, acceptance precision and per-indicator missingness.

| Symbol | Current CIK | Facts | Direct quarters | Complete revenue/income/EPS quarters | Statement period coverage | Historical pages |
|---|---:|---:|---:|---:|---|---:|
| AAPL | 320193 | 5295 | 63 | 63 | 2006-09-30–2026-09-26 | 1 |
| MSFT | 789019 | 5618 | 62 | 62 | 2007-06-30–2026-09-30 | 2 |
| NVDA | 1045810 | 4796 | 56 | 56 | 2007-01-28–2026-07-26 | 1 |
| AMZN | 1018724 | 5403 | 64 | 64 | 2006-12-31–2026-09-30 | 1 |
| GOOGL | 1652044 | 2661 | 34 | 30 | 2012-12-31–2026-09-30 | 1 |
| META | 1326801 | 3265 | 45 | 44 | 2009-12-31–2026-09-30 | 2 |
| JPM | 19617 | 3231 | 53 | 36 | 2007-12-31–2026-09-30 | 70 |
| V | 1403161 | 3207 | 53 | 0 | 2006-09-30–2026-09-30 | 1 |
| WMT | 104169 | 5617 | 63 | 63 | 2007-01-31–2026-10-31 | 2 |
| JNJ | 200406 | 4669 | 64 | 33 | 2006-12-31–2026-09-27 | 1 |
| PG | 80424 | 4862 | 63 | 60 | 2006-06-30–2026-09-30 | 2 |
| KO | 21344 | 4932 | 52 | 25 | 2006-12-31–2026-10-02 | 1 |
| PEP | 77476 | 4805 | 52 | 52 | 2006-12-30–2026-09-05 | 1 |
| COST | 909832 | 5899 | 51 | 51 | 2007-09-02–2026-08-30 | 1 |
| HD | 354950 | 4924 | 63 | 61 | 2007-01-28–2026-11-01 | 1 |
| UNH | 731766 | 4877 | 57 | 0 | 2006-12-31–2026-09-30 | 2 |
| XOM | 2115436 | 140 | 2 | 2 | 2024-12-31–2026-09-30 | 0 |
| CVX | 93410 | 4325 | 54 | 54 | 2006-12-31–2026-09-30 | 1 |
| IBM | 51143 | 4443 | 52 | 52 | 2006-12-31–2026-09-30 | 2 |
| CSCO | 858877 | 5273 | 58 | 58 | 2007-07-28–2026-10-24 | 1 |

The collector retains company ID/CIK, original decimal value, unit/currency, fiscal labels, period
start/end, form, filing date, acceptance timestamp when available, accession, source filing URL,
taxonomy/concept, observation timestamp and availability proxy/revision status. First-known archival
availability is an actual acceptance or a conservative next-day filing-date proxy; observed_at is
modern retrieval time. No historical retrieval time is fabricated.

Annual, 6-month/9-month YTD and standalone quarter durations are separate. Source fiscal FY/FP labels
from later comparative filings do not define an earlier quarter: direct quarter forecasting rows
require a prompt original filing and a matching filing report date. EPS is neither summed nor
subtracted. Same-accession/concept/unit cumulative differencing yielded 14 explicitly labeled derived quarters; original_value is null for calculations and input amounts/accession are retained. Cross-filing vintage subtraction is rejected. These derived values are not silently substituted for first-reported forecasting labels.

Direct quarterly targets mean earliest available SEC-reported standalone values, **not independently
verified issuer IR first releases**. This restricted objective must remain visible in earnings model
reports. No release-order inversions were found; fiscal-key uniqueness is enforced. Known-value views
select only revisions available strictly before each cutoff. Original and revised source observations
remain separately recoverable.

Ratios include revenue/net-income/EPS growth, margins, unannualized quarterly ROA/ROE using average
available balances, liabilities/assets, and appropriate liquidity/debt/interest/FCF measures. Missing
values stay null; genuine zero profit stays zero. Current SEC SIC is used only as a conservative bank
ratio policy, not a historical sector feature. JPM revenue uses RevenuesNetOfInterestExpense;
industrial current-ratio/debt/interest/FCF comparisons are suppressed for banks.

Visa's Company Facts response has no company-wide basic/diluted EPS concepts; dimensional share-class
facts require a separate verified source. XOM currently maps to ExxonMobil Holdings Corp, CIK 2115436,
with short reporting history. No unverified predecessor CIK merge was performed. Sector-specific and
issuer-specific concept gaps remain explicit in per-company counts.

P/E, P/S, P/B, FCF yield and EV/EBITDA remain unavailable until price/share/corporate-action basis and
trailing financial periods reconcile reliably. EBITDA is not invented from loosely related concepts.
These gaps do not permit approval or zero imputation of reported financial facts.

Validation: duration/revision/availability/fiscal-key/cumulative-difference/zero/bank-policy synthetic
regressions pass. Actual collection and reconciliation are source-backed; the unit fixtures are not
real company outcomes. The incremental pass made no new historical-page requests; original historical
financial records are preserved. Financial predictive quality is evaluated separately in enhanced-model
evaluation, not inferred from successful collection.
