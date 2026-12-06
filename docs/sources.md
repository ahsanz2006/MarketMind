# Technical source checks

Checked 2026-12-06 for implementation decisions; these are external documentation, not supplied
financial observations. Provider access was not represented as tested without actual credentials.

- SEC API contracts: https://www.sec.gov/search-filings/edgar-application-programming-interfaces
- SEC fair-access ceiling and identification: https://www.sec.gov/about/developer-resources
- SEC declared User-Agent: https://www.sec.gov/about/webmaster-frequently-asked-questions
- DuckDB resource configuration: https://duckdb.org/docs/current/configuration/overview
- DuckDB managed memory/spill limitations: https://duckdb.org/2024/07/09/memory-management
- FinBERT model/revision metadata and weights: https://huggingface.co/ProsusAI/finbert
  Pinned revision `0bc2ac10dda6929bcb1f77ccc43c7ec5c424f031`; the current model card lists
  CC BY-NC-SA 4.0 weights. Private research use only here; commercial use requires separate clearance.
- Alpha Vantage free quota, not used as an implemented primary source:
  https://www.alphavantage.co/support/ and https://www.alphavantage.co/documentation/
- Disposable Apple Silicon PostgreSQL binary build source:
  https://github.com/zonkyio/embedded-postgres-binaries
  Maven artifact `embedded-postgres-binaries-darwin-arm64v8:16.16.0`; used only under ignored var/.
- Historical data provenance supplied by handbook: https://github.com/Zdong104/FNSPID_Financial_News_Dataset
  Actual downloaded files have no independent license metadata. Redistribution rights remain unresolved.

No claim in the handbook's NVIDIA CEO narrative was adopted as fact. No fabricated event fixtures,
price series, future provider data or performance numbers were derived from that narrative.
