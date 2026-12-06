# Supplied dataset inspection

Full raw-record scans, not a sample. Completed 2026-12-06. Reproduce with `uv run equity profile` or
`scripts/inspect_data.py`. Exact machine-readable profiles and per-ticker coverage are in reports/.
Original datasets are read-only inputs; checksums identify this exact source revision.

| Input | Bytes | Records | Coverage |
|---|---:|---:|---|
| Data/raw/stock_prices/full_history.zip | 589,525,596 compressed; 2,946,430,139 total expanded bytes including metadata | 29,677,722 price rows; 7,693 CSVs | 1962-01-02 to 2023-12-28 |
| Data/raw/news/All_external.csv | 5,731,397,037 | 13,057,514 article associations | parsed dates 1914-09-16 to 2020-06-11 13:12:35 UTC |

The archive contains 15,388 members, including __MACOSX resource forks; these are excluded from ingestion
and never extracted to arbitrary paths. Price schema is date, volume, open, high, low, close, adj close,
with at least two column orders. News schema is Date, Article_title, Stock_symbol, Url, Publisher, Author,
Article, Lsa_summary, Luhn_summary, Textrank_summary, Lexrank_summary. Price dates parse as exchange
session dates; news timestamps use the literal UTC suffix. Strict CSV parsing completed without skipped
malformed records. The news file has 6,619 distinct non-null ticker values before identifier validation;
4,031 regex-valid news tickers overlap the price ticker set. Ticker overlap is not verified issuer identity.

## Material findings

| Severity | Finding | Evidence and impact | Handling |
|---|---|---|---|
| High | Invalid price observations | 1,093,854 rows fail finite/positive OHLC/adjusted close, nonnegative integral volume or OHLC ordering checks | Quarantine; no imputation or averaging. Representative early JPM/CVX/CSCO rows have zero opens |
| Medium | Missing price fields | 257 nulls in each numerical field; zero missing parsed dates | Fail bar validity; preserve originals |
| High | Nonuniform universe coverage | NVDA, META, UNH missing from price archive; GOOGL and CSCO end 2020-04-01, PG and HD end 2020-06-19 | Explicit omissions; no unsupported ticker aliasing |
| High | Stale histories | Prices end in 2023, news in 2020; neither supports current signals | Live readiness/inference refuses stale data |
| High | Missing news entity association | 9,804,627 missing Stock_symbol values (75.088%) | Do not infer companies; filter verified source associations and flag entity verification as absent |
| High | Suspicious ancient timestamps | Five 1914 records and one 1969 record | Retain raw; exclude through explicit research-date bounds; do not claim these are authentic market events |
| Medium | News duplicates | 15,421 duplicates by full-row SHA256; 23,562 excess ticker/URL rows; 207,135 excess ticker/title/timestamp rows | URL identity and deterministic reduction; exact and syndicated duplication distinguished |
| Medium | Incomplete text/source metadata | 69.162% publisher missing; 90.915% author missing; 90.440% body missing; all four summary columns 100% empty | Headline NLP only; no invented summaries or sources |
| Medium | Invalid news URLs | 764 missing or non-HTTP(S) URL rows; 686 URL null/blank | Exclude invalid evidence URLs; canonicalize tracking/fragments and retain source_url |
| High | Unknown point-in-time provenance | Archive first-observed times, historical membership and corporate action detail absent | Declared 24-hour publication availability proxy, survivor-selection disclosure, no raw execution claims |

No duplicate ticker/session rows or conflicting ticker/session prices were found in the full ZIP.
This does not establish completeness against an authoritative exchange security master. No raw financial
statements, macro vintages, event confirmations or sector histories were supplied. The only source ZIP
is the stock archive; the handbook's companion code archive was absent. Embedded PDF source listings
were preserved and inspected as reference text.

## Derived historical research scope

The initial selected import has 18 symbols including SPY: 190,375 accepted bars and 4,959 quarantined
bars. For the historical model, exclude missing and truncated watchlist members and use AAPL, AMZN,
COST, CVX, IBM, JNJ, JPM, KO, MSFT, PEP, V, WMT and XOM with SPY, starting in 2010. This is a
survivor-selected research sample, not a representative historical investable universe. No sector or
size diversification claim is made. The 21-session feature panel contains 45,773 rows, with 44,668
complete eligible labeled observations. Separate train/calibration/test purging removes additional
boundary-overlapping labels. News filtering to the named 20-symbol watchlist and 2015–2020 yields
19,912 source-URL deduplicated associations before canonical URL refinement; newer manifests record
accepted canonicalized counts. No cross-modal experiment can use the price-only 2021–2023 test while
pretending 2020-ending news is current coverage.

## Reproducibility and resource use

Full audit: 86.93 seconds elapsed, peak RSS 2,469,330,944 bytes, zero swaps in macOS time output.
DuckDB managed-memory cap 2 GB, two threads, bounded disk spill; price reads bounded per member to
32 MiB. Managed memory is not a hard process RSS cap. Raw hashes:

- Stock ZIP: `03da4fce7ebea90d5715ba3501773d410ae663b617027b338ef000a9955dab91`
- News CSV: `5d4c018036bd82ca821da71b7a9c0c7db3289642e0fc6f897ea69f4a0c5135c3`

The profiles expose all per-ticker date ranges/null counts and news year distributions. No licensing,
entity correctness, authenticity, survivorship completeness or historical availability guarantee follows
from a successful parser or checksum.

## Additional calendar diagnostics

The separate full-archive price-quality-detail.json scan found 124 non-XNYS-date observations and
451,479 absent interior raw sessions between each ticker's first/last recorded dates. The latter can
include suspensions, venue differences, ticker history and provider gaps; it is not a proven error count.
The importer quarantines non-XNYS rows and leaves calendar gaps missing. Overlapping validity reason
counts: 1,090,361 missing/non-finite/nonpositive-price rows, 1,084,951 OHLC-order violations and 257
invalid-volume rows. Reasons overlap, especially zero opens below positive lows, and must not be summed.
UTC is explicit in DuckDB analytical connections; a regression test checks the exact source timestamp,
preventing host timezone inheritance from shifting news timestamps. Rebuilt news retains source URLs,
canonicalized evidence URLs, 24-hour proxy availability and today's observation timestamp separately.
