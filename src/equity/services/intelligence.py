"""Bounded immutable-snapshot reads shared by portfolio alerts and HTTP contracts."""

import json
from datetime import UTC, date, datetime
from typing import Any

import polars as pl

from equity.core.config import Settings
from equity.core.errors import EquityError
from equity.data.storage import SnapshotStore

DATASETS = {
    "narrative_events": ("available_at", ["available_at", "symbol", "candidate_id"]),
    "statements_v3": (
        "available_at",
        ["symbol", "available_at", "accession", "metric", "period_end"],
    ),
    "valuations": ("available_at", ["symbol", "metric", "available_at"]),
    "research_forecasts": ("generated_at", ["generated_at", "symbol", "horizon_sessions"]),
    "statements": ("available_at", ["symbol", "available_at", "accession", "metric", "period_end"]),
    "financial_indicators": ("available_at", ["symbol", "available_at"]),
    "macro_releases": ("available_at", ["series", "available_at"]),
    "news_intelligence": ("available_at", ["available_at", "article_id", "symbol"]),
    "events": ("first_publicly_known_at", ["first_publicly_known_at", "event_id"]),
    "earnings_forecasts": ("cutoff_at", ["symbol", "metric", "cutoff_at", "model_id"]),
    "return_forecasts": (
        "generated_at",
        ["symbol", "horizon_sessions", "generated_at", "model_id"],
    ),
    "company_profiles": ("observed_at", ["symbol", "observed_at"]),
}


def snapshot_page(
    settings: Settings,
    dataset: str,
    symbol: str | None = None,
    as_of: datetime | None = None,
    offset: int = 0,
    limit: int = 50,
    snapshot_id: str | None = None,
    horizon_sessions: int | None = None,
    metric: str | None = None,
    series: str | None = None,
    event_type: str | None = None,
    status: str | None = None,
    start: date | None = None,
    end: date | None = None,
    sort_by: str | None = None,
    direction: str = "desc",
) -> dict[str, Any]:
    if dataset not in DATASETS or not 0 <= offset <= 500000 or not 1 <= limit <= 200:
        raise EquityError("invalid_query", "Invalid bounded snapshot query")
    cutoff = as_of or datetime.now(UTC)
    if cutoff.tzinfo is None or cutoff > datetime.now(UTC):
        raise EquityError("invalid_cutoff", "Non-future UTC-aware cutoff required")
    cutoff = cutoff.astimezone(UTC)
    store = SnapshotStore(settings.data_dir / "curated")
    source = (
        store.resolve(dataset, snapshot_id, verify=True)
        if snapshot_id
        else store.current(dataset, verify=True)
    )
    clock, order = DATASETS[dataset]
    lazy = (
        pl.scan_parquet(str(source / "*.parquet"))
        .with_columns(pl.col(clock).dt.convert_time_zone("UTC"))
        .filter(pl.col(clock) <= cutoff)
    )
    if symbol:
        if "symbol" not in lazy.collect_schema():
            raise EquityError("invalid_filter", "Dataset does not support company filtering")
        lazy = lazy.filter(pl.col("symbol") == symbol)
    schema = lazy.collect_schema()
    for field, value in {
        "horizon_sessions": horizon_sessions,
        "metric": metric,
        "series": series,
        "event_type": event_type,
        "status": status,
    }.items():
        if value is not None:
            if field not in schema:
                raise EquityError("invalid_filter", f"Dataset does not support {field} filtering")
            lazy = lazy.filter(pl.col(field) == value)
    if start and end and start > end:
        raise EquityError("invalid_range", "Start must precede end")
    if start:
        lazy = lazy.filter(pl.col(clock).dt.date() >= start)
    if end:
        lazy = lazy.filter(pl.col(clock).dt.date() <= end)
    allowed = {"symbol", "metric", "series", "period_end", "period", "horizon_sessions", clock}
    if sort_by is not None:
        if sort_by not in allowed or sort_by not in schema:
            raise EquityError("invalid_sort", "Unsupported sort field")
        order = [sort_by, *[c for c in order if c != sort_by]]
    if direction not in ("asc", "desc"):
        raise EquityError("invalid_sort", "Invalid sort direction")
    newest = lazy.select(pl.col(clock).max()).collect().item()
    frame = (
        lazy.sort(order, descending=direction == "desc", nulls_last=True)
        .slice(offset, limit + 1)
        .collect(engine="streaming")
    )
    rows = frame.head(limit).to_dicts()
    for row in rows:
        for field in ("free_cash_flow", "prediction", "lower_bound", "upper_bound"):
            if field in row and row[field] is not None:
                row[field] = str(row[field])
    return {
        "data": rows,
        "snapshot_id": source.name,
        "as_of": cutoff,
        "next_offset": offset + limit if frame.height > limit else None,
        "coverage": "Immutable source snapshot; null means unknown/unavailable, not zero",
        "freshness": {
            "source_created_at": json.loads((source / "manifest.json").read_text())["created_at"],
            "newest_known_available_at": newest,
            "source_age_seconds": max(
                0,
                (
                    datetime.now(UTC)
                    - datetime.fromisoformat(
                        json.loads((source / "manifest.json").read_text())["created_at"]
                    )
                ).total_seconds(),
            ),
        },
        "availability": "available" if rows else "unavailable",
    }
