"""Bounded immutable-snapshot reads shared by portfolio alerts and HTTP contracts."""

from datetime import UTC, datetime
from typing import Any

import polars as pl

from equity.core.config import Settings
from equity.core.errors import EquityError
from equity.data.storage import SnapshotStore

DATASETS = {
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
) -> dict[str, Any]:
    if dataset not in DATASETS or not 0 <= offset <= 500000 or not 1 <= limit <= 200:
        raise EquityError("invalid_query", "Invalid bounded snapshot query")
    cutoff = as_of or datetime.now(UTC)
    if cutoff.tzinfo is None or cutoff > datetime.now(UTC):
        raise EquityError("invalid_cutoff", "Non-future UTC-aware cutoff required")
    store = SnapshotStore(settings.data_dir / "curated")
    source = (
        store.resolve(dataset, snapshot_id, verify=True)
        if snapshot_id
        else store.current(dataset, verify=True)
    )
    clock, order = DATASETS[dataset]
    lazy = pl.scan_parquet(str(source / "*.parquet")).filter(pl.col(clock) <= cutoff)
    if symbol:
        if "symbol" not in lazy.collect_schema():
            raise EquityError("invalid_filter", "Dataset does not support company filtering")
        lazy = lazy.filter(pl.col("symbol") == symbol)
    frame = (
        lazy.sort(order, descending=True, nulls_last=True)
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
    }
