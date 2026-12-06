from datetime import date
from pathlib import Path

import polars as pl

from equity.core.clock import cutoff_at, sessions

FEATURES = [
    "ret_1",
    "ret_5",
    "ret_21",
    "ret_63",
    "vol_21",
    "ma_ratio",
    "volume_ratio",
    "market_ret_21",
    "relative_21",
]
FORBIDDEN = {
    "future_return",
    "excess_return",
    "target",
    "label_end",
    "downside",
    "absolute_target",
    "downside_target",
    "next_eps",
    "next_revenue",
    "next_release_at",
    "benchmark_return",
}


def validate_features(features: list[str]) -> None:
    if not features or len(features) != len(set(features)) or FORBIDDEN.intersection(features):
        raise ValueError("Empty, duplicate or future-outcome feature specification")
    if any(x.startswith(("future_", "next_", "label_", "target")) for x in features):
        raise ValueError("Future outcome features forbidden")


def scan_bars(snapshot: Path, symbols: list[str] | None = None) -> pl.LazyFrame:
    # Do not recursively include quarantined records.
    frame = pl.scan_parquet(str(snapshot / "*.parquet"))
    return frame.filter(pl.col("symbol").is_in(symbols)) if symbols else frame


def build_panel(bars: pl.DataFrame, benchmark: str = "SPY", horizon: int = 21) -> pl.DataFrame:
    if horizon < 1 or horizon > 252:
        raise ValueError("Horizon must be between 1 and 252 sessions")
    if bars.unique(["symbol", "session"]).height != bars.height:
        raise ValueError("Duplicate bar keys")
    market = bars.filter(pl.col("symbol") == benchmark).sort("session")
    if market.is_empty():
        raise ValueError("Observed benchmark data is required; cannot synthesize a benchmark")
    start, end = market["session"].min(), market["session"].max()
    if not isinstance(start, date) or not isinstance(end, date):
        raise ValueError("Date-typed sessions required")
    days = sessions(start, end)
    grid = pl.DataFrame({"session": days}).with_columns(
        pl.Series("cutoff_at", [cutoff_at(d) for d in days])
    )
    market = grid.join(market.drop("symbol"), on="session", how="left").with_columns(
        (pl.col("open") * pl.col("adj_close") / pl.col("close")).alias("ao")
    )
    complete_market = pl.col("adj_close").is_not_null().cast(pl.Int32).rolling_sum(22) == 22
    complete_future_market = (
        pl.col("ao")
        .is_not_null()
        .cast(pl.Int32)
        .reverse()
        .rolling_sum(horizon + 1)
        .reverse()
        .shift(-1)
        == horizon + 1
    )
    market = market.with_columns(
        pl.when(complete_market)
        .then(pl.col("adj_close") / pl.col("adj_close").shift(21) - 1)
        .alias("market_ret_21"),
        pl.when(complete_future_market)
        .then(pl.col("ao").shift(-horizon - 1) / pl.col("ao").shift(-1) - 1)
        .alias("benchmark_return"),
        pl.col("session").shift(-horizon - 1).alias("label_end"),
        pl.col("session").shift(-1).alias("entry_session"),
    ).select("session", "market_ret_21", "benchmark_return", "label_end", "entry_session")
    parts = []
    for symbol in sorted(set(bars["symbol"].to_list()) - {benchmark}):
        frame = grid.join(
            bars.filter(pl.col("symbol") == symbol).drop("symbol"), on="session", how="left"
        ).with_columns(
            pl.lit(symbol).alias("symbol"),
            (pl.col("open") * pl.col("adj_close") / pl.col("close")).alias("adjusted_open"),
            (pl.col("low") * pl.col("adj_close") / pl.col("close")).alias("adjusted_low"),
        )
        expressions = []
        for n in (1, 5, 21, 63):
            complete = pl.col("adj_close").is_not_null().cast(pl.Int32).rolling_sum(n + 1) == n + 1
            expressions.append(
                pl.when(complete)
                .then(pl.col("adj_close") / pl.col("adj_close").shift(n) - 1)
                .alias(f"ret_{n}")
            )
        frame = frame.with_columns(expressions).with_columns(
            (pl.col("ret_1").rolling_std(21, min_samples=21) * (252**0.5)).alias("vol_21"),
            (pl.col("adj_close") / pl.col("adj_close").rolling_mean(50, min_samples=50) - 1).alias(
                "ma_ratio"
            ),
            (pl.col("volume") / pl.col("volume").rolling_mean(21, min_samples=21) - 1).alias(
                "volume_ratio"
            ),
        )
        future_complete = (
            pl.col("adjusted_open")
            .is_not_null()
            .cast(pl.Int32)
            .reverse()
            .rolling_sum(horizon + 1)
            .reverse()
            .shift(-1)
            == horizon + 1
        )
        future_low = (
            pl.col("adjusted_low")
            .reverse()
            .rolling_min(horizon, min_samples=horizon)
            .reverse()
            .shift(-1)
        )
        frame = (
            frame.with_columns(
                pl.when(future_complete)
                .then(
                    pl.col("adjusted_open").shift(-horizon - 1) / pl.col("adjusted_open").shift(-1)
                    - 1
                )
                .alias("future_return"),
                pl.when(future_complete)
                .then(future_low / pl.col("adjusted_open").shift(-1) - 1)
                .alias("downside"),
            )
            .join(market, on="session", how="left")
            .with_columns(
                (pl.col("ret_21") - pl.col("market_ret_21")).alias("relative_21"),
                (pl.col("future_return") - pl.col("benchmark_return")).alias("excess_return"),
            )
            .with_columns(
                pl.when(pl.col("excess_return").is_not_null())
                .then((pl.col("excess_return") > 0).cast(pl.Int8))
                .alias("target"),
                pl.when(pl.col("future_return").is_not_null())
                .then((pl.col("future_return") > 0).cast(pl.Int8))
                .alias("absolute_target"),
                pl.when(pl.col("downside").is_not_null())
                .then((pl.col("downside") < -0.08).cast(pl.Int8))
                .alias("downside_target"),
            )
        )
        parts.append(
            frame.select(
                "symbol",
                "session",
                "cutoff_at",
                *FEATURES,
                "future_return",
                "excess_return",
                "benchmark_return",
                "downside",
                "label_end",
                "entry_session",
                "target",
                "absolute_target",
                "downside_target",
            )
        )
    if not parts:
        raise ValueError("At least one equity required")
    return (
        pl.concat(parts)
        .with_columns(
            [
                pl.when(pl.col(c).is_finite()).then(pl.col(c)).otherwise(None).alias(c)
                for c, dtype in parts[0].schema.items()
                if dtype == pl.Float64
            ]
        )
        .sort(["session", "symbol"])
    )


def temporal_join(
    panel: pl.DataFrame, releases: pl.DataFrame, fields: list[str], by: str = "symbol"
) -> pl.DataFrame:
    if not {by, "available_at", *fields}.issubset(releases.columns):
        raise ValueError("Release availability, entity and fields required")
    if releases.filter(pl.col("available_at").is_null()).height:
        raise ValueError("Unknown availability cannot enter point-in-time features")
    # Callers provide one reconciled snapshot per release timestamp. Exact matches are excluded.
    if releases.unique([by, "available_at"]).height != releases.height:
        raise ValueError("Ambiguous release snapshots; reconcile before joining")
    return panel.sort("cutoff_at").join_asof(
        releases.select(by, "available_at", *fields).sort("available_at"),
        left_on="cutoff_at",
        right_on="available_at",
        by=by,
        strategy="backward",
        allow_exact_matches=False,
        check_sortedness=False,
    )
