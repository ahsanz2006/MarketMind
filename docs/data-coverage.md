# Current data coverage — continuation

Executed 2026-12-06. Original historical inputs are immutable; prior audit evidence follows this current update. No third large news archive was needed or requested.

- Prices: all 20 companies plus SPY, 2010 through 2026-12-04; actual Yahoo AAPL/SPY checks show 4,257 bars each, no missing XNYS sessions in requested range, observed dividends/splits. Retrospective adjusted histories are not historical observed vintages.
- SEC: 88,242 facts, 1,061 directly reconciled issuer quarters and 866 complete revenue/net-income/EPS quarters across 20 current issuers. Fourteen same-filing cumulative derivations are separately labeled. [Per-company coverage](financial-data-reconciliation.md) and financial-coverage.json retain periods/concepts/coverage gaps. Visa company-wide EPS absent; XOM current holding-company CIK starts recently and is not silently merged with a predecessor.
- Macro: 227,369 accepted vintage rows across 12 series. Thirty-three temporally impossible VIX rows quarantined; VIX excluded from historical feature eligibility. [Series coverage](macro-data-validation.md). Current CPI YoY is missing; required feature completeness causes abstention rather than fabricated inflation.
- News: original 13,057,514-row CSV profiled with bounded scans; 19,912 selected historical associations preserved. Current collection added 2,711, totaling 22,623. Online near duplicates 152; candidate multi-company associations 2,011; 22,471 clusters. Modern NLP provenance is not historically deployable in 2015–2020.
- Events: official filing-item identity/acceptance/source evidence across the watchlist; no semantic severity truth claim. 993 non-overlapping development-only earnings filing studies across 19 issuers; incomplete/overlapping windows excluded.
- Features: 85,140 rows per 7/30/90-session panel; missing financial/macro inputs reduce eligibility. Retrospective news panel 30,220 rows; exact matched ablation input 8,418.
- Current outputs: 52 unapproved financial estimates; 60 stock/horizon requests abstain on incomplete inputs. All 20 policy signals WAIT.
- Profiles: 20 actual current Finnhub industry profiles. No historical GICS or universe membership/delisting coverage is claimed.

Redistribution rights are not inferred from API access. Raw/curated datasets, original news and binary model artifacts remain ignored by Git.

---

## Previous audit record (superseded where current evidence differs)

# Data coverage audit

Audit date 2026-12-06. The local files are the controlling evidence. Full archive counts, dates and
source hashes come from the supplied profiles, with a fresh strict full-news scan and raw checksum
reconciliation. [audit_coverage.py](../scripts/audit_coverage.py) uses DuckDB spill, 1 GB managed memory,
one DuckDB thread, bounded selected-row collection, and leaves original files and active pointers
unchanged. Earlier failed attempts are recorded in progress.md; only the completed receipt is used.
Managed memory is not an OS RSS cap; this phase did not measure full-scan RSS.

## Why 19,912 scores came from 13.06 million rows

There is no 13-million-to-19-thousand inference dropout. The importer selected a fixed 20-ticker
watchlist and publication dates `[2015-01-01, 2021-01-01)`, then deduplicated per ticker/canonical URL.
The unit is an article/company **association**, not necessarily a unique global story or verified issuer.

| Mutually exclusive stage | Associations |
|---|---:|
| Raw strict CSV rows | 13,057,514 |
| Excluded: missing company association | 9,804,627 |
| Excluded: associated ticker outside watchlist | 3,226,987 |
| Excluded: watchlist publication outside date window | 5,953 |
| Eligible before canonical URL deduplication | 19,947 |
| Removed duplicate canonical associations | 35 |
| Accepted articles in current imported snapshot | 19,912 |
| Scored articles in current scored snapshot | 19,912 |
| Accepted articles missing scores | **0** |
| Scores with verified historical NLP availability | **0** |

Selected associations are **0.1525%** of raw rows; missing company associations are **75.088%** of raw
rows. Exclusion precedence is missing/invalid company, outside watchlist, invalid timestamp, outside
date range, missing headline, invalid URL, then eligible. Zero-count categories are omitted from the
stored aggregate but are not unknown. All 19,947 eligible rows passed canonical URL validation.
Additional raw defects outside the selected population do not change this waterfall.

