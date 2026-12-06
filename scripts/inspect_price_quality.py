"""Additional full-archive validity and interior session-coverage diagnostics, without collecting bars."""

import zipfile
from bisect import bisect_left, bisect_right
from datetime import UTC, date, datetime
from pathlib import Path

import polars as pl

from equity.core.clock import sessions
from equity.data.prices import PRICE_COLUMNS, archive_members, invalid_bars, read_member
from equity.data.storage import atomic_json

archive_path = Path("Data/raw/stock_prices/full_history.zip")
calendar = sessions(date(1962, 1, 2), date(2024, 1, 1))
calendar_set = set(calendar)
records = []
headers = set()
with zipfile.ZipFile(archive_path) as archive:
    for member in archive_members(archive_path):
        with archive.open(member) as stream:
            headers.add(stream.readline().decode().strip())
        frame = read_member(archive, member, datetime.now(UTC))
        dates = set(frame["session"].drop_nulls().to_list())
        valid = frame.filter(~invalid_bars())
        valid_dates = set(valid["session"].to_list())
        start, end = min(dates), max(dates)
        expected = bisect_right(calendar, end) - bisect_left(calendar, start)
        reasons = frame.select(
            pl.any_horizontal(
                [
                    pl.col(c).is_null() | ~pl.col(c).is_finite() | (pl.col(c) <= 0)
                    for c in PRICE_COLUMNS
                ]
            )
            .sum()
            .alias("missing_nonfinite_nonpositive_price"),
            (
                (pl.col("high") < pl.max_horizontal("open", "close", "low"))
                | (pl.col("low") > pl.min_horizontal("open", "close", "high"))
            )
            .sum()
            .alias("ohlc_order"),
            (
                pl.col("volume").is_null()
                | ~pl.col("volume").is_finite()
                | (pl.col("volume") < 0)
                | (pl.col("volume") != pl.col("volume").floor())
            )
            .sum()
            .alias("invalid_volume"),
        ).row(0, named=True)
        records.append(
            {
                "symbol": Path(member).stem,
                "expected_sessions_between_first_last_observation": expected,
                "missing_raw_sessions_interior": expected - len(dates & calendar_set),
                "missing_or_invalid_sessions_interior": expected - len(valid_dates & calendar_set),
                "non_xnys_date_count": len(dates - calendar_set),
                "reasons_can_overlap": reasons,
            }
        )
summary = {
    "schema_orders": sorted(headers),
    "tickers": records,
    "non_xnys_date_rows": sum(r["non_xnys_date_count"] for r in records),
    "missing_raw_sessions_interior": sum(r["missing_raw_sessions_interior"] for r in records),
    "invalid_reason_totals_can_overlap": {
        k: sum(r["reasons_can_overlap"][k] for r in records)
        for k in records[0]["reasons_can_overlap"]
    },
    "limitations": "Interior missing sessions are not proof of provider error; trading halts, venue calendars and issuer history need verification",
}
atomic_json(Path("docs/reports/price-quality-detail.json"), summary)
print({k: v for k, v in summary.items() if k != "tickers"})
