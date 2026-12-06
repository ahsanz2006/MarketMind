import io
import zipfile
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any

import polars as pl

from equity.core.clock import sessions
from equity.data.storage import SnapshotStore, sha256

PRICE_COLUMNS = ["open", "high", "low", "close", "adj_close"]
RAW_COLUMNS = ["date", "volume", "open", "high", "low", "close", "adj close"]


def normalize_prices(frame: pl.DataFrame, symbol: str, observed_at: datetime) -> pl.DataFrame:
    if set(frame.columns) != set(RAW_COLUMNS):
        raise ValueError(f"Unexpected price schema for {symbol}: {frame.columns}")
    return (
        frame.rename({"date": "session", "adj close": "adj_close"})
        .with_columns(
            pl.col("session").str.to_date("%Y-%m-%d", strict=False),
            pl.col(*PRICE_COLUMNS, "volume").cast(pl.Float64, strict=False),
            pl.lit(symbol.upper()).alias("symbol"),
            pl.lit(observed_at).alias("observed_at"),
            pl.lit(None, dtype=pl.Float64).alias("dividend"),
            pl.lit(None, dtype=pl.Float64).alias("split"),
            pl.lit("USD").alias("currency"),
        )
        .sort("session")
    )


def invalid_bars() -> pl.Expr:
    return (
        pl.col("session").is_null()
        | pl.any_horizontal(
            [pl.col(c).is_null() | ~pl.col(c).is_finite() | (pl.col(c) <= 0) for c in PRICE_COLUMNS]
        )
        | pl.col("volume").is_null()
        | ~pl.col("volume").is_finite()
        | (pl.col("volume") < 0)
        | (pl.col("volume") != pl.col("volume").floor())
        | (pl.col("high") < pl.max_horizontal("open", "close", "low"))
        | (pl.col("low") > pl.min_horizontal("open", "close", "high"))
    ).fill_null(True)


def archive_members(path: Path) -> list[str]:
    with zipfile.ZipFile(path) as archive:
        return sorted(
            i.filename
            for i in archive.infolist()
            if i.filename.endswith(".csv")
            and not i.filename.startswith("__MACOSX/")
            and not Path(i.filename).name.startswith(".")
        )


def read_member(archive: zipfile.ZipFile, member: str, observed_at: datetime) -> pl.DataFrame:
    # Archive path is never extracted or trusted as a filesystem path.
    if archive.getinfo(member).file_size > 32 * 1024 * 1024:
        raise ValueError("Archive member exceeds per-instrument 32 MiB limit")
    with archive.open(member) as stream:
        frame = pl.read_csv(io.BytesIO(stream.read()), infer_schema=False)
    return normalize_prices(frame, Path(member).stem, observed_at)


def profile_prices(path: Path) -> dict[str, Any]:
    observed = datetime.now(UTC)
    tickers: list[dict[str, Any]] = []
    with zipfile.ZipFile(path) as archive:
        for member in archive_members(path):
            f = read_member(archive, member, observed)
            valid = f.filter(~invalid_bars())
            dup = f.height - f.unique(["session"]).height
            conflicting = (
                f.group_by("session")
                .agg(pl.struct(PRICE_COLUMNS + ["volume"]).n_unique().alias("versions"))
                .filter(pl.col("versions") > 1)
                .height
            )
            tickers.append(
                {
                    "symbol": Path(member).stem,
                    "rows": f.height,
                    "date_min": f["session"].min(),
                    "date_max": f["session"].max(),
                    "nulls": f.select(pl.col("session", "volume", *PRICE_COLUMNS).null_count()).row(
                        0, named=True
                    ),
                    "invalid_rows": f.height - valid.height,
                    "duplicate_session_rows": dup,
                    "conflicting_sessions": conflicting,
                    "uncompressed_bytes": archive.getinfo(member).file_size,
                }
            )
    return {
        "path": str(path),
        "bytes": path.stat().st_size,
        "sha256": sha256(path),
        "schema": RAW_COLUMNS,
        "members": len(tickers),
        "rows": sum(x["rows"] for x in tickers),
        "invalid_rows": sum(x["invalid_rows"] for x in tickers),
        "duplicate_session_rows": sum(x["duplicate_session_rows"] for x in tickers),
        "conflicting_sessions": sum(x["conflicting_sessions"] for x in tickers),
        "date_min": min(x["date_min"] for x in tickers if x["date_min"]),
        "date_max": max(x["date_max"] for x in tickers if x["date_max"]),
        "tickers": tickers,
    }


def import_prices(path: Path, symbols: list[str], store: SnapshotStore) -> dict[str, Any]:
    observed = datetime.now(UTC)
    members = {Path(m).stem.upper(): m for m in archive_members(path)}
    missing = sorted(set(symbols) - set(members))
    if missing:
        raise ValueError(f"Missing archive symbols: {missing}")
    summary: dict[str, Any] = {
        "source": str(path),
        "source_sha256": sha256(path),
        "observed_at": observed,
        "price_adjustment": "vendor historical; revision risk",
        "corporate_actions": "not supplied",
        "symbols": symbols,
        "accepted": 0,
        "rejected": 0,
    }
    with store.writer("bars", summary) as stage, zipfile.ZipFile(path) as archive:
        for symbol in sorted(set(symbols)):
            frame = read_member(archive, members[symbol], observed)
            first, last = frame["session"].min(), frame["session"].max()
            if not isinstance(first, date) or not isinstance(last, date):
                raise ValueError(f"No valid date range for {symbol}")
            expected = sessions(first, last)
            frame = frame.with_columns(
                (~pl.col("session").is_in(expected)).fill_null(True).alias("non_session")
            )
            # All conflicting key versions are quarantined; identical duplicates can collapse.
            conflicts = (
                frame.group_by("session")
                .agg(pl.struct(PRICE_COLUMNS + ["volume"]).n_unique().alias("n"))
                .filter(pl.col("n") > 1)
                .select("session")
            )
            frame = frame.join(
                conflicts.with_columns(pl.lit(True).alias("conflict")),
                on="session",
                how="left",
                nulls_equal=True,
            )
            rejected = frame.filter(
                invalid_bars() | pl.col("conflict").fill_null(False) | pl.col("non_session")
            )
            accepted = (
                frame.filter(
                    ~invalid_bars() & ~pl.col("conflict").fill_null(False) & ~pl.col("non_session")
                )
                .drop("conflict", "non_session")
                .unique(["symbol", "session"], maintain_order=True)
                .sort("session")
            )
            if accepted.is_empty():
                raise ValueError(f"No valid rows for {symbol}")
            summary["accepted"] += accepted.height
            summary["rejected"] += rejected.height
            accepted.write_parquet(stage / f"{symbol}.parquet", compression="zstd")
            if not rejected.is_empty():
                quarantine = stage / "quarantine"
                quarantine.mkdir(exist_ok=True)
                rejected.write_parquet(quarantine / f"{symbol}.parquet")
    return summary
