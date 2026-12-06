# News and corporate event intelligence

Phase D executed 2026-12-06. Historical originals and the original 19,912 scores remain immutable.
Authenticated Finnhub collection added current company-associated news; source URLs/publication and
actual ingestion times are separate. The new scored/intelligence snapshot contains 22623
article/company associations, 152 online lexical near-duplicate associations,
2011 candidate multi-company associations and 22471 clusters.
These are source/algorithm associations, not verified distinct corporate developments.

The 23-class event taxonomy covers leadership, earnings/surprises/guidance, products/contracts/M&A,
restructuring/layoffs, regulatory/legal/export/cybersecurity, dividends/buybacks/ratings/bankruptcy and
operational disruptions. Rules retain negation/rumor uncertainty, entity_verified=false, supporting
excerpts and version. Severity/occurrence timestamps remain null when not established. Review priority
is an explicitly unvalidated rule, not a calibrated financial severity or return probability.

Company aliases and source-provided ticker associations are distinguished. Near-duplicate clustering
uses Jaccard >=.85 within 48 availability hours, sequentially; a future article cannot merge old
clusters. Source categories distinguish official SEC domains, established media reports and unverified
sources without pretending an empirical truth/reliability probability was measured. Syndicated
versions contribute one cluster per aggregation window. Coverage remains unknown when no source item
exists; no-news windows are not filled with fabricated neutral sentiment.

FinBERT retains positive/neutral/negative probabilities, text IDs/hashes, pinned revision, trusted
safetensors hash, tokenizer revision, CPU/batch/truncation settings and processing time. The trusted
weight hash is verified before model deserialization. Exact repository revision provenance was checked
against the primary Hugging Face API (reports/nlp-provenance-source.json). The pinned revision is dated
2026-10-12; repository dates are publication proxies, not historical observed_at or proof of the full
training-corpus cutoff. The modern model is not claimed available in the 2015-2020 article period.
Historical news-feature comparisons are explicitly retrospective, never promoted as historical
deployable strategies. Current descriptive inference and cached replay do not establish accuracy.

Official SEC 8-K metadata yields independently source-identified filing-item records with CIK,
accession, acceptance, source filing, detection time and evidence. Verification means the filing and
item exist, not that a CEO resigned or an announcement first reached the market at the SEC timestamp.
Item 5.02 includes compensation as well as leadership; it is not automatically called a CEO departure.
Item 2.02 is labeled earnings-results filing, not an unverified earnings surprise. Full narrative
verification, earliest issuer IR times and a calibrated severity truth corpus remain incomplete.

Actual per-company filing-event counts and immutable snapshot IDs are in
reports/news-event-intelligence.json. Extended event studies use full sessions after source
availability, pre-event market-model estimation, 1/3/5/10/30-session CARs, observed volume/volatility
where supported, and explicit uncertainty/overlap limits. Their numerical corpus evaluation is
reported separately after execution; no event impact predictor is trained on unverified narratives.

Selected regression tests passed for entity/negation/duplicate/retrospective guards, technical future
invariance and event-study pre-event fitting. No labeled sentiment/event accuracy corpus was supplied,
so precision/recall/semantic truth and causal price impact are not invented.

## Executed development corpus study

`reports/event-corpus-evaluation.json` records 1,454 pre-2024 earnings-results filing candidates: 993 included across 19 issuers, 59 overlapping post windows excluded and 402 lacking complete windows excluded. Estimation uses 120 sessions ending ten sessions before the first full session after SEC acceptance. CAR windows are 1/3/5/10/30 sessions; volume ratios and post-event volatility use observed bars. Issuer-cluster bootstrap intervals use 2,000 draws; few clusters and cross-issuer date dependence limit confidence. Sector-relative results remain unavailable without point-in-time sector benchmarks. No narrative severity/CEO departure truth or causal predictor is inferred from filing item codes.