| Company | Accepted/scored | Company | Accepted/scored |
|---|---:|---|---:|
| AAPL | 473 | AMZN | 278 |
| COST | 0 | CSCO | 1,517 |
| CVX | 0 | GOOGL | 1,752 |
| HD | 3,074 | IBM | 1,092 |
| JNJ | 1,881 | JPM | 2,861 |
| KO | 1,390 | META | 0 |
| MSFT | 0 | NVDA | 2,475 |
| PEP | 1,068 | PG | 1,014 |
| UNH | 399 | V | 38 |
| WMT | 11 | XOM | 589 |

Zero means zero selected associations under this explicit importer policy; it does not mean no events
occurred or no company text exists among unassociated rows. The importer does not infer missing
companies from headlines. Current ticker aliases are not substituted for historical securities.

| Publication year | Accepted/scored |
|---|---:|
| 2015 | 1,278 |
| 2016 | 1,774 |
| 2017 | 2,364 |
| 2018 | 3,593 |
| 2019 | 6,158 |
| 2020 through archive end | 4,745 |

| Source URL host | Accepted/scored |
|---|---:|
| www.benzinga.com | 14,704 |
| seekingalpha.com | 1,891 |
| www.gurufocus.com | 1,376 |
| www.zacks.com | 1,191 |
| www.investors.com | 436 |
| talkmarkets.com | 314 |

Publisher labels and URL hosts are separate dimensions; missing publisher is `UNKNOWN`. A URL host
is provenance, not primary-source verification. The raw file has 69.162% missing publisher, 90.915%
missing author and 90.440% missing body; four summary columns are entirely empty. FinBERT used
headlines, not invented bodies or summaries. The largest selected host supplies about 73.85% of the
subset, creating substantial source concentration.

## Inspectable counts and duplicate definitions

[summary.json](reports/completion-coverage/summary.json) records the executed query scope, source
hash, snapshots, totals and small breakdowns. Full aggregate tables are saved under
`docs/reports/completion-coverage/`:

- `company.parquet`, `year.parquet`, `publisher.parquet`, `source_host.parquet`: all raw associations,
  including unknown entities/sources.
- `exclusion.parquet`, `company_year_source_exclusion.parquet`: exclusive importer exclusions, with
  raw year stored as `news_year`.
- `company_year_source_duplicates.parquet`: global raw `(symbol,url)` first/repeated/unknown-URL
  identity counts by company/year/URL host. A repeated URL can occur in a different year/source label.
- `selected_company.parquet`, `selected_year.parquet`, `selected_source.parquet`,
  `selected_company_year_source.parquet`: accepted canonical subset.
- `selected_duplicate_status.parquet`: eligible canonical first/repeated associations by
  company/year/host. These sum to 19,947 before the 35 repeated associations are removed.

The original full profile, whose source hash matches the current file, records **15,421** full-row
hash duplicates, **23,562** excess raw ticker/URL rows and **207,135** excess ticker/title/time rows.
These definitions overlap and must not be added. Canonicalizing tracking parameters/fragments and
selecting the watchlist/date window yields the distinct 35 removals above. Identical normalized titles
are candidate clusters; near-duplicate syndication, issuer resolution and genuine event equivalence
remain unvalidated. A source article association is not an independently confirmed corporate event.

## Historical and point-in-time coverage

