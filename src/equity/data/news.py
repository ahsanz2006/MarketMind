import csv
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from duckdb.func import FunctionNullHandling

from equity.core.config import Settings
from equity.data.storage import SnapshotStore, analytics, sha256
from equity.ml.news import canonical_url

NEWS_COLUMNS = [
    "Date",
    "Article_title",
    "Stock_symbol",
    "Url",
    "Publisher",
    "Author",
    "Article",
    "Lsa_summary",
    "Luhn_summary",
    "Textrank_summary",
    "Lexrank_summary",
]


def check_header(path: Path) -> None:
    with path.open(newline="", encoding="utf-8") as stream:
        if next(csv.reader(stream)) != NEWS_COLUMNS:
            raise ValueError("Unexpected historical news schema")


def sql_literal(value: str) -> str:
    return "'" + value.replace("'", "''") + "'"


def profile_news(path: Path, settings: Settings) -> dict[str, Any]:
    check_header(path)
    # Disk-backed compact table. Long article bodies are scanned but not retained in RAM.
    settings.state_dir.mkdir(parents=True, exist_ok=True)
    dbpath = settings.state_dir / "news-profile.duckdb"
    with analytics(settings, str(dbpath)) as db:
        db.execute("DROP TABLE IF EXISTS profile")
        missing = ", ".join(
            f'count(*) FILTER (WHERE "{c}" IS NULL OR trim("{c}")=\'\') AS "{c}"'
            for c in NEWS_COLUMNS
        )
        db.execute(
            f"CREATE OR REPLACE TEMP VIEW raw AS SELECT * FROM read_csv({sql_literal(str(path.resolve()))}, header=true, "
            "all_varchar=true, delim=',', quote='\"', escape='\"', strict_mode=true, "
            "max_line_size=16777216)"
        )
        nulls = db.execute(f"SELECT {missing} FROM raw").fetchone()
        fields = ",".join(f'"{c}"' for c in NEWS_COLUMNS)
        db.execute(f"""CREATE TABLE profile AS SELECT
            try_strptime(Date, '%Y-%m-%d %H:%M:%S UTC') AS published_at,
            upper(trim(Stock_symbol)) AS symbol, trim(Url) AS url,
            lower(regexp_replace(trim(Article_title), '\\s+', ' ', 'g')) AS title,
            sha256(to_json(row({fields}))) AS row_hash FROM raw""")
        result = db.execute("""SELECT count(*), min(published_at), max(published_at),
            count(*) FILTER (WHERE published_at IS NULL), count(DISTINCT symbol),
            count(*) - count(DISTINCT row_hash) FROM profile""").fetchone()
        assert result is not None and nulls is not None
        duplicates = db.execute("""SELECT coalesce(sum(n-1),0) FROM
            (SELECT count(*) n FROM profile WHERE url IS NOT NULL AND url<>''
             GROUP BY symbol,url HAVING count(*)>1)""").fetchone()
        title_duplicates = db.execute("""SELECT coalesce(sum(n-1),0) FROM
            (SELECT count(*) n FROM profile WHERE title IS NOT NULL AND title<>''
             GROUP BY symbol,title,published_at HAVING count(*)>1)""").fetchone()
        tickers = db.execute(
            "SELECT symbol,count(*) FROM profile GROUP BY symbol ORDER BY symbol"
        ).fetchall()
        years = db.execute(
            "SELECT year(published_at),count(*) FROM profile GROUP BY 1 ORDER BY 1"
        ).fetchall()
        invalid_urls = db.execute(
            "SELECT count(*) FROM profile WHERE url IS NULL OR "
            "NOT regexp_matches(url, '^https?://[^/ ]+')"
        ).fetchone()
        return {
            "path": str(path),
            "bytes": path.stat().st_size,
            "sha256": sha256(path),
            "schema": NEWS_COLUMNS,
            "rows": result[0],
            "date_min": result[1],
            "date_max": result[2],
            "invalid_timestamps": result[3],
            "ticker_count": result[4],
            "exact_row_hash_duplicates": result[5],
            "ticker_url_duplicate_rows": duplicates[0] if duplicates else None,
            "ticker_title_timestamp_duplicate_rows": title_duplicates[0]
            if title_duplicates
            else None,
            "invalid_urls": invalid_urls[0] if invalid_urls else None,
            "missing": dict(zip(NEWS_COLUMNS, nulls, strict=True)),
            "tickers": tickers,
            "years": years,
            "observed_at": datetime.now(UTC),
            "availability": "archive publication proxy; first-observed times unavailable",
        }


def import_news(
    path: Path, symbols: list[str], start: str, end: str, store: SnapshotStore, settings: Settings
) -> dict[str, Any]:
    check_header(path)
    observed = datetime.now(UTC)
    metadata: dict[str, Any] = {
        "source": str(path),
        "source_sha256": sha256(path),
        "start": start,
        "end_exclusive": end,
        "symbols": symbols,
        "observed_at": observed,
        "availability_proxy": True,
        "lag_hours": settings.news_archive_lag_hours,
    }
    with store.writer("news", metadata) as stage, analytics(settings) as db:

        def normalized_url(value: str | None) -> str | None:
            if value is None:
                return None
            try:
                return canonical_url(value)
            except ValueError:
                return None

        db.create_function(
            "canonical_url",
            normalized_url,
            ["VARCHAR"],
            "VARCHAR",
            null_handling=FunctionNullHandling.SPECIAL,
        )
        # Bound raw input through streaming CSV projection and filtering; no Python accumulation.
        db.execute(
            "CREATE TEMP TABLE selected AS SELECT upper(trim(Stock_symbol)) symbol, "
            "try_strptime(Date, '%Y-%m-%d %H:%M:%S UTC')::TIMESTAMPTZ published_at, "
            "trim(Article_title) headline, trim(Url) source_url, canonical_url(Url) url, Publisher publisher "
            "FROM read_csv(?,header=true,all_varchar=true,strict_mode=true,max_line_size=16777216) "
            "WHERE upper(trim(Stock_symbol)) IN (SELECT unnest(?))",
            [str(path), symbols],
        )
        db.execute(
            "CREATE TEMP TABLE clean AS SELECT *, "
            "sha256(symbol || '|' || url) article_id, "
            "sha256(lower(regexp_replace(headline,'\\s+',' ','g'))) event_cluster_id, "
            "published_at + ? * INTERVAL '1 hour' available_at, ?::TIMESTAMPTZ observed_at, "
            "true availability_proxy, 'candidate' verification "
            "FROM selected WHERE published_at>=?::TIMESTAMPTZ AND published_at<?::TIMESTAMPTZ "
            "AND headline IS NOT NULL AND headline<>'' AND regexp_matches(url,'^https?://[^/ ]+') "
            "QUALIFY row_number() OVER (PARTITION BY symbol,url ORDER BY published_at,headline)=1",
            [settings.news_archive_lag_hours, observed, start, end],
        )
        count = db.execute("SELECT count(*) FROM clean").fetchone()
        metadata["accepted"] = count[0] if count else 0
        if not metadata["accepted"]:
            raise ValueError("Empty filtered news subset")
        # Date partitioning limits writer fanout; parquet row groups stay small.
        db.execute(
            f"COPY (SELECT *,year(published_at) AS news_year FROM clean) TO "
            f"{sql_literal(str(stage / 'articles'))} (FORMAT PARQUET, COMPRESSION ZSTD, "
            "PARTITION_BY(news_year), ROW_GROUP_SIZE 16384)"
        )
    return metadata
