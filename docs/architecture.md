# Backend architecture

FastAPI exposes account-isolated research and manual portfolio APIs. PostgreSQL stores accounts, revocable sessions, refresh-token tombstones, rate buckets, portfolios, append-only transactions/valuations, watchlists, alerts and job records. Alembic head is `0005_accounts`; startup never creates tables.

```
SEC / Finnhub / FRED-ALFRED / Yahoo
  -> allowlisted bounded provider clients, persistent quotas/cache/circuits
  -> new immutable raw API responses (original historical inputs untouched)
  -> normalized statements, filings, macro vintages, news and prices
  -> immutable hashed Parquet snapshots with atomic current pointers
  -> versioned point-in-time features -> trusted local candidate artifacts
  -> research metrics, candidate forecasts, deterministic WAIT approval boundary

Manual ledger -> Decimal replay -> valuations -> return/risk/scenario calculations
Accounts -> owner-scoped portfolios/watchlists/alerts; administrator operations separate
Worker -> host lease + PostgreSQL advisory lease -> persistent retries/dead letters
```

SEC statements preserve concept, original Decimal string, units, accession, period, filing acceptance/proxy, observed time and revisions. Exact issuer-quarter keys avoid fiscal-calendar row-shift mistakes. Bank definitions suppress inappropriate industrial ratios. Derived same-filing cumulative differences never synthesize EPS. Macro vintages preserve revisions; vintage dates are availability proxies, never historical observed times. VIX temporal violations are quarantined and excluded from historical features. Current company industry labels are not historical sector membership.

News stores original source associations, canonical IDs, online duplicate clusters, pinned sentiment lineage and lexical candidate events. SEC item records verify filing identity/items only. A modern NLP weight publication proxy does not make historical inference historically deployable. No article or LLM can override model approval.

Research fits transforms on training, calibrates on a separate period, purges overlapping targets and locks final selection. The original exposed evaluation became development. New final choices were frozen before 2025+ evaluation. Additional growth objectives use pre-2024 development only; the final period is not reused. Snapshot/model hashes and archived source/dependency locks permit inspection.

The synchronous worker serializes analytics, retries at schedule cadence, abandons records after acquiring an otherwise exclusive database lease, and dead-letters after three failures. SIGTERM stops future ticks and lets the current task finish. Optional monthly development retraining cannot approve or activate a trading policy. Candidate shadow transitions/rollback have atomic pointers and audit records; live policy promotion remains blocked.

The API reads shared curated data, never raw multi-GB CSVs. The API container has a nonroot user, read-only root/data, dropped capabilities and no default NLP stack. The worker needs writable data/state and optional ML dependencies for selected jobs. Managed memory limits are not a total RSS guarantee. This is a single-machine research design, not a tested multi-region service.
