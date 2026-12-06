from datetime import timedelta
from typing import Any

import polars as pl

from equity.data.fundamentals import financial_releases
from equity.ml.features import temporal_join

FINANCIAL_FEATURES = ["revenue_yoy", "eps_yoy", "profit_margin", "liabilities_assets"]


def add_financials(panel: pl.DataFrame, facts: pl.DataFrame) -> pl.DataFrame:
    return temporal_join(panel, financial_releases(facts), FINANCIAL_FEATURES)


def add_macro(panel: pl.DataFrame, vintages: pl.DataFrame) -> pl.DataFrame:
    output = panel
    for series in sorted(vintages["series"].unique().to_list()):
        releases = []
        source = vintages.filter(pl.col("series") == series)
        for instant in sorted(source["available_at"].unique().to_list()):
            known = source.filter(pl.col("available_at") <= instant).sort(
                ["period", "vintage"], descending=[True, True]
            )
            if known.height:
                releases.append({"available_at": instant, f"macro_{series}": known["value"][0]})
        if not releases:
            continue
        right = pl.DataFrame(releases).with_columns(
            pl.col("available_at").cast(pl.Datetime("us", "UTC"))
        )
        output = output.sort("cutoff_at").join_asof(
            right.sort("available_at"),
            left_on="cutoff_at",
            right_on="available_at",
            allow_exact_matches=False,
            strategy="backward",
            suffix=f"_{series}",
        )
    return output


def add_news(panel: pl.DataFrame, scored_news: pl.DataFrame, days: int = 7) -> pl.DataFrame:
    """Bounded watchlist panel. Unknown archival feed coverage stays explicit."""
    if days < 1 or days > 90:
        raise ValueError("News window must be 1–90 calendar days")
    required = {
        "symbol",
        "available_at",
        "sentiment",
        "event_cluster_id",
        "sentiment_model_available_at",
        "sentiment_vintage_verified",
    }
    if not required.issubset(scored_news.columns):
        raise ValueError("Scored, availability-stamped, clustered news required")
    if (
        scored_news.filter(~pl.col("sentiment_vintage_verified").fill_null(False)).height
        or scored_news["sentiment_model_available_at"].null_count()
    ):
        raise ValueError(
            "Verified NLP weight/training vintage required before historical feature use"
        )
    records: list[dict[str, Any]] = []
    for symbol in panel["symbol"].unique().to_list():
        news = scored_news.filter(pl.col("symbol") == symbol)
        for row in (
            panel.filter(pl.col("symbol") == symbol)
            .select("session", "cutoff_at")
            .iter_rows(named=True)
        ):
            cutoff = row["cutoff_at"]
            window = news.filter(
                (pl.col("available_at") < cutoff)
                & (pl.col("sentiment_model_available_at") < cutoff)
                & (pl.col("available_at") >= cutoff - timedelta(days=days))
            ).unique("event_cluster_id")
            records.append(
                {
                    "symbol": symbol,
                    "session": row["session"],
                    "news_count_7d": window.height if window.height else None,
                    "sentiment_7d": float(window["sentiment"].to_numpy().mean())
                    if window.height
                    else None,
                    "negative_share_7d": float((window["sentiment"].to_numpy() < -0.25).mean())
                    if window.height
                    else None,
                    "news_coverage_unknown": True,
                }
            )
    right = pl.DataFrame(
        records,
        schema={
            "symbol": pl.String,
            "session": pl.Date,
            "news_count_7d": pl.Int64,
            "sentiment_7d": pl.Float64,
            "negative_share_7d": pl.Float64,
            "news_coverage_unknown": pl.Boolean,
        },
    )
    return panel.join(right, on=["symbol", "session"], how="left")
