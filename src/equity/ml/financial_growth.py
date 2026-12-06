"""Fiscal-key growth and margin-change levels; no missing quarter interpolation."""

import polars as pl


def growth_levels(quarters: pl.DataFrame) -> pl.DataFrame:
    required = ["revenue_first_reported", "net_income_first_reported"]
    q = quarters.sort(["symbol", "fiscal_index"])
    for metric in ("revenue", "net_income"):
        value = f"{metric}_first_reported"
        lag = q.select(
            "symbol",
            (pl.col("fiscal_index") + 4).alias("fiscal_index"),
            pl.col(value).alias("prior_year"),
        )
        q = (
            q.join(lag, on=["symbol", "fiscal_index"], how="left", validate="1:1")
            .with_columns(
                pl.when(pl.col("prior_year") != 0)
                .then((pl.col(value) - pl.col("prior_year")) / pl.col("prior_year").abs())
                .otherwise(None)
                .alias(f"{metric}_growth_first_reported")
            )
            .drop("prior_year")
        )
    q = q.with_columns(
        pl.when(pl.col(required[0]) > 0)
        .then(pl.col(required[1]) / pl.col(required[0]))
        .otherwise(None)
        .alias("reported_margin")
    )
    prior = q.select(
        "symbol",
        (pl.col("fiscal_index") + 1).alias("fiscal_index"),
        pl.col("reported_margin").alias("prior_margin"),
    )
    return (
        q.join(prior, on=["symbol", "fiscal_index"], how="left", validate="1:1")
        .with_columns(
            (pl.col("reported_margin") - pl.col("prior_margin")).alias(
                "margin_change_first_reported"
            )
        )
        .drop("reported_margin", "prior_margin")
    )
