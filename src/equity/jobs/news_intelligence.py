"""Continuous news annotations and official filing-event provenance, without semantic truth inflation."""

import hashlib
import json
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any

import polars as pl

from equity.core.config import Settings
from equity.data.storage import SnapshotStore, atomic_json
from equity.jobs.news_scoring import score_news
from equity.jobs.pipelines import ingest_live_news
from equity.ml.intelligence import cluster_news, event_candidates

ITEMS = {
    "2.02": "earnings_results_filing",
    "1.01": "material_agreement_filing",
    "2.01": "acquisition_disposition_filing",
    "2.05": "restructuring_cost_filing",
    "2.06": "impairment_filing",
    "3.01": "listing_compliance_filing",
    "5.02": "leadership_or_compensation_filing",
    "7.01": "regulation_fd_disclosure",
    "8.01": "other_material_filing",
}


def filing_events(filings: pl.DataFrame) -> pl.DataFrame:
    rows = []
    for row in filings.filter(pl.col("form").is_in(["8-K", "8-K/A"])).iter_rows(named=True):
        if row["accepted_at"] is None:
            continue
        for item, kind in ITEMS.items():
            if item not in (row["items"] or ""):
                continue
            document = row["primary_document"] or ""
            if "/" in document or ".." in document:
                document = ""
            rows.append(
                {
                    "event_id": hashlib.sha256(
                        f"{row['company_id']}|{row['accession']}|{item}".encode()
                    ).hexdigest(),
                    "symbol": row["symbol"],
                    "company_id": row["company_id"],
                    "event_type": kind,
                    "description": f"SEC {row['form']} item {item} filing disclosure",
                    "event_at": None,
                    "first_publicly_known_at": row["accepted_at"],
                    "first_known_basis": "SEC dissemination; earlier issuer announcement not independently established",
                    "detected_at": row["observed_at"],
                    "source_url": f"https://www.sec.gov/Archives/edgar/data/{row['cik']}/{row['accession'].replace('-', '')}/{document}",
                    "accession": row["accession"],
                    "source_reliability": "official_sec_metadata",
                    "verification": "official_filing_metadata_verified",
                    "semantic_verification": "No independent confirmation of narrative, severity or earliest issuer IR release",
                    "sentiment": None,
                    "severity": None,
                    "impact_horizon": None,
                    "model_version": "sec-filing-rules-v1",
                    "supporting_evidence": f"accession={row['accession']};form={row['form']};item={item}",
                    "related_articles": [],
                    "duplicate_event_relationship": None,
                }
            )
    schema: dict[str, Any] = {
        "event_id": pl.String,
        "symbol": pl.String,
        "company_id": pl.String,
        "event_type": pl.String,
        "description": pl.String,
        "event_at": pl.Datetime("us", "UTC"),
        "first_publicly_known_at": pl.Datetime("us", "UTC"),
        "first_known_basis": pl.String,
        "detected_at": pl.Datetime("us", "UTC"),
        "source_url": pl.String,
        "accession": pl.String,
        "source_reliability": pl.String,
        "verification": pl.String,
        "semantic_verification": pl.String,
        "sentiment": pl.Float64,
        "severity": pl.Float64,
        "impact_horizon": pl.Int64,
        "model_version": pl.String,
        "supporting_evidence": pl.String,
        "related_articles": pl.List(pl.String),
        "duplicate_event_relationship": pl.String,
    }
    return pl.DataFrame(rows, schema=schema).unique("event_id", keep="first")


def news_intelligence(
    settings: Settings, symbols: list[str], start: date, end: date
) -> dict[str, Any]:
    ingestion = ingest_live_news(settings, symbols, start, end)
    scoring = score_news(settings)
    store = SnapshotStore(settings.data_dir / "curated")
    source = store.current("scored_news", verify=True)
    lazy = pl.scan_parquet(str(source / "*.parquet"))
    if lazy.select(pl.len()).collect().item() > settings.max_train_rows:
        raise ValueError("News intelligence exceeds bounded row budget")
    news = cluster_news(lazy.collect(engine="streaming"))
    news = news.with_columns(
        pl.Series(
            "event_candidates_v2",
            [
                json.dumps(event_candidates(row["headline"], row["symbol"]))
                for row in news.iter_rows(named=True)
            ],
        )
    )
    metadata = {
        "source_scored_snapshot": source.name,
        "source_news_snapshot": store.current("news").name,
        "event_rule_version": "events-v2",
        "duplicate_rule": "online within-48-hour Jaccard >= .85, future arrivals cannot merge old clusters",
        "historical_nlp_vintage_verified": False,
        "model_release_evidence": "docs/reports/nlp-provenance-source.json; repository date is publication proxy, not historical observed_at or training-corpus cutoff",
    }
    with store.writer("news_intelligence", metadata) as stage:
        news.write_parquet(stage / "articles.parquet", compression="zstd")
    filing_source = store.current("filings", verify=True)
    counts = []
    with store.writer(
        "events",
        {
            "source_filings_snapshot": filing_source.name,
            "verification": "Official filing identity/items; not verified narrative or severity",
        },
    ) as stage:
        for file in filing_source.glob("*.parquet"):
            events = filing_events(pl.read_parquet(file))
            events.write_parquet(stage / file.name, compression="zstd")
            counts.append(
                {
                    "symbol": file.stem,
                    "official_filing_events": events.height,
                    "earnings_results_filings": events.filter(
                        pl.col("event_type") == "earnings_results_filing"
                    ).height,
                }
            )
    report = {
        "processed_at": datetime.now(UTC),
        "ingestion": ingestion,
        "scoring": scoring,
        "articles": news.height,
        "near_duplicate_associations": news.filter(pl.col("near_duplicate")).height,
        "intelligence_clusters": news["intelligence_cluster_id"].n_unique(),
        "multicompany_associations": news.filter(
            pl.col("associated_companies").list.len() > 1
        ).height,
        "source_categories": news.group_by("source_category").len().to_dicts(),
        "official_filing_events": counts,
        "semantic_event_truth_corpus": False,
        "historical_nlp_strategy_approval": False,
        "event_severity_model": None,
        "news_snapshot": store.current("news_intelligence").name,
        "events_snapshot": store.current("events").name,
    }
    atomic_json(Path("docs/reports/news-event-intelligence.json"), report)
    return report