| Dataset | Observed coverage | Availability / fitness |
|---|---|---|
| Original price ZIP | 29,677,722 rows / 7,693 CSVs; 1962-01-02–2023-12-28; 1,093,854 invalid bars in original full profile | No historical observed_at or adjustment vintage. Imported observed_at is modern ingestion time. Missing/delisted members and action detail prevent survivorship-free or raw-execution claims. |
| Selected historical bars | 190,375 accepted, 4,959 quarantined across initial 18 symbols including SPY | Original NVDA/META/UNH absent; GOOGL/CSCO end 2020-04-01, PG/HD end 2020-06-19. Current aliases are not permanent IDs. |
| Cached live bars | Prior successful Yahoo receipt: all 20 current watchlist equities + SPY through 2026-12-04 | Cache is current for the client audit date; this phase validates cached contracts, not a new live provider request or continuous SLA. Yahoo adjusted history is retrospective. |
| Original news | 13,057,514 associations; parsed 1914-09-16–2020-06-11 13:12:35 UTC | Five 1914 and one 1969 record are suspicious. Archive publication +24h is a declared availability proxy, never historical observed_at. New ingestion observation time stays separate. |
| Scored news | 19,912 selected headlines, 2015–2020, 16 watchlist symbols | Full scoring coverage; 10 of the 13 historical model equities have any selected news. No labeled accuracy or historical model availability. No usable news rows in the 2021–2023 final evaluation window. |
| SEC statements | No actual supplied/local accepted financial snapshot in this audit | Normalizer preserves available revisions, tags, units, accession, acceptance or conservative next-day proxy; issuer calendars/Q4/first releases need reconciliation. Recent submissions timestamps alone do not cover all old filings. |
| Macro | No actual accepted vintage history supplied | ALFRED as-of ingestion/retention is implemented; period dates and today's revised values cannot substitute for historical release availability. Intraday timing remains conservatively proxied. |
| Corporate events | No independently confirmed event dataset | Keyword candidates and operator-supplied studies exist; no verified entity/timing/severity/impact labels. Automatic material-event forecasting is blocked. |

## Third historical dataset: bounded evidence before download

The [publisher's file listing](https://huggingface.co/datasets/Zihan1004/FNSPID/tree/main/Stock_news)
contains the existing 5.73 GB `All_external.csv` and **23,232,979,597-byte**
`nasdaq_exteral_data.csv`. The source repository recommends the latter and describes a broader period;
those descriptions alone were not accepted as coverage proof.

This audit used two 1 MiB boundary ranges and eight 256 KiB search ranges: **4,194,304 payload bytes**,
without storing or requesting the full file. HTTP returned 206 ranges. Header inspection found an
additional leading `Unnamed: 0` column, so the current strict importer cannot accept it unchanged.
The head contains ticker A in December 2023. A targeted range near byte 90,753,826 contains **AAPL**
associations from **2023-10-24/25**, including an Apple repair-parts headline URL. Some other AAPL
associations refer to broad markets/ETFs, demonstrating that association is not company relevance.
The tail begins inside multiline article content and does not establish a date range.
See the [range-probe receipt](reports/third-dataset-probe.json).

**Decision:** the third file can materially extend at least the AAPL news time dimension beyond the
current 2020 cutoff. A full improvement estimate for the 20-company research panel is unverified. Do
not request a full 23.23 GB download yet. First obtain/stream a bounded ticker/date subset with a
schema mapping, source hash and term review; measure incremental unique/relevant company-years and
price alignment. A later independent chronological holdout is still required: newer news does not
make the already observed market holdout untouched, and it does not supply historical observed_at,
NLP vintage proof, financial statements or verified event truth. No API key is needed for this public
file; licensing/display clearance remains separate. The source README has conflicting commercial-use
language, so no legal clearance is inferred from its availability.

## Credentials and evidence still needed

The implemented SEC data APIs require no key, but the collector requires a real monitored contact
User-Agent; no contact was invented. [SEC API guidance](https://www.sec.gov/search-filings/edgar-application-programming-interfaces)
also describes older submissions files that this collector does not yet traverse.
FRED requires a free account/API key for the implemented endpoint
([FRED key documentation](https://fred.stlouisfed.org/docs/api/api_key.html)). Finnhub requires a key
for the implemented live company-news adapter. Configure keys locally; do not paste them into chat.
No Alpha Vantage, paid inference or brokerage credential is required by this implementation.

Additional evidence: issuer fiscal calendars and first-report financial outcomes, historical membership
and delisting returns, trustworthy price/action vintages, macro release vintages, historical NLP model
provenance, labeled sentiment validation and independently verified event/entity/timing/severity
records. Historical FX observations are required before non-USD reporting. These needs are not solved
by downloading more unverified headline text.
