"""Version-two trailing technical indicators, evaluated only after a completed exchange session."""

from datetime import date
from typing import Any

import polars as pl

from equity.core.clock import sessions
from equity.ml.features import FEATURES, build_panel

ADVANCED_TECHNICAL = [
    *FEATURES,
    "sma_20",
    "sma_200",
    "ema_12",
    "ema_26",
    "rsi_14",
    "macd",
    "macd_signal",
    "bollinger_z",
    "atr_14",
    "drawdown_63",
    "price_gap",
]
FEATURE_VERSION = "technical-v2"


def advanced_panel(bars: pl.DataFrame, horizon: int = 21) -> pl.DataFrame:
    base = build_panel(bars, horizon=horizon)
    market = bars.filter(pl.col("symbol") == "SPY")
    first, last = market["session"].min(), market["session"].max()
    if not isinstance(first, date) or not isinstance(last, date):
        raise ValueError("Observed benchmark sessions required")
    grid = pl.DataFrame({"session": sessions(first, last)})
    parts = []
    for key, source in bars.filter(pl.col("symbol") != "SPY").group_by("symbol"):
        symbol = key[0]
        frame = (
            grid.join(source.drop("symbol"), on="session", how="left")
            .sort("session")
            .with_columns(pl.col("close").is_null().cast(pl.Int64).cum_sum().alias("segment"))
        )
        factor = pl.col("adj_close") / pl.col("close")
        frame = frame.with_columns(
            (pl.col("open") * factor).alias("ao"),
            (pl.col("high") * factor).alias("ah"),
            (pl.col("low") * factor).alias("al"),
            pl.col("adj_close").alias("p"),
        )
        frame = frame.with_columns((pl.col("p") - pl.col("p").shift(1)).alias("change"))
        frame = frame.with_columns(
            pl.col("p")
            .ewm_mean(span=12, adjust=False, min_samples=12)
            .over("segment")
            .alias("e12"),
            pl.col("p")
            .ewm_mean(span=26, adjust=False, min_samples=26)
            .over("segment")
            .alias("e26"),
            pl.col("change")
            .clip(lower_bound=0)
            .ewm_mean(alpha=1 / 14, adjust=False, min_samples=14)
            .over("segment")
            .alias("gain"),
            (-pl.col("change"))
            .clip(lower_bound=0)
            .ewm_mean(alpha=1 / 14, adjust=False, min_samples=14)
            .over("segment")
            .alias("loss"),
            pl.max_horizontal(
                pl.col("ah") - pl.col("al"),
                (pl.col("ah") - pl.col("p").shift(1)).abs(),
                (pl.col("al") - pl.col("p").shift(1)).abs(),
            ).alias("true_range"),
        ).with_columns((pl.col("e12") - pl.col("e26")).alias("macd_value"))
        frame = frame.with_columns(
            (pl.col("p") / pl.col("p").rolling_mean(20, min_samples=20) - 1).alias("sma_20"),
            (pl.col("p") / pl.col("p").rolling_mean(200, min_samples=200) - 1).alias("sma_200"),
            (pl.col("p") / pl.col("e12") - 1).alias("ema_12"),
            (pl.col("p") / pl.col("e26") - 1).alias("ema_26"),
            pl.when((pl.col("gain") == 0) & (pl.col("loss") == 0))
            .then(50.0)
            .when(pl.col("loss") == 0)
            .then(100.0)
            .otherwise(100 - 100 / (1 + pl.col("gain") / pl.col("loss")))
            .alias("rsi_14"),
            (pl.col("macd_value") / pl.col("p")).alias("macd"),
            (
                pl.col("macd_value").ewm_mean(span=9, adjust=False, min_samples=9).over("segment")
                / pl.col("p")
            ).alias("macd_signal"),
            (
                (pl.col("p") - pl.col("p").rolling_mean(20, min_samples=20))
                / pl.col("p").rolling_std(20, min_samples=20)
            ).alias("bollinger_z"),
            (
                pl.col("true_range")
                .ewm_mean(alpha=1 / 14, adjust=False, min_samples=14)
                .over("segment")
                / pl.col("p")
            ).alias("atr_14"),
            (pl.col("p") / pl.col("p").rolling_max(63, min_samples=63) - 1).alias("drawdown_63"),
            (pl.col("ao") / pl.col("p").shift(1) - 1).alias("price_gap"),
            pl.lit(symbol).alias("symbol"),
        )
        columns = [name for name in ADVANCED_TECHNICAL if name not in FEATURES]
        frame = frame.with_columns(
            [
                pl.when(pl.col(name).is_finite() & pl.col("p").is_not_null())
                .then(pl.col(name))
                .otherwise(None)
                .alias(name)
                for name in columns
            ]
        )
        parts.append(frame.select("symbol", "session", *columns))
    return base.join(pl.concat(parts), on=["symbol", "session"], how="left", validate="1:1")


def feature_manifest() -> dict[str, Any]:
    return {
        "version": FEATURE_VERSION,
        "features": ADVANCED_TECHNICAL,
        "clock": "XNYS close + 30 minutes, UTC",
        "lookahead": False,
        "ema": "Trailing exponential averages reset after missing bars",
        "rsi": "Wilder-style alpha=1/14 smoothed gain/loss; 50 for constant history, 100 if loss=0 and gain>0",
        "macd": "EMA12-EMA26 divided by adjusted close; signal EMA9, also scaled",
        "bollinger": "20-session close z-score, sample standard deviation",
        "atr": "14-session smoothed true range divided by adjusted close",
        "price_convention": "Retrospectively vendor-adjusted research prices; no execution claim",
    }
