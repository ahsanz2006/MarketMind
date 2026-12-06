# ruff: noqa: E402
"""Bounded full-archive coverage reconciliation. Never writes source data or active pointers."""

import json
import os
from datetime import UTC, datetime
from pathlib import Path

for variable in (
    "POLARS_MAX_THREADS",
    "OMP_NUM_THREADS",
    "OPENBLAS_NUM_THREADS",
    "VECLIB_MAXIMUM_THREADS",
):
    os.environ[variable] = "1" if os.environ.get(variable) == "1" else "2"

import polars as pl  # noqa: E402

from equity.core.config import Settings
from equity.core.resources import heavy_work
from equity.data.news import check_header, sql_literal
from equity.data.storage import SnapshotStore, analytics, atomic_json, sha256
from equity.ml.news import canonical_url


@heavy_work
def main() -> None:
    settings = Settings(duckdb_memory="1GB", threads=1)
    path = settings.data_dir / "raw/news/All_external.csv"
    check_header(path)
    out = Path("docs/reports/completion-coverage")
    out.mkdir(parents=True, exist_ok=True)
    store = SnapshotStore(settings.data_dir / "curated")
    source = store.current("news", verify=True)
    scored = store.current("scored_news", verify=True)
    metadata = json.loads((source / "manifest.json").read_text())["metadata"]
    wanted = metadata["symbols"]
    start, end = metadata["start"], metadata["end_exclusive"]
    with analytics(settings, str(settings.state_dir / "completion-coverage.duckdb")) as db:
        db.execute("DROP TABLE IF EXISTS articles")
        db.execute(
            """CREATE TABLE articles AS SELECT
            upper(trim(Stock_symbol)) symbol,
            try_strptime(Date, '%Y-%m-%d %H:%M:%S UTC') published_at,
            trim(Article_title) headline, trim(Url) url,
            coalesce(nullif(trim(Publisher),''),'UNKNOWN') publisher,
            coalesce(nullif(lower(regexp_extract(Url, '^https?://([^/ :]+)',1)),''),'UNKNOWN') source_host
            FROM read_csv(?, header=true, all_varchar=true, strict_mode=true,
                max_line_size=16777216, buffer_size=33554432)""",
            [str(path)],
        )
        db.execute(
            """CREATE OR REPLACE TEMP VIEW classified AS SELECT *,
            year(published_at) AS news_year,
            CASE WHEN symbol IS NULL OR symbol='' THEN 'missing_company'
            WHEN NOT regexp_full_match(symbol,'[A-Z][A-Z0-9.\\-]{0,15}') THEN 'invalid_company'
            WHEN symbol NOT IN (SELECT unnest(__WATCHLIST__)) THEN 'outside_watchlist'
            WHEN published_at IS NULL THEN 'invalid_timestamp'
            WHEN published_at < ?::TIMESTAMP OR published_at >= ?::TIMESTAMP THEN 'outside_date_window'
            WHEN headline IS NULL OR headline='' THEN 'missing_headline'
            WHEN url IS NULL OR NOT regexp_matches(url,'^https?://[^/ ]+') THEN 'invalid_url'
            ELSE 'eligible_before_canonical_dedupe' END exclusion_reason
            FROM articles""".replace(
                "__WATCHLIST__", "[" + ",".join(sql_literal(x) for x in wanted) + "]"
            )
            .replace("?::TIMESTAMP", sql_literal(start) + "::TIMESTAMP", 1)
            .replace("?::TIMESTAMP", sql_literal(end) + "::TIMESTAMP", 1)
        )
        # These are aggregate tables, including null entities and absent publisher labels.
        outputs = {}
        for name, dimensions in {
            "company": "symbol",
            "year": "news_year",
            "publisher": "publisher",
            "source_host": "source_host",
            "exclusion": "exclusion_reason",
            "company_year_source_exclusion": "symbol,news_year,source_host,exclusion_reason",
        }.items():
            query = f'SELECT {dimensions},count(*) AS "rows" FROM classified GROUP BY {dimensions} ORDER BY {dimensions}'
            file = out / f"{name}.parquet"
            db.execute(
                f"COPY ({query}) TO {sql_literal(str(file))} (FORMAT PARQUET, COMPRESSION ZSTD)"
            )
            if name != "company_year_source_exclusion":
                outputs[name] = db.execute(query).fetchall()
        eligible = db.execute(
            "SELECT symbol,published_at,headline,url,publisher,source_host FROM classified WHERE exclusion_reason='eligible_before_canonical_dedupe'"
        ).fetchall()
        # Raw URL duplicate status across the complete archive; null URLs have unknown identity.
        duplicate_query = """SELECT symbol,news_year,source_host,duplicate_status,count(*) AS "rows" FROM (
            SELECT symbol,news_year,source_host,
            CASE WHEN url IS NULL OR url='' THEN 'unknown_url_identity'
                 WHEN row_number() OVER (PARTITION BY symbol,url ORDER BY published_at,headline)>1
                 THEN 'repeated_symbol_raw_url' ELSE 'first_symbol_raw_url' END duplicate_status
            FROM classified) GROUP BY symbol,news_year,source_host,duplicate_status"""
        db.execute(
            f"COPY ({duplicate_query}) TO {sql_literal(str(out / 'company_year_source_duplicates.parquet'))} (FORMAT PARQUET, COMPRESSION ZSTD)"
        )
        # Only the bounded watchlist subset reaches Python for exact importer URL semantics.
        selected = []
        invalid_canonical = 0
        for symbol, instant, headline, url, publisher, host in eligible:
            try:
                canonical = canonical_url(url)
            except ValueError:
                invalid_canonical += 1
                continue
            selected.append(
                {
                    "symbol": symbol,
                    "published_at": instant.replace(tzinfo=UTC),
                    "headline": headline,
                    "url": canonical,
                    "publisher": publisher,
                    "source_host": host,
                }
            )
        frame = pl.DataFrame(selected).sort("published_at", "headline")
        dedup = frame.unique(["symbol", "url"], keep="first", maintain_order=True)
        duplicate_selected = (
            frame.with_columns(
                pl.col("published_at").dt.year().alias("year"),
                pl.struct("symbol", "url").is_first_distinct().alias("first_canonical_association"),
            )
            .group_by("symbol", "year", "source_host", "first_canonical_association")
            .len()
        )
        duplicate_selected.write_parquet(out / "selected_duplicate_status.parquet")
        actual = pl.scan_parquet(str(source / "**/*.parquet"), hive_partitioning=False).collect()
        scores = (
            pl.scan_parquet(str(scored / "*.parquet"))
            .select("article_id", "positive", "negative", "neutral", "sentiment_vintage_verified")
            .collect()
        )
        # Scored subset coverage is distinct from the raw source's eligible associations.
        for name, fields in {
            "selected_company": ["symbol"],
            "selected_year": ["year"],
            "selected_source": ["source_host"],
            "selected_company_year_source": ["symbol", "year", "source_host"],
        }.items():
            grouped = (
                dedup.with_columns(pl.col("published_at").dt.year().alias("year"))
                .group_by(fields)
                .len()
                .sort(fields)
            )
            grouped.write_parquet(out / f"{name}.parquet")
            if name != "selected_company_year_source":
                outputs[name] = grouped.to_dicts()
        report = {
            "audited_at": datetime.now(UTC),
            "raw_rows": db.execute("SELECT count(*) FROM articles").fetchone()[0],
            "raw_sha256": sha256(path),
            "memory_limit": "1GB",
            "threads": 1,
            "watchlist": wanted,
            "start": start,
            "end_exclusive": end,
            "eligible_before_canonical_dedupe": len(eligible),
            "invalid_canonical_urls": invalid_canonical,
            "duplicate_canonical_associations": frame.height - dedup.height,
            "recomputed_accepted": dedup.height,
            "actual_news_snapshot": source.name,
            "actual_news_rows": actual.height,
            "scored_snapshot": scored.name,
            "scored_rows": scores.height,
            "missing_scores": actual.select("article_id")
            .join(scores.select("article_id"), on="article_id", how="anti")
            .height,
            "historically_verified_sentiment_rows": scores.filter(
                pl.col("sentiment_vintage_verified")
            ).height,
            "raw_duplicate_metrics": {
                k: v
                for k, v in json.loads(Path("docs/reports/news-profile.json").read_text()).items()
                if "duplicate" in k
            },
            "breakdowns": outputs,
            "limitations": [
                "Counts are source ticker associations; issuer identity is unverified",
                "Source host is URL provenance, not verified primary-source status",
                "Duplicate definitions overlap and must not be added",
                "No missing company is inferred from text",
            ],
        }
        atomic_json(out / "summary.json", report)
        print(json.dumps({k: v for k, v in report.items() if k != "breakdowns"}, default=str))


if __name__ == "__main__":
    main()
